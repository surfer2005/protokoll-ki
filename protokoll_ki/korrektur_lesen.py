"""Korrigieren (0.1.14): ein Schülerprotokoll lesen und prüfen. Das Modell (mit Bildverständnis, auf diesem oder dem anderen Mac) LIEST nur:

  1. jede Seite als Bild (pdfium) + Texterkennung (Apples Vision) als Hilfe → Abschrift der Seite, „[nicht lesbar]“ statt Raten
  2. aus den Abschriften: Befund je Prüfpunkt (✓ / – / ✗ mit Seite), Fehler mit Seite und Stelle, Vergessenes — es vergibt keine Punkte
  3. aus den Abschriften: Messwerte und Ergebnisse GENAU so, wie sie dastehen (Zahlen als Text)

RECHNEN tut danach Python (korrektur_rechnen), Punkte schlägt das Punkteschema vor. Dazu: Erwartungshorizont aus Versuchsvorschrift und
Protokollschema vorschlagen (die Lehrkraft bestätigt). `rechner` = Engine (dieser Mac) oder FernRechner (anderer Mac) — gleiche Aufrufe."""
import io
import json
from pathlib import Path

from . import korrektur_rechnen as kr
from .entwurf import json_finden

MAX_KANTE = 1600          # Handschrift braucht etwas mehr als Belege (seite.MAX_KANTE 1400)
NICHT_ERFINDEN = ("Erfinde nichts. Was du nicht sicher lesen kannst, schreibst du als „[nicht lesbar]“ — nie raten, nie ergänzen, "
                  "was dort stehen müsste.")


class Abgebrochen(Exception):
    pass


# ---------- Seiten ----------
def seiten_png(pdf: Path, kante: int = MAX_KANTE) -> list[bytes]:
    """Alle Seiten als PNG (längste Kante höchstens `kante`)."""
    import pypdfium2 as pdfium
    from .seite import PDFIUM_SPERRE
    raus = []
    with PDFIUM_SPERRE:
        doc = pdfium.PdfDocument(str(pdf))
        try:
            for i in range(len(doc)):
                s = doc[i]; b, h = s.get_size()
                bild = s.render(scale=kante / max(b, h)).to_pil()
                if bild.mode not in ("RGB", "L"):
                    bild = bild.convert("RGB")
                buf = io.BytesIO(); bild.save(buf, "PNG", optimize=True); raus.append(buf.getvalue())
        finally:
            doc.close()
    return raus


def dokument_text(pfad: Path, ocr=None) -> str:
    """Text einer Vorschrift bzw. eines Protokollschemas (PDF alle Seiten, Word, Text; ohne Textebene Vision je Seite)."""
    pfad = Path(pfad)
    if pfad.suffix.lower() == ".pdf":
        from .ablage_lesen import pdf_text
        t = pdf_text(pfad, seiten=60)
        if len(t.strip()) < 30 and ocr is not None:
            t = "\n\n".join(ocr(p) for p in seiten_png(pfad, 1400))
        return t
    if pfad.suffix.lower() in (".txt", ".md"):
        return pfad.read_text("utf-8", errors="replace")
    from .ablage_lesen import text_lesen
    return text_lesen(pfad, ocr)


# ---------- Aufträge an das Modell ----------
def seite_auftrag(nr: int, gesamt: int, versuch: str, ocr_text: str) -> str:
    t = (f"Du liest Seite {nr} von {gesamt} eines Schülerprotokolls zum Laborversuch „{versuch}“. Schreibe ab, was auf der Seite steht — "
         "Handschrift, gedruckten Text, Tabellen (Zeile für Zeile, Zellen mit „|“ getrennt), Grafiken (Überschrift, Achsen, Legende, "
         "Gleichung, R²), Rechnungen mit allen Zahlen und Einheiten genau so, wie sie dastehen. " + NICHT_ERFINDEN +
         ' Antworte NUR mit JSON {"art": "hand|druck|tabelle|grafik|leer", "seitenzahl": "die auf der Seite geschriebene Seitenzahl '
         'oder leer", "name": "Name der Schülerin/des Schülers, falls auf der Seite, sonst leer", "inhalt": "Abschrift"}.')
    if ocr_text.strip():
        t += "\n\nTexterkennung dieser Seite auf dem Mac (kann Lesefehler enthalten, besonders bei Handschrift, nur als Hilfe):\n" + ocr_text[:4000]
    return t


