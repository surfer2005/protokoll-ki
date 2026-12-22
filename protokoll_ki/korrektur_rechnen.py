"""Korrigieren (0.1.14): das RECHNEN macht Python, nicht das Modell. Das Modell liest nur ab, was im Protokoll steht (Zahlen als Text,
so wie geschrieben); hier wird nachgerechnet und verglichen:

  Kalibriergerade   lineare Regression aus der Kalibriertabelle (alle Einzelwerte) → m, b, R² — Vergleich mit der Gleichung im Protokoll
  Proben            c = (E − b) / m mit der Gleichung des Protokolls, Konzentration = c × VF, Mittelwert, %-Abweichung vom Mittelwert,
                    %-Abweichung vom Sollwert, Vergleich der Proben untereinander
  Punktevorschlag   nach dem Punkteschema des Erwartungshorizonts (Stufen, Grenzen) — die Note vergibt die Lehrkraft

Ein Wert im Protokoll „passt“, wenn er höchstens eine Einheit seiner letzten Stelle abweicht (Runden/Abschneiden) — auch, wenn er
richtig aus einem schon gerundeten Wert des Protokolls weitergerechnet ist. Weicht er ab und passt zu einem anderen Rechenweg, wird
der Rechenweg genannt (nicht bewertet). Unlesbares bleibt „nicht lesbar“. Reine Teile ohne Qt — testbar."""
import re
from decimal import ROUND_HALF_UP, Decimal

NICHT_LESBAR = "nicht lesbar"


# ---------- Zahlen ----------
def zahl(x) -> float | None:
    """„0,002194“, „−0,001414“, „+1,108 %“, „1.234,5“, 3.125 → float; leer/unlesbar → None."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    t = str(x).strip().replace("−", "-").replace("–", "-").replace(" ", "").replace(" ", "")
    t = re.sub(r"(%|µg/ml|ug/ml|mg/ml|ml|µl|g)$", "", t, flags=re.I)
    if not t or NICHT_LESBAR in str(x).lower():
        return None
    if "," in t and "." in t:
        t = t.replace(".", "")
    t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def stellen(x) -> int | None:
    """Nachkommastellen, wie sie im Protokoll stehen („61,720“ → 3). Zahl ohne Text → None."""
    if not isinstance(x, str):
        return None
    t = x.strip().replace("−", "-")
    m = re.search(r"[.,](\d+)\s*(%|µg/ml|ug/ml)?\s*$", t)
    return len(m.group(1)) if m else 0


def lesbar(x) -> bool:
    return x is not None and str(x).strip() != "" and NICHT_LESBAR not in str(x).lower()


def runden(x: float, n: int) -> float:
    return float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP))


def de(x, n: int = 3, vorzeichen: bool = False) -> str:
    """Kaufmännisch gerundet (nicht Banker's Rounding) mit Komma: 96,1875 → „96,188“."""
    if x is None:
        return "–"
    q = Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP)
    s = f"{q:f}".replace("-", "−").replace(".", ",")
    if vorzeichen and q > 0:
        s = "+" + s
    return s


def passt(protokoll, kandidaten) -> bool:
    """Steht im Protokoll (Text) einer der Kandidaten — höchstens eine Einheit der letzten Stelle daneben?"""
    p = zahl(protokoll)
    if p is None:
        return False
    d = stellen(protokoll)
    tol = 10 ** -(d if d is not None else 3) * 1.0000001 + 1e-12
    return any(k is not None and abs(p - k) <= tol for k in kandidaten)


def pruefung(protokoll, richtig, kandidaten=(), wege: dict | None = None) -> dict:
    """Ein Wert: was steht da, was ist richtig, passt es? `kandidaten` = weitere richtige Rechnungen (aus gerundeten Werten des Protokolls);
    `wege` = {Name: Wert} anderer Rechenwege — passt der Wert zu einem davon, wird er genannt."""
    aus = {"protokoll": protokoll if lesbar(protokoll) else (NICHT_LESBAR if protokoll and NICHT_LESBAR in str(protokoll).lower() else None),
           "rechnung": richtig, "stand": "", "rechenweg": None}
    if aus["protokoll"] is None:
        aus["stand"] = "fehlt"
    elif aus["protokoll"] == NICHT_LESBAR:
        aus["stand"] = NICHT_LESBAR
    elif richtig is None:
        aus["stand"] = "nicht nachrechenbar"
    elif passt(protokoll, [richtig, *kandidaten]):
        aus["stand"] = "passt"
    else:
        aus["stand"] = "weicht ab"
        for name, w in (wege or {}).items():
            if passt(protokoll, [w]):
                aus["rechenweg"] = name
                break
    return aus


