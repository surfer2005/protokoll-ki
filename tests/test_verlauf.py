"""Chatverlauf (0.1.26, Peter 2026-12-02: „gibt es auch den Chatverlauf … ja bitte bauen“) und — ab 0.1.34 — „Vorlesen“ unter
jeder Antwort mit der festen Stimme (Peter 2026-12-05, Klick-Dummy „Chat & Vorlesen“: keine Stimmenwahl und kein „Jede Antwort
vorlesen“ mehr unten). Reine Teile überall, das Fenster mit Qt „offscreen“ (PROTOKOLL_KI_FENSTER=1 bzw. auf dem Mac)."""
import os
import sys
import time
from datetime import datetime

import pytest

from protokoll_ki import einstellungen, verlauf


@pytest.fixture()
def ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "ORDNER", tmp_path)
    monkeypatch.setattr(einstellungen, "DATEI", tmp_path / "einstellungen.json")
    return tmp_path


def test_speichern_laden_liste_suchen(ordner):
    g = verlauf.speichern({"nachrichten": [{"role": "user", "content": "Wie lange kocht ein Ei?", "anhang": "ei.png",
                                            "seiten": [{"data": "GROSS", "mime": "image/png"}]},
                                           {"role": "assistant", "content": "Etwa sieben Minuten."},
                                           {"role": "system", "content": "nie speichern"}]})
    assert g["titel"] == "Wie lange kocht ein Ei?"
    roh = (ordner / "gespraeche" / f"{g['id']}.json").read_text("utf-8")
    assert "GROSS" not in roh and "nie speichern" not in roh and "ei.png" in roh     # Anhang nur mit Namen
    time.sleep(1.1)
    h = verlauf.speichern({"titel": "Urlaub planen", "nachrichten": [{"role": "user", "content": "Wohin im Mai?"}]})
    assert [e["id"] for e in verlauf.liste()] == [h["id"], g["id"]]              # zuletzt geändertes oben
    assert [e["id"] for e in verlauf.suchen("sieben EI")] == [g["id"]]            # Text + Titel, jedes Wort, egal wie geschrieben
    assert [e["id"] for e in verlauf.suchen("urlaub")] == [h["id"]]
    assert verlauf.suchen("") == verlauf.liste()
    assert verlauf.umbenennen(g["id"], "  Eier kochen ")["titel"] == "Eier kochen"
    verlauf.loeschen(g["id"])
    assert verlauf.laden(g["id"]) is None and [e["id"] for e in verlauf.liste()] == [h["id"]]
    assert verlauf.laden("../einstellungen") is None          # nur eigene Dateien im Ordner „gespraeche“
    with pytest.raises(ValueError):
        verlauf.loeschen("../einstellungen")


def test_titel():
    assert verlauf.titel_vorlaeufig("") == "Neues Gespräch"
    lang = "Bitte erkläre mir ganz genau, wie ich in Excel eine Pivot-Tabelle aus mehreren Blättern zusammenbaue"
    t = verlauf.titel_vorlaeufig(lang)
    assert len(t) <= verlauf.TITEL_LAENGE and t.endswith("…") and " " not in t[-2:]
    assert verlauf.titel_saeubern('Titel: „Pivot-Tabelle in Excel“.\nweitere Zeile') == "Pivot-Tabelle in Excel"
    assert verlauf.titel_saeubern("**Eier kochen**") == "Eier kochen"


def test_zeit_kurz():
    h = datetime(2026, 12, 2, 18, 0)
    assert verlauf.zeit_kurz("2026-12-02T09:05:00", h) == "09:05"
    assert verlauf.zeit_kurz("2026-12-01T09:05:00", h) == "gestern"
    assert verlauf.zeit_kurz("2026-11-28T09:05:00", h) == "28.11."
    assert verlauf.zeit_kurz("2025-11-28T09:05:00", h) == "28.11.2025"
    assert verlauf.zeit_kurz("quatsch", h) == ""


# ---------- Fenster ----------
fenster_nur = pytest.mark.skipif(sys.platform != "darwin" and not os.environ.get("PROTOKOLL_KI_FENSTER"), reason="Fenster nur mit Qt prüfbar")


class EngineAttrappe:
    def __init__(self):
        self.anfragen = []

    def bereit(self):
        return True

    def chat(self, n, max_tokens=1500, temperatur=0.3, beim_schreiben=lambda t: True, zaehler=None):
        self.anfragen.append(n)
        if max_tokens == 30:                                  # Titel-Anfrage
            return "„Eier richtig kochen“", 1, 1
        beim_schreiben("Etwa")
        return "Etwa sieben Minuten.", 10, 5


class SprecherAttrappe:
    def __init__(self):
        self.aufrufe = []; self.halt = None

    def sprechen(self, text, sprache="de", lebhaft=None, tempo=None, stimme=None, fortschritt=lambda t: None, modell=None, eingebaut=None,
                 zweck="vertonen", messung=None):
        self.aufrufe.append({"text": text, "stimme": stimme, "modell": modell, "eingebaut": eingebaut, "zweck": zweck})
        if self.halt is not None:                             # „spricht gerade“, bis die Prüfung es freigibt
            self.halt.wait(5)
        raise RuntimeError("nur Prüfung")                     # kein afplay im Test


def warten(app, bedingung, s=5.0):
    ende = time.time() + s
    while time.time() < ende:
        app.processEvents()
        if bedingung():
            return True
        time.sleep(0.02)
    return False
