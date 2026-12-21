"""Ablage über ALLE Wege (Peter 21.12.: „das ganze System sauber prüfen, mit allen Möglichkeiten“ — Punkte 8, 10, 11 der Liste vom 20.12.).

Echte Dateien in echten Ordnern: Quellen (Posteingang, iCloud-Ordner mit Leerzeichen, weiterer Eingangsordner, Ablagefläche), je
Einstellung (Kopie | verschieben, sofort | nachts, Testbetrieb | automatisch), Dateiarten (PDF, Bild, Office, Mail mit Anhang), ohne
Modell und mit KI-Attrappe. Geprüft wird jedes Mal: Ziel, Eingang, Verlauf, PROTOKOLL, nicht doppelt.
"""
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from protokoll_ki import ablage as ab
from protokoll_ki.ablage_dienst import Ablage, Beobachter, neuer_eingang
from tests.test_ablage import _pdf_mit_text

TAG = datetime(2026, 12, 21, 14, 0)
NACHT = datetime(2026, 12, 21, 23, 0)
TEXT = "Bootswerft Seeblick GmbH\nRechnung Nr. R-2026-1234\nDatum 10.12.2026\nGesamtbetrag 2.380,00 €"


class KI:
    """Attrappe des Modells: erkennt jede Datei sicher (95 %) als Rechnung, Mails als Mail."""

    def __init__(self, warten=0.0):
        self.warten = warten
        self.fragen = 0

    def bereit(self):
        return True

    def json_fragen(self, s, t, max_tokens=300):
        self.fragen += 1
        if self.warten:
            time.sleep(self.warten)
        import re
        art = "Mail" if "E-Mail" in t else "Rechnung"
        nr = (re.search(r"R-2026-\d+", t) or [""])[0]
        return json.dumps({"art": art, "absender": "Bootswerft Seeblick GmbH", "datum": "10.12.2026", "nummer": nr,
                           "betrag": "2.380,00", "sicher": 95, "wie": "KI-Attrappe", "ziel": ""})


def _ocr(_png):
    return TEXT.replace("1234", "9999")                  # Bilder: eigene Rechnungsnummer (sonst „vermutlich doppelt“ zum PDF)


QUELLEN = {
    "posteingang": lambda t: t / "Documents" / "00_Posteingang",
    "icloud": lambda t: t / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "KI_Scan",
    "weiterer": lambda t: t / "Netz" / "Scan Büro",
}


def _datei(art: str, ordner: Path, nr: int = 1) -> Path:
    if art == "pdf":
        p = ordner / f"Scan {nr}.pdf"; _pdf_mit_text(p, TEXT.replace("1234", str(1233 + nr)))
    elif art == "bild":
        from PIL import Image
        p = ordner / f"Foto {nr}.jpg"; Image.new("RGB", (60, 40), "white").save(p)
    elif art == "office":
        import docx
        p = ordner / f"Brief {nr}.docx"; d = docx.Document()
        for z in TEXT.replace("1234", str(1233 + nr)).splitlines():
            d.add_paragraph(z)
        d.save(p)
    else:
        from tests.test_mailablage import _eml
        p = _eml(ordner / f"Mail {nr}.eml")
    return p


def _aufbau(tmp_path, quelle="posteingang", kopie=True, auto=True, wann="sofort", ki=None, uhr=TAG):
    e = QUELLEN[quelle](tmp_path); e.mkdir(parents=True)
    ein = neuer_eingang(e.name, str(e), auto=auto, kopie=kopie, wann=wann)
    jetzt = {"t": uhr}
    a = Ablage(tmp_path / "zustand", modell_holen=(lambda: ki) if ki else None, ocr=_ocr, uhr=lambda: jetzt["t"])
    a.z.set("eingaenge", [ein]); a.z.set("einstellung", {"ziel_basis": str(tmp_path / "Ablage")})
    return a, e, ein, jetzt


def _prot(a):
    return [p["text"] for p in a.z.get("protokoll", [])]


def _abgelegt(tmp_path):
    # macOS legt im Zielordner .DS_Store an (Finder-Kommentar) — das ist keine abgelegte Datei
    return sorted(p for p in (tmp_path / "Ablage").rglob("*") if p.is_file() and not p.name.startswith(".")) if (tmp_path / "Ablage").exists() else []


