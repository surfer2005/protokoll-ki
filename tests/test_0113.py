"""0.1.13: Meine Angaben (ein Ort für den App-Benutzer), Namensliste mit Nachname/Vorname und „Ich“, Brief (Name unter dem Gruß,
Anschrift zuerst), Ablage (eigene Firma nie Partner, Name aus dem Dateinamen), Fehlerprotokoll."""
import json
from datetime import datetime

from protokoll_ki import brief, fehlerprotokoll, meine_angaben as ma
from protokoll_ki.ablage_lesen import absender_pruefen, ist_eigen, name_aus_dateiname
from protokoll_ki.namensliste import Namensliste, zeilen_aus_tabelle
from protokoll_ki.werkbank import brief_aus


# ---------- Meine Angaben ----------
def test_uebernahme_aus_bisherigen_feldern():
    cfg = {"verfasser": "Paula Probe", "verfasser_namensliste": "Probe, Paula",
           "brief": {"firma": "Beispiel GmbH", "absender": "Beispiel GmbH · Musterweg 7 · 12345 Beispielstadt",
                     "infos": "Telefon: 01234 5678\nE-Mail: paula@example.org"}}
    assert ma.uebernehmen(cfg) is True
    a = ma.angaben(cfg)
    assert a == {"nachname": "Probe", "vorname": "Paula", "firma": "Beispiel GmbH", "strasse": "Musterweg 7", "plz": "12345",
                 "ort": "Beispielstadt", "telefon": "01234 5678", "email": "paula@example.org"}
    assert cfg["verfasser"] == "Paula Probe" and cfg["verfasser_namensliste"] == "Probe, Paula"
    assert ma.uebernehmen(cfg) is False                     # nur einmal


def test_uebernahme_ueberschreibt_nichts():
    cfg = {"ich": {"nachname": "Muster", "vorname": "Max"}, "verfasser": "Paula Probe"}
    ma.uebernehmen(cfg)
    assert ma.angaben(cfg)["nachname"] == "Muster" and cfg["verfasser"] == "Max Muster"


def test_abgeleitet_absender_infos_begruessung():
    a = {"nachname": "Probe", "vorname": "Paula", "firma": "", "strasse": "Musterweg 7", "plz": "12345", "ort": "Beispielstadt",
         "telefon": "01234 5678", "email": "paula@example.org"}
    assert ma.absenderzeile(a) == "Paula Probe · Musterweg 7 · 12345 Beispielstadt"      # ohne Firma: der Name
    assert ma.absenderzeile({**a, "firma": "Beispiel GmbH"}).startswith("Beispiel GmbH · ")
    assert ma.infos(a) == ["Telefon: 01234 5678", "E-Mail: paula@example.org"]
    assert ma.begruessung(a, datetime(2026, 12, 22, 8)) == "Guten Morgen, Paula Probe"
    assert ma.begruessung(a, datetime(2026, 12, 22, 14)) == "Guten Tag, Paula Probe"
    assert ma.begruessung(a, datetime(2026, 12, 22, 20)) == "Guten Abend, Paula Probe"
    assert ma.begruessung({}, datetime(2026, 12, 22, 20)) == "Meine Angaben eintragen"


def test_briefpapier_aus_meinen_angaben():
    cfg = {"ich": {"nachname": "Probe", "vorname": "Paula", "firma": "Beispiel GmbH", "strasse": "Musterweg 7", "plz": "12345",
                   "ort": "Beispielstadt", "telefon": "01234 5678"},
           "brief": {"absender": "alt", "infos": "alt", "fuss": "Fuß"}}
    b = brief_aus(cfg)
    assert b["firma"] == "Beispiel GmbH" and b["absender"] == "Beispiel GmbH · Musterweg 7 · 12345 Beispielstadt"
    assert b["infos"] == "Telefon: 01234 5678" and b["fuss"] == "Fuß"


# ---------- Brief ----------
def test_gruss_ohne_platzhalter_und_ohne_doppelten_namen():
    t = "Sehr geehrte Frau Muster,\n\nText.\n\nMit freundlichen Grüßen\n\n[Name des Absenders]"
    assert ma.gruss_bereinigen(t, "Paula Probe").endswith("Mit freundlichen Grüßen")
    assert ma.gruss_bereinigen("…\nMit freundlichen Grüßen\nPaula Probe", "Paula Probe").endswith("Mit freundlichen Grüßen")
    assert ma.gruss_bereinigen("…\nMit freundlichen Grüßen\n[Ihr Name]\n[Funktion]", "").endswith("Mit freundlichen Grüßen")


def test_brief_pdf_name_einmal(tmp_path):
    import pypdfium2 as pdfium
    b = {"anschrift": ["Beispiel GmbH"], "betreff": "Test", "text": "Hallo,\n\nText.\n\nMit freundlichen Grüßen\n\n[Name des Absenders]"}
    p = brief.pdf_erstellen(b, {"farbe": "#1F3A5F"}, "Paula Probe", tmp_path / "b.pdf")
    doc = pdfium.PdfDocument(str(p)); t = doc[0].get_textpage().get_text_range(); doc.close()
    assert "[Name des Absenders]" not in t and t.count("Paula Probe") == 2      # Ansprechpartner + unter dem Gruß


