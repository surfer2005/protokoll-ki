"""Korrigieren (0.1.14): Versuche und die hineingezogenen Protokolle — alles auf diesem Mac, im App-Ordner unter korrigieren/<versuch>/
(versuch.json, vorschrift.*/schema.* als Dateien, durchgaenge/<durchgang>/protokolle/<nr>/protokoll.pdf + ergebnis.json). Nichts geht ins Netz.

Ablauf: Lehrkraft erstellt die VERSUCHSVORSCHRIFT; dazu gibt es ein PROTOKOLLSCHEMA, an das sich die Schüler halten; nach
diesem Schema wird das Protokoll geschrieben → einlesen, auswerten, Punkte. Ein Versuch = Vorschrift + Protokollschema + Erwartungshorizont;
daran hängen DURCHGÄNGE (Klasse, Datum) mit den Schülerprotokollen. Neue Klasse/neues Jahr: „Kopieren für neue Klasse“ übernimmt Vorschrift,
Schema und Erwartungshorizont in eine neue Fassung (Sollwerte „prüfen“, bis bestätigt); der alte Versuch und seine Durchgänge bleiben.

Erwartungshorizont (Format „protokoll-ki-versuch-1“, als Datei ex- und importierbar):
  name, durchgefuehrt, vorschrift (Kurzfassung, geht ans Modell), sollwerte [{name, wert, hinweis}],
  pruefpunkte [{nr, text}] — dort werden FEHLER GEZÄHLT (✓ passt · – fehlerhaft · ✗ fehlt),
  punkteschema [{text, art, punkte, …}] — daraus rechnet Python den Punktevorschlag (korrektur_rechnen.zeile_punkte),
  rechnung {art: kalibriergerade|keine, proben [{name, vf}], sollwert, einheit}."""
import json
import re
import shutil
import time
import uuid
from pathlib import Path

FORMAT = "protokoll-ki-versuch-1"
STAENDE = ("ok", "mitte", "fehlt")
ZEICHEN = {"ok": "✓", "mitte": "–", "fehlt": "✗", "": "?"}
NAECHST = {"ok": "mitte", "mitte": "fehlt", "fehlt": "ok", "": "ok"}
STUFEN_PROZENT = [[3, 4], [4.5, 3.5], [6, 3], [7.5, 2.5], [9, 2], [10.5, 1.5], [12, 1]]
ARTEN = {"kal_sollbereich": "Extinktion beim höchsten Kalibrierwert im Sollbereich",
         "kal_doppel": "Ähnlichkeit der Kalibrier-Doppelwerte", "r2": "Bestimmtheitsmaß R²",
         "soll_abw": "Abweichung vom Sollwert (je Probe und Messung)", "doppel_abw": "Abweichung der Doppelwerte vom Mittelwert",
         "abw_mw_richtig": "%-Abweichung vom Mittelwert richtig gerechnet", "abw_soll_richtig": "%-Abweichung vom Sollwert richtig gerechnet",
         "proben_vergleich": "Übereinstimmung der Proben", "pruefpunkt": "nach einem Prüfpunkt (✓ voll, – halb)",
         "manuell": "entscheidet die Lehrkraft"}


class KorrekturFehler(Exception):
    pass


def leer_versuch(name: str = "Neuer Versuch") -> dict:
    return {"format": FORMAT, "name": name, "fassung": "", "kurs": "", "durchgefuehrt": "", "vorschrift": "", "schema": "",
            "kopiert_von": "", "horizont_bestaetigt": False, "durchgaenge": [], "hinweise": "Abweichende Rechenwege notieren, nicht "
            "selbst bewerten.", "sollwerte": [], "pruefpunkte": [], "punkteschema": [],
            "rechnung": {"art": "kalibriergerade", "proben": [], "sollwert": None, "einheit": "µg/ml"}}