# ---------- die Matrix: Quelle × Kopie/verschieben × Testbetrieb/automatisch × ohne/mit KI × Dateiart ----------
@pytest.mark.parametrize("quelle", list(QUELLEN))
@pytest.mark.parametrize("kopie", [True, False], ids=["kopie", "verschieben"])
@pytest.mark.parametrize("auto", [True, False], ids=["automatisch", "testbetrieb"])
@pytest.mark.parametrize("mit_ki", [True, False], ids=["ki", "ohne-modell"])
@pytest.mark.parametrize("art", ["pdf", "bild", "office", "mail"])
def test_alle_wege(tmp_path, quelle, kopie, auto, mit_ki, art):
    a, e, ein, _ = _aufbau(tmp_path, quelle, kopie, auto, ki=KI() if mit_ki else None)
    p = _datei(art, e)
    assert a.durchsehen(ein) == 1
    prot = _prot(a)
    if art == "mail":
        assert any(t.startswith(f"Mail {p.name}: PDF der Mail + 1 Anhang") for t in prot), prot
        assert p.exists() == kopie                                         # Mail selbst: Kopie bleibt, verschieben → „originale“
        if not kopie:
            assert any(x.name.endswith(p.name) for x in (a.z.o / "originale").iterdir())
        # die zwei Teile (Mail-PDF + Anhang) sind abgelegt oder warten — nie verloren, nie im Eingang
        assert len(_abgelegt(tmp_path)) + len(a.z.vorschlaege()) == 2
        assert sorted(x.name for x in e.iterdir()) == ([p.name] if kopie else [])
    else:
        sofort = auto and mit_ki                                           # nur sicher (KI 95 %) + automatisch legt selbst ab
        if sofort:
            assert len(_abgelegt(tmp_path)) == 1 and len(a.z.verlauf()) == 1 and a.z.vorschlaege() == []
            assert any(t.startswith("Abgelegt:") for t in prot), prot
            h = a.z.verlauf()[0]
        else:
            assert _abgelegt(tmp_path) == [] and len(a.z.vorschlaege()) == 1 and p.exists()
            assert any(t.startswith(f"Zu prüfen: {p.name}") for t in prot), prot
            h, _ = a.ablegen(a.z.vorschlaege()[0]["id"], ziel="Belege/Test", wer="Paula Probe")
            assert len(_abgelegt(tmp_path)) == 1 and a.z.vorschlaege() == []
        assert Path(h["ziel_pfad"]).is_file() and h["ein"] == e.name and h["quelle"] == str(p)
        assert Path(h["ziel_pfad"]).suffix == (".docx" if art == "office" else ".pdf")      # Bild → PDF
        assert p.exists() == kopie                                         # Kopie: bleibt · verschieben: Eingang leer
        if not kopie:
            assert list(e.iterdir()) == []
    # nicht doppelt: noch einmal durchsehen und App-Neustart (neue Ablage auf denselben Zustand) → nichts Neues
    vorher = (len(a.z.verlauf()), len(a.z.vorschlaege()), len(_abgelegt(tmp_path)))
    assert a.durchsehen(ein) == 0
    neu = Ablage(a.z.o, modell_holen=a.modell_holen, ocr=_ocr, uhr=a.uhr)
    assert neu.durchsehen(ein) == 0
    assert (len(a.z.verlauf()), len(a.z.vorschlaege()), len(_abgelegt(tmp_path))) == vorher


# ---------- nur nachts ----------
@pytest.mark.parametrize("kopie", [True, False], ids=["kopie", "verschieben"])
def test_nur_nachts(tmp_path, kopie):
    a, e, ein, jetzt = _aufbau(tmp_path, "weiterer", kopie, auto=True, wann="nachts", ki=KI())
    p = _datei("pdf", e)
    assert a.durchsehen(ein) == 0 and p.exists() and _abgelegt(tmp_path) == []      # tagsüber: liegen lassen
    jetzt["t"] = NACHT
    assert a.durchsehen(ein) == 1 and len(_abgelegt(tmp_path)) == 1 and p.exists() == kopie
    assert any(t.startswith("Abgelegt:") for t in _prot(a))


# ---------- mehrere Dateien auf einmal ----------
def test_viele_dateien_in_einem_eingang(tmp_path):
    a, e, ein, _ = _aufbau(tmp_path, "posteingang", kopie=False, auto=True, ki=KI())
    for i in range(1, 9):
        _datei("pdf", e, i)
    assert a.durchsehen(ein) == 8 and list(e.iterdir()) == [] and len(_abgelegt(tmp_path)) == 8 and len(a.z.verlauf()) == 8
    assert sum(t.startswith("Abgelegt:") for t in _prot(a)) == 8


