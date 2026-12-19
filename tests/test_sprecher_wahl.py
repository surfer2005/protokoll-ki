"""Feste Stimme (0.1.34, Peter 2026-12-05, Klick-Dummy „Chat & Vorlesen“): Männerstimme · Qwen3-TTS für alles, keine Wahl mehr;
Vorgaben eines Auftrags aus KAI werden nicht benutzt (und vermerkt). Ab 0.1.35 (Klick-Dummy Version 8): „Stimme geladen halten“ —
Vorgabe aus (auch auf großen Macs), an = laden und behalten, aus = sofort frei; Vorlesen geht nur mit an, Vertonen läuft immer und ist
15 Minuten nach dem letzten Auftrag wieder frei. Ohne Mac/Modell prüfbar (Sprecher werden durch Attrappen ersetzt)."""
import base64
import threading

import pytest

from protokoll_ki import sprecher_qwen, sprecher_wahl
from protokoll_ki.sprecher_wahl import FREIGABE_S, SprecherWahl, abweichung, vorladen_an, vorladen_vorgabe


def test_dienste_sind_gueltiges_python():
    compile(sprecher_qwen.DIENST, "dienst-qwen.py", "exec")
    assert sprecher_qwen.PAKET.startswith("mlx-audio==")
    assert sprecher_wahl.FEST == {"sprecher": "qwen3", "eingebaut": "maennlich"} and "maennlich" in sprecher_qwen.EINGEBAUT
    assert sprecher_wahl.STIMME_NAME == "Männerstimme · Qwen3-TTS"


def test_vorgabe_aus_auch_auf_grossen_macs():
    """0.1.35: „Stimme geladen halten“ ist auf einem neuen Mac aus — die Vorgabe nach Arbeitsspeicher ist entfallen; auf dem Mac mini
    wird sie ausdrücklich eingeschaltet. Ein schon gemerkter Wert (auch aus 0.1.34) bleibt."""
    for ram in (None, 16, 24, 64):
        assert vorladen_vorgabe(ram) is False and vorladen_an({}, ram) is False
    assert vorladen_an({"vorlesen_vorladen": True}, 16) is True and vorladen_an({"vorlesen_vorladen": False}, 64) is False
    assert sprecher_wahl.zweck_von("vorlesen") == "vorlesen" and sprecher_wahl.zweck_von(None) == "vertonen"
    assert sprecher_wahl.zweck_von("irgendwas") == "vertonen"


def test_abweichung_aus_dem_auftrag():
    assert abweichung() == "" and abweichung("qwen3", "maennlich") == ""
    t = abweichung("chatterbox", "weiblich", {"data": "UFJPQkU=", "mime": "audio/wav"})
    assert "Sprecher „chatterbox“" in t and "Stimme „weiblich“" in t and "Stimmprobe" in t and "Männerstimme · Qwen3-TTS" in t


class QwenAttrappe:
    def __init__(self):
        self.aufrufe = []; self.gestoppt = 0; self.laeuft = False; self.lock = threading.Lock(); self.entworfen = []

    def bereit(self):
        return self.laeuft

    def starten(self, fortschritt=lambda t: None):
        self.laeuft = True

    def eingebaute_stimme(self, art, sprache, fortschritt=lambda t: None):
        self.entworfen.append(art)
        return "/tmp/x.wav", "Satz"

    def stoppen(self):
        self.gestoppt += 1; self.laeuft = False

    def sprechen(self, text, sprache="de", stimme_pfad=None, stimme_schluessel=None, eingebaut="maennlich", temperatur=None,
                 fortschritt=lambda t: None):
        with self.lock:
            self.laeuft = True; self.aufrufe.append({"text": text, "stimme_pfad": stimme_pfad, "eingebaut": eingebaut})
            return b"RIFF", 1.5


class Uhr:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def wahl(monkeypatch, tmp_path, cfg=None, ram=16):
    monkeypatch.setattr(sprecher_wahl, "fehlt", lambda *a: [])
    monkeypatch.setattr(sprecher_wahl, "schnell_da", lambda: False)
    monkeypatch.setattr(sprecher_qwen, "LOG", tmp_path / "sprecher-qwen.log")
    uhr = Uhr()
    w = SprecherWahl(cfg if cfg is not None else {}, ram_gb=ram, uhr=uhr)
    q = QwenAttrappe(); w._qwen = q
    return w, q, uhr


