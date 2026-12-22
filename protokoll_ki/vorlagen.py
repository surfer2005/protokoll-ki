"""Vorlagen und Blätter der Protokolle (reine Teile ohne Qt — überall testbar).

Ein **Blatt** ist der Inhalt eines Protokolls nach einer Vorlage:
    {"vorlage": "<id>", "titel": "…", "abschnitte": {"<abschnitt-id>": <wert>}}
Werte je Abschnittsart:
    felder       → {"<Feldname>": "Text"}
    tabelle      → [{"<Spalte>": "Text", …}, …]   (Zeilen)
    text         → "Text"
    liste        → ["Punkt", …]
    unterschrift → {"<Rolle>": "Name"}            (wird im PDF als Unterschriftszeile gedruckt)

**Lücke** = eine Stelle, die die KI nicht verstanden hat bzw. die noch fehlt. Sie steht im Blatt als „? – bitte ergänzen“
(LUECKE) bzw. beginnt mit „?“; in Pflichtspalten (z. B. „Bis wann“) zählt auch ein leerer Wert. Freigeben geht erst ohne Lücken.

Die drei eingebauten Vorlagen folgen dem Klick-Dummy „Protokoll KI“ (17.12.): Besprechungsprotokoll · Telefonnotiz · Begehung /
Abnahme. Eigene Vorlagen liegen als JSON-Datei im Ordner `vorlagen/` und lassen sich als Datei weitergeben (exportieren/importieren).
"""
import copy
import json
import re
import unicodedata
from pathlib import Path

LUECKE = "? – bitte ergänzen"
ARTEN = ("felder", "tabelle", "text", "liste", "unterschrift")
VORGABE = "besprechung"          # „Standard“ bei der Rückfrage im Chat


EINGEBAUT = {
    "besprechung": {
        "id": "besprechung", "name": "Besprechungsprotokoll", "name_en": "Meeting minutes",
        "beschreibung": "Rahmendaten · Themen (Ergebnis, Option, Nächste Schritte, Lösungsansatz, Offen) · Aufgaben mit Bis wann · "
                        "Nächster Termin",
        "erkennung": ["besprechung", "meeting", "sitzung", "runde", "jour fixe"],
        "abschnitte": [
            {"id": "rahmen", "titel": "Rahmendaten", "art": "felder", "felder": ["Datum", "Art / Ort", "Teilnehmer", "Protokoll"]},
            {"id": "themen", "titel": "Besprochene Themen", "art": "tabelle",
             "spalten": ["Nr.", "Thema", "Inhalt / Ergebnis", "Verantwortlich"]},
            {"id": "aufgaben", "titel": "Aufgabenübersicht", "art": "tabelle",
             "spalten": ["Nr.", "Aufgabe", "Verantwortlich", "Bis wann"], "pflicht": ["Aufgabe", "Verantwortlich", "Bis wann"]},
            {"id": "termin", "titel": "Nächster Termin", "art": "text"},
        ],
    },
    "telefon": {
        "id": "telefon", "name": "Telefonnotiz", "name_en": "Phone note",
        "beschreibung": "Gesprächspartner · Anliegen · Vereinbart · Rückruf bis",
        "erkennung": ["telefon", "telefonat", "anruf", "telefonnotiz", "phone", "call"],
        "abschnitte": [
            {"id": "gespraech", "titel": "Gespräch", "art": "felder",
             "felder": ["Datum / Uhrzeit", "Richtung", "Gesprächspartner", "Rufnummer", "Notiert von"]},
            {"id": "anliegen", "titel": "Anliegen", "art": "text"},
            {"id": "vereinbart", "titel": "Vereinbart", "art": "liste"},
            {"id": "rueckruf", "titel": "Rückruf / Nächster Schritt", "art": "tabelle", "spalten": ["Was", "Wer", "Bis wann"],
             "pflicht": ["Was", "Wer", "Bis wann"]},
        ],
    },
    "begehung": {
        "id": "begehung", "name": "Begehung / Abnahme", "name_en": "Inspection / acceptance",
        "beschreibung": "Ort · Mängel je Stelle mit Foto · Frist",
        "erkennung": ["begehung", "abnahme", "inspektion", "mängel", "maengel", "inspection"],
        "abschnitte": [
            {"id": "rahmen", "titel": "Rahmendaten", "art": "felder", "felder": ["Datum", "Ort", "Anlass", "Teilnehmer"]},
            {"id": "maengel", "titel": "Festgestellte Mängel", "art": "tabelle",
             "spalten": ["Nr.", "Stelle", "Mangel", "Foto", "Zuständig", "Frist"], "pflicht": ["Stelle", "Mangel", "Zuständig", "Frist"],
             "foto_spalte": "Foto"},
            {"id": "ohne", "titel": "Ohne Mängel", "art": "text"},
            {"id": "ergebnis", "titel": "Ergebnis", "art": "text"},
            {"id": "unterschrift", "titel": "Unterschriften", "art": "unterschrift", "felder": ["Begangen von", "Abgenommen von"]},
        ],
    },
}


