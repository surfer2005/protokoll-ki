"""Versenden: Empfänger-Vorschlag, Textvorschlag je Ton, Adressen, Skript für Mail/Outlook (öffnet nur, sendet nie), WhatsApp,
Namensliste mit Excel-/CSV-Übernahme. Namen und Nummern erfunden (wie im Klick-Dummy)."""
from protokoll_ki import versand as vs
from protokoll_ki.namensliste import Namensliste, lesen
from protokoll_ki.protokolle import Protokolle
from protokoll_ki.vorlagen import Vorlagen

KONTAKT = {"Brenner, Frank": ("f.brenner@beispiel.de", "+49 170 1111111"), "Kaiser, Thomas": ("t.kaiser@beispiel.de", "+49 170 2222222"),
           "Zeller, Uwe": ("u.zeller@beispiel.de", ""), "Maier, Max": ("m.maier@werft-beispiel.de", "+49 171 5555555")}


def _protokoll(tmp_path, vid="besprechung"):
    v = Vorlagen(tmp_path).holen(vid)
    b = {"abschnitte": {"aufgaben": [{"Aufgabe": "Bedeutung der Kürzel liefern", "Verantwortlich": "Uwe Zeller", "Bis wann": "19.01.2027"},
                                     {"Aufgabe": "Liste der KV-Schiffsführer", "Verantwortlich": "Thomas Kaiser", "Bis wann": ""}],
                        "termin": "26.01.2027, 08:00 Uhr",
                        "gespraech": {"Gesprächspartner": "Maier, Max"}}}
    p = Protokolle(tmp_path / "p").neu(v, "Einsatzplanung – Abstimmung Dienstplanung", "2027-01-12", b,
                                       teilnehmer=["Brenner, Frank", "Kaiser, Thomas", "Zeller, Uwe", "Probe, Paula"])
    return p, v


def test_empfaenger_vorschlag(tmp_path):
    p, _ = _protokoll(tmp_path)
    assert vs.empfaenger_vorschlag(p, "Probe, Paula") == ["Brenner, Frank", "Kaiser, Thomas", "Zeller, Uwe"]
    t, _ = _protokoll(tmp_path, "telefon")
    assert vs.empfaenger_vorschlag(t, "Probe, Paula") == ["Maier, Max"]


def test_textvorschlag_drei_toene(tmp_path):
    p, v = _protokoll(tmp_path)
    f = vs.textvorschlag(p, v, "foermlich", "Paula Probe", "Bodensee-Schiffsbetriebe GmbH")
    assert f.startswith("Sehr geehrte Damen und Herren,\n\nanbei erhalten Sie das Protokoll unserer Besprechung „Einsatzplanung")
    assert "• Bedeutung der Kürzel liefern – Uwe Zeller bis 19.01.2027" in f and "• Liste der KV-Schiffsführer – Thomas Kaiser – offen" in f
    assert "• Nächster Termin: 26.01.2027, 08:00 Uhr" in f and f.endswith("Mit freundlichen Grüßen\nPaula Probe\nBodensee-Schiffsbetriebe GmbH")
    k = vs.textvorschlag(p, v, "kollegial", "Paula Probe")
    assert k.startswith("Hallo zusammen,") and k.endswith("Viele Grüße\nPaula")
    kurz = vs.textvorschlag(p, v, "kurz", "Paula Probe")
    assert kurz.startswith("Besprechungsprotokoll „Einsatzplanung – Abstimmung Dienstplanung“ vom 12.01.2027 im Anhang.") and kurz.endswith("Gruß Paula")
    assert vs.textvorschlag(p, v, "foermlich", "Paula Probe", anrede_name="Herr Maier").startswith("Sehr geehrter Herr Maier,")
    assert vs.betreff(p) == "Besprechungsprotokoll: Einsatzplanung – Abstimmung Dienstplanung vom 12.01.2027"


def test_adressen_und_whatsapp():
    namen = ["Brenner, Frank", "Zeller, Uwe", "Unbekannt, Jemand"]
    assert vs.adressen(namen, KONTAKT, "mail") == [("Brenner, Frank", "f.brenner@beispiel.de"), ("Zeller, Uwe", "u.zeller@beispiel.de")]
    assert vs.adressen(namen, KONTAKT, "whatsapp") == [("Brenner, Frank", "+49 170 1111111")]
    assert vs.handy_international("+49 170 1111111") == "491701111111"
    assert vs.handy_international("0171 5555555") == "491715555555"
    assert vs.handy_international("0041 79 1234567") == "41791234567"
    a = vs.whatsapp_adresse("Hallo & Grüße", "0170 1111111")
    assert a == "whatsapp://send?phone=491701111111&text=Hallo%20%26%20Gr%C3%BC%C3%9Fe"


def test_mail_skript_oeffnet_nur():
    s = vs.applescript_mail("mail", [("Brenner, Frank", "f.brenner@beispiel.de")], 'Protokoll "A"', "Zeile 1\nZeile 2", ["/tmp/a.pdf"])
    assert 'tell application "Mail"' in s and "visible:true" in s and "send" not in s.replace("sender", "")
    assert '"Zeile 1" & return & "Zeile 2"' in s and 'Protokoll \\"A\\"' in s and 'POSIX file "/tmp/a.pdf"' in s
    o = vs.applescript_mail("outlook", [("Maier, Max", "m.maier@werft-beispiel.de")], "B", "T", ["/tmp/a.pdf", "/tmp/a.docx"])
    assert 'tell application "Microsoft Outlook"' in o and "open m" in o and o.count("make new attachment") == 2 and " send" not in o


def test_namensliste_und_excel(tmp_path):
    from openpyxl import Workbook
    nl = Namensliste(tmp_path / "namen.json")
    nl.setzen({"name": "Brenner, Frank", "funktion": "Geschäftsleitung", "email": "f.brenner@beispiel.de"})
    wb = Workbook(); ws = wb.active
    ws.append(["Name", "Funktion", "E-Mail", "Handy"])
    ws.append(["Brenner, Frank", "", "", "+49 170 1111111"])
    ws.append(["Kaiser, Thomas", "Betriebsleitung", "t.kaiser@beispiel.de", ""])
    ws.append(["Falsch, Mail", "", "keine-adresse", ""])
    wb.save(tmp_path / "namen.xlsx")
    r = nl.uebernehmen(lesen(tmp_path / "namen.xlsx"))
    assert r["neu"] == 1 and r["geaendert"] == 1 and len(r["fehler"]) == 1
    k = nl.kontakte()
    assert k["Brenner, Frank"] == ("f.brenner@beispiel.de", "+49 170 1111111")          # leere Zellen überschreiben nichts
    (tmp_path / "n.csv").write_bytes("Zeller, Uwe;Disposition;u.zeller@beispiel.de;\n".encode("cp1252"))
    assert nl.uebernehmen(lesen(tmp_path / "n.csv"))["neu"] == 1
    assert [x["name"] for x in nl.alle()] == ["Brenner, Frank", "Kaiser, Thomas", "Zeller, Uwe"]
