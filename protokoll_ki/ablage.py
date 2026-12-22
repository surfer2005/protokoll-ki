"""Ablage wie Hazel — die reinen Regeln (ohne Qt, ohne Modell; überall testbar).

Ablauf je neuer Datei in einem Eingangsordner (ablage_dienst.py ruft das auf):
1. lesen + erkennen (ablage_lesen.py) → Erkennung {art, absender, datum, nummer, betrag, sicher, wie}
2. `entscheiden()`: **Regeln gehen vor** (Wenn … dann ablegen in …, Sicherheit 99 %); nur wo keine Regel passt, entscheidet die KI
   (Zielordner je Art aus `ART_ORDNER`). Neuer Name nach dem Muster, z. B. „{Datum}_{Absender}_{Art}_{Nummer}“.
3. Automatisch ablegen nur, wenn der Eingang auf „Automatisch ablegen“ steht UND die Sicherheit mindestens 80 % ist UND ein Ziel
   feststeht. Sonst (oder im **Testbetrieb** = Schalter aus) wird es ein Vorschlag, der erst nach einem Klick abgelegt wird.
4. `ausfuehren()`: Kopie (Original bleibt im Eingang) oder Verschieben. Bilder werden als PDF abgelegt. Nie wird etwas überschrieben
   (gleicher Name → „ (2)“). Jede Ablage kommt in den Verlauf und lässt sich `rueckgaengig()` machen.
5. Nach einer Korrektur des Ziels schlägt die App eine Regel vor (`regel_aus_korrektur`).
"""
import os
import re
import secrets
import shutil
import unicodedata
from datetime import datetime, time as uhrzeit, timedelta
from pathlib import Path

SCHWELLE = 80                       # ab dieser Sicherheit legt ein automatischer Eingang selbst ab
REGEL_SICHER = 99
ARTEN = ["Rechnung", "Gutschrift", "Mahnung", "Lieferschein", "Angebot", "Auftrag", "Vertrag", "Versicherung", "Bescheid", "Steuer",
         "Kontoauszug", "Personal", "Arzt", "Protokoll", "Bericht", "Präsentation", "Mail", "Brief", "Quittung", "Foto", "Werbung", "Sonstiges"]
# Woran die KI die Arten unterscheidet (0.1.7, Peter 19.12.: Besprechungsprotokolle landeten nicht sauber, Versicherung in drei Ordnern)
ART_HINWEIS = ("Protokoll = Besprechungsprotokoll, Telefonnotiz, Gesprächs-/Aktennotiz, Mail-Notiz. Versicherung = alles einer Versicherung "
               "(Police, Beitrag, Schaden, Schreiben). Steuer = Finanzamt, Steuerbescheid, Steuererklärung, Steuerberater. Bescheid = übrige "
               "Behörden (Genehmigung, Gebühren, Amt). Mahnung = Zahlungserinnerung/Mahnung. Kontoauszug = Bank, Kreditkarte. Personal = "
               "Arbeitsvertrag, Lohn/Gehalt, Bewerbung, Zeugnis, Krankmeldung eines Mitarbeiters. Arzt = Arztbrief, Befund, Rezept, "
               "Arztrechnung. Bericht = Gutachten, Prüfbericht, Auswertung. Präsentation = Folien, Sitzungsunterlagen. Mail = ausgedruckte "
               "E-Mail (oben „E-Mail“ mit Von/An/Datum/Betreff) — außer sie ist selbst eindeutig eine der anderen Arten. "
               "Werbung = Newsletter, Prospekt, Werbeangebot ohne Bezug zu einem Auftrag, Gewinnspiel, Massenmail, und Inhalt ohne "
               "erkennbaren Sinn (0.1.11, Peter 20.12.) — ein Angebot auf eine Anfrage ist Angebot, keine Werbung.")
