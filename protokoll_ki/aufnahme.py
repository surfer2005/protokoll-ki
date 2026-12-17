"""Aufnahme für Protokolle: Mikrofon (Qt, auf jedem Mac) und zusätzlich der Ton des Macs (Teams, Zoom, Telefon am Mac) über
ScreenCaptureKit (macos.py, ab macOS 13; einmalig Freigabe „Bildschirm- und Systemaudioaufnahme“).

Pflicht vor „Mikrofon + Ton des Macs“: die Bestätigung „Alle Teilnehmer wurden informiert und sind einverstanden“ (§ 201 StGB) —
`Aufnahme.starten()` lehnt ohne sie ab (`ZUSTIMMUNG_FEHLT`).

Geschrieben wird laufend in WAV-Dateien (16 kHz, mono, 16 bit) im Ordner `aufnahmen/` — nicht in den Arbeitsspeicher, damit auch eine
lange Besprechung geht. Nach dem Ende werden Mikrofon und Mac-Ton zu EINER Datei gemischt. Nach der Abschrift wird der Ton gelöscht
(abschrift.py). Reine Teile (WAV schreiben, mischen, umrechnen) ohne Qt → testbar."""
import array
import os
import secrets
import time
import wave
from pathlib import Path

RATE = 16000
ZUSTIMMUNG_FEHLT = ("Bitte bestätigen: Alle Teilnehmer wurden informiert und sind einverstanden. Ohne Zustimmung aller ist eine "
                    "Aufnahme strafbar (§ 201 StGB).")
QUELLEN = {"mic": "Nur Mikrofon", "mac": "Mikrofon + Ton des Macs", "datei": "Tondatei", "text": "Notizen tippen"}


class AufnahmeFehler(Exception):
    pass


class WavSchreiber:
    """Schreibt 16-bit-Mono-Samples laufend in eine WAV-Datei."""

    def __init__(self, pfad: Path, rate: int = RATE):
        self.pfad = Path(pfad)
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        self.w = wave.open(str(self.pfad), "wb")
        self.w.setnchannels(1); self.w.setsampwidth(2); self.w.setframerate(rate)
        self.rate = rate
        self.frames = 0

    def schreiben(self, int16: bytes) -> None:
        if int16:
            self.w.writeframes(int16)
            self.frames += len(int16) // 2

    def schliessen(self) -> Path:
        try:
            self.w.close()
        except Exception:  # noqa: BLE001
            pass
        return self.pfad

    def sekunden(self) -> float:
        return self.frames / self.rate


