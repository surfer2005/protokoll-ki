"""„Protokoll KI beim Anmelden öffnen“ (übernommen aus KAI KI 0.1.38) und der Hintergrunddienst der Ablage (wie HazelHelper).

Weg: ein LaunchAgent des Benutzers `~/Library/LaunchAgents/de.bsb.protokoll-ki.plist` mit RunAtLoad, der `open -a "<Pfad der App>"` ruft.
macOS liest die Datei bei jeder Anmeldung — Schalter an = Datei schreiben, aus = Datei löschen; der Zustand IST die Datei (wirkt ab
der nächsten Anmeldung, kein launchctl nötig). Der saubere Apple-Weg (SMAppService / Anmeldeobjekte) braucht eine bei Apple signierte
App — unsere ist nur ad hoc signiert (`codesign --sign -`), deshalb der LaunchAgent.

`open -a` statt der ausführbaren Datei: so startet die App wie mit Doppelklick (eine Instanz, richtiges Dock-/Menüleisten-Verhalten);
läuft sie schon, passiert nichts."""
import os
import plistlib
import sys
from pathlib import Path

KENNUNG = "de.bsb.protokoll-ki"
DIENST_KENNUNG = "de.bsb.protokoll-ki.ablage"   # Hintergrunddienst der Ablage (eigene Datei, eigener Schalter)
STANDARD_APP = Path("/Applications/Protokoll KI.app")
HINWEIS = ("Damit der Mac nach einem Neustart ohne Kennwort weiterarbeitet, zusätzlich in den Systemeinstellungen ‚Automatisch "
           "anmelden‘ und unter Energie ‚Nach Stromausfall automatisch starten‘ einschalten.")


def plist_pfad(heim: Path | None = None) -> Path:
    """Tests setzen PROTOKOLL_KI_HEIM, damit nie die echte ~/Library angefasst wird."""
    heim = heim or (Path(os.environ["PROTOKOLL_KI_HEIM"]) if os.environ.get("PROTOKOLL_KI_HEIM") else Path.home())
    return heim / "Library" / "LaunchAgents" / f"{KENNUNG}.plist"


def app_pfad(executable: str | None = None, gefroren: bool | None = None) -> Path:
    """Pfad der laufenden App (PyInstaller-Bundle: …/Protokoll KI.app/Contents/MacOS/Protokoll KI → …/Protokoll KI.app); aus der Quelle gestartet
    oder unbekannt: /Applications/Protokoll KI.app."""
    gefroren = getattr(sys, "frozen", False) if gefroren is None else gefroren
    exe = Path(executable or sys.executable)
    if gefroren:
        for p in exe.parents:
            if p.suffix == ".app":
                return p
    return STANDARD_APP


def inhalt(app: Path) -> dict:
    return {
        "Label": KENNUNG,
        "ProgramArguments": ["/usr/bin/open", "-a", str(app)],
        "RunAtLoad": True,
        "ProcessType": "Interactive",
    }


def ist_an(heim: Path | None = None) -> bool:
    return plist_pfad(heim).is_file()


def setzen(an: bool, heim: Path | None = None, app: Path | None = None) -> None:
    """an = Datei schreiben (Ordner anlegen), aus = Datei löschen."""
    datei = plist_pfad(heim)
    if not an:
        datei.unlink(missing_ok=True)
        return
    datei.parent.mkdir(parents=True, exist_ok=True)
    tmp = datei.with_suffix(".plist.tmp")
    with open(tmp, "wb") as f:
        plistlib.dump(inhalt(app or app_pfad()), f)
    os.replace(tmp, datei)


def nachziehen(heim: Path | None = None, app: Path | None = None) -> bool:
    """Beim Start: ist der Schalter an, aber die App liegt woanders (verschoben, neue Fassung an anderem Ort), den Pfad in der Datei
    berichtigen. → True, wenn neu geschrieben."""
    datei = plist_pfad(heim)
    if not datei.is_file():
        return False
    ziel = app or app_pfad()
    try:
        with open(datei, "rb") as f:
            alt = plistlib.load(f)
    except Exception:
        alt = {}
    if alt == inhalt(ziel):
        return False
    setzen(True, heim, ziel)
    return True


