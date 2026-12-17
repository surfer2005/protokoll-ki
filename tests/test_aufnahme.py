"""Aufnahme: Pflicht-Bestätigung bei Mac-Ton (§ 201 StGB), WAV laufend schreiben, Mikrofon + Mac-Ton mischen, Abtastrate,
Ton nach der Abschrift löschen (bei Fehler bleibt er für einen neuen Versuch)."""
import array
import wave

import pytest

from protokoll_ki import abschrift
from protokoll_ki.aufnahme import Aufnahme, AufnahmeFehler, ZUSTIMMUNG_FEHLT, mischen, umrechnen, WavSchreiber


def _quelle(wert):
    def starten(schreiber):
        schreiber.schreiben(array.array("h", [wert] * 16000).tobytes())
        return lambda: None
    return starten


def test_mac_ton_nur_mit_zustimmung(tmp_path):
    a = Aufnahme(tmp_path, _quelle(1000), _quelle(2000))
    with pytest.raises(AufnahmeFehler) as f:
        a.starten("mac", zugestimmt=False)
    assert str(f.value) == ZUSTIMMUNG_FEHLT and not a.laeuft and list(tmp_path.iterdir()) == []
    a.starten("mac", zugestimmt=True)
    wav, _dauer = a.beenden()
    with wave.open(str(wav)) as w:
        s = array.array("h"); s.frombytes(w.readframes(w.getnframes()))
    assert w.getframerate() == 16000 and len(s) == 16000 and s[0] == 3000          # beide Quellen gemischt
    assert [p.name for p in tmp_path.iterdir()] == [wav.name]                       # Einzeldateien weg
    b = Aufnahme(tmp_path, _quelle(1), None)
    with pytest.raises(AufnahmeFehler, match="nur auf dem Mac"):
        b.starten("mac", True)
    b.starten("mic", False); b.beenden()


def test_mischen_begrenzt_und_umrechnen(tmp_path):
    for n, w in (("a", 30000), ("b", 30000)):
        s = WavSchreiber(tmp_path / f"{n}.wav"); s.schreiben(array.array("h", [w] * 10).tobytes()); s.schliessen()
    z = mischen(tmp_path / "a.wav", tmp_path / "b.wav", tmp_path / "z.wav")
    with wave.open(str(z)) as w:
        s = array.array("h"); s.frombytes(w.readframes(10))
    assert set(s) == {32767}
    assert len(umrechnen(array.array("h", [5] * 48000).tobytes(), 48000)) == 16000 * 2


def test_ton_nach_abschrift_geloescht(tmp_path):
    wav = tmp_path / "x.wav"; wav.write_bytes(b"RIFF")
    assert abschrift.abschreiben(wav, lambda p, s, f: "Text") == "Text" and not wav.exists()
    wav.write_bytes(b"RIFF")

    def kaputt(p, s, f):
        raise RuntimeError("Whisper fehlt")
    with pytest.raises(RuntimeError):
        abschrift.abschreiben(wav, kaputt)
    assert wav.exists() and abschrift.offene(tmp_path) == [wav]
    assert abschrift.reste_aufraeumen(tmp_path, jetzt=wav.stat().st_mtime + 8 * 86400) == 1 and not wav.exists()
