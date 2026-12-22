"""Ablage: Datei lesen und erkennen.

Lesen: PDF mit Textebene → Text direkt (pdfium); PDF ohne Text und Bilder → Apples Texterkennung (Vision, auf diesem Mac).
Erkennen: das Antwortmodell bekommt den Text und gibt JSON zurück {art, absender, datum, nummer, betrag, sicher, wie, ziel}.
Ist kein Modell bereit, gibt `regeln_erkennen()` eine vorsichtige Erkennung aus festen Mustern (Sicherheit höchstens 60 % → nie
automatisch, nur Vorschlag). Regeln des Nutzers gehen ohnehin vor (ablage.entscheiden)."""
import json
import re
from pathlib import Path

from .ablage import ART_HINWEIS, ARTEN, BILDER
from .entwurf import json_finden

MAX_TEXT = 6000
ART_WOERTER = [("Gutschrift", r"gutschrift"), ("Rechnung", r"rechnung(?!s?adresse)|invoice"), ("Lieferschein", r"lieferschein"),
               ("Angebot", r"\bangebot\b"), ("Auftrag", r"auftragsbest[äa]tigung|\bauftrag\b"),
               ("Vertrag", r"\bvertrag\b|wartungsvertrag|vereinbarung"), ("Quittung", r"quittung|kassenbon|\bbeleg\b|bon-nr")]


def pdf_text(pfad: Path, seiten: int = 3) -> str:
    import pypdfium2 as pdfium
    from .seite import PDFIUM_SPERRE
    with PDFIUM_SPERRE:
        doc = pdfium.PdfDocument(str(pfad))
        try:
            teile = []
            for i in range(min(len(doc), seiten)):
                tp = doc[i].get_textpage()
                teile.append(tp.get_text_range())
            return "\n".join(teile)
        finally:
            doc.close()


def pdf_seiten_png(pfad: Path, seiten: int = 2) -> list[bytes]:
    import io
    import pypdfium2 as pdfium
    from .seite import PDFIUM_SPERRE
    raus = []
    with PDFIUM_SPERRE:
        doc = pdfium.PdfDocument(str(pfad))
        try:
            for i in range(min(len(doc), seiten)):
                b = doc[i].render(scale=2).to_pil()
                buf = io.BytesIO(); b.save(buf, "PNG"); raus.append(buf.getvalue())
        finally:
            doc.close()
    return raus


def text_lesen(pfad: Path, ocr=None) -> str:
    """Text der Datei. `ocr(png_bytes) -> str` (Vision); ohne ocr nur die Textebene."""
    pfad = Path(pfad)
    if pfad.suffix.lower() == ".pdf":
        try:
            t = pdf_text(pfad)
        except Exception:  # noqa: BLE001
            t = ""
        if len(t.strip()) >= 30 or ocr is None:
            return t
        try:
            return "\n".join(ocr(p) for p in pdf_seiten_png(pfad))
        except Exception:  # noqa: BLE001
            return t
    from . import dokumente_lesen
    if pfad.suffix.lower() in dokumente_lesen.ENDUNGEN:
        return dokumente_lesen.text(pfad, ocr, pdf_text)
    if pfad.suffix.lower() in BILDER and ocr is not None:
        try:
            import io
            from PIL import Image
            with Image.open(pfad) as im:
                buf = io.BytesIO(); im.convert("RGB").save(buf, "PNG")
            return ocr(buf.getvalue())
        except Exception:  # noqa: BLE001
            return ""
    return ""


def regeln_erkennen(text: str) -> dict:
    """Vorsichtige Erkennung ohne Modell."""
    t = str(text or "")
    tl = t.lower()
    art = "?"
    for name, muster in ART_WOERTER:
        if re.search(muster, tl):
            art = name
            break
    datum = ""
    m = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(20\d{2})\b", t)
    if m:
        datum = f"{int(m.group(1)):02d}.{int(m.group(2)):02d}.{m.group(3)}"
    nummer = ""
    m = re.search(r"(?:rechnungs|liefer(?:schein)?|beleg|auftrags|angebots|vertrags)?[- ]?(?:nr|nummer)\.?:?\s*([A-Z0-9][A-Z0-9\-/ ]{2,20})", t,
                  re.I)
    if m:
        nummer = m.group(1).strip().split("  ")[0].strip()
    betrag = ""
    m = re.search(r"(?:gesamt|summe|endbetrag|zu zahlen|total)[^\d\n]{0,30}(\d{1,3}(?:\.\d{3})*,\d{2})\s*(?:€|eur)", tl)
    if m:
        betrag = m.group(1) + " €"
    absender = ""
    for z in t.splitlines():
        z = z.strip()
        if len(z) >= 4 and not re.search(r"\d{4,}|rechnung|lieferschein|seite|datum", z, re.I):
            absender = z[:60]
            break
    sicher = 30 + (15 if art != "?" else 0) + (10 if datum else 0) + (5 if nummer else 0)
    return {"art": art, "absender": absender or "?", "datum": datum or "?", "nummer": nummer, "betrag": betrag,
            "sicher": min(sicher, 60), "wie": "ohne Modell: feste Muster – bitte prüfen"}


