"""Fläche „Mail oder Datei hierher ziehen“ unten in der Seitenleiste (0.1.9, Peter 19.12.: „eigentlich sollte es in der Seitenleiste sein,
dass ich das einfach dahin ziehen kann“). Mails aus Apple Mail oder Outlook und Dateien aus dem Finder; abgelegt wird wie jedes Dokument
(Ablage → Verlauf, Rückgängig). Was beim Ablegen passiert, steht in AblageSeite.hineinziehen."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from .aussehen import farbe


class AblegeFlaeche(QFrame):
    def __init__(self, ablegen, eltern=None):
        super().__init__(eltern)
        self.ablegen = ablegen
        self.setAcceptDrops(True); self.setObjectName("ablegeflaeche")
        v = QVBoxLayout(self); v.setContentsMargins(10, 12, 10, 12); v.setSpacing(2)
        t = QLabel("Hierher ziehen"); t.setAlignment(Qt.AlignCenter); t.setStyleSheet("font-weight: 600;")
        u = QLabel("Mail, Datei oder Tonaufnahme"); u.setAlignment(Qt.AlignCenter); u.setWordWrap(True)   # schmale Leiste: umbrechen
        self.status = QLabel(""); self.status.setWordWrap(True); self.status.setObjectName("ablegestatus"); self.status.hide()
        v.addWidget(t); v.addWidget(u); v.addWidget(self.status)
        from PySide6.QtCore import QTimer
        self._aus = QTimer(self); self._aus.setSingleShot(True); self._aus.timeout.connect(self.status.hide)
        self.setToolTip("Mails aus Apple Mail oder Outlook und Dateien aus dem Finder → Ablage (Mail als PDF, jeder Anhang einzeln). "
                        "Tonaufnahme (.m4a, .mp3, .wav …) → wird abgeschrieben und erscheint im Chat, dann „Protokoll erstellen“.")
        self._stil(False)

    def _stil(self, aktiv: bool) -> None:
        rand = farbe("primaer") if aktiv else farbe("linie_stark")
        grund = farbe("primaer_weich") if aktiv else "transparent"
        self.setStyleSheet(f"QFrame#ablegeflaeche {{ border: 2px dashed {rand}; border-radius: 10px; background: {grund}; }}"
                           f"QFrame#ablegeflaeche QLabel {{ color: {farbe('leise')}; background: transparent; border: none; }}"
                           f"QFrame#ablegeflaeche QLabel#ablegestatus {{ color: {farbe('text')}; font-size: 11px; padding-top: 4px; }}")

    def zeigen(self, text: str) -> None:
        """Fortschritt und Ziel des zuletzt Hineingezogenen (bleibt 60 s stehen, solange nichts Neues kommt)."""
        self.status.setText(text); self.status.show(); self.status.setToolTip(text)
        self._aus.start(60_000)

    def dragEnterEvent(self, e):
        e.acceptProposedAction(); self._stil(True)

    def dragLeaveEvent(self, e):
        self._stil(False)

    def dropEvent(self, e):
        self._stil(False); e.acceptProposedAction()
        self.ablegen(e.mimeData())
