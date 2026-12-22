"""Korrigieren (Vorarbeit 0.1.14): Nachrechnen, Erwartungshorizont, Lesen mit einem Ersatz-Modell, Word-Ausgabe. Nur selbst ausgedachte,
neutrale Werte (Beispielversuch „Kalibriergerade Farbstoff“, Probe A/B) — keine echten Protokolle."""
import json
from pathlib import Path

import pytest

from protokoll_ki import korrektur_ausgabe as ka
from protokoll_ki import korrektur_rechnen as kr
from protokoll_ki.korrektur_daten import Korrekturen, KorrekturFehler, beispiel_versuch, fehler_zahl, gruppe_offen, max_punkte, \
    name_aus_datei, stati
from protokoll_ki.korrektur_lesen import auswerten, fehlerliste, horizont_vorschlagen, lesen

# Kalibrierung genau auf E = 0,005 · c + 0,002 (Doppelwerte ±0,001) → Regression m = 0,005, b = 0,002
KAL = [{"c": str(c), "e1": kr.de(0.005 * c + 0.001, 3), "e2": kr.de(0.005 * c + 0.003, 3)} for c in (0, 20, 40, 60, 80)]


def werte(**ueber):
    w = {"kalibrierung": KAL, "gleichung": {"m": "0,005", "b": "0,002", "r2": "1", "seite": "4"},
         "proben": [{"name": "Probe A", "vf": "2", "e1": "0,252", "e2": "0,262", "c1": "50,000", "c2": "52,000", "k1": "100,000",
                     "k2": "104,000", "mw": "102,000", "abw1": "-1,961", "abw2": "+1,961", "soll_abw1": "0,000", "soll_abw2": "+4,000", "seite": "5"},
                    {"name": "Probe B", "vf": "4", "e1": "0,127", "e2": "0,122", "c1": "25,000", "c2": "24,000", "k1": "100,000",
                     "k2": "96,000", "mw": "98,000", "abw1": "+2,041", "abw2": "-2,041", "soll_abw1": "0,000", "soll_abw2": "-4,000", "seite": "5"}]}
    w.update(ueber)
    return w


def test_zahlen_und_runden():
    assert kr.zahl("−0,001414") == -0.001414 and kr.zahl("+1,108 %") == 1.108 and kr.zahl("1.234,5") == 1234.5
    assert kr.zahl("nicht lesbar") is None and kr.zahl("") is None and kr.zahl(None) is None
    assert kr.stellen("61,720") == 3 and kr.stellen("197,15") == 2 and kr.stellen("16") == 0
    assert kr.de(96.1875) == "96,188"                    # kaufmännisch, nicht Banker's Rounding
    assert kr.de(-1.0961, 3, True) == "−1,096" and kr.de(12.898, 2, True) == "+12,90"
    assert kr.passt("110,432", [110.43125]) and kr.passt("197,15", [197.1513]) and not kr.passt("+1,108", [-1.096])


def test_regression_wie_excel():
    r = kr.regression(kr.kalibrier_punkte(KAL))
    assert round(r["m"], 9) == 0.005 and round(r["b"], 9) == 0.002 and r["n"] == 10
    assert kr.regression([(1, 2)]) is None


def test_nachrechnen_alles_richtig():
    a = kr.auswerten(werte(), beispiel_versuch()["rechnung"])
    pa, pb = a["proben"]
    assert [x["stand"] for x in pa["c"] + pa["konz"] + [pa["mw"]] + pa["abw_mw"] + pa["abw_soll"]] == ["passt"] * 9
    assert kr.de(pa["c"][0]["rechnung"]) == "50,000" and kr.de(pa["konz"][1]["rechnung"]) == "104,000"
    assert kr.de(pb["mw"]["rechnung"]) == "98,000"
    assert a["abweichungen"] == [] and a["sollwert"] == {"wert": 100.0, "quelle": "horizont"}
    assert kr.de(a["vergleich"]["diff"], 2) == "−4,00"


def test_falscher_rechenweg_wird_genannt_nicht_bewertet():
    w = werte()
    w["proben"][0]["abw1"] = "+2,000"        # (Mittelwert − Einzelwert) / Einzelwert = (102 − 100) / 100
    a = kr.auswerten(w, beispiel_versuch()["rechnung"])
    x = a["proben"][0]["abw_mw"][0]
    assert x["stand"] == "weicht ab" and kr.de(x["rechnung"], 3, True) == "−1,961"
    assert x["rechenweg"] == "(Mittelwert − Einzelwert) / Einzelwert"
    assert any("Probe A, %-Abweichung I vom Mittelwert: „+2,000“" in t["text"] for t in a["abweichungen"])


