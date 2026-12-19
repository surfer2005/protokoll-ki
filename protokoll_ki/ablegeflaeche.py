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
        v.addWidget(t); v.addWidget(u)
        self.setToolTip("Mails aus Apple Mail oder Outlook und Dateien aus dem Finder → Ablage (Mail als PDF, jeder Anhang einzeln). "
                        "Tonaufnahme (.m4a, .mp3, .wav …) → wird abgeschrieben und erscheint im Chat, dann „Protokoll erstellen“.")
        self._stil(False)

    def _stil(self, aktiv: bool) -> None:
        rand = farbe("primaer") if aktiv else farbe("linie_stark")
        grund = farbe("primaer_weich") if aktiv else "transparent"
        self.setStyleSheet(f"QFrame#ablegeflaeche {{ border: 2px dashed {rand}; border-radius: 10px; background: {grund}; }}"
                           f"QFrame#ablegeflaeche QLabel {{ color: {farbe('leise')}; background: transparent; border: none; }}")

    def dragEnterEvent(self, e):
        e.acceptProposedAction(); self._stil(True)

    def dragLeaveEvent(self, e):
        self._stil(False)

    def dropEvent(self, e):
        self._stil(False); e.acceptProposedAction()
        self.ablegen(e.mimeData())
