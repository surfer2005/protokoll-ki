"""Vorschau des Briefpapiers (0.1.13, 0.1.14): dasselbe PDF wie beim Speichern (brief.pdf_erstellen). Klein als Vorschaubild der ersten
Seite, darunter „Zum Vergrößern klicken“; ein Klick öffnet das Fenster „Vorschau“ mit allen Seiten groß (zoombar, Escape schließt).
Rückmeldung 22.12.: „Die Vorschau kann keiner richtig lesen. Entweder klein und man klickt drauf und sieht es größer.“
In Einstellungen → Protokolle → Briefpapier mit einem Beispielbrief, im Fenster „Brief“ mit dem echten Brief. Ändert sich etwas,
zeichnet die Vorschau nach kurzer Pause neu. Gerendert wird mit der Pixeldichte des Bildschirms (Retina: doppelt) — sonst unscharf."""
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout,
                               QWidget)

from .aussehen import primaer, ton

BEISPIEL = {"anschrift": ["Beispiel GmbH", "z. Hd. Frau Muster", "Beispielweg 1", "12345 Beispielstadt"],
            "betreff": "So sieht dein Briefpapier aus",
            "text": "Sehr geehrte Frau Muster,\n\nhier steht der Text des Briefes. Logo und Fußzeile kommen aus dem Briefpapier, "
                    "Absenderzeile, Telefon, E-Mail und der Name unter dem Gruß aus „Meine Angaben“.\n\nMit freundlichen Grüßen"}

A4 = 297 / 210                      # Höhe : Breite einer A4-Seite
HINWEIS = "Zum Vergrößern klicken"


def pdf_daten(b: dict, papier: dict, name: str) -> bytes | None:
    """Brief → PDF (in einem Wegwerf-Ordner) → Inhalt. None, wenn es nicht geht."""
    from . import brief
    try:
        with tempfile.TemporaryDirectory() as d:
            pfad = brief.pdf_erstellen(b, papier, name, Path(d) / "vorschau.pdf")
            return Path(pfad).read_bytes()
    except Exception:  # noqa: BLE001 — eine Vorschau darf nie die Seite stören
        return None


def seiten_als_bilder(daten: bytes, breite_px: int, dichte: float = 1.0, nur_erste: bool = False) -> list[QPixmap]:
    """PDF-Inhalt → je Seite ein Bild, `breite_px` breit in Bildschirmpunkten, gerendert mit `dichte` (devicePixelRatio) → scharf."""
    import pypdfium2 as pdfium
    from .seite import PDFIUM_SPERRE
    dichte = max(1.0, float(dichte or 1.0))
    bilder = []
    # pdfium ist nicht threadsicher: liest die Ablage im Hintergrund gerade ein PDF, stürzte die App beim Zeichnen der Vorschau ab
    # (0.1.14, Durchsicht 22.12., gefunden als Speicherzugriffsfehler) — dieselbe Sperre wie überall sonst
    with PDFIUM_SPERRE:
        doc = pdfium.PdfDocument(daten)
        try:
            for i in range(1 if nur_erste else len(doc)):
                seite = doc[i]
                bilder.append(seite.render(scale=breite_px * dichte / seite.get_width()).to_pil().convert("RGB"))
        finally:
            doc.close()
    raus = []
    for bild in bilder:
        q = QImage(bild.tobytes("raw", "RGB"), bild.width, bild.height, bild.width * 3, QImage.Format_RGB888).copy()
        pm = QPixmap.fromImage(q); pm.setDevicePixelRatio(dichte)
        raus.append(pm)
    return raus


def seiten_zahl(daten: bytes) -> int:
    import pypdfium2 as pdfium
    from .seite import PDFIUM_SPERRE
    with PDFIUM_SPERRE:
        doc = pdfium.PdfDocument(daten)
        try:
            return len(doc)
        finally:
            doc.close()


def seite_als_bild(b: dict, papier: dict, name: str, breite_px: int = 300) -> QImage | None:
    """Brief → Seite 1 als Bild (Breite in Pixeln). None, wenn es nicht geht. (Für Prüfungen und ältere Aufrufer.)"""
    daten = pdf_daten(b, papier, name)
    if daten is None:
        return None
    try:
        return seiten_als_bilder(daten, breite_px, 1.0, nur_erste=True)[0].toImage()
    except Exception:  # noqa: BLE001
        return None


