"""Brief auf Briefpapier (Frage des Chefs, Peter 21.12.: „als Vorlage das BSB-Papier“). Im Chat „Schreib einen Brief an …“ → die KI
schreibt Anschrift, Betreff und Text; daraus ein PDF nach DIN 5008 Form B wie der Briefbogen in KAI (pdf-briefbogen.js):
Logo oben rechts mit Linie, Absenderzeile klein über dem Anschriftfeld (45 mm von oben), Block mit Name, Firma, Anschrift, Telefon, E-Mail und Datum
neben bzw. unter der Anschrift, Falz- und Lochmarken, Betreff fett, Text, Gruß mit Name, Fußzeile + „Seite x von y“ auf jeder Seite.
Logo und Fußzeile kommen aus Einstellungen → Protokolle → Briefpapier, Absenderzeile, Informationen und der Name unter dem Gruß aus
Einstellungen → Allgemein → Meine Angaben (0.1.13) — nichts fest eingebaut.
Reine Teile (Auftrag, Antwort zerlegen) ohne Qt; das PDF baut `pdf_erstellen` (reportlab)."""
import re
from datetime import date
from pathlib import Path

SYSTEM = ("Du schreibst einen sachlichen Geschäftsbrief auf Deutsch aus den Angaben des Nutzers. Antworte GENAU in dieser Form:\n"
          "An:\n<Empfänger, je Zeile ein Teil der Anschrift: Firma, Person, Straße Hausnummer, PLZ Ort>\n\n"
          "Betreff: <kurzer Betreff>\n\n<Anrede>,\n\n<Text des Briefes>\n\n<Grußformel>\n\n"
          "Regeln: nur was in den Angaben steht, nichts erfinden — fehlt etwas (Anschrift, Datum, Betrag), schreib es als [ … ] in eckigen "
          "Klammern. Übernimm die Anrede des Nutzers: schreibt er „Hallo Thomas“ oder duzt er, dann „Hallo Thomas,“ und durchgehend du; sonst "
          "„Sehr geehrte …“ und durchgehend Sie. Der Brief endet mit der Grußformel (z. B. „Viele Grüße“): danach nichts mehr, keine Unterschrift, kein Name, kein „Dein …“. Kein Markdown, keine Einleitung wie „Hier ist …“.")


def hat_anschrift(text: str) -> bool:
    """Steht im Text eine Anschrift? (PLZ + Ort oder Straße mit Hausnummer) — fehlt sie, fragt der Chat zuerst danach (0.1.13)."""
    t = str(text or "")
    if re.search(r"\b\d{4,5}\s+[A-ZÄÖÜ][\wäöüß.-]+", t):
        return True
    return bool(re.search(r"(?i)\b[\wäöüß.-]*(stra(ß|ss)e|str\.|weg|platz|allee|gasse|ring|damm|ufer)\s+\d+\s*[a-z]?\b", t))


STRASSE_ZAHLEN = re.compile(r"(?i)([\wäöüß.-]*(?:stra(?:ß|ss)e|str\.|weg|platz|allee|gasse|ring|damm|ufer))\s+(\d[\d\s.,]*\d)(\s*,?\s+)(?-i:(?=[A-ZÄÖÜ][a-zäöüß]))")


def anschrift_richten(text: str) -> str:
    """Diktierte Anschrift: das Diktat reißt Hausnummer und PLZ auseinander („Bergstraße 1234 5,6 Musterort“, 23.12.) → die letzten
    fünf Ziffern sind die PLZ, der Rest die Hausnummer. Saubere Angaben („Weg 12, 12345 Ort“, „Weg 12 8280 Ort“) bleiben unverändert."""
    def neu(m):
        z = m.group(2)
        ziffern = re.sub(r"\D", "", z)
        if re.fullmatch(r"\d{1,4}\s*[, ]\s*\d{4,5}", z) or not 6 <= len(ziffern) <= 9:
            return m.group(0)
        return f"{m.group(1)} {ziffern[:-5]}, {ziffern[-5:]} "
    return STRASSE_ZAHLEN.sub(neu, str(text or ""))


