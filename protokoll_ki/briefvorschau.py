"""Vorschau des Briefpapiers als kleine A4-Seite (0.1.13): dasselbe PDF wie beim Speichern (brief.pdf_erstellen), Seite 1 als Bild.
In Einstellungen → Protokolle → Briefpapier mit einem Beispielbrief, im Fenster „Brief“ mit dem echten Brief. Ändert sich etwas,
zeichnet die Vorschau nach kurzer Pause neu."""
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QLabel

BEISPIEL = {"anschrift": ["Beispiel GmbH", "z. Hd. Frau Muster", "Beispielweg 1", "12345 Beispielstadt"],
            "betreff": "So sieht dein Briefpapier aus",
            "text": "Sehr geehrte Frau Muster,\n\nhier steht der Text des Briefes. Logo und Fußzeile kommen aus dem Briefpapier, "
                    "Absenderzeile, Telefon, E-Mail und der Name unter dem Gruß aus „Meine Angaben“.\n\nMit freundlichen Grüßen"}


def seite_als_bild(b: dict, papier: dict, name: str, breite_px: int = 300) -> QImage | None:
    """Brief → PDF in einem Wegwerf-Ordner → Seite 1 als Bild (Breite in Pixeln). None, wenn es nicht geht."""
    from . import brief
    try:
        import pypdfium2 as pdfium
        with tempfile.TemporaryDirectory() as d:
            pfad = brief.pdf_erstellen(b, papier, name, Path(d) / "vorschau.pdf")
            doc = pdfium.PdfDocument(str(pfad))
            seite = doc[0]
            massstab = breite_px / seite.get_width()
            bild = seite.render(scale=massstab).to_pil().convert("RGB")
            doc.close()
        q = QImage(bild.tobytes("raw", "RGB"), bild.width, bild.height, bild.width * 3, QImage.Format_RGB888)
        return q.copy()
    except Exception:  # noqa: BLE001 — eine Vorschau darf nie die Seite stören
        return None


class BriefVorschau(QLabel):
    """Kleine A4-Seite. holen() liefert (brief, papier, name); neu() zeichnet nach 400 ms Ruhe nach."""

    def __init__(self, holen, breite_px: int = 300):
        super().__init__()
        self.holen, self.breite = holen, breite_px
        self.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        self.setFixedWidth(breite_px + 4)
        self.setMinimumHeight(int(breite_px * 1.414) + 4)
        self.setStyleSheet("QLabel { border: 1px solid #c8ccc9; background: white; }")
        self.setToolTip("Vorschau – so wird die erste Seite gedruckt")
        self._t = QTimer(self); self._t.setSingleShot(True); self._t.setInterval(400); self._t.timeout.connect(self.zeichnen)

    def neu(self) -> None:
        self._t.start()

    def zeichnen(self) -> None:
        b, papier, name = self.holen()
        q = seite_als_bild(b, papier, name, self.breite)
        if q is None:
            self.setText("Vorschau nicht möglich"); return
        self.setPixmap(QPixmap.fromImage(q))
