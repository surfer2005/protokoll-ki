"""Protokolle: Ablage, Stand (Entwurf → Freigegeben), Stempel wer/wann, Sperre nach der Freigabe, Versand-Vermerk.
Reiner Teil ohne Qt. Je Protokoll eine JSON-Datei in `protokolle/<id>.json` (nur für den Benutzer lesbar).

Regeln (Klick-Dummy „Protokoll KI“, 17.12.):
- Freigeben geht nur ohne Lücken („? – bitte ergänzen“). Die Freigabe trägt einen Stempel „TT.MM.JJJJ hh:mm · Name“.
- Nach der Freigabe ist das Protokoll gesperrt: Inhalt, Titel, Datum, Vorlage ändern → GesperrtFehler. Nur der Versand-Vermerk und
  die Ablage der Dateien (PDF/Word) kommen noch dazu.
- Der Ton der Aufnahme wird gelöscht, sobald die Abschrift fertig ist (abschrift.py) — am Protokoll steht nur der Text.
- `besitzer` = wer es angelegt hat ("" = am Mac selbst, sonst die Kennung des Browser-Zugangs); „jeder sieht nur Eigenes“ filtert darauf.
"""
import json
import os
import re
import secrets
import threading
from datetime import datetime
from pathlib import Path

from .vorlagen import GesperrtFehler, LueckenFehler, luecken, normalisieren

GESPERRT_FELDER = ("blatt", "titel", "datum", "vorlage", "abschrift", "teilnehmer", "art_ort")


def dateiname(datum: str, titel: str) -> str:
    """Wie im Klick-Dummy: „2027-01-12_Einsatzplanung-Abstimmung-Dienstplanung“ — alles außer Buchstaben/Ziffern/Umlauten wird „-“,
    der Titelteil höchstens 40 Zeichen (Bindestriche an den Rändern weg)."""
    t = re.sub(r"[^A-Za-z0-9ÄÖÜäöüß]+", "-", str(titel or ""))[:40].strip("-") or "Protokoll"
    return f"{datum or ''}_{t}" if datum else t


def stempel_text(wer: str, wann: datetime) -> str:
    return f"{wann:%d.%m.%Y %H:%M} · {wer}"


def datum_de(iso: str) -> str:
    """2027-01-12 → 12.01.2027 (anderes bleibt, wie es ist)."""
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(iso or "").strip())
    return f"{m.group(3)}.{m.group(2)}.{m.group(1)}" if m else str(iso or "")


def datum_aus_blatt(blatt: dict) -> str | None:
    """Datum aus dem Blatt („Datum“ bzw. „Datum / Uhrzeit“ als TT.MM.JJJJ) → ISO, sonst None. 0.1.14 (Durchsicht 22.12.): im Chat
    entsteht ein Protokoll mit dem heutigen Datum; nennt die Besprechung ein anderes (oder wird es im Blatt korrigiert), folgen
    Dateiname, Betreff und Versandtext jetzt dem Datum im Blatt — vorher stand dort weiter der Tag des Erstellens."""
    for w in ((blatt or {}).get("abschnitte") or {}).values():
        if not isinstance(w, dict):
            continue
        for k, x in w.items():
            if k.split(" ")[0] != "Datum":
                continue
            m = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", str(x or ""))
            if m:
                try:
                    return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))).date().isoformat()
                except ValueError:
                    return None
    return None