class _Blatt(QLabel):
    """Das kleine Vorschaubild: weißes Blatt mit Rahmen, Hand-Zeiger, Klick bzw. Leertaste/Enter öffnet groß."""
    geklickt = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("blatt"); self.setAttribute(Qt.WA_Hover, True)
        self.setAlignment(Qt.AlignCenter); self.setCursor(Qt.PointingHandCursor); self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Vorschau der ersten Seite – zum Vergrößern klicken")

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.geklickt.emit()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.geklickt.emit(); return
        super().keyPressEvent(e)


class BriefVorschau(QWidget):
    """EIN Baustein für beide Stellen (0.1.14): Einstellungen → Briefpapier (klein: Vorschaubild `breite_px` breit + „Zum Vergrößern
    klicken“) und Fenster „Brief“ (`fuellen=True`: alle Seiten so breit wie die Spalte, volle Höhe, rollbar, Knopf „Groß anzeigen“).
    Immer in Zielauflösung gerendert (Pixeldichte des Bildschirms), nie ein kleines Bild hochskaliert. holen() liefert
    (brief, papier, name); neu() zeichnet nach 400 ms Ruhe nach; gross_oeffnen() zeigt alle Seiten im Fenster „Vorschau“ mit Zoom."""

    def __init__(self, holen, breite_px: int = 180, fuellen: bool = False):
        super().__init__()
        self.holen, self.breite, self.fuellen = holen, breite_px, fuellen
        self._daten: bytes | None = None
        self._fenster: "VorschauFenster | None" = None
        self._blaetter: list[_Blatt] = []
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        if fuellen:
            self.rolle = QScrollArea(); self.rolle.setObjectName("vorschauflaeche"); self.rolle.setWidgetResizable(True)
            self.rolle.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            innen = QWidget(); innen.setObjectName("vorschauinnen")
            self._stapel = QVBoxLayout(innen); self._stapel.setContentsMargins(10, 10, 10, 10); self._stapel.setSpacing(10)
            self._stapel.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
            self.rolle.setWidget(innen); v.addWidget(self.rolle, 1)
            unten = QHBoxLayout(); unten.setContentsMargins(0, 0, 0, 0)
            self.hinweis = QLabel(""); ton(self.hinweis, "leise"); self.hinweis.setObjectName("klein"); self.hinweis.setWordWrap(True)
            unten.addWidget(self.hinweis, 1)
            self.gross_knopf = QPushButton("Groß anzeigen"); self.gross_knopf.clicked.connect(lambda: self.gross_oeffnen())
            unten.addWidget(self.gross_knopf); v.addLayout(unten)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding); self.setMinimumWidth(260)
        else:
            self.blatt = self._neues_blatt(); self.blatt.setFixedSize(breite_px + 2, int(round(breite_px * A4)) + 2)
            v.addWidget(self.blatt, 0, Qt.AlignLeft)
            self.hinweis = QLabel(HINWEIS); ton(self.hinweis, "leise"); self.hinweis.setObjectName("klein")
            self.hinweis.setFixedWidth(breite_px + 2); self.hinweis.setAlignment(Qt.AlignHCenter); self.hinweis.setWordWrap(True)
            v.addWidget(self.hinweis, 0, Qt.AlignLeft)
            self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._t = QTimer(self); self._t.setSingleShot(True); self._t.setInterval(400); self._t.timeout.connect(self.zeichnen)
        self._groesse = QTimer(self); self._groesse.setSingleShot(True); self._groesse.setInterval(150); self._groesse.timeout.connect(self._bilder)

    def _neues_blatt(self) -> "_Blatt":
        b = _Blatt(); b.geklickt.connect(lambda: self.gross_oeffnen()); self._blaetter.append(b)
        return b

    def neu(self) -> None:
        self._t.start()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.fuellen and self._daten is not None:
            self._groesse.start()

    def _breite_jetzt(self) -> int:
        if not self.fuellen:
            return self.breite
        return max(200, self.rolle.viewport().width() - 20 - 2)

    def zeichnen(self) -> None:
        b, papier, name = self.holen()
        self._daten = pdf_daten(b, papier, name)
        self._bilder()
        if self._fenster is not None and self._fenster.isVisible() and self._daten:
            self._fenster.daten_setzen(self._daten)

    def _bilder(self) -> None:
        dichte = self.devicePixelRatioF()
        try:
            bilder = seiten_als_bilder(self._daten, self._breite_jetzt(), dichte, nur_erste=not self.fuellen) if self._daten else []
            n = seiten_zahl(self._daten) if self._daten else 0
        except Exception:  # noqa: BLE001 — eine Vorschau darf nie die Seite stören
            bilder, n = [], 0
        if not self.fuellen:
            if not bilder:
                self.blatt.setPixmap(QPixmap()); self.blatt.setText("Vorschau nicht möglich"); self.hinweis.setText(""); return
            self.blatt.setPixmap(bilder[0])
            self.hinweis.setText(HINWEIS if n <= 1 else f"{n} Seiten · {HINWEIS.lower()}")
            return
        while self._stapel.count():
            w = self._stapel.takeAt(0).widget()
            if w:
                w.deleteLater()
        self._blaetter = []
        if not bilder:
            l = QLabel("Vorschau nicht möglich"); ton(l, "leise"); self._stapel.addWidget(l); self.hinweis.setText(""); return
        for pm in bilder:
            bl = self._neues_blatt(); bl.setPixmap(pm)
            bl.setFixedSize(int(round(pm.width() / pm.devicePixelRatio())) + 2, int(round(pm.height() / pm.devicePixelRatio())) + 2)
            self._stapel.addWidget(bl, 0, Qt.AlignHCenter)
        self.hinweis.setText(("1 Seite" if n == 1 else f"{n} Seiten") + " · Klick aufs Blatt vergrößert")

    def gross_oeffnen(self, modal: bool = True) -> "VorschauFenster | None":
        if self._daten is None:
            self.zeichnen()
        if self._daten is None:
            return None
        if self._fenster is None:
            self._fenster = VorschauFenster(self.window())
        self._fenster.daten_setzen(self._daten)
        if modal:
            self._fenster.open()
        else:
            self._fenster.show()
        self._fenster.raise_(); self._fenster.activateWindow()
        return self._fenster


