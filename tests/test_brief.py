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
                         "Hafenstraße 6 · 78462 Konstanz", "Tel. +49 7531 0000", "21.12.2026", "Zeile 2", "Seite 1 von 1", "MG"):
            assert erwartet in t, (seite, erwartet)
    # langer Brief → mehrere Seiten, Fußzeile und Seitenzahl auf jeder
    lang = dict(brief.zerlegen(ANTWORT), text="\n\n".join(["Ein Absatz mit etwas Text, damit die Seite voll wird."] * 80))
    p = brief.pdf_erstellen(lang, papier, "Paula Probe", tmp_path / "lang.pdf", date(2026, 12, 21))
    doc = pdfium.PdfDocument(str(p))
    assert len(doc) >= 2 and all(f"Seite {i + 1} von {len(doc)}" in doc[i].get_textpage().get_text_range() for i in range(len(doc)))


def test_speichern_im_ordner_briefe(tmp_path, monkeypatch):
    from protokoll_ki import werkbank
    from protokoll_ki.brief_dialog import pdf_speichern
    monkeypatch.setattr(werkbank, "ablage_basis", lambda: None)      # Mac ohne Ablage (auf dem Bau-Mac gibt es den Ordner schon)
    cfg = {"speichern": {"ort": "lokal", "pfad": str(tmp_path / "Protokolle")}, "verfasser": "Paula Probe", "brief": {"logo_text": "MG"}}
    a = pdf_speichern(brief.zerlegen(ANTWORT), cfg); b = pdf_speichern(brief.zerlegen(ANTWORT), cfg)
    assert a.parent == tmp_path / "Briefe" and a != b and a.is_file() and b.is_file()     # nie überschrieben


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


def _lage(pfad, text, n=1):
    import pypdfium2 as pdfium
    tp = pdfium.PdfDocument(str(pfad))[0].get_textpage(); s = tp.search(text); r = None
    for _ in range(n):
        r = s.get_next()
    b = tp.get_charbox(r[0])
    return b[0] / 72 * 25.4, 297 - b[1] / 72 * 25.4                      # links, Grundlinie von oben in mm


def test_masse_wie_papiervorlage(tmp_path):
    """Maße der Papiervorlage (22.12.), ausgemessen."""
    b = brief.zerlegen(ANTWORT); papier = {"absender": "Muster GmbH · Hafenstraße 6 · 78462 Konstanz", "infos": "Telefon: +49 7531 0000\nE-Mail: a@b.de"}
    p = brief.pdf_erstellen(b, papier, "Paula Probe", tmp_path / "a.pdf", date(2026, 12, 21))
    for text, links, oben in (("Muster GmbH", 25, 47.4), ("ib datentechnik", 25, 60.5), ("Paula Probe", 159, 47.4), ("21.12.2026", 181, 75.7)):
        x, y = _lage(p, text)
        assert abs(x - links) < 0.8 and abs(y - oben) < 0.4, (text, x, y)
    # Feineinstellung wirkt, unsinnige Werte bleiben in den Grenzen
    p = brief.pdf_erstellen(b, {**papier, "links": 22, "anschrift_tiefer": 2, "unterschrift": "10,5"}, "Paula Probe", tmp_path / "b.pdf")
    x, y = _lage(p, "ib datentechnik"); assert abs(x - 22) < 0.8 and abs(y - 62.5) < 0.4
    assert _lage(p, "Paula Probe", 2)[1] - _lage(p, "Mit freundlichen")[1] > 14
    brief.pdf_erstellen(b, {**papier, "links": "x", "unterschrift": 999}, "Paula Probe", tmp_path / "c.pdf")


BITTE = "Bitte brief an Thomas halllo Thomas ich komme morgen später zur arbeit fang schonmal auf dem Schiff an"


def test_bitte_brief_reicht():
    """0.1.15: „Bitte Brief an …“ ist gleich ein Brief — kein zweites „Brief schreiben“ nötig."""
    for t in (BITTE, "Bitte einen Brief an die Firma Muster wegen der Rechnung", "Ich brauche einen Brief an Frau Muster", "bitte Brief",
              "mach mir einen Brief für Thomas", "Brief: Thomas, ich komme später", "Könntest du einen Brief an Thomas schreiben?"):
        assert absicht.erkennen(t)["art"] == "brief", t
    for t in ("Wie lange dauert ein Brief an die Schweiz?", "Der Brief an Thomas ist angekommen", "Ich möchte wissen, was in dem Brief stand",
              "Was ist ein Brief?", "Bitte lies den Brief", "Kannst du mir sagen, was in dem Brief an Thomas steht?"):
        assert absicht.erkennen(t)["art"] != "brief", t