class VorlagenFehler(Exception):
    pass


class LueckenFehler(Exception):
    """Freigeben geht nicht: es gibt noch Lücken."""

    def __init__(self, luecken: list):
        self.luecken = luecken
        super().__init__(f"Noch {len(luecken)} Stelle(n) „{LUECKE}“ — bitte zuerst ergänzen.")


class GesperrtFehler(Exception):
    """Das Protokoll ist freigegeben und deshalb gesperrt."""


# ---------- Prüfen ----------
PLATZHALTER = re.compile(r"(?i)^(\[[^\]]*\]|<[^>]*>|tbd|tba|n/?a|n\.\s*a\.?|x{2,}|\.{3}|…)$")


def ist_luecke(wert) -> bool:
    """„? – bitte ergänzen“ bzw. alles, was mit „?“ beginnt, ist eine Lücke. 0.1.14 (Durchsicht 22.12.): ebenso Platzhalter, die ein
    Modell statt der Lücke schreibt — ein Wert ganz in eckigen Klammern („[Datum]“, „[Name]“), „TBD“, „N/A“, „XX“, „…“ —, sonst
    ließe sich ein Protokoll mit „Bis wann: [Datum]“ freigeben."""
    t = str(wert if wert is not None else "").strip()
    return t.startswith("?") or bool(PLATZHALTER.match(t))


def pruefen(v: dict) -> dict:
    """Vorlage auf Aufbau prüfen (eigene Vorlagen, Import) → bereinigte Kopie. Wirft VorlagenFehler."""
    if not isinstance(v, dict):
        raise VorlagenFehler("Vorlage ist kein Objekt.")
    name = str(v.get("name") or "").strip()
    if not name or len(name) > 60:
        raise VorlagenFehler("Vorlage: Name fehlt (höchstens 60 Zeichen).")
    vid = str(v.get("id") or "").strip() or kennung(name)
    if not re.fullmatch(r"[a-z0-9-]{2,40}", vid):
        raise VorlagenFehler("Vorlage: ungültige Kennung.")
    abschnitte = []
    ids = set()
    for a in v.get("abschnitte") or []:
        if not isinstance(a, dict) or a.get("art") not in ARTEN:
            raise VorlagenFehler("Abschnitt mit unbekannter Art.")
        aid = str(a.get("id") or kennung(str(a.get("titel") or "")))
        if not aid or aid in ids:
            raise VorlagenFehler("Abschnitt ohne eindeutige Kennung.")
        ids.add(aid)
        b = {"id": aid, "titel": str(a.get("titel") or aid)[:80], "art": a["art"]}
        if a["art"] == "tabelle":
            sp = [str(s)[:40] for s in a.get("spalten") or [] if str(s).strip()]
            if not sp:
                raise VorlagenFehler(f"Tabelle „{b['titel']}“ ohne Spalten.")
            b["spalten"] = sp
            b["pflicht"] = [s for s in a.get("pflicht") or [] if s in sp]
            if a.get("foto_spalte") in sp:
                b["foto_spalte"] = a["foto_spalte"]
        if a["art"] in ("felder", "unterschrift"):
            fe = [str(s)[:40] for s in a.get("felder") or [] if str(s).strip()]
            if not fe:
                raise VorlagenFehler(f"Abschnitt „{b['titel']}“ ohne Felder.")
            b["felder"] = fe
        abschnitte.append(b)
    if not abschnitte:
        raise VorlagenFehler("Vorlage ohne Abschnitte.")
    return {"id": vid, "name": name, "name_en": str(v.get("name_en") or name), "beschreibung": str(v.get("beschreibung") or ""),
            "erkennung": [str(x).lower() for x in v.get("erkennung") or [] if str(x).strip()], "abschnitte": abschnitte,
            "eigen": True}


