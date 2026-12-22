"""0.1.14: Briefpapier-Karte und Fenster „Brief“ — Vorschau scharf (Pixeldichte), klein mit „Zum Vergrößern klicken“ bzw. in voller Spaltenbreite,
großes Fenster mit Zoom; Spalten brechen bei schmalem Fenster um; Brief: Infoblock zweispaltig, Leerzeile vor dem Gruß, Unterschriftsraum."""
import os
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from protokoll_ki import brief

PAPIER = {"absender": "Muster GmbH · Beispielweg 1 · 12345 Beispielstadt", "infos": "Telefon: +49(0)176 12345678\nE-Mail: info@beispiel.de",
          "fuss": "Zeile 1", "logo_text": "MG"}
B = {"anschrift": ["Beispiel GmbH", "Beispielweg 1", "12345 Beispielstadt"], "betreff": "Probe",
     "text": "Sehr geehrte Damen und Herren,\n\nein Absatz.\n\nMit freundlichen Grüßen"}


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_telefon_und_infozeilen():
    assert brief.telefon_lesbar("+49(0)176 70000000") == "+49 176 70000000"
    assert brief.telefon_lesbar("+49 (0) 7531 1234") == "+49 7531 1234"
    assert brief.telefon_lesbar("07531 1234") == "07531 1234"            # nichts umgruppieren
    z = brief.info_zeilen(["Telefon: +49(0)176 1", "E-Mail: a@b.de", "freie Zeile"])
    assert z == [("Telefon", "+49 176 1"), ("E-Mail", "a@b.de"), ("", "freie Zeile")]
    assert brief.ist_gruss("Mit freundlichen Grüßen") and brief.ist_gruss("Viele Grüße") and not brief.ist_gruss("Ein Absatz.")


def test_infoblock_zwei_spalten(tmp_path):
    import pypdfium2 as pdfium
    p = brief.pdf_erstellen(B, PAPIER, "Paula Probe", tmp_path / "b.pdf", date(2026, 12, 22))
    tp = pdfium.PdfDocument(str(p))[0].get_textpage()

    def lage(t):
        tp.get_text_range()
        s = tp.search(t); r = s.get_next(); assert r, t
        return tp.get_charbox(r[0])                                       # (links, unten, rechts, oben) in pt

    # wie Papiervorlage (22.12.): Telefon und E-Mail untereinander ohne Bezeichnung, Datum mit Abstand darunter
    assert abs(lage("Tel. +49 176 12345678")[0] - lage("info@beispiel.de")[0]) < 1
    assert "Telefon:" not in tp.get_text_range() and lage("info@beispiel.de")[1] - lage("Datum")[1] > 20
    texte = tp.get_text_range()
    assert "+49(0)" not in texte


def test_schlussabstaende(tmp_path):
    import pypdfium2 as pdfium
    p = brief.pdf_erstellen(B, PAPIER, "Paula Probe", tmp_path / "b.pdf", date(2026, 12, 22))
    tp = pdfium.PdfDocument(str(p))[0].get_textpage()
    tp.get_text_range()

    def unten(t, n=1):
        s = tp.search(t); r = None
        for _ in range(n):
            r = s.get_next()
        return tp.get_charbox(r[0])[1]
    mm = 72 / 25.4
    absatz, gruss = unten("ein Absatz"), unten("Mit freundlichen")
    name = unten("Paula Probe", 2)                                       # 1. Treffer: Ansprechpartner im Infoblock
    assert (absatz - gruss) / mm > 8                                      # Leerzeile vor dem Gruß
    assert 7 < (gruss - name) / mm < 10                                   # Unterschriftsraum ~8,6 mm (22.12.)


def test_vorschau_scharf_und_gross(app):
    from protokoll_ki.briefvorschau import BriefVorschau, seiten_als_bilder, pdf_daten
    daten = pdf_daten(B, PAPIER, "Paula Probe")
    pm = seiten_als_bilder(daten, 180, 2.0, nur_erste=True)[0]
    assert pm.width() == 360 and pm.devicePixelRatio() == 2.0             # in Zielauflösung gerendert, nicht hochskaliert
    v = BriefVorschau(lambda: (B, PAPIER, "Paula Probe"), 180); v.zeichnen()
    assert v.blatt.toolTip() == "" and "Vergrößern" in v.hinweis.text()
    g = v.gross_oeffnen(modal=False); app.processEvents()
    assert g is not None and g.isVisible()
    vorher = g.prozent.text(); g._schritt(1); assert g.prozent.text() != vorher
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    # ohne PySide6.QtTest: das steckt nicht in der gebauten App, und dort laufen diese Prüfungen auch
    app.sendEvent(g, QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier)); app.processEvents()
    assert not g.isVisible()


def test_vorschau_im_brieffenster_fuellt_spalte(app):
    from protokoll_ki.briefvorschau import BriefVorschau
    v = BriefVorschau(lambda: (B, PAPIER, "Paula Probe"), fuellen=True); v.resize(500, 700); v.show(); app.processEvents()
    v.zeichnen(); app.processEvents()
    assert v._blaetter and v._blaetter[0].width() > 400 and v.gross_knopf.text() == "Groß anzeigen"


def test_spalten_brechen_um(app):
    from PySide6.QtWidgets import QLabel
    from protokoll_ki.bausteine import Spalten
    s = Spalten(20)
    a, b = QLabel("x"), QLabel("y"); a.setMinimumWidth(300); b.setMinimumWidth(300)
    s.dazu(a); s.dazu(b)
    assert s.minimumSizeHint().width() == 300                             # nie die Summe → keine Seite breiter als das Fenster
    s.anordnen(700); assert s.nebeneinander()
    s.anordnen(500); assert not s.nebeneinander()
