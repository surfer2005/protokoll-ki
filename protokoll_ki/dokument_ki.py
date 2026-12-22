"""Dokumente im Chat wie bei Claude (Peter 18.12.: „Erstell mir ein Besprechungsprotokoll mit Teilnehmer A, B, C … und danach
korrigieren oder ergänzen“). Die KI entscheidet, was gemeint ist:

  protokoll_neu     „Erstell mir ein Besprechungsprotokoll …“ → Entwurf aus dem Gespräch (diese Nachricht eingeschlossen)
  protokoll_aendern „Bei Thema A ist Herr Weber verantwortlich“ → der offene Entwurf wird geändert (nur solange Entwurf)
  mail_neu          „Schreib daraus eine Mail an das Team“ → Mail-Notiz
  mail_aendern      „Mach sie kürzer“ → die letzte Mail-Notiz wird neu geschrieben
  chat              alles andere — die KI antwortet ganz normal

Damit nicht jede Frage einen zusätzlichen Modell-Aufruf kostet, fragt die App die KI nur, wenn die Nachricht danach aussieht
(`kandidat`). Antwortet das Modell nicht lesbar, entscheiden feste Regeln (`regel`). Reine Teile ohne Qt — testbar."""
import json
import re
from datetime import date

from .entwurf import json_finden
from .gespraech import WOCHENTAG
from .vorlagen import ist_luecke

AKTIONEN = ("protokoll_neu", "protokoll_aendern", "mail_neu", "mail_aendern", "chat")

DOKUMENT = re.compile(r"protokoll|notiz|niederschrift|vermerk|aktennotiz|mail|nachricht an|minutes|dokument", re.I)
AENDERN = re.compile(r"\b(änder|aender|korrigier|ergänz|ergaenz|füg|fueg|nimm|streich|lösch|loesch|entfern|ersetz|tausch|verschieb|"
                     r"setz|trag|schreib|mach|kürz|kuerz|pass\w*\s+an|statt|anstatt|sondern|nicht\s+\w+\s+sondern|falsch|richtig ist|"
                     r"außerdem|ausserdem|noch\s+(dazu|hinzu|rein|ein)|zusätzlich|zusaetzlich|förmlicher|foermlicher|kürzer|länger|"
                     r"freundlicher)", re.I)
NEU = re.compile(r"\b(erstell|schreib|mach|verfass|entwirf|entwerf|setz\w*\s+auf|bau|leg\w*\s+an)", re.I)
MAIL = re.compile(r"mail|nachricht an", re.I)
# Angaben, die zu einem offenen Protokoll gehören: „Bei Thema A ist Herr Weber verantwortlich“, „Frist ist der 19.01.“ (0.1.14, Durchsicht
# 22.12.: ohne Verb wie „ergänze“ ging so eine Korrektur an den Chat, der Entwurf blieb unverändert)
FELD = re.compile(r"\b(verantwortlich|zust(ä|ae)ndig|frist|bis\s+(zum|wann)|termin|teilnehmer|thema|aufgabe|mangel|m(ä|ae)ngel|"
                  r"datum|uhrzeit|titel|r(ü|ue)ckruf|gespr(ä|ae)chspartner|ergebnis|punkt\s+\d)", re.I)
STARK = re.compile(r"änder|aender|korrigier|ergänz|ergaenz|streich|lösch|loesch|ersetz|\bstatt\b|sondern|kürzer|kuerzer|länger|"
                   r"laenger|förmlicher|foermlicher|freundlicher|füg\w*\s+\w*\s*hinzu|nimm\s.+\s(auf|raus|dazu)", re.I)


def kandidat(text: str, hat_entwurf: bool, hat_mail: bool) -> bool:
    """Lohnt es, die KI zu fragen? Ein Dokument wird genannt, oder es gibt etwas zu ändern und die Nachricht klingt danach."""
    t = str(text or "")
    if DOKUMENT.search(t):
        return True
    if hat_entwurf and FELD.search(t) and not t.rstrip().endswith("?"):
        return True
    return bool((hat_entwurf or hat_mail) and AENDERN.search(t))


