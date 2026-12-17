"""Ordner für Chats (Protokoll KI 0.1.2, Peter 17.12.: „vielleicht noch neuer Ordner“)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from protokoll_ki import einstellungen, verlauf


@pytest.fixture
def ablage(monkeypatch, tmp_path):
    monkeypatch.setattr(einstellungen, "ORDNER", tmp_path)
    return tmp_path


def test_ordner_anlegen_verschieben_loeschen(ablage):
    a = verlauf.speichern({"titel": "Brief", "nachrichten": [{"role": "user", "content": "x"}]})
    b = verlauf.speichern({"titel": "Notiz", "nachrichten": [{"role": "user", "content": "y"}]})
    vorher = {e["id"]: e["geaendert"] for e in verlauf.liste()}
    o = verlauf.ordner_anlegen("  Kunden  ")
    assert o["name"] == "Kunden" and verlauf.ordner_liste() == [o]
    verlauf.verschieben(a["id"], o["id"])
    li = {e["id"]: e for e in verlauf.liste()}
    assert len(li) == 2 and li[a["id"]]["ordner"] == o["id"] and li[b["id"]]["ordner"] is None
    assert {k: v["geaendert"] for k, v in li.items()} == vorher                  # Verschieben ändert die Reihenfolge nicht
    with pytest.raises(ValueError):
        verlauf.verschieben(b["id"], "ogibtsnicht")
    with pytest.raises(ValueError):
        verlauf.ordner_anlegen("   ")
    verlauf.ordner_umbenennen(o["id"], "Kundenbriefe"); verlauf.ordner_zu(o["id"], True)
    assert verlauf.ordner_liste()[0] == {**o, "name": "Kundenbriefe", "zu": True}
    verlauf.ordner_loeschen(o["id"])
    assert verlauf.ordner_liste() == [] and all(e["ordner"] is None for e in verlauf.liste()) and len(verlauf.liste()) == 2


def test_liste_zeigt_ordner_oben_und_klappt(ablage):
    from protokoll_ki.gespraechsliste import ORDNER, GespraechsListe
    QApplication.instance() or QApplication([])
    a = verlauf.speichern({"titel": "Brief", "nachrichten": [{"role": "user", "content": "x"}]})
    verlauf.speichern({"titel": "Notiz", "nachrichten": [{"role": "user", "content": "y"}]})
    o = verlauf.ordner_anlegen("Kunden"); verlauf.verschieben(a["id"], o["id"])
    gl = GespraechsListe()
    texte = [gl.liste.item(i).text().strip() for i in range(gl.liste.count())]
    assert texte == ["▾  Kunden  (1)", "Brief", "Notiz"]
    geoeffnet = []; gl.oeffnen.connect(geoeffnet.append)
    gl._geklickt(gl.liste.item(0))                                             # Ordner zuklappen
    assert [gl.liste.item(i).text().strip() for i in range(gl.liste.count())] == ["▸  Kunden  (1)", "Notiz"]
    assert gl.liste.item(0).data(ORDNER) == o["id"] and not geoeffnet
    gl._geklickt(gl.liste.item(1)); assert geoeffnet == [gl.liste.item(1).data(Qt.UserRole)]
    gl.suche.setText("brief")                                                  # Suche: flach, ohne Ordner
    assert [gl.liste.item(i).text().strip() for i in range(gl.liste.count())] == ["Brief"]
    menue = gl.menue_bauen(a["id"])
    assert "In Ordner verschieben" in [x.text() for x in menue.actions()]
