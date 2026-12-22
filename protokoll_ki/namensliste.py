"""Namensliste (Teilnehmer-Vorschläge und Empfänger): Nachname, Vorname, Funktion, E-Mail, Handy (WhatsApp). Bleibt auf diesem Mac.
Übernahme aus Excel (.xlsx) oder CSV mit den Spalten „Nachname; Vorname; Funktion; E-Mail; Handy“ (Kopfzeile wird erkannt; fehlt sie,
gilt diese Reihenfolge; eine einzelne Spalte „Name“ wird geteilt). Gleicher Name → Angaben werden ergänzt/aktualisiert, nicht doppelt.
Der Schlüssel „name“ bleibt „Nachname, Vorname“ (so stehen die Teilnehmer in den Protokollen). Ein Eintrag trägt „Ich“: der App-Benutzer
— er kommt aus „Meine Angaben“ (ich_setzen) und wird hier nicht doppelt gepflegt (0.1.13)."""
import csv
import io
import json
import re
from pathlib import Path

SPALTEN = ("nachname", "vorname", "funktion", "email", "handy")
KOPF = {"name": "name", "nachname": "nachname", "familienname": "nachname", "vorname": "vorname", "funktion": "funktion", "function": "funktion", "rolle": "funktion", "e-mail": "email", "email": "email",
        "mail": "email", "handy": "handy", "mobil": "handy", "mobile": "handy", "telefon": "handy", "whatsapp": "handy",
        "handy (whatsapp)": "handy"}


class NamenFehler(Exception):
    pass


def listenname(nachname: str, vorname: str) -> str:
    return f"{nachname}, {vorname}" if nachname and vorname else (nachname or vorname)


def eintrag(nachname="", vorname="", funktion="", email="", handy="", name="", ich=False) -> dict:
    from .meine_angaben import name_teilen
    nach = re.sub(r"\s+", " ", str(nachname or "")).strip()
    vor = re.sub(r"\s+", " ", str(vorname or "")).strip()
    if not nach and not vor and str(name or "").strip():
        nach, vor = name_teilen(name)
    if not nach and not vor:
        raise NamenFehler("Name fehlt.")
    e = str(email or "").strip()
    if e and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e):
        raise NamenFehler(f"E-Mail „{e}“ sieht nicht gültig aus.")
    d = {"name": listenname(nach, vor), "nachname": nach, "vorname": vor, "funktion": str(funktion or "").strip(), "email": e,
         "handy": str(handy or "").strip()}
    if ich:
        d["ich"] = True
    return d


class Namensliste:
    def __init__(self, datei: Path):
        self.datei = Path(datei)

    def alle(self) -> list[dict]:
        """Alle Einträge; ältere ohne Nachname/Vorname werden beim Lesen geteilt („Probe, Paula“ → Probe | Paula)."""
        try:
            d = json.loads(self.datei.read_text("utf-8"))
        except (OSError, ValueError):
            return []
        raus = []
        for x in d:
            if not isinstance(x, dict) or not (x.get("name") or x.get("nachname") or x.get("vorname")):
                continue
            if "nachname" not in x:
                try:
                    x = eintrag(name=x.get("name"), funktion=x.get("funktion"), email=x.get("email"), handy=x.get("handy"),
                                ich=x.get("ich", False))
                except NamenFehler:
                    continue
            raus.append(x)
        return raus

    def ich(self) -> dict | None:
        return next((x for x in self.alle() if x.get("ich")), None)

    def ich_setzen(self, angaben: dict) -> dict | None:
        """Eigener Eintrag aus „Meine Angaben“ (Nachname, Vorname, E-Mail); Funktion und Handy bleiben, wie sie in der Liste stehen.
        Ohne Namen in „Meine Angaben“ trägt kein Eintrag „Ich“."""
        alt = self.ich()
        liste = [x for x in self.alle() if not x.get("ich")]
        nach, vor = (angaben or {}).get("nachname", ""), (angaben or {}).get("vorname", "")
        if not nach and not vor:
            if alt:
                liste.append({k: v for k, v in alt.items() if k != "ich"})
                self._schreiben(liste)
            return None
        name = listenname(nach, vor)
        gleich = next((x for x in liste if x["name"] == name), None)          # stand schon als normaler Eintrag drin → wird „Ich“
        basis = gleich or alt or {}
        e = eintrag(nachname=nach, vorname=vor, funktion=basis.get("funktion", ""),
                    email=(angaben or {}).get("email") or basis.get("email", ""), handy=basis.get("handy", ""), ich=True)
        liste = [x for x in liste if x["name"] != name] + [e]
        self._schreiben(liste)
        return e

    def _schreiben(self, liste: list[dict]) -> None:
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.datei.with_suffix(".tmp")
        tmp.write_text(json.dumps(sorted(liste, key=lambda x: x["name"].lower()), ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(self.datei)

    def setzen(self, e: dict, alt_name: str | None = None) -> dict:
        werte = {k: e.get(k, "") for k in SPALTEN}
        if not werte["nachname"] and not werte["vorname"]:
            werte["name"] = e.get("name", "")
        alt = next((x for x in self.alle() if x["name"] == (alt_name or "")), None)
        e = eintrag(**werte, ich=bool(alt and alt.get("ich")))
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
                e = eintrag(**{k: z.get(k, "") for k in SPALTEN}, name=z.get("name", ""))
            except NamenFehler as ex:
                if any(str(v).strip() for v in z.values()):
                    fehler.append(f"Zeile {i}: {ex}")
                continue
            alt = bestand.get(e["name"])
            if alt is None:
                bestand[e["name"]] = e; neu += 1
            else:
                zusammen = {**alt, **{k: e[k] or alt.get(k, "") for k in SPALTEN}}
                if zusammen != alt:
                    bestand[e["name"]] = zusammen; geaendert += 1
        self._schreiben(list(bestand.values()))
        return {"neu": neu, "geaendert": geaendert, "fehler": fehler}


def _zuordnen(kopf: list[str]) -> list[str] | None:
    k = [KOPF.get(str(x or "").strip().lower()) for x in kopf]
    return k if ("name" in k or "nachname" in k) else None


def zeilen_aus_tabelle(reihen: list[list]) -> list[dict]:
    reihen = [r for r in reihen if any(str(x or "").strip() for x in r)]
    if not reihen:
        return []
    spalten = _zuordnen(reihen[0])
    if spalten:
        reihen = reihen[1:]
    else:
        # ohne Kopfzeile: die Reihenfolge, die am Knopf steht — Nachname; Vorname; Funktion; E-Mail; Handy. Die frühere Reihenfolge
        # Name; Funktion; E-Mail; Handy gilt nur, wenn die E-Mail erkennbar in der 3. Spalte steht (0.1.14, Durchsicht 22.12.:
        # vorher wurde eine Liste ohne Kopfzeile still falsch gelesen — Vorname als Funktion, E-Mail als Handy)
        def at(i):
            return sum(1 for r in reihen if len(r) > i and "@" in str(r[i] or ""))
        spalten = ["name", "funktion", "email", "handy"] if at(2) > at(3) else list(SPALTEN)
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
