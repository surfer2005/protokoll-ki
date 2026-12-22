"""Das Fenster der App „Protokoll KI“: Seitenleiste Chat · Protokolle · Ablage · Scannen · Neues Protokoll · Vorlagen · Namen,
darunter die Gespräche, ganz unten Einstellungen (Klick-Dummy „Protokoll KI“, 17.12.). Keine Verbindung zu KAI.

Start mit „--dienst“ → Hintergrunddienst der Ablage (dienst.py, ohne Fenster)."""
import json
import sys
import threading
import time

from PySide6.QtCore import QFileSystemWatcher, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QMessageBox, QSystemTrayIcon, QVBoxLayout, QWidget

from . import __version__, autostart, netzwache
from .ablage_dienst import Ablage, Beobachter
from .aussehen import anwenden as aussehen_anwenden
from .chatfenster import ChatFenster
from .einstellungen import MODELLE, ORDNER, VORGABE_MODELL, laden, speichern
from .engine import PID_DATEI, PORT, Engine
from .heimnetz import HeimnetzDienst
from .lader import Lader
from .modellliste import ModellListe
from .ui_gemeinsam import Hauptbereich, seite
from .seite_einstellungen import rollen
from .einrichtung import so_gehts_seite
from .werkbank import Werkbank

NAV = {"de": {"chat": "Chat", "liste": "Protokolle", "ablage": "Ablage", "scan": "Scannen", "neu": "Protokoll", "vorlagen": "Vorlagen",
              "namen": "Namen", "hilfe": "So geht's", "einstellungen": "Einstellungen"},
       "en": {"chat": "Chat", "liste": "Minutes", "ablage": "Filing", "scan": "Scan", "neu": "Minutes", "vorlagen": "Templates",
              "namen": "Names", "hilfe": "How to", "einstellungen": "Settings"}}
SYMBOL = {"chat": "chat", "liste": "protokoll", "ablage": "ablage", "scan": "scannen", "neu": "neu", "vorlagen": "vorlage", "namen": "namen",
          "hilfe": "hilfe", "einstellungen": "einstellungen"}


class Bote(QObject):
    meldung = Signal(str)


