"""Durchsicht aller Abläufe vor der Übergabe (22.12.): jeder hier gefundene Fehler als Prüfung. Das Modell ist eine Attrappe, die auch
die typischen Fehlformen kleiner Modelle liefert (Einleitung, Markdown, Platzhalter, fehlende Felder)."""
import json
import wave
from datetime import date
from pathlib import Path

import pytest

from test_fenster_ablauf import warten


# ---------- Brief: Antwort des Modells zerlegen ----------
@pytest.mark.parametrize("antwort, anschrift, betreff", [
    ("An:\nFirma X\nHauptstr. 5\n12345 Ort\nBetreff: Angebot\n\nSehr geehrte Damen und Herren,\n\nText.",          # ohne Leerzeile
     ["Firma X", "Hauptstr. 5", "12345 Ort"], "Angebot"),
    ("Hier ist der Brief:\n\nAn:\nFirma X\n12345 Ort\n\nBetreff: Angebot\n\nHallo,\n\nText.", ["Firma X", "12345 Ort"], "Angebot"),
    ("An: Firma X, Hauptstr. 5, 12345 Ort\n\nBetreff: Angebot\n\nHallo,\n\nText.", ["Firma X", "Hauptstr. 5", "12345 Ort"], "Angebot"),
    ("Empfänger:\nFirma X\n12345 Ort\n\nBetreff: A\n\nHallo,\n\nText.", ["Firma X", "12345 Ort"], "A"),
    ("<think>…</think>\n**An:**\nFirma X\n\n### Betreff: A\n\nHallo,\n\nText.", ["Firma X"], "A"),
])
def test_brief_zerlegen_fehlformen(antwort, anschrift, betreff):
    from protokoll_ki.brief import zerlegen
    b = zerlegen(antwort)
    assert b["anschrift"] == anschrift and b["betreff"] == betreff
    assert "An:" not in b["text"] and "Betreff" not in b["text"] and "Hier ist" not in b["text"]


def test_brief_gruss_ohne_komma_und_ohne_platzhalter():
    from protokoll_ki.brief import zerlegen
    b = zerlegen("An:\nFirma X\n\nBetreff: A\n\nHallo,\n\nText.\n\nMit freundlichen Grüßen,\n[Ihr Name]")
    assert b["text"].endswith("Mit freundlichen Grüßen")


# ---------- Mail-Notiz ----------
def test_mailnotiz_einleitung_anrede_und_name():
    from protokoll_ki.mailnotiz import zerlegen
    m = zerlegen("Hier ist die Mail:\n\nBetreff: Termin\n\nHallo Team,\n\nText.\n\nViele Grüße\n[Dein Name]", "Paula Probe")
    assert m["betreff"] == "Termin" and m["text"].startswith("Hallo Team,") and m["text"].endswith("Viele Grüße\nPaula Probe")
    assert "[" not in m["text"]
    m = zerlegen("Hallo Team,\n\nText.\n\nViele Grüße")                 # ohne Betreff: die Anrede ist KEIN Betreff
    assert m["betreff"] == "" and m["text"].startswith("Hallo Team,")
    assert zerlegen("Subject: X\n\nHallo,\n\nText.")["betreff"] == "X"


# ---------- Lücken: Platzhalter des Modells ----------
def test_platzhalter_sind_luecken_und_sperren_die_freigabe(tmp_path):
    from protokoll_ki.protokolle import Protokolle
    from protokoll_ki.vorlagen import EINGEBAUT, LueckenFehler, ist_luecke
    for x in ("[Datum]", "[Name]", "TBD", "N/A", "n. a.", "XX", "…", "? – bitte ergänzen"):
        assert ist_luecke(x), x
    for x in ("19.01.2027", "Uwe", "Planung „Q1“ & <Sonder>", "–", "keiner", "[1] siehe Anlage"):
        assert not ist_luecke(x), x
    v = EINGEBAUT["besprechung"]
    pr = Protokolle(tmp_path)
    p = pr.neu(v, "T", "2027-01-12", {"titel": "T", "abschnitte": {"rahmen": {"Datum": "12.01.2027", "Art / Ort": "Teams",
               "Teilnehmer": "A", "Protokoll": "B"}, "aufgaben": [{"Aufgabe": "X", "Verantwortlich": "Uwe", "Bis wann": "[Datum]"}],
               "termin": "keiner"}})
    with pytest.raises(LueckenFehler):
        pr.freigeben(p["id"], v, "B")


