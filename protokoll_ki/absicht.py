"""Was will der Nutzer im Chat? (reine Regel, wie `antworte()` im Klick-Dummy „Protokoll KI“)

- „Protokoll erstellen“, „mach eine Telefonnotiz“, „jetzt Protokoll“ → protokoll (Vorlage aus der Bitte oder Rückfrage mit Knöpfen)
- „schick das Protokoll (per WhatsApp)“, „versende …“ → versenden (Weg mail|whatsapp)
- „Was ist heute reingekommen?“, „Eingang“, „abgelegt“ → eingang
- „Wo liegt …?“, „finde …“, „such …“ → suchen (Suchbegriff)
- „Brief schreiben“, „schreib einen Brief an …“ → brief (Brief auf Briefpapier als PDF, Peter 21.12.)
- „Mail-Notiz erstellen“, „schreib eine Mail …“ → mailnotiz (kurze Mail aus dem Gespräch, Peter 17.12.)
- alles andere → chat (das Modell antwortet ganz normal); ebenso jede Nachricht mit mehr als 12 Wörtern
"""
import re

MAILNOTIZ = re.compile(r"mail[- ]?notiz|(e-?)?mail\s+(schreiben|erstellen|entwerfen|verfassen|aufsetzen|machen)|"
                       r"(schreib|erstell|entwirf|verfass|mach)\w*\s+(mir\s+)?(eine|ne|'ne)?\s*(kurze\s+)?(e-?)?mail", re.I)
BRIEF = re.compile(r"\bbrief\b.*\b(schreiben|erstellen|entwerfen|verfassen|aufsetzen)\b|"
                   r"(schreib|erstell|entwirf|verfass|setz)\w*\s+(mir\s+)?(einen|nen|'nen)?\s*brief\b", re.I)
_EINEN = r"((einen|nen|'nen|ein)\s+)?((kurzen|förmlichen|netten|formellen)\s+)?"
BRIEF_ANFANG = re.compile(r"\s*(bitte\s+)?(kannst du\s+(mir\s+)?)?(schreib|erstell|entwirf|verfass|setz|mach)\w*\s+(bitte\s+)?(mir\s+)?"
                          + _EINEN + r"brief\b|"
                          # 0.1.15: „Bitte Brief an Thomas …“, „ich brauche einen Brief an …“, „Brief: …“ — ohne „schreib“ gleich ein Brief
                          r"\s*(bitte\s+|(ich\s+)?(brauche?|möchte|will|hätte\s+gern(e)?)\s+)?(mir\s+)?" + _EINEN + r"brief(\s+(an|für)\b|\s*:)|"
                          r"\s*bitte\s+" + _EINEN + r"brief\s*[.!]?\s*$", re.I)
# „Kannst du einen Brief an Thomas schreiben?“ ist trotz Fragezeichen eine Bitte
BRIEF_FRAGE = re.compile(r"\s*(bitte\s+)?(kannst|könntest|würdest|magst)\s+du\b.*\bbrief\s+(an|für)\b.*\b(schreiben|erstellen|entwerfen|verfassen|aufsetzen|machen)\s*\?", re.I)
PROTOKOLL = re.compile(r"protokoll|notiz|niederschrift|minutes", re.I)
VERSENDEN = re.compile(r"schick|versend|verschick|send", re.I)
EINGANG = re.compile(r"reingekommen|hereingekommen|eingang|abgelegt|eingegangen", re.I)
SUCHEN = re.compile(r"\bwo liegt\b|\bwo ist\b|\bfinde\b|\bsuch(e|en)?\b|\bwhere is\b|\bfind\b", re.I)


MAX_WOERTER = 12          # Ablage-Fragen („Wo liegt die Rechnung von …?“)
MAX_BEFEHL = 4            # „Protokoll erstellen“, „Mail-Notiz erstellen“ (= die Knöpfe unten), „jetzt Protokoll“ — keine Frage
MAX_VERSAND = 6           # „schick das Protokoll per WhatsApp“


def erkennen(text: str) -> dict:
    """Nur eine KURZE Bitte ist ein Befehl an die App. Längere Nachrichten sind ein normaler Chat, auch wenn „Protokoll“ oder „Mail“
    darin vorkommt (Peter 18.12.: „Ich möchte ein Protokoll an die Geschäftsleitung erstellen, kannst du mir dabei helfen …“ fragte
    sofort nach der Vorlage — gewollt ist: erst chatten, am Ende „Protokoll erstellen“)."""
    t = str(text or "").strip()
    n = len(t.split())
    # 0.1.14 (22.12.): „Schreib einen Brief an Herrn …, dass ich morgen erst wieder zur Arbeit komme“ (14 Wörter) ging an den
    # Chat — eine Brief-Bitte trägt ihren Inhalt mit und ist deshalb oft lang. Beginnt die Nachricht mit der Bitte, ist es immer ein Brief.
    if BRIEF_ANFANG.match(t) and not t.endswith("?") or BRIEF_FRAGE.match(t):
        return {"art": "brief"}
    if n > MAX_WOERTER:
        return {"art": "chat"}
    if BRIEF.search(t) and n <= MAX_WOERTER and not t.endswith("?"):
        return {"art": "brief"}            # „Schreib einen Brief an Herrn Nause wegen des Angebots“ (auch mit Empfänger)
    if (MAILNOTIZ.search(t) or PROTOKOLL.search(t)) and not VERSENDEN.search(t) and (n > MAX_BEFEHL or t.endswith("?")):
        return {"art": "chat"}             # „Ich möchte ein Protokoll an die Geschäftsleitung …“, „Was ist ein Protokoll?“ → Chat
    if VERSENDEN.search(t) and (n > MAX_VERSAND or t.endswith("?")):
        return {"art": "chat"}
    if BRIEF.search(t):
        return {"art": "brief"}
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
