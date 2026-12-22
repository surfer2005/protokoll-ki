"""Mail-Notiz aus dem Chat (Peter 17.12.: „ich möchte gerne ’ne Mail-Notiz erstellen“ — Variante 1): die KI schreibt aus dem Gespräch bzw.
der Aufnahme eine kurze Mail (Betreff + Text); darunter „Senden per E-Mail“ / „Senden per WhatsApp“. Ohne Formular, Freigabe und PDF.
Reine Teile (Auftrag an das Modell, Antwort zerlegen) — ohne Qt, testbar."""
import re

from . import absicht

SYSTEM = ("Du schreibst eine kurze, sachliche E-Mail auf Deutsch aus den Angaben des Nutzers. Antworte GENAU in dieser Form:\n"
          "Betreff: <kurzer Betreff>\n\n<Text der Mail mit Anrede und Gruß>\n\n"
          "Regeln: nur was in den Angaben steht, nichts erfinden. Fehlt etwas Wichtiges (Name, Datum, Ort), schreib es als [ … ] in eckigen "
          "Klammern. Höchstens etwa 150 Wörter. Keine Einleitung wie „Hier ist die Mail“, kein Markdown.")


def quelle(nachrichten: list, bitte: str) -> str:
    """Worauf sich die Mail stützt: die jüngste Abschrift, sonst das bisherige Gespräch (ohne die Bitte selbst), sonst die Bitte allein."""
    for m in reversed(nachrichten):
        if m.get("role") == "user" and m.get("abschrift"):
            return "Abschrift der Besprechung:\n" + m["content"]
    teile = []
    for m in nachrichten[-10:]:
        if m.get("wahl") or m.get("mail") or m.get("entwurf") or m.get("app"):
            continue                                   # Hinweise der App selbst („Dafür brauche ich …“) sind kein Inhalt
        if m.get("role") == "user" and absicht.erkennen(m.get("content", ""))["art"] != "chat" \
                and len(m.get("content", "").split()) <= 6:
            continue                                   # kurze Bitten an die App („Protokoll erstellen“) ebenso; eine lange Brief-Bitte trägt Inhalt (0.1.14)
        if m.get("role") == "user" and m.get("content", "").strip() == bitte.strip():
            continue
        wer = "Nutzer" if m.get("role") == "user" else "Assistent"
        teile.append(f"{wer}: {m.get('content', '')}")
    if teile:
        return "Bisheriges Gespräch:\n" + "\n".join(teile)
    return ""


def auftrag(nachrichten: list, bitte: str) -> list[dict]:
    """Nachrichten an das Modell."""
    q = quelle(nachrichten, bitte)
    inhalt = (q + "\n\n" if q else "") + "Bitte: " + bitte
    from datetime import date
    from .gespraech import WOCHENTAG
    d = date.today()
    heute = (f" Heute ist {WOCHENTAG[d.weekday()]}, der {d:%d.%m.%Y}; ein Datum ohne Jahr meint das nächste kommende. "
             "Übernimm ein Datum nur so, wie es in den Angaben des Nutzers steht.")
    return [{"role": "system", "content": SYSTEM + heute}, {"role": "user", "content": inhalt}]


BETREFF = re.compile(r"(?i)^\s*(betreff|betr\.|subject)\s*:\s*(.*)$")
ANREDE = re.compile(r"(?i)^\s*(sehr\s+geehrte|liebe[rs]?\b|hallo\b|guten\s+(tag|morgen|abend)\b|moin\b|hi\b|servus\b)")


def zerlegen(antwort: str, name: str = "") -> dict:
    """Antwort des Modells → {betreff, text}. Ohne „Betreff:“-Zeile: erste Zeile als Betreff, wenn kurz und keine Anrede, sonst leer.
    0.1.14 (Durchsicht 22.12.): Einleitung („Hier ist die Mail:“) und Markdown fallen weg; was die KI unter den Gruß schreibt
    („[Dein Name]“, „[Name]“), wird durch den eigenen Namen aus „Meine Angaben“ ersetzt — nie bleibt ein Platzhalter in der Mail."""
    from .brief import _saeubern
    from .meine_angaben import gruss_bereinigen
    zeilen = _saeubern(antwort).splitlines()
    betreff = ""
    i = next((k for k, z in enumerate(zeilen[:6]) if BETREFF.match(z)), None)
    if i is not None:
        betreff = BETREFF.match(zeilen[i]).group(2).strip()
        k = i + 1
        if not betreff:
            while k < len(zeilen) and not zeilen[k].strip():
                k += 1
            if k < len(zeilen) and not ANREDE.match(zeilen[k]):
                betreff = zeilen[k].strip(); k += 1
        zeilen = zeilen[k:]
    t = "\n".join(zeilen).strip()
    if i is None:
        erste, _, rest = t.partition("\n")
        e = erste.strip()
        if rest.strip() and len(e) <= 80 and not ANREDE.match(e) and not e.endswith((",", ":", ".", "!")):
            betreff, t = e, rest.strip()
    ohne = gruss_bereinigen(t, name)
    if ohne != t.rstrip() or name:
        zz = ohne.splitlines()
        from .brief import ist_gruss
        if name and zz and ist_gruss(zz[-1]):
            ohne += "\n" + name                   # Gruß ohne Namen → eigener Name darunter
        t = ohne
    return {"betreff": betreff.strip("* "), "text": t.strip()}