def auftrag(quelle: str, bitte: str, heute: date | None = None) -> list[dict]:
    quelle, bitte = anschrift_richten(quelle), anschrift_richten(bitte)
    d = heute or date.today()
    from .gespraech import WOCHENTAG
    zeit = (f" Heute ist {WOCHENTAG[d.weekday()]}, der {d:%d.%m.%Y}; ein Datum ohne Jahr meint das nächste kommende. "
            "Übernimm ein Datum nur so, wie es in den Angaben des Nutzers steht.")
    inhalt = (quelle + "\n\n" if quelle else "") + "Bitte: " + bitte
    return [{"role": "system", "content": SYSTEM + zeit}, {"role": "user", "content": inhalt}]


ANSCHRIFT_KOPF = re.compile(r"(?i)^\s*(an|empf(ä|ae)nger(in)?|anschrift|adressat)\s*:\s*(.*)$")
BETREFF_KOPF = re.compile(r"(?i)^\s*(betreff|betr\.|subject)\s*:\s*(.*)$")
ANREDE = re.compile(r"(?i)^\s*(sehr\s+geehrte|liebe[rs]?\b|hallo\b|guten\s+tag\b|moin\b|hi\b)")


def _saeubern(antwort: str) -> str:
    """Was ein Modell um den Text herum schreibt: Denk-Teil, Markdown-Zaun, Fettdruck, Überschriften-Rauten."""
    t = re.sub(r"<think>[\s\S]*?</think>", "", str(antwort or ""))
    t = re.sub(r"^```\w*\n?|```\s*$", "", t.strip()).strip()
    t = t.replace("**", "").replace("__", "")
    return "\n".join(re.sub(r"^\s{0,3}#{1,6}\s+", "", z) for z in t.splitlines())


def zerlegen(antwort: str) -> dict:
    """Antwort → {anschrift: [Zeilen], betreff, text}. Fehlt „An:“, bleibt die Anschrift leer (dann als [Anschrift] markiert).
    0.1.14 (Durchsicht 22.12.): auch mit Einleitung davor („Hier ist der Brief:“), „Empfänger:“ statt „An:“, ohne Leerzeile zwischen
    Anschrift und Betreff, Anschrift in einer Zeile mit Kommas, Rauten/Fettdruck."""
    zeilen = _saeubern(antwort).splitlines()
    anschrift, betreff = [], ""
    i = next((k for k, z in enumerate(zeilen[:12]) if ANSCHRIFT_KOPF.match(z)), None)
    if i is not None:
        erste = ANSCHRIFT_KOPF.match(zeilen[i]).group(4).strip()
        if erste:
            anschrift += [x.strip() for x in erste.split(",") if x.strip()] if "," in erste else [erste]
        k = i + 1
        while k < len(zeilen):
            z = zeilen[k].strip()
            if not z:
                if anschrift:
                    break
                k += 1; continue
            if BETREFF_KOPF.match(z) or ANREDE.match(z):
                break
            anschrift.append(z); k += 1
        zeilen = zeilen[k:]
    while zeilen and not zeilen[0].strip():
        zeilen.pop(0)
    j = next((k for k, z in enumerate(zeilen[:6]) if BETREFF_KOPF.match(z)), None)
    if j is not None:
        m = BETREFF_KOPF.match(zeilen[j])
        betreff = m.group(2).strip()
        k = j + 1
        if not betreff:                                    # „Betreff:“ allein, der Betreff steht in der nächsten Zeile
            while k < len(zeilen) and not zeilen[k].strip():
                k += 1
            if k < len(zeilen) and not ANREDE.match(zeilen[k]):
                betreff = zeilen[k].strip(); k += 1
        zeilen = zeilen[k:]
    rest = "\n".join(zeilen).strip()
    # 0.1.14: Unterschrift der KI unter dem Gruß weg („[App]“, „[Dein Name]“, ein Name) — den Namen setzt die App aus Meine Angaben
    absaetze = re.split(r"\n\s*\n", rest)
    if len(absaetze) >= 2 and ist_gruss(absaetze[-2]) and not ist_gruss(absaetze[-1]) and len(absaetze[-1].strip()) <= 40 and absaetze[-1].count("\n") <= 1:
        rest = "\n\n".join(absaetze[:-1]).strip()
    else:
        zz = rest.rstrip().splitlines()
        if len(zz) >= 2 and ist_gruss(zz[-2]) and not ist_gruss(zz[-1]) and len(zz[-1].strip()) <= 40:
            rest = "\n".join(zz[:-1]).rstrip()
    zz = rest.rstrip().splitlines()
    if zz and ist_gruss(zz[-1]):                           # nach DIN 5008 kein Komma hinter der Grußformel
        zz[-1] = zz[-1].rstrip().rstrip(",")
        rest = "\n".join(zz)
    return {"anschrift": anschrift[:6] or ["[Anschrift]"], "betreff": betreff, "text": rest}