def horizont_text(v: dict, mit_punkten: bool = True) -> str:
    teile = [f"Versuch: {v.get('name', '')} {v.get('fassung', '')}".strip()]
    if v.get("vorschrift"):
        teile.append("Versuchsvorschrift (maßgeblich):\n" + v["vorschrift"])
    if v.get("schema"):
        teile.append("Protokollschema (daran halten sich die Schüler):\n" + v["schema"])
    if v.get("sollwerte"):
        teile.append("Sollwerte:\n" + "\n".join(f"- {s['name']}: {s.get('wert') or '(nicht festgelegt)'}"
                                                 + (f" ({s['hinweis']})" if s.get("hinweis") else "") for s in v["sollwerte"]))
    if v.get("hinweise"):
        teile.append("Hinweise: " + v["hinweise"])
    if mit_punkten:
        teile.append("Prüfpunkte:\n" + "\n".join(f"{p['nr']} {p['text']}" for p in v.get("pruefpunkte") or []))
    return "\n\n".join(teile)


def seiten_text(seiten: list[dict]) -> str:
    return "\n\n".join(f"=== PDF-Seite {s['nr']} ({s.get('art', '')}" + (f", Seitenzahl „{s['seitenzahl']}“" if s.get("seitenzahl") else "")
                       + f") ===\n{s.get('inhalt', '')}" for s in seiten)


PRUEFEN_SYSTEM = ("Du prüfst ein Schülerprotokoll gegen den Erwartungshorizont. Beim Protokoll werden FEHLER GEZÄHLT, du vergibst keine "
                  "Punkte und keine Note. Für jeden genannten Prüfpunkt: stand „ok“ (vorhanden und richtig), „mitte“ (vorhanden, aber "
                  "fehlerhaft oder unvollständig) oder „fehlt“; seite = PDF-Seite(n), wo es steht; befund = konkret, was dasteht und was "
                  "fehlt oder falsch ist (kurz, mit Zitat in „…“). Rechnet jemand anders als die Sollrechnung, notiere den Rechenweg, "
                  "bewerte ihn nicht selbst. " + NICHT_ERFINDEN + " Antworte NUR mit JSON "
                  '{"punkte": [{"nr": 1, "stand": "ok|mitte|fehlt", "seite": "…", "befund": "…"}], '
                  '"fehler": [{"seite": "…", "stelle": "Zitat und was falsch ist"}], "vergessen": ["…"], "nicht_lesbar": ["…"], '
                  '"rechenwege": ["…"]}.')

WERTE_SYSTEM = ("Lies aus dem Schülerprotokoll die Messwerte und Ergebnisse GENAU so ab, wie sie dort stehen — Zahlen als Text mit "
                "Komma und allen Stellen, wie geschrieben, Vorzeichen mit. Rechne NICHTS selbst aus, ergänze nichts. Fehlt ein Wert: null; "
                "steht er da, ist aber nicht lesbar: „nicht lesbar“. Antworte NUR mit JSON "
                '{"kalibrierung": [{"c": "…", "e1": "…", "e2": "…"}], "gleichung": {"m": "Steigung", "b": "Achsenabschnitt mit '
                'Vorzeichen", "r2": "…", "seite": "…"}, "proben": [{"name": "…", "vf": "…", "e1": "…", "e2": "…", "c1": "…", "c2": "…", '
                '"k1": "Konzentration I (c × VF)", "k2": "…", "mw": "Mittelwert", "abw1": "%-Abweichung I vom Mittelwert", "abw2": "…", '
                '"soll_abw1": "%-Abweichung I vom Sollwert", "soll_abw2": "…", "seite": "…"}], "sollwert": "im Protokoll genannter '
                'Sollwert oder null", "geraet": "Fotometer (Firma/Typ/Nr.) oder null", "name": "Name oder null"}.')

