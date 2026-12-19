"""Mails ablegen (0.1.8, Peter 19.12.): der Chef entscheidet selbst, WELCHE Mail aufgehoben wird — er zieht sie ins Fenster bzw. in
den Posteingang oder drückt „Markierte Mail ablegen“ (Apple Mail und Outlook). Die App macht daraus EIN PDF der Mail (Kopf + Text) und
legt jeden Anhang als eigene Datei daneben; danach läuft alles wie bei jedem anderen Dokument (Kategorie, Verlauf, Rückgängig).

Kein Postfach-Zugang, kein Kennwort: nur was hineingezogen oder markiert wird."""
from __future__ import annotations

import re
import subprocess
from datetime import datetime
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

MAILTYPEN = (".eml", ".msg")
MAIL_PDF = "Mail"                      # Kennung im Dateinamen des Mail-PDFs (die KI erkennt daran die Art „Mail“)


def _sauber(t: str, n: int = 60) -> str:
    t = re.sub(r"[\\/:*?\"<>|\r\n\t]+", " ", str(t or "")).strip(" .")
    t = re.sub(r"\s+", " ", t)
    return t[:n].strip() or "ohne Betreff"


def frei(p: Path) -> Path:
    """Nie überschreiben: „name (2).pdf“."""
    if not p.exists():
        return p
    i = 2
    while True:
        q = p.with_name(f"{p.stem} ({i}){p.suffix}")
        if not q.exists():
            return q
        i += 1


# ---------- Lesen ----------
def mail_lesen(datei: Path) -> dict:
    """→ {von, von_name, an, datum (datetime|None), betreff, text, anhaenge: [(name, bytes)]} aus .eml oder .msg."""
    p = Path(datei)
    if p.suffix.lower() == ".msg":
        return _msg_lesen(p)
    m = BytesParser(policy=policy.default).parsebytes(p.read_bytes())
    teil = m.get_body(preferencelist=("plain", "html"))
    text = ""
    if teil is not None:
        try:
            text = teil.get_content()
        except Exception:  # noqa: BLE001
            text = ""
        if teil.get_content_type() == "text/html":
            from .dokumente_lesen import ohne_tags
            text = ohne_tags(text)
    anh = []
    for a in m.iter_attachments():
        name = a.get_filename()
        try:
            daten = a.get_payload(decode=True) or b""
        except Exception:  # noqa: BLE001
            daten = b""
        if name and daten:
            anh.append((name, daten))
    try:
        datum = parsedate_to_datetime(m.get("date")) if m.get("date") else None
    except (TypeError, ValueError):
        datum = None
    name, adr = parseaddr(str(m.get("from", "")))
    return {"von": adr, "von_name": name or adr, "an": str(m.get("to", "")), "datum": datum, "betreff": str(m.get("subject", "")),
            "text": str(text or ""), "anhaenge": anh}


def _msg_lesen(p: Path) -> dict:
    """Outlook .msg (OLE): Eigenschaften __substg1.0_<id><typ>, Anhänge in __attach_version1.0_#NNNNNNNN (3707 = langer Name,
    3704 = kurzer Name, 3701 = Inhalt)."""
    import olefile
    with olefile.OleFileIO(str(p)) as o:
        def wert(eid: str, basis: str = "") -> str:
            for typ, kod in (("001F", "utf-16-le"), ("001E", "cp1252")):
                n = f"{basis}__substg1.0_{eid}{typ}"
                if o.exists(n):
                    return o.openstream(n).read()[:4_000_000].decode(kod, "replace").rstrip("\x00")
            return ""
        from .dokumente_lesen import ohne_tags
        text = wert("1000") or ohne_tags(wert("1013"))
        anh = []
        ordner = sorted({"/".join(e[:1]) for e in o.listdir() if e and e[0].startswith("__attach_version1.0_")})
        for a in ordner:
            name = wert("3707", a + "/") or wert("3704", a + "/")
            n = f"{a}/__substg1.0_37010102"
            if name and o.exists(n):
                anh.append((name, o.openstream(n).read()))
        datum = None
        roh = wert("0039") or ""
        try:
            datum = datetime.fromisoformat(roh) if roh else None
        except ValueError:
            datum = None
        return {"von": wert("0C1F") or wert("5D01"), "von_name": wert("0C1A") or wert("0C1F"), "an": wert("0E04"), "datum": datum,
                "betreff": wert("0037"), "text": text, "anhaenge": anh}