# Anrede aus der Bitte: „halllo Thomas“, „Liebe Anna“ — Name groß geschrieben, kein „Hallo Herr/Frau …“ (das bleibt förmlich)
ANREDE_BITTE = re.compile(r"\b([Hh]al+o+|[Ll]iebe[r]?|[Mm]oin|[Hh]i)\s+(?!(?:Herr|Frau|Damen|Team|Kollegen)\b)([A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)?)")


def anrede_gewuenscht(*texte: str) -> str:
    """Hat der Nutzer die Person selbst mit Vornamen angesprochen, gilt diese Anrede auch im Brief (0.1.15) — sonst ""."""
    for t in texte:
        m = ANREDE_BITTE.search(str(t or ""))
        if m:
            wort = "Hallo" if m.group(1).lower().startswith("ha") else m.group(1).capitalize()
            return f"{wort} {m.group(2)},"
    return ""


DEIN_SCHLUSS = re.compile(r"\n\s*((?:Dein|Ihr|Euer)e?[ \t]+[A-ZÄÖÜ][\w.\-]*(?:[ \t]+[A-ZÄÖÜ][\w.\-]*){0,2})[.,!]?\s*$")


def _wort(t: str) -> str:
    return re.sub(r"[^a-zäöüß ]", "", re.sub(r"\s+", " ", t.lower())).strip()


def nachbessern(b: dict, *texte: str) -> dict:
    """Nach dem Zerlegen (0.1.15): Anrede wie vom Nutzer geschrieben (die KI machte aus „Hallo Thomas“ ein „Sehr geehrter Herr Mayer“
    und schrieb darunter weiter mit „du“), und nie ein Brief ohne Grußformel."""
    text, wunsch = str(b.get("text") or ""), anrede_gewuenscht(*texte)
    zeilen = text.splitlines()
    i = next((k for k, z in enumerate(zeilen[:3]) if ANREDE.match(z)), None)
    if wunsch and i is not None and re.match(r"(?i)\s*(sehr\s+geehrte|guten\s+tag)", zeilen[i]):
        zeilen[i] = wunsch; text = "\n".join(zeilen)
    text = re.sub(r"[ \t]*\[[^\]\n]*name[^\]\n]*\]\s*$", "", text, flags=re.I).rstrip()     # „Viele Grüße [Dein Name]“
    # „Deine App“ als Schluss: hat die KI erfunden (23.12.) → weg. Hat der Nutzer „Dein Papa“ selbst gesagt, bleibt es, unter dem Gruß.
    schluss = ""
    m = DEIN_SCHLUSS.search(text)
    if m:
        text = text[:m.start()].rstrip()
        if _wort(m.group(1)) in _wort(" ".join(str(t or "") for t in texte)):
            schluss = "\n" + m.group(1).strip()
    if text and not any(ist_gruss(z) for z in text.splitlines()[-3:]):
        locker = i is not None and not re.match(r"(?i)\s*(sehr\s+geehrte|guten\s+tag)", zeilen[i])
        text += "\n\n" + ("Viele Grüße" if locker else "Mit freundlichen Grüßen")
    return {**b, "text": text + schluss}


