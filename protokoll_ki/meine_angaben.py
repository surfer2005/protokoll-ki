"""„Meine Angaben“ (0.1.13): EIN Ort für den App-Benutzer — Nachname, Vorname, Firma, Straße + Nr., PLZ, Ort, Telefon, E-Mail.
Daraus kommen automatisch: Absenderzeile und Informationen des Briefs, Gruß, Ansprechpartner und Freigabe-Stempel, die Begrüßung oben
in der Seitenleiste und der eigene Eintrag „Ich“ in der Namensliste. Die früheren Felder „Name (Stempel, Gruß)“, „Ich in der
Namensliste“, „Firma“, „Absenderzeile“ und „Informationen“ entfallen; ihr Inhalt wird beim Start einmal übernommen (uebernehmen).
Rein, ohne Qt."""
import re
from datetime import datetime

FELDER = ("nachname", "vorname", "firma", "strasse", "plz", "ort", "telefon", "email")
NAMEN = {"nachname": "Nachname", "vorname": "Vorname", "firma": "Firma", "strasse": "Straße und Hausnummer", "plz": "PLZ",
         "ort": "Ort", "telefon": "Telefon", "email": "E-Mail"}


def angaben(cfg: dict) -> dict:
    a = cfg.get("ich") if isinstance(cfg.get("ich"), dict) else {}
    return {k: str(a.get(k) or "").strip() for k in FELDER}


def anzeigename(a: dict) -> str:
    """„Vorname Nachname“ — Stempel, Gruß, Ansprechpartner."""
    return " ".join(x for x in (a.get("vorname", ""), a.get("nachname", "")) if x).strip()


def listenname(a: dict) -> str:
    """„Nachname, Vorname“ — so steht der Eintrag in der Namensliste."""
    n, v = a.get("nachname", ""), a.get("vorname", "")
    return f"{n}, {v}" if n and v else (n or v)


def absenderzeile(a: dict) -> str:
    """Kleine Zeile über der Anschrift: Firma (sonst Name) · Straße · PLZ Ort."""
    ort = " ".join(x for x in (a.get("plz", ""), a.get("ort", "")) if x)
    return " · ".join(x for x in (a.get("firma") or anzeigename(a), a.get("strasse", ""), ort) if x)


def infos(a: dict) -> list[str]:
    """Informationen neben der Anschrift (Datum und Ansprechpartner setzt der Brief selbst)."""
    raus = []
    if a.get("telefon"):
        raus.append(f"Telefon: {a['telefon']}")
    if a.get("email"):
        raus.append(f"E-Mail: {a['email']}")
    return raus


def begruessung(a: dict, jetzt: datetime | None = None) -> str:
    """Oben in der Seitenleiste: „Guten Morgen/Tag/Abend, Vorname Nachname“ — ohne Angaben „Meine Angaben eintragen“."""
    name = anzeigename(a)
    if not name:
        return "Meine Angaben eintragen"
    h = (jetzt or datetime.now()).hour
    gruss = "Guten Morgen" if 4 <= h < 11 else ("Guten Tag" if 11 <= h < 18 else "Guten Abend")
    return f"{gruss}, {name}"