# ---------- Kalibriergerade ----------
def regression(punkte: list[tuple[float, float]]) -> dict | None:
    """Lineare Regression y = m·x + b über alle Einzelwerte (wie Excel-Trendlinie). Weniger als 2 verschiedene x → None."""
    p = [(float(x), float(y)) for x, y in punkte if x is not None and y is not None]
    if len({x for x, _ in p}) < 2:
        return None
    n = len(p); mx = sum(x for x, _ in p) / n; my = sum(y for _, y in p) / n
    sxx = sum((x - mx) ** 2 for x, _ in p); sxy = sum((x - mx) * (y - my) for x, y in p); syy = sum((y - my) ** 2 for _, y in p)
    m = sxy / sxx; b = my - m * mx
    return {"m": m, "b": b, "r2": (sxy * sxy / (sxx * syy)) if syy else 1.0, "n": n}


def kalibrier_punkte(kal: list[dict]) -> list[tuple[float, float]]:
    aus = []
    for z in kal or []:
        c = zahl(z.get("c"))
        for k in ("e1", "e2"):
            e = zahl(z.get(k))
            if c is not None and e is not None:
                aus.append((c, e))
    return aus


# ---------- Auswertung ----------
def _mw(a, b):
    return (a + b) / 2 if a is not None and b is not None else None


def _proz(wert, bezug):
    return (wert - bezug) / bezug * 100 if wert is not None and bezug not in (None, 0) else None


