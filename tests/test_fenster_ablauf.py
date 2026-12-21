"""Das Fenster (ohne Bildschirm): Seiten wie im Klick-Dummy, Chat-Absichten, Entwurf → Lücken → Freigabe → Dateien, Versand-Panel,
Ablage-Seite, Einstellungs-Reiter. Das Modell ist eine Attrappe (auf dem Mac rechnet llama.cpp)."""
import json

import pytest

ANTWORT = json.dumps({"titel": "Einsatzplanung – Abstimmung Dienstplanung", "abschnitte": {
    "themen": [{"Thema": "Dienstplanung", "Inhalt / Ergebnis": "Abbildung im gleichen Aufbau.", "Verantwortlich": "Uwe Zeller"}],
    "aufgaben": [{"Aufgabe": "Bedeutung der Kürzel liefern", "Verantwortlich": "Uwe Zeller", "Bis wann": "? – bitte ergänzen"}],
    "termin": "26.01.2027, 08:00 Uhr"}})


class Modell:
    modell_name = "Qwen3.5 9B"
    modell_key = "qwen35-9b"

    def bereit(self):
        return True

    def starten(self, **k):
        pass

    def chat(self, n, max_tokens=1500, temperatur=0.3, beim_schreiben=lambda t: True, zaehler=None):
        return ANTWORT, 1, 1

    def stoppen(self):
        pass