def test_immer_die_feste_stimme_vorgaben_werden_vermerkt(monkeypatch, tmp_path):
    w, q, _uhr = wahl(monkeypatch, tmp_path, {"sprecher_modell": "chatterbox", "sprecher_stimme": "weiblich"})
    assert w.sprechen("Hallo") == (b"RIFF", 1.5)
    assert q.aufrufe[-1] == {"text": "Hallo", "stimme_pfad": None, "eingebaut": "maennlich"}      # alte Einstellungen wirken nicht
    # Auftrag aus KAI gibt Chatterbox, Frauenstimme und eine Stimmprobe vor → nichts davon wird benutzt
    w.sprechen("Hallo", "de", 0.5, 0.5, {"data": base64.b64encode(b"PROBE").decode(), "mime": "audio/wav"}, modell="chatterbox", eingebaut="weiblich")
    assert q.aufrufe[-1]["eingebaut"] == "maennlich" and q.aufrufe[-1]["stimme_pfad"] is None
    log = (tmp_path / "sprecher-qwen.log").read_text("utf-8")
    assert "Sprecher „chatterbox“" in log and "Stimmprobe" in log and "nicht benutzt" in log


def test_fehlt_meldet_klar(monkeypatch, tmp_path):
    """Liegt Qwen3-TTS nicht auf dem Mac, kommt eine klare Meldung statt eines stillen Downloads von mehreren GB."""
    from protokoll_ki import modelle
    monkeypatch.setattr(sprecher_qwen, "STIMMEN", tmp_path)
    monkeypatch.setattr(sprecher_qwen, "mitgeliefert", lambda art="maennlich": None)   # ohne mitgelieferte Stimme (vor 0.1.7)
    da = {"qwen-klon"}
    monkeypatch.setattr(modelle, "auf_dem_mac", lambda mid: mid in da)
    assert sprecher_wahl.fehlt() == ["qwen-entwurf"]                         # Männerstimme noch nie erzeugt → Entwurfsmodell nötig
    assert sprecher_wahl.braucht() == ["qwen-klon", "qwen-entwurf"]
    (tmp_path / f"eingebaut-maennlich-{sprecher_qwen.STAND}.wav").write_bytes(b"RIFF")
    assert sprecher_wahl.fehlt() == [] and sprecher_wahl.braucht() == ["qwen-klon"]
    da.clear()
    w = SprecherWahl({})
    with pytest.raises(sprecher_wahl.SprecherFehler, match="liegt nicht auf diesem Mac"):
        w.sprechen("Hallo")
    assert w.zustand() == "fehlt"


def test_aus_vorlesen_laedt_bei_bedarf_und_ist_15_minuten_danach_frei(monkeypatch, tmp_path):
    """Protokoll KI 0.1.2: „Stimme geladen halten“ aus — Vorlesen lädt trotzdem (die App spricht nur mit sich selbst), die Stimme
    bleibt 15 Minuten nach dem letzten Vorlesen und wird dann frei. Ausschalten des Schalters gibt sofort frei."""
    w, q, uhr = wahl(monkeypatch, tmp_path)
    assert not w.vorladen_an
    assert w.sprechen("Hallo", zweck="vorlesen") == (b"RIFF", 1.5)
    assert q.bereit()                                             # nach dem Sprechen nicht gleich wieder frei
    uhr.t += FREIGABE_S - 1
    assert not w.frei_geben_wenn_ruhig() and q.bereit()
    uhr.t += 2
    assert w.frei_geben_wenn_ruhig() and not q.bereit()
    w.sprechen("Noch einmal", zweck="vorlesen"); assert q.bereit()
    assert w.ausschalten() and not q.bereit()                     # Schalter aus → sofort frei


