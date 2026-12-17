"""0.1.40 (Peter 2026-12-09: „Qwen 4 testen, aber nur aus sicheren Quellen“): feste Quellen + SHA-256 je Datei, llama.cpp fest,
Abweichung = kein Start; Modell je Auftrag aus KAI (Schalter „Modell aus KAI umschalten erlauben“)."""
import hashlib
import io
import os
import tarfile
import threading
import time

import pytest

from protokoll_ki import einstellungen, engine, pruefung


@pytest.fixture()
def ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "ORDNER", tmp_path)
    monkeypatch.setattr(engine, "MODELL_ORDNER", tmp_path / "modelle")
    monkeypatch.setattr(engine, "PROGRAMM", tmp_path / "llama")
    (tmp_path / "modelle").mkdir()
    return tmp_path


# ---------- Modellliste ----------

def test_jedes_download_modell_hat_feste_quelle():
    """Jedes Modell zum Herunterladen hat Revision (40 Zeichen) und je Datei SHA-256 (64 hex) + Größe; die Summe passt zu „bytes“."""
    for key, m in einstellungen.MODELLE.items():
        if m.get("datei"):
            continue
        q = pruefung.QUELLEN[key]
        assert m["hf"].split(":")[0] == q["repo"], key
        assert len(q["revision"]) == 40 and all(c in "0123456789abcdef" for c in q["revision"]), key
        gesamt = 0
        for d, (sha, groesse) in q["dateien"].items():
            assert len(sha) == 64 and int(sha, 16) >= 0 and groesse > 0, (key, d)
            gesamt += groesse
        assert sum(1 for d in q["dateien"] if pruefung.ist_bildteil(d)) == 1, key      # alle lesen Bilder
        assert abs(gesamt - m["bytes"]) / gesamt < 0.06, (key, gesamt, m["bytes"])
    assert set(pruefung.QUELLEN) <= set(einstellungen.MODELLE)


def test_testmodelle_nicht_vorgabe():
    M = einstellungen.MODELLE
    assert einstellungen.VORGABE_MODELL == "qwen35-9b"
    for k, name in (("qwen4-35b-a3b", "Qwen4 35B-A3B (Test, neu)"), ("gemma4-31b", "Gemma 4 31B (Test, Dokumente)"),
                    ("qwen38-27b", "Qwen3.8 27B (Test, Dokumente)")):
        assert M[k]["name"] == name and "Test" in name and "empfohlen" not in name
        assert M[k]["hf"].startswith("ggml-org/") and M[k]["ram"] >= 32 and M[k]["groesse"].startswith("ca.")
    q4 = pruefung.QUELLEN["qwen4-35b-a3b"]["dateien"]
    assert [d for d in q4 if "-of-" in d] == [f"Qwen4-35B-A3B-Q4_K_M-0000{i}-of-00003.gguf" for i in (1, 2, 3)]
    assert "mmproj-Qwen4-35B-A3B-Q8_0.gguf" in q4 and not any(d.startswith("mtp-") for d in q4)
    assert M["qwen4-35b-a3b"]["llama_min"] == "b13104"


def test_qwen4_geteilt_startet_mit_teil_1(ordner):
    """Geteilte Datei: -m zeigt auf Teil 1, die übrigen liegen mit gleichem Vorsatz daneben (so findet llama.cpp sie)."""
    m = ordner / "modelle"
    pfade = {}
    for d, (_s, g) in pruefung.QUELLEN["qwen4-35b-a3b"]["dateien"].items():
        p = m / pruefung.flach_name("qwen4-35b-a3b", d)
        with open(p, "wb") as f:
            f.truncate(g)
        pfade[d] = p
    assert engine.auf_dem_mac("qwen4-35b-a3b")
    q = engine.modell_quelle("qwen4-35b-a3b", dateien=pfade)
    assert q[1].endswith("ggml-org_Qwen4-35B-A3B-GGUF_Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf")
    assert q[2:] == ["--mmproj", str(pfade["mmproj-Qwen4-35B-A3B-Q8_0.gguf"])]
    assert [f.name.split("-of-")[0][-5:] for f in engine.gguf_dateien("qwen4-35b-a3b")] == ["00001", "00002", "00003"]
    os.unlink(pfade["Qwen4-35B-A3B-Q4_K_M-00002-of-00003.gguf"])
    assert not engine.auf_dem_mac("qwen4-35b-a3b")              # ein Teil fehlt → nicht auf dem Mac


# ---------- Prüfsummen ----------

def _quelle(monkeypatch, inhalte: dict):
    """Ein Testmodell mit echten (kleinen) Dateien als hinterlegte Quelle."""
    dateien = {d: (hashlib.sha256(b).hexdigest(), len(b)) for d, b in inhalte.items()}
    monkeypatch.setitem(pruefung.QUELLEN, "qwen35-9b", {"repo": "unsloth/Qwen3.5-9B-GGUF", "revision": "a" * 40, "dateien": dateien})


