"""Korrigieren (0.1.14): Ausgabe als Word — Fehlerlisten je Person, Punktevergabe für alle, Zusammenfassung des Durchgangs.
Gleiche Machart wie die übrige Word-Ausgabe der App (python-docx, Tabellen mit Gitter, Kopfzeile farbig)."""
from pathlib import Path

from . import korrektur_rechnen as kr
from .korrektur_daten import ZEICHEN, fehler_zahl, gruppe_offen, stati
from .korrektur_lesen import auswerten, fehlerliste


def _dokument():
    import docx
    from docx.shared import Cm, Pt
    d = docx.Document()
    s = d.sections[0]
    for r in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(s, r, Cm(2))
    d.styles["Normal"].font.name = "Arial"; d.styles["Normal"].font.size = Pt(10)
    return d


def _farbe(zelle, hexwert: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tc = zelle._tc.get_or_add_tcPr(); sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), hexwert); tc.append(sh)


def _tabelle(d, kopf: list[str], zeilen: list[list[str]]):
    t = d.add_table(rows=1, cols=len(kopf)); t.style = "Table Grid"
    for i, k in enumerate(kopf):
        t.rows[0].cells[i].text = k; _farbe(t.rows[0].cells[i], "DDEDE7")
        for r in t.rows[0].cells[i].paragraphs[0].runs:
            r.bold = True
    for z in zeilen:
        c = t.add_row().cells
        for i, x in enumerate(z):
            c[i].text = str(x if x is not None else "")
    return t


def titel(v: dict, dg: dict) -> str:
    return " · ".join(x for x in (v.get("name"), v.get("fassung"), dg.get("klasse"), dg.get("datum")) if x)


def _messwerte(d, ausw: dict) -> None:
    r = ausw["rechnung"]
    kal = r.get("kalibrierung") or []
    if kal:
        _tabelle(d, ["c", "E I", "E II"], [[z.get("c"), z.get("e1"), z.get("e2")] for z in kal])
    g = r.get("gleichung") or {}
    reg = r.get("regression")
    if reg:
        d.add_paragraph(f"Aus der Kalibriertabelle nachgerechnet: E = {kr.de(reg['m'], 6)} · c {'+' if reg['b'] >= 0 else '−'} "
                        f"{kr.de(abs(reg['b']), 6)}, R² = {kr.de(reg['r2'], 6)}. Im Protokoll: m „{(g.get('m') or {}).get('protokoll') or '–'}“, "
                        f"b „{(g.get('b') or {}).get('protokoll') or '–'}“, R² „{(g.get('r2') or {}).get('protokoll') or '–'}“.")
    zeilen = []
    for p in r.get("proben") or []:
        def w(x, n=3, proz=False):
            if x["stand"] == "passt":
                return f"{x['protokoll']} ✓"
            if x["stand"] in ("fehlt", kr.NICHT_LESBAR):
                return f"{x['stand']} (→ {kr.de(x['rechnung'], n, proz)})"
            return f"{x['protokoll']} → {kr.de(x['rechnung'], n, proz)}" + (f" ({x['rechenweg']})" if x.get("rechenweg") else "")
        zeilen.append([p["name"], " / ".join(str(e or "–") for e in p["e"]), " / ".join(w(c) for c in p["c"]),
                       " / ".join(w(k) for k in p["konz"]), w(p["mw"]), " / ".join(w(a, 3, True) for a in p["abw_mw"]),
                       " / ".join(w(a, 3, True) for a in p["abw_soll"]) or "–"])
    if zeilen:
        d.add_paragraph("Proben — im Protokoll ✓ = passt, sonst „Protokoll → nachgerechnet“:")
        _tabelle(d, ["Probe", "E I / II", "c I / II", "Konz. I / II", "Mittelwert", "%-Abw. vom MW", "%-Abw. vom Sollwert"], zeilen)
    v = r.get("vergleich")
    if v:
        d.add_paragraph(f"Vergleich {v['namen'][0]} ↔ {v['namen'][1]}: Differenz der Mittelwerte {kr.de(v['diff'], 2)} "
                        f"({kr.de(v['prozent'], 1, True)} %).")


def fehlerlisten(v: dict, dg: dict, protokolle: list[dict], ziel: Path) -> Path:
    d = _dokument()
    d.add_paragraph().add_run(f"{titel(v, dg)} · Fehler zum Markieren und vergessene Punkte").bold = True
    d.add_paragraph("Seitenangaben = Seiten im eingescannten Protokoll. Was beim Lesen unsicher war, ist vermerkt — bitte im Original ansehen.")
    for i, p in enumerate(protokolle):
        if i:
            d.add_page_break()
        ausw = auswerten(p, v)
        d.add_heading(p.get("name") or p.get("datei") or "Protokoll", level=1)
        d.add_heading("Fehler (Seite, Stelle)", level=2)
        fl = fehlerliste(p, ausw)
        for n, f in enumerate(fl, 1):
            d.add_paragraph(f"{n}. " + (f"S. {f['seite']}, " if f["seite"] else "") + f["stelle"])
        if not fl:
            d.add_paragraph("–")
        d.add_heading("Vergessen", level=2)
        for x in p.get("vergessen") or ["–"]:
            d.add_paragraph(str(x), style="List Bullet")
        if p.get("nicht_lesbar"):
            d.add_heading("Nicht lesbar", level=2)
            for x in p["nicht_lesbar"]:
                d.add_paragraph(str(x), style="List Bullet")
        if p.get("rechenwege"):
            d.add_heading("Abweichende Rechenwege (notiert, nicht bewertet)", level=2)
            for x in p["rechenwege"]:
                d.add_paragraph(str(x), style="List Bullet")
        d.add_heading("Prüfpunkte", level=2)
        st = stati(p)
        _tabelle(d, ["#", "Prüfpunkt", "", "Seite", "Befund"],
                 [[x["nr"], x["text"], ZEICHEN.get(st.get(str(x["nr"]), ""), "?") + (" (geändert)" if str(x["nr"]) in (p.get("geaendert") or {}) else ""),
                   x.get("seite", ""), x.get("befund", "")] for x in p.get("pruefpunkte") or []])
        d.add_paragraph(f"Fehler gezählt: {fehler_zahl(p)}")
        d.add_heading("Messwerte und Nachrechnung", level=2)
        _messwerte(d, ausw)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(ziel))
    return ziel