def dateiname(b: dict, heute: date | None = None) -> str:
    d = heute or date.today()
    an = re.sub(r"[^\wÄÖÜäöüß]+", "-", (b.get("anschrift") or [""])[0]).strip("-")[:40]
    return f"{d:%Y-%m-%d}_Brief" + (f"_{an}" if an and not an.startswith("Anschrift") else "") + ".pdf"


GRUSS = re.compile(r"(?i)^(mit\s+)?(freundlich\w*|beste\w*|viele\w*|herzlich\w*|sonnig\w*|liebe\w*|kollegial\w*)?\s*gr(ü|ue)(ß|ss)\w*"
                   r"|^hochachtungsvoll|^(mit\s+)?(besten|vielen|bestem|vielem)\s+dank$")     # nicht „Vielen Dank im Voraus“ — das ist Text


def ist_gruss(absatz: str) -> bool:
    """Ist der Absatz die Grußformel („Mit freundlichen Grüßen“ …)? Nur kurze, einzeilige Absätze."""
    a = str(absatz or "").strip().rstrip(",.!")
    return bool(a) and "\n" not in a and len(a) <= 60 and bool(GRUSS.match(a))


def telefon_lesbar(nr: str) -> str:
    """„+49(0)176 …“ → „+49 176 …“: die (0) hinter der Ländervorwahl gehört international nicht dazu. Sonst bleibt die Nummer, wie
    sie eingetragen ist (0.1.14) — nichts wird umgruppiert."""
    return re.sub(r"^(\+\d{1,3})\s*\(0\)\s*", r"\1 ", str(nr or "").strip())


def info_zeilen(infos: list[str]) -> list[tuple[str, str]]:
    """Informationszeilen → (Bezeichnung, Wert) für den zweispaltigen Infoblock (DIN 5008 Form B). Zeilen ohne „:“ → ("", Zeile)."""
    raus = []
    for z in infos:
        k, sep, w = str(z).partition(":")
        if sep and k.strip() and len(k.strip()) <= 22 and w.strip():
            k, w = k.strip(), w.strip()
            if k.lower().startswith(("tel", "fon", "mobil", "handy", "fax")):
                w = telefon_lesbar(w)
            raus.append((k, w))
        else:
            raus.append(("", str(z).strip()))
    return raus


def umbrechen(text: str, passt) -> list[str]:
    """Text in Zeilen teilen, die `passt(zeile)` erfüllen: an Leerzeichen, sonst hinter @ . - _ /, zur Not mitten im Wort."""
    zeilen, rest = [], str(text or "").strip()
    while rest and not passt(rest):
        n = 1
        while n < len(rest) and passt(rest[:n + 1]):
            n += 1
        k = rest.rfind(" ", 0, n + 1)
        if k <= 0:
            k = max((rest.rfind(z, 0, n) + 1 for z in "@.-_/"), default=0) or n
        zeilen.append(rest[:k].strip()); rest = rest[k:].strip()
    return zeilen + ([rest] if rest else [])


