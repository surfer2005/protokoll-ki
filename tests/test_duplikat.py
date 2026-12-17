"""Doppelte Dokumente (Peter 17.12.): genau gleiche Datei per Prüfsumme, neu gescanntes Papier über das, was gelesen wird.
Nie automatisch löschen; „Duplikat löschen“ geht in den Papierkorb und ist rückgängig zu machen. Firmen erfunden."""
import shutil
from datetime import datetime
from pathlib import Path

from protokoll_ki import duplikat
from protokoll_ki.ablage_dienst import Ablage, neuer_eingang
from test_ablage import _pdf_mit_text

HEUTE = datetime(2026, 12, 17, 9, 0)
TEXT = "Bootswerft Seeblick GmbH\nRechnung Nr. R-2026-1234\nDatum 10.12.2026\nGesamtbetrag 2.380,00 €"


def _ablage(tmp_path, auto=True):
    e = tmp_path / "eingang"; e.mkdir()
    ein = neuer_eingang("Posteingang", str(e), auto=auto, kopie=False)
    a = Ablage(tmp_path / "zustand", uhr=lambda: HEUTE)
    a.z.set("eingaenge", [ein]); a.z.set("einstellung", {"ziel_basis": str(tmp_path / "ablage")})
    a.z.set("regeln", [{"id": "r1", "feld": "absender", "op": "enthaelt", "wert": "Seeblick", "ziel": "Werft/{Jahr}", "quelle": "Test"}])
    return a, e, ein


def test_gleich_gelesen():
    a = {"absender": "Bootswerft Seeblick GmbH", "datum": "10.12.2026", "nummer": "R-2026-1234", "betrag": "2.380,00 €"}
    assert duplikat.gleich_gelesen(a, {**a, "datum": "2026-12-10", "nummer": "R 2026 1234"})
    assert not duplikat.gleich_gelesen(a, {**a, "nummer": "R-2026-1301"})
    assert not duplikat.gleich_gelesen(a, {**a, "absender": "?"})
    ohne = {**a, "nummer": ""}
    assert duplikat.gleich_gelesen(ohne, {**ohne}) and not duplikat.gleich_gelesen(ohne, {**ohne, "betrag": "99,00 €"})
    assert not duplikat.gleich_gelesen({**ohne, "betrag": ""}, {**ohne, "betrag": ""})


def test_genau_gleiche_datei_wird_nicht_nochmal_abgelegt(tmp_path):
    a, e, ein = _ablage(tmp_path)
    pdf = e / "Scan_001.pdf"; _pdf_mit_text(pdf, TEXT)
    kopie = tmp_path / "kopie.pdf"; shutil.copy2(pdf, kopie)
    h = a.verarbeiten(ein, pdf)
    assert h["ziel"] and Path(h["ziel_pfad"]).is_file() and h["pruefsumme"]          # automatisch abgelegt
    zweit = e / "Scan_001 Kopie.pdf"; shutil.copy2(kopie, zweit)
    vs = a.verarbeiten(ein, zweit)
    assert vs["doppelt"]["art"] == "exakt" and "liegt schon unter" in vs["doppelt"]["text"]
    assert len(list((tmp_path / "ablage").rglob("*.pdf"))) == 1 and zweit.is_file()    # nichts doppelt abgelegt, nichts gelöscht
    assert a.alle_sicheren() == 0                                                      # „Alle sicheren“ fasst Duplikate nicht an
    korb = tmp_path / "korb"
    g = a.duplikat_loeschen(vs["id"], wer="Paula Probe", papierkorb=korb)
    assert not zweit.exists() and Path(g["ziel_pfad"]).parent == korb and a.z.vorschlaege() == []
    a.zurueck(g["id"])
    assert zweit.is_file()                                                             # rückgängig: wieder im Eingang


def test_alte_ablage_ohne_pruefsumme_wird_erkannt(tmp_path):
    a, e, ein = _ablage(tmp_path)
    pdf = e / "a.pdf"; _pdf_mit_text(pdf, TEXT); kopie = tmp_path / "k.pdf"; shutil.copy2(pdf, kopie)
    h = a.verarbeiten(ein, pdf)
    v = a.z.verlauf(); v[0].pop("pruefsumme"); a.z.set("verlauf", v)                    # Eintrag aus 0.1.2
    shutil.copy2(kopie, e / "b.pdf")
    assert a.verarbeiten(ein, e / "b.pdf")["doppelt"]["art"] == "exakt" and h


def test_neu_gescannt_vermutlich_doppelt_und_trotzdem_ablegen(tmp_path):
    a, e, ein = _ablage(tmp_path)
    _pdf_mit_text(e / "a.pdf", TEXT)
    a.verarbeiten(ein, e / "a.pdf")
    _pdf_mit_text(e / "b.pdf", TEXT + "\n ")                                            # anderer Scan: andere Bytes, gleicher Inhalt
    vs = a.verarbeiten(ein, e / "b.pdf")
    assert vs["doppelt"]["art"] == "vermutlich" and not vs.get("automatisch") and "Vermutlich doppelt" in vs["doppelt"]["text"]
    h, _r = a.ablegen(vs["id"], wer="Paula Probe")                                     # „Trotzdem ablegen“
    assert Path(h["ziel_pfad"]).name.endswith("(2).pdf")
    _pdf_mit_text(e / "c.pdf", TEXT.replace("R-2026-1234", "R-2026-1301"))
    assert not a.verarbeiten(ein, e / "c.pdf").get("doppelt")                         # andere Nummer → kein Duplikat


def test_cloud_platzhalter_wird_geholt(tmp_path):
    """iCloud-Platzhalter „.Rechnung.pdf.icloud“: die App stößt das Laden an (wie Hazel), einmal je 10 Minuten; die echte Datei kommt danach."""
    from protokoll_ki.ablage_dienst import cloud_platzhalter
    a, e, ein = _ablage(tmp_path)
    (e / ".Rechnung.pdf.icloud").write_bytes(b"bplist")
    (e / ".DS_Store").write_bytes(b"x")
    assert cloud_platzhalter(e / ".Rechnung.pdf.icloud") == e / "Rechnung.pdf" and cloud_platzhalter(e / ".DS_Store") is None
    geholt = []
    a.cloud_holen = lambda p: geholt.append(p) or True
    assert a.durchsehen(ein) == 0 and geholt == [e / "Rechnung.pdf"]
    a.durchsehen(ein)
    assert len(geholt) == 1                                                            # nicht dauernd neu anstoßen
    _pdf_mit_text(e / "Rechnung.pdf", TEXT)                                            # iCloud hat geladen
    assert cloud_platzhalter(e / ".Rechnung.pdf.icloud") is None
    assert a.verarbeiten(ein, e / "Rechnung.pdf")["ziel"]
