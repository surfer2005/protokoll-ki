"""Mail-Notiz aus dem Chat (Peter 17.12.: „ich möchte gerne ’ne Mail-Notiz erstellen“ — Variante 1): die KI schreibt aus dem Gespräch bzw.
der Aufnahme eine kurze Mail (Betreff + Text); darunter „Senden per E-Mail“ / „Senden per WhatsApp“. Ohne Formular, Freigabe und PDF.
Reine Teile (Auftrag an das Modell, Antwort zerlegen) — ohne Qt, testbar."""
import re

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
        if m.get("wahl") or m.get("mail") or m.get("entwurf"):
            continue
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
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": inhalt}]


def zerlegen(antwort: str) -> dict:
    """Antwort des Modells → {betreff, text}. Ohne „Betreff:“-Zeile: erste Zeile als Betreff, wenn kurz, sonst leer."""
    t = (antwort or "").strip()
    t = re.sub(r"^```\w*\n?|```$", "", t).strip()
    m = re.match(r"(?is)^\**\s*betreff\s*:\s*\**\s*(.+?)\s*\n(.*)$", t)
    if m:
        return {"betreff": m.group(1).strip().strip("*").strip(), "text": m.group(2).strip()}
    erste, _, rest = t.partition("\n")
    if rest.strip() and len(erste) <= 80:
        return {"betreff": erste.strip(), "text": rest.strip()}
    return {"betreff": "", "text": t}
