"""Hintergrunddienst der Ablage (wie HazelHelper): startet beim Anmelden (LaunchAgent, autostart.dienst_setzen), ohne Fenster, nur mit
Symbol oben in der Menüleiste. Beobachtet die Eingangsordner (Ereignisse, kein Takt), lädt das Sprachmodell nur, wenn eine Datei
kommt, und gibt es nach 10 Minuten Ruhe wieder frei. Menü wie im Klick-Dummy: Stand · Vorschläge · zuletzt abgelegt · Ablage öffnen …
· Scannen … · Pausieren für 1 Stunde · Protokoll KI öffnen · Einstellungen …

`menue_eintraege(stand, dienst_an)` ist reine Regel (testbar); das Fenster benutzt sie auch, solange der Dienst aus ist."""
import json
import os
import sys
import time
from pathlib import Path

from .einstellungen import ORDNER

LEERLAUF_S = 10 * 60


def menue_eintraege(stand: dict, dienst_an: bool, jetzt: float | None = None) -> list[tuple[str, str]]:
    """→ [(Aktion, Text)] — Aktion "" = nur Text, "-" = Trenner."""
    jetzt = jetzt or time.time()
    raus = [("", "Protokoll KI · Ablage")]
    pausiert = (stand.get("pausiert_bis") or 0) > jetzt
    if not dienst_an:
        raus += [("", "Im Hintergrund aus – Eingänge werden nur beobachtet, solange das Fenster offen ist"), ("-", ""),
                 ("einschalten", "Im Hintergrund laufen lassen"), ("-", "")]
    else:
        if pausiert:
            raus.append(("", f"Pausiert bis {time.strftime('%H:%M', time.localtime(stand['pausiert_bis']))}"))
        else:
            raus.append(("", f"Läuft · beobachtet {stand.get('eingaenge', 0)} Eingangsordner"))
        raus += [("", f"{stand.get('vorschlaege', 0)} Vorschläge warten"), ("", f"Zuletzt abgelegt: {stand.get('zuletzt') or '–'}"), ("-", ""),
                 ("ablage", "Ablage öffnen …"), ("scan", "Scannen …"), ("pause", "Fortsetzen" if pausiert else "Pausieren für 1 Stunde"), ("-", "")]
    raus += [("chat", "Protokoll KI öffnen"), ("einst", "Einstellungen …")]
    if dienst_an:
        raus += [("-", ""), ("beenden", "Dienst bis zur nächsten Anmeldung beenden")]
    return raus


def app_oeffnen(seite: str) -> None:
    """Fenster öffnen (bzw. nach vorn holen) und dort die Seite zeigen — über eine kleine Datei, die das Fenster beobachtet."""
    d = ORDNER / "oeffnen.json"
    d.parent.mkdir(parents=True, exist_ok=True)
    d.write_text(json.dumps({"seite": seite, "zeit": time.time()}), "utf-8")
    if sys.platform == "darwin":
        from . import autostart
        import subprocess
        subprocess.run(["open", "-a", str(autostart.app_pfad()), "--args", "--seite", seite], check=False, timeout=30)


def symbol_bild(n: int, an: bool):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
    pm = QPixmap(44, 44); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QColor("#000000") if an else QColor("#888888"))
    f = QFont(); f.setBold(True); f.setPointSize(22); p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, "P")
    if an and n:
        p.setBrush(QColor("#B3412F")); p.setPen(Qt.NoPen); p.drawEllipse(24, 0, 20, 20)
        p.setPen(QColor("white")); f.setPointSize(10); p.setFont(f); p.drawText(24, 0, 20, 20, Qt.AlignCenter, str(min(n, 99)))
    p.end()
    ic = QIcon(pm)
    if not (an and n):
        ic.setIsMask(True)                 # macOS färbt das Symbol passend zur Menüleiste (hell/dunkel)
    return ic


class Menueleiste:
    """Symbol in der Menüleiste mit Menü — für Dienst und Fenster."""

    def __init__(self, ablage, dienst_an_fn, aktion, eltern=None):
        from PySide6.QtWidgets import QMenu, QSystemTrayIcon
        self.a, self.dienst_an_fn, self.aktion = ablage, dienst_an_fn, aktion
        self.tray = QSystemTrayIcon(eltern)
        self.menue = QMenu()
        self.menue.aboutToShow.connect(self.bauen)
        self.tray.setContextMenu(self.menue)
        self.auffrischen()
        self.tray.show()

    def stand(self) -> dict:
        s = self.a.z.get("stand", {})
        s["vorschlaege"] = len(self.a.z.vorschlaege()); s["eingaenge"] = len(self.a.z.eingaenge())
        s["pausiert_bis"] = self.a.pausiert_bis
        return s

    def bauen(self):
        self.menue.clear()
        for akt, text in menue_eintraege(self.stand(), self.dienst_an_fn()):
            if akt == "-":
                self.menue.addSeparator()
            elif not akt:
                x = self.menue.addAction(text); x.setEnabled(False)
            else:
                self.menue.addAction(text, lambda akt=akt: self.aktion(akt))

    def auffrischen(self):
        s = self.stand()
        an = self.dienst_an_fn() and not self.a.pausiert()
        self.tray.setIcon(symbol_bild(s["vorschlaege"], an))
        self.tray.setToolTip(f"Protokoll KI · Ablage — {s['vorschlaege']} Vorschläge")


