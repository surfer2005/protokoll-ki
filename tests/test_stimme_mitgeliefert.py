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