def kennung(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text).lower().replace("ß", "ss"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:40]


# ---------- Ablage der Vorlagen ----------
class Vorlagen:
    """Eingebaute + eigene Vorlagen (eigene als JSON-Dateien im Ordner)."""

    def __init__(self, ordner: Path):
        self.ordner = Path(ordner)

    def alle(self) -> list[dict]:
        raus = [copy.deepcopy(v) for v in EINGEBAUT.values()]
        if self.ordner.is_dir():
            for f in sorted(self.ordner.glob("*.json")):
                try:
                    v = pruefen(json.loads(f.read_text("utf-8")))
                except (OSError, ValueError, VorlagenFehler):
                    continue
                if v["id"] not in EINGEBAUT:
                    raus.append(v)
        return raus

    def holen(self, vid: str) -> dict:
        for v in self.alle():
            if v["id"] == vid:
                return v
        raise VorlagenFehler(f"Vorlage „{vid}“ gibt es nicht.")

    def speichern(self, v: dict) -> dict:
        v = pruefen(v)
        if v["id"] in EINGEBAUT:
            raise VorlagenFehler("Eingebaute Vorlagen lassen sich nicht überschreiben — bitte einen anderen Namen wählen.")
        self.ordner.mkdir(parents=True, exist_ok=True)
        tmp = self.ordner / f"{v['id']}.tmp"
        tmp.write_text(json.dumps(v, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(self.ordner / f"{v['id']}.json")
        return v

    def loeschen(self, vid: str) -> bool:
        if vid in EINGEBAUT:
            return False
        f = self.ordner / f"{vid}.json"
        if f.is_file():
            f.unlink()
            return True
        return False

    def exportieren(self, vid: str) -> bytes:
        v = self.holen(vid)
        v.pop("eigen", None)
        return json.dumps({"protokoll_ki_vorlage": 1, **v}, ensure_ascii=False, indent=1).encode("utf-8")

    def importieren(self, roh: bytes) -> dict:
        try:
            d = json.loads(roh.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as ex:
            raise VorlagenFehler("Keine Vorlagen-Datei.") from ex
        if not isinstance(d, dict) or "abschnitte" not in d:
            raise VorlagenFehler("Keine Vorlagen-Datei.")
        if d.get("id") in EINGEBAUT:              # Weitergegebene eingebaute Vorlage → als eigene Kopie
            d = {**d, "id": kennung(str(d.get("name", "")) + "-kopie"), "name": f"{d.get('name', 'Vorlage')} (Kopie)"}
        return self.speichern(d)


# ---------- Vorlage aus der Bitte ----------
def vorlage_aus_bitte(text: str, vorlagen: list[dict]) -> str | None:
    """„mach eine Telefonnotiz“ → "telefon". Steht keine Vorlage in der Bitte, None (dann fragt die App mit Knöpfen).
    Zuerst der volle Name einer Vorlage, dann deren Stichwörter; eigene Vorlagen vor den eingebauten (genauer)."""
    t = " " + re.sub(r"\s+", " ", str(text or "").lower()) + " "
    reihe = sorted(vorlagen, key=lambda v: (not v.get("eigen"), -len(v["name"])))
    for v in reihe:
        if v["name"].lower() in t:
            return v["id"]
    for v in reihe:
        for w in v.get("erkennung") or []:
            if re.search(r"(?<![a-zäöüß])" + re.escape(w), t):
                return v["id"]
    return None


# ---------- Blatt ----------
def leeres_blatt(v: dict, titel: str = "") -> dict:
    ab = {}
    for a in v["abschnitte"]:
        if a["art"] in ("felder", "unterschrift"):
            ab[a["id"]] = {f: "" for f in a["felder"]}
        elif a["art"] == "tabelle":
            ab[a["id"]] = []
        elif a["art"] == "liste":
            ab[a["id"]] = []
        else:
            ab[a["id"]] = ""
    return {"vorlage": v["id"], "titel": titel, "abschnitte": ab}


def normalisieren(blatt: dict, v: dict) -> dict:
    """Blatt in die Form der Vorlage bringen: fehlende Abschnitte/Felder ergänzen, Unbekanntes weglassen, Werte als Text.
    In Pflichtspalten wird ein leerer Wert zur Lücke (die KI soll Fehlendes nicht erfinden)."""
    neu = leeres_blatt(v, str(blatt.get("titel") or ""))
    roh = blatt.get("abschnitte") if isinstance(blatt.get("abschnitte"), dict) else {}
    for a in v["abschnitte"]:
        w = roh.get(a["id"])
        if a["art"] in ("felder", "unterschrift"):
            w = w if isinstance(w, dict) else {}
            neu["abschnitte"][a["id"]] = {f: _text(w.get(f)) for f in a["felder"]}
        elif a["art"] == "tabelle":
            zeilen = []
            for i, z in enumerate(w if isinstance(w, list) else []):
                if isinstance(z, list):
                    z = dict(zip(a["spalten"], z))
                if not isinstance(z, dict):
                    continue
                zeile = {s: _text(z.get(s)) for s in a["spalten"]}
                if "Nr." in zeile and not zeile["Nr."]:
                    zeile["Nr."] = str(i + 1)
                for s in a.get("pflicht") or []:
                    if not zeile[s].strip():
                        zeile[s] = LUECKE
                if a.get("foto_spalte"):
                    zeile["_fotos"] = [str(p) for p in (z.get("_fotos") or []) if str(p)]
                zeilen.append(zeile)
            neu["abschnitte"][a["id"]] = zeilen
        elif a["art"] == "liste":
            neu["abschnitte"][a["id"]] = [_text(x) for x in (w if isinstance(w, list) else []) if _text(x)]
        else:
            neu["abschnitte"][a["id"]] = _text(w)
    return neu


def _text(w) -> str:
    if w is None:
        return ""
    if isinstance(w, list):
        return ", ".join(_text(x) for x in w)
    return str(w).strip()


def luecken(blatt: dict, v: dict) -> list[dict]:
    """Alle Lücken des Blatts → [{abschnitt, titel, zeile, feld}] (zeile None bei Feldern/Text)."""
    raus = []
    ab = blatt.get("abschnitte") or {}
    for a in v["abschnitte"]:
        w = ab.get(a["id"])
        if a["art"] in ("felder", "unterschrift"):
            for f, x in (w or {}).items():
                if ist_luecke(x):
                    raus.append({"abschnitt": a["id"], "titel": a["titel"], "zeile": None, "feld": f})
        elif a["art"] == "tabelle":
            for i, z in enumerate(w or []):
                for s in a["spalten"]:
                    x = z.get(s, "")
                    if ist_luecke(x) or (s in (a.get("pflicht") or []) and not str(x).strip()):
                        raus.append({"abschnitt": a["id"], "titel": a["titel"], "zeile": i, "feld": s})
        elif a["art"] == "liste":
            for i, x in enumerate(w or []):
                if ist_luecke(x):
                    raus.append({"abschnitt": a["id"], "titel": a["titel"], "zeile": i, "feld": None})
        else:
            if ist_luecke(w):
                raus.append({"abschnitt": a["id"], "titel": a["titel"], "zeile": None, "feld": None})
    if ist_luecke(blatt.get("titel")):
        raus.append({"abschnitt": "", "titel": "Titel", "zeile": None, "feld": None})
    return raus


def punkte(blatt: dict, v: dict, datum_text=lambda s: s) -> list[str]:
    """Die wichtigsten Punkte für den Versandtext: Aufgaben/Mängel/Rückruf mit Frist, Vereinbarungen, nächster Termin."""
    ab = blatt.get("abschnitte") or {}
    raus = []
    for a in v["abschnitte"]:
        w = ab.get(a["id"])
        if a["art"] == "liste":
            raus += [x for x in (w or []) if x and not ist_luecke(x)]
        elif a["art"] == "tabelle":
            frist = next((s for s in a["spalten"] if s in ("Bis wann", "Frist")), None)
            wer = next((s for s in a["spalten"] if s in ("Verantwortlich", "Zuständig", "Wer")), None)
            was = next((s for s in a["spalten"] if s in ("Aufgabe", "Mangel", "Was")), None)
            if not (frist and was):
                continue
            for z in w or []:
                t = z.get(was, "")
                if z.get("Stelle"):
                    t = f"{z['Stelle']}: {t}"
                if wer and z.get(wer) and not ist_luecke(z.get(wer)):
                    t += f" – {z[wer]}"
                f = z.get(frist, "")
                t += f" bis {datum_text(f)}" if f and not ist_luecke(f) else " – offen"
                raus.append(t)
        elif a["id"] == "termin" and w and not ist_luecke(w):
            raus.append(f"Nächster Termin: {w}")
    return raus