def test_pruefsumme_passt_und_zwischenspeicher(ordner, monkeypatch):
    inhalt = {"Qwen3.5-9B-Q4_K_M.gguf": b"modell" * 100, "mmproj-F16.gguf": b"bild" * 50}
    _quelle(monkeypatch, inhalt)
    m = ordner / "modelle"
    for d, b in inhalt.items():
        (m / pruefung.flach_name("qwen35-9b", d)).write_bytes(b)
    assert not pruefung.bestaetigt("qwen35-9b", m)
    raus = pruefung.modell_pruefen("qwen35-9b", m)
    assert set(raus) == set(inhalt) and pruefung.bestaetigt("qwen35-9b", m)
    assert engine.bestaetigte_modelle() == [{"id": "qwen35-9b", "name": einstellungen.MODELLE["qwen35-9b"]["name"]}]
    # zweites Mal: aus dem Zwischenspeicher (gleiche Größe + Änderungszeit), die Datei wird nicht gelesen
    gelesen = []
    echt_open = open
    monkeypatch.setattr("builtins.open", lambda p, *a, **k: (gelesen.append(str(p)), echt_open(p, *a, **k))[1])
    pruefung.modell_pruefen("qwen35-9b", m)
    assert not [p for p in gelesen if p.endswith(".gguf")]


def test_abweichung_startet_nicht(ordner, monkeypatch):
    inhalt = {"Qwen3.5-9B-Q4_K_M.gguf": b"modell" * 100, "mmproj-F16.gguf": b"bild" * 50}
    _quelle(monkeypatch, inhalt)
    m = ordner / "modelle"
    for d, b in inhalt.items():
        (m / pruefung.flach_name("qwen35-9b", d)).write_bytes(b)
    pruefung.modell_pruefen("qwen35-9b", m)
    # gleich groß, anderer Inhalt, neue Änderungszeit → wird neu gerechnet und abgelehnt
    p = m / pruefung.flach_name("qwen35-9b", "Qwen3.5-9B-Q4_K_M.gguf")
    p.write_bytes(b"MODELL" * 100); os.utime(p, ns=(time.time_ns() + 10**9, time.time_ns() + 10**9))
    with pytest.raises(pruefung.PruefFehler, match="Prüfsumme stimmt nicht"):
        pruefung.modell_pruefen("qwen35-9b", m)
    assert not pruefung.bestaetigt("qwen35-9b", m) and engine.bestaetigte_modelle() == []
    # die Engine startet dann kein Rechenprogramm und versucht es auch nicht erneut
    monkeypatch.setattr(engine, "programm_laden", lambda *a, **k: ordner / "llama-server")
    monkeypatch.setattr(engine, "uebrig_gebliebene_beenden", lambda *a, **k: None)
    monkeypatch.setattr(engine.subprocess, "Popen", lambda *a, **k: pytest.fail("darf nicht starten"))
    monkeypatch.setattr(engine.time, "sleep", lambda s: None)
    e = engine.Engine("qwen35-9b", melden=lambda *_: None, plaetze=1)
    with pytest.raises(pruefung.PruefFehler):
        e.starten(versuche=3)


def test_download_prueft_und_setzt_fort(ordner, monkeypatch):
    daten = b"0123456789" * 1000
    sha = hashlib.sha256(daten).hexdigest()

    class Antwort:
        def __init__(self, start):
            self.status_code, self.start = (206 if start else 200), start

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def iter_content(self, n):
            for i in range(self.start, len(daten), 3000):
                yield daten[i:i + 3000]
    anfragen = []

    def get(url, headers=None, **k):
        anfragen.append(headers.get("Range"))
        start = int(headers["Range"].split("=")[1].rstrip("-")) if headers.get("Range") else 0
        return Antwort(start)
    monkeypatch.setattr(engine.requests, "get", get)
    ziel = ordner / "modelle" / "x.gguf"
    (ordner / "modelle" / "x.gguf.downloadInProgress").write_bytes(daten[:4000])     # halb geladen
    engine.datei_laden("u", ziel, sha, len(daten))
    assert ziel.read_bytes() == daten and anfragen == ["bytes=4000-"] and pruefung.sha256(ziel) == sha
    # falscher Inhalt → verworfen, nicht abgelegt
    with pytest.raises(pruefung.PruefFehler):
        engine.datei_laden("u", ordner / "modelle" / "y.gguf", "0" * 64, len(daten))
    assert not (ordner / "modelle" / "y.gguf").exists() and not (ordner / "modelle" / "y.gguf.downloadInProgress").exists()


