from protokoll_ki import absicht, mailnotiz


def test_absicht_mailnotiz():
    for t in ["Ich möchte gerne 'ne Mail-Notiz erstellen", "Mailnotiz bitte", "schreib mir eine kurze Mail an Herrn Bode",
              "E-Mail erstellen", "Erstelle eine Mail dazu"]:
        assert absicht.erkennen(t)["art"] == "mailnotiz", t
    assert absicht.erkennen("mach eine Telefonnotiz")["art"] == "protokoll"
    assert absicht.erkennen("schick das Protokoll per WhatsApp")["art"] == "versenden"
    assert absicht.erkennen("Wie spät ist es?")["art"] == "chat"


def test_zerlegen():
    z = mailnotiz.zerlegen("Betreff: Termin Werft\n\nHallo Herr Bode,\nder Termin steht.\nGruß")
    assert z == {"betreff": "Termin Werft", "text": "Hallo Herr Bode,\nder Termin steht.\nGruß"}
    assert mailnotiz.zerlegen("**Betreff:** Test\nText")["betreff"] == "Test"
    assert mailnotiz.zerlegen("Nur ein Satz ohne Betreff.") == {"betreff": "", "text": "Nur ein Satz ohne Betreff."}


def test_quelle_abschrift_vor_gespraech():
    n = [{"role": "user", "content": "Notiz A"}, {"role": "user", "content": "Abschrift X", "abschrift": True},
         {"role": "user", "content": "Mail-Notiz erstellen"}]
    assert mailnotiz.quelle(n, "Mail-Notiz erstellen").startswith("Abschrift der Besprechung:\nAbschrift X")
    n2 = [{"role": "user", "content": "Werft verschoben auf Montag"}, {"role": "assistant", "content": "Verstanden."},
          {"role": "user", "content": "Mail-Notiz erstellen"}]
    q = mailnotiz.quelle(n2, "Mail-Notiz erstellen")
    assert "Werft verschoben" in q and "Mail-Notiz erstellen" not in q
    a = mailnotiz.auftrag(n2, "Mail-Notiz erstellen")
    assert a[0]["role"] == "system" and a[1]["content"].endswith("Bitte: Mail-Notiz erstellen")


def test_verlauf_zeigt_mail_mit_zwei_knoepfen():
    from protokoll_ki.chatfenster import verlauf_html
    h = verlauf_html([{"role": "user", "content": "Mail-Notiz erstellen"},
                      {"role": "assistant", "content": "Hier ist die Mail-Notiz.", "mail": {"betreff": "Werft", "text": "Hallo <Team>"}}])
    assert 'href="mailsenden:1"' in h and 'href="wasenden:1"' in h and "Senden per WhatsApp" in h
    assert "&lt;Team&gt;" in h