class VorschauFenster(QDialog):
    """Alle Seiten groß und scharf: Zoom mit −/+ (auch ⌘− / ⌘+ und ⌘/Strg + Mausrad), „Seitenbreite“, Schließen bzw. Escape."""
    STUFEN = (0.5, 0.67, 0.8, 1.0, 1.25, 1.5, 2.0, 3.0)
    GRUNDBREITE = 700                   # 100 % = so breit wird eine A4-Seite gezeigt

    def __init__(self, eltern=None):
        super().__init__(eltern)
        self.setWindowTitle("Vorschau"); self.setObjectName("vorschaufenster")
        self._daten: bytes | None = None
        self._zoom: float | None = None   # None = Seitenbreite
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        leiste = QWidget(); leiste.setObjectName("vorschauleiste")
        h = QHBoxLayout(leiste); h.setContentsMargins(14, 8, 14, 8); h.setSpacing(6)
        self.titel = QLabel("<b>Vorschau</b> – so wird der Brief gedruckt"); h.addWidget(self.titel); h.addStretch()
        self.kleiner = QToolButton(); self.kleiner.setText("−"); self.kleiner.setToolTip("Verkleinern (⌘−)")
        self.groesser = QToolButton(); self.groesser.setText("+"); self.groesser.setToolTip("Vergrößern (⌘+)")
        for k in (self.kleiner, self.groesser):
            k.setProperty("chip", True); k.setFixedWidth(36)
        self.prozent = QLabel("100 %"); self.prozent.setMinimumWidth(48); self.prozent.setAlignment(Qt.AlignCenter)
        self.breite_knopf = QPushButton("Seitenbreite")
        self.zu = QPushButton("Schließen"); primaer(self.zu)
        self.kleiner.clicked.connect(lambda: self._schritt(-1)); self.groesser.clicked.connect(lambda: self._schritt(1))
        self.breite_knopf.clicked.connect(lambda: self._zoom_setzen(None)); self.zu.clicked.connect(self.reject)
        for w in (self.kleiner, self.prozent, self.groesser, self.breite_knopf):
            h.addWidget(w)
        h.addSpacing(10); h.addWidget(self.zu)
        v.addWidget(leiste)
        self.flaeche = QScrollArea(); self.flaeche.setObjectName("vorschauflaeche"); self.flaeche.setWidgetResizable(True)
        self.flaeche.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.innen = QWidget(); self.innen.setObjectName("vorschauinnen")
        self._seiten = QVBoxLayout(self.innen); self._seiten.setContentsMargins(24, 24, 24, 24); self._seiten.setSpacing(18)
        self._seiten.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.flaeche.setWidget(self.innen); v.addWidget(self.flaeche, 1)
        QShortcut(QKeySequence.ZoomIn, self, activated=lambda: self._schritt(1))
        QShortcut(QKeySequence("Ctrl+="), self, activated=lambda: self._schritt(1))
        QShortcut(QKeySequence.ZoomOut, self, activated=lambda: self._schritt(-1))
        QShortcut(QKeySequence("Ctrl+0"), self, activated=lambda: self._zoom_setzen(None))
        self._nach = QTimer(self); self._nach.setSingleShot(True); self._nach.setInterval(120); self._nach.timeout.connect(self._zeichnen)
        scr = self.screen().availableGeometry() if self.screen() else None
        hoehe = int(scr.height() * 0.9) if scr else 1000
        self.resize(min(900, scr.width() - 80) if scr else 900, max(600, hoehe))

    # ---- Zoom ----
    def _breite_jetzt(self) -> int:
        if self._zoom is None:
            platz = self.flaeche.viewport().width() - 48 - 14       # Ränder + Platz für den Rollbalken
            return max(300, min(platz, 1400))
        return int(self.GRUNDBREITE * self._zoom)

    def _schritt(self, r: int) -> None:
        jetzt = self._breite_jetzt() / self.GRUNDBREITE
        if r > 0:
            neu = next((s for s in self.STUFEN if s > jetzt + 0.01), self.STUFEN[-1])
        else:
            neu = next((s for s in reversed(self.STUFEN) if s < jetzt - 0.01), self.STUFEN[0])
        self._zoom_setzen(neu)

    def _zoom_setzen(self, z: float | None) -> None:
        self._zoom = z; self._zeichnen()

    def wheelEvent(self, e):
        if e.modifiers() & (Qt.ControlModifier | Qt.MetaModifier):
            self._schritt(1 if e.angleDelta().y() > 0 else -1); e.accept(); return
        super().wheelEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._zoom is None:
            self._nach.start()

    def showEvent(self, e):
        super().showEvent(e)
        self._nach.start()

    # ---- Seiten ----
    def daten_setzen(self, daten: bytes) -> None:
        self._daten = daten; self._zeichnen()

    def _zeichnen(self) -> None:
        while self._seiten.count():
            w = self._seiten.takeAt(0).widget()
            if w:
                w.deleteLater()
        breite = self._breite_jetzt()
        self.prozent.setText(f"{round(breite / self.GRUNDBREITE * 100)} %")
        if not self._daten:
            l = QLabel("Vorschau nicht möglich"); ton(l, "leise"); self._seiten.addWidget(l); return
        try:
            bilder = seiten_als_bilder(self._daten, breite, self.devicePixelRatioF())
        except Exception:  # noqa: BLE001
            bilder = []
        self.titel.setText("<b>Vorschau</b> – so wird der Brief gedruckt" + (f" · {len(bilder)} Seiten" if len(bilder) > 1 else ""))
        for pm in bilder:
            l = QLabel(); l.setObjectName("blattgross"); l.setPixmap(pm); d = pm.devicePixelRatio()
            l.setFixedSize(int(round(pm.width() / d)) + 2, int(round(pm.height() / d)) + 2)
            self._seiten.addWidget(l, 0, Qt.AlignHCenter)
