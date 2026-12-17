"""Office-, Mac- und Textdateien in der Ablage (Peter 17.12.): Excel (.xlsx/.xls), Word (.docx), Pages/Numbers/Keynote, CSV."""
import zipfile

from protokoll_ki import ablage, dokumente_lesen
from protokoll_ki.ablage_dienst import Ablage
from protokoll_ki.ablage_lesen import text_lesen


def test_neue_endungen_werden_beobachtet(tmp_path):
    a = Ablage(tmp_path / "z")
    for n in ("Liste.xlsx", "alt.xls", "Brief.docx", "alt.doc", "Plan.numbers", "Text.pages", "Folien.key", "daten.csv"):
        assert a.ist_kandidat(tmp_path / n), n
    assert not a.ist_kandidat(tmp_path / "~$Liste.xlsx")
    assert ablage.dateiname("{Datum} {Art}", {"datum": "10.12.2026", "art": "Rechnung"}, ".xlsx").endswith(".xlsx")


def test_excel_und_word_lesen(tmp_path):
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active; ws.title = "Angebot"; ws.append(["Bootswerft Seeblick GmbH"]); ws.append(["Angebot Nr.", "A-77"]); wb.save(tmp_path / "a.xlsx")
    t = text_lesen(tmp_path / "a.xlsx")
    assert "Bootswerft Seeblick GmbH" in t and "A-77" in t and "[Blatt Angebot]" in t
    from docx import Document
    d = Document(); d.add_paragraph("Elektro Bauer KG – Lieferschein LS 88123"); d.save(tmp_path / "b.docx")
    assert "LS 88123" in text_lesen(tmp_path / "b.docx")
    (tmp_path / "c.csv").write_text("Name;Betrag\nSeeblick;2.380,00\n", "utf-8")
    assert "Seeblick" in text_lesen(tmp_path / "c.csv")


def test_xls_lesen(tmp_path, monkeypatch):
    class Blatt:
        name = "Tabelle1"; nrows = 2
        def row_values(self, r):
            return [["Lieferant", "Bootswerft Seeblick GmbH"], ["Betrag", 2380.0]][r]
    class Mappe:
        def sheets(self): return [Blatt()]
        def release_resources(self): pass
    import xlrd
    monkeypatch.setattr(xlrd, "open_workbook", lambda *a, **k: Mappe())
    (tmp_path / "x.xls").write_bytes(b"\xd0\xcf\x11\xe0")
    t = text_lesen(tmp_path / "x.xls")
    assert "Bootswerft Seeblick GmbH" in t and "2380.0" in t


def test_iwork_vorschau(tmp_path):
    from test_ablage import _pdf_mit_text
    _pdf_mit_text(tmp_path / "v.pdf", "Hafenamt Konstanz\nBescheid Nr. 4711")
    with zipfile.ZipFile(tmp_path / "Bescheid.pages", "w") as z:
        z.write(tmp_path / "v.pdf", "QuickLook/Preview.pdf"); z.writestr("Index/Document.iwa", b"x")
    assert "Bescheid Nr. 4711" in text_lesen(tmp_path / "Bescheid.pages")
    with zipfile.ZipFile(tmp_path / "leer.numbers", "w") as z:
        z.writestr("Index/Document.iwa", b"x")
    assert text_lesen(tmp_path / "leer.numbers") == ""
    (tmp_path / "kaputt.xlsx").write_bytes(b"kein excel")
    assert dokumente_lesen.text(tmp_path / "kaputt.xlsx") == ""                  # kaputte Datei hält nichts an


