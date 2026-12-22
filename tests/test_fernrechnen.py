"""Rechnen auf einem anderen Mac (Vorarbeit 0.1.14): Koppeln mit Code, verschlüsselte Anfragen, kein offener Dienst — echter Dienst auf
127.0.0.1 mit einem Ersatz-Modell."""
import json
import socket

import pytest

from protokoll_ki import fernrechnen as fr


class ErsatzEngine:
    modell_name = "Ersatz-Modell"

    def fragen(self, png, aufgabe, max_tokens, zaehler=None):
        return f"Bild {len(png)} Bytes: {aufgabe}", 3, 4

    def json_fragen(self, system, text, max_tokens=300):
        return json.dumps({"system": system, "text": text})


def _frei() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close()
    return p


@pytest.fixture()
def dienst():
    cfg = {"fern_dienst": {"an": True, "port": _frei(), "geraete": {}}}
    gespeichert = []
    d = fr.FernDienst(cfg, lambda c: gespeichert.append(json.dumps(c)), lambda starten=False: ErsatzEngine(), melden=lambda t: None,
                      name="Großer Mac")
    d.anwenden()
    yield d
    d.stoppen()


def test_koppeln_und_rechnen(dienst):
    code = dienst.code_erzeugen()
    t = fr.DirektTransport("127.0.0.1", dienst.e["port"])
    k = fr.koppeln(t, code, "Kleiner Mac")
    assert k["gegenstelle"] == "Großer Mac" and k["geraet"] in dienst.geraete()
    assert dienst.geraete()[k["geraet"]]["schluessel"] == k["schluessel"]          # beide haben denselben Schlüssel abgeleitet
    r = fr.FernRechner({"adresse": "127.0.0.1", "port": dienst.e["port"], **k})
    assert r.pruefen()["modell"] == "Ersatz-Modell"
    assert r.fragen(b"\x89PNG1234", "lies", 100) == ("Bild 8 Bytes: lies", 3, 4)
    assert json.loads(r.json_fragen("sys", "text"))["text"] == "text"
    with pytest.raises(fr.FernFehler):                                             # der Code gilt nur einmal
        fr.koppeln(t, code, "Noch ein Mac")


def test_falscher_code_und_fehlversuche(dienst):
    code = dienst.code_erzeugen()
    t = fr.DirektTransport("127.0.0.1", dienst.e["port"])
    for _ in range(5):
        with pytest.raises(fr.FernFehler, match="Code falsch"):
            fr.koppeln(t, "AAAA-AAAA", "Fremder")
    with pytest.raises(fr.FernFehler):                                             # nach 5 Fehlversuchen verfallen
        fr.koppeln(t, code, "Kleiner Mac")


def test_ohne_schluessel_kein_rechnen(dienst):
    t = fr.DirektTransport("127.0.0.1", dienst.e["port"])
    k = fr.koppeln(t, dienst.code_erzeugen(), "Kleiner Mac")
    falsch = fr.Kanal(t, k["geraet"], b"\x00" * 32)
    with pytest.raises(fr.FernFehler, match="entschlüsseln"):
        falsch.anfrage("ping")
    with pytest.raises(fr.FernFehler, match="nicht \\(mehr\\) gekoppelt"):
        fr.Kanal(t, "unbekannt", fr.unb64(k["schluessel"])).anfrage("ping")
    dienst.entfernen(k["geraet"])                                                  # Kopplung gelöst → Schlüssel gilt nicht mehr
    with pytest.raises(fr.FernFehler):
        fr.Kanal(t, k["geraet"], fr.unb64(k["schluessel"])).anfrage("ping")


def test_wiedereinspielen_abgelehnt(dienst):
    t = fr.DirektTransport("127.0.0.1", dienst.e["port"])
    k = fr.koppeln(t, dienst.code_erzeugen(), "Kleiner Mac")

    class Mitschnitt(fr.Transport):
        def __init__(self):
            self.letzte = None

        def senden(self, pfad, koerper, timeout):
            self.letzte = koerper
            return t.senden(pfad, koerper, timeout)
    m = Mitschnitt()
    fr.Kanal(m, k["geraet"], fr.unb64(k["schluessel"])).anfrage("ping")
    with pytest.raises(fr.FernFehler, match="veraltet oder doppelt"):
        t.senden("/rechnen", m.letzte, 5)
    assert b"ping" not in m.letzte                                                 # Inhalt nur verschlüsselt unterwegs


def test_rueckfall_auf_diesen_mac():
    lokal = object()
    r, hinweis = fr.rechner_waehlen({"rechnen_auf": "fern", "fern_ziel": {}}, lambda: lokal)
    assert r is lokal and "rechnet auf diesem Mac" in hinweis
    r, hinweis = fr.rechner_waehlen({"rechnen_auf": "fern", "fern_ziel": {"adresse": "127.0.0.1", "port": _frei(), "geraet": "x",
                                                                          "schluessel": fr.b64(b"1" * 32)}}, lambda: lokal)
    assert r is lokal and "nicht erreichbar" in hinweis
    assert fr.rechner_waehlen({}, lambda: lokal) == (lokal, "")


def test_code_form():
    c = fr.code_neu()
    assert len(c) == 9 and c[4] == "-" and all(x in fr.CODE_ZEICHEN for x in c.replace("-", ""))
    assert fr.code_norm("ab cd-ef12") == b"ABCDEF12"