def regel(text: str, hat_entwurf: bool, hat_mail: bool) -> str:
    """Rückfall ohne lesbare Antwort des Modells — vorsichtig: im Zweifel „chat“."""
    t = str(text or "")
    mail = bool(MAIL.search(t))
    if (hat_entwurf or hat_mail) and STARK.search(t) and not t.rstrip().endswith("?"):
        if mail and hat_mail or not hat_entwurf:
            return "mail_aendern"
        return "protokoll_aendern"
    if NEU.search(t) and DOKUMENT.search(t) and not t.rstrip().endswith("?"):
        return "mail_neu" if mail else "protokoll_neu"
    if AENDERN.search(t) and not t.rstrip().endswith("?"):
        if mail and hat_mail:
            return "mail_aendern"
        if hat_entwurf:
            return "protokoll_aendern"
        if hat_mail:
            return "mail_aendern"
    return "chat"


def frage(hat_entwurf: str, hat_mail: str, vorlagen: list[dict]) -> str:
    """Systemtext der Entscheidung. hat_entwurf/hat_mail: Titel bzw. Betreff, leer = gibt es nicht."""
    namen = "; ".join(f"{v['id']} = {v['name']}" for v in vorlagen)
    return ("Du entscheidest, was der Nutzer in seiner Nachricht von der App will. Antworte NUR mit JSON "
            '{"aktion": "…", "vorlage": "…"}.\n'
            "aktion ist genau eines von:\n"
            "- protokoll_neu: er will ein Protokoll, eine Notiz oder ein Dokument erstellt bekommen (auch wenn er den Inhalt gleich "
            "mitdiktiert).\n"
            "- protokoll_aendern: er will am bestehenden Protokoll-Entwurf etwas ändern, ergänzen, korrigieren oder streichen.\n"
            "- mail_neu: er will eine E-Mail oder Nachricht geschrieben bekommen.\n"
            "- mail_aendern: er will die bestehende Mail-Notiz ändern (kürzer, anders, ergänzen …).\n"
            "- chat: alles andere — eine Frage, ein Gespräch, Hilfe beim Nachdenken.\n"
            f"Es gibt einen Protokoll-Entwurf: {('ja („' + hat_entwurf + '“)') if hat_entwurf else 'nein'}. "
            f"Es gibt eine Mail-Notiz: {('ja („' + hat_mail + '“)') if hat_mail else 'nein'}. "
            "Ändern geht nur, wenn es das jeweilige Dokument gibt.\n"
            f"vorlage nur bei protokoll_neu, eine dieser Kennungen: {namen}; sonst leer. Im Zweifel: chat.")


def lesen(antwort: str, text: str, hat_entwurf: bool, hat_mail: bool, vorlagen: list[dict]) -> dict:
    """Antwort des Modells → {aktion, vorlage}. Unlesbar bzw. nicht möglich (Ändern ohne Dokument) → Regel."""
    d = json_finden(antwort) or {}
    a = str(d.get("aktion") or "").strip().lower()
    if a not in AKTIONEN:
        a = regel(text, hat_entwurf, hat_mail)
    if a == "protokoll_aendern" and not hat_entwurf:
        a = "protokoll_neu" if NEU.search(text) else "chat"
    if a == "mail_aendern" and not hat_mail:
        a = "mail_neu" if NEU.search(text) else "chat"
    ids = {v["id"] for v in vorlagen}
    v = str(d.get("vorlage") or "").strip()
    return {"aktion": a, "vorlage": v if v in ids else ""}


def zeit_regeln(heute: date | None = None, wer: str = "") -> str:
    """Hilfe für relative Angaben („heute“, „morgen“, „Freitag“, „ich“) — für Entwurf und Änderung gleich."""
    d = heute or date.today()
    ich = f" „ich“, „mir“, „mache ich“ = {wer}." if wer else ""
    return (f"Heute ist {WOCHENTAG[d.weekday()]}, der {d:%d.%m.%Y}. Rechne relative Angaben (heute, morgen, übermorgen, Freitag, "
            f"nächste Woche) in ein Datum TT.MM.JJJJ um; ein Datum ohne Jahr ist das nächste kommende.{ich}")