def test_anschrift_erkennen():
    assert brief.hat_anschrift("Brief an Beispiel GmbH, Musterweg 7, 12345 Beispielstadt wegen der Rechnung")
    assert brief.hat_anschrift("an Frau Muster, Hauptstraße 12")
    assert not brief.hat_anschrift("Schreib einen Brief an Herrn Muster wegen des Angebots")


# ---------- Namensliste ----------
def test_namensliste_alt_wird_geteilt_und_ich(tmp_path):
    f = tmp_path / "namen.json"
    f.write_text(json.dumps([{"name": "Probe, Paula", "funktion": "Leitung", "email": "", "handy": "0170"},
                             {"name": "Muster, Max", "funktion": "", "email": "max@example.org", "handy": ""}]), "utf-8")
    n = Namensliste(f)
    a = {x["name"]: x for x in n.alle()}
    assert a["Probe, Paula"]["nachname"] == "Probe" and a["Probe, Paula"]["vorname"] == "Paula"
    e = n.ich_setzen({"nachname": "Probe", "vorname": "Paula", "email": "paula@example.org"})
    assert e["ich"] and e["funktion"] == "Leitung" and e["handy"] == "0170" and e["email"] == "paula@example.org"
    assert len(n.alle()) == 2 and sum(1 for x in n.alle() if x.get("ich")) == 1
    n.ich_setzen({"nachname": "Probe", "vorname": "Paul"})                       # Name in Meine Angaben geändert → genau ein Ich
    assert [x["name"] for x in n.alle() if x.get("ich")] == ["Probe, Paul"]
    assert "Muster, Max" in n.kontakte()


def test_namensliste_setzen_und_entfernen(tmp_path):
    n = Namensliste(tmp_path / "namen.json")
    n.setzen({"nachname": "Muster", "vorname": "Max", "email": "max@example.org"})
    n.setzen({"nachname": "Muster", "vorname": "Maximilian", "email": "max@example.org"}, alt_name="Muster, Max")
    assert [x["name"] for x in n.alle()] == ["Muster, Maximilian"]
    n.entfernen("Muster, Maximilian")
    assert n.alle() == []


def test_excel_getrennt_und_alte_spalte_name(tmp_path):
    z = zeilen_aus_tabelle([["Nachname", "Vorname", "Funktion", "E-Mail", "Handy"], ["Muster", "Max", "", "max@example.org", ""]])
    n = Namensliste(tmp_path / "namen.json"); r = n.uebernehmen(z)
    assert r["neu"] == 1 and n.alle()[0]["name"] == "Muster, Max"
    z = zeilen_aus_tabelle([["Name", "E-Mail"], ["Probe, Paula", "paula@example.org"]])
    n.uebernehmen(z)
    assert {"Muster, Max", "Probe, Paula"} == {x["name"] for x in n.alle()}


# ---------- Ablage ----------
def test_eigene_firma_nie_partner_name_aus_dateiname():
    eigene = ["Beispiel Schifffahrt GmbH", "Paula Probe"]
    assert ist_eigen("Beispiel Schifffahrt GmbH", eigene) and not ist_eigen("Muster GmbH", eigene)
    assert name_aus_dateiname("Sepa Muster LP 618 XY.pdf") == "Muster"
    erk = {"art": "Vertrag", "absender": "Beispiel Schifffahrt GmbH", "sicher": 45, "wie": "KI: unsicher"}
    e = absender_pruefen(erk, "/eingang/Sepa Muster LP 618 XY.pdf", eigene)
    assert e["absender"] == "Muster" and "Dateinamen" in e["wie"]
    # sicher erkannt, fremder Absender → bleibt
    e = absender_pruefen({"absender": "Muster GmbH", "sicher": 95}, "/eingang/Scan 0001.pdf", eigene)
    assert e["absender"] == "Muster GmbH"
    # eigene Firma, kein Name im Dateinamen → unbekannt, nicht automatisch ablegen
    e = absender_pruefen({"absender": "Beispiel Schifffahrt GmbH", "sicher": 95}, "/eingang/Scan 0001.pdf", eigene)
    assert e["absender"] == "?" and e["sicher"] <= 50


# ---------- Fehlerprotokoll ----------
def test_fehlerprotokoll_schwaerzt_und_kopiert(tmp_path):
    f = tmp_path / "fehler.json"
    fehlerprotokoll.aufzeichnen("Freigeben", "Fehler mit passwort=geheim123 in /Users/jemand/x", f)
    t = fehlerprotokoll.als_text(f)
    assert "geheim123" not in t and "/Users/jemand" not in t and "Freigeben" in t
    for i in range(fehlerprotokoll.HOECHSTENS + 5):
        fehlerprotokoll.aufzeichnen("x", str(i), f)
    assert len(fehlerprotokoll.liste(f)) == fehlerprotokoll.HOECHSTENS
    fehlerprotokoll.leeren(f)
    assert fehlerprotokoll.liste(f) == []
