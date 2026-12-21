"""Mails ablegen (0.1.8): .eml → PDF der Mail + Anhänge einzeln; in der Ablage werden die Teile wie Dokumente abgelegt."""
import json
from email.message import EmailMessage
from pathlib import Path


def _eml(p: Path, anhang: bytes | None = None):
    if anhang is None:
        from test_ablage import _pdf_mit_text
        q = p.with_name("anhang-quelle.pdf"); _pdf_mit_text(q, "Allianz Versicherungs-AG\nBeitragsrechnung 2027\nBetrag 1.234,56 EUR")
        anhang = q.read_bytes(); q.unlink()
    m = EmailMessage()
    m["From"] = "Allianz Kundenservice <service@allianz.de>"; m["To"] = "chef@bsb.de"
    m["Subject"] = "Ihre Beitragsrechnung 2027"; m["Date"] = "Fri, 18 Dec 2026 10:15:00 +0100"
    m.set_content("Sehr geehrte Damen und Herren,\n\nanbei die Beitragsrechnung.\n\nZahlbar bis 15.01.2027.")
    m.add_attachment(anhang, maintype="application", subtype="pdf", filename="Beitragsrechnung 2027.pdf")
    p.write_bytes(bytes(m))
    return p


def test_zerlegen(tmp_path):
    from protokoll_ki import mailablage
    teile = mailablage.zerlegen(_eml(tmp_path / "a.eml"), tmp_path)
    assert [t.name for t in teile] == ["2026-12-18 Mail Allianz Kundenservice – Ihre Beitragsrechnung 2027.pdf",
                                       "2026-12-18 Anhang Beitragsrechnung 2027.pdf"]
    assert teile[0].read_bytes()[:4] == b"%PDF" and teile[1].read_bytes()[:4] == b"%PDF"


def test_mail_im_eingang_wird_zerlegt_und_abgelegt(tmp_path):
    from protokoll_ki.ablage_dienst import Ablage, neuer_eingang

    class M:
        def bereit(self): return True
        def json_fragen(self, s, t, max_tokens=300):
            art = "Mail" if "E-Mail" in t else "Rechnung"
            return json.dumps({"art": art, "absender": "Allianz", "datum": "18.12.2026", "nummer": "", "betrag": "", "sicher": 95,
                               "wie": "Test", "ziel": "", "frist": "15.01.2027"})
    e = tmp_path / "Eingang"; e.mkdir()
    ein = neuer_eingang("Posteingang", str(e), auto=True, kopie=False)
    a = Ablage(tmp_path / "z", modell_holen=lambda: M(), ocr=lambda png: "")
    a.z.set("eingaenge", [ein]); a.z.set("einstellung", {"ziel_basis": str(tmp_path / "ablage")})
    _eml(e / "mail.eml")
    a.durchsehen(ein)
    v = a.z.verlauf()
    # Mail-PDF nach dem Absender aus dem Mailkopf („Allianz Kundenservice“), nicht nach dem, was die KI liest (Peter 20.12.)
    assert sorted(h["ziel"] for h in v) == ["Mails/2026/Allianz Kundenservice", "Rechnungen/2026/Allianz"]
    assert all(Path(h["ziel_pfad"]).is_file() for h in v)
    assert not (e / "mail.eml").exists() and list(e.iterdir()) == []        # verschoben: Eingang leer, keine Teile liegen geblieben
    assert a.fristen()[0]["frist"].strftime("%d.%m.%Y") == "15.01.2027"