def test_sprachmodelle_pruefen(tmp_path, monkeypatch):
    repo = "mlx-community/whisper-large-v3-turbo"
    w = b"gewichte" * 10
    monkeypatch.setitem(pruefung.SPRACH_QUELLEN, repo, {"revision": "r", "dateien": {"weights.safetensors": (hashlib.sha256(w).hexdigest(), len(w))}})
    monkeypatch.setattr(einstellungen, "ORDNER", tmp_path)
    d = tmp_path / "hf" / "hub" / "models--mlx-community--whisper-large-v3-turbo"
    (d / "refs").mkdir(parents=True); (d / "refs" / "main").write_text("abc")
    (d / "snapshots" / "abc").mkdir(parents=True); (d / "snapshots" / "abc" / "weights.safetensors").write_bytes(w)
    pruefung.hub_pruefen(tmp_path / "hf", repo)
    from protokoll_ki import hoerer
    hoerer.gewichte_pruefen(tmp_path / "hf", repo)
    (d / "snapshots" / "abc" / "weights.safetensors").write_bytes(b"X" * len(w))
    os.utime(d / "snapshots" / "abc" / "weights.safetensors", ns=(time.time_ns() + 10**9,) * 2)
    with pytest.raises(hoerer.HoererFehler, match="Prüfsumme"):
        hoerer.gewichte_pruefen(tmp_path / "hf", repo)
    hoerer.gewichte_pruefen(tmp_path / "leer", repo, nur_wenn_da=True)        # noch nicht geladen: nichts zu prüfen
    for r in ("mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16", "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-8bit",
              "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-bf16", "mlx-community/whisper-large-v3-turbo"):
        assert r in pruefung.SPRACH_QUELLEN


# ---------- llama.cpp fest ----------

def test_llama_fassung_vergleich():
    assert pruefung.llama_nummer("b13104") == 13104 and pruefung.llama_nummer("") == 0 and pruefung.llama_nummer("v1") == 0
    assert pruefung.LLAMA["tag"] == "b13104" and len(pruefung.LLAMA["sha256"]) == 64
    assert pruefung.LLAMA["url"].endswith("/b13104/llama-b13104-bin-macos-arm64.tar.gz")
    assert engine.braucht_neues_programm("b12473") and engine.braucht_neues_programm("")
    assert not engine.braucht_neues_programm("b13104") and not engine.braucht_neues_programm("b13200")


def _archiv(tag):
    puf = io.BytesIO()
    with tarfile.open(fileobj=puf, mode="w:gz") as t:
        inhalt = b"#!/bin/sh\n"
        ti = tarfile.TarInfo(f"llama-{tag}/llama-server"); ti.size = len(inhalt); ti.mode = 0o755
        t.addfile(ti, io.BytesIO(inhalt))
    return puf.getvalue()


def test_llama_aelter_wird_ersetzt_und_geprueft(ordner, monkeypatch):
    alt = ordner / "llama" / "llama-b12473"; alt.mkdir(parents=True)
    (alt / "llama-server").write_text("alt"); (ordner / "llama" / "version.txt").write_text("b12473")
    neu = _archiv("b13104")
    monkeypatch.setitem(pruefung.LLAMA, "sha256", hashlib.sha256(neu).hexdigest())
    monkeypatch.setitem(pruefung.LLAMA, "bytes", len(neu))

    class R:
        content = neu

        def raise_for_status(self):
            pass
    monkeypatch.setattr(engine.requests, "get", lambda *a, **k: R())
    p = engine.programm_laden(lambda *_: None)
    assert p == ordner / "llama" / "llama-b13104" / "llama-server" and engine.installierte_fassung() == "b13104"
    assert not alt.exists()
    # jetzt aktuell: kein Download mehr
    monkeypatch.setattr(engine.requests, "get", lambda *a, **k: pytest.fail("schon aktuell"))
    assert engine.programm_laden(lambda *_: None) == p


def test_llama_falsche_pruefsumme(ordner, monkeypatch):
    class R:
        content = _archiv("b13104")

        def raise_for_status(self):
            pass
    monkeypatch.setattr(engine.requests, "get", lambda *a, **k: R())
    with pytest.raises(pruefung.PruefFehler):          # nichts installiert, nichts älteres da
        engine.programm_laden(lambda *_: None)
    assert not (ordner / "llama" / "llama-b13104").exists()
    # ältere Ausgabe da: bleibt, solange sie die Mindestfassung des Modells hat
    alt = ordner / "llama" / "llama-b12473"; alt.mkdir(parents=True); (alt / "llama-server").write_text("alt")
    (ordner / "llama" / "version.txt").write_text("b12473")
    assert engine.programm_laden(lambda *_: None) == alt / "llama-server"
    with pytest.raises(pruefung.PruefFehler):          # Qwen4 braucht b13104
        engine.programm_laden(lambda *_: None, mindest="b13104")


# ---------- Modell je Auftrag aus KAI ----------