# ---------- Zerlegen ----------
def mail_pdf(m: dict, ziel: Path) -> Path:
    """Mail als PDF: Kopf (Von, An, Datum, Betreff, Anhänge) und der Text."""
    from xml.sax.saxutils import escape
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    st = getSampleStyleSheet()
    datum = m["datum"].strftime("%d.%m.%Y %H:%M") if m.get("datum") else ""
    teile = [Paragraph("E-Mail", st["Title"])]
    for k, v in (("Von", f"{m.get('von_name', '')} &lt;{escape(m.get('von', ''))}&gt;" if m.get("von") else escape(m.get("von_name", ""))),
                 ("An", escape(m.get("an", ""))), ("Datum", datum), ("Betreff", escape(m.get("betreff", ""))),
                 ("Anhänge", escape(", ".join(n for n, _ in m.get("anhaenge", [])) or "–"))):
        teile.append(Paragraph(f"<b>{k}:</b> {v}", st["Normal"]))
    teile.append(Spacer(1, 6 * mm))
    for absatz in re.split(r"\n\s*\n", str(m.get("text") or "").strip())[:400]:
        teile.append(Paragraph(escape(absatz).replace("\n", "<br/>"), st["BodyText"]))
    doc = SimpleDocTemplate(str(ziel), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                            title=m.get("betreff", ""), author=m.get("von_name", ""))
    doc.build(teile)
    return ziel


def zerlegen(datei: Path, ziel_ordner: Path) -> list[Path]:
    """Mail-Datei → [Mail-PDF, Anhang 1, …] im Zielordner (neue Dateien, nie überschrieben). Die Namen tragen Datum und Absender,
    damit man sie im Eingang zuordnen kann: „2026-12-19 Mail Allianz – Beitragsrechnung.pdf“, „2026-12-19 Anhang Rechnung 4711.pdf“."""
    m = mail_lesen(datei)
    tag = (m["datum"] or datetime.fromtimestamp(Path(datei).stat().st_mtime)).strftime("%Y-%m-%d")
    von = _sauber(m.get("von_name") or m.get("von"), 40)
    ziel_ordner = Path(ziel_ordner)
    raus = [mail_pdf(m, frei(ziel_ordner / f"{tag} {MAIL_PDF} {von} – {_sauber(m.get('betreff'))}.pdf"))]
    for name, daten in m.get("anhaenge", []):
        if Path(name).suffix.lower() in (".p7s", ".asc", ".ics", ".vcf") or len(daten) < 200:   # Signaturen, Kalender, Kärtchen
            continue
        p = frei(ziel_ordner / f"{tag} Anhang {_sauber(Path(name).stem)}{Path(name).suffix.lower()}")
        p.write_bytes(daten)
        raus.append(p)
    return raus


# ---------- Markierte Mail holen (AppleScript) ----------
APPLE_MAIL = '''tell application "Mail"
  set sel to selection
  set n to 0
  repeat with m in sel
    set n to n + 1
    set f to POSIX file ("{ziel}/mail-" & n & ".eml")
    set q to open for access f with write permission
    set eof q to 0
    write (source of m) to q as «class utf8»
    close access q
  end repeat
  return n
end tell'''

OUTLOOK = '''tell application "Microsoft Outlook"
  set sel to selected objects
  set n to 0
  repeat with m in sel
    if class of m is incoming message or class of m is outgoing message then
      set n to n + 1
      save m in (POSIX file ("{ziel}/outlook-" & n & ".eml"))
    end if
  end repeat
  return n
end tell'''


def markierte_holen(ziel_ordner: Path, programm: str) -> list[Path]:
    """Die in Apple Mail bzw. Outlook markierten Mails als .eml in den Zielordner (Zwischenordner) → Liste der Dateien."""
    vorher = set(Path(ziel_ordner).glob("*.eml"))
    skript = (APPLE_MAIL if programm == "mail" else OUTLOOK).replace("{ziel}", str(ziel_ordner))
    r = subprocess.run(["osascript", "-e", skript], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        fehler = (r.stderr or "").strip()
        if programm == "outlook" and ("-1708" in fehler or "-2741" in fehler or "versteht" in fehler or "understand" in fehler):
            raise RuntimeError("Das neue Outlook lässt sich nicht fernsteuern — bitte die Mail ins Fenster von Protokoll KI ziehen "
                               "(oder in den Posteingang-Ordner im Finder).")
        if "-1743" in fehler or "nicht berechtigt" in fehler or "not authorized" in fehler:
            raise RuntimeError("macOS erlaubt Protokoll KI den Zugriff noch nicht — Systemeinstellungen → Datenschutz & Sicherheit → "
                               "Automation → Protokoll KI → Mail bzw. Outlook einschalten.")
        raise RuntimeError(fehler or "Die Mail konnte nicht geholt werden.")
    return sorted(set(Path(ziel_ordner).glob("*.eml")) - vorher)


def programm_laeuft(name: str) -> bool:
    r = subprocess.run(["pgrep", "-xq", name], capture_output=True)
    return r.returncode == 0
