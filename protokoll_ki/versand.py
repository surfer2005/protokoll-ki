"""Versenden eines freigegebenen Protokolls (reine Teile; das Öffnen am Mac steht in macos.py).

Regeln aus dem Klick-Dummy „Protokoll KI“ (17.12.):
- Weg E-Mail | WhatsApp. Die App sendet NIE selbst: sie öffnet eine fertige Mail (Apple Mail bzw. Outlook) mit Anhang bzw. WhatsApp am
  Mac mit Text und PDF — „Senden“ drückt man selbst.
- Empfänger-Vorschlag: Telefonnotiz → der Gesprächspartner, sonst die Teilnehmer ohne den Verfasser. Ohne E-Mail (bzw. Handynummer)
  ist ein Empfänger nicht wählbar.
- Textvorschlag in drei Tönen: förmlich, kollegial, kurz — mit den wichtigsten Punkten und Fristen. Frei änderbar.
- Nach dem Öffnen kommt ein Versand-Vermerk ans Protokoll (protokolle.versand_vermerken).
"""
import re
from urllib.parse import quote

from .protokolle import datum_de, namen_vorne
from .vorlagen import ist_luecke, punkte as blatt_punkte

TOENE = ("foermlich", "kollegial", "kurz")
TON_NAME = {"foermlich": "Förmlich", "kollegial": "Kollegial", "kurz": "Kurz"}


def art_text(vorlage_id: str) -> str:
    return {"telefon": "die Notiz zu unserem Telefonat", "begehung": "das Protokoll der Begehung"}.get(
        vorlage_id, "das Protokoll unserer Besprechung")


def empfaenger_vorschlag(p: dict, verfasser: str = "") -> list[str]:
    """Namen wie in der Namensliste („Nachname, Vorname“)."""
    if p.get("vorlage") == "telefon":
        gp = ((p.get("blatt") or {}).get("abschnitte") or {}).get("gespraech", {}).get("Gesprächspartner", "")
        return [gp] if gp and not ist_luecke(gp) else []
    if p.get("vorlage") == "begehung":
        return [n for n in p.get("teilnehmer") or [] if n != verfasser]
    return [n for n in p.get("teilnehmer") or [] if n != verfasser]


def namen_im_text(text: str, namen: list[str]) -> list[str]:
    """Welche Namen der Namensliste („Nachname, Vorname“) stehen im Text („Frank Brenner, Paula Probe“, „Herr Brenner“)?
    Ein Name zählt, wenn der Nachname als Wort vorkommt und — falls ein Vorname eingetragen ist — der Vorname auch bzw. nur dieser
    Nachname in der Liste steht (sonst wäre „Herr Müller“ bei zwei Müllers geraten)."""
    t = " " + re.sub(r"[^\wÄÖÜäöüß-]+", " ", str(text or "")).lower() + " "
    raus = []
    for n in namen:
        nach, _, vor = n.partition(", ")
        nach, vor = nach.strip().lower(), vor.strip().lower()
        if not nach or f" {nach} " not in t:
            continue
        gleich = [x for x in namen if x.split(", ")[0].strip().lower() == nach]
        if vor and f" {vor} " not in t and len(gleich) > 1:
            continue
        raus.append(n)
    return raus


def betreff(p: dict) -> str:
    return f"{p.get('vorlage_name', 'Protokoll')}: {p.get('titel', '')} vom {datum_de(p.get('datum', ''))}"