class Protokolle:
    def __init__(self, ordner: Path):
        self.ordner = Path(ordner)
        self._sperre = threading.RLock()

    def _datei(self, pid: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{12}", pid or ""):
            raise ValueError("ungültige Protokoll-ID")
        return self.ordner / f"{pid}.json"

    def _schreiben(self, p: dict) -> None:
        self.ordner.mkdir(parents=True, exist_ok=True)
        f = self._datei(p["id"])
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(p, ensure_ascii=False, indent=1), "utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(f)

    def neu(self, vorlage: dict, titel: str, datum: str, blatt: dict | None = None, besitzer: str = "", teilnehmer=None,
            art_ort: str = "", abschrift: str = "", jetzt: datetime | None = None) -> dict:
        jetzt = jetzt or datetime.now()
        b = normalisieren(blatt or {"titel": titel}, vorlage)
        b["titel"] = titel or b.get("titel") or vorlage["name"]
        datum = datum_aus_blatt(b) or datum
        p = {"id": secrets.token_hex(6), "vorlage": vorlage["id"], "vorlage_name": vorlage["name"], "titel": b["titel"],
             "datum": datum, "stand": "entwurf", "blatt": b, "besitzer": besitzer, "teilnehmer": list(teilnehmer or []),
             "art_ort": art_ort, "abschrift": abschrift, "angelegt": jetzt.isoformat(timespec="seconds"),
             "geaendert": jetzt.isoformat(timespec="seconds"), "frei_von": "", "frei_am": "", "stempel": "", "dateien": {},
             "versand": []}
        with self._sperre:
            self._schreiben(p)
        return p

    def laden(self, pid: str) -> dict | None:
        try:
            return json.loads(self._datei(pid).read_text("utf-8"))
        except (OSError, ValueError):
            return None

    def liste(self, besitzer: str | None = None, q: str = "") -> list[dict]:
        """Neueste zuerst. besitzer=None → alle; sonst nur die dieses Besitzers. q: jedes Wort im Titel/Vorlage/Datum."""
        woerter = [w for w in str(q or "").lower().split() if w]
        raus = []
        if not self.ordner.is_dir():
            return raus
        for f in self.ordner.glob("*.json"):
            try:
                p = json.loads(f.read_text("utf-8"))
            except (OSError, ValueError):
                continue
            if besitzer is not None and p.get("besitzer", "") != besitzer:
                continue
            text = f"{p.get('titel', '')} {p.get('vorlage_name', '')} {p.get('datum', '')} {datum_de(p.get('datum', ''))}".lower()
            if woerter and not all(w in text for w in woerter):
                continue
            raus.append(p)
        return sorted(raus, key=lambda p: (p.get("datum") or "", p.get("angelegt") or ""), reverse=True)

    def aendern(self, pid: str, **felder) -> dict:
        """Entwurf ändern. Ein freigegebenes Protokoll ist gesperrt (GesperrtFehler)."""
        with self._sperre:
            p = self.laden(pid)
            if p is None:
                raise KeyError(pid)
            if p["stand"] == "freigegeben" and any(k in GESPERRT_FELDER for k in felder):
                raise GesperrtFehler("Das Protokoll ist freigegeben und gesperrt.")
            for k, v in felder.items():
                if k in GESPERRT_FELDER:
                    p[k] = v
            if "titel" in felder:
                p["blatt"]["titel"] = felder["titel"]
            if "blatt" in felder and "datum" not in felder:
                p["datum"] = datum_aus_blatt(p["blatt"]) or p.get("datum", "")
            p["geaendert"] = datetime.now().isoformat(timespec="seconds")
            self._schreiben(p)
            return p

    def offene_luecken(self, p: dict, vorlage: dict) -> list:
        return luecken(p["blatt"], vorlage)

    def freigeben(self, pid: str, vorlage: dict, wer: str, jetzt: datetime | None = None) -> dict:
        """Freigabe mit Stempel. Wirft LueckenFehler, solange etwas fehlt; zweimal freigeben ändert den Stempel nicht."""
        jetzt = jetzt or datetime.now()
        with self._sperre:
            p = self.laden(pid)
            if p is None:
                raise KeyError(pid)
            if p["stand"] == "freigegeben":
                return p
            offen = luecken(p["blatt"], vorlage)
            if offen:
                raise LueckenFehler(offen)
            wer = str(wer or "").strip() or "?"
            p.update(stand="freigegeben", frei_von=wer, frei_am=jetzt.isoformat(timespec="seconds"), stempel=stempel_text(wer, jetzt))
            self._schreiben(p)
            return p

    def dateien_merken(self, pid: str, dateien: dict) -> dict:
        with self._sperre:
            p = self.laden(pid)
            p["dateien"] = {**p.get("dateien", {}), **{k: str(v) for k, v in dateien.items() if v}}
            self._schreiben(p)
            return p

    def versand_vermerken(self, pid: str, weg: str, an: list[str], jetzt: datetime | None = None) -> dict:
        """„17.12. 10:41 · E-Mail an Frank Brenner, Thomas Kaiser“ — auch am gesperrten Protokoll erlaubt."""
        jetzt = jetzt or datetime.now()
        with self._sperre:
            p = self.laden(pid)
            if p is None:
                raise KeyError(pid)
            p.setdefault("versand", []).insert(0, {"zeit": jetzt.isoformat(timespec="seconds"), "weg": weg, "an": list(an),
                                                    "text": vermerk_text(jetzt, weg, an)})
            self._schreiben(p)
            return p

    def loeschen(self, pid: str) -> bool:
        """Nur Entwürfe lassen sich löschen; freigegebene bleiben (sie liegen ohnehin als PDF im Speicherort)."""
        with self._sperre:
            p = self.laden(pid)
            if p is None:
                return False
            if p["stand"] == "freigegeben":
                raise GesperrtFehler("Freigegebene Protokolle lassen sich nicht löschen.")
            self._datei(pid).unlink(missing_ok=True)
            return True


def namen_vorne(n: str) -> str:
    """„Brenner, Frank“ → „Frank Brenner“."""
    if ", " in n:
        nach, vor = n.split(", ", 1)
        return f"{vor} {nach}"
    return n


def vermerk_text(jetzt: datetime, weg: str, an: list[str]) -> str:
    art = {"mail": "E-Mail", "whatsapp": "WhatsApp"}.get(weg, weg)
    return f"{jetzt:%d.%m. %H:%M} · {art} an {', '.join(namen_vorne(n) for n in an)}"
