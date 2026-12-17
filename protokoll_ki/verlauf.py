"""Chatverlauf der App (0.1.26, Peter 2026-12-02: „gibt es auch den Chatverlauf … ja bitte bauen“): jedes Gespräch im Reiter
„Chat“ wird auf diesem Mac gespeichert — eine JSON-Datei je Gespräch im Datenordner der App (`gespraeche/`), nichts geht ins
Netz. Angehängte Bilder/PDF werden nicht mitgespeichert, nur ihr Name. Reine Teile ohne Qt, damit sie überall testbar sind."""
import json
import os
import re
import secrets
from datetime import datetime
from pathlib import Path

from . import einstellungen

TITEL_LAENGE = 60


def ordner() -> Path:
    p = einstellungen.ORDNER / "gespraeche"
    p.mkdir(parents=True, exist_ok=True)
    return p


def jetzt() -> str:
    return datetime.now().isoformat(timespec="seconds")


def neue_id() -> str:
    return f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"


def _datei(gid: str) -> Path:
    if not re.fullmatch(r"[0-9A-Za-z-]{6,40}", gid or ""):
        raise ValueError("ungültige Gesprächs-ID")
    return ordner() / f"{gid}.json"


def titel_vorlaeufig(frage: str) -> str:
    """Bis die KI einen Titel vorschlägt: die ersten Wörter der Frage."""
    t = re.sub(r"\s+", " ", frage or "").strip()
    if not t:
        return "Neues Gespräch"
    if len(t) <= TITEL_LAENGE:
        return t
    k = t.rfind(" ", 0, TITEL_LAENGE - 1)
    return t[: k if k > 20 else TITEL_LAENGE - 1].rstrip(" ,.;:") + "…"


def titel_saeubern(t: str) -> str:
    """Titel aus der Antwort der KI: nur die erste Zeile, ohne Anführungszeichen, „Titel:“ und Satzzeichen am Ende."""
    z = (t or "").strip().splitlines()[0] if (t or "").strip() else ""
    z = re.sub(r"^(titel|title)\s*:\s*", "", z, flags=re.I)
    z = z.strip(" \"'„“”«»*#`.!:;")
    return z[:TITEL_LAENGE].strip()


def speichern(g: dict) -> dict:
    """Gespräch ablegen. g = {id, titel, angelegt, nachrichten: [{role, content, anhang?}]}; Anhänge (seiten) bleiben weg."""
    g = dict(g)
    g.setdefault("id", neue_id()); g.setdefault("angelegt", jetzt()); g["geaendert"] = jetzt()
    g["titel"] = (g.get("titel") or "").strip() or titel_vorlaeufig(next((m["content"] for m in g.get("nachrichten", []) if m.get("role") == "user"), ""))
    g["nachrichten"] = [{k: v for k, v in m.items() if k in ("role", "content", "anhang", "abschrift", "dauer", "quelle", "wahl", "entwurf", "modell", "dauer_s")} for m in g.get("nachrichten", []) if m.get("role") in ("user", "assistant")]
    ziel = _datei(g["id"]); tmp = ziel.with_suffix(".tmp")
    tmp.write_text(json.dumps(g, ensure_ascii=False, indent=1), "utf-8"); os.replace(tmp, ziel)
    return g


def laden(gid: str) -> dict | None:
    try:
        return json.loads(_datei(gid).read_text("utf-8"))
    except (OSError, ValueError):
        return None