DATEITYPEN = (".pdf", ".jpg", ".jpeg", ".png", ".heic",              # 0.1.3: dazu Office, Mac (iWork) und Text — s. dokumente_lesen.py
              ".xlsx", ".xlsm", ".xls", ".docx", ".doc", ".rtf", ".odt", ".pages", ".numbers", ".key", ".csv", ".txt",
              ".tif", ".tiff", ".webp", ".gif", ".bmp", ".xml", ".eml", ".msg", ".pptx", ".ppt", ".ods", ".odp", ".html", ".htm", ".md")
BILDER = (".jpg", ".jpeg", ".png", ".heic", ".tif", ".tiff", ".webp", ".gif", ".bmp")
MUSTER = "{Datum}_{Absender}_{Art}_{Nummer}"
BAUSTEINE = ("Datum", "Absender", "Art", "Nummer", "Betrag", "Jahr", "Monat")
# Zielordner je Art, wenn keine Regel passt (in den Einstellungen änderbar).
ART_ORDNER = {"Rechnung": "Rechnungen/{Jahr}/{Absender}", "Gutschrift": "Rechnungen/{Jahr}/{Absender}",
              "Lieferschein": "Lieferscheine/{Jahr}-{Monat}", "Angebot": "Angebote/{Jahr}", "Auftrag": "Aufträge/{Jahr}",
              "Vertrag": "Verträge/{Absender}", "Brief": "Briefe/{Jahr}", "Quittung": "Belege/{Jahr}-{Monat}",
              "Foto": "Fotos/{Jahr}-{Monat}", "Sonstiges": "Sonstiges",
              "Mahnung": "Rechnungen/{Jahr}/{Absender}", "Versicherung": "Versicherungen/{Absender}/{Jahr}",
              "Bescheid": "Bescheide/{Jahr}/{Absender}", "Steuer": "Steuer/{Jahr}", "Kontoauszug": "Bank/{Jahr}-{Monat}",
              "Personal": "Personal/{Jahr}", "Arzt": "Arzt/{Jahr}", "Protokoll": "Protokolle/{Jahr}", "Bericht": "Berichte/{Jahr}",
              "Präsentation": "Präsentationen/{Jahr}", "Mail": "Mails/{Jahr}/{Absender}",
              "Werbung": "Werbung/{Jahr}"}       # nie löschen — ein Fehlgriff der KI bleibt auffindbar (Peter 20.12.)
NACHT_VON, NACHT_BIS = uhrzeit(22, 0), uhrzeit(6, 0)


# ---------- Hilfen ----------
def falten(t: str) -> str:
    t = str(t or "").lower().replace("ß", "ss").replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
    t = unicodedata.normalize("NFKD", t)
    return "".join(c for c in t if not unicodedata.combining(c))


def datum_iso(t: str) -> str:
    """„10.12.2026“ / „2026-12-10“ → „2026-12-10“; sonst ""."""
    t = str(t or "").strip()
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})", t)
    if m:
        j = int(m.group(3)); j = j + 2000 if j < 100 else j
        return f"{j:04d}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t)
    return t if m else ""


def teil(t: str) -> str:
    """Baustein für Dateinamen: „Bootswerft Seeblick GmbH“ → „Bootswerft-Seeblick“ (Rechtsform weg), „R-2026/1234“ → „R-2026-1234“."""
    t = re.sub(r"\b(GmbH|AG|KG|e\.?\s?V\.|mbH|& Co\.?|UG|OHG|GbR|Ltd\.?|Inc\.?)\b", "", str(t or ""))
    t = re.sub(r"[^\wÄÖÜäöüß]+", "-", t).strip("-_")
    return re.sub(r"-{2,}", "-", t)[:40]


def ordner_teil(t: str) -> str:
    """Wie teil(), aber für Ordnernamen lesbar mit Leerzeichen („Bootswerft Seeblick“)."""
    t = re.sub(r"\b(GmbH|AG|KG|e\.?\s?V\.|mbH|& Co\.?|UG|OHG|GbR|Ltd\.?|Inc\.?)\b", "", str(t or ""))
    t = re.sub(r"[/\\:*?\"<>|]+", "-", t)
    return re.sub(r"\s+", " ", t).strip(" .-")[:60]


