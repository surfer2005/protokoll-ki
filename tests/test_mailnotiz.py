from protokoll_ki import absicht, mailnotiz


def test_absicht_mailnotiz():
    for t in ["Mail-Notiz erstellen", "Mailnotiz bitte", "kurze Mail schreiben",
              "E-Mail erstellen", "Erstelle eine Mail dazu"]:
        assert absicht.erkennen(t)["art"] == "mailnotiz", t
    assert absicht.erkennen("mach eine Telefonnotiz")["art"] == "protokoll"
    assert absicht.erkennen("schick das Protokoll per WhatsApp")["art"] == "versenden"
    assert absicht.erkennen("Wie spät ist es?")["art"] == "chat"
    # Peter 18.12.: Befehle nur als knappe Bitte — längere Sätze sind normaler Chat
    assert absicht.erkennen("schreib mir eine kurze Mail an Herrn Bode wegen Montag")["art"] == "chat"
    assert absicht.erkennen("Ich möchte ein Protokoll an die Geschäftsleitung erstellen")["art"] == "chat"
    assert absicht.erkennen("Was ist ein Protokoll?")["art"] == "chat"
    assert absicht.erkennen("Ich möchte gerne 'ne Mail-Notiz erstellen")["art"] == "chat"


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


def test_protokoll_aus_dem_chat():
    """Peter 18.12.: nach einem Chat „Protokoll erstellen“ → das Geschriebene ist die Grundlage (vorher: „Dafür brauche ich eine Besprechung“).
    Bitten an die App und Antworten der KI zählen nicht."""
    from types import SimpleNamespace
    from protokoll_ki.chatfenster import ChatFenster
    n = [{"role": "user", "content": "Wir wollen die Seekarte am 1. Januar in Betrieb nehmen. Dazu muss der Katamaran einen Tag stehen."},
         {"role": "assistant", "content": "Zusammenfassung: Inbetriebnahme 01.01.2026"},
         {"role": "user", "content": "Mail-Notiz erstellen"},
         {"role": "user", "content": "Protokoll erstellen"}]
    t = ChatFenster.notizen(SimpleNamespace(nachrichten=n))
    assert "Katamaran einen Tag stehen" in t and "2026" not in t and "erstellen" not in t
    assert ChatFenster.notizen(SimpleNamespace(nachrichten=[{"role": "user", "content": "Protokoll erstellen"}])) == ""


def test_tabelle_direkt_unter_ueberschrift_wird_tabelle():
    from protokoll_ki.chatfenster import md_html, tabellen_frei
    md = "**Zeitplan**\n| Datum | Tag |\n| :--- | :--- |\n| 31.12.2026 | Donnerstag |"
    assert tabellen_frei(md).split("\n")[1] == ""
    assert "<table" in md_html(md) and "| :---" not in md_html(md)


def test_datum_ohne_jahr_ist_das_naechste():
    from datetime import date
    from protokoll_ki.gespraech import system_text
    from protokoll_ki import mailnotiz
    assert "nächste kommende" in system_text(date(2026, 12, 18)) and "18.12.2026" in system_text(date(2026, 12, 18))
    assert "nächste kommende" in mailnotiz.auftrag([], "Mail-Notiz erstellen")[0]["content"]
