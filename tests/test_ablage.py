"""Ablage wie Hazel: Dateiname nach Muster, Regeln vor KI, Testbetrieb vs. automatisch ab 80 %, Kopie/Verschieben, Rückgängig,
Nachtfenster, Regel aus Korrektur, Fragen im Chat. Firmen erfunden (wie im Klick-Dummy)."""
from datetime import datetime
from pathlib import Path

import pytest

from protokoll_ki import ablage as ab
from protokoll_ki.ablage_dienst import Ablage, neuer_eingang, pfad_aufloesen
from protokoll_ki.ablage_lesen import ki_erkennen, regeln_erkennen

ERK = {"art": "Rechnung", "absender": "Bootswerft Seeblick GmbH", "datum": "10.12.2026", "nummer": "R-2026-1234",
       "betrag": "2.380,00 €", "sicher": 92, "wie": "KI: Kopf „Rechnung“"}
HEUTE = datetime(2026, 12, 16, 8, 12)


def test_dateiname_nach_muster():
    assert ab.dateiname(ab.MUSTER, ERK) == "2026-12-10_Bootswerft-Seeblick_Rechnung_R-2026-1234.pdf"
    ohne_nr = {"art": "Vertrag", "absender": "Reinigungsdienst Klar", "datum": "01.12.2026", "nummer": ""}
    assert ab.dateiname(ab.MUSTER, ohne_nr) == "2026-12-01_Reinigungsdienst-Klar_Vertrag.pdf"
    unbekannt = {"art": "?", "absender": "?", "datum": "?", "nummer": ""}
    assert ab.dateiname(ab.MUSTER, unbekannt, heute=HEUTE) == "2026-12-16_Scan.pdf"
    assert ab.dateiname("{Jahr}-{Monat} {Absender} {Betrag}", ERK) == "2026-12 Bootswerft-Seeblick 2-380-00.pdf"


def test_regel_geht_vor_ki():
    regel = ab.neue_regel("absender", "Bootswerft Seeblick", "Rechnungen/{Jahr}/Bootswerft Seeblick")
    ein = {"auto": False}
    vs = ab.entscheiden("/e/Scan_20261216_0812.pdf", {**ERK, "sicher": 40}, [regel], ein)
    assert vs["ziel"] == "Rechnungen/2026/Bootswerft Seeblick" and vs["sicher"] == 99
    assert vs["wie"] == "Regel „Absender enthält „Bootswerft Seeblick““" and vs["automatisch"] is False    # Testbetrieb
    assert ab.entscheiden("/e/a.pdf", ERK, [regel], {"auto": True})["automatisch"] is True
    umlaut = ab.neue_regel("absender", "Muller", "X")
    assert ab.regel_passt(umlaut, {"absender": "Müller GmbH"}) is False and ab.regel_passt(ab.neue_regel("absender", "Mueller", "X"), {"absender": "Müller GmbH"})
    assert ab.regel_passt(ab.neue_regel("art", "Quittung", "B", op="ist"), {"art": "quittung"})


def test_automatisch_erst_ab_80_prozent():
    ein = {"auto": True}
    assert ab.entscheiden("/e/IMG_4471.jpg", {**ERK, "art": "Lieferschein", "sicher": 92}, [], ein)["automatisch"] is True
    vs = ab.entscheiden("/e/Dokument (3).pdf", {**ERK, "art": "Vertrag", "sicher": 79}, [], ein)
    assert vs["automatisch"] is False and vs["ziel"] == "Verträge/Bootswerft Seeblick"
    unklar = ab.entscheiden("/e/Scan.pdf", {"art": "?", "absender": "?", "datum": "?", "sicher": 95}, [], ein)
    assert unklar["automatisch"] is False and unklar["ziel"] == ""
    assert ab.entscheiden("/e/IMG.jpg", {**ERK, "art": "Lieferschein"}, [], ein)["ziel"] == "Lieferscheine/2026-12"
    assert ab.entscheiden("/e/IMG.jpg", ERK, [], {"auto": False})["automatisch"] is False


def _eingang(tmp_path, auto, kopie=True):
    e = tmp_path / "eingang"; e.mkdir(exist_ok=True)
    return e, neuer_eingang("Scanner-Eingang", str(e), auto=auto, kopie=kopie)


