"""Dokumente im Chat wie bei Claude (Peter 18.12.): die KI entscheidet erstellen/ändern/chatten; Regeln als Rückfall."""
import json
from datetime import date

from protokoll_ki import dokument_ki as dk
from protokoll_ki.vorlagen import EINGEBAUT

V = list(EINGEBAUT.values())
DIKTAT = ("Erstell mir ein Besprechungsprotokoll. Teilnehmer Müller, Schmidt und Firma Seeblick, heute 10 Uhr in der Werft. "
          "Thema A Rumpf streichen, verantwortlich Firma Seeblick bis Freitag. Thema B Ersatzteile bestellen, mache ich bis morgen.")


def test_kandidat_nur_wenn_es_danach_aussieht():
    assert dk.kandidat(DIKTAT, False, False)
    assert not dk.kandidat("Wie warm wird es morgen am Bodensee?", False, False)
    assert not dk.kandidat("Bei Thema A ist Herr Weber verantwortlich", False, False)      # ohne Entwurf nichts zu ändern
    assert dk.kandidat("Bei Thema A ist nicht Seeblick, sondern Herr Weber verantwortlich", True, False)


def test_regel_als_rueckfall():
    assert dk.regel(DIKTAT, False, False) == "protokoll_neu"
    assert dk.regel("Schreib daraus eine Mail an das Team", False, False) == "mail_neu"
    assert dk.regel("Ergänze Thema C: Abnahme am 15.01.", True, False) == "protokoll_aendern"
    assert dk.regel("Mach die Mail kürzer", True, True) == "mail_aendern"
    assert dk.regel("Was ist ein Protokoll?", False, False) == "chat"


def test_lesen_der_antwort():
    ok = dk.lesen('{"aktion": "protokoll_neu", "vorlage": "telefon"}', "…", False, False, V)
    assert ok == {"aktion": "protokoll_neu", "vorlage": "telefon"}
    assert dk.lesen("kaputt", DIKTAT, False, False, V)["aktion"] == "protokoll_neu"            # Regel springt ein
    assert dk.lesen('{"aktion": "protokoll_aendern"}', "Ergänze Thema C", False, False, V)["aktion"] == "chat"   # kein Entwurf
    assert dk.lesen('{"aktion": "protokoll_neu", "vorlage": "gibtsnicht"}', "x", False, False, V)["vorlage"] == ""


def test_zeitregeln_und_ich():
    t = dk.zeit_regeln(date(2026, 12, 18), "Peter Bode")
    assert "Freitag, der 18.12.2026" in t and "Peter Bode" in t and "nächste kommende" in t


def test_aendern_behaelt_fotos_und_zeigt_alles():
    v = EINGEBAUT["begehung"]
    alt = {"titel": "Begehung", "abschnitte": {"maengel": [{"Nr.": "1", "Stelle": "Bug", "Mangel": "Riss", "_fotos": ["a.jpg"]}]}}
    neu = {"titel": "Begehung", "abschnitte": {"maengel": [{"Nr.": "1", "Stelle": "Bug", "Mangel": "Riss, 20 cm"}]}}
    assert dk.fotos_behalten(alt, neu)["abschnitte"]["maengel"][0]["_fotos"] == ["a.jpg"]
    assert "_fotos" not in dk.aendern_nachricht(alt, "Riss ist 20 cm")
    md = dk.blatt_markdown({"titel": "Werft", "abschnitte": {"rahmen": {"Datum": "18.12.2026"},
                            "aufgaben": [{"Nr.": "1", "Aufgabe": "Rumpf | streichen", "Verantwortlich": "Seeblick",
                                          "Bis wann": "? – bitte ergänzen"}]}}, EINGEBAUT["besprechung"])
    assert "### Werft" in md and "| Nr. | Aufgabe |" in md and "**? – bitte ergänzen**" in md and "Rumpf / streichen" in md