# ---------- Datum folgt dem Blatt ----------
def test_datum_aus_blatt(tmp_path):
    from protokoll_ki.protokolle import Protokolle, datum_aus_blatt
    from protokoll_ki.vorlagen import EINGEBAUT
    assert datum_aus_blatt({"abschnitte": {"gespraech": {"Datum / Uhrzeit": "05.02.2027, 10:15"}}}) == "2027-02-05"
    assert datum_aus_blatt({"abschnitte": {"rahmen": {"Datum": "? – bitte ergänzen"}}}) is None
    pr = Protokolle(tmp_path)
    p = pr.neu(EINGEBAUT["besprechung"], "T", date.today().isoformat(), {"abschnitte": {"rahmen": {"Datum": "12.01.2027"}}})
    assert p["datum"] == "2027-01-12"
    b = p["blatt"]; b["abschnitte"]["rahmen"]["Datum"] = "13.01.2027"
    assert pr.aendern(p["id"], blatt=b)["datum"] == "2027-01-13"


# ---------- Word und PDF ----------
def _begehung(tmp_path):
    from PIL import Image
    foto = tmp_path / "foto.jpg"; Image.new("RGB", (200, 150), "red").save(foto)
    from protokoll_ki.vorlagen import EINGEBAUT
    v = EINGEBAUT["begehung"]
    p = {"titel": "Begehung", "datum": "2027-01-12", "stand": "freigegeben", "stempel": "12.01.2027 10:00 · Paula Probe",
         "blatt": {"abschnitte": {"rahmen": {"Datum": "12.01.2027", "Ort": "Steg 3", "Anlass": "Abnahme", "Teilnehmer": "A"},
                                  "maengel": [{"Nr.": "1", "Stelle": "Steg 3", "Mangel": "Brett lose", "Zuständig": "B", "Frist": "19.01.2027",
                                               "_fotos": [str(foto)]}],
                                  "ohne": "–", "ergebnis": "ok", "unterschrift": {"Begangen von": "Paula Probe", "Abgenommen von": "Frank Brenner"}}}}
    return p, v


def test_word_a4_unterschriften_und_fotos(tmp_path):
    from docx import Document
    from protokoll_ki import ausgabe
    p, v = _begehung(tmp_path)
    d = Document(str(ausgabe.docx_erstellen(p, v, {}, tmp_path / "x.docx")))
    s = d.sections[0]
    assert round(s.page_width.mm) == 210 and round(s.page_height.mm) == 297          # A4, nicht US-Letter
    zellen = [c.text for t in d.tables for r in t.rows for c in r.cells]
    assert any("Begangen von: Paula Probe" in z for z in zellen) and any("Abgenommen von: Frank Brenner" in z for z in zellen)
    assert len(d.inline_shapes) == 1 and any("Foto zu Nr. 1" in x.text for x in d.paragraphs)
    maengel = d.tables[1]
    assert maengel.columns[0].width < maengel.columns[2].width                       # „Nr.“ schmal, „Mangel“ breit (wie im PDF)
    assert "Abgenommen von: Frank Brenner" in ausgabe.html_vorschau(p, v, {})


def test_pdf_fusszeile_wird_umbrochen_nicht_abgeschnitten(tmp_path):
    import pypdfium2 as pdfium
    from protokoll_ki import ausgabe
    p, v = _begehung(tmp_path)
    fuss = ("Beispiel GmbH · Hafenweg 1 · 12345 Musterstadt · Geschäftsführung: A. B. · Amtsgericht Musterstadt HRB 12345 · "
            "USt-IdNr. DE123456789 · Bank: Musterbank IBAN DE00 1234 5678 9012 3456 78")
    for ziel, bauen in ((tmp_path / "p.pdf", lambda z: ausgabe.pdf_erstellen(p, v, {"fuss": fuss}, z)),
                        (tmp_path / "b.pdf", lambda z: __import__("protokoll_ki.brief", fromlist=["x"]).pdf_erstellen(
                            {"anschrift": ["[Anschrift]"], "betreff": "B", "text": "Hallo,\n\nText."}, {"fuss": fuss}, "Paula Probe", z))):
        bauen(ziel)
        doc = pdfium.PdfDocument(str(ziel))
        text = " ".join(doc[0].get_textpage().get_text_bounded().split())
        doc.close()
        assert "DE00 1234 5678 9012 3456 78" in text and "Seite 1 von 1" in text
    assert len(ausgabe.fuss_umbrechen(fuss, 482)) == 2