def werte(erk: dict, heute: datetime | None = None) -> dict:
    d = datum_iso(erk.get("datum")) or (heute or datetime.now()).strftime("%Y-%m-%d")
    return {"Datum": d, "Jahr": d[:4], "Monat": d[5:7], "Absender": erk.get("absender") or "", "Art": erk.get("art") or "",
            "Nummer": erk.get("nummer") or "", "Betrag": erk.get("betrag") or ""}


def bekannt(w) -> bool:
    return bool(str(w or "").strip()) and not str(w).strip().startswith("?")


def dateiname(muster: str, erk: dict, endung: str = ".pdf", heute: datetime | None = None) -> str:
    """Muster → Name. Leere/unbekannte Bausteine fallen samt Trennzeichen weg; ist nichts erkannt: „{Datum}_Scan“."""
    w = werte(erk, heute)
    stuecke = re.split(r"(\{[A-Za-z]+\})", muster or MUSTER)
    raus = []
    for s in stuecke:
        m = re.fullmatch(r"\{([A-Za-z]+)\}", s)
        if m:
            x = w.get(m.group(1), "")
            raus.append(("b", teil(x) if bekannt(x) and m.group(1) not in ("Datum", "Jahr", "Monat") else (x if bekannt(x) else "")))
        else:
            raus.append(("t", s))
    # Trennzeichen nur zwischen zwei vorhandenen Bausteinen
    namen = []
    offen_trenner = ""
    for art, x in raus:
        if art == "t":
            offen_trenner += x
        elif x:
            if namen:
                namen.append(offen_trenner or "_")
            namen.append(x)
            offen_trenner = ""
        else:
            offen_trenner = offen_trenner if namen else ""
    name = "".join(namen)
    if not any(bekannt(erk.get(k)) for k in ("absender", "art", "nummer")) or not name:
        name = f"{w['Datum']}_Scan"
    return name + endung


def ziel_fuellen(muster: str, erk: dict, heute: datetime | None = None) -> str:
    w = werte(erk, heute)
    teile = []
    for t in str(muster or "").split("/"):
        x = re.sub(r"\{([A-Za-z]+)\}", lambda m: ordner_teil(w.get(m.group(1), "")) if bekannt(w.get(m.group(1))) else "", t).strip()
        if x:
            teile.append(x)
    return "/".join(teile)


# ---------- Regeln ----------
FELDER = {"absender": "Absender", "art": "Art", "text": "Text"}


def regel_text(r: dict) -> str:
    feld = FELDER.get(r.get("feld"), r.get("feld"))
    op = "ist" if r.get("op") == "ist" else "enthält"
    return f"{feld} {op} „{r.get('wert', '')}“"


def regel_passt(r: dict, erk: dict, text: str = "") -> bool:
    if r.get("aus"):
        return False
    quelle = text if r.get("feld") == "text" else erk.get(r.get("feld"), "")
    a, b = falten(quelle), falten(r.get("wert", ""))
    if not b:
        return False
    return a.strip() == b.strip() if r.get("op") == "ist" else b in a


def neue_regel(feld: str, wert: str, ziel: str, op: str = "enthaelt", quelle: str = "von Hand") -> dict:
    if feld not in FELDER:
        raise ValueError("unbekanntes Feld")
    if not str(wert).strip() or not str(ziel).strip():
        raise ValueError("Wert und Ziel nötig")
    return {"id": secrets.token_hex(4), "feld": feld, "op": "ist" if op == "ist" else "enthaelt", "wert": str(wert).strip(),
            "ziel": str(ziel).strip().strip("/"), "quelle": quelle}


def regel_aus_korrektur(erk: dict, altes_ziel: str, neues_ziel: str) -> dict | None:
    """Nach „Ziel ändern“ + Ablegen: Vorschlag „Absender enthält X → neues Ziel“ (nur mit bekanntem Absender, nur wenn geändert).
    Konkrete Jahreszahl im Ziel wird zum Baustein {Jahr} (gilt dann auch nächstes Jahr)."""
    if not bekannt(erk.get("absender")) or not neues_ziel or neues_ziel == altes_ziel:
        return None
    w = werte(erk)
    ziel = neues_ziel.replace(f"{w['Jahr']}-{w['Monat']}", "{Jahr}-{Monat}").replace(w["Jahr"], "{Jahr}")
    return neue_regel("absender", ordner_teil(erk["absender"]), ziel, quelle="aus Korrektur")


