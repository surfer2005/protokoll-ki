"""Knöpfe, die bis 21.12. keine eigene Prüfung hatten („bitte das Programm endlich sauber prüfen“): je Knopf wird der echte
Klick-Weg der Seite aufgerufen (Dialoge beantwortet) und geprüft, dass das ERGEBNIS eintritt — nicht nur, dass nichts abstürzt.
Läuft auch in der gebauten Mac-App (`Protokoll KI --tests`)."""
import pytest


@pytest.fixture()
def fenster(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox
    app = QApplication.instance() or QApplication([])
    from protokoll_ki import app as appmod, einstellungen
    monkeypatch.setattr(einstellungen, "DATEI", tmp_path / "einstellungen.json")
    antworten = {"text": [], "ordner": [], "datei": []}
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: (antworten["text"].pop(0), True)))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: antworten["ordner"].pop(0)))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (antworten["datei"].pop(0), "")))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    f = appmod.Fenster(); f.show(); app.processEvents()
    yield f, app, antworten
    f.beenden()


def test_namensliste_neu_excel_entfernen(fenster, tmp_path):
    f, app, antw = fenster
    n = f.namen
    f.zeigen("namen"); app.processEvents()
    antw["text"].append("Muster, Max"); n.neu()
    assert [x["name"] for x in f.werkbank.namen.alle()] == ["Muster, Max"]
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active
    ws.append(["Name", "Funktion", "E-Mail", "Handy"]); ws.append(["Probe, Paula", "Technik", "paula@beispiel.de", "+49 170 1"])
    x = tmp_path / "namen.xlsx"; wb.save(x)
    antw["datei"].append(str(x)); n.excel()
    assert "1 neu" in n.meldung.text() and {e["name"] for e in f.werkbank.namen.alle()} == {"Muster, Max", "Probe, Paula"}
    # 0.1.13: getrennte Spalten, Papierkorb je Zeile (mit Rückfrage)
    zeile = [n.tab.item(i, 1).text() for i in range(n.tab.rowCount())].index("Probe")
    assert n.tab.item(zeile, 2).text() == "Paula"
    n.tab.cellWidget(zeile, 6).click()
    assert [e["name"] for e in f.werkbank.namen.alle()] == ["Muster, Max"]
    # Name leeren → Rückfrage „löschen?“ (hier: ja)
    z = [n.tab.item(i, 1).text() for i in range(n.tab.rowCount())].index("Muster")
    n.tab.item(z, 2).setText(""); n.tab.item(z, 1).setText("")
    assert f.werkbank.namen.alle() == []


def test_ablage_eingang_anlegen_und_protokoll_verlauf_loeschen(fenster, tmp_path):
    f, app, antw = fenster
    s = f.ablage_seite
    e = tmp_path / "Scans"; e.mkdir()
    antw["ordner"].append(str(e)); antw["text"].append("Scanner")
    s.eingang_neu()
    assert [x["name"] for x in f.ablage.z.eingaenge()] == ["Scanner"] and f.ablage.z.eingaenge()[0]["pfad"] == str(e)
    f.ablage.z.set("protokoll", [{"zeit": "x", "wer": "y", "text": "z"}]); s._protokoll_loeschen()
    assert f.ablage.z.get("protokoll", []) == []


def test_chat_ordner_anlegen(fenster, monkeypatch):
    f, app, antw = fenster
    from protokoll_ki import verlauf
    liste = f.chat.liste
    monkeypatch.setattr(liste, "ordner_fragen", lambda alt: ("Besprechungen", True))
    liste.ordner_neu()
    assert "Besprechungen" in [o["name"] for o in verlauf.ordner_liste()]