def liste() -> list[dict]:
    """Alle Gespräche, zuletzt geändertes zuerst: [{id, titel, geaendert, anzahl}]."""
    aus = []
    for f in ordner().glob("*.json"):
        if f.name == "ordner.json":
            continue
        try:
            g = json.loads(f.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        aus.append({"id": g.get("id") or f.stem, "titel": g.get("titel") or "Gespräch", "geaendert": g.get("geaendert") or "",
                    "anzahl": len(g.get("nachrichten") or []), "ordner": g.get("ordner")})
    return sorted(aus, key=lambda x: x["geaendert"], reverse=True)


def umbenennen(gid: str, titel: str) -> dict | None:
    g = laden(gid)
    if not g:
        return None
    g["titel"] = titel.strip()[:TITEL_LAENGE] or g.get("titel")
    return speichern(g)


def loeschen(gid: str) -> None:
    _datei(gid).unlink(missing_ok=True)


def suchen(q: str) -> list[dict]:
    """Gespräche, in deren Titel oder Text JEDES Wort der Suche vorkommt (Groß-/Kleinschreibung egal)."""
    woerter = [w for w in (q or "").lower().split() if w]
    if not woerter:
        return liste()
    treffer = []
    for e in liste():
        g = laden(e["id"]) or {}
        text = (e["titel"] + " " + " ".join(m.get("content", "") for m in g.get("nachrichten", []))).lower()
        if all(w in text for w in woerter):
            treffer.append(e)
    return treffer


def zeit_kurz(iso: str, heute: datetime | None = None) -> str:
    """„14:32“ für heute, „gestern“, sonst „28.11.“ — für die Liste in der Seitenleiste."""
    try:
        d = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    h = heute or datetime.now()
    if d.date() == h.date():
        return f"{d:%H:%M}"
    if (h.date() - d.date()).days == 1:
        return "gestern"
    return f"{d:%d.%m.}" if d.year == h.year else f"{d:%d.%m.%Y}"


# ---------- Ordner (Protokoll KI 0.1.2, Peter 17.12.: „vielleicht noch neuer Ordner“) ----------
# Die Ordner stehen in `gespraeche/ordner.json` ([{id, name, zu}]); ein Gespräch trägt `ordner` = id (fehlt = ohne Ordner).
# Verschieben ändert die Reihenfolge der Liste nicht (das Änderungsdatum bleibt).

def _ordner_datei() -> Path:
    return ordner() / "ordner.json"


def ordner_liste() -> list[dict]:
    try:
        d = json.loads(_ordner_datei().read_text("utf-8"))
        return [o for o in d if isinstance(o, dict) and o.get("id") and o.get("name")] if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _ordner_schreiben(liste_: list[dict]) -> None:
    ziel = _ordner_datei(); tmp = ziel.with_suffix(".tmp")
    tmp.write_text(json.dumps(liste_, ensure_ascii=False, indent=1), "utf-8"); os.replace(tmp, ziel)


def ordner_anlegen(name: str) -> dict:
    name = re.sub(r"\s+", " ", name or "").strip()[:TITEL_LAENGE]
    if not name:
        raise ValueError("Der Ordner braucht einen Namen.")
    o = {"id": "o" + secrets.token_hex(4), "name": name, "zu": False}
    _ordner_schreiben([*ordner_liste(), o])
    return o


def ordner_umbenennen(oid: str, name: str) -> None:
    name = re.sub(r"\s+", " ", name or "").strip()[:TITEL_LAENGE]
    if name:
        _ordner_schreiben([{**o, "name": name} if o["id"] == oid else o for o in ordner_liste()])


def ordner_zu(oid: str, zu: bool) -> None:
    _ordner_schreiben([{**o, "zu": bool(zu)} if o["id"] == oid else o for o in ordner_liste()])


def _ordner_setzen(gid: str, oid: str | None) -> None:
    g = laden(gid)
    if not g:
        return
    if oid:
        g["ordner"] = oid
    else:
        g.pop("ordner", None)
    ziel = _datei(gid); tmp = ziel.with_suffix(".tmp")
    tmp.write_text(json.dumps(g, ensure_ascii=False, indent=1), "utf-8"); os.replace(tmp, ziel)


def verschieben(gid: str, oid: str | None) -> None:
    """Gespräch in einen Ordner legen (oid=None: ohne Ordner)."""
    if oid and oid not in {o["id"] for o in ordner_liste()}:
        raise ValueError("Diesen Ordner gibt es nicht.")
    _ordner_setzen(gid, oid)


def ordner_loeschen(oid: str) -> None:
    """Ordner entfernen — die Gespräche darin bleiben, sie stehen danach ohne Ordner."""
    for e in liste():
        if e.get("ordner") == oid:
            _ordner_setzen(e["id"], None)
    _ordner_schreiben([o for o in ordner_liste() if o["id"] != oid])
