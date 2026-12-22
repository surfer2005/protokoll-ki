"""Die Werkbank: EINE Stelle für alles, was mit Protokollen passiert — für das App-Fenster UND den Browser-Zugang.
Entwurf schreiben (Modell), Lücken füllen, Freigeben (Stempel, PDF/Word in den Speicherort), Versand vorbereiten, Handy-Scans
ablegen. Kein Qt hier; das Modell kommt über `engine_holen()` (startet es bei Bedarf)."""
import json
import re
import secrets
from datetime import date, datetime
from pathlib import Path

from . import ausgabe, entwurf, versand
from .ablage_dienst import Zustand, neuer_eingang, pfad_aufloesen
from .namensliste import Namensliste
from .protokolle import Protokolle, datum_de, namen_vorne
from .vorlagen import LUECKE, GesperrtFehler, Vorlagen, ist_luecke, luecken

HANDY_EINGANG = "Handy-Scans"


def brief_aus(cfg: dict) -> dict:
    b = dict(ausgabe.VORGABE_BRIEF)
    b.update({k: v for k, v in (cfg.get("brief") or {}).items() if k in b})
    from .meine_angaben import ins_papier
    return ins_papier(b, cfg)          # Firma, Absenderzeile, Informationen aus „Meine Angaben“ (0.1.13)


def speicher_aus(cfg: dict) -> dict:
    s = {"ort": "lokal", "pfad": ausgabe.ORTE["lokal"][1], "pdf": True, "docx": True}
    s.update(cfg.get("speichern") or {})
    if s["ort"] == "ablage":
        basis = ablage_basis()
        s["pfad"] = str(basis) if basis else ausgabe.ORTE["lokal"][1]
    return s


def _ablage_einstellung() -> dict:
    from .ablage_dienst import Zustand
    from .einstellungen import ORDNER
    return Zustand(ORDNER / "ablage").einstellung()


def ablage_basis() -> Path | None:
    """Ordner der Ablage, wenn es ihn gibt."""
    from .ablage_dienst import pfad_aufloesen
    try:
        p = pfad_aufloesen(_ablage_einstellung()["ziel_basis"])
        return p if p.is_dir() else None
    except Exception:  # noqa: BLE001
        return None


def ordner_fuer(cfg: dict, art: str, heute=None) -> Path:
    """Ordner für ein Dokument, das die App schreibt (art „Protokoll“ | „Brief“). Protokolle der App bleiben im Speicherort (oberste
    Ebene) — getrennt von den Protokollen des Nutzers in der Ablage (22.12.). Briefe kommen in „Briefe“ der Ablage; ohne Ablage oder bei
    Netzlaufwerk/Cloud nach „Briefe“ neben „Protokolle“. Ort „In der Ablage“ legt beides dorthin. Wirft ausgabe.SpeicherFehler."""
    from datetime import date
    from .ablage import ART_ORDNER
    s = speicher_aus(cfg)
    basis = ablage_basis() if s["ort"] == "ablage" or (art == "Brief" and s["ort"] == "lokal") else None
    if basis is not None:
        d = heute or date.today()
        regel = (_ablage_einstellung().get("art_ordner") or {}).get(art) or ART_ORDNER[art]
        teile = [t.replace("{Jahr}", f"{d:%Y}").replace("{Monat}", f"{d:%m}") for t in regel.split("/")]
        teile = [t for t in teile if t and "{" not in t and t not in (".", "..")]        # {Absender} gibt es bei eigenen nicht
        return ausgabe.ziel_ordner(str(basis.joinpath(*teile)))
    p = ausgabe.ziel_ordner(s["pfad"])
    return briefe_ordner(p) if art == "Brief" else p


