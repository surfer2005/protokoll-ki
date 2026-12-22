"""Kleine Bausteine der Oberfläche (aus KAI KI): Ein/Aus-Schalter, Fluss-Anordnung, Adressfeld, Plakette, QR-Bild.
Farben nur über aussehen.py — hell und dunkel."""
from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QAbstractButton, QBoxLayout, QButtonGroup, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLayout, QLineEdit, QMessageBox, QPushButton, QSizePolicy, QSpinBox,
                               QVBoxLayout, QWidget)

from . import heimnetz
from .aussehen import FARBEN, aktuell, farbe, kein_wischen, primaer, ton
from .heimnetz_qr import QrFehler, qr_matrix


class Schalter(QAbstractButton):
    """Ein/Aus-Schalter wie im Dummy (38 × 22): grün = an. Gezeichnet mit den Farben des aktuellen Modus."""

    def __init__(self, text_fuer_vorlese: str = "", parent=None):
        super().__init__(parent)
        self.setCheckable(True); self.setCursor(Qt.PointingHandCursor); self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(text_fuer_vorlese); self.setToolTip(text_fuer_vorlese)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(40, 24)

    def minimumSizeHint(self) -> QSize:
        return QSize(40, 24)

    def paintEvent(self, _e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(1, 1, 38, 22)
        an = self.isChecked()
        bahn = QColor(farbe("primaer") if an else farbe("linie_stark"))
        if not self.isEnabled():
            bahn.setAlphaF(0.45)
        p.setPen(Qt.NoPen); p.setBrush(bahn); p.drawRoundedRect(r, 11, 11)
        f = FARBEN[aktuell()["name"]]
        knopf = QColor(f.get("schalterknopf") or (f["flaeche"] if aktuell()["name"] == "hell" else f["text"]))
        p.setBrush(knopf)
        p.drawEllipse(QRectF(r.x() + (19 if an else 3), r.y() + 3, 16, 16))
        if self.hasFocus():
            p.setPen(QColor(farbe("primaer"))); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r.adjusted(-1, -1, 1, 1), 12, 12)
        p.end()


class Spalten(QWidget):
    """Teile als Spalten nebeneinander; reicht die Breite dafür nicht, untereinander (0.1.14, Briefpapier — Rückmeldung 22.12.: „rechts nicht
    so sauber formatiert“, die Karte ragte über den Fensterrand). Die Mindestbreite ist die der breitesten Spalte, nie die Summe — so
    erzwingt die Reihe nie eine Seite, die breiter als das Fenster ist."""

    def __init__(self, abstand: int = 24, parent=None):
        super().__init__(parent)
        self._l = QBoxLayout(QBoxLayout.LeftToRight, self); self._l.setContentsMargins(0, 0, 0, 0); self._l.setSpacing(abstand)
        self._teile: list[QWidget] = []

    def dazu(self, w: QWidget, dehnen: int = 0) -> QWidget:
        self._l.addWidget(w, dehnen, Qt.AlignTop); self._teile.append(w)
        return w

    def nebeneinander(self) -> bool:
        return self._l.direction() == QBoxLayout.LeftToRight

    def noetig(self) -> int:
        """Breite, ab der die Spalten nebeneinander passen."""
        breiten = [max(w.minimumSizeHint().width(), w.minimumWidth()) for w in self._teile if not w.isHidden()]
        return sum(breiten) + self._l.spacing() * max(0, len(breiten) - 1)

    def minimumSizeHint(self) -> QSize:
        breit = max((max(w.minimumSizeHint().width(), w.minimumWidth()) for w in self._teile if not w.isHidden()), default=0)
        return QSize(breit, self._l.minimumSize().height())

    def anordnen(self, breite: int) -> None:
        richtung = QBoxLayout.LeftToRight if breite >= self.noetig() else QBoxLayout.TopToBottom
        if richtung != self._l.direction():
            self._l.setDirection(richtung); self.updateGeometry()

    def resizeEvent(self, e):
        self.anordnen(e.size().width())
        super().resizeEvent(e)


