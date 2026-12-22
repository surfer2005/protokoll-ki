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
    pausiert = (stand.get("pausiert_bis") or 0) > jetzt
    n = int(stand.get("vorschlaege") or 0)
    if not dienst_an:
        raus = [("", "Protokoll KI · nur solange das Fenster offen ist"), ("-", ""),
                ("einschalten", "Im Hintergrund laufen lassen (wie Hazel)"), ("-", "")]
    else:
        # Kopf wie bei Hazel („Hazel is running“): sofort sichtbar, ob die Ablage arbeitet (Peter 19.12.)
        if pausiert:
            raus = [("", f"Protokoll KI ist pausiert bis {time.strftime('%H:%M', time.localtime(stand['pausiert_bis']))}")]
        else:
            raus = [("", "Protokoll KI läuft im Hintergrund"),
                    ("", f"liest gerade: {stand['arbeitet']}" if stand.get("arbeitet") else f"beobachtet {stand.get('eingaenge', 0)} Eingangsordner")]
        raus += [("-", ""),
                 ("ablage", f"{n} {'Datei zu prüfen' if n == 1 else 'Dateien zu prüfen'} – ansehen …" if n else "Nichts zu prüfen – Ablage öffnen …"),
                 ("ablage", f"Zuletzt abgelegt: {stand.get('zuletzt') or '–'}"), ("-", ""),
                 ("scan", "Scannen …"), ("pause", "Fortsetzen" if pausiert else "Pausieren für 1 Stunde"), ("-", "")]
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
    """Menüleisten-Symbol (Peter 19.12.: „man sieht nicht richtig, dass das läuft – bei Hazel hat man das schön“): ein Blatt mit Ecke
    und Zeilen wie ein Protokoll. Läuft = gefülltes Blatt, aus/pausiert = nur Umriss; warten Vorschläge, ein Punkt oben rechts.
    Immer als Vorlage (Maske) — macOS färbt es selbst passend zur hellen/dunklen Menüleiste, wie die Symbole von Hazel & Co."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
    pm = QPixmap(44, 44); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    s = QColor(0, 0, 0)
    blatt = QPainterPath()
    blatt.moveTo(9, 5); blatt.lineTo(25, 5); blatt.lineTo(33, 13); blatt.lineTo(33, 39); blatt.lineTo(9, 39); blatt.closeSubpath()
    if an:
        p.fillPath(blatt, s)
        p.setCompositionMode(QPainter.CompositionMode_Clear)          # Zeilen und Ecke ausgespart
        p.setPen(QPen(Qt.transparent, 2.6, Qt.SolidLine, Qt.RoundCap))
        for y in (20, 26, 32):
            p.drawLine(QPointF(14, y), QPointF(28 if y != 32 else 23, y))
        p.drawLine(QPointF(25, 5), QPointF(25, 13)); p.drawLine(QPointF(25, 13), QPointF(33, 13))
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
    else:
        p.setPen(QPen(s, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.drawPath(blatt)
        p.drawLine(QPointF(25, 5), QPointF(25, 13)); p.drawLine(QPointF(25, 13), QPointF(33, 13))
    if n:
        p.setPen(Qt.NoPen); p.setBrush(s); p.drawEllipse(QRectF(31, 1, 12, 12))
    p.end()
    ic = QIcon(pm)
    ic.setIsMask(True)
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
        # Mitteilungen (0.1.8, Peter 19.12.): neue Dateien „zu prüfen“ und Fristen — wie bei Hazel; ein Klick öffnet die Ablage.
        # Die Menüleiste gibt es genau EINMAL (Dienst ODER Fenster), also kommt jede Mitteilung nur einmal.
        self._zu_pruefen = len(ablage.z.vorschlaege())
        self.tray.messageClicked.connect(lambda: self.aktion("ablage"))
        from PySide6.QtCore import QTimer
        self._fristen_uhr = QTimer(); self._fristen_uhr.timeout.connect(self.fristen_pruefen); self._fristen_uhr.start(10 * 60_000)
        QTimer.singleShot(20_000, self.fristen_pruefen)
        self.auffrischen()
        self.tray.show()

    def melden(self, titel: str, text: str) -> None:
        from PySide6.QtWidgets import QSystemTrayIcon
        try:
            self.tray.showMessage(titel, text, QSystemTrayIcon.Information, 10_000)
        except Exception:  # noqa: BLE001
            pass

    def fristen_pruefen(self) -> None:
        from . import ablage as ab
        try:
            neu = self.a.fristen_erinnern()
        except Exception:  # noqa: BLE001
            return
        if len(neu) == 1:
            self.melden("Frist", ab.frist_text(neu[0]))
        elif neu:
            self.melden("Fristen", f"{len(neu)} Fristen in den nächsten Tagen – z. B. " + ab.frist_text(neu[0]))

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
        n = int(s.get("vorschlaege") or 0)
        if n > getattr(self, "_zu_pruefen", n):
            neu = n - self._zu_pruefen
            self.melden("Protokoll KI", f"{neu} {'Dokument' if neu == 1 else 'Dokumente'} zu prüfen – hier klicken, um sie anzusehen.")
        self._zu_pruefen = n
        an = self.dienst_an_fn() and not self.a.pausiert()
        # liest die Ablage gerade, blinkt das Symbol (gefüllt ↔ Umriss), bis sie fertig ist (0.1.7, Peter 19.12.)
        arbeitet = bool(self.a.z.get("arbeitet", {}))
        self._blink = (not getattr(self, "_blink", False)) if arbeitet else False
        self.tray.setIcon(symbol_bild(s["vorschlaege"], an and not self._blink))
        if arbeitet and not getattr(self, "_blink_uhr", None):
            from PySide6.QtCore import QTimer
            self._blink_uhr = QTimer(); self._blink_uhr.timeout.connect(self.auffrischen); self._blink_uhr.start(600)
        elif not arbeitet and getattr(self, "_blink_uhr", None):
            self._blink_uhr.stop(); self._blink_uhr = None
        self.tray.setToolTip(("Protokoll KI läuft im Hintergrund" if an else "Protokoll KI · Ablage pausiert bzw. aus")
                             + (f" — liest gerade: {s['arbeitet']}" if s.get("arbeitet") else f" — {s['vorschlaege']} zu prüfen"))


def main_dienst() -> None:
    """Einstieg „--dienst“ (vom LaunchAgent): ohne Fenster, nur Menüleiste."""
    os.environ["PROTOKOLL_KI_DIENST"] = "1"            # Protokoll der Ablage: „Hintergrund“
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
        from .engine import PID_DATEI, PORT, anderes_abwarten
        if anderes_abwarten(PORT, PID_DATEI):      # das Fenster hat das Modell schon (oder lädt gerade) → kein zweites in den Arbeitsspeicher
            mit = Engine.mitbenutzen(laden().get("modell") or cfg.get("modell") or VORGABE_MODELL, PORT)
            if mit is not None:
                if zustand["engine"] is not None and zustand["engine"].bereit():
                    zustand["engine"].stoppen()
                return mit
        if zustand["engine"] is None:
            zustand["engine"] = Engine(laden().get("modell") or cfg.get("modell") or VORGABE_MODELL, plaetze=1, port=PORT_CHAT, pid_datei=PID_CHAT)
        e = zustand["engine"]
        zustand["zuletzt"] = time.time()      # VOR dem Start: sonst hält der Leerlauf-Wecker das gerade startende Modell an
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
        arbeitet = bool(a.z.get("arbeitet", {}).get("datei"))      # liest gerade eine Datei → nicht anhalten
        if (e is not None and e.bereit() and not e.startet() and not arbeitet
                and time.time() - zustand["zuletzt"] > LEERLAUF_S):
            e.stoppen()
        elif e is not None and e.bereit() and not e.startet() and not arbeitet:
            from .engine import PORT
            if Engine.mitbenutzen(e.modell_key, PORT) is not None:
                e.stoppen()                    # Fenster hat inzwischen selbst eins geladen → das eigene freigeben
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
