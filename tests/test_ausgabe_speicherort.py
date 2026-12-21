"""Freigeben darf nie still scheitern: leerer/unvollständiger Speicherort und Schreibfehler → SpeicherFehler mit Grund."""
import pytest

from protokoll_ki import ausgabe


def test_leerer_speicherort_meldet_grund():
    with pytest.raises(ausgabe.SpeicherFehler, match="Kein Speicherort"):
        ausgabe.ziel_ordner("")


def test_relativer_speicherort_meldet_grund():
    with pytest.raises(ausgabe.SpeicherFehler, match="kein vollständiger"):
        ausgabe.ziel_ordner("Protokolle")


def test_schreibfehler_wird_speicherfehler(tmp_path, monkeypatch):
    def kaputt(*a, **k):
        raise PermissionError("keine Rechte")
    monkeypatch.setattr(ausgabe, "pdf_erstellen", kaputt)
    with pytest.raises(ausgabe.SpeicherFehler, match="Datenschutz & Sicherheit"):
        ausgabe.speichern({"datum": "2026-12-21", "titel": "Probe", "blatt": {"abschnitte": {}}}, {"name": "x", "abschnitte": []}, {}, tmp_path, pdf=True, docx=False)


def test_freigabe_pruefung_im_fenster(tmp_path, monkeypatch):
    """Derselbe Weg wie im Mac-Bau (`--freigabe-pruefen`): Freigeben → PDF+Word → Versand mit beiden Anhängen."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from protokoll_ki import app as appmod, einstellungen, pruefung_freigabe
    monkeypatch.setattr(einstellungen, "DATEI", tmp_path / "einstellungen.json")
    monkeypatch.setenv("HOME", str(tmp_path / "heim"))
    (tmp_path / "heim" / "Documents").mkdir(parents=True)
    f = appmod.Fenster(); f.show(); app.processEvents()
    try:
        assert pruefung_freigabe.pruefen(app, f, tmp_path / "bilder")
        assert (tmp_path / "heim" / "Documents" / "Protokolle" / "2026-12-21_Besprechungsprotokoll.pdf").is_file()
    finally:
        f.beenden()


def test_papierkorb_ohne_erlaubnis_deutsch(monkeypatch):
    """„Duplikat löschen“ ohne Erlaubnis: deutsche Meldung mit Weg zur Einstellung statt des englischen Systemtexts."""
    import sys
    import types
    from protokoll_ki import macos

    class Fehler:
        def code(self):
            return 513

        def localizedDescription(self):
            return "couldn't be moved to the trash because you don't have permission to access it."

    class FM:
        def trashItemAtURL_resultingItemURL_error_(self, *a):
            return False, None, Fehler()
    foundation = types.SimpleNamespace(NSFileManager=types.SimpleNamespace(defaultManager=lambda: FM()),
                                       NSURL=types.SimpleNamespace(fileURLWithPath_=lambda p: p))
    monkeypatch.setitem(sys.modules, "Foundation", foundation)
    monkeypatch.setattr(macos, "IST_MAC", True)
    with pytest.raises(PermissionError, match="Datenschutz & Sicherheit"):
        macos.in_papierkorb(__import__("pathlib").Path("/x/Rechnung.pdf"))


def test_word_fehler_raeumt_pdf_weg_und_meldet(tmp_path, monkeypatch):
    """Peter 21.12.: PDF geschrieben, Word scheiterte still → je Klick eine neue PDF-Kopie. Jetzt: nichts Halbes, Meldung mit Grund."""
    def kaputt(*a, **k):
        raise KeyError("default.docx")
    monkeypatch.setattr(ausgabe, "docx_erstellen", kaputt)
    p = {"datum": "2026-12-21", "titel": "Probe", "blatt": {"titel": "Probe", "abschnitte": {}}}
    v = {"id": "x", "name": "x", "abschnitte": []}
    for _ in range(3):
        with pytest.raises(ausgabe.SpeicherFehler, match="Word-Datei konnte nicht erzeugt werden"):
            ausgabe.speichern(p, v, {}, tmp_path)
    assert list(tmp_path.iterdir()) == []
