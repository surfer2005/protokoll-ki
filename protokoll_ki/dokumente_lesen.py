"""Text aus Office- und Mac-Dokumenten für die Ablage (Peter 17.12.: „Kann die App auch Excel-Dokumente durchschauen … und die Formate vom
Mac?“ — „auch XLS und DOC?“). Alles auf diesem Mac, ohne Netz.

  .xlsx .xlsm   openpyxl (Zellwerte, erste Tabellenblätter)
  .xls          xlrd 2.0.1 (altes Excel-Format)
  .docx         python-docx (Absätze und Tabellen)
  .doc .rtf .odt  macOS `textutil` (gehört zum Mac)
  .pages .numbers .key  iWork-Dateien sind ZIP-Pakete mit Vorschau: QuickLook/Preview.pdf → Textebene, sonst preview.jpg → Texterkennung
  .csv .txt     Text direkt
  .xml          E-Rechnung (XRechnung/ZUGFeRD) u. a.: nur die Texte zwischen den Tags (kein XML-Parser → keine Entity-Tricks)
  .eml          gespeicherte Mail (Apple Mail, Thunderbird): Absender, Betreff, Datum, Text — Python-eigenes `email`
  .msg          gespeicherte Outlook-Mail: olefile 0.47 (BSD) liest Absender, Betreff, Text aus dem Paket
  .pptx         PowerPoint: Texte der Folien (ZIP, ppt/slides/*.xml)
  .ppt          altes PowerPoint: Textbausteine aus dem Paket (olefile)
  .ods .odp .odt  LibreOffice (Linux): content.xml im Paket (.odt nur, wenn textutil fehlt)
  .html .htm .md  Text ohne Tags

Abgelegt wird immer die Originaldatei (neuer Name, gleiche Endung) — nichts wird umgewandelt. Für das Einsortieren reichen die ersten
rund 8.000 Zeichen."""
import io
import subprocess
import zipfile
from pathlib import Path

GRENZE = 8000
OFFICE = (".xlsx", ".xlsm", ".xls", ".docx", ".doc", ".rtf", ".odt", ".pptx", ".ppt", ".ods", ".odp")
IWORK = (".pages", ".numbers", ".key")
TEXT = (".csv", ".txt")
WEITERE = (".xml", ".eml", ".msg", ".html", ".htm", ".md")
ENDUNGEN = OFFICE + IWORK + TEXT + WEITERE
import html as _html
import re


def _kurz(teile) -> str:
    out, n = [], 0
    for t in teile:
        t = str(t).strip()
        if not t:
            continue
        out.append(t); n += len(t) + 1
        if n >= GRENZE:
            break
    return "\n".join(out)[:GRENZE]


def _xlsx(p: Path) -> str:
    from openpyxl import load_workbook
    wb = load_workbook(p, read_only=True, data_only=True)
    try:
        def zeilen():
            for ws in wb.worksheets[:5]:
                yield f"[Blatt {ws.title}]"
                for i, z in enumerate(ws.iter_rows(values_only=True)):
                    if i >= 300:
                        break
                    w = [str(x) for x in z if x not in (None, "")]
                    if w:
                        yield " | ".join(w)
        return _kurz(zeilen())
    finally:
        wb.close()


def _xls(p: Path) -> str:
    import xlrd
    wb = xlrd.open_workbook(str(p), on_demand=True)
    try:
        def zeilen():
            for ws in wb.sheets()[:5]:
                yield f"[Blatt {ws.name}]"
                for r in range(min(ws.nrows, 300)):
                    w = [str(x) for x in ws.row_values(r) if x not in (None, "")]
                    if w:
                        yield " | ".join(w)
        return _kurz(zeilen())
    finally:
        wb.release_resources()


def _docx(p: Path) -> str:
    from docx import Document
    d = Document(str(p))
    teile = [a.text for a in d.paragraphs]
    for t in d.tables[:10]:
        for z in t.rows:
            teile.append(" | ".join(c.text.strip() for c in z.cells if c.text.strip()))
    return _kurz(teile)


def _textutil(p: Path) -> str:
    """.doc, .rtf, .odt — `textutil` ist Teil von macOS. Anderswo (Tests unter Linux) gibt es ihn nicht → leer."""
    try:
        r = subprocess.run(["/usr/bin/textutil", "-convert", "txt", "-stdout", str(p)], capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return _kurz(r.stdout.decode("utf-8", "replace").splitlines()) if r.returncode == 0 else ""


def _iwork(p: Path, ocr=None, pdf_text=None) -> str:
    try:
        z = zipfile.ZipFile(p)
    except (zipfile.BadZipFile, OSError):
        return ""
    with z:
        namen = {n.lower(): n for n in z.namelist()}
        pdf = namen.get("quicklook/preview.pdf")
        if pdf and pdf_text:
            tmp = Path(p).with_name(f".{Path(p).stem}.vorschau.pdf")
            try:
                tmp.write_bytes(z.read(pdf))
                t = pdf_text(tmp)
                if t.strip():
                    return _kurz(t.splitlines())
            finally:
                tmp.unlink(missing_ok=True)
        bild = namen.get("preview.jpg") or namen.get("quicklook/thumbnail.jpg") or namen.get("preview-web.jpg")
        if bild and ocr:
            try:
                from PIL import Image
                with Image.open(io.BytesIO(z.read(bild))) as im:
                    buf = io.BytesIO(); im.convert("RGB").save(buf, "PNG")
                return _kurz(str(ocr(buf.getvalue())).splitlines())
            except Exception:  # noqa: BLE001
                return ""
    return ""


def ohne_tags(roh: str) -> str:
    """XML/HTML → Text: Kommentare, Skripte und Tags weg, Entities wie &amp; zurück — ohne XML-Parser."""
    t = re.sub(r"(?is)<!--.*?-->|<script.*?</script>|<style.*?</style>|<!\[CDATA\[|\]\]>", " ", roh)
    t = re.sub(r"(?s)<[^>]{0,2000}>", "\n", t)
    return _kurz(_html.unescape(z) for z in t.splitlines())


def _zip_xml(p: Path, muster: str) -> str:
    with zipfile.ZipFile(p) as z:
        namen = sorted((n for n in z.namelist() if re.fullmatch(muster, n)), key=lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n)])
        return _kurz(ohne_tags(z.read(n)[:2_000_000].decode("utf-8", "replace")) for n in namen[:60])