# ---------- Versand ----------
def test_empfaenger_aus_dem_blatt_und_anrede(tmp_path):
    from protokoll_ki import versand
    from protokoll_ki.werkbank import Werkbank
    assert versand.namen_im_text("Frank Brenner, Paula Probe", ["Brenner, Frank", "Probe, Paula", "Kaiser, Tom"]) == ["Brenner, Frank",
                                                                                                                          "Probe, Paula"]
    assert versand.namen_im_text("Herr Müller", ["Müller, Anna", "Müller, Hans"]) == []          # zwei Müllers → nicht raten
    wb = Werkbank(tmp_path, lambda: {"verfasser": "Paula Probe", "verfasser_namensliste": "Probe, Paula"})
    wb.namen.setzen({"name": "Brenner, Frank", "email": "f@beispiel.de"}); wb.namen.setzen({"name": "Probe, Paula", "email": "p@beispiel.de"})
    v = wb.vorlagen.holen("besprechung")
    p = wb.protokolle.neu(v, "T", "2027-01-12", {"abschnitte": {"rahmen": {"Teilnehmer": "Frank Brenner, Paula Probe"}}})
    vs = wb.versand_vorschlag(p)
    assert vs["an"] == ["Brenner, Frank"] and "Die wichtigsten Punkte" not in vs["text"]          # keine leere Überschrift
    t = wb.protokolle.neu(wb.vorlagen.holen("telefon"), "Anruf", "2027-01-12",
                          {"abschnitte": {"gespraech": {"Gesprächspartner": "Frau Kaiser"}}})
    wb.namen.setzen({"name": "Kaiser, Anna", "email": "a@beispiel.de"})
    vs = wb.versand_vorschlag(t)
    assert vs["an"] == ["Kaiser, Anna"] and vs["text"].startswith("Sehr geehrte Frau Kaiser,")
    t2 = wb.protokolle.neu(wb.vorlagen.holen("telefon"), "Anruf", "2027-01-12",
                           {"abschnitte": {"gespraech": {"Gesprächspartner": "Anna Kaiser"}}})
    assert wb.versand_vorschlag(t2)["text"].startswith("Guten Tag Anna Kaiser,")                    # nicht mehr immer „Herr“


# ---------- Namensliste ohne Kopfzeile ----------
def test_namensliste_ohne_kopfzeile_wie_am_knopf(tmp_path):
    from protokoll_ki.namensliste import lesen
    (tmp_path / "n.csv").write_text("Brenner;Frank;Hafenmeister;f@beispiel.de;0170 1\nKaiser;Tom;;t@beispiel.de;\n", "utf-8")
    z = lesen(tmp_path / "n.csv")
    assert z[0] == {"nachname": "Brenner", "vorname": "Frank", "funktion": "Hafenmeister", "email": "f@beispiel.de", "handy": "0170 1"}
    (tmp_path / "a.csv").write_text("Brenner, Frank;Hafenmeister;f@beispiel.de;0170 1\n", "utf-8")       # alte Reihenfolge bleibt lesbar
    assert lesen(tmp_path / "a.csv")[0]["email"] == "f@beispiel.de"


# ---------- Eigene Vorlage ----------
def test_eigene_vorlage_falsche_art_nennt_die_zeile():
    from protokoll_ki.seite_kleine import abschnitte_aus_text
    from protokoll_ki.vorlagen import VorlagenFehler
    with pytest.raises(VorlagenFehler, match="Tabele"):
        abschnitte_aus_text("Punkte: Tabele: Was, Wer")


