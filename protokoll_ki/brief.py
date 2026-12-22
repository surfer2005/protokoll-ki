"""Brief auf Briefpapier (Frage des Chefs, Peter 21.12.: „als Vorlage das BSB-Papier“). Im Chat „Schreib einen Brief an …“ → die KI
schreibt Anschrift, Betreff und Text; daraus ein PDF nach DIN 5008 Form B wie der Briefbogen in KAI (pdf-briefbogen.js):
Logo oben rechts mit Linie, Absenderzeile klein über dem Anschriftfeld (45 mm von oben), Informationen (Datum, Ansprechpartner, Telefon …)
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
          "Klammern. Keine Unterschrift und keinen Namen unter den Gruß (setzt die App). Kein Markdown, keine Einleitung wie „Hier ist …“.")


def hat_anschrift(text: str) -> bool:
    """Steht im Text eine Anschrift? (PLZ + Ort oder Straße mit Hausnummer) — fehlt sie, fragt der Chat zuerst danach (0.1.13)."""
    t = str(text or "")
    if re.search(r"\b\d{4,5}\s+[A-ZÄÖÜ][\wäöüß.-]+", t):
        return True
    return bool(re.search(r"(?i)\b[\wäöüß.-]*(stra(ß|ss)e|str\.|weg|platz|allee|gasse|ring|damm|ufer)\s+\d+\s*[a-z]?\b", t))


def auftrag(quelle: str, bitte: str, heute: date | None = None) -> list[dict]:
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
    if len(absaetze) >= 2 and ist_gruss(absaetze[-2]) and len(absaetze[-1].strip()) <= 40 and absaetze[-1].count("\n") <= 1:
        rest = "\n\n".join(absaetze[:-1]).strip()
    else:
        zz = rest.rstrip().splitlines()
        if len(zz) >= 2 and ist_gruss(zz[-2]) and len(zz[-1].strip()) <= 40:
            rest = "\n".join(zz[:-1]).rstrip()
    zz = rest.rstrip().splitlines()
    if zz and ist_gruss(zz[-1]):                           # nach DIN 5008 kein Komma hinter der Grußformel
        zz[-1] = zz[-1].rstrip().rstrip(",")
        rest = "\n".join(zz)
    return {"anschrift": anschrift[:6] or ["[Anschrift]"], "betreff": betreff, "text": rest}


def dateiname(b: dict, heute: date | None = None) -> str:
    d = heute or date.today()
    an = re.sub(r"[^\wÄÖÜäöüß]+", "-", (b.get("anschrift") or [""])[0]).strip("-")[:40]
    return f"{d:%Y-%m-%d}_Brief" + (f"_{an}" if an and not an.startswith("Anschrift") else "") + ".pdf"


GRUSS = re.compile(r"(?i)^(mit\s+)?(freundlich\w*|beste\w*|viele\w*|herzlich\w*|sonnig\w*|liebe\w*|kollegial\w*)?\s*gr(ü|ue)(ß|ss)\w*"
                   r"|^hochachtungsvoll|^(mit\s+)?(besten|vielen)\s+dank")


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
    norm = ParagraphStyle("n", fontName="Helvetica", fontSize=10.5, leading=14.5)
    fett = ParagraphStyle("f", parent=norm, fontName="Helvetica-Bold", spaceAfter=10)
    ABSATZ = 3 * mm                     # zwischen zwei Absätzen
    LEERZEILE = norm.leading            # eine Leerzeile: vor dem Gruß (bzw. vor dem Namen ohne Gruß)
    UNTERSCHRIFT = 8 * mm               # Platz zum Unterschreiben: Grundlinie Gruß → Name ≈ 13 mm

    def esc(s):
        return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def luecke(s):            # [ … ] gelb, wie in Protokollen
        return re.sub(r"(\[[^\]]*\])", r'<font backColor="#FFF3B0">\1</font>', esc(s))

    from .ausgabe import fuss_umbrechen
    fuss = fuss_umbrechen(papier.get("fuss"), A4[0] - 45 * mm)
    infos = [z for z in str(papier.get("infos") or "").splitlines() if z.strip()]
    infos = infos + ([f"Datum: {d:%d.%m.%Y}"] if not any(z.lower().startswith("datum") for z in infos) else [])
    if name and not any(z.lower().startswith(("ansprechpartner", "bearbeiter", "ihr ansprechpartner")) for z in infos):
        infos = [f"Ansprechpartner: {name}"] + infos
    infos_links = papier.get("infos_seite") == "links"
    absender = papier.get("absender") or papier.get("firma") or ""
    B, H = A4
    INFO_PT, INFO_ZEILE = 8, 3.9 * mm               # Infoblock: kleiner als der Text, Zeilenabstand wie KAI-Briefbogen
    unten_frei = 14 * mm + 3.6 * mm * len(fuss) + 6 * mm

    def erste_seite(c, _doc):
        logo_und_linie(c)
        # Absenderzeile + Anschrift (Form B: Anschriftfeld ab 45 mm, 85 mm breit, links 20 mm)
        c.setFont("Helvetica", 7.5); c.setFillColor(grau)
        c.drawString(25 * mm, H - 50 * mm, absender[:95])
        c.setStrokeColor(grau); c.setLineWidth(0.3); c.line(25 * mm, H - 51 * mm, 105 * mm, H - 51 * mm)
        c.setFillColor(colors.black); c.setFont("Helvetica", 10.5)
        y = H - 57 * mm
        for z in b.get("anschrift") or []:
            if re.search(r"\[[^\]]*\]", z):                # Lücke in der Anschrift („[Anschrift]“) gelb wie im Text
                c.saveState(); c.setFillColor(colors.HexColor("#FFF3B0"))
                c.rect(24.5 * mm, y - 1.2 * mm, c.stringWidth(z[:60], "Helvetica", 10.5) + 1 * mm, 4.6 * mm, stroke=0, fill=1)
                c.restoreState()
            c.drawString(25 * mm, y, z[:60]); y -= 4.8 * mm
        # Informationen (0.1.14, DIN 5008 Form B): Bezeichnungen links in einer Spalte, Werte bündig in der zweiten, kleine Schrift;
        # rechts neben der Anschrift mit der Oberkante der Rücksendeangabe bündig, sonst links unter dem Anschriftfeld
        x, y = (25 * mm, H - 94 * mm) if infos_links else (125 * mm, H - 50 * mm)
        rechts_rand = (105 * mm) if infos_links else (B - 20 * mm)
        zeilen = info_zeilen(infos)
        bez_breite = max((c.stringWidth(k + ":", "Helvetica", INFO_PT) for k, _w in zeilen if k), default=0)
        x_wert = x + bez_breite + 3 * mm
        c.setFillColor(grau)
        for k, w in zeilen:
            if k:
                c.setFont("Helvetica", INFO_PT); c.drawString(x, y, k + ":")
                platz, pt = rechts_rand - x_wert, INFO_PT
                while pt > 6.5 and c.stringWidth(w, "Helvetica", pt) > platz:
                    pt -= 0.25
                c.setFont("Helvetica", pt); c.drawString(x_wert, y, w)
            else:
                c.setFont("Helvetica", INFO_PT); c.drawString(x, y, w[:70])
            y -= INFO_ZEILE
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
                c.drawImage(ir, B - 20 * mm - breite, oben - hoehe, breite, hoehe, mask="auto")
            except Exception:  # noqa: BLE001
                logo = ""
        if not (logo and Path(logo).is_file()) and papier.get("logo_text"):
            c.setFont("Helvetica-Bold", 18); c.setFillColor(farbe); c.drawRightString(B - 20 * mm, oben - 10 * mm, papier["logo_text"][:30])
        c.setStrokeColor(farbe); c.setLineWidth(0.8); c.line(20 * mm, oben - 19 * mm, B - 20 * mm, oben - 19 * mm)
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
                    self.drawString(25 * mm, y, z); y += 3.6 * mm
                self.drawRightString(B - 20 * mm, 12 * mm + 3.6 * mm * max(0, len(fuss) - 1) + 4 * mm if fuss else 12 * mm,
                                     f"Seite {self._pageNumber} von {n}")
                self.restoreState(); super().showPage()
            super().save()

    ziel = Path(ziel)
    doc = BaseDocTemplate(str(ziel), pagesize=A4, title=b.get("betreff") or "Brief", author=name or "")
    oben_erste = (H - 103.4 * mm) if not infos_links else (H - 94 * mm - INFO_ZEILE * len(infos) - 4 * mm)
    rahmen1 = Frame(25 * mm, unten_frei, B - 45 * mm, oben_erste - unten_frei, id="e", leftPadding=0, rightPadding=0, topPadding=0)
    rahmen2 = Frame(25 * mm, unten_frei, B - 45 * mm, H - 40 * mm - unten_frei, id="f", leftPadding=0, rightPadding=0, topPadding=0)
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
