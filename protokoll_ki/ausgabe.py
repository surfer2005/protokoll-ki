"""PDF und Word aus einem Blatt — mit eigenem Briefpapier (Logo oben rechts, Firma als Absenderzeile, Farbe der Tabellenköpfe,
Fußzeile auf jeder Seite mit „Seite x von y“). Aufbau wie das Blatt im Klick-Dummy „Protokoll KI“.

PDF mit reportlab (BSD), Word mit python-docx (MIT). Speicherort: speicherort.ziel_ordner(); nie überschreiben (… (2).pdf).
"""
import re
from pathlib import Path

from .protokolle import dateiname, datum_de
from .vorlagen import ist_luecke

ORTE = {"ablage": ("In der Ablage", ""),                       # Protokolle/Jahr und Briefe/Jahr wie eingehende Dokumente (0.1.15)
        "lokal": ("Auf diesem Mac", "~/Documents/Protokolle"),
        "netz": ("Netzlaufwerk", "smb://server/Freigabe/Protokolle"),
        "icloud": ("iCloud Drive", "~/Library/Mobile Documents/com~apple~CloudDocs/Protokolle"),
        "onedrive": ("OneDrive / SharePoint", "~/Library/CloudStorage/OneDrive-Firma/Protokolle")}
FARBEN = ["#1F3A5F", "#003669", "#0B6E4F", "#8A1C1C", "#4B4B4B"]
VORGABE_BRIEF = {"firma": "", "fuss": "", "farbe": FARBEN[0], "logo": "", "logo_text": "",
                 "absender": "", "infos": "", "infos_seite": "rechts",
                 "links": 25.0, "anschrift_tiefer": 0.0, "unterschrift": 3.5}     # Maße in mm: brief.MASSE; Brief (brief.py): Absenderzeile, Informationen


class SpeicherFehler(Exception):
    pass


ERLAUBNIS = ("macOS erlaubt der App das Schreiben in diesen Ordner nicht. Bitte unter Systemeinstellungen → Datenschutz & Sicherheit → "
             "Dateien und Ordner bei „Protokoll KI“ den Ordner (z. B. „Dokumente“) einschalten — oder unter Einstellungen → Speicherort "
             "einen anderen Ordner wählen.")


def _grund(ex: OSError) -> str:
    """Schreibfehler verständlich: fehlende Erlaubnis (macOS-Datenschutz bzw. Rechte) mit dem Weg zur Einstellung."""
    import errno
    if isinstance(ex, PermissionError) or getattr(ex, "errno", None) in (errno.EPERM, errno.EACCES):
        return f"{ERLAUBNIS} (Technisch: {ex})"
    return str(ex)


def ziel_ordner(pfad: str) -> Path:
    """Speicherort aus den Einstellungen → Ordner. Netzlaufwerk „smb://server/Freigabe/…“ muss im Finder verbunden sein
    (liegt dann unter /Volumes/Freigabe/…). Cloud: der Ordner, den iCloud/OneDrive auf dem Mac einbindet."""
    from .ablage_dienst import pfad_aufloesen
    if not str(pfad or "").strip():
        raise SpeicherFehler("Kein Speicherort eingetragen — bitte unter Einstellungen → Speicherort einen Ordner wählen.")
    p = pfad_aufloesen(pfad)
    if not p.is_absolute():
        raise SpeicherFehler(f"Speicherort „{pfad}“ ist kein vollständiger Ordnerpfad — bitte unter Einstellungen → Speicherort neu wählen.")
    if str(pfad).startswith("smb://") and not (len(p.parts) > 2 and Path("/Volumes", p.parts[2]).is_dir()):
        raise SpeicherFehler("Das Netzlaufwerk ist nicht verbunden — im Finder mit „Gehe zu → Mit Server verbinden …“ öffnen.")
    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError as ex:
        raise SpeicherFehler(f"Speicherort nicht beschreibbar: {_grund(ex)}") from ex
    return p


