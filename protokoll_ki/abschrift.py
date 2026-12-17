"""Abschrift einer Aufnahme mit Whisper (auf diesem Mac) — danach wird der Ton GELÖSCHT (Festlegung Klick-Dummy „Protokoll KI“:
„Der Ton wird gelöscht, sobald die Abschrift fertig ist“). Am Protokoll steht nur noch der Text."""
import time
from pathlib import Path

AUFHEBEN_TAGE = 7          # Reste nach einem Absturz (Aufnahme ohne Abschrift) werden nach so vielen Tagen gelöscht


def abschreiben(wav: Path, hoeren_datei, sprache: str = "de", fortschritt=lambda t: None) -> str:
    """WAV → Text; nach erfolgreicher Abschrift wird der Ton gelöscht. Scheitert die Abschrift, bleibt er liegen, damit man es noch
    einmal versuchen kann (sonst wäre die Besprechung verloren) — nach AUFHEBEN_TAGE räumt `reste_aufraeumen` ihn weg."""
    wav = Path(wav)
    text = hoeren_datei(wav, sprache, fortschritt)
    wav.unlink(missing_ok=True)
    return text


def reste_aufraeumen(ordner: Path, jetzt: float | None = None) -> int:
    """Beim Start: alte Tonreste (nach Absturz) löschen → Anzahl."""
    jetzt = jetzt or time.time()
    n = 0
    for p in Path(ordner).glob("*.wav") if Path(ordner).is_dir() else []:
        try:
            if jetzt - p.stat().st_mtime > AUFHEBEN_TAGE * 86400:
                p.unlink(); n += 1
        except OSError:
            pass
    return n


def offene(ordner: Path) -> list[Path]:
    """Aufnahmen, deren Abschrift noch fehlt (z. B. Absturz) — die App bietet „Abschrift nachholen“ an."""
    return sorted(Path(ordner).glob("*.wav")) if Path(ordner).is_dir() else []