# ---------- iCloud: Platzhalter, der erst später echt wird (Punkt 8) ----------
def test_icloud_platzhalter_wird_spaeter_echt(tmp_path):
    a, e, ein, _ = _aufbau(tmp_path, "icloud", kopie=False, auto=True, ki=KI())
    geholt = []
    a.cloud_holen = lambda echt: geholt.append(echt) or True
    (e / ".Scan 1.pdf.icloud").write_bytes(b"bplist")
    assert a.durchsehen(ein) == 0 and geholt == [e / "Scan 1.pdf"]
    assert any("Aus der Cloud geholt: Scan 1.pdf" in t for t in _prot(a))
    (e / ".Scan 1.pdf.icloud").unlink(); _datei("pdf", e)                 # iCloud hat geladen
    assert a.durchsehen(ein) == 1 and list(e.iterdir()) == [] and any(t.startswith("Abgelegt:") for t in _prot(a))


def test_icloud_laden_geht_nicht_steht_im_protokoll(tmp_path):
    """Punkt 8 (KI_Scan leer, nichts im Protokoll): lag eine Datei nur in der Cloud und ging das Laden nicht (oder fehlt das Laden ganz),
    stand NICHTS im Protokoll — die Datei wartete still. Jetzt steht es einmal da."""
    a, e, ein, _ = _aufbau(tmp_path, "icloud", kopie=False, auto=True, ki=KI())
    a.cloud_holen = lambda echt: False
    (e / ".Scan 1.pdf.icloud").write_bytes(b"bplist")
    a.durchsehen(ein); a.durchsehen(ein)
    t = [x for x in _prot(a) if "Scan 1.pdf" in x]
    assert len(t) == 1 and "nur in der Cloud" in t[0], _prot(a)


def test_eingang_nicht_erreichbar_steht_im_protokoll(tmp_path):
    """Ordner fehlt (iCloud abgemeldet, Netzlaufwerk weg) → einmal im Protokoll, nicht still."""
    a, e, ein, _ = _aufbau(tmp_path, "icloud")
    e.rmdir()
    assert a.durchsehen(ein) == 0 and a.durchsehen(ein) == 0
    t = [x for x in _prot(a) if "nicht erreichbar" in x]
    assert len(t) == 1 and e.name in t[0], _prot(a)
    e.mkdir()
    a.durchsehen(ein)
    assert any("wieder erreichbar" in x for x in _prot(a))


# ---------- gleichzeitig: Beobachter, Nachholen und Ablagefläche auf dieselben Dateien ----------
def test_gleichzeitig_dieselbe_datei_nur_einmal(tmp_path):
    """Punkt 10: Beim Start laufen Beobachter (Ereignis „neue Datei“) und Nachholen (Durchsehen) gleichzeitig. Beide lasen dieselbe Datei
    — die zweite Verarbeitung fand die Datei weg (verschieben) bzw. legte einen „Doppelt“-Vorschlag an (Kopie)."""
    for kopie in (True, False):
        t = tmp_path / ("k" if kopie else "v")
        a, e, ein, _ = _aufbau(t, "posteingang", kopie=kopie, auto=True, ki=KI(warten=0.3))
        p = _datei("pdf", e)
        fehler, erg = [], []

        def los():
            try:
                erg.append(a.verarbeiten(ein, p))
            except Exception as ex:  # noqa: BLE001
                fehler.append(ex)
        fs = [threading.Thread(target=los) for _ in range(3)] + [threading.Thread(target=lambda: erg.append(a.durchsehen(ein)))]
        [f.start() for f in fs]; [f.join() for f in fs]
        assert fehler == [], fehler
        assert len(a.z.verlauf()) == 1 and a.z.vorschlaege() == [] and len(_abgelegt(t)) == 1, (kopie, a.z.vorschlaege(), _prot(a))
        assert not any("Doppelt" in x or "konnte" in x for x in _prot(a)), _prot(a)


