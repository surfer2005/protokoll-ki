"""Brief auf Briefpapier (Frage des Chefs, Peter 21.12.): Chat „Brief schreiben“ → PDF nach DIN 5008, Briefpapier aus den Einstellungen."""
import os
from datetime import date
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from protokoll_ki import absicht, brief

ANTWORT = """An:
ib datentechnik nause GmbH
Herrn Marcel Nause
[Straße]
[PLZ Ort]

Betreff: Monitor-Ersatz Katamaran – Ihr Angebot 72655-00

Sehr geehrter Herr Nause,

vielen Dank für Ihr Angebot zum Monitor-Ersatz auf dem Katamaran.

Mit freundlichen Grüßen"""


def test_bitte_erkennen():
    assert absicht.erkennen("Brief schreiben")["art"] == "brief"
    assert absicht.erkennen("Schreib einen Brief an Herrn Nause wegen des Angebots")["art"] == "brief"
    assert absicht.erkennen("Was ist ein Brief?")["art"] == "chat"
    # 0.1.14: lange Brief-Bitte mit Inhalt (14 Wörter) ist ein Brief, kein Chat
    assert absicht.erkennen("Schreib einen Brief an Herrn Muster, dass ich morgen erst wieder zur Arbeit komme")["art"] == "brief"
    assert absicht.erkennen("Bitte schreib mir einen Brief an die Stadtwerke wegen der Rechnung vom November, die doppelt abgebucht wurde")["art"] == "brief"
    assert absicht.erkennen("Brief an Frau Muster: Termin am Freitag verschiebt sich auf nächste Woche, gleiche Uhrzeit wie besprochen")["art"] == "brief"
    assert absicht.erkennen("Ich habe gestern einen Brief bekommen und weiß nicht, wie ich darauf antworten soll, kannst du helfen")["art"] == "chat"
    assert absicht.erkennen("Mail-Notiz erstellen")["art"] == "mailnotiz"


def test_zerlegen_und_name():
    b = brief.zerlegen(ANTWORT)
    assert b["anschrift"] == ["ib datentechnik nause GmbH", "Herrn Marcel Nause", "[Straße]", "[PLZ Ort]"]
    assert b["betreff"] == "Monitor-Ersatz Katamaran – Ihr Angebot 72655-00"
    assert b["text"].startswith("Sehr geehrter Herr Nause,") and b["text"].endswith("Grüßen")
    assert brief.dateiname(b, date(2026, 12, 21)) == "2026-12-21_Brief_ib-datentechnik-nause-GmbH.pdf"
    assert brief.zerlegen("nur Text")["anschrift"] == ["[Anschrift]"]


def test_pdf_mit_briefpapier(tmp_path):
    import pypdfium2 as pdfium
    papier = {"absender": "Muster GmbH · Hafenstraße 6 · 78462 Konstanz", "infos": "Telefon: +49 7531 0000", "fuss": "Zeile 1\nZeile 2",
              "farbe": "#003669", "logo_text": "MG"}
    for seite in ("rechts", "links"):
        p = brief.pdf_erstellen(brief.zerlegen(ANTWORT), {**papier, "infos_seite": seite}, "Paula Probe", tmp_path / f"{seite}.pdf",
                                date(2026, 12, 21))
        t = pdfium.PdfDocument(str(p))[0].get_textpage().get_text_range()
        for erwartet in ("Muster GmbH · Hafenstraße 6", "Herrn Marcel Nause", "Monitor-Ersatz Katamaran", "Paula Probe",
                         "Ansprechpartner: Paula Probe", "Telefon: +49 7531 0000", "Datum: 21.12.2026", "Zeile 2", "Seite 1 von 1", "MG"):
            assert erwartet in t, (seite, erwartet)
    # langer Brief → mehrere Seiten, Fußzeile und Seitenzahl auf jeder
    lang = dict(brief.zerlegen(ANTWORT), text="\n\n".join(["Ein Absatz mit etwas Text, damit die Seite voll wird."] * 80))
    p = brief.pdf_erstellen(lang, papier, "Paula Probe", tmp_path / "lang.pdf", date(2026, 12, 21))
    doc = pdfium.PdfDocument(str(p))
    assert len(doc) >= 2 and all(f"Seite {i + 1} von {len(doc)}" in doc[i].get_textpage().get_text_range() for i in range(len(doc)))


def test_speichern_im_ordner_briefe(tmp_path):
    from protokoll_ki.brief_dialog import pdf_speichern
    cfg = {"speichern": {"ort": "lokal", "pfad": str(tmp_path / "Protokolle")}, "verfasser": "Paula Probe", "brief": {"logo_text": "MG"}}
    a = pdf_speichern(brief.zerlegen(ANTWORT), cfg); b = pdf_speichern(brief.zerlegen(ANTWORT), cfg)
    assert a.parent == tmp_path / "Protokolle" / "Briefe" and a != b and a.is_file() and b.is_file()     # nie überschrieben


def test_brief_im_chatverlauf():
    from protokoll_ki.chatfenster import VORSCHLAEGE, verlauf_html
    assert "Brief schreiben" in VORSCHLAEGE
    h = verlauf_html([{"role": "user", "content": "Brief schreiben"},
                      {"role": "assistant", "content": "Hier ist der Brief.", "app": True, "brief": brief.zerlegen(ANTWORT)}], None, None, {})
    assert "briefpdf:1" in h and "Herrn Marcel Nause" in h and "Monitor-Ersatz" in h


def test_unterschrift_der_ki_weg():
    # 0.1.14: „[App]“/„[Dein Name]“/Name unter dem Gruß setzt die App selbst aus Meine Angaben
    b = brief.zerlegen("An:\n[Herr Muster]\n\nBetreff: Rückkehr\n\nSehr geehrter Herr Muster,\n\nich komme morgen.\n\nMit freundlichen Grüßen\n\n[App]")
    assert b["text"].endswith("Mit freundlichen Grüßen")
    assert brief.zerlegen("Betreff: X\n\nHallo,\n\nText.\n\nViele Grüße\n[Dein Name]")["text"].endswith("Viele Grüße")
    assert brief.zerlegen("Betreff: X\n\nHallo,\n\nText.\n\nViele Grüße")["text"].endswith("Viele Grüße")