def main_dienst() -> None:
    """Einstieg „--dienst“ (vom LaunchAgent): ohne Fenster, nur Menüleiste."""
    from PySide6.QtCore import QFileSystemWatcher, QTimer
    from PySide6.QtWidgets import QApplication
    from . import autostart, netzwache
    from .ablage_dienst import Ablage, Beobachter
    from .einstellungen import VORGABE_MODELL, laden
    from .engine import PID_CHAT, PORT_CHAT, Engine
    from .seite import texterkennung

    ORDNER.mkdir(parents=True, exist_ok=True)
    sperre = open(ORDNER / "dienst.lock", "a+")
    try:
        import fcntl
        fcntl.flock(sperre, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (ImportError, OSError):
        return                                       # läuft schon
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    if sys.platform == "darwin":
        try:
            from AppKit import NSApplication
            NSApplication.sharedApplication().setActivationPolicy_(1)   # Accessory: kein Dock-Symbol
        except Exception:  # noqa: BLE001
            pass
    netzwache.einrichten([])
    cfg = laden()
    zustand = {"engine": None, "zuletzt": 0.0}

    def modell():
        if zustand["engine"] is None:
            zustand["engine"] = Engine(laden().get("modell") or cfg.get("modell") or VORGABE_MODELL, plaetze=1, port=PORT_CHAT, pid_datei=PID_CHAT)
        e = zustand["engine"]
        if not e.bereit():
            e.starten()
        zustand["zuletzt"] = time.time()
        return e

    from .seite import texterkennung_kaesten
    a = Ablage(ORDNER / "ablage", modell_holen=modell, ocr=texterkennung, wer=cfg.get("verfasser", ""), ocr_kaesten=texterkennung_kaesten)
    from .macos import cloud_laden
    a.cloud_holen = cloud_laden
    beob = Beobachter(a)
    beob.starten()

    def aktion(akt):
        if akt == "pause":
            a.pausieren(0 if a.pausiert() else 3600)
        elif akt == "beenden":
            beob.stoppen(); app.quit()
        elif akt in ("ablage", "scan", "chat", "einst"):
            app_oeffnen({"einst": "einstellungen"}.get(akt, akt))
        leiste.auffrischen()

    leiste = Menueleiste(a, autostart.dienst_an, aktion)
    w = QFileSystemWatcher([str(a.z.o)])
    w.directoryChanged.connect(lambda _p: leiste.auffrischen())
    ein_datei = a.z.o / "eingaenge.json"
    if not ein_datei.exists():
        a.z.set("eingaenge", [])
    w.addPath(str(ein_datei))
    w.fileChanged.connect(lambda p: (beob.starten(), leiste.auffrischen(), w.addPath(p)) if p.endswith("eingaenge.json") else leiste.auffrischen())

    def ruhe():
        e = zustand["engine"]
        if e is not None and e.bereit() and time.time() - zustand["zuletzt"] > LEERLAUF_S:
            e.stoppen()
        leiste.auffrischen()
    t = QTimer(); t.timeout.connect(ruhe); t.start(60_000)
    try:
        from PySide6.QtCore import QCoreApplication  # noqa: F401
        if sys.platform == "darwin":
            _aufwachen_beobachten(beob)
    except Exception:  # noqa: BLE001
        pass
    app.exec()
    beob.stoppen()
    if zustand["engine"]:
        zustand["engine"].stoppen()


def _aufwachen_beobachten(beob) -> None:
    """Nach dem Ruhezustand einmal nachholen (NSWorkspaceDidWakeNotification)."""
    import threading
    from AppKit import NSWorkspace
    from Foundation import NSObject

    class Wecker(NSObject):
        def aufgewacht_(self, _n):
            threading.Thread(target=beob.nachholen, daemon=True).start()
    w = Wecker.alloc().init()
    nc = NSWorkspace.sharedWorkspace().notificationCenter()
    nc.addObserver_selector_name_object_(w, "aufgewacht:", "NSWorkspaceDidWakeNotification", None)
    _aufwachen_beobachten.halten = w