# ---------- Chat, Brief, Abschrift im Fenster ----------
class _Modell:
    modell_name = "Qwen3.5 9B"; modell_key = "qwen35-9b"
    antworten: dict = {}

    def bereit(self):
        return True

    def starten(self, **k):
        pass

    def stoppen(self):
        pass

    def json_fragen(self, system, text, max_tokens=300):
        return self.antworten.get("json", '{"aktion":"chat","vorlage":""}')

    def chat(self, n, max_tokens=1500, temperatur=0.3, beim_schreiben=lambda t: True, zaehler=None):
        s = n[0]["content"] if n and n[0]["role"] == "system" else ""
        k = ("brief" if s.startswith("Du schreibst einen sachlichen Geschäftsbrief") else "mail" if s.startswith("Du schreibst eine kurze")
             else "entwurf" if s.startswith("Du schreibst ein Protokoll") else "aendern" if s.startswith("Du änderst") else "chat")
        return self.antworten.get(k, "Antwort der KI."), 1, 1


@pytest.fixture()
def fenster(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from protokoll_ki import app as appmod, brief_dialog, einstellungen
    monkeypatch.setattr(einstellungen, "DATEI", tmp_path / "einstellungen.json")
    monkeypatch.setattr(appmod.Fenster, "engine_holen", lambda self: _Modell())
    monkeypatch.setattr(appmod.Fenster, "engine_gestartet", lambda self: _Modell())
    monkeypatch.setattr(brief_dialog.BriefDialog, "exec", lambda self: 0)
    _Modell.antworten = {"brief": "An:\nFirma X\nHauptstr. 5\n12345 Ort\n\nBetreff: A\n\nHallo,\n\nText.\n\nViele Grüße"}
    f = appmod.Fenster(); f.show(); app.processEvents()
    f.cfg.update(ich={"nachname": "Probe", "vorname": "Paula"}, verfasser="Paula Probe",
                 speichern={"ort": "lokal", "pfad": str(tmp_path / "Protokolle"), "pdf": True, "docx": True}, versand_auto=False)
    yield f, app
    f.beenden()


def _sende(f, app, text):
    c = f.chat
    c.eingabe.setPlainText(text); c.senden()
    warten(app, lambda: not c.laeuft)


def test_anschrift_frage_gilt_nur_im_eigenen_gespraech(fenster):
    f, app = fenster
    c = f.chat
    _sende(f, app, "Schreib einen Brief an Herrn Muster, dass ich morgen erst wieder zur Arbeit komme")
    assert "An welche Anschrift" in c.nachrichten[-1]["content"]
    c.neu()                                                   # neuer Chat: die nächste Frage ist KEINE Anschrift
    _sende(f, app, "Wie spät ist es in Tokio?")
    assert not any(m.get("brief") for m in c.nachrichten) and c.nachrichten[-1]["content"] == "Antwort der KI."
    _sende(f, app, "Schreib einen Brief an Herrn Muster, dass ich morgen erst wieder zur Arbeit komme")
    _sende(f, app, "Was kostet ein Brief?")                   # Frage statt Anschrift → Chat, kein Brief
    assert not any(m.get("brief") for m in c.nachrichten) and getattr(c, "_brief_wartet", None) is None


def test_keine_doppelte_blase_und_geloeschter_entwurf(fenster, monkeypatch):
    f, app = fenster
    c = f.chat
    _Modell.antworten["entwurf"] = json.dumps({"titel": "T", "abschnitte": {"termin": "keiner"}})
    c._abschrift_fertig("Thema A und Thema B wurden besprochen.", "1:00", "Mikrofon", "")
    _sende(f, app, "Besprechungsprotokoll erstellen")
    assert warten(app, lambda: c.nachrichten[-1].get("entwurf"))
    assert [m["content"] for m in c.nachrichten if m["role"] == "user" and not m.get("abschrift")] == ["Besprechungsprotokoll erstellen"]
    pid = c.nachrichten[-1]["entwurf"]["id"]
    f.werkbank.protokolle.loeschen(pid)
    f.zeigen("chat")
    from PySide6.QtCore import QUrl
    c.verweis_geklickt(QUrl("entwurf:" + pid))
    assert f.haupt.currentIndex() == f.seiten["chat"] and "gelöscht" in c.hinweis.text()


def test_korrektur_ohne_verb_aendert_den_entwurf(fenster):
    from protokoll_ki import dokument_ki
    assert dokument_ki.kandidat("Bei Thema A ist Herr Weber verantwortlich", True, False)
    assert not dokument_ki.kandidat("Bei Thema A ist Herr Weber verantwortlich", False, False)
    assert not dokument_ki.kandidat("Wer ist verantwortlich?", True, False)


def test_abschrift_nachholen(fenster, tmp_path):
    f, app = fenster
    c = f.chat
    ordner = Path(f.werkbank.ordner) / "aufnahmen"; ordner.mkdir(parents=True, exist_ok=True)
    wav = ordner / "20270112-100000-ab12.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\x01\x00" * 16000)

    class Fehlt:
        def hoeren_datei(self, *a, **k):
            raise RuntimeError("Die Spracherkennung (Whisper) liegt noch nicht auf diesem Mac")
    c.hoerer_holen = lambda: Fehlt()
    c._abschrift_fertig("", "", "", "Abschrift ging nicht: Whisper fehlt — die Aufnahme bleibt auf diesem Mac.")
    assert "(nachholen:)" in c.nachrichten[-1]["content"] and wav.exists()

    class Da:
        def hoeren_datei(self, *a, **k):
            return "Wir haben den Dienstplan besprochen."
    c.hoerer_holen = lambda: Da()
    import os, time
    os.utime(wav, (time.time() - 60, time.time() - 60))
    c.nachholen_anbieten(); assert "nachholen:" in c.hinweis.text()
    from PySide6.QtCore import QUrl
    c.verweis_geklickt(QUrl("nachholen:"))
    assert warten(app, lambda: any(m.get("abschrift") for m in c.nachrichten))
    assert not wav.exists() and c.nachrichten[-2]["content"] == "Wir haben den Dienstplan besprochen."
    assert "wird abgeschrieben" not in c.hinweis.text()