@pytest.fixture()
def fenster(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from protokoll_ki import app as appmod, einstellungen
    monkeypatch.setattr(einstellungen, "DATEI", tmp_path / "einstellungen.json")
    monkeypatch.setattr(appmod.Fenster, "engine_holen", lambda self: Modell())
    monkeypatch.setattr(appmod.Fenster, "engine_gestartet", lambda self: Modell())
    f = appmod.Fenster(); f.show(); app.processEvents()
    f.cfg.update(verfasser="Paula Probe", speichern={"ort": "lokal", "pfad": str(tmp_path / "Protokolle"), "pdf": True, "docx": True},
                 versand_auto=False)
    yield f, app
    f.beenden()


def warten(app, bed, s=5.0):
    import time
    ende = time.time() + s
    while time.time() < ende:
        app.processEvents()
        if bed():
            return True
        time.sleep(0.02)
    return False


def test_seiten_wie_im_dummy(fenster):
    f, app = fenster
    r = f.centralWidget()
    assert [r.tabText(i) for i in range(r.count())] == ["Chat", "Protokolle", "Ablage", "Scannen", "Protokoll", "Vorlagen", "Namen", "So geht's",
                                                        "Einstellungen"]
    assert [f.einst.reiter.tabText(i).replace("&&", "&") for i in range(f.einst.reiter.count())] == [
        "Allgemein", "Protokolle", "Chat & Stimme", "Browser-Zugang", "Ablage"]   # Allgemein vorn (Peter 20.12.)
    for k in f.seiten:
        f.zeigen(k); app.processEvents()
    f.sprache("en")
    assert r.tabText(1) == "Minutes" and r.tabText(2) == "Filing"


def test_chat_protokoll_mit_rueckfrage_und_entwurf(fenster):
    f, app = fenster
    c = f.chat
    c.eingabe.setPlainText("Protokoll erstellen"); c.senden()
    assert "brauche ich eine Besprechung" in c.nachrichten[-1]["content"]
    c._abschrift_fertig("Thema Dienstplanung: Uwe zeigt die Planung auf Papier. Offen sind die Kürzel.", "47:12", "Mikrofon + Ton des Macs", "")
    c.eingabe.setPlainText("jetzt Protokoll"); c.senden()
    w = c.nachrichten[-1]["wahl"]
    assert [x[1] for x in w] == ["Besprechungsprotokoll", "Telefonnotiz", "Begehung / Abnahme"] and w[0][2] is True
    from PySide6.QtCore import QUrl
    c.verweis_geklickt(QUrl("vorlage:besprechung"))
    assert warten(app, lambda: any(m.get("entwurf") for m in c.nachrichten))
    e = c.nachrichten[-1]
    assert ("fehlen noch" in e["content"] or "fehlt noch" in e["content"]) and "markiert" in e["content"] and e["entwurf"]["vorlage"] == "Besprechungsprotokoll"
    pid = e["entwurf"]["id"]
    geoeffnet = []
    c.entwurf_oeffnen.connect(geoeffnet.append)
    c.verweis_geklickt(QUrl("entwurf:" + pid))
    assert geoeffnet == [pid] and f.neu.p["id"] == pid
    assert not f.neu.frei.isEnabled()                                         # Lücke → Freigabe gesperrt
    c.eingabe.setPlainText("schick das Protokoll per WhatsApp"); c.senden()
    assert "noch nicht freigegeben" in c.nachrichten[-1]["content"]


def test_freigabe_dateien_und_versand(fenster, tmp_path, monkeypatch):
    f, app = fenster
    wb = f.werkbank
    p = wb.entwurf("besprechung", "Notizen", datum="2027-01-12", teilnehmer=["Brenner, Frank", "Probe, Paula"])
    wb.namen.setzen({"name": "Brenner, Frank", "email": "f.brenner@beispiel.de", "handy": "+49 170 1111111"})
    f.neu.oeffnen(p["id"]); app.processEvents()
    l = wb.luecken(wb.protokolle.laden(p["id"]))
    for x in l:
        wb.setzen(p["id"], x["abschnitt"], x["zeile"], x["feld"], "19.01.2027")
    f.neu.oeffnen(p["id"]); app.processEvents()
    assert f.neu.frei.isEnabled()
    f.neu._freigeben(); app.processEvents()
    q = wb.protokolle.laden(p["id"])
    assert q["stand"] == "freigegeben" and q["stempel"].endswith("· Paula Probe")
    assert all((tmp_path / "Protokolle" / name).exists() for name in ("2027-01-12_Einsatzplanung-Abstimmung-Dienstplanung.pdf",
                                                                       "2027-01-12_Einsatzplanung-Abstimmung-Dienstplanung.docx"))
    gesendet = []
    from protokoll_ki import macos
    monkeypatch.setattr(macos, "mail_oeffnen", lambda an, b, t, anh, prog="auto": gesendet.append((an, b, anh)) or "Apple Mail")
    f.neu.versand.oeffnen(q)
    assert f.neu.versand.gewaehlt() == ["Brenner, Frank"] and f.neu.versand.text.toPlainText().startswith("Sehr geehrte Damen und Herren,")
    f.neu.versand._oeffnen(); app.processEvents()
    assert gesendet[0][0] == [("Brenner, Frank", "f.brenner@beispiel.de")] and len(gesendet[0][2]) == 2
    assert "Apple Mail" in f.neu.versand.meldung.text()
    assert wb.protokolle.laden(p["id"])["versand"][0]["text"].endswith("E-Mail an Frank Brenner")


def test_ablage_seite_und_chatfragen(fenster, tmp_path):
    f, app = fenster
    e = tmp_path / "eingang"; e.mkdir()
    from protokoll_ki.ablage_dienst import neuer_eingang
    f.ablage.z.set("eingaenge", [neuer_eingang("Scanner-Eingang", str(e))])
    f.ablage.z.set("einstellung", {"ziel_basis": str(tmp_path / "ablage-ziel")})
    (e / "Rechnung.pdf").write_bytes(b"%PDF-1.4")
    f.ablage.z.set("vorschlaege", [{"id": "a1", "datei": str(e / "Rechnung.pdf"), "ein": "Scanner-Eingang", "ein_id": "x",
                                     "name": "2026-12-10_Bootswerft-Seeblick_Rechnung_R-2026-1234.pdf", "ziel": "Rechnungen/2026",
                                     "wie": "KI", "sicher": 92, "erkennung": {"art": "Rechnung", "absender": "Bootswerft Seeblick GmbH"}}])
    f.zeigen("ablage"); app.processEvents()
    assert f.ablage_seite.reiter.tabText(0) == "Zu prüfen (1)"
    f.ablage_seite._ablegen(f.ablage.z.vorschlaege()[0], None)
    assert (tmp_path / "ablage-ziel" / "Rechnungen/2026/2026-12-10_Bootswerft-Seeblick_Rechnung_R-2026-1234.pdf").exists()
    f.chat.eingabe.setPlainText("Wo liegt die Rechnung von Bootswerft Seeblick?"); f.chat.senden()
    assert "Rechnungen/2026/2026-12-10_Bootswerft-Seeblick" in f.chat.nachrichten[-1]["content"]
    f.chat.eingabe.setPlainText("Was ist heute reingekommen?"); f.chat.senden()
    assert f.chat.nachrichten[-1]["content"].startswith("Heute im Eingang: 0 Dateien warten")


def test_menue_der_menueleiste():
    from protokoll_ki.dienst import menue_eintraege
    m = menue_eintraege({"eingaenge": 2, "vorschlaege": 4, "zuletzt": "x.pdf", "pausiert_bis": 0}, True)
    texte = [t for _a, t in m]
    assert "Protokoll KI läuft im Hintergrund" in texte and "beobachtet 2 Eingangsordner" in texte
    assert ("ablage", "4 Dateien zu prüfen – ansehen …") in m and "Pausieren für 1 Stunde" in texte
    aus = [t for _a, t in menue_eintraege({}, False)]
    assert "Im Hintergrund laufen lassen (wie Hazel)" in aus and "Protokoll KI öffnen" in aus
    p = [t for _a, t in menue_eintraege({"pausiert_bis": 4_000_000_000}, True, jetzt=1_000)]
    assert any(t.startswith("Protokoll KI ist pausiert bis") for t in p) and "Fortsetzen" in p


def test_hintergrunddienst_launchagent(tmp_path):
    import plistlib
    from pathlib import Path
    from protokoll_ki import autostart
    aufrufe = []
    app = Path("/Applications/Protokoll KI.app")
    autostart.dienst_setzen(True, heim=tmp_path, app=app, starten=lambda an, d: aufrufe.append(an))
    d = plistlib.loads(autostart.dienst_plist_pfad(tmp_path).read_bytes())
    assert d["ProgramArguments"] == ["/Applications/Protokoll KI.app/Contents/MacOS/Protokoll KI", "--dienst"] and d["RunAtLoad"]
    assert autostart.dienst_an(tmp_path) and not autostart.ist_an(tmp_path)          # getrennt vom Fenster-Autostart
    autostart.dienst_setzen(False, heim=tmp_path, starten=lambda an, d: aufrufe.append(an))
    assert not autostart.dienst_an(tmp_path) and aufrufe == [True, False]


def test_einrichtung_hineinziehen_fristen_hilfe(fenster, tmp_path):
    """0.1.8: Einrichtung beim ersten Start, Datei ins Fenster ziehen → abgelegt, Reiter Fristen, Seite So geht's."""
    import json
    from PySide6.QtCore import QUrl
    from protokoll_ki.einrichtung import ErsteEinrichtung, anwenden
    from test_ablage import _pdf_mit_text
    f, app = fenster
    d = ErsteEinrichtung(f); d.ein.setText(str(tmp_path / "Post")); d.ziel.setText(str(tmp_path / "Ablage"))
    gesetzt = []
    anwenden(f.ablage, d.werte(), lambda an: gesetzt.append(an))
    ein = f.ablage.z.eingaenge()[-1]
    f.ablage.z.set("eingaenge", [ein])            # Hineingezogenes zählt zum ersten Eingang (frühere Tests haben eigene angelegt)
    assert ein["kopie"] is False and ein["auto"] and gesetzt == [True] and (tmp_path / "Post").is_dir()
    assert f.ablage.z.einstellung()["ziel_basis"] == str(tmp_path / "Ablage")

    class M:
        def bereit(self): return True
        def json_fragen(self, s, t, max_tokens=300):
            return json.dumps({"art": "Steuer", "absender": "Finanzamt", "datum": "10.12.2026", "nummer": "", "betrag": "", "sicher": 95,
                               "wie": "Test", "ziel": "", "frist": "10.01.2027"})
    f.ablage.modell_holen = lambda: M()
    q = tmp_path / "Bescheid.pdf"; _pdf_mit_text(q, "Finanzamt Konstanz\nEinkommensteuerbescheid 2025\nEinspruch bis 10.01.2027")
    vorher = len(f.ablage.z.verlauf())
    from PySide6.QtCore import QMimeData
    mi = QMimeData(); mi.setUrls([QUrl.fromLocalFile(str(q))])
    f.dropEvent(type("E", (), {"mimeData": lambda self: mi})())
    ok = warten(app, lambda: len(f.ablage.z.verlauf()) == vorher + 1, 10)
    assert ok, (f.ablage.z.get("protokoll", [])[:5], f.ablage.z.vorschlaege()[:1])
    h = f.ablage.z.verlauf()[0]
    assert h["ziel"] == "Steuer/2026" and q.exists()                         # hineingezogen = Kopie, Original bleibt
    f.ablage_seite.auffrischen(); app.processEvents()
    assert f.ablage_seite.reiter.tabText(1).startswith("Fristen (")
    assert any(f.ablage_seite.fr.item(i, 1).text().startswith("Steuer") for i in range(f.ablage_seite.fr.rowCount()))


def test_ablegeflaeche_in_der_seitenleiste(fenster, tmp_path):
    """0.1.9: Fläche „Mail oder Datei hierher ziehen“ unten in der Seitenleiste; eine .eml aus dem Finder → Mail-PDF + Anhang abgelegt."""
    import json
    from PySide6.QtCore import QMimeData, QUrl
    from test_ablage import _pdf_mit_text
    from email.message import EmailMessage
    f, app = fenster
    assert f.ablegeflaeche.isVisibleTo(f) and f.ablegeflaeche.parent() is f.haupt.leiste
    assert not hasattr(f.ablage_seite, "mail_knopf")

    class M:
        def bereit(self): return True
        def json_fragen(self, s, t, max_tokens=300):
            return json.dumps({"art": "Mail" if "E-Mail" in t else "Rechnung", "absender": "Allianz", "datum": "18.12.2026", "nummer": "",
                               "betrag": "", "sicher": 95, "wie": "Test", "ziel": "", "frist": ""})
    f.ablage.modell_holen = lambda: M()
    anhang = tmp_path / "r.pdf"; _pdf_mit_text(anhang, "Allianz\nRechnung 2027")
    m = EmailMessage(); m["From"] = "Allianz <service@allianz.de>"; m["To"] = "chef@example.de"; m["Subject"] = "Beitrag 2027"
    m["Date"] = "Fri, 18 Dec 2026 10:00:00 +0100"; m.set_content("Anbei die Rechnung.")
    m.add_attachment(anhang.read_bytes(), maintype="application", subtype="pdf", filename="Rechnung.pdf")
    eml = tmp_path / "beitrag.eml"; eml.write_bytes(bytes(m))
    f.ablage.z.set("eingaenge", [{**f.ablage.z.eingaenge()[0], "auto": True}] if f.ablage.z.eingaenge() else [])
    vorher = len(f.ablage.z.verlauf()) + len(f.ablage.z.vorschlaege())
    mime = QMimeData(); mime.setUrls([QUrl.fromLocalFile(str(eml))])
    assert f.ablage_seite.hineinziehen(mime) == 1
    ok = warten(app, lambda: len(f.ablage.z.verlauf()) + len(f.ablage.z.vorschlaege()) >= vorher + 2, 15)
    assert ok, (f.ablage.z.get("protokoll", [])[:6], f.ablage.z.eingaenge())
    assert eml.exists()                                                     # Original bleibt, wo es war


def test_neues_protokoll_nur_im_chat_und_tondatei(fenster, tmp_path):
    """0.1.10 (Peter 19.12.): „Neues Protokoll“ steht nicht mehr in der Seitenleiste, ein geöffnetes Protokoll zeigt nur „Entwurf prüfen ·
    Freigegeben“; eine Tonaufnahme auf der Ablegefläche wird abgeschrieben und landet im Chat."""
    import array
    import math
    import wave
    from PySide6.QtCore import QMimeData, QUrl
    f, app = fenster
    l, z, _s = f.haupt._seiten[f.seiten["neu"]]
    assert l.item(z).isHidden()
    assert [c.isVisibleTo(f.neu) for c in f.neu.schritt_chips] == [False, False, True, True]
    f.liste.neu.emit(); app.processEvents()
    assert f.haupt.stapel.currentIndex() == f.seiten["chat"]

    class H:
        def hoeren_datei(self, pfad, sprache="de", fortschritt=lambda t: None):
            return "Wir haben den Steg 3 begangen. Frank kümmert sich um die Leiter."
    f.chat.hoerer_holen = lambda: H()
    ton = tmp_path / "Begehung.wav"
    with wave.open(str(ton), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(array.array("h", (int(3000 * math.sin(i / 9)) for i in range(16000 * 2))).tobytes())
    f.zeigen("ablage"); app.processEvents()
    mime = QMimeData(); mime.setUrls([QUrl.fromLocalFile(str(ton))])
    vorher = len(f.chat.nachrichten)
    f.ablegeflaeche.ablegen(mime)
    assert f.haupt.stapel.currentIndex() == f.seiten["chat"]
    assert warten(app, lambda: len(f.chat.nachrichten) > vorher, 10)
    n = [x for x in f.chat.nachrichten if x.get("abschrift")][-1]
    assert "Steg 3" in n["content"] and n["quelle"] == "Tondatei" and ton.exists()


def test_fortschritt_in_der_ablegeflaeche():
    """0.1.11 (Peter 20.12.: „schlecht zu erkennen, was passiert – Fortschritt, am besten auch wohin es ging“)."""
    from protokoll_ki.seite_ablage import ergebnis_text
    assert ergebnis_text("a.pdf", {"name": "2026-12-20_Rechnung.pdf", "ziel": "Rechnungen/2026"}) == "✓ 2026-12-20_Rechnung.pdf → Rechnungen/2026"
    assert "Zu prüfen" in ergebnis_text("a.pdf", {"id": "x1", "name": "a.pdf"})
    assert "schon bekannt" in ergebnis_text("a.pdf", None)
    t = ergebnis_text("Mail.eml", {"mail": "Mail.eml", "je_teil": [{"name": "Mail.pdf", "ziel": "Post"}, {"id": "y", "name": "Anhang.pdf"}]})
    assert t.startswith("✉ Mail.eml") and "✓ Mail.pdf → Post" in t and "Anhang.pdf: wartet" in t
    from protokoll_ki.ablegeflaeche import AblegeFlaeche
    f = AblegeFlaeche(lambda m: None)
    f.zeigen("✓ x → y")
    assert f.status.text() == "✓ x → y" and not f.status.isHidden()


def test_protokoll_zur_datei_und_firmenordner():
    """0.1.11 (Peter 20.12.): aus dem Protokoll direkt zur Datei; Rechnungen nach Firma, auch wenn die KI nur „Rechnungen“ nennt."""
    from protokoll_ki.seite_ablage import protokoll_datei
    ab_ = {"2026-12-19_ib_Rechnung.pdf": "/x/Rechnungen/2026/ib/2026-12-19_ib_Rechnung.pdf"}
    assert protokoll_datei("Abgelegt: 2026-12-19_ib_Rechnung.pdf → Rechnungen", ab_).endswith("ib_Rechnung.pdf")
    assert protokoll_datei("Zu prüfen: a.pdf – unsicher", ab_) == ""
    from protokoll_ki import ablage as ab
    erk = {"art": "Rechnung", "absender": "ib datentechnik", "datum": "2026-12-19", "ziel": "Rechnungen", "sicher": 95}
    vs = ab.entscheiden("/e/a.pdf", erk, [], {"auto": True, "name": "E"}, ab.MUSTER, "", None)
    assert vs["ziel"].startswith("Rechnungen/2026/"), vs["ziel"]
    # 21.12.: ein ANDERER von der KI genannter Ordner verdrängt das Muster nicht mehr (Mail von Marcel Nause lag unter „Peter Bode“);
    # eigene Ablageorte gehen über Regeln. Ein Unterordner des Muster-Ziels und „Sonstiges“ bleiben der KI überlassen.
    erk2 = dict(erk, ziel="Buchhaltung/Lieferanten")
    assert ab.entscheiden("/e/a.pdf", erk2, [], {"auto": True, "name": "E"}, ab.MUSTER, "", None)["ziel"] == "Rechnungen/2026/ib datentechnik"
    erk3 = dict(erk, ziel="Rechnungen/2026/ib datentechnik/Wartung")
    assert ab.entscheiden("/e/a.pdf", erk3, [], {"auto": True, "name": "E"}, ab.MUSTER, "", None)["ziel"].endswith("/Wartung")
    erk4 = dict(erk, art="Sonstiges", ziel="Buchhaltung/Lieferanten")
    assert ab.entscheiden("/e/a.pdf", erk4, [], {"auto": True, "name": "E"}, ab.MUSTER, "", None)["ziel"] == "Buchhaltung/Lieferanten"
    mail = {"art": "Mail", "absender": "Marcel Nause", "datum": "2026-12-19", "ziel": "Mails/2026/Peter Bode", "sicher": 95}
    assert ab.entscheiden("/e/m.pdf", mail, [], {"auto": True, "name": "E"}, ab.MUSTER, "", None)["ziel"] == "Mails/2026/Marcel Nause"


def test_ordner_hineinziehen(tmp_path):
    """Frage des Chefs (20.12.): ein ganzer Ordner mit Mails/Dateien aus dem Finder — alles darin wird abgelegt, auch gleich benannte."""
    from PySide6.QtCore import QMimeData, QUrl
    from protokoll_ki.ablage_dienst import Ablage
    from protokoll_ki.seite_ablage import AblageSeite
    q = tmp_path / "Gesichert"; (q / "unter").mkdir(parents=True)
    (q / "a.eml").write_bytes(b"x" * 300); (q / "unter" / "a.eml").write_bytes(b"y" * 300); (q / "notiz.xyz").write_bytes(b"z")
    a = Ablage(tmp_path / "z", modell_holen=None, ocr=lambda png: "")
    s = AblageSeite(a, "")
    gesehen = []
    s._im_hintergrund = lambda d, o=None: gesehen.extend(d)
    m = QMimeData(); m.setUrls([QUrl.fromLocalFile(str(q))])
    assert s.hineinziehen(m) == 2
    assert sorted(p.name for p in gesehen) == ["a (2).eml", "a.eml"] or len({p.name for p in gesehen}) == 2