def test_kopie_verschieben_und_rueckgaengig(tmp_path):
    e, ein = _eingang(tmp_path, True)
    basis = tmp_path / "ablage"
    for kopie in (True, False):
        q = e / "Scan_20261216_0812.pdf"; q.write_bytes(b"%PDF-1.4 test")
        vs = ab.entscheiden(str(q), ERK, [], ein)
        h = ab.ausfuehren(vs, q, basis, kopie, tmp_path / "orig", "Scanner-Eingang", "Paula Probe", HEUTE)
        assert Path(h["ziel_pfad"]).read_bytes() == b"%PDF-1.4 test"
        assert q.exists() is kopie
        assert h["wie"].startswith("bestätigt von Paula Probe · KI 92 %")
        zurueck = ab.rueckgaengig(h)
        assert Path(zurueck).read_bytes() == b"%PDF-1.4 test" and not Path(h["ziel_pfad"]).exists() and h["zurueck"]
        for f in e.iterdir():
            f.unlink()


def test_nie_ueberschreiben_und_bild_wird_pdf(tmp_path):
    from PIL import Image
    e, ein = _eingang(tmp_path, True)
    basis = tmp_path / "ablage"
    vs = ab.entscheiden("x", {**ERK, "art": "Lieferschein", "absender": "Elektro Bauer KG", "nummer": "LS 88123", "datum": "15.12.2026"}, [], ein)
    assert vs["name"] == "2026-12-15_Elektro-Bauer_Lieferschein_LS-88123.pdf"
    for i in range(2):
        bild = e / "IMG_4471.jpg"; Image.new("RGB", (40, 60), "white").save(bild)
        h = ab.ausfuehren(vs, bild, basis, False, tmp_path / "orig", "Belege vom iPhone")
    assert Path(h["ziel_pfad"]).name == "2026-12-15_Elektro-Bauer_Lieferschein_LS-88123 (2).pdf"
    assert Path(h["ziel_pfad"]).read_bytes()[:5] == b"%PDF-" and not bild.exists() and h["gesichert"]
    assert ab.rueckgaengig(h).endswith("IMG_4471.jpg") and bild.exists()


def test_nachtfenster():
    assert ab.in_nachtfenster(datetime(2026, 12, 16, 23, 0)) and ab.in_nachtfenster(datetime(2026, 12, 17, 5, 59))
    assert not ab.in_nachtfenster(datetime(2026, 12, 17, 6, 0)) and not ab.in_nachtfenster(datetime(2026, 12, 16, 21, 59))
    assert ab.jetzt_lesen({"wann": "sofort"}, datetime(2026, 12, 16, 12, 0))
    assert not ab.jetzt_lesen({"wann": "nachts"}, datetime(2026, 12, 16, 12, 0))
    assert ab.naechste_nacht(datetime(2026, 12, 16, 12, 0)) == datetime(2026, 12, 16, 22, 0)


def test_regel_aus_korrektur():
    r = ab.regel_aus_korrektur(ERK, "Rechnungen/2026/Bootswerft Seeblick", "Werft/2026/Rechnungen")
    assert r["wert"] == "Bootswerft Seeblick" and r["ziel"] == "Werft/{Jahr}/Rechnungen" and r["quelle"] == "aus Korrektur"
    assert ab.regel_aus_korrektur({"absender": "?"}, "", "X") is None
    assert ab.regel_aus_korrektur(ERK, "A", "A") is None