# ---------- Entscheiden ----------
def entscheiden(datei: str, erk: dict, regeln: list[dict], eingang: dict, muster: str = MUSTER, text: str = "",
                art_ordner: dict | None = None, heute: datetime | None = None) -> dict:
    """→ Vorschlag {datei, erkennung, name, ziel, wie, sicher, automatisch}."""
    suffix = Path(datei).suffix.lower()
    endung = ".pdf" if suffix in BILDER + (".pdf", "") else suffix
    name = dateiname(muster, erk, endung, heute)
    sicher = int(erk.get("sicher") or 0)
    for r in regeln:
        if regel_passt(r, erk, text):
            return {"datei": datei, "erkennung": erk, "name": name, "ziel": ziel_fuellen(r["ziel"], erk, heute),
                    "wie": f"Regel „{regel_text(r)}“", "sicher": REGEL_SICHER, "regel": r.get("id"),
                    "automatisch": bool(eingang.get("auto"))}
    ziel = ""
    art = erk.get("art")
    if bekannt(art):
        ordner = {**ART_ORDNER, **(art_ordner or {})}            # gespeicherte Einstellung ergänzt um neue Arten (0.1.7)
        ziel = ziel_fuellen(ordner.get(art, ART_ORDNER["Sonstiges"]), erk, heute)
    if erk.get("ziel"):                                  # die KI hat einen vorhandenen Ordner genannt
        genannt = str(erk["ziel"]).strip("/")
        # Das eingestellte Muster der Art gilt (Peter 20.12.: Rechnungen nach Firma, Mails nach Absender — die KI hatte für eine Mail
        # von Marcel Nause den vorhandenen Ordner „Mails/2026/Peter Bode“ genannt). Der genannte Ordner zählt nur, wenn das Muster
        # nichts ergibt oder er UNTER dem Ziel des Musters liegt (z. B. ein selbst angelegter Unterordner).
        if not ziel or art == "Sonstiges" or genannt.lower().startswith(ziel.lower() + "/"):
            ziel = genannt
    if not bekannt(art):
        ziel = ""
    wie = erk.get("wie") or "KI"
    auto = bool(eingang.get("auto")) and sicher >= SCHWELLE and bool(ziel)
    if art == "Werbung" and not auto:
        wie = f"vielleicht Werbung – {wie}"
    return {"datei": datei, "erkennung": erk, "name": name, "ziel": ziel, "wie": wie, "sicher": sicher, "automatisch": auto}


def in_nachtfenster(t: datetime) -> bool:
    z = t.time()
    return z >= NACHT_VON or z < NACHT_BIS


def jetzt_lesen(eingang: dict, t: datetime) -> bool:
    return eingang.get("wann") != "nachts" or in_nachtfenster(t)


def naechste_nacht(t: datetime) -> datetime:
    """Wann ein „nur nachts“-Eingang frühestens wieder liest (für einen einzelnen Wecker statt Takt)."""
    if in_nachtfenster(t):
        return t
    return t.replace(hour=NACHT_VON.hour, minute=0, second=0, microsecond=0)


# ---------- Ausführen ----------
def frei(pfad: Path) -> Path:
    """Gibt es den Namen schon, „ (2)“, „ (3)“ … anhängen — nie überschreiben."""
    pfad = Path(pfad)
    if not pfad.exists():
        return pfad
    for i in range(2, 1000):
        p = pfad.with_name(f"{pfad.stem} ({i}){pfad.suffix}")
        if not p.exists():
            return p
    raise OSError("Kein freier Dateiname")