def info_block(infos: list[str], absender: str, name: str) -> tuple[list, list]:
    """Infoblock wie auf der Papiervorlage → (Kontaktzeilen [(Text, Schrift, Abstand zur nächsten Zeile in mm)], weitere [(Bezeichnung, Wert)]).
    Firma und Anschrift kommen aus der Absenderzeile „Firma · Straße · PLZ Ort“; steht dort der Name selbst, nicht doppelt."""
    zeilen = info_zeilen(infos)
    person = next((w for k, w in zeilen if k.lower().endswith(("ansprechpartner", "bearbeiter"))), name)
    teile = [t.strip() for t in str(absender or "").split("·") if t.strip()]
    kontakt = [(person, "Helvetica-Bold", 3.4)] if person else []
    if teile and teile[0] != person:
        kontakt.append((teile[0], "Helvetica-Oblique", 3.4))
    if len(teile) > 1:
        kontakt.append((" · ".join(teile[1:]), "Helvetica-Oblique", 3.4))
    weitere = []
    for k, w in zeilen:
        kl = k.lower()
        if kl.endswith(("ansprechpartner", "bearbeiter")):
            continue
        if kl.startswith(("tel", "fon")):
            kontakt.append((f"Tel. {w}", "Helvetica", 2.9))
        elif kl.startswith(("mobil", "handy", "fax")):
            kontakt.append((f"{k} {w}", "Helvetica", 2.9))
        elif kl.startswith(("e-mail", "email", "mail", "web", "internet")):
            kontakt.append((w, "Helvetica", 2.9))
        else:
            weitere.append((k, w))
    return kontakt, weitere


# Maße des Briefs in mm: (Vorgabe, kleinster, größter Wert). Vorgaben nach dem Vorlage-Briefbogen (pdf-briefbogen.js).
MASSE = {"links": (25.0, 18.0, 30.0), "anschrift_tiefer": (0.0, -5.0, 6.0), "unterschrift": (3.5, 0.0, 20.0)}