def textvorschlag(p: dict, vorlage: dict, ton: str, absender: str, firma: str = "", anrede_name: str = "") -> str:
    """Text wie im Dummy (textVorschlag) — Absender und Firma aus den Einstellungen statt fest. anrede_name: bei der Telefonnotiz
    „Herr/Frau Nachname“ des Gesprächspartners, sonst „Damen und Herren“."""
    art, t, d = art_text(p.get("vorlage", "")), p.get("titel", ""), datum_de(p.get("datum", ""))
    pk = blatt_punkte(p.get("blatt") or {}, vorlage, datum_de)
    liste = "\n".join("• " + x for x in pk)
    vor = (absender or "").split(" ")[0] if absender else ""
    if ton == "kurz":
        return f"{p.get('vorlage_name', 'Protokoll')} „{t}“ vom {d} im Anhang.\n" + (f"{liste}\n" if liste else "") + f"Gruß {vor}".rstrip()
    # ohne Aufgaben/Fristen keine leere Überschrift „Die wichtigsten Punkte:“ (0.1.14, Durchsicht 22.12.)
    if ton == "kollegial":
        return (f"Hallo zusammen,\n\nanbei {art} „{t}“ vom {d}.\n\n" + (f"Das Wichtigste:\n{liste}\n\n" if liste else "") +
                f"Falls etwas fehlt oder nicht stimmt, gebt mir bitte kurz Bescheid.\n\nViele Grüße\n{vor}")
    if anrede_name.startswith(("Herr ", "Frau ")):
        anr = f"Sehr geehrte{'r' if anrede_name.startswith('Herr') else ''} {anrede_name},"
    else:
        anr = f"Guten Tag {anrede_name}," if anrede_name else "Sehr geehrte Damen und Herren,"
    gruss = "\n".join(x for x in (absender, firma) if x)
    return (f"{anr}\n\nanbei erhalten Sie {art} „{t}“ vom {d}.\n\n" + (f"Die wichtigsten Punkte:\n{liste}\n\n" if liste else "") +
            "Bitte prüfen Sie Ihre Punkte und melden Sie sich innerhalb einer Woche, falls etwas fehlt oder nicht zutrifft.\n\n"
            f"Mit freundlichen Grüßen\n{gruss}")


def adressen(namen: list[str], kontakte: dict, weg: str) -> list[tuple[str, str]]:
    """Gewählte Namen → [(Name, E-Mail bzw. Handy)] — nur, wer für diesen Weg eine Angabe hat."""
    i = 0 if weg == "mail" else 1
    raus = []
    for n in namen:
        k = kontakte.get(n) or ("", "")
        w = (k[i] if len(k) > i else "") or ""
        if w.strip():
            raus.append((n, w.strip()))
    return raus


def handy_international(nr: str, land: str = "49") -> str:
    """„+49 170 1111111“ / „0170 1111111“ / „0049 …“ → „491701111111“ (für wa.me / whatsapp://)."""
    t = re.sub(r"[^\d+]", "", str(nr or ""))
    if t.startswith("+"):
        return t[1:]
    if t.startswith("00"):
        return t[2:]
    if t.startswith("0"):
        return land + t[1:]
    return t


def _as(s: str) -> str:
    """Text für AppleScript in Anführungszeichen."""
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", '" & return & "') + '"'


def applescript_mail(programm: str, an: list[tuple[str, str]], betreff_text: str, text: str, anhaenge: list[str]) -> str:
    """Skript, das eine fertige Mail SICHTBAR öffnet (nie sendet). programm: "mail" (Apple Mail) | "outlook"."""
    if programm == "outlook":
        zeilen = ['tell application "Microsoft Outlook"',
                  f'  set m to make new outgoing message with properties {{subject:{_as(betreff_text)}, plain text content:{_as(text)}}}']
        for name, adr in an:
            zeilen.append(f'  make new to recipient at m with properties {{email address:{{name:{_as(name)}, address:{_as(adr)}}}}}')
        for a in anhaenge:
            zeilen.append(f'  make new attachment at m with properties {{file:(POSIX file {_as(a)})}}')
        zeilen += ["  open m", "  activate", "end tell"]
        return "\n".join(zeilen)
    zeilen = ['tell application "Mail"',
              f'  set m to make new outgoing message with properties {{subject:{_as(betreff_text)}, content:{_as(text)}, visible:true}}',
              "  tell m"]
    for name, adr in an:
        zeilen.append(f'    make new to recipient at end of to recipients with properties {{name:{_as(name)}, address:{_as(adr)}}}')
    for a in anhaenge:
        zeilen.append(f'    make new attachment with properties {{file name:(POSIX file {_as(a)})}} at after the last paragraph')
    zeilen += ["  end tell", "  activate", "end tell"]
    return "\n".join(zeilen)


def whatsapp_adresse(text: str, nummer: str = "") -> str:
    """whatsapp://send?…  — mit genau einer Nummer direkt in diesen Chat, sonst wählt man Chat/Gruppe in WhatsApp."""
    teile = []
    if nummer:
        teile.append("phone=" + handy_international(nummer))
    teile.append("text=" + quote(text, safe=""))
    return "whatsapp://send?" + "&".join(teile)


def anzeige_name(n: str) -> str:
    return namen_vorne(n)