def test_anrede_und_gruss_bleiben():
    ki = ("An:\nThomas Muster\nHafenweg 2\n12345 Musterort\n\nBetreff: Verspätung\n\nSehr geehrter Herr Muster,\n\nich komme morgen später. "
          "Bitte fange schon an.\n\nVielen Dank im Voraus.\n\nViele Grüße")
    b = brief.nachbessern(brief.zerlegen(ki), BITTE)
    assert b["text"].startswith("Hallo Thomas,") and "Vielen Dank im Voraus." in b["text"] and b["text"].endswith("Viele Grüße")
    # ohne Gruß von der KI setzt die App einen; Platzhalter in derselben Zeile fällt weg
    assert brief.nachbessern(brief.zerlegen(ki.replace("\n\nViele Grüße", "")), BITTE)["text"].endswith("\n\nViele Grüße")
    assert brief.nachbessern(brief.zerlegen(ki + " [Dein Name]"), BITTE)["text"].endswith("Viele Grüße")
    # förmlich bleibt förmlich
    f = brief.nachbessern(brief.zerlegen(ki), "Brief an Herrn Muster, Hallo Herr Muster, bitte Rechnung prüfen")
    assert f["text"].startswith("Sehr geehrter Herr Muster,")
    assert brief.nachbessern({"text": "Sehr geehrte Frau Muster,\n\nText."})["text"].endswith("Mit freundlichen Grüßen")


def test_ablauf_im_chat_eine_rueckfrage():
    """Nachricht → höchstens EINE Rückfrage (Anschrift) → Brief."""
    from protokoll_ki.chatfenster import ChatFenster as C
    from types import SimpleNamespace as N
    gesagt, auftraege = [], []
    f = N(engine_holen=lambda: N(bereit=lambda: True, modell_key="x", chat=lambda n, *a: (auftraege.append(n), ("", 0, 0))[1]), nachrichten=[],
          _sagen=lambda t, **k: gesagt.append(t), hinweis=N(setText=lambda t: None), verlauf_zeigen=lambda *a: None,
          bote=N(fertig=N(emit=lambda *a: None), text=N(emit=lambda *a: None), hinweis=N(emit=lambda *a: None)))
    C.brief_erstellen(f, BITTE)
    assert len(gesagt) == 1 and "Anschrift" in gesagt[0] and f._brief_wartet == BITTE and not auftraege
    C.brief_erstellen(f, BITTE + "\nAnschrift des Empfängers:\nThomas Muster Hafenweg 2 12345 Musterort", anschrift_da=True)
    import time
    for _ in range(50):
        if auftraege: break
        time.sleep(0.02)
    assert auftraege and "Hafenweg 2" in auftraege[0][1]["content"] and len(gesagt) == 1


