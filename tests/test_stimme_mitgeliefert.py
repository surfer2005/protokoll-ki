"""Feste Stimme liegt der App bei (0.1.7, Peter 19.12.): kein Stimmentwurf mehr nötig, überall dieselbe Stimme."""
import importlib


def test_mitgelieferte_stimme_wird_uebernommen(tmp_path, monkeypatch):
    monkeypatch.setenv("PROTOKOLL_KI_ORDNER", str(tmp_path))
    from protokoll_ki import einstellungen, sprecher_qwen, sprecher_wahl
    importlib.reload(einstellungen); importlib.reload(sprecher_qwen); importlib.reload(sprecher_wahl)
    assert sprecher_qwen.mitgeliefert("maennlich") is not None
    ziel = sprecher_qwen.STIMMEN / f"eingebaut-maennlich-{sprecher_qwen.STAND}.wav"
    assert not ziel.exists()
    assert sprecher_wahl._referenz_da() is True
    assert ziel.exists() and ziel.read_bytes()[:4] == b"RIFF"
    # damit braucht die feste Stimme den Stimmentwurf nicht mehr
    assert "qwen-entwurf" not in sprecher_wahl.braucht()


def test_mitgelieferte_stimme_ersetzt_selbst_erzeugte(tmp_path, monkeypatch):
    """Eine vorher auf dem Mac selbst erzeugte (andere) Männerstimme wird durch die mitgelieferte ersetzt — überall dieselbe."""
    monkeypatch.setenv("PROTOKOLL_KI_ORDNER", str(tmp_path))
    from protokoll_ki import einstellungen, sprecher_qwen
    importlib.reload(einstellungen); importlib.reload(sprecher_qwen)
    ziel = sprecher_qwen.STIMMEN / f"eingebaut-maennlich-{sprecher_qwen.STAND}.wav"
    ziel.parent.mkdir(parents=True); ziel.write_bytes(b"RIFF-eigene-stimme")
    assert sprecher_qwen.mitgeliefert_uebernehmen("maennlich")
    assert ziel.read_bytes() == sprecher_qwen.mitgeliefert("maennlich").read_bytes()


def test_entfernen_nur_gesperrt_was_gebraucht_wird(monkeypatch):
    """Vorher war jedes Qwen-Modell „Vorlesen“ und nichts entfernbar (Peter 19.12.)."""
    from protokoll_ki import app as appmod, sprecher_wahl
    monkeypatch.setattr(sprecher_wahl, "braucht", lambda: ["qwen-klon"])
    f = type("F", (), {"cfg": {"modell": "x"}})()
    wer = lambda mid: appmod.Fenster.benutzt_von(f, mid)
    assert wer("qwen-klon") == ["Vorlesen"]
    assert wer("qwen-entwurf") == [] and wer("qwen-schnell") == [] and wer("whisper") == []