def test_folgefehler_und_unlesbar():
    w = werte()
    w["proben"][1]["c1"] = "nicht lesbar"
    w["proben"][1]["k2"] = None
    a = kr.auswerten(w, beispiel_versuch()["rechnung"])
    pb = a["proben"][1]
    assert pb["c"][0]["stand"] == kr.NICHT_LESBAR and pb["konz"][1]["stand"] == "fehlt"
    assert pb["c"][0]["rechnung"] is not None              # nachgerechnet wird trotzdem


def test_gleichung_im_protokoll_falsch():
    a = kr.auswerten(werte(gleichung={"m": "0,0052", "b": "0,002", "r2": "0,98", "seite": "4"}), {})
    assert a["gleichung"]["m"]["stand"] == "weicht ab" and a["gleichung"]["r2"]["stand"] == "weicht ab"
    assert a["gleichung_benutzt"] == "protokoll"           # gerechnet wird mit der Gleichung des Protokolls (Folgefehler vermeiden)


def test_punktevorschlag_nach_schema():
    v = beispiel_versuch()
    a = kr.auswerten(werte(), v["rechnung"])
    pv = kr.punkte_vorschlag(v["punkteschema"], a, {"10": "mitte"})
    z = pv["zeilen"]
    assert pv["max"] == max_punkte(v) == 1 + 5 + 10 + 1 + 16 + 2
    assert z[0]["punkte"] is None and pv["offen"] == 1          # Sollbereich fehlt → offen, nicht geraten
    assert z[1]["punkte"] == 5 and z[2]["punkte"] == 10 and z[3]["punkte"] == 0.5
    assert pv["zeilen"][4]["punkte"] == 4 and pv["zeilen"][5]["punkte"] == 3.5     # 0 % → 4 P, 4 % → 3,5 P
    assert pv["zeilen"][8]["punkte"] == 2
    assert pv["zeilen"][9]["zaehlt"] is False
    assert pv["summe"] == 5 + 10 + 0.5 + 4 + 3.5 + 4 + 3.5 + 2


def test_versuch_ablage_kopieren_export_import(tmp_path):
    k = Korrekturen(tmp_path / "k")
    vid = k.speichern(beispiel_versuch())
    k.dokument_ablegen(vid, "vorschrift", _datei(tmp_path / "v.txt", "Vorschrift"))
    did = k.durchgang_neu(vid, "Klasse A", "01.02.27")
    pdf = _pdf(tmp_path / "Person-Eins_Versuch.pdf", ["Seite eins"])
    nr = k.aufnehmen(vid, did, pdf)
    assert k.protokoll(vid, did, nr)["name"] == "Person" and k.pdf(vid, did, nr).exists()
    nid = k.kopieren(vid, "Neu", "Klasse B", "01.02.28")
    neu = k.versuch(nid)
    assert neu["kopiert_von"] and not neu["horizont_bestaetigt"] and all(s.get("pruefen") for s in neu["sollwerte"])
    assert len(neu["durchgaenge"]) == 1 and k.dokument(nid, "vorschrift").read_text() == "Vorschrift"
    assert len(k.versuch(vid)["durchgaenge"]) == 1 and k.protokolle(vid, did)          # der alte bleibt unverändert
    datei = k.exportieren(vid, tmp_path / "x.json")
    assert "durchgaenge" not in json.loads(datei.read_text())                          # Klassen bleiben auf dem Mac
    assert k.versuch(k.importieren(datei))["pruefpunkte"] == beispiel_versuch()["pruefpunkte"]
    (tmp_path / "falsch.json").write_text("{}")
    with pytest.raises(KorrekturFehler):
        k.importieren(tmp_path / "falsch.json")


def test_name_aus_dateiname():
    assert name_aus_datei("0a1b2c3d-Person_Versuch.pdf") == "Person"