def test_briefe_neben_protokolle_und_keine_kopien(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from protokoll_ki import brief_dialog as bd, werkbank
    app = QApplication.instance() or QApplication([]); assert app
    (tmp_path / "Protokolle").mkdir(); (tmp_path / "Dokumente").mkdir()
    monkeypatch.setattr(werkbank, "ablage_basis", lambda: None)
    assert werkbank.briefe_ordner(tmp_path / "Protokolle") == tmp_path / "Briefe"
    assert werkbank.briefe_ordner(tmp_path / "Dokumente") == tmp_path / "Dokumente" / "Briefe"
    assert werkbank.briefe_ordner(Path("/Volumes/Protokolle")) == Path("/Volumes/Protokolle/Briefe")         # Netzlaufwerk selbst
    offen = []; monkeypatch.setattr(bd.macos, "oeffnen", lambda p: offen.append(p))
    d = bd.BriefDialog(None, brief.zerlegen(ANTWORT), {"speichern": {"ort": "lokal", "pfad": str(tmp_path / "Protokolle")}, "verfasser": "Paula Probe"})
    d._pdf(); d._pdf()
    assert len(list((tmp_path / "Briefe").glob("*.pdf"))) == 1 and len(offen) == 2
    d.brief["betreff"] = "x"; d.betreff.setText("Neuer Betreff"); d._pdf()
    assert len(list((tmp_path / "Briefe").glob("*.pdf"))) == 2


def test_briefe_in_der_ablage_protokolle_oben(tmp_path, monkeypatch):
    """0.1.15: Protokolle der App bleiben in ihrem Ordner, Briefe kommen in „Briefe“ der Ablage."""
    from protokoll_ki import werkbank as wb
    ablage = tmp_path / "Ablage"; ablage.mkdir(); alt = tmp_path / "Protokolle"
    e = {"ziel_basis": str(ablage), "art_ordner": {"Protokoll": "Protokolle/{Jahr}", "Brief": "Post/{Absender}/{Jahr}-{Monat}"}}
    monkeypatch.setattr(wb, "_ablage_einstellung", lambda: e)
    cfg, tag = {"speichern": {"ort": "lokal", "pfad": str(alt)}}, date(2026, 12, 22)
    assert wb.ordner_fuer(cfg, "Protokoll", tag) == alt and wb.ordner_fuer(cfg, "Brief", tag) == ablage / "Post" / "2026-12"
    beides = {"speichern": {"ort": "ablage"}}
    assert wb.ordner_fuer(beides, "Protokoll", tag) == ablage / "Protokolle" / "2026"
    cloud = {"speichern": {"ort": "icloud", "pfad": str(alt)}}
    assert wb.ordner_fuer(cloud, "Brief", tag) == tmp_path / "Briefe"
    e["ziel_basis"] = str(tmp_path / "gibt-es-nicht")                    # keine Ablage
    assert wb.ordner_fuer(cfg, "Brief", tag) == tmp_path / "Briefe"


def test_briefpapier_bleibt_auf_dem_blatt(tmp_path):
    """Lange Firma/E-Mail, sechs Zeilen Anschrift, Fußzeile, mehrere Seiten, links/rechts, geänderte Abstände: nichts ragt über den Rand."""
    import pypdfium2 as pdfium
    lang = {"absender": "Ingenieurbüro Mustermann und Beispiel Partnerschaft mbB · Musterstraße 2 · 12345 Musterort",
            "infos": "Telefon: +49 170 0000000\nMobil: +49 171 0000000\nE-Mail: vorname.nachname-sehr-lang@beispielfirma-musterland.de"}
    b = {"anschrift": ["Zweckverband Musterland", "Abteilung Einkauf", "z. Hd. Frau Dr. Muster", "Gebäude 4", "Lange-Muster-Straße 128 a", "12345 Beispielstadt"],
         "betreff": "Betreff", "text": "Sehr geehrte Frau Muster,\n\n" + "\n\n".join(["Ein Absatz mit Text. " * 12] * 14) + "\n\nMit freundlichen Grüßen"}
    for i, extra in enumerate(({}, {"infos_seite": "links"}, {"links": 18, "anschrift_tiefer": 6, "unterschrift": 20}, {"links": 30, "fuss": "A\nB\nC"})):
        p = brief.pdf_erstellen(b, {**lang, **extra}, "Paula Probe", tmp_path / f"{i}.pdf", date(2026, 12, 22))
        doc = pdfium.PdfDocument(str(p)); assert len(doc) >= 2
        for s in doc:
            tp = s.get_textpage(); k = [tp.get_charbox(n) for n in range(tp.count_chars()) if tp.get_text_range(n, 1).strip()]
            assert max(x[2] for x in k) / 72 * 25.4 < 198.6 and min(x[0] for x in k) / 72 * 25.4 > 17.9, (i, extra)
        t = doc[0].get_textpage().get_text_range().replace("\r", "").replace("\n", "")
        assert "nachname-sehr-lang@beispielfirma-musterland.de" in t and "22.12.2026" in t
        assert _lage(p, "12345 Beispielstadt")[1] < 91.5                # im Fenster des Umschlags
        assert "Paula Probe" in doc[len(doc) - 1].get_textpage().get_text_range()


def test_diktierte_anschrift_wird_gerichtet():
    r = brief.anschrift_richten
    assert r("Stefan Muster, Bergstraße 1234 5,6 Musterort") == "Stefan Muster, Bergstraße 1, 23456 Musterort"
    assert r("Bergstraße 12 34 567 Musterort") == "Bergstraße 12, 34567 Musterort"
    for gut in ("Hafenweg 2 12345 Musterort", "Hafenweg 12, 12345 Musterort", "Seeweg 12, 8280 Musterdorf", "Bergstraße 12 bei Musterort",
                "Wir treffen uns am 12. 10. 2026 Bitte", "Hafenweg 2, Musterort"):
        assert r(gut) == gut
    n = brief.auftrag("", "Brief\nAnschrift des Empfängers:\nA. Muster, Bergstraße 1234 5,6 Musterort")
    assert "Bergstraße 1, 23456 Musterort" in n[1]["content"]


def test_deine_app_ist_keine_unterschrift():
    """23.12.: Diktat „Hallo …, bitte mach deine Hausaufgaben“ → die KI schloss mit „Deine App“, darunter setzte die App noch „Viele Grüße“."""
    b = {"anschrift": ["Anna Muster"], "betreff": "Hausaufgaben", "text": "Hallo Anna,\n\nbitte mach deine Aufgaben.\n\nDeine App"}
    assert brief.nachbessern(b, "Brief an Anna Muster, hallo Anna, bitte mach deine Aufgaben")["text"] == "Hallo Anna,\n\nbitte mach deine Aufgaben.\n\nViele Grüße"
    papa = {**b, "text": b["text"].replace("Deine App", "Dein Papa")}
    assert brief.nachbessern(papa, "Hallo Anna, bitte mach deine Aufgaben. Dein Papa")["text"].endswith("Viele Grüße\nDein Papa")
    assert brief.nachbessern({**b, "text": "Hallo Anna,\n\nbis bald.\n\nViele Grüße\nDeine App"}, "Hallo Anna, bis bald")["text"].endswith("bis bald.\n\nViele Grüße")


def test_diktierte_anschrift_hausnummer_einstellig():
    assert brief.anschrift_richten("Anna Muster, Bergstraße 2123 4,5 Musterort").endswith("Bergstraße 2, 12345 Musterort")
