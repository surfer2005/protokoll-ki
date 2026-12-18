"""Protokolle: Vorlagen, Lücken, Freigabe-Sperre, Dateiname, Entwurf aus der KI-Antwort, Chat-Absichten, Ausgabe PDF/Word.
Namen wie im Klick-Dummy (erfunden)."""
from datetime import datetime

import pytest

from protokoll_ki import absicht, entwurf, vorlagen as vl
from protokoll_ki.protokolle import Protokolle, dateiname, datum_de, vermerk_text
from protokoll_ki.vorlagen import LUECKE, GesperrtFehler, LueckenFehler, Vorlagen, VorlagenFehler

TEILNEHMER = ["Brenner, Frank", "Kaiser, Thomas", "Zeller, Uwe", "Probe, Paula"]


def blatt_besprechung(bis=("", "", "")):
    return {"titel": "Einsatzplanung – Abstimmung Dienstplanung", "abschnitte": {
        "rahmen": {"Datum": "12.01.2027, 08:00 Uhr", "Art / Ort": "Teams", "Teilnehmer": "Frank Brenner, Thomas Kaiser", "Protokoll": "Paula Probe"},
        "themen": [{"Nr.": "1", "Thema": "Dienstplanung", "Inhalt / Ergebnis": "Abbildung im gleichen Aufbau.", "Verantwortlich": "Uwe Zeller"}],
        "aufgaben": [{"Aufgabe": "Bedeutung der Kürzel liefern", "Verantwortlich": "Uwe Zeller", "Bis wann": bis[0]},
                     {"Aufgabe": "Liste der KV-Schiffsführer zusammenstellen", "Verantwortlich": "Thomas Kaiser", "Bis wann": bis[1]},
                     {"Aufgabe": "Entscheidung Startzeitpunkt", "Verantwortlich": "Frank Brenner", "Bis wann": bis[2]}],
        "termin": "26.01.2027, 08:00 Uhr"}}


def test_drei_vorlagen_wie_im_dummy(tmp_path):
    alle = Vorlagen(tmp_path).alle()
    assert [v["name"] for v in alle] == ["Besprechungsprotokoll", "Telefonnotiz", "Begehung / Abnahme"]
    b = Vorlagen(tmp_path).holen("begehung")
    assert [a["titel"] for a in b["abschnitte"]] == ["Rahmendaten", "Festgestellte Mängel", "Ohne Mängel", "Ergebnis", "Unterschriften"]
    assert b["abschnitte"][1]["spalten"] == ["Nr.", "Stelle", "Mangel", "Foto", "Zuständig", "Frist"]


def test_vorlage_aus_bitte(tmp_path):
    alle = Vorlagen(tmp_path).alle()
    assert vl.vorlage_aus_bitte("mach eine Telefonnotiz", alle) == "telefon"
    assert vl.vorlage_aus_bitte("Protokoll der Begehung bitte", alle) == "begehung"
    assert vl.vorlage_aus_bitte("Besprechungsprotokoll", alle) == "besprechung"
    assert vl.vorlage_aus_bitte("Protokoll erstellen", alle) is None


def test_eigene_vorlage_export_import(tmp_path):
    v = Vorlagen(tmp_path / "a")
    eigen = v.speichern({"name": "Übergabe Schicht", "abschnitte": [{"titel": "Punkte", "art": "liste"},
                                                                    {"titel": "Offen", "art": "tabelle", "spalten": ["Was", "Bis wann"], "pflicht": ["Bis wann"]}]})
    assert eigen["id"] == "ubergabe-schicht" or eigen["id"] == "uebergabe-schicht"
    datei = v.exportieren(eigen["id"])
    w = Vorlagen(tmp_path / "b")
    neu = w.importieren(datei)
    assert neu["name"] == "Übergabe Schicht" and w.holen(neu["id"])["abschnitte"][1]["pflicht"] == ["Bis wann"]
    with pytest.raises(VorlagenFehler):
        w.speichern({"name": "x", "abschnitte": [{"titel": "t", "art": "tabelle"}]})
    with pytest.raises(VorlagenFehler):
        w.importieren(b"kein json")
    kopie = w.importieren(Vorlagen(tmp_path).exportieren("telefon"))       # eingebaute → eigene Kopie, überschreibt nichts
    assert kopie["id"] != "telefon" and "(Kopie)" in kopie["name"]