def test_stati_von_hand_gewinnt_und_gruppe_offen():
    v = beispiel_versuch()
    p = {"nr": "1", "stand": "fertig", "pruefpunkte": [{"nr": 1, "stand": "ok"}, {"nr": 2, "stand": "fehlt"}], "geaendert": {"1": "mitte"},
         "werte": {"sollwert": "100"}}
    assert stati(p) == {"1": "mitte", "2": "fehlt"} and fehler_zahl(p) == 2
    offen = gruppe_offen(v, [p, dict(p, nr="2")])
    assert any("Sollbereich fehlt" in x for x in offen) and any("Seitenzahlen (2 von 2)" in x for x in offen)


class ErsatzModell:
    """Antwortet wie ein Modell — mit festen, ausgedachten Werten. Zählt die Aufrufe."""
    def __init__(self):
        self.bilder = 0
        self.modell_name = "Ersatz"

    def fragen(self, png, aufgabe, max_tokens, zaehler=None):
        assert png[:4] == b"\x89PNG"
        self.bilder += 1
        return json.dumps({"art": "druck", "seitenzahl": str(self.bilder), "name": "Person Eins" if self.bilder == 1 else "",
                           "inhalt": f"Abschrift {self.bilder}"}), 1, 1

    def json_fragen(self, system, text, max_tokens=300):
        if "Erwartungshorizont eines Laborversuchs" in system:
            return json.dumps({"sollwerte": [{"name": "VF Probe A", "wert": "2", "hinweis": ""}], "pruefpunkte": ["Kopf", "Messung"],
                               "proben": [{"name": "Probe A", "vf": "2"}], "einheit": "mg/l"})
        if "FEHLER GEZÄHLT" in system:
            assert "=== PDF-Seite 1" in text
            nrs = [int(z.split(" ")[0]) for z in text.split("Zu prüfende Prüfpunkte:\n")[1].split("\n\nProtokoll")[0].splitlines()]
            return json.dumps({"punkte": [{"nr": n, "stand": "ok" if n % 3 else "fehlt", "seite": "1", "befund": "…"} for n in nrs],
                               "fehler": [{"seite": "2", "stelle": "„x“ falsch"}] if 1 in nrs else [], "vergessen": ["Gerät"] if 1 in nrs else []})
        return json.dumps(werte())


def test_lesen_mit_ersatzmodell(tmp_path):
    v = beispiel_versuch()
    pdf = _pdf(tmp_path / "p.pdf", ["Seite eins", "Seite zwei"])
    m = ErsatzModell()
    erg = lesen(pdf, v, m, ocr=lambda png: "erkannt", seiten_ordner=tmp_path / "seiten")
    assert m.bilder == 2 and erg["name"] == "Person Eins" and erg["stand"] == "fertig"
    assert [x["nr"] for x in erg["pruefpunkte"]] == [p["nr"] for p in v["pruefpunkte"]]
    assert erg["pruefpunkte"][2]["stand"] == "fehlt" and (tmp_path / "seiten" / "2.png").exists()
    p = dict(erg, nr="1")
    a = auswerten(p, v)
    fl = fehlerliste(p, a)
    assert fl[0]["stelle"] == "„x“ falsch"
    p["gestrichen"] = ["„x“ falsch"]
    assert not fehlerliste(p, a)
    h = horizont_vorschlagen("Vorschrift", "Schema", m)
    assert h["sollwerte"][0]["pruefen"] and [x["text"] for x in h["pruefpunkte"]] == ["Kopf", "Messung"]


def test_word_ausgabe(tmp_path):
    import docx
    v = beispiel_versuch()
    p = dict(lesen(_pdf(tmp_path / "p.pdf", ["eins"]), v, ErsatzModell()), nr="1")
    dg = {"klasse": "Klasse A", "datum": "01.02.27"}
    for f in (ka.fehlerlisten, ka.punktevergabe, ka.zusammenfassung):
        z = f(v, dg, [p, dict(p, nr="2", name="Person Zwei")], tmp_path / f"{f.__name__}.docx")
        text = "\n".join(x.text for x in docx.Document(str(z)).paragraphs) + "\n".join(
            c.text for t in docx.Document(str(z)).tables for r in t.rows for c in r.cells)
        assert "Person Eins" in text and "Person Zwei" in text, f.__name__


def _datei(p: Path, text: str) -> Path:
    p.write_text(text, "utf-8")
    return p


def _pdf(p: Path, seiten: list[str]) -> Path:
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(p))
    for s in seiten:
        c.drawString(72, 720, s); c.showPage()
    c.save()
    return p