def test_zwei_prozesse_protokoll_geht_nicht_verloren(tmp_path):
    """Punkt 8/10: Fenster und Hintergrunddienst schreiben dasselbe protokoll.json (lesen → Zeile davor → schreiben) ohne Sperre —
    gleichzeitig ging dabei die Zeile des anderen verloren. Zwei Ablage-Objekte = zwei Prozesse (eigene Dateisperren)."""
    o = tmp_path / "zustand"
    a1, a2 = Ablage(o), Ablage(o)

    def los(a, n):
        for i in range(60):
            a.melden(f"{n} {i}")
    fs = [threading.Thread(target=los, args=(a1, "eins")), threading.Thread(target=los, args=(a2, "zwei"))]
    [f.start() for f in fs]; [f.join() for f in fs]
    assert len(a1.z.get("protokoll", [])) == 120


def test_zwei_prozesse_verlauf_und_vorschlaege_gehen_nicht_verloren(tmp_path):
    """Fenster legt ab (Vorschlag → Verlauf), der Dienst nimmt gleichzeitig neue Dateien auf — nichts darf verschwinden."""
    a1, e, ein, _ = _aufbau(tmp_path, "posteingang", kopie=False, auto=False)
    a2 = Ablage(a1.z.o, ocr=_ocr, uhr=a1.uhr)
    for i in range(1, 7):
        _datei("pdf", e, i)
    a1.durchsehen(ein)
    ids = [v["id"] for v in a1.z.vorschlaege()]
    for i in range(7, 13):
        _datei("pdf", e, i)
    fs = [threading.Thread(target=lambda: [a1.ablegen(x, ziel="Belege") for x in ids]), threading.Thread(target=lambda: a2.durchsehen(ein))]
    [f.start() for f in fs]; [f.join() for f in fs]
    assert len(a1.z.verlauf()) == 6 and len(a1.z.vorschlaege()) == 6 and len(_abgelegt(tmp_path)) == 6


def test_beobachter_meldet_und_nachholen_gleichzeitig(tmp_path):
    """Der echte Beobachter (watchdog) plus Nachholen beim Start, Dateien kommen während des Laufs dazu."""
    a, e, ein, _ = _aufbau(tmp_path, "posteingang", kopie=False, auto=True, ki=KI(warten=0.05))
    for i in range(1, 4):
        _datei("pdf", e, i)
    b = Beobachter(a)
    import protokoll_ki.ablage_dienst as ad
    alt, ad.RUHE_S = ad.RUHE_S, 0.3
    try:
        b.starten()
        for i in range(4, 7):
            _datei("pdf", e, i); b.melden_datei(ein, e / f"Scan {i}.pdf")
        ende = time.time() + 20
        while time.time() < ende and (list(e.iterdir()) or len(a.z.verlauf()) < 6):
            time.sleep(0.2)
    finally:
        b.stoppen(); ad.RUHE_S = alt
    assert list(e.iterdir()) == [] and len(a.z.verlauf()) == 6 and len(_abgelegt(tmp_path)) == 6, _prot(a)
    assert not any("Doppelt" in x for x in _prot(a)), _prot(a)


# ---------- Neustart mitten drin ----------
def test_neustart_waehrend_des_lesens(tmp_path):
    """Die App wird beendet, während eine Datei gelesen wird (Modell bricht ab) → beim nächsten Start wird sie wieder gelesen, nicht
    vergessen; der alte „liest gerade“-Stand hängt nicht."""
    a, e, ein, _ = _aufbau(tmp_path, "posteingang", kopie=False, auto=True)

    class Abbruch(Exception):
        pass

    def stirbt():
        raise Abbruch("App beendet")
    a.modell_holen = stirbt
    import protokoll_ki.ablage_dienst as ad
    alt = ad.erkennen
    ad.erkennen = lambda *x, **k: (_ for _ in ()).throw(KeyboardInterrupt())
    p = _datei("pdf", e)
    try:
        with pytest.raises(KeyboardInterrupt):
            a.verarbeiten(ein, p)
    finally:
        ad.erkennen = alt
    neu = Ablage(a.z.o, modell_holen=lambda: KI(), ocr=_ocr, uhr=a.uhr)
    assert neu.durchsehen(ein) == 1 and not p.exists() and len(_abgelegt(tmp_path)) == 1
    assert not neu.z.get("arbeitet", {}).get("datei")


# ---------- Ablagefläche (Seitenleiste „Hierher ziehen“) ----------
def _warten(app, bed, s=15):
    ende = time.time() + s
    while time.time() < ende:
        app.processEvents()
        if bed():
            return True
        time.sleep(0.05)
    return False


