"""Namensliste (Teilnehmer-Vorschläge und Empfänger): Name, Funktion, E-Mail, Handy (WhatsApp). Bleibt auf diesem Mac.
Übernahme aus Excel (.xlsx) oder CSV mit den Spalten „Name; Funktion; E-Mail; Handy“ (Kopfzeile wird erkannt; fehlt sie, gilt diese
Reihenfolge). Gleicher Name → Angaben werden ergänzt/aktualisiert, nicht doppelt angelegt."""
import csv
import io
import json
import re
from pathlib import Path

SPALTEN = ("name", "funktion", "email", "handy")
KOPF = {"name": "name", "funktion": "funktion", "function": "funktion", "rolle": "funktion", "e-mail": "email", "email": "email",
        "mail": "email", "handy": "handy", "mobil": "handy", "mobile": "handy", "telefon": "handy", "whatsapp": "handy",
        "handy (whatsapp)": "handy"}


class NamenFehler(Exception):
    pass


def eintrag(name, funktion="", email="", handy="") -> dict:
    n = re.sub(r"\s+", " ", str(name or "")).strip()
    if not n:
        raise NamenFehler("Name fehlt.")
    e = str(email or "").strip()
    if e and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e):
        raise NamenFehler(f"E-Mail „{e}“ sieht nicht gültig aus.")
    return {"name": n, "funktion": str(funktion or "").strip(), "email": e, "handy": str(handy or "").strip()}


class Namensliste:
    def __init__(self, datei: Path):
        self.datei = Path(datei)

    def alle(self) -> list[dict]:
        try:
            d = json.loads(self.datei.read_text("utf-8"))
            return [x for x in d if isinstance(x, dict) and x.get("name")]
        except (OSError, ValueError):
            return []

    def _schreiben(self, liste: list[dict]) -> None:
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.datei.with_suffix(".tmp")
        tmp.write_text(json.dumps(sorted(liste, key=lambda x: x["name"].lower()), ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(self.datei)

    def setzen(self, e: dict, alt_name: str | None = None) -> dict:
        e = eintrag(**{k: e.get(k, "") for k in SPALTEN})
        liste = [x for x in self.alle() if x["name"] != (alt_name or e["name"]) and x["name"] != e["name"]]
        liste.append(e)
        self._schreiben(liste)
        return e

    def entfernen(self, name: str) -> None:
        self._schreiben([x for x in self.alle() if x["name"] != name])

    def kontakte(self) -> dict:
        """{Name: (E-Mail, Handy)} für den Versand."""
        return {x["name"]: (x.get("email", ""), x.get("handy", "")) for x in self.alle()}

    def uebernehmen(self, zeilen: list[dict]) -> dict:
        """Zeilen übernehmen → {neu, geaendert, fehler: [Text]}. Leere Felder überschreiben vorhandene Angaben nicht."""
        bestand = {x["name"]: x for x in self.alle()}
        neu = geaendert = 0
        fehler = []
        for i, z in enumerate(zeilen, 1):
            try:
                e = eintrag(**{k: z.get(k, "") for k in SPALTEN})
            except NamenFehler as ex:
                if any(str(v).strip() for v in z.values()):
                    fehler.append(f"Zeile {i}: {ex}")
                continue
            alt = bestand.get(e["name"])
            if alt is None:
                bestand[e["name"]] = e; neu += 1
            else:
                zusammen = {k: e[k] or alt.get(k, "") for k in SPALTEN}
                if zusammen != alt:
                    bestand[e["name"]] = zusammen; geaendert += 1
        self._schreiben(list(bestand.values()))
        return {"neu": neu, "geaendert": geaendert, "fehler": fehler}


def _zuordnen(kopf: list[str]) -> list[str] | None:
    k = [KOPF.get(str(x or "").strip().lower()) for x in kopf]
    return k if "name" in k else None


def zeilen_aus_tabelle(reihen: list[list]) -> list[dict]:
    reihen = [r for r in reihen if any(str(x or "").strip() for x in r)]
    if not reihen:
        return []
    spalten = _zuordnen(reihen[0])
    if spalten:
        reihen = reihen[1:]
    else:
        spalten = list(SPALTEN)
    raus = []
    for r in reihen:
        d = {}
        for s, w in zip(spalten, r):
            if s:
                d[s] = "" if w is None else str(w).strip()
        raus.append(d)
    return raus


def lesen(pfad: Path) -> list[dict]:
    """Excel (.xlsx, erstes Blatt) oder CSV (Semikolon, Komma oder Tab; UTF-8 oder Windows-1252)."""
    pfad = Path(pfad)
    if pfad.suffix.lower() in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        wb = load_workbook(pfad, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        return zeilen_aus_tabelle([list(r) for r in ws.iter_rows(values_only=True)])
    roh = pfad.read_bytes()
    try:
        text = roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = roh.decode("cp1252")
    erste = text.splitlines()[0] if text else ""
    trenner = max((";", ",", "\t"), key=erste.count)
    return zeilen_aus_tabelle(list(csv.reader(io.StringIO(text), delimiter=trenner)))