def test_aus_vertonen_laeuft_und_ist_15_minuten_danach_frei(monkeypatch, tmp_path):
    """Vertonen (Hörprobe, Erklärvideos) läuft auch mit aus: lädt bei Bedarf, bleibt bis 15 Minuten nach dem letzten Auftrag (die
    Folgeaufträge eines Videos kommen ohne Ladezeit) und wird dann frei — nie früher, nie während gesprochen wird."""
    w, q, uhr = wahl(monkeypatch, tmp_path)
    gemeldet = []; w.melden = gemeldet.append
    assert not w.vorladen_an
    w.sprechen("Hallo"); assert q.bereit() and w.zustand() == "geladen"           # ohne Zweck = vertonen
    assert not w.ausschalten() and q.bereit()                                      # Vertonung lief gerade → bleibt
    uhr.t += FREIGABE_S - 1
    assert not w.frei_geben_wenn_ruhig() and q.bereit()
    uhr.t += 2
    with q.lock:                                                  # spricht gerade (anderer Weg) → nicht freigeben
        assert not w.frei_geben_wenn_ruhig() and q.bereit()
    assert w.frei_geben_wenn_ruhig() and not q.bereit() and q.gestoppt == 1
    assert w.zustand() == "aus" and "freigegeben" in gemeldet[-1]
    # neue Vertonung lädt wieder, die Uhr beginnt von vorn
    w.sprechen("Noch einmal"); assert q.bereit()
    uhr.t += 60
    assert not w.frei_geben_wenn_ruhig()


def test_an_bleibt_im_speicher_und_aus_gibt_sofort_frei(monkeypatch, tmp_path):
    w, q, uhr = wahl(monkeypatch, tmp_path, {"vorlesen_vorladen": True})
    assert w.vorladen_an
    assert w.vorladen() and q.bereit() and q.entworfen == ["maennlich"]      # Männerstimme gleich erzeugt → erstes Vorlesen sofort
    uhr.t += 10 * FREIGABE_S
    assert not w.frei_geben_wenn_ruhig() and q.bereit()
    w.sprechen("Antwort", zweck="vorlesen"); assert q.bereit()
    # umgestellt auf aus → sofort frei (kein Vertonungsauftrag in den letzten 15 Minuten)
    w.cfg["vorlesen_vorladen"] = False
    gemeldet = []; w.melden = gemeldet.append
    assert w.ausschalten() and not q.bereit() and "ausgeschaltet" in gemeldet[-1]


def test_aus_waehrend_gesprochen_wird_gleich_danach_frei(monkeypatch, tmp_path):
    """Wird „Stimme geladen halten“ ausgeschaltet, während eine Antwort vorgelesen wird, endet das Vorlesen — danach ist sie frei."""
    w, q, _uhr = wahl(monkeypatch, tmp_path, {"vorlesen_vorladen": True})
    w.vorladen(); assert q.bereit()
    alt = q.sprechen

    def sprechen_und_ausschalten(*a, **k):
        w.cfg["vorlesen_vorladen"] = False
        assert not w.ausschalten()                       # spricht gerade → noch nicht
        return alt(*a, **k)
    q.sprechen = sprechen_und_ausschalten
    assert w.sprechen("Antwort", zweck="vorlesen") == (b"RIFF", 1.5)
    assert not q.bereit()                                # gleich danach frei


def test_vorladen_ohne_modell_laedt_nichts(monkeypatch, tmp_path):
    w, q, _uhr = wahl(monkeypatch, tmp_path, {"vorlesen_vorladen": True})
    monkeypatch.setattr(sprecher_wahl, "fehlt", lambda *a: ["qwen-klon"])
    assert not w.vorladen() and not q.bereit()