HORIZONT_SYSTEM = ("Du bereitest für eine Lehrkraft den Erwartungshorizont eines Laborversuchs vor — aus der Versuchsvorschrift und dem "
                   "Protokollschema. Schlage vor: Sollwerte (was die Schüler berechnen bzw. angeben müssen, mit dem Wert, NUR wenn er "
                   "sich aus der Vorschrift ergibt — sonst Wert leer lassen), Prüfpunkte in der Reihenfolge des Protokollschemas "
                   "(kurz, prüfbar) und die Proben mit Verdünnungsfaktor. " + NICHT_ERFINDEN + " Antworte NUR mit JSON "
                   '{"sollwerte": [{"name": "…", "wert": "…", "hinweis": "Rechenweg kurz"}], "pruefpunkte": ["…"], '
                   '"proben": [{"name": "…", "vf": "…"}], "einheit": "…"}.')


def _json(text: str) -> dict:
    d = json_finden(text)
    return d if isinstance(d, dict) else {}


def _stand(s) -> str:
    s = str(s or "").strip().lower()
    return {"ok": "ok", "✓": "ok", "passt": "ok", "mitte": "mitte", "–": "mitte", "-": "mitte", "f": "mitte", "fehlerhaft": "mitte",
            "fehlt": "fehlt", "✗": "fehlt", "x": "fehlt"}.get(s, "")


# ---------- Ablauf ----------
def lesen(pdf: Path, versuch: dict, rechner, ocr=lambda png: "", fortschritt=lambda text, prozent: None, halt=None,
          seiten_ordner: Path | None = None) -> dict:
    """PDF → Ergebnis {name, seiten, pruefpunkte, fehler, vergessen, nicht_lesbar, rechenwege, werte, rechnung, stand}."""
    def stop():
        if halt is not None and halt.is_set():
            raise Abgebrochen("abgebrochen")
    bilder = seiten_png(Path(pdf))
    n = len(bilder)
    seiten, namen = [], []
    for i, png in enumerate(bilder, 1):
        stop()
        fortschritt(f"Liest Seite {i} von {n} …", int(70 * (i - 1) / max(n, 1)))
        if seiten_ordner is not None:
            seiten_ordner.mkdir(parents=True, exist_ok=True); (seiten_ordner / f"{i}.png").write_bytes(png)
        try:
            o = ocr(png) or ""
        except Exception:  # noqa: BLE001 — Texterkennung ist nur Hilfe
            o = ""
        antwort, _e, _a = rechner.fragen(png, seite_auftrag(i, n, versuch.get("name", ""), o), 3000)
        d = _json(antwort)
        art = str(d.get("art") or ("leer" if not o.strip() else "hand"))
        seiten.append({"nr": i, "art": art, "seitenzahl": str(d.get("seitenzahl") or ""), "inhalt": str(d.get("inhalt") or o or ""),
                       "kurz": art})
        if d.get("name"):
            namen.append(str(d["name"]).strip())
    text = seiten_text(seiten)
    erg = {"seiten": seiten, "name": namen[0] if namen else "", "pruefpunkte": [], "fehler": [], "vergessen": [], "nicht_lesbar": [],
           "rechenwege": []}
    # Prüfpunkte in Paketen — lange Antworten werden sonst unzuverlässig
    pp = versuch.get("pruefpunkte") or []
    gefunden = {}
    for k in range(0, len(pp), 10):
        stop()
        teil = pp[k:k + 10]
        fortschritt(f"Prüft Punkte {teil[0]['nr']}–{teil[-1]['nr']} …", 70 + int(20 * k / max(len(pp), 1)))
        frage = (horizont_text(versuch, mit_punkten=False) + "\n\nZu prüfende Prüfpunkte:\n" + "\n".join(f"{p['nr']} {p['text']}" for p in teil)
                 + "\n\nProtokoll (Abschrift je PDF-Seite):\n" + text)
        d = _json(rechner.json_fragen(PRUEFEN_SYSTEM, frage, 4000))
        for x in d.get("punkte") or []:
            try:
                gefunden[int(x.get("nr"))] = x
            except (TypeError, ValueError):
                continue
        for schl in ("fehler", "vergessen", "nicht_lesbar", "rechenwege"):
            erg[schl] += [y for y in d.get(schl) or [] if y]
    for p in pp:
        x = gefunden.get(int(p["nr"])) or {}
        erg["pruefpunkte"].append({"nr": p["nr"], "text": p["text"], "stand": _stand(x.get("stand")), "seite": str(x.get("seite") or ""),
                                   "befund": str(x.get("befund") or ("vom Modell nicht beantwortet — bitte selbst prüfen" if not x else ""))})
    erg["fehler"] = [f if isinstance(f, dict) else {"seite": "", "stelle": str(f)} for f in erg["fehler"]]
    stop()
    fortschritt("Liest Messwerte ab …", 92)
    werte = {}
    if (versuch.get("rechnung") or {}).get("art", "kalibriergerade") == "kalibriergerade":
        werte = _json(rechner.json_fragen(WERTE_SYSTEM, horizont_text(versuch, mit_punkten=False) + "\n\nProtokoll:\n" + text, 3000))
    if not erg["name"] and werte.get("name"):
        erg["name"] = str(werte["name"])
    erg["werte"] = werte
    erg["stand"] = "fertig"
    fortschritt("Fertig", 100)
    return erg