def anweisung(ordner: list[str]) -> str:
    vorhanden = ", ".join(ordner[:60]) or "keine"
    return ("Du ordnest eingescannte Dokumente. Gib NUR JSON zurück: "
            '{"art": "…", "absender": "…", "datum": "TT.MM.JJJJ", "nummer": "…", "betrag": "1.234,56 €", "sicher": 0-100, '
            '"wie": "kurze Begründung", "ziel": "vorhandener Unterordner oder leer", "frist": "TT.MM.JJJJ oder leer"}. '
            "frist = Datum, bis zu dem etwas zu tun ist (Zahlungsziel, fällig am, Einspruchs-/Widerspruchsfrist, Abgabe bis) — nur wenn es "
            "im Text steht, sonst leer. "
            f"art ist genau eines von: {', '.join(ARTEN)}. {ART_HINWEIS} absender = Firma/Person, von der das Dokument kommt (nicht der Empfänger). "
            "Was nicht sicher lesbar ist, als \"?\" angeben; nichts erfinden. sicher = wie sicher du dir bei art, absender und datum "
            f"bist (Handschrift/kaum lesbar → unter 60). Vorhandene Unterordner der Ablage: {vorhanden}.")


def ki_erkennen(text: str, json_fragen, ordner: list[str]) -> dict:
    """json_fragen(system, text) → Antwort des Modells (engine.Engine.json_fragen)."""
    text = str(text or "").replace("\x00", " ").encode("utf-8", "ignore").decode("utf-8")     # halbe Sonderzeichen lehnt das Modell ab
    try:
        roh = json_fragen(anweisung(ordner), "Dokumenttext:\n" + text[:MAX_TEXT])
    except Exception:  # noqa: BLE001 — 0.1.15: ein zweiter, kurzer Anlauf (weniger Text, wenige Ordner), bevor nur feste Muster gelten
        import time
        time.sleep(2)
        roh = json_fragen(anweisung(ordner[:15]), "Dokumenttext:\n" + text[:2000])
    d = json_finden(roh) or {}
    art = str(d.get("art") or "?").strip()
    if art not in ARTEN:
        art = next((a for a in ARTEN if a.lower() == art.lower()), "?")
    try:
        sicher = max(0, min(100, int(float(d.get("sicher") or 0))))
    except (TypeError, ValueError):
        sicher = 0
    if art == "?":
        sicher = min(sicher, 50)
    ziel = str(d.get("ziel") or "").strip().strip("/")
    if ziel and ziel not in ordner:
        ziel = ""                      # nur vorhandene Ordner — sonst gilt die Vorgabe je Art
    return {"art": art, "absender": str(d.get("absender") or "?").strip(), "datum": str(d.get("datum") or "?").strip(),
            "nummer": str(d.get("nummer") or "").strip().strip("?"), "betrag": str(d.get("betrag") or "").strip().strip("?"),
            "sicher": sicher, "wie": "KI: " + str(d.get("wie") or "Inhalt gelesen")[:140], "ziel": ziel,
            "frist": frist_datum(d.get("frist"))}


def grund_lesbar(ex: BaseException) -> str:
    """Grund in einem Satz (vorher stand nur „EngineFehler“ da)."""
    t = str(ex)
    if re.search(r"(?i)memory|speicher|compute error|failed to decode|kIOGPU", t):
        return "zu wenig Arbeitsspeicher auf dem Mac"
    if re.search(r"(?i)loading model|\(503\)", t):
        return "es wird noch geladen"
    if re.search(r"(?i)context|exceed", t):
        return "der Text ist zu lang"
    if "antwortet nicht" in t or "beendet" in t:
        return "das Rechenprogramm läuft nicht"
    return re.sub(r"\s+", " ", t)[:140] or ex.__class__.__name__


def frist_datum(roh) -> str:
    """„TT.MM.JJJJ“ (auch T.M.JJ, JJJJ-MM-TT) → „TT.MM.JJJJ“, sonst „“."""
    import re as _re
    from datetime import date
    t = str(roh or "").strip()
    m = _re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})", t) or None
    try:
        if m:
            j = int(m.group(3)); j += 2000 if j < 100 else 0
            return date(j, int(m.group(2)), int(m.group(1))).strftime("%d.%m.%Y")
        m = _re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).strftime("%d.%m.%Y")
    except ValueError:
        return ""
    return ""


def unterordner(basis: Path, tiefe: int = 3, grenze: int = 200) -> list[str]:
    raus = []
    basis = Path(basis)
    if not basis.is_dir():
        return raus
    for p in sorted(basis.rglob("*")):
        if p.is_dir() and not any(x.startswith(".") for x in p.relative_to(basis).parts):
            rel = p.relative_to(basis).as_posix()
            if rel.count("/") < tiefe:
                raus.append(rel)
                if len(raus) >= grenze:
                    break
    return raus