def heic_als_jpg(quelle: Path, ziel: Path) -> Path:
    """iPhone-Foto (HEIC) → JPEG, das reportlab, Word und Pillow lesen können (0.1.14, Durchsicht 22.12.: HEIC-Fotos fehlten im
    Protokoll still). Erst pillow_heif (falls da), sonst am Mac das Bordwerkzeug „sips“. Wirft OSError, wenn beides nicht geht."""
    quelle, ziel = Path(quelle), Path(ziel)
    try:
        import pillow_heif
        from PIL import Image
        pillow_heif.register_heif_opener()
        with Image.open(quelle) as im:
            im.convert("RGB").save(ziel, "JPEG", quality=88)
        return ziel
    except Exception:  # noqa: BLE001
        pass
    import subprocess
    import sys
    if sys.platform == "darwin":
        r = subprocess.run(["sips", "-s", "format", "jpeg", str(quelle), "--out", str(ziel)], capture_output=True, timeout=60)
        if r.returncode == 0 and ziel.is_file():
            return ziel
    raise OSError(f"„{quelle.name}“ (HEIC) lässt sich auf diesem Rechner nicht umwandeln.")


def bild_als_pdf(quelle: Path, ziel: Path) -> None:
    from PIL import Image
    try:
        import pillow_heif  # noqa: F401 — HEIC, falls vorhanden
        pillow_heif.register_heif_opener()
    except Exception:  # noqa: BLE001
        pass
    if Path(quelle).suffix.lower() == ".heic":
        try:
            import pillow_heif  # noqa: F401,F811
        except Exception:  # noqa: BLE001 — ohne pillow_heif liest Pillow kein HEIC: erst umwandeln (Mac: sips)
            import tempfile
            jpg = Path(tempfile.mkdtemp()) / (Path(quelle).stem + ".jpg")
            try:
                return bild_als_pdf(heic_als_jpg(quelle, jpg), ziel)
            finally:
                jpg.unlink(missing_ok=True)
    with Image.open(quelle) as im:
        seiten = []                                   # mehrseitige TIFF (Scanner, Fax): alle Seiten ins PDF, höchstens 200
        try:
            for i in range(min(getattr(im, "n_frames", 1), 200)):
                im.seek(i); seiten.append(im.convert("RGB"))
        except EOFError:
            pass
        seiten = seiten or [im.convert("RGB")]
        seiten[0].save(ziel, "PDF", resolution=150.0, save_all=len(seiten) > 1, append_images=seiten[1:])


def ausfuehren(vorschlag: dict, quelle: Path, ziel_basis: Path, kopie: bool, originale: Path, eingang_name: str = "",
               wer: str = "automatisch", jetzt: datetime | None = None, umwandeln=bild_als_pdf, kaesten=None) -> dict:
    """Ablegen → Verlaufseintrag. Bei „Verschieben“ eines Bildes (das als PDF abgelegt wird) kommt das Original zur Sicherheit nach
    `originale`, damit Rückgängig es wiederherstellen kann."""
    jetzt = jetzt or datetime.now()
    quelle = Path(quelle)
    if not vorschlag.get("ziel"):
        raise ValueError("Kein Zielordner")
    zielordner = Path(ziel_basis) / vorschlag["ziel"]
    zielordner.mkdir(parents=True, exist_ok=True)
    ziel = frei(zielordner / vorschlag["name"])
    gesichert = ""
    from .durchsuchbar import anlegen as durchsuchbar_anlegen
    durchsuchbar = durchsuchbar_anlegen(quelle, ziel, kaesten)      # Bild/PDF ohne Text → mit unsichtbarer Textebene (OCR)
    if durchsuchbar or (quelle.suffix.lower() in BILDER and ziel.suffix.lower() == ".pdf"):
        if not durchsuchbar:
            umwandeln(quelle, ziel)
        if not kopie:
            originale.mkdir(parents=True, exist_ok=True)
            g = frei(Path(originale) / f"{secrets.token_hex(4)}_{quelle.name}")
            shutil.move(str(quelle), str(g))
            gesichert = str(g)
    elif kopie:
        shutil.copy2(quelle, ziel)
    else:
        shutil.move(str(quelle), str(ziel))
    s = vorschlag.get("sicher")
    wie = vorschlag.get("wie", "")
    if wer == "automatisch":
        wie_text = f"automatisch · {wie}" if wie.startswith("Regel") else f"automatisch · KI {s} %"
    else:
        wie_text = f"bestätigt von {wer} · " + (wie if wie.startswith("Regel") else f"KI {s} %")
    return {"id": secrets.token_hex(6), "zeit": jetzt.isoformat(timespec="seconds"), "datei": quelle.name, "quelle": str(quelle),
            "ziel_pfad": str(ziel), "name": ziel.name, "ziel": vorschlag["ziel"], "wie": wie_text, "ein": eingang_name,
            "kopie": bool(kopie), "gesichert": gesichert, "zurueck": False, "erkennung": vorschlag.get("erkennung", {}),
            "pruefsumme": vorschlag.get("pruefsumme", ""), "durchsuchbar": durchsuchbar}