def test_mail_pdf_nennt_wo_die_anhaenge_liegen(tmp_path):
    """0.1.11 (Peter 20.12.): „Gäbe es hier die Möglichkeit zu sagen, wo der Inhalt gelandet ist?“ — die Mail-PDF entsteht nach den
    Anhängen und nennt je Anhang das Ziel."""
    import pypdfium2 as pdfium
    from protokoll_ki.ablage_dienst import Ablage, neuer_eingang

    class M:
        def bereit(self): return True
        def json_fragen(self, s, t, max_tokens=300):
            art = "Mail" if "E-Mail" in t else "Rechnung"
            return json.dumps({"art": art, "absender": "Allianz", "datum": "18.12.2026", "nummer": "", "betrag": "", "sicher": 95,
                               "wie": "Test", "ziel": "", "frist": ""})
    e = tmp_path / "Eingang"; e.mkdir()
    ein = neuer_eingang("Posteingang", str(e), auto=True, kopie=False)
    a = Ablage(tmp_path / "z", modell_holen=lambda: M(), ocr=lambda png: "")
    a.z.set("eingaenge", [ein]); a.z.set("einstellung", {"ziel_basis": str(tmp_path / "ablage")})
    _eml(e / "mail.eml")
    a.durchsehen(ein)
    v = a.z.verlauf()
    mail = next(h for h in v if h["ziel"].startswith("Mails/"))
    anh = next(h for h in v if h["ziel"].startswith("Rechnungen/"))
    doc = pdfium.PdfDocument(mail["ziel_pfad"])
    text = " ".join(doc[i].get_textpage().get_text_range() for i in range(len(doc))).replace("\r", " ").replace("\n", " ")
    assert "Beitragsrechnung 2027.pdf" in text and anh["name"] in text and "Rechnungen/2026/Allianz" in text, text[:600]


def test_werbe_mail_mitsamt_anhang_nach_werbung(tmp_path):
    """0.1.11 (Peter 20.12.: „wenn etwas gelesen wird, was Werbung ist oder totaler Quatsch“): Art Werbung → Werbung/Jahr, nie gelöscht;
    die Anhänge einer Werbe-Mail gehen mit dorthin, auch wenn die KI den Anhang allein anders einordnen würde."""
    from protokoll_ki.ablage_dienst import Ablage, neuer_eingang
    from protokoll_ki import ablage as ab
    assert "Werbung" in ab.ARTEN and ab.ART_ORDNER["Werbung"] == "Werbung/{Jahr}"

    class M:
        def bereit(self): return True
        def json_fragen(self, s, t, max_tokens=300):
            art = "Werbung" if "E-Mail" in t else "Rechnung"
            return json.dumps({"art": art, "absender": "Allianz", "datum": "18.12.2026", "nummer": "", "betrag": "", "sicher": 95,
                               "wie": "Test", "ziel": "", "frist": ""})
    e = tmp_path / "Eingang"; e.mkdir()
    ein = neuer_eingang("Posteingang", str(e), auto=True, kopie=False)
    a = Ablage(tmp_path / "z", modell_holen=lambda: M(), ocr=lambda png: "")
    a.z.set("eingaenge", [ein]); a.z.set("einstellung", {"ziel_basis": str(tmp_path / "ablage")})
    _eml(e / "mail.eml")
    a.durchsehen(ein)
    assert sorted(h["ziel"] for h in a.z.verlauf()) == ["Werbung/2026", "Werbung/2026"]


def test_apple_mail_anhang_in_verschachtelter_mail(tmp_path):
    """Apple Mail: Anhang in multipart/alternative → multipart/mixed (Peter 20.12.: „Mail ja, Inhalte nicht“, Biochemie__2027.docx)."""
    from email.mime.application import MIMEApplication
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText
    from protokoll_ki import mailablage
    innen = MIMEMultipart("mixed")
    innen.attach(MIMEText("<p>Hallo</p>", "html"))
    d = MIMEApplication(b"PK" + b"x" * 500, "vnd.openxmlformats-officedocument.wordprocessingml.document")
    d.add_header("Content-Disposition", "inline", filename="Biochemie__2027.docx"); innen.attach(d)
    innen.attach(MIMEText("<p>Gruß</p>", "html"))
    aussen = MIMEMultipart("alternative"); aussen.attach(MIMEText("Hallo\n\nGruß", "plain")); aussen.attach(innen)
    aussen["From"] = "Beate <b@x.de>"; aussen["Subject"] = "lösungen 2 kreieren"; aussen["Date"] = "Sat, 03 Oct 2026 18:25:00 +0200"
    p = tmp_path / "m.eml"; p.write_bytes(aussen.as_bytes())
    m = mailablage.mail_lesen(p)
    assert [n for n, _ in m["anhaenge"]] == ["Biochemie__2027.docx"]


def test_mail_absender_aus_dem_kopf():
    from protokoll_ki.ablage_dienst import mail_absender
    assert mail_absender({"von_name": "Marcel Nause", "von": "m.nause@ib-nause.de"}) == "Marcel Nause"
    assert mail_absender({"von_name": "m.nause@ib-nause.de", "von": "m.nause@ib-nause.de"}) == "m.nause"
    assert mail_absender({"von_name": "", "von": ""}) == ""