@pytest.mark.parametrize("erster_kopie", [True, False], ids=["erster-eingang-kopie", "erster-eingang-verschieben"])
def test_ablageflaeche_mehrere_dateien_und_mail(tmp_path, erster_kopie):
    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtWidgets import QApplication
    from protokoll_ki.seite_ablage import AblageSeite
    app = QApplication.instance() or QApplication([])
    a, e, ein, _ = _aufbau(tmp_path, "posteingang", kopie=erster_kopie, auto=True, ki=KI())
    s = AblageSeite(a)
    finder = tmp_path / "Schreibtisch"; finder.mkdir()
    dateien = [_datei("pdf", finder, 1), _datei("office", finder, 2), _datei("bild", finder, 3), _datei("mail", finder, 4)]
    m = QMimeData(); m.setUrls([QUrl.fromLocalFile(str(p)) for p in dateien])
    assert s.hineinziehen(m) == 4
    assert _warten(app, lambda: len(a.z.verlauf()) + len(a.z.vorschlaege()) >= 5), _prot(a)    # 3 Dateien + Mail-PDF + Anhang
    assert all(p.exists() for p in dateien)                                    # Originale vom Schreibtisch bleiben (Kopie)
    assert list(e.iterdir()) == []                                             # nichts landet im Eingang
    assert len(_abgelegt(tmp_path)) == 5
    prot = _prot(a)
    assert any(t.startswith("4 Datei(en) hineingezogen") for t in prot) and sum(t.startswith("Abgelegt:") for t in prot) == 5, prot
    # gleiche Dateien noch einmal hineingezogen → als „Doppelt“ zu prüfen, nicht noch einmal abgelegt
    m2 = QMimeData(); m2.setUrls([QUrl.fromLocalFile(str(dateien[0]))])
    s.hineinziehen(m2)
    assert _warten(app, lambda: len(a.z.vorschlaege()) == 1)
    assert a.z.vorschlaege()[0].get("doppelt") and len(_abgelegt(tmp_path)) == 5
    # was hineingezogen wurde, liegt nicht für immer im Zwischenordner
    rest = [p for p in (a.z.o / "mailimport").rglob("*") if p.is_file()]
    assert len(rest) <= 1, rest                                               # nur der wartende Doppelt-Vorschlag


def test_ablageflaeche_im_testbetrieb_vorschlag_wird_verschoben(tmp_path):
    """Ablagefläche + erster Eingang im Testbetrieb mit „Kopie“: beim Ablegen des Vorschlags blieb die Kopie im Zwischenordner liegen
    (der Vorschlag nahm „Kopie“ vom ersten Eingang) — Hineingezogenes gehört der App, es wird immer verschoben."""
    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtWidgets import QApplication
    from protokoll_ki.seite_ablage import AblageSeite
    app = QApplication.instance() or QApplication([])
    a, e, ein, _ = _aufbau(tmp_path, "posteingang", kopie=True, auto=False)
    s = AblageSeite(a)
    q = _datei("pdf", tmp_path)
    m = QMimeData(); m.setUrls([QUrl.fromLocalFile(str(q))])
    s.hineinziehen(m)
    assert _warten(app, lambda: len(a.z.vorschlaege()) == 1)
    a.ablegen(a.z.vorschlaege()[0]["id"], ziel="Belege")
    assert len(_abgelegt(tmp_path)) == 1 and q.exists()
    assert [p for p in (a.z.o / "mailimport").rglob("*") if p.is_file()] == []


# ---------- wer beobachtet: Fenster oder Hintergrunddienst ----------
def test_dienst_laeuft_nur_wenn_er_die_sperre_haelt(tmp_path):
    """Punkt 10: Stand „Ablage im Hintergrund“ an, lief der Dienst aber nicht (abgestürzt, alte App), beobachtete NIEMAND die Eingänge —
    das Fenster gab ab, sobald nur die Datei für launchd da war. Jetzt zählt, ob der Dienst seine Sperre hält."""
    import fcntl
    import subprocess
    import sys
    from protokoll_ki import autostart
    assert autostart.dienst_laeuft(tmp_path) is False
    f = open(tmp_path / "dienst.lock", "a+"); fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        code = f"import pathlib; from protokoll_ki import autostart; print(autostart.dienst_laeuft(pathlib.Path({str(tmp_path)!r})))"
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=str(Path(__file__).resolve().parents[1]))
        assert r.stdout.strip() == "True", r.stderr
    finally:
        f.close()
    assert autostart.dienst_laeuft(tmp_path) is False
