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


def zerlegen(antwort: str) -> dict:
    """Antwort → {anschrift: [Zeilen], betreff, text}. Fehlt „An:“, bleibt die Anschrift leer (dann als [Anschrift] markiert)."""
    t = re.sub(r"^```\w*\n?|```$", "", str(antwort or "").strip()).strip()
    t = t.replace("**", "")
    anschrift, betreff, rest = [], "", t
    m = re.match(r"(?is)^\s*an\s*:\s*\n?(.*?)\n\s*\n(.*)$", t)
    if m:
        anschrift = [z.strip() for z in m.group(1).splitlines() if z.strip()][:6]
        rest = m.group(2).strip()
    m = re.match(r"(?is)^\s*betreff\s*:\s*(.+?)\s*\n(.*)$", rest)
    if m:
        betreff, rest = m.group(1).strip(), m.group(2).strip()
    return {"anschrift": anschrift or ["[Anschrift]"], "betreff": betreff, "text": rest}


def dateiname(b: dict, heute: date | None = None) -> str:
    d = heute or date.today()
    an = re.sub(r"[^\wÄÖÜäöüß]+", "-", (b.get("anschrift") or [""])[0]).strip("-")[:40]
    return f"{d:%Y-%m-%d}_Brief" + (f"_{an}" if an and not an.startswith("Anschrift") else "") + ".pdf"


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

    def esc(s):
        return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def luecke(s):            # [ … ] gelb, wie in Protokollen
        return re.sub(r"(\[[^\]]*\])", r'<font backColor="#FFF3B0">\1</font>', esc(s))

    fuss = [z for z in str(papier.get("fuss") or "").splitlines() if z.strip()]
    infos = [z for z in str(papier.get("infos") or "").splitlines() if z.strip()]
    infos = infos + ([f"Datum: {d:%d.%m.%Y}"] if not any(z.lower().startswith("datum") for z in infos) else [])
    if name and not any(z.lower().startswith(("ansprechpartner", "bearbeiter", "ihr ansprechpartner")) for z in infos):
        infos = [f"Ansprechpartner: {name}"] + infos
    infos_links = papier.get("infos_seite") == "links"
    absender = papier.get("absender") or papier.get("firma") or ""
    B, H = A4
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
            c.drawString(25 * mm, y, z[:60]); y -= 4.8 * mm
        # Informationen: rechts neben der Anschrift (DIN 5008) oder links unter dem Anschriftfeld
        c.setFont("Helvetica", 8.5); c.setFillColor(grau)
        x, y = (25 * mm, H - 94 * mm) if infos_links else (125 * mm, H - 50 * mm)
        for z in infos:
            c.drawString(x, y, z[:60]); y -= 4 * mm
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
                    self.drawString(25 * mm, y, z[:160]); y += 3.6 * mm
                self.drawRightString(B - 20 * mm, 12 * mm + 3.6 * mm * max(0, len(fuss) - 1) + 4 * mm if fuss else 12 * mm,
                                     f"Seite {self._pageNumber} von {n}")
                self.restoreState(); super().showPage()
            super().save()

    ziel = Path(ziel)
    doc = BaseDocTemplate(str(ziel), pagesize=A4, title=b.get("betreff") or "Brief", author=name or "")
    oben_erste = (H - 103.4 * mm) if not infos_links else (H - 94 * mm - 4 * mm * len(infos) - 4 * mm)
    rahmen1 = Frame(25 * mm, unten_frei, B - 45 * mm, oben_erste - unten_frei, id="e", leftPadding=0, rightPadding=0, topPadding=0)
    rahmen2 = Frame(25 * mm, unten_frei, B - 45 * mm, H - 40 * mm - unten_frei, id="f", leftPadding=0, rightPadding=0, topPadding=0)
    doc.addPageTemplates([PageTemplate("erste", [rahmen1], onPage=erste_seite, autoNextPageTemplate="folge"),
                          PageTemplate("folge", [rahmen2], onPage=folgeseite)])
    from .meine_angaben import gruss_bereinigen
    text = gruss_bereinigen(b.get("text") or "", name)     # Name unter dem Gruß kommt IMMER aus „Meine Angaben“ (0.1.13)
    inhalt = []
    if b.get("betreff"):
        inhalt.append(Paragraph(luecke(b["betreff"]), fett))
    for absatz in re.split(r"\n\s*\n", text.strip()):
        inhalt.append(Paragraph(luecke(absatz).replace("\n", "<br/>"), norm)); inhalt.append(Spacer(1, 3 * mm))
    if name:
        inhalt.append(KeepTogether([Spacer(1, 10 * mm), Paragraph(esc(name), norm)]))
    doc.build(inhalt, canvasmaker=Nummeriert)
    return ziel