def pcm_zu_int16_mono(roh: bytes, kanaele: int = 1, gleitkomma: bool = False) -> bytes:
    """Rohdaten (Int16 oder Float32, ein oder mehrere Kanäle) → Int16 mono."""
    if gleitkomma:
        f = array.array("f"); f.frombytes(roh[: len(roh) // 4 * 4])
        s = array.array("h", (int(max(-1.0, min(1.0, x)) * 32767) for x in f))
    else:
        s = array.array("h"); s.frombytes(roh[: len(roh) // 2 * 2])
    if kanaele > 1:
        s = array.array("h", (int(sum(s[i:i + kanaele]) / kanaele) for i in range(0, len(s) - kanaele + 1, kanaele)))
    return s.tobytes()


def umrechnen(int16: bytes, von: int, nach: int = RATE) -> bytes:
    """Abtastrate ändern (einfach: Mittelwert bzw. nächster Wert) — für Sprache und Whisper genau genug."""
    if von == nach or not int16:
        return int16
    s = array.array("h"); s.frombytes(int16)
    n = int(len(s) * nach / von)
    if von % nach == 0:
        k = von // nach
        return array.array("h", (int(sum(s[i * k:(i + 1) * k]) / k) for i in range(n))).tobytes()
    return array.array("h", (s[min(len(s) - 1, int(i * von / nach))] for i in range(n))).tobytes()


def mischen(a: Path, b: Path | None, ziel: Path) -> Path:
    """Zwei WAV-Dateien (gleiche Rate, mono, 16 bit) addieren — mit Begrenzung, damit nichts übersteuert. Fehlt b: a kopieren.
    Blockweise, damit lange Aufnahmen nicht in den Speicher müssen."""
    ziel = Path(ziel)
    with wave.open(str(a), "rb") as wa:
        rate = wa.getframerate()
        wb = wave.open(str(b), "rb") if b and Path(b).exists() else None
        try:
            with wave.open(str(ziel), "wb") as wz:
                wz.setnchannels(1); wz.setsampwidth(2); wz.setframerate(rate)
                block = rate * 5
                while True:
                    x = wa.readframes(block)
                    y = wb.readframes(block) if wb else b""
                    if not x and not y:
                        break
                    sa = array.array("h"); sa.frombytes(x)
                    sb = array.array("h"); sb.frombytes(y)
                    n = max(len(sa), len(sb))
                    sa.extend([0] * (n - len(sa))); sb.extend([0] * (n - len(sb)))
                    wz.writeframes(array.array("h", (max(-32768, min(32767, sa[i] + sb[i])) for i in range(n))).tobytes())
        finally:
            if wb:
                wb.close()
    return ziel


def dauer_text(sek: float) -> str:
    s = int(sek)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


class Aufnahme:
    """Steuert eine Aufnahme. `mikro_starten(schreiber)` / `mac_starten(schreiber)` kommen von außen (Qt bzw. ScreenCaptureKit) und
    geben je eine Stopp-Funktion zurück — so bleibt dieser Teil ohne Mac testbar."""

    def __init__(self, ordner: Path, mikro_starten, mac_starten=None, uhr=time.time):
        self.ordner = Path(ordner)
        self.mikro_starten, self.mac_starten = mikro_starten, mac_starten
        self.uhr = uhr
        self.laeuft = False
        self._stopps = []
        self._schreiber = []
        self.beginn = 0.0
        self.quelle = ""

    def starten(self, quelle: str, zugestimmt: bool) -> None:
        if self.laeuft:
            raise AufnahmeFehler("Es läuft schon eine Aufnahme.")
        if quelle == "mac" and not zugestimmt:
            raise AufnahmeFehler(ZUSTIMMUNG_FEHLT)
        if quelle not in ("mic", "mac"):
            raise AufnahmeFehler("Unbekannte Quelle.")
        if quelle == "mac" and self.mac_starten is None:
            raise AufnahmeFehler("Der Ton des Macs lässt sich hier nicht aufnehmen (nur auf dem Mac ab macOS 13).")
        kennung = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
        self.ordner.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.ordner, 0o700)
        except OSError:
            pass
        mic = WavSchreiber(self.ordner / f"{kennung}-mikro.wav")
        self._schreiber = [mic]
        self._stopps = [self.mikro_starten(mic)]
        if quelle == "mac":
            mac = WavSchreiber(self.ordner / f"{kennung}-mac.wav")
            self._schreiber.append(mac)
            try:
                self._stopps.append(self.mac_starten(mac))
            except Exception as ex:
                for s in self._stopps:
                    s()
                for w in self._schreiber:
                    w.schliessen(); w.pfad.unlink(missing_ok=True)
                raise AufnahmeFehler(f"Ton des Macs: {ex}") from ex
        self.quelle, self.beginn, self.laeuft = quelle, self.uhr(), True
        self.kennung = kennung

    def sekunden(self) -> float:
        return self.uhr() - self.beginn if self.laeuft else 0.0

    def beenden(self) -> tuple[Path, float]:
        """→ (gemischte WAV-Datei, Dauer in Sekunden). Die Einzeldateien werden gelöscht."""
        if not self.laeuft:
            raise AufnahmeFehler("Keine Aufnahme.")
        for s in self._stopps:
            try:
                s()
            except Exception:  # noqa: BLE001
                pass
        pfade = [w.schliessen() for w in self._schreiber]
        dauer = self.uhr() - self.beginn
        self.laeuft = False
        ziel = self.ordner / f"{self.kennung}.wav"
        mischen(pfade[0], pfade[1] if len(pfade) > 1 else None, ziel)
        for p in pfade:
            p.unlink(missing_ok=True)
        return ziel, dauer


def qt_mikrofon(eltern=None):
    """Startfunktion für das Mikrofon über Qt (QAudioSource) → schreibt in den WavSchreiber; gibt die Stopp-Funktion zurück."""
    def starten(schreiber: WavSchreiber):
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
        geraet = QMediaDevices.defaultAudioInput()
        if geraet.isNull():
            raise AufnahmeFehler("Kein Mikrofon gefunden.")
        fmt = QAudioFormat(); fmt.setSampleRate(RATE); fmt.setChannelCount(1); fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if not geraet.isFormatSupported(fmt):
            fmt = geraet.preferredFormat()
        gleit = fmt.sampleFormat() == QAudioFormat.SampleFormat.Float
        quelle = QAudioSource(geraet, fmt, eltern)
        io = quelle.start()

        def lesen():
            roh = io.readAll().data()
            schreiber.schreiben(umrechnen(pcm_zu_int16_mono(roh, fmt.channelCount(), gleit), fmt.sampleRate()))
        io.readyRead.connect(lesen)

        def stopp():
            try:
                lesen()
            except Exception:  # noqa: BLE001
                pass
            quelle.stop()
        return stopp
    return starten


def tondatei_wav(quelle: Path, ziel: Path) -> Path:
    """m4a/mp3/wav → WAV 16 kHz mono. Auf dem Mac mit afconvert (gehört zu macOS); WAV geht auch ohne."""
    import shutil
    import subprocess
    quelle = Path(quelle)
    if quelle.suffix.lower() == ".wav":
        with wave.open(str(quelle), "rb") as w:
            roh = w.readframes(w.getnframes())
            mono = pcm_zu_int16_mono(roh, w.getnchannels()) if w.getsampwidth() == 2 else None
            rate = w.getframerate()
        if mono is not None:
            s = WavSchreiber(ziel); s.schreiben(umrechnen(mono, rate)); s.schliessen()
            return Path(ziel)
    if not shutil.which("afconvert"):
        raise AufnahmeFehler("Diese Tondatei lässt sich nur auf dem Mac umwandeln (afconvert).")
    r = subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(quelle), str(ziel)], capture_output=True, timeout=600)
    if r.returncode != 0:
        raise AufnahmeFehler("Tondatei nicht lesbar: " + r.stderr.decode(errors="replace")[-200:])
    return Path(ziel)
