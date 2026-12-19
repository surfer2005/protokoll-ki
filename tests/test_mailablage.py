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
    assert sorted(h["ziel"] for h in v) == ["Mails/2026/Allianz", "Rechnungen/2026/Allianz"]
    assert all(Path(h["ziel_pfad"]).is_file() for h in v)
    assert not (e / "mail.eml").exists() and list(e.iterdir()) == []        # verschoben: Eingang leer, keine Teile liegen geblieben
    assert a.fristen()[0]["frist"].strftime("%d.%m.%Y") == "15.01.2027"