class Fenster(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Protokoll KI")
        self.resize(1240, 820)
        self.cfg = laden()
        self.bote = Bote(); self.bote.meldung.connect(self.melden)
        netzwache.einrichten([])
        from .macos import ram_gb
        self.ram = ram_gb()
        self._engine = None
        self._engine_sperre = threading.RLock()
        self._sprecher_sperre = threading.Lock()
        self.lader = Lader()
        try:
            from .abschrift import reste_aufraeumen
            reste_aufraeumen(ORDNER / "aufnahmen")
        except OSError:
            pass
        self.werkbank = Werkbank(ORDNER, lambda: self.cfg, self.engine_gestartet, ocr_kaesten=self._ocr_kaesten, melden=self.bote.meldung.emit)
        self.ablage = Ablage(ORDNER / "ablage", modell_holen=self.engine_gestartet, ocr=self._ocr, melden=self.bote.meldung.emit, ocr_kaesten=self._ocr_kaesten,
                             wer=self.cfg.get("verfasser", ""))
        from .macos import cloud_laden
        self.ablage.cloud_holen = cloud_laden       # nur in der Cloud liegende Dateien selbst holen (wie Hazel)
        self.beobachter = Beobachter(self.ablage)
        self.zugang = HeimnetzDienst(self.cfg, engine_holen=self.engine_holen, sprecher_holen=self.sprecher_holen,
                                     hoerer_holen=self.hoerer_holen, ram_gb=self.ram, melden=self.bote.meldung.emit, werkbank=self.werkbank)
        self._bauen()
        self.zugang.anwenden()
        self.stand_unten()
        self._beobachten_wenn_noetig()
        self._modell_vorladen()
        self.leiste = None
        self._menueleiste()
        w = QFileSystemWatcher([str(ORDNER)]); w.directoryChanged.connect(lambda _p: self._oeffnen_wunsch()); self._w = w
        autostart.nachziehen()
        if autostart.dienst_an():
            try:
                autostart.dienst_setzen(True)          # Pfad der App nachziehen (verschoben/neue Fassung)
            except OSError:
                pass

    # ---------- Modelle ----------
    def _modell_vorladen(self):
        """Einstellungen → Allgemein → „Modell beim Start der App laden“ (Vorgabe an, Peter 17.12.): im Hintergrund starten, damit die erste
        Antwort nicht auf „Modell wird vorbereitet …“ wartet. Liegt das Modell noch nicht auf dem Mac, passiert nichts (kein Download)."""
        if self.cfg.get("modell_beim_start", True) is False:
            return
        def los():
            from . import modelle
            try:
                e = self.engine_holen()
                if not modelle.auf_dem_mac(f"llm:{e.modell_key}"):
                    return                                  # noch nicht geladen → nichts melden, der Chat sagt es beim Senden
                self.engine_gestartet()
            except Exception as ex:  # noqa: BLE001 — Vorladen ist nur Bequemlichkeit; der Chat startet sonst beim ersten Senden
                self.bote.meldung.emit(f"Modell nicht vorgeladen: {ex}")
        threading.Thread(target=los, name="modell-vorladen", daemon=True).start()

    # ---------- Modelle ----------
    def engine_holen(self):
        with self._engine_sperre:
            key = self.cfg.get("modell") or VORGABE_MODELL
            if key not in MODELLE:
                key = VORGABE_MODELL
            if self._engine is None or self._engine.modell_key != key:
                if self._engine:
                    self._engine.stoppen()
                self._engine = Engine(key, melden=self.bote.meldung.emit, port=PORT, pid_datei=PID_DATEI)
            return self._engine

    def engine_gestartet(self):
        e = self.engine_holen()
        if not e.bereit():
            from . import modelle
            if not modelle.auf_dem_mac(f"llm:{e.modell_key}"):
                raise RuntimeError(f"{e.modell_name} liegt noch nicht auf diesem Mac — unter Einstellungen → Allgemein → Modelle laden.")
            e.starten()
        return e

    def hoerer_holen(self):
        if not getattr(self, "_hoerer", None):
            from .hoerer import Hoerer
            self._hoerer = Hoerer()
        return self._hoerer

    def sprecher_holen(self):
        with self._sprecher_sperre:
            if not getattr(self, "_sprecher", None):
                from .sprecher_wahl import SprecherWahl
                self._sprecher = SprecherWahl(self.cfg, self.hoerer_holen, ram_gb=self.ram, melden=self.bote.meldung.emit)
            return self._sprecher

    @staticmethod
    def _ocr(png: bytes) -> str:
        from .seite import texterkennung
        return texterkennung(png)

    @staticmethod
    def _ocr_kaesten(roh: bytes):
        from .seite import texterkennung_kaesten
        return texterkennung_kaesten(roh)

    def aufnahme_bauen(self):
        from .aufnahme import Aufnahme, qt_mikrofon
        from . import macos
        return Aufnahme(ORDNER / "aufnahmen", qt_mikrofon(self), macos.systemton_starten if macos.IST_MAC else None)

    def benutzt_von(self, mid: str) -> list[str]:
        wer = []
        if mid == f"llm:{self.cfg.get('modell') or VORGABE_MODELL}":
            wer += ["Chat", "Protokolle", "Ablage"]
        # Nur was wirklich gebraucht wird, sperrt „Entfernen“ (0.1.7, Peter 19.12.: „ich kann nirgendwo etwas entfernen“ — vorher
        # galt JEDES Qwen-Modell als „Vorlesen“ und Whisper als „Abschrift“, also war nichts entfernbar). Whisper und „schnell“
        # sind freiwillig (fehlen sie, gibt es kein Diktat bzw. liest das große Modell vor); der Stimmentwurf wird nur gebraucht,
        # solange die Männerstimme noch nicht auf dem Mac liegt (seit 0.1.7 liegt sie der App bei).
        from . import sprecher_wahl
        if mid in sprecher_wahl.braucht():
            wer.append("Vorlesen")
        return wer

    def _begruessung(self):
        from .meine_angaben import angaben, begruessung
        self.haupt.begruessung.setText(begruessung(angaben(self.cfg)))

    def _angaben_neu(self):
        from .meine_angaben import angaben
        self._begruessung()
        wer = self.cfg.get("verfasser", "")                  # Name im Ablage-Verlauf („von …“) sofort, nicht erst nach Neustart
        if wer:
            self.ablage.wer = wer
            if hasattr(self, "ablage_seite"):
                self.ablage_seite.wer = wer
        try:
            self.werkbank.namen.ich_setzen(angaben(self.cfg))
        except Exception as ex:  # noqa: BLE001
            from . import fehlerprotokoll
            fehlerprotokoll.ausnahme("Ich-Eintrag der Namensliste", ex)
        if hasattr(self, "namen"):
            self.namen.zeichnen()

    # ---------- Aufbau ----------
    def _bauen(self):
        sp = self.cfg.get("sprache") or "de"
        n = NAV.get(sp, NAV["de"])
        self.haupt = Hauptbereich("")
        self.chat = ChatFenster(self.engine_holen, self.hoerer_holen, self.sprecher_holen, self.cfg, speichern,
                                werkbank=self.werkbank, ablage_holen=lambda: self.ablage, aufnahme_bauen=self.aufnahme_bauen)
        from .seite_ablage import AblageSeite
        from .seite_einstellungen import EinstellungenSeite
        from .seite_kleine import NamenSeite, ScanSeite, VorlagenSeite
        from .seite_protokolle import NeuesProtokoll, ProtokollListe
        self.liste = ProtokollListe(self.werkbank, lambda: self.cfg)
        self.neu = NeuesProtokoll(self.werkbank, lambda: self.cfg, speichern, self.engine_holen, self.hoerer_holen, self.aufnahme_bauen)
        self.ablage_seite = AblageSeite(self.ablage, self.cfg.get("verfasser", ""))
        self.scan = ScanSeite(self.werkbank, self.zugang)
        self.vorlagen = VorlagenSeite(self.werkbank)
        self.namen = NamenSeite(self.werkbank)
        self.modellliste = ModellListe(self.lader, self.benutzt_von, self.ram)
        self.einst = EinstellungenSeite(self.cfg, speichern, self.zugang, self.modellliste, self.chat.einstellungen_neu)
        self.seiten = {}
        for key, w, unten in (("chat", seite("", "", self.chat, rollen=False, breite=1100), False),
                              ("liste", seite(n["liste"], "", self.liste, rollen=False, breite=1100), False),
                              ("ablage", seite(n["ablage"], "", self.ablage_seite, rollen=False, breite=1000), False),
                              ("scan", seite(n["scan"], "", self.scan, breite=1000), False),
                              ("neu", seite(n["neu"], "", self.neu, rollen=False, breite=1300), False),
                              ("vorlagen", seite(n["vorlagen"], "", self.vorlagen, rollen=False), False),
                              ("namen", seite(n["namen"], "", self.namen, rollen=False), False),
                              ("hilfe", seite(n["hilfe"], "", so_gehts_seite(), breite=900), True),
                              ("einstellungen", seite(n["einstellungen"], "", self.einst, rollen=False, breite=1000), True)):
            self.seiten[key] = self.haupt.addTab(w, n[key], SYMBOL[key], unten=unten)
        self.haupt.zusatz(self.chat.liste)
        # „Neues Protokoll“ (Formular) gibt es nicht mehr als Menüpunkt (0.1.10, Peter 19.12.: „versteht mein Chef gar nicht“) — ein Protokoll
        # entsteht im Chat; die Seite dient nur noch zum Prüfen und Freigeben eines geöffneten Protokolls
        _l, _z, _s = self.haupt._seiten[self.seiten["neu"]]; _l.item(_z).setHidden(True); self.haupt.nav_hoehe()
        # Chat in der Seitenleiste angeklickt → immer zur Seite „Chat“ springen, egal wo man gerade ist (Peter 17.12.)
        self.chat.liste.oeffnen.connect(lambda _gid: self.zeigen("chat")); self.chat.liste.neu.connect(lambda: self.zeigen("chat"))
        self.haupt.modus_gewaehlt.connect(self.aussehen)
        self.unten = QLabel(""); self.unten.setObjectName("marke_klein")
        self.setCentralWidget(self.haupt)
        # Verbindungen der Seiten
        self.chat.entwurf_oeffnen.connect(lambda pid: (self.neu.herkunft_setzen("chat"), self.neu.oeffnen(pid), self.zeigen("neu")))
        self.chat.versand_oeffnen.connect(lambda pid, weg: (self.neu.herkunft_setzen("chat"), self.neu.oeffnen(pid, weg), self.zeigen("neu")))
        self.liste.oeffnen.connect(lambda pid: (self.neu.herkunft_setzen(None), self.neu.oeffnen(pid), self.zeigen("neu")))
        self.liste.neu.connect(lambda: self.zeigen("chat"))                 # „Neues Protokoll“ → im Chat (0.1.10)
        self.neu.zum_chat.connect(lambda: (self.neu.herkunft_setzen(None), self.zeigen("chat")))
        self.neu.zur_liste.connect(lambda: self.zeigen("liste"))
        i_abl = self.einst.reiter.addTab(rollen(self.ablage_seite.einrichtung), "Ablage")   # „Allgemein“ steht vorn (Peter 20.12.)
        self.ablage_seite.eingaenge_geaendert.connect(self._beobachten_wenn_noetig)
        self.scan.zu_einstellungen.connect(lambda: (self.zeigen("einstellungen"), self.einst.reiter.setCurrentIndex(next(i for i in range(self.einst.reiter.count()) if self.einst.reiter.tabText(i) == "Browser-Zugang"))))
        self.einst.aussehen_gewaehlt.connect(self.aussehen)
        self.einst.sprache_gewaehlt.connect(self.sprache)
        self.einst.zugang_geaendert.connect(self._zugang_neu)
        self.einst.dienst_geaendert.connect(lambda _an: (self._beobachten_wenn_noetig(), self._menueleiste()))
        self.einst.modell_geaendert.connect(lambda: self.engine_holen())
        # Meine Angaben (0.1.13): Begrüßung oben in der Seitenleiste, Klick → Einstellungen → Allgemein → Meine Angaben; der eigene
        # Eintrag „Ich“ in der Namensliste kommt von dort
        self.namen.zu_meinen_angaben.connect(lambda: (self.zeigen("einstellungen"), self.einst.meine_angaben_zeigen()))
        self.haupt.begruessung_geklickt.connect(lambda: (self.zeigen("einstellungen"), self.einst.meine_angaben_zeigen()))
        self.einst.angaben_geaendert.connect(self._angaben_neu)
        self._gruss_takt = QTimer(self); self._gruss_takt.setInterval(10 * 60 * 1000); self._gruss_takt.timeout.connect(self._begruessung)
        self._gruss_takt.start(); self._angaben_neu()
        self.lader.fertig.connect(lambda *_a: (self.einst.modelle_fuellen(), self.chat.nachholen_anbieten()))
        self.aussehen(self.cfg.get("aussehen", "system"), speichern_=False)
        # Ins ganze Fenster ziehen (0.1.8): Mails und Dateien → Ablage; dazu die Fläche in der Seitenleiste (0.1.9, Peter 19.12.)
        self.setAcceptDrops(True)
        from .ablegeflaeche import AblegeFlaeche
        self.ablegeflaeche = AblegeFlaeche(self.ablegen)
        self.ablage_seite.fortschritt.connect(self.ablegeflaeche.zeigen)
        self.haupt.unten_zusatz(self.ablegeflaeche)
        # Einrichtung beim ersten Start (0.1.8): noch kein Eingangsordner und nicht „Später“ gewählt
        if QApplication.platformName() != "offscreen" and not self.ablage.z.eingaenge() and not self.cfg.get("einrichtung_spaeter"):
            QTimer.singleShot(700, self.erste_einrichtung)
        self._aufnahme_uhr = QTimer(self); self._aufnahme_uhr.timeout.connect(self.aufnahme_pruefen); self._aufnahme_uhr.start(1000)
        self._dienst_uhr = QTimer(self); self._dienst_uhr.timeout.connect(self._beobachten_pruefen); self._dienst_uhr.start(30_000)
        QTimer.singleShot(1500, self.chat.nachholen_anbieten)      # Aufnahmen ohne Abschrift (z. B. Whisper fehlte) gleich anbieten

    def erste_einrichtung(self):
        from .einrichtung import ErsteEinrichtung, anwenden
        d = ErsteEinrichtung(self)
        if d.exec() != ErsteEinrichtung.Accepted:
            self.cfg["einrichtung_spaeter"] = True; speichern(self.cfg); return
        try:
            anwenden(self.ablage, d.werte(), autostart.dienst_setzen)
        except Exception as ex:  # noqa: BLE001
            QMessageBox.warning(self, "Einrichten", str(ex)); return
        self.einst.dienst_sch.setChecked(autostart.dienst_an())
        self._beobachten_wenn_noetig(); self._menueleiste(); self.ablage_seite.auffrischen(); self.zeigen("ablage")

    def dragEnterEvent(self, e):
        e.acceptProposedAction()

    def dropEvent(self, e):
        self.ablegen(e.mimeData())

    def ablegen(self, mime) -> None:
        """Hineingezogen (Seitenleiste oder Fenster): Tondateien → Chat (Abschrift, dann „Protokoll erstellen“, 0.1.10), alles andere → Ablage."""
        from pathlib import Path
        ton = [Path(u.toLocalFile()) for u in (mime.urls() if mime.hasUrls() else [])
               if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in self.chat.TONDATEIEN]
        if ton:
            self.zeigen("chat")
            self.ablegeflaeche.zeigen(f"⟳ {ton[0].name} wird abgeschrieben → Chat")
            self.chat.tondatei_abschreiben(ton[0])
            return
        self.zeigen("ablage"); self.ablage_seite.hineinziehen(mime)

    def zeigen(self, key: str):
        self.haupt.setCurrentIndex(self.seiten[key])

    def melden(self, text: str):
        self.statusBar().showMessage(text, 8000)

    def aussehen(self, modus: str, speichern_=True):
        name = aussehen_anwenden(QApplication.instance(), modus)
        self.haupt.symbole_auffrischen(modus)
        self.chat.aussehen_auffrischen()
        self.neu.stepper_zeichnen()
        if getattr(self, 'ablegeflaeche', None):
            self.ablegeflaeche._stil(False)
        if speichern_:
            self.cfg["aussehen"] = modus; speichern(self.cfg)
        return name

    def sprache(self, sp: str):
        n = NAV.get(sp, NAV["de"])
        for key, i in self.seiten.items():
            liste, zeile, _s = self.haupt._seiten[i]
            liste.item(zeile).setText(n[key])
        self.melden("Sprache umgestellt (Menü sofort; die übrigen Texte sind in dieser Fassung noch Deutsch).")

    def _zugang_neu(self):
        self.zugang.anwenden()
        self.einst.browser_zeichnen(); self.stand_unten()

    def aufnahme_pruefen(self):
        """Läuft irgendwo eine Aufnahme (Chat oder „Neues Protokoll“), steht das unten links rot — auch wenn man die Seite gewechselt hat
        (0.1.7, Peter 19.12.: das Mikrofon blieb an, und niemand sah warum)."""
        from .aufnahme_ui import AufnahmeKarte
        lauf = [k for k in self.findChildren(AufnahmeKarte) if k.laeuft()]
        diktat = bool(getattr(self.chat, "aufnahme", None))
        if lauf or diktat:
            self._aufnahme_an = True
            self.haupt.stand_setzen("● Aufnahme läuft – Mikrofon an" if lauf else "● Diktat läuft – Mikrofon an", "#B5432F")
            return
        # Ablage arbeitet (Fenster ODER Hintergrunddienst — gleiche Dateien): unten links „⟳ Ablage liest …“, auf jeder Seite
        try:
            ar = self.ablage.z.get("arbeitet", {})
        except Exception:  # noqa: BLE001
            ar = {}
        import time as _t
        if ar and _t.time() - ar.get("seit", 0) < 600:
            self._aufnahme_an = True
            punkte = "." * (int(_t.time()) % 3 + 1)
            self.haupt.stand_setzen((f"⟳ Ablage liest: {ar['datei']}" if ar.get("datei") else f"⟳ Ablage sieht durch: {ar.get('eingang', '')}") + punkte,
                                    "#1F6E5C")
        elif getattr(self, "_aufnahme_an", False):
            self._aufnahme_an = False; self.stand_unten()

    def stand_unten(self):
        an = self.zugang.laeuft()
        self.haupt.stand_setzen(f"Version {__version__} · Browser-Zugang {'an' if an else 'aus'}", "#2e7d5b" if an else "#8a8f8c")

    # ---------- Ablage ----------
    def _beobachten_wenn_noetig(self):
        """Läuft der Hintergrunddienst, beobachtet ER die Eingänge; sonst das Fenster, solange es offen ist. Maßgeblich ist, ob er
        WIRKLICH läuft (dienst.lock), nicht nur die Einstellung — sonst beobachtete niemand. Laufen kurz beide, liest trotzdem jede Datei
        nur einer (inarbeit.json in der Ablage)."""
        dienst = autostart.dienst_an() and autostart.dienst_laeuft(ORDNER)
        if dienst:
            self.beobachter.anhalten()
        else:
            self.beobachter.starten()
        self._fenster_beobachtet = not dienst

    def _beobachten_pruefen(self):
        """Jede halbe Minute: Dienst abgestürzt bzw. wieder da → Beobachten übernehmen bzw. abgeben (nur beim Wechsel)."""
        dienst = autostart.dienst_an() and autostart.dienst_laeuft(ORDNER)
        if dienst == getattr(self, "_fenster_beobachtet", not dienst):
            self._beobachten_wenn_noetig()
            if not dienst:
                self.ablage.melden("Hintergrunddienst läuft nicht – das Fenster beobachtet die Eingänge")

    def _menueleiste(self):
        """Symbol in der Menüleiste: nur, solange der Dienst aus ist (sonst zeigt der Dienst seines)."""
        from .dienst import Menueleiste
        if self.leiste:
            self.leiste.tray.hide(); self.leiste = None
        if autostart.dienst_an() or not QSystemTrayIcon.isSystemTrayAvailable():
            return

        def aktion(akt):
            if akt == "einschalten":
                autostart.dienst_setzen(True); self.einst.dienst_sch.setChecked(True); self._beobachten_wenn_noetig(); self._menueleiste(); return
            self.showNormal(); self.raise_(); self.activateWindow()
            self.zeigen({"chat": "chat", "einst": "einstellungen"}.get(akt, akt))
        self.leiste = Menueleiste(self.ablage, autostart.dienst_an, aktion, self)

    def _oeffnen_wunsch(self):
        f = ORDNER / "oeffnen.json"
        try:
            d = json.loads(f.read_text("utf-8"))
        except (OSError, ValueError):
            return
        if time.time() - float(d.get("zeit") or 0) > 30:
            return
        f.unlink(missing_ok=True)
        if d.get("seite") in self.seiten:
            self.showNormal(); self.raise_(); self.activateWindow(); self.zeigen(d["seite"])

    def closeEvent(self, e):
        """Fenster zu: mit Browser-Zugang läuft die App im Hintergrund weiter (sonst kämen Kollegen nicht mehr hinein), sonst Ende."""
        if self.zugang.laeuft():
            e.ignore(); self.hide()
            if self.leiste:
                self.leiste.tray.showMessage("Protokoll KI", "Läuft weiter für den Browser-Zugang (Symbol oben in der Menüleiste).",
                                             QSystemTrayIcon.Information, 3000)
            return
        self.beenden()
        e.accept()

    def beenden(self):
        self.beobachter.stoppen()
        self.zugang.stoppen()
        for x in (self._engine, getattr(self, "_hoerer", None), getattr(self, "_sprecher", None)):
            try:
                if x:
                    x.stoppen()
            except Exception:  # noqa: BLE001
                pass
        QApplication.instance().quit()


def main():
    if "--bilder" in sys.argv:                     # Bau-Prüfung (0.1.10): jede Seite als Bild, hell und dunkel
        i = sys.argv.index("--bilder")
        ziel = sys.argv[i + 1] if i + 1 < len(sys.argv) else "bilder"
        app = QApplication(sys.argv[:1])
        f = Fenster(); f.resize(1440, 900); f.show()
        from .bilder import alle
        from pathlib import Path as _P
        QTimer.singleShot(1500, lambda: (print("Bilder:", len(alle(app, f, _P(ziel)))), f.beenden()))
        app.exec()
        return
    if "--tests" in sys.argv:                      # Bau-Prüfung (21.12.): ALLE Prüfungen gegen die GEBAUTE App (Datendateien, versteckte Module)
        import os as _os
        from pathlib import Path as _P
        _os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import pytest
        wurzel = _P(getattr(sys, "_MEIPASS", _P(__file__).resolve().parents[1]))
        sys.exit(pytest.main([str(wurzel / "tests"), "-q", "-p", "no:cacheprovider", "-p", "no:timeout", "--rootdir", str(wurzel)]))
    if "--freigabe-pruefen" in sys.argv:           # Bau-Prüfung (21.12.): Freigeben → PDF/Word im Speicherort → Versand mit Anhang
        # 0.1.13: nie stumm — jede Zeile sofort ausgeben, bei Absturz den Stapel (faulthandler), bei Fehler die Ursache
        import faulthandler
        import traceback as _tb
        for strom in (sys.stdout, sys.stderr):
            try:
                strom.reconfigure(line_buffering=True)
            except Exception:  # noqa: BLE001
                pass
        faulthandler.enable(all_threads=True)
        i = sys.argv.index("--freigabe-pruefen")
        ziel = sys.argv[i + 1] if i + 1 < len(sys.argv) else "bilder-freigabe"
        print("Freigabe-Prüfung: Start", __version__, flush=True)
        ergebnis = []
        try:
            app = QApplication(sys.argv[:1])
            f = Fenster(); f.resize(1440, 900); f.show()
            print("Freigabe-Prüfung: Fenster da", flush=True)
            from .pruefung_freigabe import pruefen
            from pathlib import Path as _P
        except BaseException:  # noqa: BLE001
            print("Freigabe-Prüfung: FEHLER beim Start", flush=True); _tb.print_exc(file=sys.stdout); sys.stdout.flush(); sys.exit(1)

        def lauf():
            try:
                ergebnis.append(pruefen(app, f, _P(ziel)))
            except BaseException:  # noqa: BLE001
                print("Freigabe-Prüfung: FEHLER (Ausnahme)", flush=True); _tb.print_exc(file=sys.stdout); ergebnis.append(False)
            finally:
                try:
                    f.beenden()
                except BaseException:  # noqa: BLE001
                    print("Freigabe-Prüfung: FEHLER beim Beenden", flush=True); _tb.print_exc(file=sys.stdout)
                app.quit()
        QTimer.singleShot(1500, lauf)
        app.exec()
        if not ergebnis:
            print("Freigabe-Prüfung: FEHLER – Programm endete, bevor die Prüfung lief", flush=True)
        elif not ergebnis[0]:
            print("Freigabe-Prüfung: FEHLER (siehe oben)", flush=True)
        sys.stdout.flush()
        sys.exit(0 if ergebnis and ergebnis[0] else 1)
    if "--update-pruefen" in sys.argv:             # Bau-Prüfung (Peter 19.12.): erreicht „Nach neuer Version suchen“ GitHub in der FERTIGEN App?
        from .aktualisieren import neueste
        print("Update-Prüfung: ok", neueste()["version"])
        return
    if "--dienst" in sys.argv:
        from .dienst import main_dienst
        main_dienst()
        return
    if "--pruefen" in sys.argv:                    # Start-Prüfung im Build: Fenster aufbauen, sofort beenden
        app = QApplication(sys.argv[:1])
        f = Fenster(); f.show()
        QTimer.singleShot(1500, lambda: (f.beenden()))
        app.exec()
        print("Start-Prüfung: ok")
        return
    from . import fehlerprotokoll
    fehlerprotokoll.einrichten()          # 0.1.13: unerwartete Fehler aufzeichnen (Einstellungen → Allgemein → Fehler)
    app = QApplication(sys.argv)
    app.setApplicationName("Protokoll KI")
    app.setQuitOnLastWindowClosed(False)
    f = Fenster(); f.show()
    if "--seite" in sys.argv:
        i = sys.argv.index("--seite")
        if i + 1 < len(sys.argv) and sys.argv[i + 1] in f.seiten:
            f.zeigen(sys.argv[i + 1])
    app.exec()
