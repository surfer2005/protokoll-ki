"""Gemeinsame Bausteine der Oberfläche (aus KAI KI übernommen): Seitenleiste mit Seiten, Seitenrahmen, kleine Helfer."""
import re

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QFrame, QPushButton, QLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QScrollArea,
                               QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from .aussehen import MODI, symbol, ton


def punkt(farbe: str) -> QIcon:
    pm = QPixmap(32, 32); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setBrush(QColor(farbe)); p.setPen(Qt.NoPen); p.drawEllipse(6, 6, 20, 20); p.end()
    return QIcon(pm)


MODUS_SYMBOL = {"hell": "sonne", "system": "system", "dunkel": "mond"}
MODUS_NAME = {"hell": "Hell", "system": "Wie macOS", "dunkel": "Dunkel"}


class Hauptbereich(QWidget):
    """Seitenleiste links (übernommen aus KAI KI) und rechts die Seiten: Chat · Protokolle · Ablage · Scannen · Neues Protokoll ·
    Vorlagen · Namen, darunter die Gespräche, ganz unten „Einstellungen“ (Klick-Dummy „Protokoll KI“). Hat die Reiter-Schnittstelle von
    QTabWidget (addTab, count, tabText, setCurrentIndex, currentIndex) — Seiten zählen in der Reihenfolge des Anlegens."""
    modus_gewaehlt = Signal(str)
    begruessung_geklickt = Signal()

    def __init__(self, version: str):
        super().__init__()
        self.setObjectName("inhalt")
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        self.leiste = QWidget(); self.leiste.setObjectName("seitenleiste"); self.leiste.setFixedWidth(214)
        self.leiste.setAttribute(Qt.WA_StyledBackground, True)
        lv = QVBoxLayout(self.leiste); lv.setContentsMargins(8, 18, 8, 10); lv.setSpacing(6)
        kopf = QHBoxLayout(); kopf.setSpacing(6)
        marke = QLabel("Protokoll KI"); marke.setObjectName("marke")
        stand = QLabel(version); stand.setObjectName("marke_klein")
        kopf.addSpacing(12); kopf.addWidget(marke); kopf.addWidget(stand, 0, Qt.AlignBottom); kopf.addStretch()
        lv.addLayout(kopf)
        # 0.1.13: klein unter „Protokoll KI“ — „Guten Morgen/Tag/Abend, Vorname Nachname“ aus „Meine Angaben“, Klick führt dorthin
        self.begruessung = QPushButton(""); self.begruessung.setObjectName("begruessung"); self.begruessung.setFlat(True)
        self.begruessung.setCursor(Qt.PointingHandCursor); self.begruessung.setToolTip("Meine Angaben")
        self.begruessung.setStyleSheet("QPushButton#begruessung { text-align: left; border: none; padding: 0 0 0 12px; font-size: 12px; }")
        self.begruessung.clicked.connect(self.begruessung_geklickt.emit)
        lv.addWidget(self.begruessung); lv.addSpacing(8)
        self.nav = self._navliste(); lv.addWidget(self.nav)
        # darunter: Gespräche des Chats (zusatz()), sonst freier Raum
        self.mitte = QVBoxLayout(); self.mitte.setContentsMargins(0, 10, 0, 0); lv.addLayout(self.mitte, 1)
        self.unten = QVBoxLayout(); self.unten.setContentsMargins(4, 6, 4, 6); lv.addLayout(self.unten)   # z. B. „Mail hierher ziehen“
        trenner = QFrame(); trenner.setObjectName("trenner"); trenner.setFixedHeight(1); lv.addWidget(trenner)
        # Stand der KI (Punkt + kurzer Text)
        st = QHBoxLayout(); st.setSpacing(6)
        self.punkt = QLabel("●"); self.punkt.setObjectName("statuspunkt")
        self.stand = QLabel(""); self.stand.setWordWrap(True); ton(self.stand, "leise")
        st.addSpacing(12); st.addWidget(self.punkt, 0, Qt.AlignTop); st.addWidget(self.stand, 1)
        lv.addLayout(st)
        # Hell · wie macOS · Dunkel (wie der Umschalter in KAI)
        self.modusleiste = QWidget(); self.modusleiste.setObjectName("modusleiste"); self.modusleiste.setAttribute(Qt.WA_StyledBackground, True)
        ml = QHBoxLayout(self.modusleiste); ml.setContentsMargins(3, 3, 3, 3); ml.setSpacing(2)
        self.modus_knoepfe = {}
        for m in MODI:
            b = QToolButton(); b.setProperty("modus", m); b.setToolTip(MODUS_NAME[m]); b.setFixedSize(32, 24); b.setCursor(Qt.PointingHandCursor)
            b.setIconSize(QSize(16, 16)); b.clicked.connect(lambda _=False, m=m: self.modus_gewaehlt.emit(m))
            ml.addWidget(b); self.modus_knoepfe[m] = b
        zeile = QHBoxLayout(); zeile.addSpacing(8); zeile.addWidget(self.modusleiste); zeile.addStretch()
        lv.addLayout(zeile)
        # ganz unten: Einstellungen (wie in der Claude-App)
        self.nav_unten = self._navliste(); lv.addWidget(self.nav_unten)
        self.stapel = QStackedWidget()
        lay.addWidget(self.leiste); lay.addWidget(self.stapel, 1)
        self._seiten: list[tuple] = []          # je Seite (Liste, Zeile, Symbol)
        self._modus = "system"
        self.nav.currentRowChanged.connect(lambda r: self._gewaehlt(self.nav, r))
        self.nav_unten.currentRowChanged.connect(lambda r: self._gewaehlt(self.nav_unten, r))
        # Die Höhe der Seitenlisten hängt am Stylesheet (Innenabstand der Einträge) — neu rechnen, sobald es greift bzw. wechselt
        for n in (self.nav, self.nav_unten):
            n.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.StyleChange, QEvent.Polish, QEvent.FontChange, QEvent.Show) and obj in (self.nav, self.nav_unten) \
                and not getattr(self, "_hoehe_geplant", False):
            self._hoehe_geplant = True
            QTimer.singleShot(0, lambda: (setattr(self, "_hoehe_geplant", False), self.nav_hoehe()))
        return False

    def _navliste(self) -> QListWidget:
        n = QListWidget(); n.setObjectName("nav"); n.setIconSize(QSize(18, 18)); n.setFocusPolicy(Qt.NoFocus)
        n.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); n.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        return n

    def _gewaehlt(self, liste: QListWidget, zeile: int) -> None:
        if zeile < 0:
            return
        andere = self.nav_unten if liste is self.nav else self.nav
        andere.blockSignals(True); andere.setCurrentRow(-1); andere.clearSelection(); andere.blockSignals(False)
        i = next((i for i, (l, z, _s) in enumerate(self._seiten) if l is liste and z == zeile), -1)
        if i >= 0:
            self.stapel.setCurrentIndex(i)
        self.symbole_auffrischen()

    def addTab(self, w: QWidget, name: str, sym: str = "geraet", unten: bool = False) -> int:
        liste = self.nav_unten if unten else self.nav
        liste.addItem(QListWidgetItem(name)); self._seiten.append((liste, liste.count() - 1, sym)); self.stapel.addWidget(w)
        if len(self._seiten) == 1:
            liste.setCurrentRow(0)
        self.symbole_auffrischen(); self.nav_hoehe()
        return len(self._seiten) - 1

    def nav_hoehe(self) -> None:
        """Seiten-Listen so hoch wie ihre Einträge — der Rest der Leiste gehört den Gesprächen. Gemessen wird JEDE Zeile mit dem
        gerade gültigen Stylesheet (0.1.34: vorher wurde vor dem Stylesheet gerechnet — die Liste war zu niedrig, sie rollte und
        „Chat“ war oben abgeschnitten); danach wieder ganz nach oben."""
        for n in (self.nav, self.nav_unten):
            n.ensurePolished()
            n.doItemsLayout()
            hoehe = sum(max(n.sizeHintForRow(i), n.visualItemRect(n.item(i)).height(), 30) for i in range(n.count()))
            n.setFixedHeight(hoehe + 2 * n.frameWidth() + 4 * n.count() if n.count() else 0)
            n.scrollToTop()

    def unten_zusatz(self, w: QWidget) -> None:
        """Ein Bereich unten in der Seitenleiste, über dem Stand der KI (0.1.9: Ablegefläche für Mails und Dateien)."""
        self.unten.addWidget(w)

    def zusatz(self, w: QWidget) -> None:
        """Ein Bereich unter den Seiten (die Gesprächsliste des Chats)."""
        self.mitte.addWidget(w, 1)

    def count(self) -> int:
        return len(self._seiten)

    def tabText(self, i: int) -> str:
        liste, zeile, _s = self._seiten[i]
        return liste.item(zeile).text()

    def setCurrentIndex(self, i: int) -> None:
        liste, zeile, _s = self._seiten[i]
        liste.setCurrentRow(zeile)
        self._gewaehlt(liste, zeile)

    def currentIndex(self) -> int:
        return self.stapel.currentIndex()

    def symbole_auffrischen(self, modus: str | None = None) -> None:
        """Symbole in den Farben des aktuellen Modus (nach jedem Umschalten neu)."""
        if modus:
            self._modus = modus
        aktuell = self.stapel.currentIndex() if hasattr(self, "stapel") else -1
        for i, (liste, zeile, sym) in enumerate(self._seiten):
            liste.item(zeile).setIcon(symbol(sym, "text" if i == aktuell else "leise"))
        for m, b in self.modus_knoepfe.items():
            an = m == self._modus
            b.setIcon(symbol(MODUS_SYMBOL[m], "text" if an else "leise", 16)); b.setProperty("an", an)
            b.style().unpolish(b); b.style().polish(b)

    def stand_setzen(self, text: str, farbe: str) -> None:
        self.punkt.setStyleSheet(f"color:{farbe}"); self.stand.setText(text)