def rueckgaengig(e: dict) -> str:
    """Datei wieder in den Eingang mit altem Namen: Kopie → abgelegte Datei löschen; Verschieben → zurückholen.
    → Pfad im Eingang. Wirft FileNotFoundError, wenn die abgelegte Datei inzwischen fehlt."""
    if e.get("zurueck"):
        return e.get("quelle", "")
    ziel = Path(e["ziel_pfad"])
    quelle = Path(e["quelle"])
    if e.get("kopie"):
        if ziel.exists():
            ziel.unlink()
        e["zurueck"] = True
        return str(quelle)
    zurueck = frei(quelle)
    zurueck.parent.mkdir(parents=True, exist_ok=True)
    if e.get("gesichert"):
        shutil.move(e["gesichert"], str(zurueck))
        if ziel.exists():
            ziel.unlink()
    else:
        if not ziel.exists():
            raise FileNotFoundError(str(ziel))
        shutil.move(str(ziel), str(zurueck))
    e["zurueck"] = True
    return str(zurueck)


# ---------- Fragen im Chat ----------
def heute_text(verlauf: list[dict], vorschlaege: list[dict], heute: datetime | None = None) -> str:
    """„Was ist heute reingekommen?“ (Text wie im Dummy)."""
    tag = (heute or datetime.now()).strftime("%Y-%m-%d")
    selbst = [h for h in verlauf if str(h.get("zeit", "")).startswith(tag) and not h.get("zurueck") and h.get("wie", "").startswith("automatisch")]
    t = (f"Heute im Eingang: {len(vorschlaege)} {'Datei wartet' if len(vorschlaege) == 1 else 'Dateien warten'} auf dich "
         f"(Ablage → Zu prüfen), {len(selbst)} hat die App selbst abgelegt.")
    return t + "".join(f"\n• {h['name']} → {h['ziel']}" for h in selbst)


def suchen(begriff: str, verlauf: list[dict], ziel_basis: Path | None = None, grenze: int = 8) -> list[dict]:
    """„Wo liegt …?“: jedes Wort muss im Dateinamen/Ziel/Absender vorkommen (Umlaute gleich). Erst der Verlauf (mit Erkennung),
    dann die Dateien unter dem Ablageordner. → [{pfad, name, ziel, hinweis}]"""
    fuell = {"von", "vom", "der", "die", "das", "den", "dem", "des", "fuer", "aus", "im", "in", "an", "am", "mit", "und", "ein", "eine",
             "einen", "meine", "meinen", "unsere", "liegt", "wo", "ist"}
    woerter = [falten(w) for w in re.split(r"[\s_\-]+", begriff or "") if len(w) > 1 and falten(w) not in fuell]
    if not woerter:
        return []
    raus, gesehen = [], set()
    for h in verlauf:
        if h.get("zurueck"):
            continue
        erk = h.get("erkennung") or {}
        text = falten(" ".join([h.get("name", ""), h.get("ziel", ""), erk.get("absender", ""), erk.get("art", ""), erk.get("nummer", ""),
                                h.get("text", "")]))                # 0.1.8: auch im Inhalt (Text bzw. Texterkennung)
        if all(w in text for w in woerter) and h["ziel_pfad"] not in gesehen:
            gesehen.add(h["ziel_pfad"])
            hinweis = " · ".join(x for x in (erk.get("art"), erk.get("datum"), erk.get("betrag")) if bekannt(x))
            raus.append({"pfad": h["ziel_pfad"], "name": h["name"], "ziel": h["ziel"], "hinweis": hinweis})
    if ziel_basis and Path(ziel_basis).is_dir() and len(raus) < grenze:
        for wurzel, _ordner, dateien in os.walk(ziel_basis):
            for d in dateien:
                p = os.path.join(wurzel, d)
                if p in gesehen or d.startswith("."):
                    continue
                if all(w in falten(os.path.relpath(p, ziel_basis)) for w in woerter):
                    gesehen.add(p)
                    raus.append({"pfad": p, "name": d, "ziel": os.path.relpath(wurzel, ziel_basis), "hinweis": ""})
                    if len(raus) >= grenze:
                        return raus
    return raus[:grenze]


