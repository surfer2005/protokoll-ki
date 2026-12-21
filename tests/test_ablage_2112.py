"""Prüfliste Peter 20./21.12. (Protokoll KI): verschieben wirkt, Standardordner, Modell-Start nicht wegräumen, gleiche Knöpfe."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from protokoll_ki import ablage as ab
from protokoll_ki.ablage_dienst import Ablage, neuer_eingang, standardordner
from tests.test_ablage import HEUTE, _pdf_mit_text


def _a(tmp_path, kopie):
    e = tmp_path / "00_Posteingang"; e.mkdir()
    ein = neuer_eingang("00_Posteingang", str(e), auto=True, kopie=kopie)
    a = Ablage(tmp_path / "z", uhr=lambda: HEUTE)
    a.z.set("eingaenge", [ein]); a.z.set("einstellung", {"ziel_basis": str(tmp_path / "Ablage")})
    return a, e, ein


def test_verschieben_leert_den_eingang(tmp_path):
    a, e, ein = _a(tmp_path, kopie=False)
    pdf = e / "R.pdf"; _pdf_mit_text(pdf, "Bootswerft Seeblick GmbH\nRechnung Nr. R-2026-1234\nDatum 10.12.2026\nGesamtbetrag 2.380,00 €")
    a.regel_dazu(ab.neue_regel("absender", "Seeblick", "Werft/{Jahr}"))
    h = a.verarbeiten(ein, pdf)
    assert h and Path(h["ziel_pfad"]).is_file() and not pdf.exists() and list(e.iterdir()) == []
    assert any(p["text"].startswith("Abgelegt:") for p in a.z.get("protokoll", []))


def test_frueher_als_kopie_abgelegt_dann_auf_verschieben(tmp_path):
    """Peter 20.12.: „das sind die Einstellungen (verschieben), wird aber nicht verschoben nach dem Einlesen“ — die Datei lag schon als
    Kopie abgelegt im Verlauf; nach dem Umstellen auf „verschieben“ blieb sie für immer im Eingang (stand in „gesehen“)."""
    a, e, ein = _a(tmp_path, kopie=True)
    pdf = e / "Besprechung.pdf"; _pdf_mit_text(pdf, "Bootswerft Seeblick GmbH\nRechnung Nr. R-2026-7\nDatum 16.12.2026")
    a.regel_dazu(ab.neue_regel("absender", "Seeblick", "Werft/{Jahr}"))
    h = a.verarbeiten(ein, pdf)
    assert pdf.exists() and h["kopie"]
    ein["kopie"] = False; a.z.set("eingaenge", [ein])
    assert a.durchsehen(ein) == 0
    assert not pdf.exists() and list(e.iterdir()) == []                 # Original raus aus dem Eingang …
    v = a.z.verlauf()[0]
    assert not v["kopie"] and Path(v["gesichert"]).is_file()            # … gesichert, Rückgängig geht
    assert any("war schon als Kopie abgelegt" in p["text"] for p in a.z.get("protokoll", []))
    a.zurueck(v["id"])
    assert pdf.exists() and not Path(v["ziel_pfad"]).exists()
    # zurückgeholt → bleibt liegen, auch bei „verschieben“
    assert a.durchsehen(ein) == 0 and pdf.exists()


def test_uebersprungene_bleibt_liegen(tmp_path):
    a, e, ein = _a(tmp_path, kopie=False)
    pdf = e / "x.pdf"; _pdf_mit_text(pdf, "irgendwas ohne Absender")
    vs = a.verarbeiten(ein, pdf)
    a.ueberspringen(vs["id"])
    assert a.durchsehen(ein) == 0 and pdf.exists()


def test_standardordner_beim_start(tmp_path):
    a, e, ein = _a(tmp_path, kopie=False)
    assert "Protokolle" in standardordner(ab.ART_ORDNER) and "Mails" in standardordner(ab.ART_ORDNER)
    assert "Rechnungen" in standardordner(ab.ART_ORDNER) and not any("{" in x for x in standardordner(ab.ART_ORDNER))
    neu = a.standardordner_anlegen()
    assert (tmp_path / "Ablage" / "Protokolle").is_dir() and (tmp_path / "Ablage" / "Werbung").is_dir() and "Protokolle" in neu
    assert a.standardordner_anlegen() == []                              # nur einmal
    # Ablageordner auf einem nicht eingebundenen Laufwerk → nichts anlegen
    a.z.set("einstellung", {"ziel_basis": "/Volumes/gibtsnicht/Ablage"})
    assert a.standardordner_anlegen() == []


def test_modell_start_wird_nicht_weggeraeumt():
    """„Modell nicht bereit ('NoneType' object has no attribute 'poll')“: der Leerlauf-Wecker des Hintergrunddienstes hielt das Modell
    an, während es gerade startete (zuletzt-Zeit erst NACH dem Start gesetzt). Jetzt: Start sichtbar über startet(), Abbruch sauber."""
    import threading
    from protokoll_ki.engine import Engine
    e = Engine.__new__(Engine)
    e._start_sperre = threading.Lock()
    assert e.startet() is False
    e._start_sperre.acquire()
    assert e.startet() is True
    e._start_sperre.release()
    quelle = Path(__file__).parents[1] / "protokoll_ki" / "dienst.py"
    t = quelle.read_text("utf-8")
    assert "not e.startet()" in t and "arbeitet" in t
    eng = (Path(__file__).parents[1] / "protokoll_ki" / "engine.py").read_text("utf-8")
    assert "if self.proc is not proc:" in eng


def test_gleiche_knoepfe_in_allen_tabellen():
    src = (Path(__file__).parents[1] / "protokoll_ki" / "seite_ablage.py").read_text("utf-8")
    assert "setCellWidget(i, 4, zelle)" not in src and 'QPushButton("Öffnen")' not in src and 'QPushButton("Löschen")' not in src
    assert src.count("zeilen_knoepfe(") >= 4


def test_gleichzeitig_schreiben_ohne_fehler(tmp_path):
    """Mac-Bau 21.12.: zwei Fäden schrieben stand.json gleichzeitig über DIESELBE Zwischendatei → FileNotFoundError."""
    import threading
    from protokoll_ki.ablage_dienst import Zustand
    z = Zustand(tmp_path)
    fehler = []

    def los(i):
        try:
            for k in range(200):
                z.set("stand", {"i": i, "k": k})
        except Exception as ex:  # noqa: BLE001
            fehler.append(ex)
    fs = [threading.Thread(target=los, args=(i,)) for i in range(6)]
    [f.start() for f in fs]; [f.join() for f in fs]
    assert fehler == [] and z.get("stand", {})["k"] == 199