def punktevergabe(v: dict, dg: dict, protokolle: list[dict], ziel: Path) -> Path:
    d = _dokument()
    d.add_paragraph().add_run(f"{titel(v, dg)} · Punktevergabe").bold = True
    soll = (v.get("rechnung") or {}).get("sollwert")
    d.add_paragraph(("Sollwert: " + str(soll)) if soll else "Sollwert nicht im Erwartungshorizont — gerechnet mit dem im Protokoll genannten "
                    "(bitte bestätigen). Konzentrationen wie im Protokoll, wenn sie richtig gerechnet sind.")
    alle = [(p, auswerten(p, v)) for p in protokolle]
    namen = [p.get("name") or p.get("datei") or "?" for p, _a in alle]
    zeilen = []
    for i, z in enumerate(v.get("punkteschema") or []):
        zeile = [z.get("text", "") + ("" if z.get("zaehlt", True) else " (zählt nicht)")]
        for _p, a in alle:
            x = a["punkte"]["zeilen"][i]
            zeile.append((f"{x['punkte']:g} P\n".replace(".", ",") if x["punkte"] is not None else "offen\n") + x["info"])
        zeilen.append(zeile)
    zeilen.append(["Fehler gezählt (Protokoll)"] + [str(fehler_zahl(p)) for p, _a in alle])
    mx = max((a["punkte"]["max"] for _p, a in alle), default=0)
    zeilen.append([f"Punkte (max. {mx:g})".replace(".", ",")] + [f"{a['punkte']['summe']:g}".replace(".", ",") for _p, a in alle])
    zeilen.append(["%"] + [f"{a['punkte']['summe'] / mx * 100:.0f} %" if mx else "–" for _p, a in alle])
    zeilen.append(["Stand"] + ["übernommen" if p.get("stand") == "uebernommen" else "Vorschlag" for p, _a in alle])
    zeilen.append(["Note"] + ["" for _ in alle])
    _tabelle(d, ["Zeile"] + namen, zeilen)
    d.add_paragraph("Die Punkte sind ein Vorschlag nach dem Punkteschema. Die Note vergibt die Lehrkraft.")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(ziel))
    return ziel


def zusammenfassung(v: dict, dg: dict, protokolle: list[dict], ziel: Path) -> Path:
    d = _dokument()
    d.add_heading(f"{titel(v, dg)} — Zusammenfassung", 0)
    d.add_paragraph(f"{len(protokolle)} Protokolle. Erwartungshorizont: {len(v.get('pruefpunkte') or [])} Prüfpunkte, "
                    f"Punkteschema max. {sum(float(z.get('punkte') or 0) for z in v.get('punkteschema') or [] if z.get('zaehlt', True)):g} Punkte."
                    .replace(".0 ", " "))
    alle = [(p, auswerten(p, v)) for p in protokolle]
    d.add_heading("Ergebnisse auf einen Blick", 1)
    kopf = [""] + [p.get("name") or "?" for p, _a in alle]
    zeilen = [["Fehler gezählt"] + [str(fehler_zahl(p)) for p, _a in alle],
              ["Punktevorschlag"] + [f"{a['punkte']['summe']:g} / {a['punkte']['max']:g}".replace(".", ",") for _p, a in alle]]
    r2 = []
    for _p, a in alle:
        g = (a["rechnung"].get("gleichung") or {}).get("r2") or {}
        r2.append(g.get("protokoll") or (kr.de(a["rechnung"]["regression"]["r2"], 6) if a["rechnung"].get("regression") else "–"))
    zeilen.append(["R²"] + r2)
    namen = sorted({pr["name"] for _p, a in alle for pr in a["rechnung"].get("proben") or []})
    for n in namen:
        z = [f"{n} Mittelwert"]
        for _p, a in alle:
            pr = next((x for x in a["rechnung"]["proben"] if x["name"] == n), None)
            z.append(kr.de(pr["mw"]["rechnung"], 2) if pr and pr["mw"]["rechnung"] is not None else "–")
        zeilen.append(z)
    zeilen.append(["Proben-Vergleich"] + [(kr.de(a["rechnung"]["vergleich"]["zum_mittel"], 1) + " %") if a["rechnung"].get("vergleich") else "–"
                                          for _p, a in alle])
    zeilen.append(["Gerät"] + [str((p.get("werte") or {}).get("geraet") or "nicht angegeben") for p, _a in alle])
    _tabelle(d, kopf, zeilen)
    d.add_heading("Bitte entscheiden oder eintragen", 1)
    for x in gruppe_offen(v, protokolle) or ["Nichts offen."]:
        d.add_paragraph(x, style="List Bullet")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(ziel))
    return ziel