def test_weitere_formate(tmp_path):
    # E-Rechnung als XML
    (tmp_path / "r.xml").write_text('<?xml version="1.0"?><Invoice><cbc:ID>R-2026-1234</cbc:ID><Party>Bootswerft Seeblick &amp; Co</Party>'
                                    '<!-- Kommentar --></Invoice>', "utf-8")
    t = text_lesen(tmp_path / "r.xml")
    assert "R-2026-1234" in t and "Bootswerft Seeblick & Co" in t and "Kommentar" not in t
    # gespeicherte Mail
    (tmp_path / "m.eml").write_bytes(b"From: Paula Probe <paula@beispiel.de>\r\nTo: hafen@beispiel.de\r\nSubject: Termin Werft\r\n"
                                     b"Date: Wed, 16 Dec 2026 10:00:00 +0100\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nDer Termin verschiebt sich.\r\n")
    t = text_lesen(tmp_path / "m.eml")
    assert "Betreff: Termin Werft" in t and "Paula Probe" in t and "verschiebt sich" in t
    # PowerPoint (pptx) und LibreOffice (ods)
    with zipfile.ZipFile(tmp_path / "f.pptx", "w") as z:
        z.writestr("ppt/slides/slide2.xml", "<p:sld><a:t>Zweite Folie</a:t></p:sld>")
        z.writestr("ppt/slides/slide1.xml", "<p:sld><a:t>Hafenordnung 2027</a:t></p:sld>")
    t = text_lesen(tmp_path / "f.pptx")
    assert t.index("Hafenordnung 2027") < t.index("Zweite Folie")
    with zipfile.ZipFile(tmp_path / "t.ods", "w") as z:
        z.writestr("content.xml", "<office:document-content><table:table-cell><text:p>Liegeplatz 101</text:p></table:table-cell></office:document-content>")
    assert "Liegeplatz 101" in text_lesen(tmp_path / "t.ods")
    (tmp_path / "s.html").write_text("<html><style>p{}</style><body><p>Rechnung &uuml;ber 20 &euro;</p><script>x()</script></body></html>", "utf-8")
    t = text_lesen(tmp_path / "s.html")
    assert "Rechnung über 20 €" in t and "x()" not in t


def test_mehrseitiges_tiff_wird_pdf(tmp_path):
    from PIL import Image
    seiten = [Image.new("RGB", (200, 280), c) for c in ("white", "lightgray", "gray")]
    seiten[0].save(tmp_path / "fax.tiff", save_all=True, append_images=seiten[1:])
    ablage.bild_als_pdf(tmp_path / "fax.tiff", tmp_path / "fax.pdf")
    import pypdfium2 as pdfium
    assert len(pdfium.PdfDocument(str(tmp_path / "fax.pdf"))) == 3
    assert ablage.dateiname("{Datum} {Art}", {"datum": "10.12.2026", "art": "Fax"}, ".pdf").endswith(".pdf")


def test_msg_und_ppt_aus_ole(tmp_path, monkeypatch):
    """olefile kann nicht schreiben → Paket nachgebildet; geprüft wird die Zuordnung der Eigenschaften und der Text-Bausteine."""
    import struct
    import olefile
    stroeme = {"__substg1.0_0037001F": "Angebot Steg 3".encode("utf-16-le"), "__substg1.0_0C1A001F": "Elektro Bauer KG".encode("utf-16-le"),
               "__substg1.0_1000001F": "Anbei unser Angebot.".encode("utf-16-le"),
               "PowerPoint Document": struct.pack("<HHI", 0x000F, 0x03E8, 0) + struct.pack("<HHI", 0, 0x0FA0, 10) + "Folie".encode("utf-16-le")
               + struct.pack("<HHI", 0, 0x0FA8, 5) + b"Hafen"}
    class Ole:
        def __init__(self, *_a): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def exists(self, n): return n in stroeme
        def openstream(self, n):
            import io
            return io.BytesIO(stroeme[n])
    monkeypatch.setattr(olefile, "OleFileIO", Ole)
    (tmp_path / "a.msg").write_bytes(b"x"); (tmp_path / "b.ppt").write_bytes(b"x")
    t = text_lesen(tmp_path / "a.msg")
    assert "Betreff: Angebot Steg 3" in t and "Elektro Bauer KG" in t and "Anbei unser Angebot." in t
    assert text_lesen(tmp_path / "b.ppt") == "Folie\nHafen"


import shutil
import sys

import pytest


@pytest.mark.skipif(sys.platform != "darwin" or not shutil.which("textutil"), reason="nur am Mac (textutil gehört zu macOS)")
def test_doc_und_rtf_am_mac(tmp_path):
    import subprocess
    (tmp_path / "q.txt").write_text("Bootswerft Seeblick GmbH – Auftrag A-2027-55", "utf-8")
    for fmt in ("doc", "rtf"):
        subprocess.run(["textutil", "-convert", fmt, "-output", str(tmp_path / f"q.{fmt}"), str(tmp_path / "q.txt")], check=True)
        assert "A-2027-55" in text_lesen(tmp_path / f"q.{fmt}"), fmt