def test_brieffenster_esc_behaelt_aenderungen(fenster):
    f, app = fenster
    from protokoll_ki.brief_dialog import BriefDialog
    d = BriefDialog(f, {"anschrift": ["Firma X"], "betreff": "A", "text": "Hallo"}, f.cfg)
    d.betreff.setText("B"); d.reject()
    assert d.geaendert and d.brief["betreff"] == "B"


def test_mailnotiz_im_chat_mit_eigenem_namen(fenster):
    f, app = fenster
    c = f.chat
    _Modell.antworten["mail"] = "Hier ist die Mail:\n\nBetreff: Termin\n\nHallo Team,\n\nFreitag 10 Uhr.\n\nViele Grüße\n[Dein Name]"
    _sende(f, app, "Termin ist Freitag 10 Uhr für das ganze Team, bitte alle informieren")
    _sende(f, app, "Mail-Notiz erstellen")
    m = c.nachrichten[-1]["mail"]
    assert m["betreff"] == "Termin" and m["text"].endswith("Viele Grüße\nPaula Probe")


def test_ladefehler_eines_modells_bleibt_sichtbar(fenster):
    f, app = fenster
    ml = f.modellliste
    mid = next(iter(ml.zeilen))
    ml._fertig(mid, "HTTPSConnectionPool(host='huggingface.co', port=443): Max retries exceeded")
    assert "keine Verbindung zum Internet" in ml.zeilen[mid]["stand"].text()
    ml._fertig(mid, "abgebrochen")
    assert "Laden ging nicht" not in ml.zeilen[mid]["stand"].text()


def test_update_ohne_netz_verstaendlich(monkeypatch):
    import requests
    from protokoll_ki import aktualisieren
    monkeypatch.setattr(requests, "get", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("Max retries exceeded")))
    with pytest.raises(aktualisieren.UpdateFehler, match="Keine Verbindung"):
        aktualisieren.neueste()