def test_dienst_testbetrieb_dann_automatisch(tmp_path):
    ordner = tmp_path / "zustand"
    a = Ablage(ordner, uhr=lambda: HEUTE)
    e, ein = _eingang(tmp_path, False)
    a.z.set("eingaenge", [ein]); a.z.set("einstellung", {"ziel_basis": str(tmp_path / "ablage")})
    pdf = e / "Rechnung.pdf"
    _pdf_mit_text(pdf, "Bootswerft Seeblick GmbH\nRechnung Nr. R-2026-1234\nDatum 10.12.2026\nGesamtbetrag 2.380,00 €")
    vs = a.verarbeiten(ein, pdf)
    assert vs and "id" in vs and len(a.z.vorschlaege()) == 1                     # Testbetrieb: nur Vorschlag
    assert a.verarbeiten(ein, pdf) is None                                        # nicht doppelt
    h, regel = a.ablegen(vs["id"], ziel="Werft/2026", wer="Paula Probe")
    assert Path(h["ziel_pfad"]).exists() and pdf.exists() and regel["ziel"] == "Werft/{Jahr}"     # Kopie, Regel-Vorschlag
    a.regel_dazu(regel)
    assert a.z.vorschlaege() == [] and a.stand_schreiben()["vorschlaege"] == 0
    a.zurueck(h["id"])
    assert not Path(h["ziel_pfad"]).exists() and a.z.verlauf()[0]["zurueck"]
    # automatisch: Regel trifft → 99 % → selbst abgelegt
    ein["auto"] = True; a.z.set("eingaenge", [ein])
    pdf2 = e / "Rechnung2.pdf"
    _pdf_mit_text(pdf2, "Bootswerft Seeblick GmbH\nRechnung Nr. R-2026-1301\nDatum 16.12.2026")
    h2 = a.verarbeiten(ein, pdf2)
    assert h2["wie"].startswith("automatisch · Regel") and "Werft/2026" in h2["ziel_pfad"]
    assert "1 hat die App selbst abgelegt" in ab.heute_text(a.z.verlauf(), a.z.vorschlaege(), HEUTE)
    assert ab.suchen("Seeblick 1301", a.z.verlauf(), tmp_path / "ablage")[0]["name"].endswith("R-2026-1301.pdf")
    a.pausieren(3600)
    assert a.verarbeiten(ein, e / "nix.pdf") is None and a.pausiert()


def _pdf_mit_text(pfad, text):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(pfad))
    y = 800
    for z in text.splitlines():
        c.drawString(50, y, z); y -= 20
    c.save()


def test_erkennung_ohne_modell_und_mit_ki():
    t = "Elektro Bauer KG\nLieferschein Nr. LS 88123\nDatum: 15.12.2026"
    e = regeln_erkennen(t)
    assert e["art"] == "Lieferschein" and e["datum"] == "15.12.2026" and e["sicher"] <= 60 and e["absender"] == "Elektro Bauer KG"
    antwort = '{"art": "rechnung", "absender": "Bootswerft Seeblick GmbH", "datum": "10.12.2026", "nummer": "R-2026-1234", "sicher": 97, "ziel": "Gibt es nicht"}'
    k = ki_erkennen("…", lambda s, t: antwort, ["Rechnungen", "Belege"])
    assert k["art"] == "Rechnung" and k["sicher"] == 97 and k["ziel"] == ""
    assert ki_erkennen("…", lambda s, t: '{"art": "Kuchen", "sicher": 90}', [])["sicher"] <= 50


def test_smb_pfad():
    assert pfad_aufloesen("smb://server/Scan/Peter") == Path("/Volumes/Scan/Peter")
    assert str(pfad_aufloesen("~/x")).endswith("/x")


def test_eingang_vorgaben():
    e = neuer_eingang("Handy-Scans", "~/Scans")
    assert e["auto"] is False and e["kopie"] is True and e["wann"] == "sofort"
    with pytest.raises(ValueError):
        neuer_eingang("", "x")


def test_neue_arten_haben_ordner_auch_mit_alter_einstellung():
    """0.1.7 (Peter 19.12.): Protokoll, Versicherung, Steuer, Personal, Arzt … — eine vor 0.1.7 gespeicherte Ordnerliste kennt sie nicht,
    trotzdem landen sie im richtigen Ordner statt unter Sonstiges."""
    from datetime import datetime
    from protokoll_ki import ablage as ab
    alt = {k: v for k, v in ab.ART_ORDNER.items() if k in ("Rechnung", "Brief", "Sonstiges")}
    for art, erwartet in (("Protokoll", "Protokolle/2026"), ("Versicherung", "Versicherungen/Allianz/2026"), ("Steuer", "Steuer/2026"),
                          ("Personal", "Personal/2026"), ("Arzt", "Arzt/2026")):
        erk = {"art": art, "absender": "Allianz", "datum": "10.12.2026", "nummer": "", "betrag": "", "sicher": 95}
        vs = ab.entscheiden("/x/a.pdf", erk, [], {"auto": True}, ab.MUSTER, "", alt, datetime(2026, 12, 19))
        assert vs["ziel"] == erwartet, (art, vs["ziel"])
    assert "Protokoll" in ab.ARTEN and "Besprechungsprotokoll" in ab.ART_HINWEIS