def name_teilen(text: str) -> tuple[str, str]:
    """„Nachname, Vorname“ oder „Vorname Nachname“ → (nachname, vorname). Ein einzelnes Wort ist der Nachname."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if "," in t:
        n, _, v = t.partition(",")
        return n.strip(), v.strip()
    teile = t.split(" ")
    if len(teile) == 1:
        return t, ""
    return teile[-1], " ".join(teile[:-1])


def _aus_absender(zeile: str) -> dict:
    """„Firma · Straße 1 · 12345 Ort“ (Trenner · , | oder –) → Straße, PLZ, Ort, soweit erkennbar."""
    teile = [t.strip() for t in re.split(r"\s*[·|]\s*|\s+[–-]\s+|,\s*", str(zeile or "")) if t.strip()]
    raus = {}
    for t in teile[1:]:
        m = re.fullmatch(r"(\d{4,5})\s+(.+)", t)
        if m and "plz" not in raus:
            raus["plz"], raus["ort"] = m.group(1), m.group(2)
        elif re.search(r"\d", t) and "strasse" not in raus:
            raus["strasse"] = t
    return raus


def _aus_infos(text: str) -> dict:
    raus = {}
    for z in str(text or "").splitlines():
        k, _, w = z.partition(":")
        k, w = k.strip().lower(), w.strip()
        if not w:
            continue
        if k.startswith(("tel", "fon", "phone")) and "telefon" not in raus:
            raus["telefon"] = w
        elif ("mail" in k) and "email" not in raus:
            raus["email"] = w
    return raus


def uebernehmen(cfg: dict) -> bool:
    """Einmal beim Start: vorhandene Angaben (Name, Firma, Absenderzeile, Informationen) nach „Meine Angaben“. → True, wenn geändert.
    Überschreibt nie, was in „Meine Angaben“ schon steht."""
    if cfg.get("ich_uebernommen"):
        return False
    a = angaben(cfg)
    alt = {}
    name = (cfg.get("verfasser_namensliste") or "").strip() or (cfg.get("verfasser") or "").strip()
    if name:
        alt["nachname"], alt["vorname"] = name_teilen(name)
    b = cfg.get("brief") or {}
    if b.get("firma"):
        alt["firma"] = str(b["firma"]).strip()
    alt.update({k: v for k, v in _aus_absender(b.get("absender", "")).items()})
    alt.update(_aus_infos(b.get("infos", "")))
    for k, v in alt.items():
        if v and not a.get(k):
            a[k] = v
    cfg["ich"] = a
    cfg["ich_uebernommen"] = True
    abgeleitet_setzen(cfg)
    return True


def abgeleitet_setzen(cfg: dict) -> None:
    """Abgeleitete Werte nachziehen, die der übrige Code liest (Stempel/Gruß „verfasser“, Ich-Eintrag „verfasser_namensliste“,
    Firma im Briefpapier). Nach jeder Änderung von „Meine Angaben“ aufrufen."""
    a = angaben(cfg)
    cfg["verfasser"] = anzeigename(a)
    cfg["verfasser_namensliste"] = listenname(a)
    b = dict(cfg.get("brief") or {})
    b["firma"] = a["firma"]
    cfg["brief"] = b


def ins_papier(papier: dict, cfg: dict) -> dict:
    """Briefpapier + Meine Angaben → was brief.py/ausgabe.py lesen (firma, absender, infos)."""
    a = angaben(cfg)
    p = dict(papier)
    p["firma"] = a["firma"] or p.get("firma", "")
    p["absender"] = absenderzeile(a) or p.get("absender", "")
    p["infos"] = "\n".join(infos(a)) or p.get("infos", "")
    return p


PLATZHALTER_NAME = re.compile(r"^\s*\[?\s*(ihr|dein|mein)?\s*(name|vorname|nachname|unterschrift)(\s+des\s+(absenders|verfassers))?"
                              r"(\s*,?\s*(funktion|position|firma))?\s*\]?\s*$", re.I)


def gruss_bereinigen(text: str, name: str = "") -> str:
    """Unter dem Gruß setzt die App den Namen aus „Meine Angaben“. Was die KI darunter geschrieben hat — Platzhalter wie
    „[Name des Absenders]“ oder den Namen selbst — fällt weg, damit er nicht doppelt bzw. als Lücke erscheint."""
    zeilen = str(text or "").rstrip().splitlines()
    while zeilen:
        z = zeilen[-1].strip()
        if not z:
            zeilen.pop(); continue
        if PLATZHALTER_NAME.match(z) or (name and z.lower() == name.lower()) or re.fullmatch(r"\[[^\]]*\]", z):
            zeilen.pop(); continue
        break
    return "\n".join(zeilen).rstrip()