def beispiel_versuch() -> dict:
    """Neutraler Beispielversuch (selbst ausgedacht, keine echten Daten) — für den ersten Start und die Prüfungen."""
    v = leer_versuch("Beispiel · Kalibriergerade Farbstoff")
    v.update(fassung="Beispiel", kurs="Beispielkurs", horizont_bestaetigt=True, schema=(
        "1 Kopf (Name, Datum, Titel) · 2 Aufgabe · 3 Lösungen und Verdünnungen · 4 Durchführung · 5 Messwerte (Tabelle) · "
        "6 Auswertung (Grafik, Gleichung, Rechnung, Tabelle der Proben) · 7 Diskussion (Methode, Ergebnisse, Fehler)"), vorschrift=(
        "Aufgabe: Kalibriergerade mit einem Farbstoff-Standard (0, 20, 40, 60, 80 mg/l), dann die Konzentration von Probe A und Probe B "
        "bestimmen. Probe A 1:2 verdünnt (VF 2), Probe B 1:4 verdünnt (VF 4). Doppelbestimmung. Messung bei 500 nm. Auswertung: "
        "Kalibriergerade mit Gleichung und R², c = (E − b)/m vorrechnen, Konzentration = c × VF, Mittelwert, %-Abweichung vom Mittelwert, "
        "Vergleich der Proben, Diskussion."))
    v["sollwerte"] = [{"name": "Verdünnungsfaktor Probe A", "wert": "2", "hinweis": ""},
                      {"name": "Verdünnungsfaktor Probe B", "wert": "4", "hinweis": ""},
                      {"name": "Sollwert der Stammlösung", "wert": "100 mg/l", "hinweis": ""},
                      {"name": "Extinktion bei 80 mg/l (Sollbereich)", "wert": "", "hinweis": "hängt vom Fotometer ab"}]
    v["pruefpunkte"] = [{"nr": i + 1, "text": t} for i, t in enumerate([
        "Name, Datum, Titel", "Seitenzahlen", "Aufgabe genannt", "Herstellung der Standardreihe (Pipettierschema)",
        "Verdünnung Probe A (VF 2)", "Verdünnung Probe B (VF 4)", "Messung bei 500 nm", "Tabelle der Kalibrierung vollständig",
        "Grafik mit Achsen, Trendlinie, Gleichung und R²", "Geradengleichung allgemein, nach c aufgelöst, vorgerechnet",
        "Konzentration = c × VF", "Mittelwert und %-Abweichung vom Mittelwert", "Vergleich Probe A ↔ Probe B",
        "Diskussion Methode", "Diskussion Ergebnisse", "Diskussion Fehler"])]
    v["punkteschema"] = [
        {"text": "Extinktion bei 80 mg/l im Sollbereich (2 × 0,5 P)", "art": "kal_sollbereich", "punkte": 1, "je": 0.5, "von": None, "bis": None},
        {"text": "Kalibrier-Doppelwerte: Abweichung ≤ 0,006 → 1 P, ≤ 0,007 → 0,5 P", "art": "kal_doppel", "punkte": 5,
         "grenzen": [[0.006, 1], [0.007, 0.5]]},
        {"text": "R² ≥ 0,999 → 10 P … ≥ 0,990 → 1 P", "art": "r2", "punkte": 10,
         "stufen": [[round(0.999 - i / 1000, 3), 10 - i] for i in range(10)]},
        {"text": "Geradengleichung (Prüfpunkt 10)", "art": "pruefpunkt", "nr": 10, "punkte": 1},
        {"text": "Abweichung vom Sollwert: Probe A, Messung I", "art": "soll_abw", "probe": "Probe A", "messung": 1, "punkte": 4, "stufen": STUFEN_PROZENT},
        {"text": "Abweichung vom Sollwert: Probe A, Messung II", "art": "soll_abw", "probe": "Probe A", "messung": 2, "punkte": 4, "stufen": STUFEN_PROZENT},
        {"text": "Abweichung vom Sollwert: Probe B, Messung I", "art": "soll_abw", "probe": "Probe B", "messung": 1, "punkte": 4, "stufen": STUFEN_PROZENT},
        {"text": "Abweichung vom Sollwert: Probe B, Messung II", "art": "soll_abw", "probe": "Probe B", "messung": 2, "punkte": 4, "stufen": STUFEN_PROZENT},
        {"text": "%-Abweichung vom Mittelwert richtig gerechnet (je 0,5 P)", "art": "abw_mw_richtig", "punkte": 2, "je": 0.5},
        {"text": "Übereinstimmung Probe A ↔ Probe B (Vorschlag, zählt nicht)", "art": "proben_vergleich", "punkte": 4,
         "stufen": STUFEN_PROZENT, "zaehlt": False}]
    v["rechnung"] = {"art": "kalibriergerade", "proben": [{"name": "Probe A", "vf": "2"}, {"name": "Probe B", "vf": "4"}],
                     "sollwert": "100", "einheit": "mg/l"}
    return v