SICHER_AB = 80                   # wie ablage.SCHWELLE: darunter gilt die KI als unsicher
_DATEIWORT_WEG = {"sepa", "mandat", "lastschrift", "rechnung", "gutschrift", "vertrag", "angebot", "auftrag", "lieferschein", "brief",
                  "kopie", "scan", "dokument", "anlage", "beleg", "protokoll", "kuendigung", "kündigung", "mahnung", "bestellung",
                  "quittung", "antrag", "formular", "unterschrieben", "neu", "alt", "final", "entwurf", "img", "image", "pdf", "besprechung", "notiz", "termin", "unterlagen", "info",
                  "gescannt", "gescanntes", "gescannte", "foto", "bild", "datei", "seite", "document", "scanned"}


def _falten(t: str) -> str:
    t = str(t or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    t = re.sub(r"\b(gmbh|ag|kg|ohg|ug|e\.?\s?v\.?|mbh|co|haftungsbeschraenkt)\b", " ", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def ist_eigen(absender: str, eigene: list[str]) -> bool:
    """Ist der erkannte Absender die eigene Firma bzw. man selbst (aus „Meine Angaben“)? Dann ist er nie der Partner."""
    a = _falten(absender)
    if not a:
        return False
    for e in eigene or []:
        f = _falten(e)
        if f and (a == f or (len(f) >= 6 and (f in a or a in f))):
            return True
    return False


def name_aus_dateiname(pfad) -> str:
    """Partner aus dem Dateinamen, z. B. „Sepa Max LP 618 XY.pdf“ → „Max“: Wörter ohne Ziffern, ab 3 Buchstaben, groß geschrieben,
    keine Dokumentart. Mehrere solche Wörter → zusammen (höchstens drei)."""
    stamm = Path(str(pfad)).stem
    woerter = [w for w in re.split(r"[\s_\-.,()]+", stamm) if w]
    raus = []
    for w in woerter:
        if re.search(r"\d", w) or len(w) < 3 or w.lower() in _DATEIWORT_WEG:
            continue
        if not w[0].isupper() or (w.isupper() and len(w) <= 3):
            continue
        raus.append(w)
    return " ".join(raus[:3])


def absender_pruefen(erk: dict, pfad, eigene: list[str] | None = None) -> dict:
    """Nach dem Lesen (0.1.13): die eigene Firma ist nie der Partner; ist die KI unsicher oder der Absender unbekannt, zählt ein Name
    aus dem Dateinamen."""
    e = dict(erk)
    ab = str(e.get("absender") or "").strip()
    eigen = ist_eigen(ab, eigene or [])
    aus_datei = name_aus_dateiname(pfad)
    if aus_datei and ist_eigen(aus_datei, eigene or []):
        aus_datei = ""
    unsicher = int(e.get("sicher") or 0) < SICHER_AB or ab in ("", "?")
    if eigen or (unsicher and aus_datei):
        if aus_datei:
            e["absender"] = aus_datei
            e["wie"] = (e.get("wie") or "") + (" · eigene Firma ist nicht der Partner" if eigen else "") + f" · Partner aus dem Dateinamen: {aus_datei}"
        else:
            e["absender"] = "?"
            e["sicher"] = min(int(e.get("sicher") or 0), 50)
            e["wie"] = (e.get("wie") or "") + " · eigene Firma ist nicht der Partner"
    return e


def erkennen(pfad: Path, json_fragen=None, ocr=None, ziel_basis: Path | None = None, eigene: list[str] | None = None) -> tuple[dict, str]:
    """→ (Erkennung, Text). Ohne Modell (json_fragen None oder Fehler) die vorsichtige Erkennung. eigene = Firma/Name aus „Meine
    Angaben“ — nie als Partner (absender_pruefen)."""
    erk, text = _erkennen(pfad, json_fragen, ocr, ziel_basis)
    return absender_pruefen(erk, pfad, eigene), text


def _erkennen(pfad: Path, json_fragen=None, ocr=None, ziel_basis: Path | None = None) -> tuple[dict, str]:
    text = text_lesen(pfad, ocr)
    if not text.strip():
        return ({"art": "?", "absender": "?", "datum": "?", "nummer": "", "betrag": "", "sicher": 20,
                 "wie": "kein Text lesbar – bitte selbst zuordnen"}, "")
    if json_fragen is not None:
        try:
            return ki_erkennen(text, json_fragen, unterordner(ziel_basis) if ziel_basis else []), text
        except Exception as ex:  # noqa: BLE001
            e = regeln_erkennen(text)
            from .fehlerprotokoll import ausnahme
            ausnahme(f"Ablage: {Path(pfad).name}", ex)
            e["wie"] = f"Das Modell hat nicht geantwortet – {grund_lesbar(ex)}. Nur feste Muster, bitte „Noch einmal lesen“ oder selbst zuordnen"
            e["modell_fehlt"] = True
            return e, text
    return regeln_erkennen(text), text


def json_text(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False)