def _eml(p: Path) -> str:
    from email import policy
    from email.parser import BytesParser
    m = BytesParser(policy=policy.default).parsebytes(p.read_bytes()[:5_000_000])
    teil = m.get_body(preferencelist=("plain", "html"))
    inhalt = ""
    if teil is not None:
        inhalt = teil.get_content()
        if teil.get_content_type() == "text/html":
            inhalt = ohne_tags(inhalt)
    anh = [a.get_filename() for a in m.iter_attachments() if a.get_filename()]
    kopf = [f"Von: {m.get('from', '')}", f"An: {m.get('to', '')}", f"Datum: {m.get('date', '')}", f"Betreff: {m.get('subject', '')}"]
    return _kurz(kopf + (["Anhänge: " + ", ".join(anh)] if anh else []) + str(inhalt).splitlines())


def _msg(p: Path) -> str:
    """Outlook .msg (OLE-Paket): Eigenschaften __substg1.0_<id><typ> — 001F = UTF-16, 001E = 8 Bit."""
    import olefile
    with olefile.OleFileIO(str(p)) as o:
        def wert(eid: str) -> str:
            for typ, kod in (("001F", "utf-16-le"), ("001E", "cp1252")):
                n = f"__substg1.0_{eid}{typ}"
                if o.exists(n):
                    return o.openstream(n).read()[:2_000_000].decode(kod, "replace").rstrip("\x00")
            return ""
        body = wert("1000") or ohne_tags(wert("1013"))
        kopf = [f"Von: {wert('0C1A')} <{wert('0C1F') or wert('5D01')}>", f"An: {wert('0E04')}", f"Betreff: {wert('0037')}"]
        return _kurz(kopf + body.splitlines())


def _ppt(p: Path) -> str:
    """Altes PowerPoint: im Strom „PowerPoint Document“ stehen Texte als TextCharsAtom (0x0FA0, UTF-16) bzw. TextBytesAtom (0x0FA8)."""
    import struct
    import olefile
    with olefile.OleFileIO(str(p)) as o:
        if not o.exists("PowerPoint Document"):
            return ""
        d = o.openstream("PowerPoint Document").read()[:20_000_000]
    teile, i = [], 0
    while i + 8 <= len(d):
        ver_inst, typ, laenge = struct.unpack_from("<HHI", d, i)
        if (ver_inst & 0x0F) == 0x0F:              # Container: hineinsteigen
            i += 8; continue
        if typ == 0x0FA0:
            teile.append(d[i + 8:i + 8 + laenge].decode("utf-16-le", "replace"))
        elif typ == 0x0FA8:
            teile.append(d[i + 8:i + 8 + laenge].decode("cp1252", "replace"))
        i += 8 + laenge
        if len(teile) > 2000:
            break
    return _kurz(t.replace("\r", "\n") for t in teile)


def text(pfad: Path, ocr=None, pdf_text=None) -> str:
    """Text einer Office-/iWork-/Textdatei ('' wenn nichts lesbar)."""
    p = Path(pfad)
    e = p.suffix.lower()
    try:
        if e in (".xlsx", ".xlsm"):
            return _xlsx(p)
        if e == ".xls":
            return _xls(p)
        if e == ".docx":
            return _docx(p)
        if e in (".doc", ".rtf"):
            return _textutil(p)
        if e == ".odt":
            return _textutil(p) or _zip_xml(p, r"content\.xml")
        if e in (".ods", ".odp"):
            return _zip_xml(p, r"content\.xml")
        if e == ".pptx":
            return _zip_xml(p, r"ppt/slides/slide\d+\.xml")
        if e == ".ppt":
            return _ppt(p)
        if e == ".eml":
            return _eml(p)
        if e == ".msg":
            return _msg(p)
        if e in (".xml", ".html", ".htm"):
            return ohne_tags(p.read_bytes()[:5_000_000].decode("utf-8", "replace"))
        if e == ".md":
            return _kurz(p.read_text("utf-8", "replace").splitlines())
        if e in IWORK:
            return _iwork(p, ocr, pdf_text)
        if e in TEXT:
            return _kurz(p.read_text("utf-8", "replace").splitlines())
    except Exception:  # noqa: BLE001 — eine kaputte Datei hält die Ablage nicht an; sie kommt als „bitte selbst zuordnen“
        return ""
    return ""
