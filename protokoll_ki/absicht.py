"""Was will der Nutzer im Chat? (reine Regel, wie `antworte()` im Klick-Dummy „Protokoll KI“)

- „Protokoll erstellen“, „mach eine Telefonnotiz“, „jetzt Protokoll“ → protokoll (Vorlage aus der Bitte oder Rückfrage mit Knöpfen)
- „schick das Protokoll (per WhatsApp)“, „versende …“ → versenden (Weg mail|whatsapp)
- „Was ist heute reingekommen?“, „Eingang“, „abgelegt“ → eingang
- „Wo liegt …?“, „finde …“, „such …“ → suchen (Suchbegriff)
- „Mail-Notiz erstellen“, „schreib eine Mail …“ → mailnotiz (kurze Mail aus dem Gespräch, Peter 17.12.)
- alles andere → chat (das Modell antwortet ganz normal)
"""
import re

MAILNOTIZ = re.compile(r"mail[- ]?notiz|(e-?)?mail\s+(schreiben|erstellen|entwerfen|verfassen|aufsetzen|machen)|"
                       r"(schreib|erstell|entwirf|verfass|mach)\w*\s+(mir\s+)?(eine|ne|'ne)?\s*(kurze\s+)?(e-?)?mail", re.I)
PROTOKOLL = re.compile(r"protokoll|notiz|niederschrift|minutes", re.I)
VERSENDEN = re.compile(r"schick|versend|verschick|send", re.I)
EINGANG = re.compile(r"reingekommen|hereingekommen|eingang|abgelegt|eingegangen", re.I)
SUCHEN = re.compile(r"\bwo liegt\b|\bwo ist\b|\bfinde\b|\bsuch(e|en)?\b|\bwhere is\b|\bfind\b", re.I)


def erkennen(text: str) -> dict:
    t = str(text or "").strip()
    if MAILNOTIZ.search(t):
        return {"art": "mailnotiz"}
    if VERSENDEN.search(t) and (PROTOKOLL.search(t) or re.search(r"\b(es|das|ihn|sie)\b", t, re.I)):
        return {"art": "versenden", "weg": "whatsapp" if re.search(r"whats\s?app", t, re.I) else "mail"}
    if PROTOKOLL.search(t) and not VERSENDEN.search(t):
        return {"art": "protokoll"}
    if EINGANG.search(t):
        return {"art": "eingang"}
    m = SUCHEN.search(t)
    if m:
        begriff = t[m.end():].strip(" ?!.:\"„“")
        begriff = re.sub(r"^(die|der|das|den|dem|meine?n?|unsere?n?)\s+", "", begriff, flags=re.I)
        return {"art": "suchen", "begriff": begriff}
    return {"art": "chat"}