def auswerten(werte: dict, rechnung: dict | None = None) -> dict:
    """werte = was das Modell im Protokoll abgelesen hat (Zahlen als Text); rechnung = Teil „rechnung“ des Erwartungshorizonts
    (Proben mit VF, Sollwert). → Nachrechnung mit je Wert {protokoll, rechnung, stand, rechenweg} und Liste der Abweichungen."""
    rechnung = rechnung or {}
    werte = werte or {}
    kal = werte.get("kalibrierung") or []
    reg = regression(kalibrier_punkte(kal))
    gl = werte.get("gleichung") or {}
    gm, gb, gr = zahl(gl.get("m")), zahl(gl.get("b")), zahl(gl.get("r2"))
    aus: dict = {"regression": reg, "gleichung": {}, "proben": [], "abweichungen": [], "sollwert": None, "vergleich": None,
                 "kalibrierung": kal, "doppel_kal": []}
    seite_gl = str(gl.get("seite") or "").strip()
    seite_t = lambda s: (f"S. {s}: " if s else "")                       # noqa: E731
    if reg:
        aus["gleichung"] = {"m": pruefung(gl.get("m"), reg["m"]), "b": pruefung(gl.get("b"), reg["b"]),
                            "r2": pruefung(gl.get("r2"), reg["r2"])}
        for k, name in (("m", "Steigung"), ("b", "Achsenabschnitt"), ("r2", "R²")):
            p = aus["gleichung"][k]
            if p["stand"] == "weicht ab":
                aus["abweichungen"].append({"seite": seite_gl, "text": f"{seite_t(seite_gl)}{name} im Protokoll „{p['protokoll']}“ — aus der "
                                            f"Kalibriertabelle nachgerechnet {de(p['rechnung'], 6)}"})
    for z in kal:
        a, b = zahl(z.get("e1")), zahl(z.get("e2"))
        aus["doppel_kal"].append({"c": z.get("c"), "delta": round(abs(a - b), 6) if a is not None and b is not None else None})
    # Gleichung zum Nachrechnen: die des Protokolls (so hat die Schülerin gerechnet), sonst die nachgerechnete
    m, b = (gm, gb) if gm not in (None, 0) and gb is not None else ((reg["m"], reg["b"]) if reg else (None, None))
    aus["gleichung_benutzt"] = "protokoll" if gm not in (None, 0) and gb is not None else ("regression" if reg else None)
    # Sollwert: Erwartungshorizont, sonst wie im Protokoll angegeben („bitte bestätigen“)
    soll = zahl(rechnung.get("sollwert"))
    if soll is not None:
        aus["sollwert"] = {"wert": soll, "quelle": "horizont"}
    elif zahl(werte.get("sollwert")) is not None:
        aus["sollwert"] = {"wert": zahl(werte.get("sollwert")), "quelle": "protokoll"}
    soll = aus["sollwert"]["wert"] if aus["sollwert"] else None
    vf_soll = {str(p.get("name") or "").strip().lower(): zahl(p.get("vf")) for p in rechnung.get("proben") or []}
    for i, pr in enumerate(werte.get("proben") or []):
        name = str(pr.get("name") or f"Probe {i + 1}").strip()
        s = str(pr.get("seite") or "").strip()
        vf_p = zahl(pr.get("vf"))
        vfs = vf_soll.get(name.lower())
        if vfs is None and i < len(rechnung.get("proben") or []):
            vfs = zahl(rechnung["proben"][i].get("vf"))
        vf = vfs if vfs is not None else vf_p
        e = [zahl(pr.get("e1")), zahl(pr.get("e2"))]
        # c wird wie im Protokoll mit seinen Nachkommastellen (sonst 3) aufgeschrieben und damit weitergerechnet (Schulweg)
        c = [runden((x - b) / m, stellen(pr.get(f"c{j + 1}")) or 3) if x is not None and m else None for j, x in enumerate(e)]
        c_p = [zahl(pr.get("c1")), zahl(pr.get("c2"))]
        k = [(x * vf) if x is not None and vf else None for x in c]
        k_folge = [(x * vf_p) if x is not None and vf_p else None for x in c_p]       # aus den gerundeten c des Protokolls
        k_p = [zahl(pr.get("k1")), zahl(pr.get("k2"))]
        mw = _mw(*k)
        mw_folge = _mw(*k_p)
        r = {"name": name, "seite": s, "vf": pruefung(pr.get("vf"), vfs) if vfs is not None else
             {"protokoll": pr.get("vf"), "rechnung": None, "stand": "kein Sollwert", "rechenweg": None},
             "e": [pr.get("e1"), pr.get("e2")], "c": [], "konz": [], "mw": None, "abw_mw": [], "abw_soll": [], "mw_soll": None}
        for j in range(2):
            r["c"].append(pruefung(pr.get(f"c{j + 1}"), c[j]))
            r["konz"].append(pruefung(pr.get(f"k{j + 1}"), k[j], [k_folge[j]]))
        r["mw"] = pruefung(pr.get("mw"), mw, [mw_folge])
        # %-Abweichung vom Mittelwert: richtig (Einzelwert − MW)/MW · 100; andere Wege nur nennen
        for j in range(2):
            richtig = _proz(k[j], mw)
            folge = _proz(k_p[j], mw_folge)
            wege = {}
            if k_p[j] is not None and mw_folge:
                wege = {"(Mittelwert − Einzelwert) / Einzelwert": (mw_folge - k_p[j]) / k_p[j] * 100 if k_p[j] else None,
                        "(Einzelwert − Mittelwert) / Einzelwert": (k_p[j] - mw_folge) / k_p[j] * 100 if k_p[j] else None,
                        "(Mittelwert − Einzelwert) / Mittelwert (Vorzeichen vertauscht)": (mw_folge - k_p[j]) / mw_folge * 100}
            r["abw_mw"].append(pruefung(pr.get(f"abw{j + 1}"), richtig, [folge], wege))
        if soll is not None:
            for j in range(2):
                # Bezug: die Konzentration des Protokolls, wenn sie passt (kein Folgefehler), sonst die nachgerechnete
                basis = zahl(r["konz"][j]["protokoll"]) if r["konz"][j]["stand"] == "passt" else k[j]
                richtig = _proz(basis, soll)
                folge = _proz(k_p[j], soll)
                wege = {"(Sollwert − Einzelwert) / Sollwert (Vorzeichen vertauscht)": (-folge if folge is not None else None),
                        "(Einzelwert − Sollwert) / Einzelwert": ((k_p[j] - soll) / k_p[j] * 100) if k_p[j] else None}
                r["abw_soll"].append(pruefung(pr.get(f"soll_abw{j + 1}"), richtig, [folge], wege))
            r["mw_soll"] = _proz(mw, soll)
        # Abweichungen für die Fehlerliste
        def merken(was: str, p: dict, n: int = 3, proz: bool = False, s=s):
            if p["stand"] == "weicht ab":
                t = (f"{seite_t(s)}{name}, {was}: „{p['protokoll']}“ — nachgerechnet {de(p['rechnung'], n, proz)}{' %' if proz else ''}")
                if p.get("rechenweg"):
                    t += f" (gerechnet als {p['rechenweg']})"
                aus["abweichungen"].append({"seite": s, "text": t})
        if r["vf"].get("stand") == "weicht ab":
            merken("Verdünnungsfaktor", r["vf"])
        for j, mn in enumerate(("I", "II")):
            merken(f"c {mn}", r["c"][j]); merken(f"Konzentration {mn}", r["konz"][j])
        merken("Mittelwert", r["mw"])
        for j, mn in enumerate(("I", "II")):
            merken(f"%-Abweichung {mn} vom Mittelwert", r["abw_mw"][j], 3, True)
        for j, mn in enumerate(("I", "II")):
            if r["abw_soll"]:
                merken(f"%-Abweichung {mn} vom Sollwert", r["abw_soll"][j], 3, True)
        aus["proben"].append(r)
    ps = aus["proben"]
    if len(ps) >= 2 and ps[0]["mw"]["rechnung"] is not None and ps[1]["mw"]["rechnung"] is not None:
        a, b2 = ps[0]["mw"]["rechnung"], ps[1]["mw"]["rechnung"]
        aus["vergleich"] = {"diff": b2 - a, "prozent": _proz(b2, a), "zum_mittel": abs(a - b2) / ((a + b2) / 2) * 100,
                            "namen": (ps[0]["name"], ps[1]["name"])}
    return aus