def test_luecken_und_pflichtspalten(tmp_path):
    v = Vorlagen(tmp_path).holen("besprechung")
    b = vl.normalisieren(blatt_besprechung(), v)
    assert all(z["Bis wann"] == LUECKE for z in b["abschnitte"]["aufgaben"])      # leer in Pflichtspalte → Lücke
    assert len(vl.luecken(b, v)) == 3
    b2 = vl.normalisieren(blatt_besprechung(("19.01.2027", "20.01.2027", "21.01.2027")), v)
    assert vl.luecken(b2, v) == []
    b2["abschnitte"]["termin"] = "?"
    assert [x["abschnitt"] for x in vl.luecken(b2, v)] == ["termin"]


def test_freigabe_nur_ohne_luecken_dann_gesperrt(tmp_path):
    v = Vorlagen(tmp_path).holen("besprechung")
    ps = Protokolle(tmp_path / "p")
    p = ps.neu(v, "Einsatzplanung – Abstimmung Dienstplanung", "2027-01-12", blatt_besprechung(), teilnehmer=TEILNEHMER)
    with pytest.raises(LueckenFehler) as fehler:
        ps.freigeben(p["id"], v, "Paula Probe")
    assert len(fehler.value.luecken) == 3
    b = p["blatt"]
    for z, d in zip(b["abschnitte"]["aufgaben"], ("19.01.2027", "20.01.2027", "21.01.2027")):
        z["Bis wann"] = d
    ps.aendern(p["id"], blatt=b)
    frei = ps.freigeben(p["id"], v, "Paula Probe", datetime(2027, 1, 12, 9, 41))
    assert frei["stand"] == "freigegeben" and frei["stempel"] == "12.01.2027 09:41 · Paula Probe"
    with pytest.raises(GesperrtFehler):
        ps.aendern(p["id"], titel="anders")
    with pytest.raises(GesperrtFehler):
        ps.loeschen(p["id"])
    assert ps.freigeben(p["id"], v, "Jemand anderes")["stempel"] == "12.01.2027 09:41 · Paula Probe"    # Stempel bleibt
    ps.versand_vermerken(p["id"], "mail", ["Brenner, Frank", "Kaiser, Thomas"], datetime(2027, 1, 12, 9, 45))
    assert ps.laden(p["id"])["versand"][0]["text"] == "12.01. 09:45 · E-Mail an Frank Brenner, Thomas Kaiser"


def test_liste_je_besitzer_und_suche(tmp_path):
    v = Vorlagen(tmp_path).holen("telefon")
    ps = Protokolle(tmp_path / "p")
    ps.neu(v, "Telefonat Werft – Termin Slipanlage", "2026-12-10", besitzer="anna")
    ps.neu(v, "Rückruf Elektro", "2026-12-11", besitzer="peter")
    assert [p["titel"] for p in ps.liste("anna")] == ["Telefonat Werft – Termin Slipanlage"]
    assert len(ps.liste()) == 2
    assert [p["titel"] for p in ps.liste(q="werft slip")] == ["Telefonat Werft – Termin Slipanlage"]
    assert [p["titel"] for p in ps.liste(q="10.12.2026")] == ["Telefonat Werft – Termin Slipanlage"]


def test_dateiname_wie_dummy():
    assert dateiname("2027-01-12", "Einsatzplanung – Abstimmung Dienstplanung") == "2027-01-12_Einsatzplanung-Abstimmung-Dienstplanung"
    assert dateiname("2026-12-02", "Begehung Steg 3 Friedrichshafen") == "2026-12-02_Begehung-Steg-3-Friedrichshafen"
    assert len(dateiname("2026-01-01", "x" * 80)) == 11 + 40
    assert datum_de("2027-01-12") == "12.01.2027"
    assert vermerk_text(datetime(2026, 12, 17, 10, 41), "whatsapp", ["Maier, Max"]) == "17.12. 10:41 · WhatsApp an Max Maier"