def pruefen(v: dict) -> dict:
    """Importierte Datei prüfen und vervollständigen (fehlende Teile leer). Falsches Format → KorrekturFehler."""
    if not isinstance(v, dict) or v.get("format") != FORMAT:
        raise KorrekturFehler("Das ist keine Datei mit einem Erwartungshorizont von Protokoll KI.")
    aus = leer_versuch(str(v.get("name") or "Versuch"))
    for k in ("fassung", "kurs", "durchgefuehrt", "vorschrift", "schema", "hinweise"):
        aus[k] = str(v.get(k) or aus[k])
    aus["horizont_bestaetigt"] = bool(v.get("horizont_bestaetigt"))
    aus["sollwerte"] = [{"name": str(s.get("name") or ""), "wert": str(s.get("wert") or ""), "hinweis": str(s.get("hinweis") or ""),
                         **({"pruefen": True} if s.get("pruefen") else {})}
                        for s in v.get("sollwerte") or [] if isinstance(s, dict)]
    aus["pruefpunkte"] = [{"nr": int(p.get("nr") or i + 1), "text": str(p.get("text") or "")}
                          for i, p in enumerate(v.get("pruefpunkte") or []) if isinstance(p, dict)]
    aus["punkteschema"] = [dict(z) for z in v.get("punkteschema") or [] if isinstance(z, dict) and z.get("art", "manuell") in ARTEN]
    r = v.get("rechnung") or {}
    aus["rechnung"] = {"art": r.get("art") if r.get("art") in ("kalibriergerade", "keine") else "kalibriergerade",
                       "proben": [{"name": str(p.get("name") or ""), "vf": str(p.get("vf") or "")} for p in r.get("proben") or []],
                       "sollwert": r.get("sollwert"), "einheit": str(r.get("einheit") or "µg/ml")}
    return aus


def max_punkte(v: dict) -> float:
    return sum(float(z.get("punkte") or 0) for z in v.get("punkteschema") or [] if z.get("zaehlt", True))


def dateiname(t: str) -> str:
    return re.sub(r"[^\w.\- ]+", "_", str(t or "")).strip() or "Versuch"