def test_ein_exemplar_mehrere_wege_nacheinander(monkeypatch, tmp_path):
    """Chat, Heimnetz und KAI-Aufträge sprechen über dasselbe Exemplar — gleichzeitig angestoßen, nacheinander ausgeführt."""
    w, q, _uhr = wahl(monkeypatch, tmp_path, ram=16)
    faeden = [threading.Thread(target=w.sprechen, args=(f"Satz {i}",)) for i in range(6)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join(5)
    assert len(q.aufrufe) == 6 and w._aktiv == 0


def test_mitschrift_nur_einmal(monkeypatch, tmp_path):
    monkeypatch.setattr(sprecher_qwen, "STIMMEN", tmp_path)
    probe = tmp_path / "p.wav"; probe.write_bytes(b"WAV")
    gehoert = []

    def hoeren(daten):
        gehoert.append(daten); return "  Guten Tag, das ist meine Stimme.  "
    assert sprecher_qwen.mitschrift_holen(str(probe), "abc", hoeren) == "Guten Tag, das ist meine Stimme."
    assert sprecher_qwen.mitschrift_holen(str(probe), "abc", hoeren) == "Guten Tag, das ist meine Stimme."
    assert len(gehoert) == 1                      # beim zweiten Mal aus der Ablage
    with pytest.raises(sprecher_qwen.SprecherFehler):
        sprecher_qwen.mitschrift_holen(str(probe), "leer", lambda d: "   ")


class Attrappe:
    def __init__(self):
        self.aufrufe = []

    def sprechen(self, text, *args, **kw):
        self.aufrufe.append((text, args, kw))
        return b"RIFF", 1.5

    def stoppen(self):
        raise AssertionError("die feste Stimme gehört der App — ein anhaltender Ablauf beendet sie nicht")

    def ablauf_endet(self):
        pass


# ---------- 0.1.36: schnelle Vorlese-Variante (Peter 2026-12-07) ----------
def wahl_schnell(monkeypatch, tmp_path, cfg=None, ram=16, da=True):
    """Wie `wahl`, dazu eine zweite Attrappe für „Qwen3-TTS schnell (Vorlesen)“; `da` = liegt sie auf dem Mac."""
    w, gross, uhr = wahl(monkeypatch, tmp_path, cfg, ram)
    stand = {"da": da}
    monkeypatch.setattr(sprecher_wahl, "schnell_da", lambda: stand["da"])
    schnell = QwenAttrappe(); w._schnell = schnell
    return w, gross, schnell, uhr, stand


def test_schnell_liest_vor_vertonen_bleibt_beim_grossen_modell(monkeypatch, tmp_path):
    w, gross, schnell, _uhr, _st = wahl_schnell(monkeypatch, tmp_path, {"vorlesen_vorladen": True})
    w.sprechen("Antwort", zweck="vorlesen")
    w.sprechen("Erklärvideo-Satz", zweck="vertonen")
    w.sprechen("ohne Zweck")                                              # = vertonen
    assert [a["text"] for a in schnell.aufrufe] == ["Antwort"]
    assert [a["text"] for a in gross.aufrufe] == ["Erklärvideo-Satz", "ohne Zweck"]
    assert all(a["eingebaut"] == "maennlich" and a["stimme_pfad"] is None for a in schnell.aufrufe + gross.aufrufe)  # gleiche Stimme
    assert w.vorlese_name() == sprecher_wahl.SCHNELL_NAME == "Qwen3-TTS schnell (Vorlesen)"


def test_ohne_schnell_liest_die_heutige_stimme(monkeypatch, tmp_path):
    w, gross, schnell, _uhr, _st = wahl_schnell(monkeypatch, tmp_path, {"vorlesen_vorladen": True}, da=False)
    w.sprechen("Antwort", zweck="vorlesen")
    assert not schnell.aufrufe and [a["text"] for a in gross.aufrufe] == ["Antwort"] and w.vorlese_name() == "Qwen3-TTS"


def test_geladen_halten_gilt_fuer_das_vorlesemodell(monkeypatch, tmp_path):
    """An: das Vorlesemodell (schnell) wird geladen und bleibt; das große Modell lädt nur fürs Vertonen und ist danach wieder frei —
    auf einem 16-GB-Mac nach 5 Minuten, sonst nach 15. Nie liegen beide dauerhaft im Speicher."""
    w, gross, schnell, uhr, _st = wahl_schnell(monkeypatch, tmp_path, {"vorlesen_vorladen": True}, ram=16)
    assert w.vorladen() and schnell.bereit() and not gross.bereit() and w.zustand() == "geladen"
    w.sprechen("Satz", zweck="vertonen"); assert gross.bereit() and schnell.bereit()
    assert w.freigabe_s == sprecher_wahl.FREIGABE_KLEIN_S == 300
    uhr.t += 299
    assert not w.frei_geben_wenn_ruhig() and gross.bereit()
    uhr.t += 2
    assert w.frei_geben_wenn_ruhig() and not gross.bereit() and schnell.bereit()   # Vorlesemodell bleibt
    uhr.t += 10 * FREIGABE_S
    assert not w.frei_geben_wenn_ruhig() and schnell.bereit()
    # großer Mac: 15 Minuten
    w2, gross2, _s2, uhr2, _st2 = wahl_schnell(monkeypatch, tmp_path, {"vorlesen_vorladen": True}, ram=64)
    w2.sprechen("Satz", zweck="vertonen"); uhr2.t += FREIGABE_S - 1
    assert w2.freigabe_s == FREIGABE_S and not w2.frei_geben_wenn_ruhig() and gross2.bereit()


def test_aus_gibt_das_vorlesemodell_sofort_frei(monkeypatch, tmp_path):
    w, gross, schnell, _uhr, _st = wahl_schnell(monkeypatch, tmp_path, {"vorlesen_vorladen": True})
    w.vorladen(); w.sprechen("Satz", zweck="vertonen")
    w.cfg["vorlesen_vorladen"] = False
    assert w.ausschalten() and not schnell.bereit() and gross.bereit()             # Vertonung lief gerade → großes bleibt
    w.sprechen("Antwort", zweck="vorlesen")                                       # 0.1.2: Vorlesen lädt bei Bedarf
    assert schnell.aufrufe and schnell.bereit()


def test_schnell_geladen_oder_entfernt(monkeypatch, tmp_path):
    """Nach dem Laden der schnellen Variante liest sie vor (vorgeladen, wenn „Stimme geladen halten“ an) und das große Modell wird —
    weil es nur noch vertont — nach der Frist frei. Wird sie entfernt, endet ihr Dienst und das große Modell liest wieder vor."""
    w, gross, schnell, uhr, st = wahl_schnell(monkeypatch, tmp_path, {"vorlesen_vorladen": True}, da=False)
    w.vorladen(); assert gross.bereit() and not schnell.bereit()
    uhr.t += 10 * FREIGABE_S
    assert not w.frei_geben_wenn_ruhig() and gross.bereit()                       # großes = Vorlesemodell → gehalten
    st["da"] = True
    w.modelle_geaendert()
    import time as _t
    for _ in range(50):
        if schnell.bereit():
            break
        _t.sleep(0.02)
    assert schnell.bereit()
    assert w.frei_geben_wenn_ruhig() and not gross.bereit()                       # großes nur noch fürs Vertonen → frei
    st["da"] = False
    w.modelle_geaendert()
    for _ in range(50):
        if gross.bereit():
            break
        _t.sleep(0.02)
    assert not schnell.bereit() and gross.bereit()


def test_fehlt_je_zweck(monkeypatch, tmp_path):
    from protokoll_ki import modelle
    monkeypatch.setattr(sprecher_qwen, "STIMMEN", tmp_path)
    (tmp_path / f"eingebaut-maennlich-{sprecher_qwen.STAND}.wav").write_bytes(b"RIFF")
    da = {"qwen-schnell"}
    monkeypatch.setattr(modelle, "auf_dem_mac", lambda mid: mid in da)
    assert sprecher_wahl.fehlt("vorlesen") == [] and sprecher_wahl.fehlt("vertonen") == ["qwen-klon"]
    da.clear()
    assert sprecher_wahl.fehlt("vorlesen") == ["qwen-klon"]                       # ohne schnell: heutige Stimme
    from protokoll_ki import sprecher_qwen as q
    assert q.MODELL_SCHNELL == "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-8bit" and q.MODELL_KLON.endswith("1.7B-Base-bf16")
    assert modelle.qwen_repo("qwen-schnell") == q.MODELL_SCHNELL and modelle.qwen_repo("qwen-klon") == q.MODELL_KLON