def briefe_ordner(protokolle: Path) -> Path:
    """„Briefe“ liegt NEBEN „Protokolle“ (0.1.15 — ein Brief ist kein Protokoll). Heißt der Speicherort anders (z. B. „Dokumente“) oder
    lässt sich daneben nichts anlegen (oberste Ebene eines Netzlaufwerks), bleibt es ein Unterordner darin."""
    p = Path(protokolle)
    if "protokoll" in p.name.lower() and p.parent != p and p.parent != Path("/Volumes"):
        daneben = p.parent / "Briefe"
        try:
            daneben.mkdir(parents=True, exist_ok=True)
            return daneben
        except OSError:
            pass
    return p / "Briefe"


class Werkbank:
    def __init__(self, ordner: Path, cfg_holen=lambda: {}, engine_holen=None, ocr_kaesten=None, melden=lambda t: None):
        self.ordner = Path(ordner)
        self.cfg_holen = cfg_holen
        self.engine_holen = engine_holen
        self.ocr_kaesten = ocr_kaesten
        self.melden = melden
        self.vorlagen = Vorlagen(self.ordner / "vorlagen")
        self.protokolle = Protokolle(self.ordner / "protokolle")
        self.namen = Namensliste(self.ordner / "namen.json")

    # ---------- Angaben ----------
    def verfasser(self) -> str:
        from .meine_angaben import angaben, anzeigename
        cfg = self.cfg_holen()
        return anzeigename(angaben(cfg)) or (cfg.get("verfasser") or "").strip()

    def sprache(self) -> str:
        return self.cfg_holen().get("sprache") or "de"

    # ---------- Entwurf ----------
    def entwurf(self, vorlage_id: str, text: str, titel: str = "", datum: str = "", teilnehmer=None, art_ort: str = "",
                besitzer: str = "", verfasser: str | None = None, beim_schreiben=lambda t: True) -> dict:
        """Abschrift/Notizen → Entwurf nach der Vorlage (Modell auf diesem Mac). Wirft, wenn kein Modell da ist."""
        v = self.vorlagen.holen(vorlage_id)
        datum = datum or date.today().isoformat()
        wer = self.verfasser() if verfasser is None else verfasser
        teilnehmer = list(teilnehmer or [])
        rahmen = {"datum": datum, "datum_text": datum_de(datum), "art_ort": art_ort, "teilnehmer": [namen_vorne(n) for n in teilnehmer],
                  "verfasser": wer, "titel": titel}
        if self.engine_holen is None:
            raise RuntimeError("Kein Modell verfügbar.")
        eng = self.engine_holen()
        antwort, _e, _a = eng.chat([{"role": "system", "content": entwurf.anweisung(v, rahmen, self.sprache())},
                                    {"role": "user", "content": entwurf.nachricht(text)}], max_tokens=3500, temperatur=0.1,
                                   beim_schreiben=beim_schreiben)
        b = entwurf.blatt_aus_antwort(antwort, v, rahmen)
        return self.protokolle.neu(v, titel or (b["titel"] if not ist_luecke(b["titel"]) else v["name"]), datum, b, besitzer,
                                   teilnehmer, art_ort, text)

    def ki_aendern(self, pid: str, anweisung: str, beim_schreiben=lambda t: True) -> dict:
        """Entwurf nach einer Anweisung im Chat ändern („Bei Thema A ist Herr Weber verantwortlich“) — wie bei Claude, Peter 18.12.
        Nur im Entwurf (freigegeben = gesperrt). Liest das Modell nichts Brauchbares, bleibt der Entwurf unverändert (Fehler)."""
        from . import dokument_ki
        p = self.protokolle.laden(pid)
        if p is None:
            raise KeyError(pid)
        if p["stand"] != "entwurf":
            raise GesperrtFehler("Das Protokoll ist freigegeben und gesperrt.")
        v = self.vorlagen.holen(p["vorlage"])
        eng = self.engine_holen() if self.engine_holen else None
        if eng is None:
            raise RuntimeError("Kein Modell verfügbar.")
        system = dokument_ki.aendern_anweisung(json.dumps(entwurf.geruest(v), ensure_ascii=False), wer=self.verfasser())
        antwort, _e, _a = eng.chat([{"role": "system", "content": system},
                                    {"role": "user", "content": dokument_ki.aendern_nachricht(p["blatt"], anweisung)}],
                                   max_tokens=3500, temperatur=0.1, beim_schreiben=beim_schreiben)
        if not entwurf.json_finden(antwort):
            raise ValueError("Die KI hat keine lesbare Fassung geliefert – der Entwurf ist unverändert.")
        b = dokument_ki.fotos_behalten(p["blatt"], entwurf.blatt_aus_antwort(antwort, v, {}))
        if ist_luecke(b["titel"]) and not ist_luecke(p["blatt"].get("titel", "")):
            b["titel"] = p["blatt"]["titel"]
        return self.protokolle.aendern(pid, blatt=b, titel=b["titel"])

    def luecken(self, p: dict) -> list[dict]:
        return luecken(p["blatt"], self.vorlagen.holen(p["vorlage"]))

    def setzen(self, pid: str, abschnitt: str, zeile, feld, wert: str) -> dict:
        """Einen Wert im Blatt setzen (Lücke füllen oder Text ändern) — nur im Entwurf (sonst GesperrtFehler)."""
        p = self.protokolle.laden(pid)
        b = p["blatt"]
        if abschnitt == "":
            return self.protokolle.aendern(pid, titel=wert)
        w = b["abschnitte"].get(abschnitt)
        if isinstance(w, dict):
            w[feld] = wert
        elif isinstance(w, list):
            if isinstance(zeile, int) and 0 <= zeile < len(w):
                if feld is None:
                    w[zeile] = wert
                else:
                    w[zeile][feld] = wert
        else:
            b["abschnitte"][abschnitt] = wert
        return self.protokolle.aendern(pid, blatt=b)

    # ---------- Freigeben ----------
    def freigeben(self, pid: str, wer: str | None = None) -> dict:
        """Stempel setzen (nur ohne Lücken) und PDF/Word in den Speicherort legen."""
        p = self.protokolle.laden(pid)
        v = self.vorlagen.holen(p["vorlage"])
        p = self.protokolle.freigeben(pid, v, wer or self.verfasser() or "?")
        return self.dateien_erzeugen(p)

    def dateien_erzeugen(self, p: dict) -> dict:
        """Dateien zum freigegebenen Protokoll. Liegen sie schon vollständig vor (z. B. zweiter Klick auf „Im Finder zeigen“),
        werden sie wiederverwendet statt eine weitere Kopie „(2)“ anzulegen."""
        cfg = self.cfg_holen()
        s0 = speicher_aus(cfg)
        d0 = p.get("dateien") or {}
        soll = [k for k in ("pdf", "docx") if s0.get(k, True)]
        if soll and all(d0.get(k) and Path(d0[k]).is_file() for k in soll):
            return p
        s = speicher_aus(cfg)
        v = self.vorlagen.holen(p["vorlage"])
        ordner = ordner_fuer(cfg, "Protokoll")
        d = ausgabe.speichern(p, v, brief_aus(cfg), ordner, bool(s.get("pdf", True)), bool(s.get("docx", True)))
        return self.protokolle.dateien_merken(p["id"], d)

    def html(self, p: dict) -> str:
        return ausgabe.html_vorschau(p, self.vorlagen.holen(p["vorlage"]), brief_aus(self.cfg_holen()))

    # ---------- Versand ----------
    def versand_vorschlag(self, p: dict, weg: str = "mail", ton: str = "foermlich") -> dict:
        cfg = self.cfg_holen()
        v = self.vorlagen.holen(p["vorlage"])
        ich = cfg.get("verfasser_namensliste") or ""
        kontakte = self.namen.kontakte()
        an = []
        for n in versand.empfaenger_vorschlag(p, ich):      # „Frank Brenner“ (Gesprächspartner) → „Brenner, Frank“ der Namensliste
            an += [n] if n in kontakte else (versand.namen_im_text(n, list(kontakte)) or [n])
        an = list(dict.fromkeys(an))
        if not an:
            # Im Chat entstandene Protokolle kennen keine angehakten Teilnehmer — dann die Namen aus dem Blatt (Teilnehmer bzw.
            # Gesprächspartner) in der Namensliste suchen (0.1.14, Durchsicht 22.12.: sonst war im Versand nie jemand vorgewählt)
            felder = " ".join(str(x) for w in ((p.get("blatt") or {}).get("abschnitte") or {}).values() if isinstance(w, dict)
                              for k, x in w.items() if k in ("Teilnehmer", "Gesprächspartner"))
            an = [n for n in versand.namen_im_text(felder, list(kontakte)) if n != ich]
        anrede = ""
        if p["vorlage"] == "telefon" and an:
            # Anrede nur, wenn sie im Blatt steht („Herr Brenner“, „Frau Kaiser“) — vorher immer „Herr“, auch bei einer Frau
            # (0.1.14, Durchsicht 22.12.); sonst neutral „Guten Tag Vorname Nachname“
            gp = str(((p.get("blatt") or {}).get("abschnitte") or {}).get("gespraech", {}).get("Gesprächspartner", ""))
            nach = an[0].split(", ")[0] if ", " in an[0] else an[0].split(" ")[-1]
            m = re.search(r"\b(Herr|Herrn|Frau)\b", gp)
            anrede = (("Herr" if m.group(1).startswith("Herr") else "Frau") + f" {nach}") if m else namen_vorne(an[0])
        return {"an": an, "betreff": versand.betreff(p),
                "text": versand.textvorschlag(p, v, ton, self.verfasser(), brief_aus(cfg).get("firma", ""), anrede if ton == "foermlich" else ""),
                "anhaenge": [x for k, x in (p.get("dateien") or {}).items() if k in (("pdf", "docx") if weg == "mail" else ("pdf",))]}

    # ---------- Handy-Scans ----------
    def handy_eingang(self) -> dict:
        """Eingang „Handy-Scans“ (wird beim ersten Scan angelegt: Ordner im App-Ordner, Testbetrieb, Kopie)."""
        z = Zustand(self.ordner / "ablage")
        with z.sperre():
            ein = z.eingaenge()
            e = next((x for x in ein if x.get("handy")), None)
            if e is None:
                pfad = self.ordner / "handy-scans"
                e = {**neuer_eingang(HANDY_EINGANG, str(pfad), "lokal"), "handy": True}
                ein.append(e)
                z.set("eingaenge", ein)
            pfad_aufloesen(e["pfad"]).mkdir(parents=True, exist_ok=True)
            return e

    def scan_ablegen(self, bilder: list[bytes], wer: str = "", ziel_eingang: str | None = None) -> Path:
        """Mehrere Seiten → EIN PDF im Eingang „Handy-Scans“ (oder einem gewählten Eingang). Von dort wie jede andere Datei."""
        from .seite import scan_pdf
        if not bilder:
            raise ValueError("Keine Seite.")
        e = None
        if ziel_eingang:
            e = next((x for x in Zustand(self.ordner / "ablage").eingaenge() if x["id"] == ziel_eingang), None)
        e = e or self.handy_eingang()
        ordner = pfad_aufloesen(e["pfad"]); ordner.mkdir(parents=True, exist_ok=True)
        jetzt = datetime.now()
        name = f"Handy-Scan {jetzt:%Y-%m-%d %H-%M} ({len(bilder)} {'Seite' if len(bilder) == 1 else 'Seiten'})"
        if wer:
            name += f" {wer}"
        ziel = ordner / f"{name}.pdf"
        if ziel.exists():
            ziel = ordner / f"{name} {secrets.token_hex(2)}.pdf"
        tmp = ordner / f".{secrets.token_hex(4)}.pdf.part"          # erst fertig schreiben, dann sichtbar machen
        scan_pdf(bilder, tmp, self.ocr_kaesten)
        tmp.replace(ziel)
        return ziel


__all__ = ["Werkbank", "LUECKE", "brief_aus", "speicher_aus"]
