"""Doppelte Dokumente in der Ablage (Peter 17.12.: „Wie wird umgegangen, wenn ein Dokument doppelt da ist?“ — 1 und 2).

1. genau gleiche Datei: Prüfsumme (SHA-256) des Inhalts gleich einer schon abgelegten Datei → sicher doppelt.
2. gleiches Papier, neu gescannt: Bytes verschieden, aber die KI liest dasselbe — gleicher Absender, gleiches Datum und gleiche
   Rechnungs-/Belegnummer (ohne Nummer: Absender, Datum UND Betrag) → „vermutlich doppelt“.
In beiden Fällen legt die App NICHT ab, sondern zeigt einen Vorschlag mit „Duplikat löschen“ (Papierkorb, rückgängig machbar),
„Trotzdem ablegen“ und „Liegen lassen“. Automatisch gelöscht wird nichts. Reine Teile, ohne Qt — testbar."""
import hashlib
import re
from pathlib import Path


def pruefsumme(pfad: Path) -> str:
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for stueck in iter(lambda: f.read(1 << 20), b""):
            h.update(stueck)
    return h.hexdigest()


def _gueltig(h: dict) -> bool:
    """Nur Ablagen, die noch stehen: nicht rückgängig gemacht, kein Papierkorb-Eintrag, Datei noch da."""
    return not h.get("zurueck") and not h.get("duplikat_geloescht") and bool(h.get("ziel_pfad")) and Path(h["ziel_pfad"]).is_file()


def exakt(summe: str, groesse: int, verlauf: list[dict]) -> dict | None:
    """Gleiche Prüfsumme wie eine abgelegte Datei → deren Verlaufseintrag. Ältere Einträge ohne gespeicherte Prüfsumme: Größe der abgelegten
    Datei vergleichen und nur dann ihre Prüfsumme rechnen. (Ein als PDF umgewandeltes Bild trägt die Prüfsumme des Originals.)"""
    for h in verlauf:
        if not _gueltig(h):
            continue
        if h.get("pruefsumme"):
            if h["pruefsumme"] == summe:
                return h
            continue
        try:
            p = Path(h["ziel_pfad"])
            if p.stat().st_size == groesse and pruefsumme(p) == summe:
                return h
        except OSError:
            continue
    return None


def _norm(s) -> str:
    s = str(s or "").strip().lower()
    if s in ("", "?"):
        return ""
    return re.sub(r"[^0-9a-zäöüß]", "", s)


def _datum(s) -> str:
    """„05.12.2026“, „5.12.26“, „2026-12-05“ → „2026-12-05“ (sonst normalisiert)."""
    t = str(s or "").strip()
    m = re.match(r"^(\d{1,2})\.(\d{1,2})\.(\d{2,4})$", t)
    if m:
        j = m.group(3); j = ("20" + j) if len(j) == 2 else j
        return f"{j}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", t)
    return m.group(0) if m else _norm(t)


def gleich_gelesen(a: dict, b: dict) -> bool:
    """Liest die KI aus zwei Dokumenten dasselbe? Absender und Datum müssen gleich und bekannt sein, dazu die Nummer — oder, ohne Nummer
    auf beiden Seiten, der Betrag."""
    if not (_norm(a.get("absender")) and _norm(a.get("absender")) == _norm(b.get("absender"))):
        return False
    if not (_datum(a.get("datum")) and _datum(a.get("datum")) == _datum(b.get("datum"))):
        return False
    na, nb = _norm(a.get("nummer")), _norm(b.get("nummer"))
    if na or nb:
        return na == nb
    ba, bb = _norm(a.get("betrag")), _norm(b.get("betrag"))
    return bool(ba) and ba == bb


def vermutlich(erkennung: dict, verlauf: list[dict]) -> dict | None:
    for h in verlauf:
        if _gueltig(h) and gleich_gelesen(erkennung or {}, h.get("erkennung") or {}):
            return h
    return None


def hinweis(art: str, h: dict) -> str:
    wann = str(h.get("zeit", ""))[:16].replace("T", " ")
    if art == "exakt":
        return f"Doppelt – genau diese Datei liegt schon unter {h.get('ziel', '')}/{h.get('name', '')} (abgelegt {wann})."
    return (f"Vermutlich doppelt – gleicher Absender, gleiches Datum und gleiche Nummer wie {h.get('ziel', '')}/{h.get('name', '')} "
            f"(abgelegt {wann}). Bitte ansehen.")