def fuss_umbrechen(text: str, breite_pt: float, schrift: str = "Helvetica", groesse: float = 7.5) -> list[str]:
    """Fußzeile → Zeilen, die in die Breite passen (an Wortgrenzen umbrochen). 0.1.14 (Durchsicht 22.12.): vorher wurde eine lange Zeile
    (Bank, Handelsregister, USt-IdNr. …) nach 150 Zeichen abgeschnitten und lief in „Seite x von y“ hinein."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    raus = []
    for zeile in str(text or "").splitlines():
        zeile = zeile.strip()
        if not zeile:
            continue
        aktuell = ""
        for wort in zeile.split(" "):
            probe = f"{aktuell} {wort}".strip()
            if aktuell and stringWidth(probe, schrift, groesse) > breite_pt:
                raus.append(aktuell); aktuell = wort
            else:
                aktuell = probe
            while stringWidth(aktuell, schrift, groesse) > breite_pt and len(aktuell) > 1:     # ein einzelnes überlanges Wort
                n = len(aktuell)
                while n > 1 and stringWidth(aktuell[:n], schrift, groesse) > breite_pt:
                    n -= 1
                raus.append(aktuell[:n]); aktuell = aktuell[n:]
        if aktuell:
            raus.append(aktuell)
    return raus


def _frei(p: Path) -> Path:
    from .ablage import frei
    return frei(p)


def _farbe(hexwert: str):
    from reportlab.lib import colors
    try:
        return colors.HexColor(hexwert or FARBEN[0])
    except Exception:  # noqa: BLE001
        return colors.HexColor(FARBEN[0])


def zeilen_fuer(abschnitt: dict, wert) -> tuple[list[str], list[list[str]]]:
    """Abschnitt → (Kopf, Zeilen) als Text für Tabellen (Felder = „Angabe | Inhalt“)."""
    if abschnitt["art"] == "felder":
        return ["Angabe", "Inhalt"], [[f, (wert or {}).get(f, "")] for f in abschnitt["felder"]]
    if abschnitt["art"] == "tabelle":
        sp = abschnitt["spalten"]
        zeilen = []
        for z in wert or []:
            r = []
            for s in sp:
                if s == abschnitt.get("foto_spalte"):
                    n = len(z.get("_fotos") or [])
                    r.append(f"{n} Foto{'s' if n != 1 else ''}" if n else (z.get(s) or "–"))
                else:
                    r.append(z.get(s, ""))
            zeilen.append(r)
        return sp, zeilen
    return [], []


def pdf_erstellen(p: dict, v: dict, brief: dict, ziel: Path) -> Path:
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    brief = {**VORGABE_BRIEF, **(brief or {})}
    farbe = _farbe(brief["farbe"])
    st = getSampleStyleSheet()
    norm = ParagraphStyle("n", parent=st["Normal"], fontName="Helvetica", fontSize=9.5, leading=12.5)
    klein = ParagraphStyle("k", parent=norm, fontSize=8, textColor=colors.HexColor("#555555"))
    h_vor = ParagraphStyle("hv", parent=norm, fontName="Helvetica-Bold", fontSize=15, leading=18, spaceBefore=4)
    h_tit = ParagraphStyle("ht", parent=norm, fontSize=11, textColor=colors.HexColor("#333333"), spaceAfter=6)
    h3 = ParagraphStyle("h3", parent=norm, fontName="Helvetica-Bold", fontSize=10.5, textColor=farbe, spaceBefore=10, spaceAfter=4)
    kopfzelle = ParagraphStyle("kz", parent=norm, fontName="Helvetica-Bold", textColor=colors.white, fontSize=9)
    gelb = colors.HexColor("#FFF3B0")

    def esc(t):
        return (str(t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>"))

    def zelle(t):
        if ist_luecke(t):
            return Paragraph(f'<font backColor="#FFF3B0">{esc(t)}</font>', norm)
        return Paragraph(esc(t), norm)

    fuss_zeilen = fuss_umbrechen(brief["fuss"], A4[0] - 40 * mm)

    from reportlab.pdfgen import canvas as rl_canvas

    class Nummeriert(rl_canvas.Canvas):
        """Fußzeile + „Seite x von y“ auf jeder Seite (Seiten merken, am Ende zeichnen)."""

        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._seiten = []

        def showPage(self):
            self._seiten.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            n = len(self._seiten)
            for zustand in self._seiten:
                self.__dict__.update(zustand)
                self.saveState()
                self.setFont("Helvetica", 7.5); self.setFillColor(colors.HexColor("#555555"))
                y = 12 * mm
                for z in reversed(fuss_zeilen):
                    self.drawString(20 * mm, y, z); y += 3.4 * mm
                self.drawRightString(A4[0] - 20 * mm, y + (0.6 * mm if fuss_zeilen else 0), f"Seite {self._pageNumber} von {n}")
                self.restoreState()
                super().showPage()
            super().save()

    inhalt = []
    kopf_links = Paragraph(esc(brief["firma"]), klein)
    logo = None
    if brief.get("logo") and Path(brief["logo"]).is_file():
        try:
            logo = Image(brief["logo"]); r = logo.imageWidth / max(1, logo.imageHeight)
            logo.drawHeight = 16 * mm; logo.drawWidth = min(60 * mm, 16 * mm * r)
        except Exception:  # noqa: BLE001
            logo = None
    if logo is None and brief.get("logo_text"):
        logo = Paragraph(f'<font size="18" color="{brief["farbe"]}"><b>{esc(brief["logo_text"])}</b></font>',
                         ParagraphStyle("lt", parent=norm, alignment=TA_RIGHT))
    inhalt.append(Table([[kopf_links, logo or ""]], colWidths=[110 * mm, 60 * mm],
                        style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")]))
    if p.get("stand") == "freigegeben" and p.get("stempel"):
        inhalt.append(Spacer(1, 3 * mm))
        inhalt.append(Table([[Paragraph(f'<b>FREIGEGEBEN · {esc(p["stempel"])}</b>', ParagraphStyle("st", parent=norm, textColor=colors.HexColor("#0B6E4F")))]],
                            style=[("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#0B6E4F")), ("LEFTPADDING", (0, 0), (-1, -1), 6)]))
    inhalt.append(Paragraph(esc(v["name"]), h_vor))
    inhalt.append(Paragraph(esc(p.get("titel") or p["blatt"].get("titel")), h_tit))
    breite = 170 * mm
    for a in v["abschnitte"]:
        w = p["blatt"]["abschnitte"].get(a["id"])
        teile = [Paragraph(esc(a["titel"]), h3)]
        if a["art"] in ("felder", "tabelle"):
            kopf, zeilen = zeilen_fuer(a, w)
            if not zeilen:
                teile.append(Paragraph("–", norm))
            else:
                daten = [[Paragraph(esc(k), kopfzelle) for k in kopf]] + [[zelle(x) for x in r] for r in zeilen]
                if a["art"] == "felder":
                    cw = [0.26 * breite, 0.74 * breite]
                else:
                    gewicht = [0.5 if k in ("Nr.",) else 1.6 if k in ("Inhalt / Ergebnis", "Aufgabe", "Mangel", "Was") else 1 for k in kopf]
                    cw = [breite * g / sum(gewicht) for g in gewicht]
                t = Table(daten, colWidths=cw, repeatRows=1)
                stil = [("BACKGROUND", (0, 0), (-1, 0), farbe), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BBBBBB")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
                for i, r in enumerate(zeilen, 1):
                    for j, x in enumerate(r):
                        if ist_luecke(x):
                            stil.append(("BACKGROUND", (j, i), (j, i), gelb))
                t.setStyle(TableStyle(stil))
                teile.append(t)
            if a["art"] == "tabelle" and a.get("foto_spalte"):
                bilder = []
                for i, z in enumerate(w or [], 1):
                    for fp in z.get("_fotos") or []:
                        if Path(fp).is_file():
                            try:
                                im = Image(fp); r_ = im.imageWidth / max(1, im.imageHeight)
                                im.drawHeight = 35 * mm; im.drawWidth = 35 * mm * r_
                                bilder.append([im, Paragraph(f"Foto zu Nr. {z.get('Nr.') or i}", klein)])
                            except Exception:  # noqa: BLE001
                                pass
                for b in bilder:                         # Foto links, Beschriftung direkt daneben unten (nicht quer über die Seite)
                    teile.append(Spacer(1, 2 * mm))
                    teile.append(Table([b], colWidths=[b[0].drawWidth + 4 * mm, 60 * mm], hAlign="LEFT",
                                       style=[("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        elif a["art"] == "liste":
            if w:
                for x in w:
                    teile.append(zelle("• " + x) if not ist_luecke(x) else zelle(x))
            else:
                teile.append(Paragraph("–", norm))
        elif a["art"] == "unterschrift":
            felder = a["felder"]
            linie = [[Paragraph(f"<br/><br/>____________________________<br/>{esc(f)}{(': ' + esc((w or {}).get(f))) if (w or {}).get(f) else ''}", norm)
                      for f in felder]]
            teile.append(Table(linie, colWidths=[breite / len(felder)] * len(felder)))
        else:
            teile.append(zelle(w or "–"))
        inhalt.append(KeepTogether(teile) if len(teile) < 4 else teile[0])
        if len(teile) >= 4:
            inhalt += teile[1:]

    ziel = Path(ziel)
    doc = SimpleDocTemplate(str(ziel), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                            bottomMargin=(22 + 3.4 * len(fuss_zeilen)) * mm, title=str(p.get("titel", "")),
                            author=str(brief.get("firma") or ""), creator="Protokoll KI")
    doc.build(inhalt, canvasmaker=Nummeriert)
    return ziel


def docx_erstellen(p: dict, v: dict, brief: dict, ziel: Path) -> Path:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor

    brief = {**VORGABE_BRIEF, **(brief or {})}
    farbe = (brief["farbe"] or FARBEN[0]).lstrip("#")
    d = Document()
    for s in d.sections:
        s.page_width, s.page_height = Mm(210), Mm(297)        # A4 wie das PDF (0.1.14, Durchsicht 22.12.: Vorlage von Word = US-Letter)
        s.left_margin = s.right_margin = Mm(20); s.top_margin = Mm(18); s.bottom_margin = Mm(20)
    stil = d.styles["Normal"]; stil.font.name = "Helvetica"; stil.font.size = Pt(9.5)

    def schattieren(zelle, hexwert):
        tcpr = zelle._tc.get_or_add_tcPr()
        sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), hexwert)
        tcpr.append(sh)

    kopf = d.sections[0].header
    t = kopf.add_table(rows=1, cols=2, width=Mm(170))
    t.cell(0, 0).text = brief["firma"] or ""
    rechts = t.cell(0, 1).paragraphs[0]; rechts.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if brief.get("logo") and Path(brief["logo"]).is_file() and Path(brief["logo"]).suffix.lower() in (".png", ".jpg", ".jpeg"):
        try:
            rechts.add_run().add_picture(brief["logo"], height=Mm(14))
        except Exception:  # noqa: BLE001
            rechts.add_run(brief.get("logo_text") or "")
    elif brief.get("logo_text"):
        r = rechts.add_run(brief["logo_text"]); r.bold = True; r.font.size = Pt(16); r.font.color.rgb = RGBColor.from_string(farbe.upper())
    fuss = d.sections[0].footer
    for z in str(brief["fuss"] or "").splitlines():
        if z.strip():
            fp = fuss.add_paragraph(z); fp.runs[0].font.size = Pt(7.5)
    seite = fuss.add_paragraph(); seite.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for teil in ("Seite ", "PAGE", " von ", "NUMPAGES"):
        if teil in ("PAGE", "NUMPAGES"):
            r = seite.add_run()
            for art, text in (("begin", None), (None, teil), ("end", None)):
                if art:
                    e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), art); r._r.append(e)
                else:
                    e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = text; r._r.append(e)
        else:
            seite.add_run(teil)
        for r in seite.runs:
            r.font.size = Pt(7.5)

    if p.get("stand") == "freigegeben" and p.get("stempel"):
        st = d.add_paragraph(); r = st.add_run(f"FREIGEGEBEN · {p['stempel']}"); r.bold = True
        r.font.color.rgb = RGBColor(0x0B, 0x6E, 0x4F)
    h = d.add_paragraph(); r = h.add_run(v["name"]); r.bold = True; r.font.size = Pt(15)
    d.add_paragraph(p.get("titel") or "")
    for a in v["abschnitte"]:
        w = p["blatt"]["abschnitte"].get(a["id"])
        hp = d.add_paragraph(); hr = hp.add_run(a["titel"]); hr.bold = True; hr.font.size = Pt(10.5)
        hp.paragraph_format.space_before = Pt(10)                 # Abstand zur Tabelle darüber (klebte sonst daran)
        hr.font.color.rgb = RGBColor.from_string(farbe.upper())
        if a["art"] in ("felder", "tabelle"):
            kopfz, zeilen = zeilen_fuer(a, w)
            if not zeilen:
                d.add_paragraph("–"); continue
            tab = d.add_table(rows=1 + len(zeilen), cols=len(kopfz)); tab.style = "Table Grid"
            # Spaltenbreiten wie im PDF (vorher alle gleich breit: „Nr.“ so breit wie „Inhalt / Ergebnis“)
            if a["art"] == "felder":
                gewicht = [0.26, 0.74]
            else:
                gewicht = [0.5 if k == "Nr." else 1.6 if k in ("Inhalt / Ergebnis", "Aufgabe", "Mangel", "Was") else 1 for k in kopfz]
            tab.autofit = False
            for j, g in enumerate(gewicht):
                tab.columns[j].width = Mm(170 * g / sum(gewicht))          # Raster (LibreOffice, Pages)
                for zelle in tab.columns[j].cells:
                    zelle.width = Mm(170 * g / sum(gewicht))               # Zellen (Word)
            for j, k in enumerate(kopfz):
                c = tab.cell(0, j); c.text = k; schattieren(c, farbe)
                for rr in c.paragraphs[0].runs:
                    rr.bold = True; rr.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            for i, r_ in enumerate(zeilen, 1):
                for j, x in enumerate(r_):
                    c = tab.cell(i, j); c.text = str(x or "")
                    if ist_luecke(x):
                        schattieren(c, "FFF3B0")
            if a["art"] == "tabelle" and a.get("foto_spalte"):
                # Fotos zu den Zeilen (0.1.14, Durchsicht 22.12.: standen nur im PDF, im Word fehlten sie)
                for i, z in enumerate(w or [], 1):
                    for fp in z.get("_fotos") or []:
                        if Path(fp).is_file():
                            try:
                                d.add_picture(str(fp), height=Mm(35))
                                cap = d.add_paragraph(f"Foto zu Nr. {z.get('Nr.') or i}"); cap.runs[0].font.size = Pt(8)
                            except Exception:  # noqa: BLE001 — ein unlesbares Foto darf das Word nicht verhindern
                                pass
        elif a["art"] == "liste":
            for x in w or []:
                d.add_paragraph(x, style="List Bullet")
        elif a["art"] == "unterschrift":
            tab = d.add_table(rows=1, cols=len(a["felder"]))
            for j, f in enumerate(a["felder"]):
                wer = str((w or {}).get(f) or "").strip()
                tab.cell(0, j).text = f"\n\n____________________________\n{f}" + (f": {wer}" if wer else "")   # Name wie im PDF
        else:
            para = d.add_paragraph(str(w or "–"))
            if ist_luecke(w):
                schattieren_absatz = para.runs[0]
                schattieren_absatz.font.highlight_color = 7   # gelb
    d.core_properties.title = str(p.get("titel", "")); d.core_properties.author = str(brief.get("firma") or "")
    d.save(str(ziel))
    return Path(ziel)


def speichern(p: dict, v: dict, brief: dict, ordner: Path, pdf: bool = True, docx: bool = True) -> dict:
    """PDF und/oder Word in den Speicherort → {pdf: Pfad, docx: Pfad}. Nie überschreiben. Alles oder nichts: scheitert ein Teil,
    werden die in diesem Aufruf schon geschriebenen Dateien wieder entfernt und es kommt ein SpeicherFehler mit Grund — sonst blieb
    je Klick eine neue PDF-Kopie „(5)“, „(6)“ … liegen, während die App nichts anzeigte (21.12.)."""
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    stamm = dateiname(p.get("datum", ""), p.get("titel", ""))
    raus = {}
    try:
        if pdf:
            raus["pdf"] = str(pdf_erstellen(p, v, brief, _frei(ordner / f"{stamm}.pdf")))
        if docx:
            raus["docx"] = str(docx_erstellen(p, v, brief, _frei(ordner / f"{stamm}.docx")))
    except Exception as ex:  # noqa: BLE001 — nie still scheitern, nichts Halbes liegen lassen
        for x in raus.values():
            try:
                Path(x).unlink()
            except OSError:
                pass
        teil = "Word" if "pdf" in raus or not pdf else "PDF"
        if isinstance(ex, OSError):
            raise SpeicherFehler(f"{teil}-Datei konnte nicht geschrieben werden. {_grund(ex)}") from ex
        raise SpeicherFehler(f"{teil}-Datei konnte nicht erzeugt werden ({type(ex).__name__}: {ex}).") from ex
    return raus


def html_vorschau(p: dict, v: dict, brief: dict) -> str:
    """Blatt als HTML (Anzeige in der App, Browser-Zugang): gelb = Lücke."""
    brief = {**VORGABE_BRIEF, **(brief or {})}

    def esc(t):
        return (str(t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>"))

    def z(t):
        return f'<span style="background:#FFF3B0">{esc(t)}</span>' if ist_luecke(t) else esc(t)
    f = brief["farbe"]
    teile = [f'<div style="font-family:Helvetica,Arial;font-size:13px;color:#222">'
             f'<div style="display:flex;justify-content:space-between"><small>{esc(brief["firma"])}</small>'
             f'<b style="color:{f};font-size:20px">{esc(brief.get("logo_text") or "")}</b></div>']
    if p.get("stand") == "freigegeben":
        teile.append(f'<div style="border:1px solid #0B6E4F;color:#0B6E4F;padding:3px 6px;display:inline-block;margin:6px 0">'
                     f'<b>FREIGEGEBEN · {esc(p.get("stempel"))}</b></div>')
    teile.append(f'<h2 style="margin:6px 0 0">{esc(v["name"])}</h2><div>{esc(p.get("titel"))}</div>')
    for a in v["abschnitte"]:
        w = p["blatt"]["abschnitte"].get(a["id"])
        teile.append(f'<h3 style="color:{f};margin:14px 0 4px">{esc(a["titel"])}</h3>')
        if a["art"] in ("felder", "tabelle"):
            kopf, zeilen = zeilen_fuer(a, w)
            teile.append('<table style="border-collapse:collapse;width:100%" border="1" cellpadding="4"><tr>' +
                         "".join(f'<th style="background:{f};color:#fff;text-align:left">{esc(k)}</th>' for k in kopf) + "</tr>" +
                         "".join("<tr>" + "".join(f"<td>{z(x)}</td>" for x in r) + "</tr>" for r in zeilen) + "</table>")
        elif a["art"] == "liste":
            teile.append("<ul>" + "".join(f"<li>{z(x)}</li>" for x in w or []) + "</ul>")
        elif a["art"] == "unterschrift":
            teile.append(" &nbsp; ".join(f"______________ {esc(x)}" + (f": {z((w or {}).get(x))}" if (w or {}).get(x) else "")
                                         for x in a["felder"]))
        else:
            teile.append(f"<div>{z(w or '–')}</div>")
    teile.append(f'<hr><small>{esc(brief["fuss"])}</small></div>')
    return "".join(teile)


def datum_anzeige(p: dict) -> str:
    return datum_de(p.get("datum", ""))


def sicherer_name(t: str) -> str:
    return re.sub(r"[^\w\-. ]+", "_", t)[:80]