def aendern_anweisung(geruest_json: str, heute: date | None = None, wer: str = "") -> str:
    return ("Du änderst einen Protokoll-Entwurf. Du bekommst das aktuelle Protokoll als JSON und eine Änderung des Nutzers. "
            "Gib NUR das vollständige JSON zurück — gleicher Aufbau, alle Abschnitte, Spalten und Felder wie vorher. Ändere NUR, "
            "was der Nutzer verlangt (ergänzen, korrigieren, streichen); alles andere bleibt Wort für Wort gleich. Neue Zeilen "
            "bekommen die nächste Nummer. Erfinde nichts; was fehlt, bleibt „? – bitte ergänzen“. " + zeit_regeln(heute, wer)
            + f"\nAufbau zur Erinnerung: {geruest_json}")


def aendern_nachricht(blatt: dict, anweisung: str) -> str:
    b = {"titel": blatt.get("titel", ""), "abschnitte": {k: _ohne_fotos(w) for k, w in (blatt.get("abschnitte") or {}).items()}}
    return "Aktuelles Protokoll:\n" + json.dumps(b, ensure_ascii=False) + "\n\nÄnderung des Nutzers:\n" + str(anweisung or "")


def _ohne_fotos(w):
    if isinstance(w, list):
        return [{k: v for k, v in z.items() if k != "_fotos"} if isinstance(z, dict) else z for z in w]
    return w


def fotos_behalten(alt: dict, neu: dict) -> dict:
    """Fotos hängen an Tabellenzeilen und gehen nicht an das Modell — nach der Änderung je Zeile wieder anhängen."""
    for k, w in (alt.get("abschnitte") or {}).items():
        n = (neu.get("abschnitte") or {}).get(k)
        if isinstance(w, list) and isinstance(n, list):
            for i, z in enumerate(w):
                if isinstance(z, dict) and z.get("_fotos") and i < len(n) and isinstance(n[i], dict) and not n[i].get("_fotos"):
                    n[i]["_fotos"] = z["_fotos"]
    return neu


def mail_aendern_auftrag(system: str, mail: dict, anweisung: str) -> list[dict]:
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"Bisherige Mail:\nBetreff: {mail.get('betreff', '')}\n\n{mail.get('text', '')}\n\n"
                                        f"Ändere sie so: {anweisung}\nGib die ganze Mail in derselben Form zurück."}]


def blatt_markdown(b: dict, v: dict) -> str:
    """Entwurf im Chat lesbar zeigen (wie das Dokument, das Claude neben dem Gespräch zeigt). Lücken fett."""
    def w(x) -> str:
        x = str(x or "").replace("|", "/").replace("\n", " ").strip()
        return f"**{x}**" if ist_luecke(x) else x
    teile = [f"### {w(b.get('titel'))}"]
    ab = b.get("abschnitte") or {}
    for a in v["abschnitte"]:
        x = ab.get(a["id"])
        if a["art"] in ("felder", "unterschrift"):
            teile.append(f"**{a['titel']}**\n\n" + "\n".join(f"- {f}: {w(x.get(f))}" for f in a["felder"] if isinstance(x, dict)))
        elif a["art"] == "tabelle":
            spalten = [s for s in a["spalten"] if s != a.get("foto_spalte")]
            if not x:
                teile.append(f"**{a['titel']}**\n\n–")
                continue
            zeilen = ["| " + " | ".join(spalten) + " |", "|" + "---|" * len(spalten)]
            zeilen += ["| " + " | ".join(w(z.get(s)) for s in spalten) + " |" for z in x]
            teile.append(f"**{a['titel']}**\n\n" + "\n".join(zeilen))
        elif a["art"] == "liste":
            teile.append(f"**{a['titel']}**\n\n" + ("\n".join(f"- {w(p)}" for p in x) if x else "–"))
        else:
            teile.append(f"**{a['titel']}**\n\n{w(x) or '–'}")
    return "\n\n".join(teile)
