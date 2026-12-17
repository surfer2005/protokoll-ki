"""Durchsuchbare Ablage (Peter 17.12.): Bilder und PDFs ohne Text bekommen beim Ablegen eine unsichtbare Textebene; PDFs mit Text bleiben."""
import hashlib
from pathlib import Path

from PIL import Image

from protokoll_ki import ablage
from protokoll_ki.ablage_lesen import pdf_text
from test_ablage import _pdf_mit_text

VS = {"ziel": "Werft/2026", "name": "2026-12-10 Rechnung Bootswerft Seeblick.pdf", "sicher": 95, "wie": "KI"}
KAESTEN = lambda _bild: [(0.1, 0.1, 0.6, 0.05, "Bootswerft Seeblick Rechnung R-2026-1234")]   # wie Apples Texterkennung


def test_bild_wird_durchsuchbares_pdf(tmp_path):
    e = tmp_path / "ein"; e.mkdir()
    Image.new("RGB", (600, 800), "white").save(e / "foto.jpg")
    h = ablage.ausfuehren(VS, e / "foto.jpg", tmp_path / "ablage", True, tmp_path / "orig", kaesten=KAESTEN)
    assert h["durchsuchbar"] and "R-2026-1234" in pdf_text(Path(h["ziel_pfad"]))


def test_pdf_ohne_text_neu_aufgebaut_und_rueckgaengig(tmp_path):
    e = tmp_path / "ein"; e.mkdir()
    Image.new("RGB", (600, 800), "white").save(e / "scan.pdf", "PDF")                 # Kopierer: nur Bild, kein Text
    roh = (e / "scan.pdf").read_bytes()
    h = ablage.ausfuehren(VS, e / "scan.pdf", tmp_path / "ablage", False, tmp_path / "orig", kaesten=KAESTEN)
    assert h["durchsuchbar"] and "R-2026-1234" in pdf_text(Path(h["ziel_pfad"]))
    assert not (e / "scan.pdf").exists() and h["gesichert"]                           # verschoben: Original gesichert
    ablage.rueckgaengig(h)
    assert (e / "scan.pdf").read_bytes() == roh and not Path(h["ziel_pfad"]).exists()  # Rückgängig: Original unverändert zurück


def test_pdf_mit_text_bleibt_unveraendert(tmp_path):
    e = tmp_path / "ein"; e.mkdir()
    _pdf_mit_text(e / "r.pdf", "Bootswerft Seeblick GmbH\nRechnung Nr. R-2026-1234\nDatum 10.12.2026")
    h = ablage.ausfuehren(VS, e / "r.pdf", tmp_path / "ablage", True, tmp_path / "orig", kaesten=KAESTEN)
    assert not h["durchsuchbar"]
    assert hashlib.sha256(Path(h["ziel_pfad"]).read_bytes()).digest() == hashlib.sha256((e / "r.pdf").read_bytes()).digest()


def test_ohne_texterkennung_wie_bisher(tmp_path):
    e = tmp_path / "ein"; e.mkdir()
    Image.new("RGB", (600, 800), "white").save(e / "foto.png")
    h = ablage.ausfuehren(VS, e / "foto.png", tmp_path / "ablage", True, tmp_path / "orig")
    assert not h["durchsuchbar"] and Path(h["ziel_pfad"]).is_file()


import sys

import pytest


@pytest.mark.skipif(sys.platform != "darwin", reason="nur am Mac (Apples Texterkennung)")
def test_echte_texterkennung_am_mac(tmp_path):
    from PIL import ImageDraw, ImageFont
    from protokoll_ki.seite import texterkennung_kaesten
    e = tmp_path / "ein"; e.mkdir()
    b = Image.new("RGB", (1240, 1754), "white")
    try:
        f = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 48)
    except OSError:
        f = ImageFont.load_default()
    ImageDraw.Draw(b).text((120, 200), "Rechnung R-2026-1234 Bootswerft Seeblick", fill="black", font=f)
    b.save(e / "scan.jpg")
    h = ablage.ausfuehren(VS, e / "scan.jpg", tmp_path / "ablage", True, tmp_path / "orig", kaesten=texterkennung_kaesten)
    t = pdf_text(Path(h["ziel_pfad"]))
    assert h["durchsuchbar"] and "R-2026-1234" in t.replace(" ", "") .replace("R-2026-1234", "R-2026-1234"), t
