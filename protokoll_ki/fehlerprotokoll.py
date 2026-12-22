"""Fehlerprotokoll (0.1.13): jeder unerwartete Fehler der App landet mit Zeit und Ablauf in einer Datei im App-Ordner. In
Einstellungen → Allgemein → „Fehler“ stehen die letzten Einträge; „Kopieren“ legt alles in die Zwischenablage, „Leeren“ löscht.
Nur die letzten 100 Einträge bleiben, Kennwörter und Schlüssel werden vor dem Schreiben unkenntlich gemacht."""
import json
import re
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

HOECHSTENS = 100
_sperre = threading.Lock()
_GEHEIM = re.compile(r"(?i)((?:pass(?:wort|word)?|kennwort|token|schl[üu]ssel|secret|api[_-]?key)\s*[=:]\s*)\S+")


def _datei() -> Path:
    from .einstellungen import ORDNER
    return ORDNER / "fehler.json"


def _schwaerzen(t: str) -> str:
    t = _GEHEIM.sub(r"\1••••", str(t or ""))
    return re.sub(r"/Users/[^/\s]+", "/Users/…", t)          # Benutzername aus Pfaden


def liste(datei: Path | None = None) -> list[dict]:
    try:
        d = json.loads((datei or _datei()).read_text("utf-8"))
        return [x for x in d if isinstance(x, dict)]
    except (OSError, ValueError):
        return []


def aufzeichnen(wo: str, text: str, datei: Path | None = None, jetzt: datetime | None = None) -> None:
    """Einen Fehler festhalten (wo = Stelle, z. B. „Freigeben“; text = Meldung + Ablauf). Darf selbst nie scheitern."""
    try:
        f = datei or _datei()
        with _sperre:
            l = liste(f)
            l.append({"zeit": (jetzt or datetime.now()).strftime("%d.%m.%Y %H:%M:%S"), "wo": str(wo)[:80], "text": _schwaerzen(text)[:6000]})
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps(l[-HOECHSTENS:], ensure_ascii=False, indent=1), "utf-8")
            tmp.replace(f)
    except Exception:  # noqa: BLE001
        pass


def ausnahme(wo: str, ex: BaseException, datei: Path | None = None) -> None:
    aufzeichnen(wo, "".join(traceback.format_exception(type(ex), ex, ex.__traceback__)), datei)


def leeren(datei: Path | None = None) -> None:
    try:
        (datei or _datei()).unlink()
    except OSError:
        pass


def als_text(datei: Path | None = None) -> str:
    """Alles zum Hineinkopieren in eine Nachricht."""
    from . import __version__
    l = liste(datei)
    if not l:
        return f"Protokoll KI {__version__}: keine Fehler aufgezeichnet."
    teile = [f"Protokoll KI {__version__} · {len(l)} Fehler"]
    for e in l:
        teile.append(f"--- {e.get('zeit')} · {e.get('wo')}\n{e.get('text', '').rstrip()}")
    return "\n\n".join(teile)


def einrichten() -> None:
    """Unerwartete Fehler (auch in Qt-Knöpfen und Hintergrund-Fäden) aufzeichnen; das bisherige Verhalten bleibt."""
    alt = sys.excepthook

    def haken(typ, wert, tb):
        aufzeichnen("unerwartet", "".join(traceback.format_exception(typ, wert, tb)))
        alt(typ, wert, tb)
    sys.excepthook = haken
    alt_f = threading.excepthook

    def faden(args):
        aufzeichnen(f"Hintergrund ({getattr(args.thread, 'name', '?')})",
                    "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))
        alt_f(args)
    threading.excepthook = faden