class Fliesszeile(QLayout):
    """Bausteine nebeneinander, die bei schmalem Fenster in die nächste Zeile rutschen (Chips) — statt das Fenster breiter zu machen
    (Peter 17.12.: im Chat musste man scrollen, die Vorschläge zwangen das Fenster auf über 1.300 Pixel)."""

    def __init__(self, parent=None, abstand: int = 6):
        super().__init__(parent); self._teile = []; self._abstand = abstand; self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._teile.append(item)

    def count(self):
        return len(self._teile)

    def itemAt(self, i):
        return self._teile[i] if 0 <= i < len(self._teile) else None

    def takeAt(self, i):
        return self._teile.pop(i) if 0 <= i < len(self._teile) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, breite):
        return self._legen(QRect(0, 0, breite, 0), nur_messen=True)

    def setGeometry(self, rect):
        super().setGeometry(rect); self._legen(rect, nur_messen=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for t in self._teile:
            s = s.expandedTo(t.minimumSize())
        return s

    def _legen(self, rect, nur_messen):
        x, y, zeile = rect.x(), rect.y(), 0
        for t in self._teile:
            w = t.sizeHint()
            if x + w.width() > rect.right() + 1 and zeile > 0:
                x = rect.x(); y += zeile + self._abstand; zeile = 0
            if not nur_messen:
                t.setGeometry(QRect(QPoint(x, y), w))
            x += w.width() + self._abstand; zeile = max(zeile, w.height())
        return y + zeile - rect.y()


class _HoeheFolgt(QObject):
    """Ereignisfilter: ein umbrechender Text neben einem festen Baustein (z. B. dem QR-Code) bekommt beim Verkleinern die Höhe, die er
    bei seiner Breite braucht — sonst schneidet Qt ihn unten ab (Peter 17.12.: Schritt 4 auf „Scannen“ fehlte)."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Resize:
            h = obj.heightForWidth(obj.width())
            if h > 0 and obj.minimumHeight() != h:
                obj.setMinimumHeight(h)
        return False


def hoehe_folgt(label) -> None:
    f = _HoeheFolgt(label); label.installEventFilter(f); label._hoehe_folgt = f


def brechbar(t) -> str:
    """Pfade, Adressen, Dateinamen in der Oberfläche: HTML-sicher und an / . - _ : umbrechbar (Peter 17.12.: lange Pfade/Adressen machten
    Seiten breiter als das Fenster – rechts abgeschnitten, man musste scrollen)."""
    import html as _h
    return re.sub(r"([/\\._:\-@?=])", "\\1\u200b", _h.escape(str(t or "")))


def seite(titel: str, untertitel: str, inhalt: QWidget, rollen: bool = True, breite: int = 880) -> QWidget:
    """Eine Seite rechts: Titel, Untertitel, Inhalt — mittig mit Höchstbreite (wie die Claude-App), auf Wunsch scrollbar."""
    innen = QWidget(); innen.setObjectName("seite")
    v = QVBoxLayout(innen); v.setContentsMargins(30, 24, 30, 24); v.setSpacing(2)
    if titel:
        t = QLabel(titel); t.setObjectName("seitentitel"); v.addWidget(t)
    if untertitel:
        u = QLabel(untertitel); u.setObjectName("untertitel"); u.setWordWrap(True); v.addWidget(u)
    if titel or untertitel:
        v.addSpacing(8)
    v.addWidget(inhalt, 1)
    innen.setMaximumWidth(breite)
    rahmen = QWidget(); rahmen.setObjectName("seite")
    h = QHBoxLayout(rahmen); h.setContentsMargins(0, 0, 0, 0); h.addStretch(1); h.addWidget(innen, 100); h.addStretch(1)
    if not rollen:
        return rahmen
    r = QScrollArea(); r.setWidget(rahmen); r.setWidgetResizable(True); r.setFrameShape(QFrame.NoFrame)
    r.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)          # kleines Fenster: die Seite scrollt statt zu stauchen
    return r


def zeile_mit(*ws, dehnen: int | None = None) -> QWidget:
    """Mehrere Bausteine nebeneinander (ohne Rand) — für die Zeilen der Einstellungen."""
    z = QWidget(); h = QHBoxLayout(z); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(8)
    for i, w in enumerate(ws):
        h.addWidget(w, 1 if i == dehnen else 0, Qt.AlignVCenter)
    if dehnen is None:
        h.addStretch()
    return z


def raster_gruppe(titel: str) -> tuple[QGroupBox, QGridLayout]:
    g = QGroupBox(titel)
    r = QGridLayout(g); r.setColumnMinimumWidth(0, 200); r.setColumnStretch(1, 1); r.setHorizontalSpacing(14); r.setVerticalSpacing(10)
    g.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
    return g, r


def leise(text: str) -> QLabel:
    lab = QLabel(text); lab.setWordWrap(True); ton(lab, "leise")
    return lab




def zeilen_knoepfe(*knoepfe) -> QWidget:
    """Knöpfe in einer Tabellenzeile — überall gleich groß und gleich aussehend (Peter 20.12.: Verlauf, Protokoll, Fristen
    sahen verschieden aus, im Verlauf waren sie abgeschnitten). knoepfe = (Text, Aufruf) oder (Text, Aufruf, Hinweis)."""
    z = QWidget(); h = QHBoxLayout(z); h.setContentsMargins(4, 2, 4, 2); h.setSpacing(6)
    for k in knoepfe:
        b = QPushButton(k[0]); b.setProperty("zeile", True); b.clicked.connect(lambda _=False, f=k[1]: f())
        if len(k) > 2 and k[2]:
            b.setToolTip(k[2])
        h.addWidget(b)
    h.addStretch()
    return z


def tabelle_spalte_passend(t, spalte: int) -> None:
    """Spalte mit Knöpfen so breit wie ihr Inhalt (nicht abgeschnitten)."""
    breit = max((t.cellWidget(i, spalte).sizeHint().width() for i in range(t.rowCount()) if t.cellWidget(i, spalte)), default=0)
    if breit:
        t.setColumnWidth(spalte, breit + 4)