class Fluss(QLayout):
    """Elemente nebeneinander; was nicht mehr in die Zeile passt, rückt in die nächste (wie das „Flow Layout“-Beispiel von Qt). Für die
    Adresse im Heimnetz: Bonjour-Name „oder“ IP in einer Zeile, bei einem langen Rechnernamen bzw. schmalem Fenster die IP darunter."""

    def __init__(self, eltern=None, abstand: int = 6):
        super().__init__(eltern)
        self._teile = []; self.abstand = abstand; self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:
        self._teile.append(item)

    def count(self) -> int:
        return len(self._teile)

    def itemAt(self, i):
        return self._teile[i] if 0 <= i < len(self._teile) else None

    def takeAt(self, i):
        return self._teile.pop(i) if 0 <= i < len(self._teile) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, breite: int) -> int:
        return self._ordnen(QRect(0, 0, breite, 0), nur_rechnen=True)

    def setGeometry(self, r) -> None:
        super().setGeometry(r)
        self._ordnen(r, nur_rechnen=False)

    def sizeHint(self) -> QSize:
        sichtbar = [t for t in self._teile if not t.isEmpty()]
        if not sichtbar:
            return QSize(0, 0)
        return QSize(sum(t.sizeHint().width() for t in sichtbar) + self.abstand * (len(sichtbar) - 1),
                     max(t.sizeHint().height() for t in sichtbar))

    def minimumSize(self) -> QSize:
        s = QSize(0, 0)
        for t in self._teile:
            if not t.isEmpty():
                s = s.expandedTo(t.minimumSize())
        return s

    def _ordnen(self, r, nur_rechnen: bool) -> int:
        x, y, zeile = r.x(), r.y(), 0
        for t in self._teile:
            if t.isEmpty():                                   # ausgeblendet (z. B. keine IP)
                continue
            hint = t.sizeHint(); b = min(hint.width(), max(r.width(), t.minimumSize().width()))
            if x > r.x() and x + b > r.x() + r.width():
                x = r.x(); y += zeile + self.abstand; zeile = 0
            if not nur_rechnen:
                t.setGeometry(QRect(QPoint(x, y), QSize(b, hint.height())))
            x += b + self.abstand; zeile = max(zeile, hint.height())
        return y + zeile - r.y()


class AdressFeld(QLineEdit):
    """Adresse im Heimnetz (nur lesen): so breit wie die Adresse, solange die Seite Platz hat — sonst schmaler, der Text lässt sich im
    Feld verschieben und steht ganz im Hinweis (0.1.35: lange Rechnernamen, z. B. 67 Zeichen auf dem GitHub-Mac, machten die ganze
    Einstellungsseite breiter als das Fenster)."""

    def sizeHint(self) -> QSize:
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 40, super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return QSize(min(180, self.sizeHint().width()), super().minimumSizeHint().height())


def ton_normal(w) -> None:
    """Ton zurücknehmen (normale Schriftfarbe)."""
    w.setProperty("ton", None); w.style().unpolish(w); w.style().polish(w)


def plakette(label: QLabel, text: str, t: str) -> None:
    """Kurzer Zustand („geladen · bereit“) als Plakette in einem Ton (gruen, gelb, rot, blau, leise) — Aussehen aus aussehen.py
    (QLabel#plakette[art=…], wie im Aufräumen); dazu der Ton der Schrift, falls die Plakette dort einmal fehlt."""
    label.setText(text)
    label.setObjectName("plakette")
    label.setProperty("art", {"blau": "neu"}.get(t, t))
    ton(label, t)


class QrBild(QWidget):
    """QR-Code (dunkel auf hell — auch im dunklen Modus, damit jede Kamera ihn liest)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.matrix: list[list[bool]] = []
        self.setFixedSize(156, 156)

    def setzen(self, text: str) -> bool:
        try:
            self.matrix = qr_matrix(text)
        except QrFehler:
            self.matrix = []
        self.update()
        return bool(self.matrix)

    def paintEvent(self, _e):
        if not self.matrix:
            return
        p = QPainter(self)
        n = len(self.matrix) + 8
        s = min(self.width(), self.height()) / n
        p.fillRect(self.rect(), QColor(FARBEN["hell"]["flaeche"]))
        dunkel = QColor(FARBEN["hell"]["text"])
        for y, zeile in enumerate(self.matrix):
            for x, d in enumerate(zeile):
                if d:
                    p.fillRect(QRectF((x + 4) * s, (y + 4) * s, s + 0.3, s + 0.3), dunkel)
        p.end()
