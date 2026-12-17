"""Aufnahme-Karte (Chat und „Neues Protokoll“): Quelle wählen, bei „Mikrofon + Ton des Macs“ die Pflicht-Bestätigung, dann die
Leiste mit rotem Punkt, Uhr und „Aufnahme beenden“; danach die Abschrift im Hintergrund. Texte wie im Klick-Dummy."""
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QPushButton, QRadioButton, QVBoxLayout

from .aufnahme import QUELLEN, AufnahmeFehler, dauer_text
from .aussehen import farbe, primaer, ton

ZUSTIMMUNG = ("<b>Alle Teilnehmer wurden informiert und sind einverstanden.</b> Ohne Zustimmung aller ist eine Aufnahme strafbar "
              "(§ 201 StGB).")
ERKLAERUNG = {"mic": "Raum oder Diktat – auch bei stummem Teams",
              "mac": "Teams, Zoom, Telefon am Mac – die App nimmt den Systemton direkt auf (einmalig Freigabe „Bildschirm- und "
                     "Systemaudioaufnahme“ in den Systemeinstellungen)"}


class _Bote(QObject):
    fertig = Signal(str, str, str, str)
    stand = Signal(str)


class AufnahmeKarte(QFrame):
    gestartet = Signal()
    fertig = Signal(str, str, str, str)          # Abschrift, Dauer, Quelle, Fehler
    abgebrochen = Signal()

    def __init__(self, nur_mikro_und_mac: bool = True, parent=None):
        super().__init__(parent)
        self.setObjectName("karte")
        self.rec = None
        self.hoerer_holen = None
        self.quelle = "mic"
        self.bote = _Bote(self); self.bote.fertig.connect(self._fertig); self.bote.stand.connect(lambda t: self.stand.setText(t))
        v = QVBoxLayout(self); v.setContentsMargins(12, 10, 12, 10)
        self.wahl = {}
        for k in ("mic", "mac"):
            r = QRadioButton(QUELLEN[k]); r.setChecked(k == "mic"); r.toggled.connect(lambda an, k=k: an and self._quelle(k))
            e = QLabel(ERKLAERUNG[k]); e.setWordWrap(True); ton(e, "leise")
            v.addWidget(r); v.addWidget(e); self.wahl[k] = r
        self.zust = QCheckBox(); self.zust_text = QLabel(ZUSTIMMUNG); self.zust_text.setWordWrap(True)
        self.zust_zeile = QFrame(); z = QHBoxLayout(self.zust_zeile); z.setContentsMargins(8, 6, 8, 6)
        z.addWidget(self.zust, 0, Qt.AlignTop); z.addWidget(self.zust_text, 1)
        self.zust_zeile.setStyleSheet(f"QFrame {{ background: {farbe('primaer_weich')}; border-radius: 8px; }}")
        self.zust.toggled.connect(self._knoepfe)
        v.addWidget(self.zust_zeile)
        k = QHBoxLayout()
        self.abbr = QPushButton("Abbrechen"); self.abbr.clicked.connect(self._abbrechen)
        self.start = QPushButton("● Aufnahme starten"); primaer(self.start); self.start.clicked.connect(self._starten)
        self.punkt = QLabel("●"); self.punkt.setStyleSheet(f"color:{farbe('rot')}; font-size:18px"); self.punkt.hide()
        self.uhr_text = QLabel(""); self.uhr_text.hide()
        self.stopp = QPushButton("Aufnahme beenden"); self.stopp.hide(); self.stopp.clicked.connect(self._beenden)
        self.stopp.setStyleSheet(f"QPushButton {{ background:{farbe('rot')}; color:white; border-radius:6px; padding:5px 12px; }}")
        for w in (self.abbr, self.start, self.punkt, self.uhr_text, self.stopp):
            k.addWidget(w)
        k.addStretch()
        v.addLayout(k)
        self.stand = QLabel(""); self.stand.setWordWrap(True); ton(self.stand, "leise"); v.addWidget(self.stand)
        self.uhr = QTimer(self); self.uhr.timeout.connect(self._ticken)
        self._quelle("mic")

    def vorbereiten(self, rec, hoerer_holen) -> None:
        self.rec, self.hoerer_holen = rec, hoerer_holen
        self.zust.setChecked(False); self.stand.setText(""); self._knoepfe()

    def laeuft(self) -> bool:
        return bool(self.rec and self.rec.laeuft)

    def _quelle(self, k: str) -> None:
        self.quelle = k
        self.zust_zeile.setVisible(k == "mac")
        self._knoepfe()

    def _knoepfe(self) -> None:
        self.start.setEnabled(not (self.quelle == "mac" and not self.zust.isChecked()))

    def _starten(self) -> None:
        """Erst die Mikrofon-Freigabe (Qt 6 verlangt die Abfrage, sonst kommt auf dem Mac nur Stille), dann aufnehmen."""
        try:
            from PySide6.QtCore import QMicrophonePermission
            from PySide6.QtWidgets import QApplication
            app, erlaubnis = QApplication.instance(), QMicrophonePermission()
            stand = app.checkPermission(erlaubnis)
            if stand == Qt.PermissionStatus.Undetermined:
                app.requestPermission(erlaubnis, self, lambda *_: self._starten()); return
            if stand == Qt.PermissionStatus.Denied:
                self.stand.setText("Das Mikrofon ist für Protokoll KI nicht freigegeben — Systemeinstellungen → Datenschutz & Sicherheit → "
                                   "Mikrofon."); return
        except Exception:  # noqa: BLE001 — ältere Qt ohne Rechte-Abfrage: einfach versuchen
            pass
        try:
            self.rec.starten(self.quelle, self.zust.isChecked())
        except AufnahmeFehler as ex:
            self.stand.setText(str(ex)); return
        for r in self.wahl.values():
            r.setEnabled(False)
        self.zust.setEnabled(False); self.start.hide(); self.abbr.hide()
        self.punkt.show(); self.uhr_text.show(); self.stopp.show(); self.uhr.start(500); self._ticken()
        self.stand.setText(QUELLEN[self.quelle])
        self.gestartet.emit()

    def _ticken(self) -> None:
        if self.rec and self.rec.laeuft:
            self.uhr_text.setText(dauer_text(self.rec.sekunden()))

    def _abbrechen(self) -> None:
        self.abgebrochen.emit()

    def _beenden(self) -> None:
        self.uhr.stop(); self.stopp.setEnabled(False)
        try:
            wav, dauer = self.rec.beenden()
        except AufnahmeFehler as ex:
            self._zurueck(); self.fertig.emit("", "", "", str(ex)); return
        quelle = QUELLEN[self.quelle]
        self.stand.setText("Abschrift läuft (Whisper, auf diesem Mac) …")

        def los():
            from .abschrift import abschreiben
            try:
                text = abschreiben(wav, self.hoerer_holen().hoeren_datei, "de", lambda t: self.bote.stand.emit(t))
                self.bote.fertig.emit(text, dauer_text(dauer), quelle, "" if text.strip() else "In der Aufnahme wurde keine Sprache erkannt.")
            except Exception as ex:  # noqa: BLE001
                self.bote.fertig.emit("", "", "", f"Abschrift ging nicht: {ex} — der Ton bleibt bis zum nächsten Versuch auf diesem Mac.")
        threading.Thread(target=los, daemon=True).start()

    def _fertig(self, text, dauer, quelle, fehler) -> None:
        self._zurueck()
        self.fertig.emit(text, dauer, quelle, fehler)

    def _zurueck(self) -> None:
        for r in self.wahl.values():
            r.setEnabled(True)
        self.zust.setEnabled(True); self.start.show(); self.abbr.show(); self.stopp.setEnabled(True)
        self.punkt.hide(); self.uhr_text.hide(); self.stopp.hide()