def pdf_erstellen(b: dict, papier: dict, name: str, ziel: Path, heute: date | None = None) -> Path:
    """Brief → PDF (DIN 5008 Form B). papier = Briefpapier aus den Einstellungen (logo, logo_text, absender, infos, infos_seite,
    fuss, farbe, firma). name = wer unterschreibt (Einstellung „Name“)."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import Frame, PageTemplate, BaseDocTemplate, Paragraph, Spacer, KeepTogether

    d = heute or date.today()
    farbe = colors.HexColor(papier.get("farbe") or "#003669")
    grau = colors.HexColor("#555555")

    def zahl(k):
        try:
            return min(MASSE[k][2], max(MASSE[k][1], float(str(papier.get(k, MASSE[k][0])).replace(",", "."))))
        except ValueError:
            return MASSE[k][0]

    norm = ParagraphStyle("n", fontName="Helvetica", fontSize=10.5, leading=14.5)
    fett = ParagraphStyle("f", parent=norm, fontName="Helvetica-Bold", spaceAfter=10)
    ABSATZ = 3 * mm                     # zwischen zwei Absätzen
    LEERZEILE = norm.leading            # eine Leerzeile: vor dem Gruß (bzw. vor dem Namen ohne Gruß)
    UNTERSCHRIFT = zahl("unterschrift") * mm      # Platz zum Unterschreiben zwischen Gruß und Name
    X0 = zahl("links") * mm                       # linke Kante von Anschrift, Betreff, Text und Fußzeile
    AB = zahl("anschrift_tiefer") * mm            # Anschriftblock (mit Absenderzeile und Informationen) tiefer

    def esc(s):
        return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def luecke(s):            # [ … ] gelb, wie in Protokollen
        return re.sub(r"(\[[^\]]*\])", r'<font backColor="#FFF3B0">\1</font>', esc(s))

    from .ausgabe import fuss_umbrechen
    fuss = fuss_umbrechen(papier.get("fuss"), A4[0] - 20 * mm - X0)
    infos = [z for z in str(papier.get("infos") or "").splitlines() if z.strip()]
    infos = infos + ([f"Datum: {d:%d.%m.%Y}"] if not any(z.lower().startswith("datum") for z in infos) else [])
    if name and not any(z.lower().startswith(("ansprechpartner", "bearbeiter", "ihr ansprechpartner")) for z in infos):
        infos = [f"Ansprechpartner: {name}"] + infos
    infos_links = papier.get("infos_seite") == "links"
    absender = papier.get("absender") or papier.get("firma") or ""
    B, H = A4
    RECHTS = 198 * mm                  # rechte Kante von Logo und Linie wie Papiervorlage
    INFO_PT, INFO_ZEILE = 7.5, 3.4 * mm               # Infoblock: kleiner als der Text, Zeilenabstand wie KAI-Briefbogen
    unten_frei = 14 * mm + 3.6 * mm * len(fuss) + 6 * mm

    def erste_seite(c, _doc):
        logo_und_linie(c)
        # Absenderzeile + Anschrift (Form B: Anschriftfeld ab 45 mm, 85 mm breit, links 20 mm)
        c.setFont("Helvetica", 7.5); c.setFillColor(grau)
        c.drawString(X0, H - 47.4 * mm - AB, absender[:95])
        c.setFillColor(colors.black); c.setFont("Helvetica", 10.5)
        y = H - 60.5 * mm - AB
        for z in b.get("anschrift") or []:
            if re.search(r"\[[^\]]*\]", z):                # Lücke in der Anschrift („[Anschrift]“) gelb wie im Text
                c.saveState(); c.setFillColor(colors.HexColor("#FFF3B0"))
                c.rect(X0 - 0.5 * mm, y - 1.2 * mm, c.stringWidth(z[:60], "Helvetica", 10.5) + 1 * mm, 4.6 * mm, stroke=0, fill=1)
                c.restoreState()
            c.drawString(X0, y, z[:60]); y -= 4.8 * mm
        # Informationen wie auf der Papiervorlage (22.12.): Name, Firma, Anschrift, Tel., E-Mail untereinander ohne
        # Bezeichnungen, darunter mit Abstand Datum und Weiteres zweispaltig; Zeilenabstände aus pdf-briefbogen.js (KAI)
        x, y = (X0, H - 94 * mm) if infos_links else (159 * mm, H - 47.4 * mm - AB)
        rechts_rand = (105 * mm) if infos_links else RECHTS
        c.setFillColor(grau)

        def zeichnen(text, schrift, xx, yy):
            """Text bis zum rechten Rand, zu lange Zeilen umbrechen (auch E-Mail-Adressen) → y der letzten Zeile."""
            platz = rechts_rand - xx
            pt = INFO_PT
            while pt > 7 and c.stringWidth(text, schrift, pt) > platz:
                pt -= 0.25
            c.setFont(schrift, pt)
            for n, teil in enumerate(umbrechen(text, lambda t: c.stringWidth(t, schrift, pt) <= platz)):
                yy -= 2.9 * mm if n else 0
                c.drawString(xx, yy, teil)
            return yy

        kontakt, weitere = info_block(infos, absender, name)
        for text, schrift, abstand in kontakt:
            y = zeichnen(text, schrift, x, y) - abstand * mm
        if not infos_links:
            y = min(y - 7 * mm, H - 75.7 * mm - AB)
        for k, w in weitere:
            if k:
                c.setFont("Helvetica", INFO_PT); c.drawString(x, y, k)
                y = zeichnen(w, "Helvetica", max(x + 22 * mm, x + c.stringWidth(k, "Helvetica", INFO_PT) + 2 * mm), y)
            else:
                y = zeichnen(w, "Helvetica", x, y)
            y -= 3.4 * mm
        marken(c)

    def folgeseite(c, _doc):
        logo_und_linie(c); marken(c)

    def logo_und_linie(c):
        c.saveState()
        oben = H - 12 * mm
        logo = papier.get("logo")
        if logo and Path(logo).is_file():
            try:
                from reportlab.lib.utils import ImageReader
                ir = ImageReader(logo); w, h = ir.getSize(); hoehe = 16 * mm; breite = min(60 * mm, hoehe * w / max(1, h))
                c.drawImage(ir, RECHTS - breite, oben - hoehe, breite, hoehe, mask="auto")
            except Exception:  # noqa: BLE001
                logo = ""
        if not (logo and Path(logo).is_file()) and papier.get("logo_text"):
            c.setFont("Helvetica-Bold", 18); c.setFillColor(farbe); c.drawRightString(RECHTS, oben - 10 * mm, papier["logo_text"][:30])
        c.setStrokeColor(farbe); c.setLineWidth(0.8); c.line(128.4 * mm, oben - 19 * mm, RECHTS, oben - 19 * mm)
        c.restoreState()

    def marken(c):
        c.saveState(); c.setStrokeColor(grau); c.setLineWidth(0.3)
        for y in (H - 105 * mm, H - 210 * mm):
            c.line(4 * mm, y, 8 * mm, y)               # Falzmarken
        c.line(4 * mm, H / 2, 10 * mm, H / 2)          # Lochmarke
        c.restoreState()

    class Nummeriert(rl_canvas.Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k); self._seiten = []

        def showPage(self):
            self._seiten.append(dict(self.__dict__)); self._startPage()

        def save(self):
            n = len(self._seiten)
            for zustand in self._seiten:
                self.__dict__.update(zustand)
                self.saveState(); self.setFont("Helvetica", 7.5); self.setFillColor(grau)
                y = 12 * mm
                for z in reversed(fuss):
                    self.drawString(X0, y, z); y += 3.6 * mm
                self.drawRightString(B - 20 * mm, 12 * mm + 3.6 * mm * max(0, len(fuss) - 1) + 4 * mm if fuss else 12 * mm,
                                     f"Seite {self._pageNumber} von {n}")
                self.restoreState(); super().showPage()
            super().save()

    ziel = Path(ziel)
    doc = BaseDocTemplate(str(ziel), pagesize=A4, title=b.get("betreff") or "Brief", author=name or "")
    oben_erste = (H - 103.4 * mm) if not infos_links else (H - 94 * mm - INFO_ZEILE * (sum(map(len, info_block(infos, absender, name))) + 1) - 4 * mm)
    rahmen1 = Frame(X0, unten_frei, B - 20 * mm - X0, oben_erste - unten_frei, id="e", leftPadding=0, rightPadding=0, topPadding=0)
    rahmen2 = Frame(X0, unten_frei, B - 20 * mm - X0, H - 40 * mm - unten_frei, id="f", leftPadding=0, rightPadding=0, topPadding=0)
    doc.addPageTemplates([PageTemplate("erste", [rahmen1], onPage=erste_seite, autoNextPageTemplate="folge"),
                          PageTemplate("folge", [rahmen2], onPage=folgeseite)])
    from .meine_angaben import gruss_bereinigen
    text = gruss_bereinigen(b.get("text") or "", name)     # Name unter dem Gruß kommt IMMER aus „Meine Angaben“ (0.1.13)
    inhalt = []
    if b.get("betreff"):
        inhalt.append(Paragraph(luecke(b["betreff"]), fett))
    absaetze = [a for a in re.split(r"\n\s*\n", text.strip()) if a.strip()]
    gruss = absaetze.pop() if absaetze and ist_gruss(absaetze[-1]) else ""
    for i, absatz in enumerate(absaetze):
        if i:
            inhalt.append(Spacer(1, ABSATZ))
        inhalt.append(Paragraph(luecke(absatz).replace("\n", "<br/>"), norm))
    # Schluss (0.1.14): vor der Grußformel eine Leerzeile, darunter nur Platz für die Unterschrift (~13 mm), dann der Name;
    # Gruß und Name bleiben zusammen auf einer Seite
    schluss = []
    if gruss:
        schluss += [Spacer(1, LEERZEILE if absaetze else 0), Paragraph(luecke(gruss), norm)]
    if name:
        schluss += [Spacer(1, UNTERSCHRIFT if gruss else LEERZEILE), Paragraph(esc(name), norm)]
    if schluss:
        inhalt.append(KeepTogether(schluss))
    doc.build(inhalt, canvasmaker=Nummeriert)
    return ziel