# ---------- Punktevorschlag nach Punkteschema ----------
def _stufe(wert, stufen, abs_wert=True, kleiner_gleich=True):
    """stufen = [[grenze, punkte], …]. kleiner_gleich: |wert| ≤ grenze → punkte (erste passende); sonst wert ≥ grenze → punkte."""
    if wert is None:
        return None
    w = abs(wert) if abs_wert else wert
    for g, p in stufen or []:
        if (w <= g + 1e-9) if kleiner_gleich else (w >= g - 1e-12):
            return float(p)
    return 0.0


def _konz_protokoll(probe: dict, j: int):
    """Konzentration, wie sie im Protokoll steht (sonst nachgerechnet) — Grundlage der Punkte wie bisher."""
    k = probe["konz"][j]
    return zahl(k["protokoll"]) if k["protokoll"] not in (None, NICHT_LESBAR) else k["rechnung"]


def _probe(ausw: dict, name) -> dict | None:
    for i, p in enumerate(ausw.get("proben") or []):
        if (isinstance(name, int) and i == name) or str(p["name"]).lower() == str(name).lower():
            return p
    return None


def zeile_punkte(z: dict, ausw: dict, stati: dict | None = None) -> dict:
    """Eine Zeile des Punkteschemas → {text, max, punkte (None = offen), info, zaehlt}."""
    art = z.get("art") or "manuell"
    mx = float(z.get("punkte") or 0)
    aus = {"text": z.get("text") or "", "max": mx, "punkte": None, "info": "", "zaehlt": z.get("zaehlt", True), "art": art}
    stati = stati or {}
    if art == "kal_sollbereich":
        kal = ausw.get("kalibrierung") or []
        if kal:
            letzte = max(kal, key=lambda r: zahl(r.get("c")) or 0)
            e = [zahl(letzte.get("e1")), zahl(letzte.get("e2"))]
            aus["info"] = "E = " + " / ".join(de(x) for x in e)
            von, bis = zahl(z.get("von")), zahl(z.get("bis"))
            if von is None or bis is None:
                aus["info"] += " · Sollbereich fehlt im Erwartungshorizont"
            else:
                je = float(z.get("je") or mx / 2)
                aus["punkte"] = sum(je for x in e if x is not None and von <= x <= bis)
    elif art == "kal_doppel":
        deltas = [d["delta"] for d in ausw.get("doppel_kal") or [] if d["delta"] is not None]
        if deltas:
            p = sum(_stufe(d, z.get("grenzen") or [[0.006, 1], [0.007, 0.5]]) for d in deltas)
            aus["punkte"] = min(p, mx) if mx else p
            aus["info"] = "Δ: " + " / ".join(de(d) for d in deltas)
    elif art == "r2":
        g = ausw.get("gleichung") or {}
        r = zahl((g.get("r2") or {}).get("protokoll")) if g else None
        if r is None and ausw.get("regression"):
            r = ausw["regression"]["r2"]
        if r is not None:
            aus["punkte"] = _stufe(r, z.get("stufen"), abs_wert=False, kleiner_gleich=False)
            aus["info"] = f"R² = {de(r, 6)}"
    elif art in ("soll_abw", "doppel_abw"):
        p = _probe(ausw, z.get("probe", 0))
        if p:
            if art == "soll_abw":
                soll = (ausw.get("sollwert") or {}).get("wert")
                k = _konz_protokoll(p, int(z.get("messung", 1)) - 1)
                x = _proz(k, soll)
                if x is not None:
                    aus["punkte"] = _stufe(x, z.get("stufen")); aus["info"] = f"{de(k, 2)} µg/ml · {de(x, 2, True)} %"
            else:
                a, b = _konz_protokoll(p, 0), _konz_protokoll(p, 1)
                mw = _mw(a, b)
                if mw:
                    x = abs(a - mw) / mw * 100
                    aus["punkte"] = _stufe(x, z.get("stufen")); aus["info"] = f"MW {de(mw, 2)} · ±{de(x, 2)} %"
    elif art in ("abw_mw_richtig", "abw_soll_richtig"):
        je = float(z.get("je") or 0.5)
        schl = "abw_mw" if art == "abw_mw_richtig" else "abw_soll"
        teile, summe = [], 0.0
        for p in ausw.get("proben") or []:
            werte = p.get(schl) or []
            pp = sum(je for w in werte if w["stand"] == "passt")
            summe += pp; teile.append(f"{p['name']} {pp:g}".replace(".", ","))
        if ausw.get("proben"):
            aus["punkte"] = min(summe, mx) if mx else summe; aus["info"] = " · ".join(teile)
    elif art == "proben_vergleich":
        v = ausw.get("vergleich")
        if v:
            aus["punkte"] = _stufe(v["zum_mittel"], z.get("stufen")); aus["info"] = f"{de(v['zum_mittel'], 1)} %"
    elif art == "pruefpunkt":
        st = stati.get(str(z.get("nr")))
        if st:
            aus["punkte"] = {"ok": mx, "mitte": mx / 2, "fehlt": 0.0}.get(st)
            aus["info"] = {"ok": "✓", "mitte": "– (halbe Punkte vorgeschlagen)", "fehlt": "✗"}.get(st, "")
    return aus


def punkte_vorschlag(schema: list[dict], ausw: dict, stati: dict | None = None) -> dict:
    """→ {zeilen, summe, max, offen (Anzahl noch zu entscheiden)}. max = Summe der zählenden Zeilen; offene Zeilen zählen mit 0."""
    zeilen = [zeile_punkte(z, ausw, stati) for z in schema or []]
    mx = sum(z["max"] for z in zeilen if z["zaehlt"])
    summe = sum(z["punkte"] or 0 for z in zeilen if z["zaehlt"])
    return {"zeilen": zeilen, "summe": summe, "max": mx, "offen": sum(1 for z in zeilen if z["zaehlt"] and z["punkte"] is None)}