def test_wo_liegt_findet_auch_zu_pruefen_und_verweist_auf_den_finder(fenster, tmp_path, monkeypatch):
    f, app = fenster
    c = f.chat
    abl = f.ablage
    monkeypatch.setattr(abl.z, "vorschlaege", lambda: [{"id": "x", "datei": str(tmp_path / "scan 01.pdf"), "name": "2026-12-01_Musterwerft.pdf",
                                                         "ziel": "Rechnungen/2026/Musterwerft", "erkennung": {"absender": "Musterwerft GmbH"}}])
    _sende(f, app, "Wo liegt die Rechnung von Musterwerft?")
    assert "Zu prüfen" in c.nachrichten[-1]["content"] and "scan 01.pdf" in c.nachrichten[-1]["content"]
    ziel = tmp_path / "Ablage" / "Rechnungen"; ziel.mkdir(parents=True)
    (ziel / "Police Musterversicherung.pdf").write_bytes(b"%PDF-1.4")
    st = abl.z.einstellung(); st["ziel_basis"] = str(tmp_path / "Ablage"); abl.z.set("einstellung", st)
    _sende(f, app, "Wo liegt die Police?")
    assert "](file://" in c.nachrichten[-1]["content"]
    from PySide6.QtCore import QUrl
    from protokoll_ki import macos
    gezeigt = []
    monkeypatch.setattr(macos, "im_finder_zeigen", gezeigt.append)
    c.verweis_geklickt(QUrl.fromLocalFile(str(ziel / "Police Musterversicherung.pdf")))
    assert gezeigt == [str(ziel / "Police Musterversicherung.pdf")]


def test_einrichtung_und_kaestchen_passen(fenster):
    f, app = fenster
    from protokoll_ki.einrichtung import ErsteEinrichtung
    from PySide6.QtWidgets import QCheckBox, QRadioButton
    d = ErsteEinrichtung(f); d.show(); app.processEvents()
    for w in d.findChildren(QRadioButton) + d.findChildren(QCheckBox):        # kein Knopftext breiter als das Fenster (wurde abgeschnitten)
        assert w.sizeHint().width() <= d.width(), w.text()
    d.close()
    from protokoll_ki.aussehen import stylesheet
    for n in ("hell", "dunkel"):
        assert "QCheckBox::indicator:checked" in stylesheet(n)


def test_versenden_ohne_ueberlappung_und_blatt_lesbar(fenster):
    f, app = fenster
    wb = f.werkbank
    v = wb.vorlagen.holen("besprechung")
    p = wb.protokolle.neu(v, "T", "2027-01-12", {"abschnitte": {"rahmen": {"Datum": "12.01.2027", "Art / Ort": "Teams", "Teilnehmer": "A",
                                                                          "Protokoll": "Paula Probe"}, "termin": "keiner"}})
    p = wb.freigeben(p["id"], "Paula Probe")
    f.resize(1080, 760); f.zeigen("neu"); f.neu.oeffnen(p["id"], "mail"); app.processEvents()
    vp = f.neu.versand
    warten(app, lambda: vp.isVisible())
    # „In Mail öffnen“ liegt unter dem Text (vorher lagen „Anhang“ und die Knöpfe über dem Textfeld)
    unten_text = vp.text.mapTo(vp, vp.text.rect().bottomLeft()).y()
    assert vp.senden.mapTo(vp, vp.senden.rect().topLeft()).y() > unten_text
    assert "#ffffff" in f.neu.vorschau.styleSheet()


def test_briefvorschau_wartet_auf_die_pdfium_sperre(tmp_path):
    """pdfium ist nicht threadsicher — die Vorschau darf nicht zeichnen, während die Ablage ein PDF liest (Absturz)."""
    import threading
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from protokoll_ki import brief, briefvorschau
    from protokoll_ki.seite import PDFIUM_SPERRE
    daten = brief.pdf_erstellen({"anschrift": ["A"], "betreff": "B", "text": "Hallo"}, {}, "Paula Probe", tmp_path / "b.pdf").read_bytes()
    fertig = threading.Event()
    with PDFIUM_SPERRE:
        t = threading.Thread(target=lambda: (briefvorschau.seiten_zahl(daten), fertig.set()), daemon=True); t.start()
        assert not fertig.wait(0.5)                     # wartet, solange jemand anderes pdfium benutzt
    assert fertig.wait(5)
