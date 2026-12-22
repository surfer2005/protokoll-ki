"""Entwurf eines Protokolls aus Abschrift/Notizen: Anweisung an das Modell und Auslesen der Antwort (reine Teile ohne Qt).

Das Modell bekommt die Vorlage als JSON-Gerüst und muss genau dieses Gerüst gefüllt zurückgeben. Was es nicht sicher weiß
(Datum, Frist, Name …), schreibt es als „? – bitte ergänzen“ — nichts erfinden. `blatt_aus_antwort` ist großzügig beim Lesen
(Text um das JSON, Markdown-Zaun, Zeilen als Listen) und bringt das Ergebnis über vorlagen.normalisieren in Form; Pflichtspalten
ohne Wert werden dabei Lücken.
"""
import json
import re

from .vorlagen import LUECKE, ist_luecke, leeres_blatt, normalisieren

MAX_TEXT = 24000          # so viel Abschrift geht in einem Stück an das Modell (Kontext 12.288 Token je Frage)


def geruest(v: dict) -> dict:
    """Leeres Blatt als Beispiel für das Modell (Tabellen mit einer Musterzeile)."""
    b = leeres_blatt(v)
    for a in v["abschnitte"]:
        if a["art"] == "tabelle":
            b["abschnitte"][a["id"]] = [{s: "" for s in a["spalten"] if s != a.get("foto_spalte")}]
        elif a["art"] == "liste":
            b["abschnitte"][a["id"]] = [""]
    return b


def anweisung(v: dict, rahmen: dict, sprache: str = "de") -> str:
    """Systemtext für das Modell. rahmen: datum, art_ort, teilnehmer (Liste), verfasser, titel."""
    teil = ", ".join(rahmen.get("teilnehmer") or []) or "unbekannt"
    if sprache == "en":
        return ("You write minutes from a transcript. Return ONLY JSON in exactly this structure, filled in English:\n"
                f"{json.dumps(geruest(v), ensure_ascii=False)}\n"
                f"Template: {v.get('name_en') or v['name']}. Date: {rahmen.get('datum') or '?'}. Participants: {teil}. "
                f"Written by: {rahmen.get('verfasser') or '?'}.\n"
                f"Never invent names, dates or deadlines. If something is missing or unclear write exactly \"{LUECKE}\".")
    return ("Du schreibst ein Protokoll aus einer Abschrift bzw. Notizen. Gib NUR JSON zurück, genau in diesem Aufbau, ausgefüllt auf "
            f"Deutsch:\n{json.dumps(geruest(v), ensure_ascii=False)}\n"
            f"Vorlage: {v['name']}. Datum: {rahmen.get('datum') or '?'}. Art / Ort: {rahmen.get('art_ort') or '?'}. "
            f"Teilnehmer: {teil}. Protokoll schreibt: {rahmen.get('verfasser') or '?'}.\n"
            "Regeln: kurz und sachlich, ganze Sätze nur wo nötig. Je Thema/Aufgabe/Mangel eine Zeile. Erfinde NICHTS — keine Namen, "
            f"Termine, Fristen oder Zahlen, die nicht genannt wurden. Fehlt etwas oder ist es unklar, schreibe genau \"{LUECKE}\". "
            "Datumsangaben als TT.MM.JJJJ. Nennt der Nutzer Datum, Uhrzeit, Ort oder Teilnehmer selbst, gilt das (vor den Angaben "
            "oben). Jedes Thema wird eine Zeile, jede Aufgabe mit wer und bis wann eine Zeile. " + _zeit(rahmen))


def _zeit(rahmen: dict) -> str:
    from .dokument_ki import zeit_regeln
    return zeit_regeln(wer=rahmen.get("verfasser") or "")


def nachricht(text: str) -> str:
    t = str(text or "").strip()
    if len(t) > MAX_TEXT:
        t = t[:MAX_TEXT] + " …"
    return "Abschrift / Notizen:\n" + t


def json_finden(antwort: str):
    """Erstes vollständiges JSON-Objekt in der Antwort (auch in ```json …```) → dict, sonst None."""
    t = re.sub(r"<think>[\s\S]*?</think>", "", str(antwort or ""))
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", t)
    if m:
        t = m.group(1)
    start = t.find("{")
    while start >= 0:
        tiefe = 0
        in_text = False
        flucht = False
        for i in range(start, len(t)):
            c = t[i]
            if in_text:
                if flucht:
                    flucht = False
                elif c == "\\":
                    flucht = True
                elif c == '"':
                    in_text = False
                continue
            if c == '"':
                in_text = True
            elif c == "{":
                tiefe += 1
            elif c == "}":
                tiefe -= 1
                if tiefe == 0:
                    try:
                        d = json.loads(t[start:i + 1])
                        return d if isinstance(d, dict) else None
                    except ValueError:
                        break
        start = t.find("{", start + 1)
    return None


def blatt_aus_antwort(antwort: str, v: dict, rahmen: dict | None = None) -> dict:
    """Antwort des Modells → Blatt nach der Vorlage. Nicht lesbar → leeres Blatt mit Lücken in allen Feldern (nichts erfunden).
    Rahmendaten, die die App sicher kennt (Datum, Teilnehmer, Verfasser), werden eingesetzt, wenn das Modell sie offen lässt."""
    rahmen = rahmen or {}
    d = json_finden(antwort) or {}
    if "abschnitte" not in d and d:                 # Modell hat die Abschnitte direkt ausgegeben
        d = {"titel": d.get("titel", ""), "abschnitte": d}
    b = normalisieren(d, v)
    if not b["titel"]:
        b["titel"] = rahmen.get("titel") or LUECKE
    ab = b["abschnitte"]
    bekannt = {"Datum": rahmen.get("datum_text") or rahmen.get("datum"), "Teilnehmer": ", ".join(rahmen.get("teilnehmer") or []),
               "Protokoll": rahmen.get("verfasser"), "Notiert von": rahmen.get("verfasser"), "Art / Ort": rahmen.get("art_ort")}
    for a in v["abschnitte"]:
        if a["art"] == "felder":
            for f in a["felder"]:
                w = ab[a["id"]].get(f, "")
                if (not w or ist_luecke(w)) and bekannt.get(f):
                    ab[a["id"]][f] = bekannt[f]
                elif not w:
                    ab[a["id"]][f] = LUECKE
    return b


def zusammenfassung(b: dict, v: dict, n_luecken: int) -> str:
    """Text der Karte im Chat, z. B. „2 Themen · 3 Aufgaben · 3 Stellen „? – bitte ergänzen““."""
    teile = []
    for a in v["abschnitte"]:
        w = b["abschnitte"].get(a["id"])
        if a["art"] in ("tabelle", "liste") and w:
            teile.append(f"{len(w)} {a['titel']}")
    if n_luecken:
        teile.append(f"{n_luecken} {'Stelle' if n_luecken == 1 else 'Stellen'} „{LUECKE}“")
    return " · ".join(teile) or "leer"