def auswerten(p: dict, versuch: dict) -> dict:
    """Nachrechnung + Punktevorschlag aus dem gespeicherten Ergebnis (ohne Modell; nach jedem Umklicken neu)."""
    from .korrektur_daten import stati
    ausw = kr.auswerten(p.get("werte") or {}, versuch.get("rechnung") or {})
    return {"rechnung": ausw, "punkte": kr.punkte_vorschlag(versuch.get("punkteschema") or [], ausw, stati(p))}


def horizont_vorschlagen(vorschrift: str, schema: str, rechner) -> dict:
    """Vorschlag für Sollwerte, Prüfpunkte und Proben (alles „Vorschlag“, bis die Lehrkraft bestätigt)."""
    frage = "Versuchsvorschrift:\n" + (vorschrift or "(keine)") + "\n\nProtokollschema:\n" + (schema or "(keins)")
    d = _json(rechner.json_fragen(HORIZONT_SYSTEM, frage, 3000))
    return {"sollwerte": [{"name": str(s.get("name") or ""), "wert": str(s.get("wert") or ""), "hinweis": str(s.get("hinweis") or ""),
                           "pruefen": True} for s in d.get("sollwerte") or [] if isinstance(s, dict) and s.get("name")],
            "pruefpunkte": [{"nr": i + 1, "text": str(t.get("text") if isinstance(t, dict) else t)} for i, t in enumerate(d.get("pruefpunkte") or [])
                            if (t.get("text") if isinstance(t, dict) else t)],
            "proben": [{"name": str(p.get("name") or ""), "vf": str(p.get("vf") or "")} for p in d.get("proben") or [] if isinstance(p, dict)],
            "einheit": str(d.get("einheit") or "")}


def fehlerliste(p: dict, ausw: dict) -> list[dict]:
    """Fehler zum Markieren: vom Modell gefundene + Abweichungen beim Nachrechnen (doppelte Stellen nur einmal)."""
    weg = set(p.get("gestrichen") or [])
    aus = [{"seite": str(f.get("seite") or ""), "stelle": str(f.get("stelle") or ""), "quelle": "gelesen"} for f in p.get("fehler") or []]
    for a in (ausw.get("rechnung") or {}).get("abweichungen") or []:
        aus.append({"seite": a.get("seite", ""), "stelle": a["text"], "quelle": "nachgerechnet"})
    for f in p.get("fehler_eigene") or []:
        aus.append({"seite": f.get("seite", ""), "stelle": f.get("stelle", ""), "quelle": "eigene"})
    return [f for f in aus if f["stelle"] and f["stelle"] not in weg]


def json_text(d) -> str:
    return json.dumps(d, ensure_ascii=False)