# ---------- Hintergrunddienst der Ablage (wie HazelHelper) ----------
# Eigene LaunchAgent-Datei, getrennt vom Schalter „Protokoll KI beim Anmelden öffnen“: startet beim Anmelden die ausführbare Datei
# der App mit „--dienst“ (ohne Fenster, nur Menüleisten-Symbol). KeepAlive nur bei Absturz (SuccessfulExit = false): beendet man den
# Dienst über das Menü, bleibt er bis zur nächsten Anmeldung aus.
def dienst_plist_pfad(heim: Path | None = None) -> Path:
    heim = heim or (Path(os.environ["PROTOKOLL_KI_HEIM"]) if os.environ.get("PROTOKOLL_KI_HEIM") else Path.home())
    return heim / "Library" / "LaunchAgents" / f"{DIENST_KENNUNG}.plist"


def ausfuehrbar(app: Path) -> Path:
    """…/Protokoll KI.app → …/Protokoll KI.app/Contents/MacOS/Protokoll KI."""
    return app / "Contents" / "MacOS" / app.stem


def dienst_inhalt(app: Path) -> dict:
    return {
        "Label": DIENST_KENNUNG,
        "ProgramArguments": [str(ausfuehrbar(app)), "--dienst"],
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "ProcessType": "Background",
        "LimitLoadToSessionType": "Aqua",
    }


def dienst_an(heim: Path | None = None) -> bool:
    return dienst_plist_pfad(heim).is_file()


def dienst_laeuft(ordner: Path) -> bool:
    """Läuft der Hintergrunddienst WIRKLICH? Er hält „dienst.lock“ gesperrt (dienst.main_dienst). Die Einstellung allein (dienst_an =
    die Datei für launchd liegt da) sagt das nicht — stürzte der Dienst ab oder zeigte die Datei auf eine alte App, beobachtete niemand
    die Eingänge (Peter 20.12.: „seit der Ablagefläche laufen die Eingangsordner nicht mehr sauber“, nichts im Protokoll)."""
    try:
        import fcntl
    except ImportError:
        return False
    try:
        f = open(Path(ordner) / "dienst.lock", "a+")
    except OSError:
        return False
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(f, fcntl.LOCK_UN)
        return False
    except OSError:
        return True
    finally:
        f.close()


def dienst_setzen(an: bool, heim: Path | None = None, app: Path | None = None, starten=None) -> None:
    """an = Datei schreiben und (auf dem Mac) gleich laden; aus = entladen und löschen. `starten(an, pfad)` ist austauschbar (Tests)."""
    datei = dienst_plist_pfad(heim)
    if an:
        datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = datei.with_suffix(".plist.tmp")
        with open(tmp, "wb") as f:
            plistlib.dump(dienst_inhalt(app or app_pfad()), f)
        os.replace(tmp, datei)
    (starten or _launchctl)(an, datei)
    if not an:
        datei.unlink(missing_ok=True)


def _launchctl(an: bool, datei: Path) -> None:
    if sys.platform != "darwin" or os.environ.get("PROTOKOLL_KI_HEIM"):
        return
    import subprocess
    ziel = f"gui/{os.getuid()}"
    try:
        if an:
            subprocess.run(["launchctl", "bootout", ziel, str(datei)], capture_output=True, timeout=10)
            subprocess.run(["launchctl", "bootstrap", ziel, str(datei)], capture_output=True, timeout=10)
        else:
            subprocess.run(["launchctl", "bootout", ziel, str(datei)], capture_output=True, timeout=10)
    except Exception:  # noqa: BLE001 — wirkt spätestens ab der nächsten Anmeldung
        pass