def test_verlauf_loeschen(tmp_path):
    from protokoll_ki.ablage_dienst import Ablage
    a = Ablage(tmp_path / "z")
    a.z.set("verlauf", [{"name": "x"}, {"name": "y"}])
    assert a.verlauf_loeschen() == 2 and a.z.verlauf() == []
    assert any("Verlauf gelöscht" in p["text"] for p in a.z.get("protokoll", []))


def test_fristen_und_erinnerung(tmp_path):
    """0.1.8: Frist aus der Erkennung, Erinnerung höchstens einmal, Kalendereintrag."""
    from datetime import datetime
    from protokoll_ki import ablage as ab
    from protokoll_ki.ablage_dienst import Ablage
    from protokoll_ki.ablage_lesen import frist_datum
    assert frist_datum("5.1.27") == "05.01.2027" and frist_datum("2026-12-24") == "24.12.2026" and frist_datum("bald") == ""
    a = Ablage(tmp_path / "z", uhr=lambda: datetime(2026, 12, 19, 9))
    a.z.set("verlauf", [{"id": "h1", "name": "2026-12-01_Finanzamt_Steuer.pdf", "ziel_pfad": "/a/b.pdf",
                         "erkennung": {"art": "Steuer", "absender": "Finanzamt", "frist": "24.12.2026"}},
                        {"id": "h2", "name": "x.pdf", "erkennung": {"art": "Rechnung", "frist": "30.01.2027"}}])
    f = a.fristen()
    assert [x["id"] for x in f] == ["h1", "h2"] and f[0]["tage"] == 5
    assert [x["id"] for x in a.fristen_erinnern()] == ["h1"]
    assert a.fristen_erinnern() == []                       # nur einmal
    assert "in 5 Tagen" in ab.frist_text(f[0]) and "DTSTART;VALUE=DATE:20261224" in ab.ics(f[0])


def test_suche_findet_auch_im_inhalt():
    from protokoll_ki import ablage as ab
    v = [{"name": "2026-12-01_Allianz_Versicherung.pdf", "ziel": "Versicherungen/Allianz/2026", "ziel_pfad": "/x/a.pdf",
          "erkennung": {"art": "Versicherung", "absender": "Allianz"}, "text": "Ihre Betriebshaftpflicht Police Nr. 4711"}]
    assert ab.suchen("Police Betriebshaftpflicht", v)


def test_update_vergleich_und_neueste():
    import json
    from protokoll_ki import aktualisieren as akt
    assert akt.neuer("0.1.10", "0.1.9") and not akt.neuer("0.1.7", "0.1.7") and not akt.neuer("0.1.6", "0.1.7")
    roh = json.dumps({"tag_name": "v0.1.8", "html_url": "u", "assets": [
        {"name": "Protokoll-KI-macOS-0.1.8.dmg", "browser_download_url": "d"},
        {"name": "Protokoll-KI-macOS-0.1.8.zip", "browser_download_url": "z", "size": 5, "digest": "sha256:abc"}]})
    i = akt.neueste(holen=lambda url: roh)
    assert i == {"version": "0.1.8", "zip_url": "z", "sha256": "abc", "groesse": 5, "seite": "u"}