class Korrekturen:
    """Ablage aller Versuche: <wurzel>/<id>/versuch.json, …/protokolle/<nr>/{protokoll.pdf, ergebnis.json}."""

    def __init__(self, wurzel: Path):
        self.wurzel = Path(wurzel)

    # ---------- Versuche ----------
    def versuche(self) -> list[dict]:
        aus = []
        for d in sorted(self.wurzel.glob("*/versuch.json")):
            try:
                v = json.loads(d.read_text("utf-8")); v["id"] = d.parent.name; aus.append(v)
            except (OSError, ValueError):
                continue
        return sorted(aus, key=lambda v: v.get("angelegt", ""), reverse=True)

    def versuch(self, vid: str) -> dict:
        v = json.loads((self.wurzel / vid / "versuch.json").read_text("utf-8")); v["id"] = vid
        return v

    def speichern(self, v: dict) -> str:
        vid = v.get("id") or time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
        d = self.wurzel / vid; d.mkdir(parents=True, exist_ok=True)
        daten = {k: w for k, w in v.items() if k != "id"}
        daten.setdefault("angelegt", time.strftime("%Y-%m-%d %H:%M:%S"))
        tmp = d / "versuch.tmp"; tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1), "utf-8"); tmp.replace(d / "versuch.json")
        v["id"] = vid
        return vid

    def exportieren(self, vid: str, ziel: Path) -> Path:
        v = self.versuch(vid)
        daten = {k: w for k, w in v.items() if k not in ("id", "angelegt", "durchgaenge")}     # Klassen bleiben auf diesem Mac
        Path(ziel).write_text(json.dumps(daten, ensure_ascii=False, indent=1), "utf-8")
        return Path(ziel)

    def importieren(self, quelle: Path) -> str:
        try:
            v = json.loads(Path(quelle).read_text("utf-8"))
        except (OSError, ValueError) as ex:
            raise KorrekturFehler(f"Datei nicht lesbar: {ex}") from ex
        return self.speichern(pruefen(v))

    def loeschen(self, vid: str) -> None:
        shutil.rmtree(self.wurzel / vid, ignore_errors=True)

    def kopieren(self, vid: str, fassung: str, klasse: str, datum: str) -> str:
        """„Kopieren für neue Klasse“: Vorschrift, Schema (auch die Dateien) und Erwartungshorizont übernehmen; Sollwerte „prüfen“,
        Erwartungshorizont nicht bestätigt; erster Durchgang mit Klasse und Datum. Der alte Versuch bleibt unverändert."""
        alt = self.versuch(vid)
        neu = {k: (json.loads(json.dumps(w)) if isinstance(w, (dict, list)) else w) for k, w in alt.items()
               if k not in ("id", "angelegt", "durchgaenge")}
        neu.update(fassung=str(fassung or "").strip(), durchgefuehrt=str(datum or "").strip(), horizont_bestaetigt=False,
                   kopiert_von=" · ".join(x for x in (alt.get("name"), alt.get("fassung")) if x), durchgaenge=[])
        for sw in neu.get("sollwerte") or []:
            sw["pruefen"] = True
        nid = self.speichern(neu)
        for datei in (self.wurzel / vid).glob("vorschrift.*"):
            shutil.copy2(datei, self.wurzel / nid / datei.name)
        for datei in (self.wurzel / vid).glob("schema.*"):
            shutil.copy2(datei, self.wurzel / nid / datei.name)
        self.durchgang_neu(nid, klasse, datum)
        return nid

    def dokument_ablegen(self, vid: str, art: str, quelle: Path) -> Path:
        """Vorschrift bzw. Protokollschema als Datei zum Versuch legen (art = vorschrift|schema; die alte Datei wird ersetzt)."""
        if art not in ("vorschrift", "schema"):
            raise KorrekturFehler("unbekannte Art")
        d = self.wurzel / vid
        for alt in d.glob(f"{art}.*"):
            alt.unlink(missing_ok=True)
        ziel = d / f"{art}{Path(quelle).suffix.lower()}"
        shutil.copy2(quelle, ziel)
        return ziel

    def dokument(self, vid: str, art: str) -> Path | None:
        return next(iter(sorted((self.wurzel / vid).glob(f"{art}.*"))), None)

    # ---------- Durchgänge ----------
    def durchgang_neu(self, vid: str, klasse: str, datum: str) -> str:
        v = self.versuch(vid)
        did = time.strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:4]
        v.setdefault("durchgaenge", []).append({"id": did, "klasse": str(klasse or "").strip(), "datum": str(datum or "").strip(),
                                                "angelegt": time.strftime("%Y-%m-%d %H:%M:%S")})
        self.speichern(v)
        (self.wurzel / vid / "durchgaenge" / did / "protokolle").mkdir(parents=True, exist_ok=True)
        return did

    def durchgang(self, vid: str, did: str) -> dict:
        return next((d for d in self.versuch(vid).get("durchgaenge") or [] if d["id"] == did), {"id": did, "klasse": "", "datum": ""})

    # ---------- Protokolle ----------
    def _pdir(self, vid: str, did: str) -> Path:
        return self.wurzel / vid / "durchgaenge" / did / "protokolle"

    def protokolle(self, vid: str, did: str) -> list[dict]:
        aus = []
        for d in sorted(self._pdir(vid, did).glob("*/ergebnis.json")):
            try:
                p = json.loads(d.read_text("utf-8")); p["nr"] = d.parent.name; aus.append(p)
            except (OSError, ValueError):
                continue
        return aus

    def protokoll(self, vid: str, did: str, nr: str) -> dict:
        p = json.loads((self._pdir(vid, did) / nr / "ergebnis.json").read_text("utf-8")); p["nr"] = nr
        return p

    def pdf(self, vid: str, did: str, nr: str) -> Path:
        return self._pdir(vid, did) / nr / "protokoll.pdf"

    def aufnehmen(self, vid: str, did: str, pdf: Path) -> str:
        """PDF kopieren (das Original bleibt, wo es ist) → Nummer. Name aus dem Dateinamen vorbelegt, bis das Modell ihn liest."""
        nr = time.strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:4]
        d = self._pdir(vid, did) / nr; d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pdf, d / "protokoll.pdf")
        self.protokoll_speichern(vid, did, {"nr": nr, "datei": Path(pdf).name, "name": name_aus_datei(Path(pdf).name),
                                            "stand": "wartet", "seiten": [], "aufgenommen": time.strftime("%Y-%m-%d %H:%M:%S")})
        return nr

    def protokoll_speichern(self, vid: str, did: str, p: dict) -> None:
        d = self._pdir(vid, did) / p["nr"]; d.mkdir(parents=True, exist_ok=True)
        tmp = d / "ergebnis.tmp"
        tmp.write_text(json.dumps({k: w for k, w in p.items() if k != "nr"}, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(d / "ergebnis.json")

    def protokoll_loeschen(self, vid: str, did: str, nr: str) -> None:
        shutil.rmtree(self._pdir(vid, did) / nr, ignore_errors=True)


def name_aus_datei(datei: str) -> str:
    """„Name_Versuch.pdf“ → „Name“; Kennungen vorn (lange Hex-Ziffern) fallen weg."""
    t = Path(datei).stem
    t = re.sub(r"^[0-9a-f]{6,}[-_ ]+", "", t, flags=re.I)
    t = re.split(r"[_\-]", t)[0].strip() or t
    return t


# ---------- Stand je Protokoll ----------
def stati(p: dict) -> dict:
    """Stand je Prüfpunkt: von Hand geändert gewinnt vor dem Befund der App. → {"nr": stand}."""
    aus = {str(x.get("nr")): x.get("stand", "") for x in (p.get("pruefpunkte") or [])}
    aus.update({str(k): w for k, w in (p.get("geaendert") or {}).items()})
    return aus


def fehler_zahl(p: dict) -> int:
    return sum(1 for s in stati(p).values() if s in ("mitte", "fehlt"))


def gruppe_offen(v: dict, protokolle: list[dict]) -> list[str]:
    """„Für die ganze Gruppe offen“: was im Erwartungshorizont fehlt und was viele vergessen haben."""
    aus = []
    if not v.get("horizont_bestaetigt"):
        aus.append("Erwartungshorizont noch nicht bestätigt" + (" (kopiert — Sollwerte für diese Klasse prüfen)" if v.get("kopiert_von") else "")
                   + ".")
    for s in v.get("sollwerte") or []:
        if not str(s.get("wert") or "").strip():
            aus.append(f"Sollwert „{s.get('name')}“ fehlt im Erwartungshorizont — Zeilen, die ihn brauchen, sind noch nicht bepunktet.")
    for z in v.get("punkteschema") or []:
        if z.get("art") == "kal_sollbereich" and (z.get("von") in (None, "") or z.get("bis") in (None, "")):
            aus.append(f"„{z.get('text')}“: Sollbereich fehlt im Erwartungshorizont — diese Zeile ist noch nicht bepunktet.")
    gelesen = [p for p in protokolle if p.get("stand") in ("fertig", "uebernommen")]
    if not (v.get("rechnung") or {}).get("sollwert"):
        angaben = {}
        for p in gelesen:
            w = ((p.get("werte") or {}).get("sollwert") or "").strip()
            if w:
                angaben.setdefault(w, []).append(p.get("name") or p["nr"])
        for w, wer in angaben.items():
            aus.append(f"Sollwert {w} steht in {len(wer)} von {len(gelesen)} Protokollen, nicht im Erwartungshorizont — bitte bestätigen.")
    if gelesen:
        n = len(gelesen)
        haeufig = []
        for pp in v.get("pruefpunkte") or []:
            k = sum(1 for p in gelesen if stati(p).get(str(pp["nr"])) == "fehlt")
            if k and k * 2 >= n:
                haeufig.append(f"{pp['text']} ({k} von {n})")
        if haeufig:
            aus.append("Häufig vergessen: " + "; ".join(haeufig) + ".")
    return aus