# ---------- Fristen (0.1.8, Peter 19.12.) ----------
def frist_von(h: dict):
    """Frist eines Verlaufs-/Vorschlagseintrags als date (oder None)."""
    t = str((h.get("erkennung") or {}).get("frist") or "")
    try:
        return datetime.strptime(t, "%d.%m.%Y").date()
    except ValueError:
        return None


def fristen(verlauf: list[dict], vorschlaege: list[dict], heute: datetime | None = None, vergangen_tage: int = 30) -> list[dict]:
    """Alle Dokumente mit Frist (ab vor 30 Tagen) → [{id, frist (date), tage, name, pfad, art, absender, quelle}], früheste zuerst."""
    tag = (heute or datetime.now()).date()
    raus = []
    for quelle, liste in (("abgelegt", verlauf), ("zu prüfen", vorschlaege)):
        for h in liste:
            if h.get("zurueck"):
                continue
            f = frist_von(h)
            if not f or (tag - f).days > vergangen_tage:
                continue
            erk = h.get("erkennung") or {}
            raus.append({"id": h.get("id", ""), "frist": f, "tage": (f - tag).days, "name": h.get("name") or Path(h.get("datei", "")).name,
                         "pfad": h.get("ziel_pfad") or h.get("datei", ""), "art": erk.get("art", ""), "absender": erk.get("absender", ""),
                         "quelle": quelle})
    return sorted(raus, key=lambda x: x["frist"])


def frist_text(f: dict) -> str:
    t = f["tage"]
    wann = "heute" if t == 0 else "morgen" if t == 1 else f"in {t} Tagen" if t > 1 else f"seit {-t} Tagen abgelaufen"
    return f"Frist {f['frist'].strftime('%d.%m.%Y')} ({wann}): {f['art']} {f['absender']} – {f['name']}".replace("  ", " ")


def ics(f: dict) -> str:
    """Ganztägiger Kalendereintrag zur Frist mit Erinnerung 3 Tage vorher (zum Öffnen in Kalender bzw. Outlook)."""
    tag = f["frist"].strftime("%Y%m%d")
    naechster = (f["frist"] + timedelta(days=1)).strftime("%Y%m%d")
    titel = f"Frist: {f['art']} {f['absender']}".strip().replace("\n", " ")
    return ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Protokoll KI//DE\r\nBEGIN:VEVENT\r\n"
            f"UID:{f['id'] or tag}-{secrets.token_hex(3)}@protokoll-ki\r\nDTSTAMP:{datetime.now().strftime('%Y%m%dT%H%M%S')}\r\n"
            f"DTSTART;VALUE=DATE:{tag}\r\nDTEND;VALUE=DATE:{naechster}\r\nSUMMARY:{titel}\r\n"
            f"DESCRIPTION:{f['name']} – {f['pfad']}\r\n"
            "BEGIN:VALARM\r\nTRIGGER:-P3D\r\nACTION:DISPLAY\r\nDESCRIPTION:Frist\r\nEND:VALARM\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
