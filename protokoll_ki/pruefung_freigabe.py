"""Bau-Prüfung „Freigeben“ (21.12.): in der GEBAUTEN App den Weg eines Protokolls durchspielen — Entwurf öffnen → Lücken füllen →
„Freigeben und speichern“ → PDF + Word liegen im Speicherort (Vorgabe ~/Documents/Protokolle, also derselbe Ordner wie auf dem Mac
des Anwenders) → Versand-Vorschlag hängt beide Dateien an. Je Schritt ein Bild. Meldungen (QMessageBox) werden mitgeschrieben statt
angezeigt, damit nichts wartet. Aufruf: `Protokoll KI --freigabe-pruefen <bilderordner>`; letzte Zeile „Freigabe-Prüfung: ok“ oder
„Freigabe-Prüfung: FEHLER …“ (der Bau hält dann an)."""
from __future__ import annotations

import time
import traceback
from pathlib import Path


def _warten(app, s: float = 0.6) -> None:
    ende = time.time() + s
    while time.time() < ende:
        app.processEvents(); time.sleep(0.02)


def pruefen(app, f, ordner: Path) -> bool:
    from PySide6.QtWidgets import QMessageBox
    from . import ausgabe, macos
    from .werkbank import speicher_aus
    ordner = Path(ordner); ordner.mkdir(parents=True, exist_ok=True)
    meldungen: list[str] = []

    def mitschreiben(art):
        def m(_eltern, titel, text, *a, **k):
            meldungen.append(f"{art} „{titel}“: {text}"); print(f"Meldung {art} „{titel}“: {text}")
            return QMessageBox.Yes
        return m
    for art in ("information", "warning", "critical", "question"):
        setattr(QMessageBox, art, staticmethod(mitschreiben(art)))

    def foto(name: str) -> None:
        _warten(app)
        f.grab().save(str(ordner / f"{name}.png"))

    wb = f.werkbank
    # Briefpapier wie beim Anwender ausgefüllt (Firma, Text statt Logo, Fußzeile) — nur Beispielwerte
    f.cfg.update(verfasser="Paula Probe", versand_auto=False,
                 brief={"firma": "Test 1", "logo_text": "Paula Probe", "fuss": "Paula Probe, Musterweg 1, 12345 Musterstadt"})
    f.cfg.pop("speichern", None)                                       # Vorgabe: Auf diesem Mac → ~/Documents/Protokolle
    s = speicher_aus(f.cfg)
    print("Speicherort:", s["ort"], s["pfad"], "→", ausgabe.ziel_ordner(s["pfad"]) if s["pfad"] else "(leer)")
    v = wb.vorlagen.holen("besprechung")
    p = wb.protokolle.neu(v, "Besprechungsprotokoll", "2026-12-21", None, "", ["Probe, Paula", "Muster, Max"], "Büro")
    for x in wb.luecken(wb.protokolle.laden(p["id"])):
        wb.setzen(p["id"], x["abschnitt"], x["zeile"], x["feld"], "Beispiel")
    f.neu.oeffnen(p["id"]); f.zeigen("neu"); foto("1-entwurf")
    if not f.neu.frei.isEnabled():
        print("Freigabe-Prüfung: FEHLER Freigabe gesperrt, Lücken:", wb.luecken(wb.protokolle.laden(p["id"]))); return False
    try:
        f.neu._freigeben()
    except Exception:  # noqa: BLE001 — genau das, was in der App bisher still verschluckt wurde
        print("Freigabe-Prüfung: FEHLER beim Freigeben"); traceback.print_exc(); foto("2-freigegeben"); return False
    foto("2-freigegeben")
    q = wb.protokolle.laden(p["id"])
    d = q.get("dateien") or {}
    print("Stand:", q["stand"], "· Stempel:", q.get("stempel"), "· Dateien:", d)
    fehlt = [k for k in ("pdf", "docx") if not (d.get(k) and Path(d[k]).is_file() and Path(d[k]).stat().st_size > 0)]
    if q["stand"] != "freigegeben" or fehlt:
        print("Freigabe-Prüfung: FEHLER", "nicht freigegeben" if q["stand"] != "freigegeben" else f"Dateien fehlen: {fehlt}",
              "· Meldungen:", meldungen); return False
    gesendet = []
    macos.mail_oeffnen = lambda an, b, t, anh, prog="auto": gesendet.append(list(anh)) or "Apple Mail"
    wb.namen.setzen({"name": "Muster, Max", "email": "max.muster@beispiel.de"})
    f.neu.versand.oeffnen(q); foto("3-versand")
    anh = wb.versand_vorschlag(q)["anhaenge"]
    print("Anhänge im Vorschlag:", anh)
    if sorted(Path(x).suffix for x in anh) != [".docx", ".pdf"]:
        print("Freigabe-Prüfung: FEHLER Anhänge fehlen:", anh); return False
    f.neu.versand._oeffnen(); _warten(app)
    if not gesendet or len(gesendet[0]) != 2:
        print("Freigabe-Prüfung: FEHLER Mail ohne beide Anhänge:", gesendet, meldungen); return False
    foto("4-mail-geoeffnet")
    # Papierkorb (Ablage → „Duplikat löschen“) im Ordner Dokumente — derselbe Aufruf wie in der App
    if macos.IST_MAC:
        probe = Path.home() / "Documents" / "Protokoll-KI-Pruefung" / "Duplikat-Probe.pdf"
        probe.parent.mkdir(parents=True, exist_ok=True); probe.write_bytes(b"%PDF-1.4 Probe")
        try:
            weg = macos.in_papierkorb(probe)
        except OSError as ex:
            print("Freigabe-Prüfung: FEHLER Papierkorb:", ex); return False
        if probe.exists():
            print("Freigabe-Prüfung: FEHLER Papierkorb: Datei liegt noch im Ordner"); return False
        print("Papierkorb: ok →", weg)
    print("Freigabe-Prüfung: ok", ", ".join(Path(x).name for x in d.values()))
    return True