def test_entwurf_aus_antwort(tmp_path):
    v = Vorlagen(tmp_path).holen("telefon")
    antwort = ('Hier ist das Protokoll:\n```json\n{"titel": "Telefonat Werft – Termin Slipanlage", "abschnitte": {'
               '"gespraech": {"Datum / Uhrzeit": "10.12.2026, 14:20 Uhr", "Richtung": "eingehend", "Gesprächspartner": "Max Maier, Werft"},'
               '"anliegen": "Termin für die Slipanlage zur Winterrevision.", "vereinbart": ["Slippen am 19.01.2027 ab 07:00 Uhr"],'
               '"rueckruf": [{"Was": "Termin schriftlich bestätigen", "Wer": "Paula Probe", "Bis wann": ""}]}}\n```')
    b = entwurf.blatt_aus_antwort(antwort, v, {"verfasser": "Paula Probe"})
    g = b["abschnitte"]["gespraech"]
    assert g["Notiert von"] == "Paula Probe" and g["Rufnummer"] == LUECKE
    assert b["abschnitte"]["rueckruf"][0]["Bis wann"] == LUECKE
    assert len(vl.luecken(b, v)) == 2
    leer = entwurf.blatt_aus_antwort("Das kann ich nicht.", v, {})
    assert leer["titel"] == LUECKE and leer["abschnitte"]["gespraech"]["Gesprächspartner"] == LUECKE
    assert "NUR JSON" in entwurf.anweisung(v, {"datum": "10.12.2026"}) and LUECKE in entwurf.anweisung(v, {})
    assert entwurf.json_finden('{"a": "x } y", "b": {"c": 1}} Rest') == {"a": "x } y", "b": {"c": 1}}


def test_absichten_im_chat():
    assert absicht.erkennen("Protokoll erstellen") == {"art": "protokoll"}
    assert absicht.erkennen("jetzt Protokoll") == {"art": "protokoll"}
    assert absicht.erkennen("mach eine Telefonnotiz") == {"art": "protokoll"}
    assert absicht.erkennen("schick das Protokoll per WhatsApp") == {"art": "versenden", "weg": "whatsapp"}
    assert absicht.erkennen("Schick das Protokoll") == {"art": "versenden", "weg": "mail"}
    assert absicht.erkennen("Was ist heute reingekommen?") == {"art": "eingang"}
    assert absicht.erkennen("Wo liegt die Rechnung von Bootswerft Seeblick?") == {"art": "suchen", "begriff": "Rechnung von Bootswerft Seeblick"}
    assert absicht.erkennen("Schreib mir einen kurzen Aushang") == {"art": "chat"}


def test_pdf_und_word(tmp_path):
    from protokoll_ki import ausgabe
    v = Vorlagen(tmp_path).holen("begehung")
    ps = Protokolle(tmp_path / "p")
    b = {"abschnitte": {"rahmen": {"Datum": "02.12.2026, 09:30 Uhr", "Ort": "Hafen Friedrichshafen, Steg 3", "Anlass": "Jahresbegehung",
                                   "Teilnehmer": "Thomas Kaiser, Uwe Zeller, Paula Probe"},
                        "maengel": [{"Stelle": "Steg 3, Platz 12–14", "Mangel": "Lose Bohle, Stolpergefahr", "Zuständig": "Werkstatt", "Frist": ""}],
                        "ohne": "Geländer geprüft – in Ordnung.", "ergebnis": "Steg 3 bleibt in Betrieb."}}
    p = ps.neu(v, "Begehung Steg 3 Friedrichshafen", "2026-12-02", b)
    brief = {"firma": "Bodensee-Schiffsbetriebe GmbH", "fuss": "Zeile 1\nZeile 2", "farbe": "#0B6E4F", "logo_text": "BSB"}
    d = ausgabe.speichern(p, v, brief, tmp_path / "aus")
    assert open(d["pdf"], "rb").read(5) == b"%PDF-" and d["docx"].endswith(".docx")
    d2 = ausgabe.speichern(p, v, brief, tmp_path / "aus")            # nie überschreiben
    assert d2["pdf"].endswith("(2).pdf")
    import pypdfium2 as pdfium
    text = pdfium.PdfDocument(d["pdf"])[0].get_textpage().get_text_bounded()
    assert "Begehung / Abnahme" in text and "Seite 1 von 1" in text and "? – bitte" in text
    from docx import Document
    doc = Document(d["docx"])
    assert any("Festgestellte Mängel" in x.text for x in doc.paragraphs)
    assert "Lose Bohle" in ausgabe.html_vorschau(p, v, brief)


def test_langer_satz_mit_protokoll_ist_chat():
    """Peter 18.12.: erst chatten, am Ende „Protokoll erstellen“ — ein langer Satz mit „Protokoll“ darin ist kein Befehl."""
    lang = ("Ich möchte ein Protokoll an die Geschäftsleitung erstellen kannst du mir dabei helfen und zwar geht es darum "
            "wir haben den Kai endlich fertig entwickelt")
    assert absicht.erkennen(lang) == {"art": "chat"}
    assert absicht.erkennen("Kannst du mir helfen, eine Mail-Notiz an das Team zu formulieren, in der steht, dass wir am Montag starten?") == {"art": "chat"}
    assert absicht.erkennen("Ich möchte ein Protokoll erstellen") == {"art": "protokoll"}
