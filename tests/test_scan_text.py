"""Eingescannte PDF mit schlechtem Text vom Scanner: die Ablage liest die Seite selbst (23.12.)."""
import pytest
from PIL import Image

from protokoll_ki.ablage_lesen import ist_scan, text_lesen

SCHLECHT = "Benzslrasse 12 lelefon 07000 1234 Liefersclnein Nr 4711 vom 20.11.2026"
GUT = "Benzstrasse 12 Telefon 07000 1234 Lieferschein Nr 4711 vom 20.11.2026"


def _pdf(pfad, bild, hoehe=None):
    c = pytest.importorskip("reportlab.pdfgen.canvas").Canvas(str(pfad), pagesize=(595, 842))
    if bild:
        from reportlab.lib.utils import ImageReader
        h = hoehe or 842
        c.drawImage(ImageReader(Image.new("RGB", (400, 560), "white")), 0, 842 - h, 595, h)
    t = c.beginText(40, 700); t.setTextRenderMode(3 if bild and not hoehe else 0); t.textLine(SCHLECHT); c.drawText(t); c.save()
    return pfad


def test_scan_wird_selbst_gelesen(tmp_path):
    p = _pdf(tmp_path / "scan.pdf", True)
    assert ist_scan(p)
    assert text_lesen(p, lambda png: GUT) == GUT
    assert "Benzslrasse" in text_lesen(p)                       # ohne Texterkennung: der Text vom Scanner
    assert "Benzslrasse" in text_lesen(p, lambda png: "")       # Texterkennung findet nichts: der Text vom Scanner bleibt


def test_echtes_pdf_bleibt_beim_text(tmp_path):
    for n, (bild, h) in enumerate(((False, None), (True, 120))):   # ohne Bild bzw. nur ein Logo oben
        p = _pdf(tmp_path / f"{n}.pdf", bild, h)
        assert not ist_scan(p)
        assert "Benzslrasse" in text_lesen(p, lambda png: pytest.fail("nicht noch einmal lesen"))


def _antwort(**w):
    import json
    return json.dumps({**dict(art="Brief", absender="Erika Muster", datum="12.12.2026", nummer="", betrag="", sicher=45, wie="gelesen", ziel=""), **w})


def test_unsicher_wird_als_bild_gelesen(tmp_path):
    from protokoll_ki.ablage_lesen import erkennen
    p = tmp_path / "brief.png"; Image.new("RGB", (900, 1200), "white").save(p)
    bild = []
    def sehen(antwort):
        return lambda png, aufgabe: (bild.append(aufgabe), antwort)[1]
    e, _ = erkennen(p, lambda s, t: _antwort(), lambda png: "Erika Mustcr 12.12.2026 lieber Hans", bild_fragen=sehen(_antwort(sicher=90)))
    assert e["sicher"] == 90 and e["wie"].startswith("KI (Bild)") and "Mustcr" in bild[0]
    # nichts davon im erkannten Text → nie von selbst ablegen
    e, _ = erkennen(p, lambda s, t: _antwort(), lambda png: "xx yy zz krakel", bild_fragen=sehen(_antwort(sicher=95)))
    assert e["sicher"] == 75
    # Texterkennung findet nichts → trotzdem das Bild ansehen
    e, _ = erkennen(p, lambda s, t: _antwort(), lambda png: "", bild_fragen=sehen(_antwort(sicher=70)))
    assert e["absender"] == "Erika Muster" and e["sicher"] == 70


def test_sicher_gelesen_oder_bild_schlechter(tmp_path):
    from protokoll_ki.ablage_lesen import erkennen
    p = tmp_path / "r.png"; Image.new("RGB", (900, 1200), "white").save(p)
    e, _ = erkennen(p, lambda s, t: _antwort(sicher=92), lambda png: "Erika Muster", bild_fragen=lambda *a: pytest.fail("nicht noetig"))
    assert e["sicher"] == 92
    e, _ = erkennen(p, lambda s, t: _antwort(sicher=60), lambda png: "Erika Muster", bild_fragen=lambda *a: _antwort(sicher=30))
    assert e["sicher"] == 60 and e["wie"].startswith("KI: ")
    def kaputt(*a): raise RuntimeError("kein Bildteil")
    e, _ = erkennen(p, lambda s, t: _antwort(sicher=60), lambda png: "Erika Muster", bild_fragen=kaputt)
    assert e["sicher"] == 60
