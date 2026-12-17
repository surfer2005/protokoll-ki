"""Browser-Zugang: Protokolle und Handy-Scan über den Webserver — mit Anmeldung sieht jeder nur Eigenes, ohne Anmeldung sehen alle
alles (gemeinsamer Zugang); Freigabe erst ohne Lücken; Scan → EIN PDF im Eingang „Handy-Scans“; OpenCV.js aus der App mit Prüfsumme."""
import base64
import io
import json
import socket

import pytest
import requests

from protokoll_ki import einstellungen
from protokoll_ki.heimnetz import HeimnetzDienst
from protokoll_ki.werkbank import Werkbank

KOPF = {"X-KAI-KI": "1"}
ANTWORT = json.dumps({"titel": "Telefonat Werft – Termin Slipanlage", "abschnitte": {
    "gespraech": {"Datum / Uhrzeit": "10.12.2026, 14:20 Uhr", "Richtung": "eingehend", "Gesprächspartner": "Max Maier, Werft",
                  "Rufnummer": "07541 …"},
    "anliegen": "Termin für die Slipanlage.", "vereinbart": ["Slippen am 19.01.2027 ab 07:00 Uhr"],
    "rueckruf": [{"Was": "Termin schriftlich bestätigen", "Wer": "Paula Probe", "Bis wann": "? – bitte ergänzen"}]}})


class Modell:
    modell_name = "Qwen3.5 9B"

    def chat(self, n, max_tokens=1500, temperatur=0.3, beim_schreiben=lambda t: True, zaehler=None):
        return ANTWORT, 10, 10


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); return s.getsockname()[1]


@pytest.fixture()
def zugang(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "ORDNER", tmp_path)
    laufend = []

    def bauen(anmeldung):
        cfg = {"heimnetz": {"an": True, "port": port(), "anmeldung": anmeldung, "https": False},
               "speichern": {"pfad": str(tmp_path / "Protokolle"), "pdf": True, "docx": False}, "brief": {"firma": "Beispiel GmbH"}}
        wb = Werkbank(tmp_path, lambda: cfg, lambda: Modell(), ocr_kaesten=lambda b: [])
        d = HeimnetzDienst(cfg, engine_holen=lambda: Modell(), ram_gb=16, plaetze=1, werkbank=wb)
        assert d.starten(), d.fehler
        d.basis = f"http://127.0.0.1:{cfg['heimnetz']['port']}"
        laufend.append(d)
        return d, wb
    yield bauen
    for d in laufend:
        d.stoppen()


def anmelden(d, k, pw):
    s = requests.Session()
    assert s.post(d.basis + "/api/anmelden", json={"zugang": k, "kennwort": pw}, headers=KOPF, timeout=10).status_code == 200
    return s


def test_mit_anmeldung_jeder_sieht_nur_eigenes(zugang, tmp_path):
    d, wb = zugang("benutzer")
    d.zugaenge.anlegen("Paula Probe", "peter", "geheim123"); d.zugaenge.anlegen("Anna Fischer", "anna", "anna-kennwort")
    p, a = anmelden(d, "peter", "geheim123"), anmelden(d, "anna", "anna-kennwort")
    assert requests.get(d.basis + "/api/protokolle", timeout=5).status_code == 401
    r = p.post(d.basis + "/api/protokolle", json={"vorlage": "telefon", "text": "Werft ruft an …", "datum": "2026-12-10"}, headers=KOPF, timeout=10)
    pid = r.json()["id"]
    assert [x["id"] for x in p.get(d.basis + "/api/protokolle", timeout=5).json()["protokolle"]] == [pid]
    assert a.get(d.basis + "/api/protokolle", timeout=5).json()["protokolle"] == []
    assert a.get(d.basis + f"/api/protokolle/{pid}", timeout=5).status_code == 404               # fremdes Protokoll
    det = p.get(d.basis + f"/api/protokolle/{pid}", timeout=5).json()
    assert det["protokoll"]["stand"] == "entwurf" and len(det["luecken"]) == 1 and "Max Maier" in det["html"]
    assert wb.protokolle.laden(pid)["blatt"]["abschnitte"]["gespraech"]["Notiert von"] == "Paula Probe"
    r = p.post(d.basis + f"/api/protokolle/{pid}/freigeben", json={}, headers=KOPF, timeout=10)
    assert r.status_code == 409 and "bitte ergänzen" in r.json()["fehler"]
    l = det["luecken"][0]
    p.post(d.basis + f"/api/protokolle/{pid}/setzen", json={**l, "wert": "12.12.2026"}, headers=KOPF, timeout=10)
    r = p.post(d.basis + f"/api/protokolle/{pid}/freigeben", json={}, headers=KOPF, timeout=10)
    assert r.status_code == 200 and r.json()["stempel"].endswith("· Paula Probe")
    pdf = p.get(d.basis + f"/api/protokolle/{pid}/pdf", timeout=5)
    assert pdf.content[:5] == b"%PDF-" and (tmp_path / "Protokolle").is_dir()
    r = p.post(d.basis + f"/api/protokolle/{pid}/setzen", json={**l, "wert": "anders"}, headers=KOPF, timeout=10)
    assert r.status_code == 409                                                                   # gesperrt


def test_ohne_anmeldung_alle_sehen_alles_und_scan(zugang, tmp_path):
    from PIL import Image
    d, wb = zugang("ohne")
    s1, s2 = requests.Session(), requests.Session()
    pid = s1.post(d.basis + "/api/protokolle", json={"vorlage": "telefon", "text": "Notiz"}, headers=KOPF, timeout=10).json()["id"]
    assert [x["id"] for x in s2.get(d.basis + "/api/protokolle", timeout=5).json()["protokolle"]] == [pid]
    seiten = []
    for farbe in ("white", "gray"):
        buf = io.BytesIO(); Image.new("RGB", (300, 420), farbe).save(buf, "JPEG"); seiten.append("data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode())
    r = s2.post(d.basis + "/api/scan", json={"seiten": seiten + ["data:text/html;base64,PGgxPg=="]}, headers=KOPF, timeout=20)
    assert r.status_code == 200 and r.json()["seiten"] == 2
    pdfs = list((tmp_path / "handy-scans").glob("*.pdf"))
    assert len(pdfs) == 1 and pdfs[0].read_bytes()[:5] == b"%PDF-" and "(2 Seiten)" in pdfs[0].name
    import pypdfium2 as pdfium
    assert len(pdfium.PdfDocument(str(pdfs[0]))) == 2
    e = [x for x in json.loads((tmp_path / "ablage" / "eingaenge.json").read_text()) if x.get("handy")]
    assert e and e[0]["name"] == "Handy-Scans" and e[0]["auto"] is False


def test_scan_und_opencv_seite(zugang):
    d, _ = zugang("ohne")
    r = requests.get(d.basis + "/scan", timeout=5)
    assert r.status_code == 200 and "Fertig – senden" in r.text and "'wasm-unsafe-eval'" in r.headers["Content-Security-Policy"]
    assert "camera=(self)" in r.headers.get("Permissions-Policy", "")
    o = requests.get(d.basis + "/opencv.js", timeout=10)
    assert o.status_code == 200 and len(o.content) == 10257309
    assert "Neues Protokoll" in requests.get(d.basis + "/protokolle", timeout=5).text
