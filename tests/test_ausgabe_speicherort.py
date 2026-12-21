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