def test_modell_fehler_wird_gezeigt_und_noch_einmal_lesen(tmp_path, monkeypatch):
    """0.1.15: statt „EngineFehler“ der Grund; kurzer zweiter Anlauf; „Noch einmal lesen“ holt die Erkennung nach."""
    from protokoll_ki import ablage_lesen, fehlerprotokoll
    from protokoll_ki.engine import EngineFehler
    monkeypatch.setattr("time.sleep", lambda s: None)
    notiert = []; monkeypatch.setattr(fehlerprotokoll, "ausnahme", lambda wo, ex, datei=None: notiert.append((wo, str(ex))))
    fragen = []

    class Modell:
        kaputt = True

        def json_fragen(self, system, text, max_tokens=300):
            fragen.append(len(text)); text.encode("utf-8")               # halbe Sonderzeichen sind weg
            if self.kaputt:
                raise EngineFehler('Modell (500): {"error":{"message":"Compute error."}}')
            return '{"art": "Werbung", "absender": "Rose Muster", "datum": "20.11.2024", "sicher": 85, "wie": "Angebote"}'
    m = Modell(); ein = tmp_path / "ein"; ein.mkdir()
    a = Ablage(tmp_path / "ablage", modell_holen=lambda: m)
    e = neuer_eingang("Scan", str(ein)); a.z.set("eingaenge", [e])
    p = ein / "Gescanntes Dokument.txt"; p.write_text("NEUERÖFFNUNG ANGEBOTE Muster Imbiss\n" * 200, "utf-8")
    vs = a.verarbeiten(e, p)
    assert len(fragen) == 2 and fragen[1] < fragen[0] < 6100
    assert "zu wenig Arbeitsspeicher" in vs["wie"] and "EngineFehler" not in vs["wie"] and "Compute error" in notiert[0][1]
    assert "Gescanntes" not in vs["name"]
    m.kaputt = False
    neu = a.noch_einmal(vs["id"])
    assert neu["erkennung"]["art"] == "Werbung" and len(a.z.vorschlaege()) == 1
    assert ablage_lesen.ki_erkennen("a \ud83d b", m.json_fragen, [])["art"] == "Werbung"


def test_dienst_benutzt_modell_des_fensters(monkeypatch):
    from protokoll_ki.engine import Engine
    monkeypatch.setattr(Engine, "bereit", lambda self: self.port == 4711)
    assert Engine.mitbenutzen("qwen35-9b", 4711).port == 4711 and Engine.mitbenutzen("qwen35-9b", 4712) is None


def test_speicherfehler_startet_modell_neu(monkeypatch):
    """Protokoll vom 22.12.: nach „Insufficient Memory“ scheitert jede weitere Frage, bis llama-server neu startet."""
    from protokoll_ki import engine as en
    e = en.Engine("qwen35-9b", plaetze=1); z = {"kaputt": True, "starts": 0}

    class R:
        def __init__(self, code, text="", daten=None): self.status_code, self.text, self.daten = code, text, daten
        def json(self): return self.daten
    fehler = '{"error":{"code":500,"message":"Compute error.","type":"server_error"}}'
    monkeypatch.setattr(en.requests, "post", lambda *a, **k: R(500, fehler) if z["kaputt"] else R(200, "", {"choices": [{"message": {"content": "{}"}}]}))
    monkeypatch.setattr(e, "stoppen", lambda: None)

    def starten(heilt=True):
        z["starts"] += 1; z["kaputt"] = not heilt
    monkeypatch.setattr(e, "starten", starten)
    assert e.json_fragen("s", "t") == "{}" and z["starts"] == 1
    z["kaputt"] = True; monkeypatch.setattr(e, "starten", lambda: starten(False))
    with pytest.raises(en.EngineFehler):
        e.json_fragen("s", "t")
    assert z["starts"] == 2                                              # genau ein neuer Versuch, keine Schleife
    # Chat (gestreamt) ebenso
    laeufe = []
    monkeypatch.setattr(e, "_strom_einmal", lambda *a: (_ for _ in ()).throw(en.EngineFehler("Modell: Compute error.")) if not laeufe.append(1) and len(laeufe) == 1 else ("Hallo", 1, 1))
    assert e.chat([{"role": "user", "content": "x"}])[0] == "Hallo" and z["starts"] == 3


def test_anderes_modell_abwarten(tmp_path, monkeypatch):
    from protokoll_ki import engine as en
    pid = tmp_path / "x.pid"; bereit = iter([500, 500, 200])
    monkeypatch.setattr(en.time, "sleep", lambda s: None)
    monkeypatch.setattr(en, "_laeuft", lambda p: True); monkeypatch.setattr(en, "_ist_llama", lambda p: True)
    monkeypatch.setattr(en.requests, "get", lambda *a, **k: type("R", (), {"status_code": next(bereit)})())
    pid.write_text("123"); assert en.anderes_abwarten(1, pid) is True
    bereit = iter([500]); pid.unlink(); assert en.anderes_abwarten(1, pid) is False       # niemand lädt → selbst starten
