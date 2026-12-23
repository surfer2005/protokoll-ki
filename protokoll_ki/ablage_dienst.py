"""Ablage: Zustand auf der Platte, Verarbeitung je Datei und Beobachten der Eingangsordner.

Zustand in `<ORDNER>/ablage/` (JSON, nur für den Benutzer lesbar), gemeinsam für App-Fenster und Hintergrunddienst:
    eingaenge.json   [{id, name, ort, pfad, auto, kopie, wann}]
    einstellung.json {muster, ziel_basis, art_ordner}
    regeln.json      [{id, feld, op, wert, ziel, quelle}]
    vorschlaege.json [{id, datei(Pfad), ein, name, ziel, wie, sicher, erkennung, ankunft}]
    verlauf.json     [{… s. ablage.ausfuehren}]  (neueste zuerst, höchstens 1000)
    gesehen.json     {Pfad: "Größe:Änderungszeit"} — damit beim Nachholen nichts doppelt gelesen wird
    stand.json       {laeuft, pausiert_bis, eingaenge, vorschlaege, zuletzt, zeit} — für Menüleiste und Fenster
Schreiben unter einer Datei-Sperre (fcntl), damit Fenster und Dienst sich nicht in die Quere kommen.

Beobachten: watchdog (FSEvents auf dem Mac) — Ereignisse statt Takt. Beim Start und beim Aufwachen wird jeder Eingang einmal
durchgesehen (holt nach, was im Ruhezustand ankam). „Nur nachts“: Dateien warten, bis 22 Uhr EIN Wecker auslöst.
Das Modell wird erst geladen, wenn eine Datei kommt (`modell_holen`), und vom Aufrufer nach Leerlauf wieder freigegeben.
"""
import contextlib
import json
import os
import secrets
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path

from . import ablage as ab
from . import duplikat, mailablage
from .ablage_lesen import erkennen

LEERLAUF_S = 10 * 60
MAX_VERLAUF = 1000
RUHE_S = 2.0               # Datei gilt als fertig kopiert, wenn sich die Größe so lange nicht ändert
INARBEIT_S = 15 * 60       # so lange gilt „wird gerade gelesen“ höchstens (danach: hängengeblieben, wieder frei)


def _lebt(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def _lesen(p: Path, leer):
    try:
        return json.loads(p.read_text("utf-8"))
    except (OSError, ValueError):
        return leer


def _schreiben(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    # eigene Zwischendatei je Prozess UND Faden: Fenster, Beobachter und Nachholen schreiben stand.json gleichzeitig — mit nur der
    # Prozessnummer nahm der eine dem anderen die Zwischendatei weg (FileNotFoundError im Mac-Bau 21.12.)
    tmp = p.with_name(p.name + f".{os.getpid()}.{threading.get_ident()}.{secrets.token_hex(3)}.tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(p)


class Zustand:
    """Lesen/Schreiben des Ablage-Zustands (prozessübergreifend gesperrt)."""

    def __init__(self, ordner: Path):
        self.o = Path(ordner)
        self.o.mkdir(parents=True, exist_ok=True)
        self._lokal = threading.RLock()
        self._tiefe = threading.local()

    @contextlib.contextmanager
    def sperre(self):
        """Prozessübergreifend (fcntl) und je Faden wiederverwendbar: ruft jemand unter der Sperre `melden` (das selbst sperrt), darf er
        nicht auf sich selbst warten — flock sperrt auch denselben Prozess über eine zweite Datei-Öffnung."""
        if getattr(self._tiefe, "n", 0):
            self._tiefe.n += 1
            try:
                yield
            finally:
                self._tiefe.n -= 1
            return
        with self._lokal:
            self._tiefe.n = 1
            f = open(self.o / ".sperre", "a+")
            try:
                try:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX)
                except ImportError:
                    pass
                yield
            finally:
                self._tiefe.n = 0
                try:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_UN)
                except ImportError:
                    pass
                f.close()

    def get(self, name: str, leer):
        return _lesen(self.o / f"{name}.json", leer)

    def set(self, name: str, d) -> None:
        _schreiben(self.o / f"{name}.json", d)

    # bequeme Zugriffe
    def eingaenge(self) -> list[dict]:
        return self.get("eingaenge", [])

    def einstellung(self) -> dict:
        e = {"muster": ab.MUSTER, "ziel_basis": str(Path.home() / "Documents" / "Ablage"), "art_ordner": dict(ab.ART_ORDNER)}
        e.update(self.get("einstellung", {}))
        return e

    def regeln(self) -> list[dict]:
        return self.get("regeln", [])

    def vorschlaege(self) -> list[dict]:
        return self.get("vorschlaege", [])

    def verlauf(self) -> list[dict]:
        return self.get("verlauf", [])


def neuer_eingang(name: str, pfad: str, ort: str = "lokal", auto: bool = False, kopie: bool = True, wann: str = "sofort") -> dict:
    """Neuer Eingang — Vorgabe Testbetrieb (auto aus) und Kopie (Original bleibt)."""
    if not str(name).strip() or not str(pfad).strip():
        raise ValueError("Name und Ordner nötig")
    return {"id": secrets.token_hex(4), "name": str(name).strip(), "ort": ort, "pfad": str(pfad).strip(), "auto": bool(auto),
            "kopie": bool(kopie), "wann": "nachts" if wann == "nachts" else "sofort"}


def pfad_aufloesen(p: str) -> Path:
    """~ auflösen; „smb://server/Freigabe/Rest“ → „/Volumes/Freigabe/Rest“ (eingebundenes Netzlaufwerk)."""
    p = str(p or "").strip()
    if p.startswith("smb://"):
        teile = p[6:].split("/")
        return Path("/Volumes", *teile[1:]) if len(teile) > 1 else Path("/Volumes")
    return Path(os.path.expanduser(p))


def cloud_platzhalter(p: Path) -> Path | None:
    """iCloud-Platzhalter „.Rechnung.pdf.icloud“ → die echte Datei „Rechnung.pdf“ (wenn sie fehlt und ein Dateityp der Ablage ist)."""
    import re
    m = re.match(r"^\.(.+)\.icloud$", Path(p).name)
    if not m:
        return None
    echt = Path(p).with_name(m.group(1))
    return echt if echt.suffix.lower() in ab.DATEITYPEN and not echt.exists() else None


class FehltFehler(FileNotFoundError):
    """Die Datei eines Vorschlags liegt nicht mehr im Eingang (verschoben, gelöscht, von iCloud entfernt) — der Vorschlag ist damit
    erledigt und wird entfernt (Peter 19.12.: Fehlermeldung beim Anklicken eines Vorschlags)."""

    def __init__(self, name: str):
        super().__init__(f"„{name}“ liegt nicht mehr im Eingang (verschoben oder gelöscht). Der Vorschlag ist entfernt.")


def kennzeichen(p: Path) -> str:
    st = p.stat()
    return f"{st.st_size}:{int(st.st_mtime)}"


def kommentar_setzen(pfad: str, text: str) -> None:
    """Finder-Kommentar (sichtbar unter „Informationen“, die Spotlight-Suche findet ihn). Nur am Mac, Fehler stören nicht."""
    import sys
    if sys.platform != "darwin":
        return
    try:
        import subprocess
        esc = text.replace("\\", "\\\\").replace('"', '\\"')
        subprocess.run(["osascript", "-e", f'tell application "Finder" to set comment of (POSIX file "{pfad.replace(chr(34), "")}" as alias) to "{esc}"'],
                       capture_output=True, timeout=20, check=False)
    except Exception:  # noqa: BLE001
        pass


def mail_absender(m: dict) -> str:
    """Absender einer Mail für den Ordner: Name, sonst die Adresse vor dem @ („info@firma.de“ → „firma.de“ wäre zu grob)."""
    n = str(m.get("von_name") or "").strip().strip('"')
    adr = str(m.get("von") or "").strip()
    if n and "@" not in n:
        return n
    return adr.split("@")[0] if "@" in adr else (n or adr)


def standardordner(art_ordner: dict) -> list[str]:
    """Feste Oberordner aus den Mustern je Art („Rechnungen/{Jahr}/{Absender}“ → „Rechnungen“)."""
    raus = []
    for m in art_ordner.values():
        teile = []
        for t in str(m or "").split("/"):
            if "{" in t:
                break
            if t.strip():
                teile.append(t.strip())
        if teile and "/".join(teile) not in raus:
            raus.append("/".join(teile))
    return sorted(raus)


class Ablage:
    """Verarbeitung (von Dienst und Fenster benutzt)."""

    def __init__(self, ordner: Path, modell_holen=None, ocr=None, melden=lambda t: None, wer: str = "", uhr=datetime.now, ocr_kaesten=None):
        self.z = Zustand(ordner)
        self.modell_holen = modell_holen      # () → Objekt mit json_fragen(system, text) oder None
        self.ocr = ocr
        self._melden_aussen = melden
        self.wer = wer or os.environ.get("USER", "")
        self.uhr = uhr
        self.ocr_kaesten = ocr_kaesten        # (Bild) → Textzeilen mit Kasten; gesetzt = abgelegte Bilder/PDFs bekommen eine Textebene
        self.cloud_holen = None               # (Pfad) → bool; die App setzt macos.cloud_laden ein — ohne: Platzhalter liegen lassen
        self._angefordert: dict[str, float] = {}
        self._cloud_gemeldet: set[str] = set()
        self.zuletzt_modell = 0.0
        self._warte_nacht: list[tuple[dict, Path]] = []
        self._durchsehen_laeuft = False

    def eigene(self) -> list[str]:
        """Eigene Firma und eigener Name aus „Meine Angaben“ (0.1.13) — beim Lesen nie als Partner."""
        try:
            from .einstellungen import laden
            from .meine_angaben import angaben, anzeigename, listenname
            a = angaben(laden())
            return [x for x in (a["firma"], anzeigename(a), listenname(a)) if x]
        except Exception:  # noqa: BLE001
            return []

    # ---------- Protokoll (0.1.7, Peter 19.12.: „wo sehe ich, ob im Hintergrund gelesen wird“) ----------
    def melden(self, text: str) -> None:
        """Meldung an die Oberfläche UND ins Protokoll der Ablage (Datei protokoll.json, die jüngsten 300) — Dienst und Fenster
        schreiben dorthin, die Ablage-Seite zeigt es im Reiter „Protokoll“."""
        try:
            # unter der Sperre (Peter 20./21.12.: Einträge fehlten) — Fenster und Hintergrunddienst lasen sonst beide, setzten ihre Zeile
            # davor und schrieben: die Zeile des anderen war weg (gemessen: 62 von 120 bei zweien gleichzeitig)
            with self.z.sperre():
                liste = self.z.get("protokoll", [])
                liste.insert(0, {"zeit": self.uhr().strftime("%d.%m. %H:%M:%S"), "text": str(text)[:300],
                                 "wer": "Hintergrund" if os.environ.get("PROTOKOLL_KI_DIENST") else "Fenster"})
                self.z.set("protokoll", liste[:300])
        except Exception:  # noqa: BLE001 — ein Protokollfehler darf das Ablegen nie aufhalten
            pass
        try:
            self._melden_aussen(text)
        except Exception:  # noqa: BLE001
            pass

    def standardordner_anlegen(self) -> list[str]:
        """Beim Start: alle Oberordner der Arten im Ablageordner anlegen (Peter 20.12.: „wenn nichts Passendes da ist, kann ich nicht
        zuordnen“ — „Ziel ändern“ bot nur vorhandene Ordner an, z. B. kein „Protokolle“). Fehlt der Ablageordner (Netzlaufwerk weg),
        passiert nichts."""
        e = self.z.einstellung()
        basis = pfad_aufloesen(e["ziel_basis"])
        if not basis.parent.is_dir():
            return []
        neu = []
        for t in standardordner({**ab.ART_ORDNER, **(e.get("art_ordner") or {})}):
            d = basis / t
            if not d.exists():
                try:
                    d.mkdir(parents=True, exist_ok=True); neu.append(t)
                except OSError:
                    pass
        if neu:
            self.melden(f"Ablageordner angelegt: {', '.join(neu)}")
        return neu

    # ---------- Stand ----------
    def stand_schreiben(self, laeuft: bool = True) -> dict:
        v = self.z.verlauf()
        s = {"laeuft": laeuft, "pausiert_bis": self.pausiert_bis, "eingaenge": len(self.z.eingaenge()),
             "vorschlaege": len(self.z.vorschlaege()), "arbeitet": self.z.get("arbeitet", {}).get("datei", ""), "zuletzt": v[0]["name"] if v else "", "zeit": time.time(), "pid": os.getpid()}
        self.z.set("stand", s)
        return s

    @property
    def pausiert_bis(self) -> float:
        """Gemeinsam für Dienst und Fenster (Datei pause.json) — „Pausieren für 1 Stunde“ im Menü wirkt überall."""
        return float(self.z.get("pause", {}).get("bis") or 0)

    def pausiert(self) -> bool:
        return time.time() < self.pausiert_bis

    def pausieren(self, sekunden: int = 3600) -> None:
        self.z.set("pause", {"bis": time.time() + sekunden if sekunden else 0.0})
        self.stand_schreiben()

    # ---------- je Datei ----------
    def cloud_anstossen(self, p: Path) -> bool:
        """Platzhalter einer nur in der Cloud liegenden Datei → Laden anstoßen (höchstens alle 10 Minuten je Datei)."""
        echt = cloud_platzhalter(p)
        if echt is None or self.pausiert():
            return False
        if time.time() - self._angefordert.get(str(echt), 0) < 600:
            return False
        self._angefordert[str(echt)] = time.time()
        try:
            ok = bool(self.cloud_holen(echt)) if self.cloud_holen else False
        except Exception:  # noqa: BLE001
            ok = False
        if ok:
            self.melden(f"Aus der Cloud geholt: {echt.name} – wird gelesen, sobald es da ist.")
        elif str(echt) not in self._cloud_gemeldet:
            # Punkt 8 (Peter 20.12., KI_Scan): ging das Laden nicht, wartete die Datei still — einmal ins Protokoll
            self._cloud_gemeldet.add(str(echt))
            self.melden(f"{echt.name} liegt nur in der Cloud und ließ sich nicht laden – im Finder „Jetzt laden“ wählen; die App liest es dann.")
        return ok

    def ist_kandidat(self, p: Path) -> bool:
        n = p.name
        return (p.suffix.lower() in ab.DATEITYPEN and not n.startswith(".") and not n.startswith("~$")
                and not n.endswith((".download", ".crdownload", ".part", ".tmp")))

    def verarbeiten(self, eingang: dict, pfad: Path, art_vorgabe: str = "", absender_vorgabe: str = "") -> dict | None:
        """Eine Datei lesen, entscheiden, ablegen oder vorschlagen → Verlaufseintrag bzw. Vorschlag (None = übersprungen).
        Während des Lesens steht „liest gerade …“ im Stand (Ablage-Seite und Menüleiste, 0.1.7 — Peter 19.12.: man sah nicht, dass etwas läuft)."""
        pfad = Path(pfad)
        if not pfad.is_file() or not self.ist_kandidat(pfad) or self.pausiert():
            return None
        if not self._beanspruchen(pfad):
            return None
        self.z.set("arbeitet", {"datei": pfad.name, "eingang": eingang.get("name", ""), "seit": time.time()})
        self._stand_still()
        try:
            return self._verarbeiten(eingang, pfad, art_vorgabe, absender_vorgabe)
        finally:
            self._freigeben(pfad)
            self.z.set("arbeitet", {"datei": "", "eingang": eingang.get("name", ""), "seit": time.time()} if self._durchsehen_laeuft else {})
            self._stand_still()

    def _beanspruchen(self, pfad: Path) -> bool:
        """Eine Datei liest immer nur EINER (Peter 20.12.: „seit der Ablagefläche läuft es nicht sauber“): beim Start laufen Beobachter
        (Ereignis „neue Datei“) und Nachholen gleichzeitig, dazu evtl. Fenster und Hintergrunddienst — vorher lasen zwei dieselbe Datei;
        die zweite fand sie weg (verschieben) oder legte einen „Doppelt“-Vorschlag an (Kopie). Gilt prozessübergreifend (inarbeit.json);
        der Eintrag eines beendeten Prozesses oder nach 15 Minuten verfällt."""
        with self.z.sperre():
            jetzt = time.time()
            ia = {k: v for k, v in self.z.get("inarbeit", {}).items() if jetzt - float(v.get("seit") or 0) < INARBEIT_S and _lebt(v.get("pid"))}
            if str(pfad) in ia:
                return False
            ia[str(pfad)] = {"pid": os.getpid(), "seit": jetzt}
            self.z.set("inarbeit", ia)
            return True

    def _freigeben(self, pfad: Path) -> None:
        try:
            with self.z.sperre():
                ia = self.z.get("inarbeit", {}); ia.pop(str(pfad), None); self.z.set("inarbeit", ia)
        except Exception:  # noqa: BLE001
            pass

    def _stand_still(self) -> None:
        try:
            self.stand_schreiben()
        except Exception:  # noqa: BLE001
            pass

    def _verarbeiten(self, eingang: dict, pfad: Path, art_vorgabe: str = "", absender_vorgabe: str = "") -> dict | None:
        try:
            kz = kennzeichen(pfad)
        except OSError:
            return None
        with self.z.sperre():
            gesehen = self.z.get("gesehen", {})
            if any(v.get("datei") == str(pfad) for v in self.z.vorschlaege()):
                return None
            if gesehen.get(str(pfad)) == kz:
                if not eingang.get("kopie", True):
                    self._nachtraeglich_verschieben(pfad)
                return None
        # Doppelt? (Peter 17.12.) — genau gleiche Datei erkennen, bevor das Modell überhaupt liest
        try:
            summe, groesse = duplikat.pruefsumme(pfad), pfad.stat().st_size
        except OSError:
            return None
        h = duplikat.exakt(summe, groesse, self.z.verlauf())
        wartet = None if h else next((v for v in self.z.vorschlaege() if v.get("pruefsumme") == summe and Path(v.get("datei", "")).is_file()), None)
        if h or wartet:
            ref = h or {"ziel": "Eingang", "name": Path(wartet["datei"]).name, "zeit": wartet.get("ankunft", "")}
            text = (duplikat.hinweis("exakt", ref) if h else
                    f"Doppelt – genau diese Datei wartet schon als Vorschlag ({Path(wartet['datei']).name}).")
            vs = {"datei": str(pfad), "erkennung": (h or wartet).get("erkennung", {}), "name": (h or wartet).get("name", pfad.name),
                  "ziel": (h or wartet).get("ziel", "") if h else wartet.get("ziel", ""), "wie": "gleicher Inhalt (Prüfsumme) – das Modell hat nicht noch einmal gelesen", "sicher": 100, "automatisch": False,
                  "pruefsumme": summe, "doppelt": {"art": "exakt", "ziel_pfad": (h or {}).get("ziel_pfad", ""), "text": text}}
            with self.z.sperre():
                gesehen = self.z.get("gesehen", {}); gesehen[str(pfad)] = kz; self.z.set("gesehen", gesehen)
                vs.update(id=secrets.token_hex(6), ein=eingang["name"], ein_id=eingang["id"], ankunft=self.uhr().isoformat(timespec="seconds"))
                vl = self.z.vorschlaege(); vl.insert(0, vs); self.z.set("vorschlaege", vl)
                self.stand_schreiben()
            self.melden(f"Doppelt: {pfad.name} – nicht abgelegt, wartet unter „Zu prüfen“.")
            return vs
        if pfad.suffix.lower() in mailablage.MAILTYPEN:
            return self._mail(eingang, pfad, kz)
        eng = None
        if self.modell_holen:
            try:
                eng = self.modell_holen()
                self.zuletzt_modell = time.time()
            except Exception as ex:  # noqa: BLE001
                self.melden(f"Modell nicht bereit ({ex}) — erkenne ohne Modell.")
        e = self.z.einstellung()
        basis = pfad_aufloesen(e["ziel_basis"])
        # Der zweite Anlauf (ki_erkennen) holt das Modell neu: es kann inzwischen beim Fenster liegen oder neu gestartet sein
        versuch = {"n": 0}

        def fragen(system, frage):
            versuch["n"] += 1
            return (eng if versuch["n"] == 1 else self.modell_holen()).json_fragen(system, frage)

        def bild_fragen(png, aufgabe):                   # Handschrift/schlechter Scan: die Seite selbst ansehen (dauert länger)
            return self.modell_holen().fragen(png, aufgabe, 400)[0]
        erk, text = erkennen(pfad, fragen if eng else None, self.ocr, basis, eigene=self.eigene(),
                             bild_fragen=bild_fragen if eng is not None and hasattr(eng, "fragen") else None)
        if art_vorgabe:                                  # Anhang einer Werbe-Mail → mit in „Werbung“ (Peter 20.12.)
            erk = {**erk, "art": art_vorgabe, "ziel": "", "wie": f"Anhang einer {art_vorgabe}-Mail"}
        if absender_vorgabe:                             # PDF einer Mail: Absender aus dem Mailkopf, nicht vom Lesen (Peter 20.12.:
            erk = {**erk, "absender": absender_vorgabe}  # alles lag unter „Mails/2026/Peter Bode“ — dem Empfänger)
        vs = ab.entscheiden(str(pfad), erk, self.z.regeln(), eingang, e["muster"], text, e.get("art_ordner"), self.uhr())
        vs["pruefsumme"] = summe
        vs["text"] = str(text or "")[:1500]                 # für „Wo liegt …?“ im Chat (sucht auch im Inhalt, 0.1.8)
        vm = duplikat.vermutlich(erk, self.z.verlauf())
        if vm:
            t = duplikat.hinweis("vermutlich", vm)
            vs.update(automatisch=False, doppelt={"art": "vermutlich", "ziel_pfad": vm.get("ziel_pfad", ""), "text": t})
        with self.z.sperre():
            gesehen = self.z.get("gesehen", {}); gesehen[str(pfad)] = kz; self.z.set("gesehen", gesehen)
            if vs["automatisch"]:
                h = ab.ausfuehren(vs, pfad, basis, eingang.get("kopie", True), self.z.o / "originale", eingang["name"], "automatisch",
                                  self.uhr(), kaesten=self.ocr_kaesten)
                h["text"] = vs["text"]
                self._verlauf_dazu(h)
                self.melden(f"Abgelegt: {h['name']} → {h['ziel']}")
                self.stand_schreiben()
                return h
            vs.update(id=secrets.token_hex(6), ein=eingang["name"], ein_id=eingang["id"], ankunft=self.uhr().isoformat(timespec="seconds"))
            if eingang.get("app"):
                vs["app_datei"] = True          # Teil einer Mail / Hineingezogenes: liegt in einem Ordner der App → beim Ablegen verschieben
            vl = self.z.vorschlaege(); vl.insert(0, vs); self.z.set("vorschlaege", vl)
            self.stand_schreiben()
        warum = "Testbetrieb (Automatisch aus)" if not eingang.get("auto") else ("ohne Zielordner" if not vs.get("ziel") else "unsicher")
        self.melden(f"Zu prüfen: {pfad.name} – {warum}")
        return vs

    def _nachtraeglich_verschieben(self, pfad: Path) -> None:
        """Der Eingang steht (inzwischen) auf „Original verschieben“, die Datei wurde aber früher als KOPIE abgelegt und liegt deshalb
        noch im Eingang (Peter 20.12.: „wird nicht verschoben nach dem Einlesen“). Ist die abgelegte Kopie da und inhaltsgleich,
        kommt das Original nach „originale“ — Rückgängig holt es zurück. Übersprungene oder zurückgeholte Dateien bleiben liegen."""
        v = self.z.verlauf()
        h = next((x for x in v if x.get("quelle") == str(pfad) and x.get("kopie") and not x.get("zurueck")
                  and Path(x.get("ziel_pfad", "")).is_file()), None)
        if h is None:
            return
        try:
            if h.get("pruefsumme") and duplikat.pruefsumme(pfad) != h["pruefsumme"]:
                return
            ziel = self.z.o / "originale"; ziel.mkdir(parents=True, exist_ok=True)
            g = ab.frei(ziel / f"{secrets.token_hex(4)}_{pfad.name}")
            shutil.move(str(pfad), str(g))
        except OSError as ex:
            self.melden(f"{pfad.name}: konnte nicht aus dem Eingang genommen werden ({ex})"); return
        h["kopie"] = False; h["gesichert"] = str(g)
        self.z.set("verlauf", v)
        self.melden(f"Verschoben: {pfad.name} war schon als Kopie abgelegt ({h.get('ziel')}) – Original aus dem Eingang genommen")

    def fristen(self) -> list[dict]:
        return ab.fristen(self.z.verlauf(), self.z.vorschlaege(), self.uhr())

    def fristen_erinnern(self, tage: int = 7) -> list[dict]:
        """Fristen in den nächsten `tage` Tagen (und heute), an die noch nicht erinnert wurde → markiert sie als erinnert.
        Dienst und Fenster rufen das; die Markierung liegt in den gemeinsamen Dateien, also kommt jede Erinnerung nur EINMAL."""
        with self.z.sperre():
            schon = set(self.z.get("fristen_erinnert", []))
            neu = [f for f in self.fristen() if 0 <= f["tage"] <= tage and f"{f['id']}|{f['frist']}" not in schon]
            if neu:
                schon |= {f"{f['id']}|{f['frist']}" for f in neu}
                self.z.set("fristen_erinnert", sorted(schon)[-500:])
        for f in neu:
            self.melden("Erinnerung – " + ab.frist_text(f))
        return neu

    def verlauf_loeschen(self) -> int:
        """Verlauf leeren → Zahl der Einträge. Gesicherte Originale (für Rückgängig beim Verschieben) bleiben im Ordner „originale“."""
        with self.z.sperre():
            n = len(self.z.verlauf()); self.z.set("verlauf", [])
        self.melden(f"Verlauf gelöscht ({n} Einträge)")
        self.stand_schreiben()
        return n

    def _mail(self, eingang: dict, pfad: Path, kz: str) -> dict:
        """Mail (.eml/.msg) → Mail-PDF + jeder Anhang als eigene Datei (0.1.8, mailablage.py). Die Teile entstehen in einem eigenen
        Arbeitsordner (nicht im Eingang — sonst blieben sie bei „Kopie“ dort liegen) und werden wie jedes Dokument abgelegt. Die Mail
        selbst: bei „Verschieben“ gesichert (originale), bei „Kopie“ bleibt sie im Eingang."""
        arbeit = self.z.o / "mailteile" / secrets.token_hex(4)
        arbeit.mkdir(parents=True, exist_ok=True)
        try:
            m, mail_pdf_pfad, anhaenge = mailablage.zerlegen_teile(pfad, arbeit)
            teile = [mail_pdf_pfad] + [a for _, a in anhaenge]
        except Exception as ex:  # noqa: BLE001
            self.melden(f"Mail {pfad.name}: konnte nicht gelesen werden ({ex})")
            with self.z.sperre():
                gesehen = self.z.get("gesehen", {}); gesehen[str(pfad)] = kz; self.z.set("gesehen", gesehen)
            return {}
        with self.z.sperre():
            gesehen = self.z.get("gesehen", {}); gesehen[str(pfad)] = kz; self.z.set("gesehen", gesehen)
        if not eingang.get("kopie", True):
            ziel = self.z.o / "originale"; ziel.mkdir(parents=True, exist_ok=True)
            try:
                shutil.move(str(pfad), str(ziel / f"{secrets.token_hex(4)}_{pfad.name}"))
            except OSError:
                pass
        self.melden(f"Mail {pfad.name}: PDF der Mail + {len(teile) - 1} Anhang/Anhänge – werden abgelegt")
        teil_eingang = {**eingang, "kopie": False, "app": True}   # die Teile gehören der App → immer verschieben
        # Erst die Anhänge, dann die Mail-PDF mit „Anhang → wohin“ (Peter 20.12.); jeder abgelegte Anhang bekommt einen
        # Finder-Kommentar, aus welcher Mail er stammt und wo die Mail liegt.
        ergebnisse = []; wohin = {}
        # Ist die Mail selbst Werbung, gehen ihre Anhänge (oft Prospekte) mit dorthin — dafür die Mail einmal vorab lesen.
        art_vorgabe = ""
        if anhaenge and self.modell_holen:
            try:
                mailablage.mail_pdf(m, mail_pdf_pfad)
                eng = self.modell_holen()
                vorab, _ = erkennen(mail_pdf_pfad, eng.json_fragen if eng else None, self.ocr, pfad_aufloesen(self.z.einstellung()["ziel_basis"]),
                                    eigene=self.eigene())
                if vorab.get("art") == "Werbung":
                    art_vorgabe = "Werbung"
            except Exception:  # noqa: BLE001
                pass
        for name, t in anhaenge:
            r = self.verarbeiten(teil_eingang, t, art_vorgabe) or {}
            ergebnisse.append(r)
            wohin[name] = (f"{r['ziel']}/{r['name']}" if r.get("ziel_pfad") else
                           "wartet unter „Zu prüfen“" if r.get("id") else "nicht abgelegt (schon bekannt)")
        mailablage.mail_pdf(m, mail_pdf_pfad, wohin or None)
        rm = self.verarbeiten(teil_eingang, mail_pdf_pfad, absender_vorgabe=mail_absender(m)) or {}
        mail_ort = f"{rm['ziel']}/{rm['name']}" if rm.get("ziel_pfad") else ("wartet unter „Zu prüfen“" if rm.get("id") else "")
        datum = m["datum"].strftime("%d.%m.%Y") if m.get("datum") else ""
        for r in ergebnisse:
            if r.get("ziel_pfad"):
                kommentar_setzen(r["ziel_pfad"], f"aus Mail: {m.get('von_name') or m.get('von') or ''}, {datum}, „{m.get('betreff', '')}“"
                                 + (f" – Mail liegt in {mail_ort}" if mail_ort else ""))
        je_teil = [rm] + ergebnisse
        ergebnis = next((r for r in je_teil if r), {})
        return {"mail": pfad.name, "teile": len(teile), "je_teil": je_teil, **({"id": ergebnis.get("id")} if ergebnis.get("id") else {})}

    def _verlauf_dazu(self, h: dict) -> None:
        v = self.z.verlauf(); v.insert(0, h); self.z.set("verlauf", v[:MAX_VERLAUF])

    # ---------- Bedienung ----------
    def ablegen(self, vid: str, ziel: str | None = None, wer: str | None = None) -> tuple[dict, dict | None]:
        """Vorschlag ablegen (mit evtl. geändertem Ziel) → (Verlaufseintrag, Regel-Vorschlag oder None)."""
        with self.z.sperre():
            vl = self.z.vorschlaege()
            vs = next((x for x in vl if x["id"] == vid), None)
            if vs is None:
                raise KeyError(vid)
            alt = vs.get("ziel", "")
            if ziel is not None:
                vs["ziel"] = ziel.strip("/")
            if not vs.get("ziel"):
                raise ValueError("Bitte zuerst einen Zielordner wählen.")
            if not Path(vs["datei"]).exists():
                self.z.set("vorschlaege", [x for x in vl if x["id"] != vid]); self.stand_schreiben()
                raise FehltFehler(Path(vs["datei"]).name)
            ein = next((x for x in self.z.eingaenge() if x["id"] == vs.get("ein_id")), {"kopie": True})
            # Teile einer Mail und Hineingezogenes liegen in Ordnern der App (mailteile, mailimport): nie als Kopie dort liegen lassen —
            # vorher galt „Kopie“ des ersten Eingangs, und die Datei blieb für immer im Zwischenordner
            kopie = False if vs.get("app_datei") else ein.get("kopie", True)
            e = self.z.einstellung()
            h = ab.ausfuehren(vs, Path(vs["datei"]), pfad_aufloesen(e["ziel_basis"]), kopie, self.z.o / "originale",
                              vs.get("ein", ""), wer or self.wer, self.uhr(), kaesten=self.ocr_kaesten)
            h["text"] = vs.get("text", "")
            self._verlauf_dazu(h)
            self.z.set("vorschlaege", [x for x in vl if x["id"] != vid])
            self.stand_schreiben()
        regel = ab.regel_aus_korrektur(vs.get("erkennung") or {}, alt, vs["ziel"]) if ziel is not None and ziel != alt else None
        return h, regel

    def alle_sicheren(self, wer: str | None = None) -> int:
        n = 0
        for vs in list(self.z.vorschlaege()):
            if vs.get("ziel") and int(vs.get("sicher") or 0) >= ab.SCHWELLE and not vs.get("doppelt"):
                try:
                    self.ablegen(vs["id"], wer=wer); n += 1
                except (OSError, ValueError, KeyError) as ex:
                    self.melden(f"{vs.get('datei')}: {ex}")
        return n

    def duplikat_loeschen(self, vid: str, wer: str | None = None, papierkorb: Path | None = None) -> dict:
        """„Duplikat löschen“: die Datei aus dem Eingang in den Papierkorb (nicht endgültig) — Verlauf mit Rückgängig."""
        with self.z.sperre():
            vl = self.z.vorschlaege()
            vs = next((x for x in vl if x["id"] == vid), None)
            if vs is None:
                raise KeyError(vid)
            quelle = Path(vs["datei"])
            if not quelle.exists():
                self.z.set("vorschlaege", [x for x in vl if x["id"] != vid]); self.stand_schreiben()
                raise FehltFehler(quelle.name)
            ziel = None
            if papierkorb is None:
                from . import macos
                ziel = macos.in_papierkorb(quelle)            # wie der Finder; ohne Festplattenvollzugriff möglich
            if ziel is None:
                korb = papierkorb or self.z.o / "papierkorb"
                korb.mkdir(parents=True, exist_ok=True)
                ziel = ab.frei(korb / quelle.name)
                import shutil
                shutil.move(str(quelle), str(ziel))
            h = {"id": secrets.token_hex(6), "zeit": self.uhr().isoformat(timespec="seconds"), "datei": quelle.name, "quelle": str(quelle),
                 "ziel_pfad": str(ziel), "name": ziel.name, "ziel": "Papierkorb", "wie": f"Duplikat gelöscht von {wer or self.wer}",
                 "ein": vs.get("ein", ""), "kopie": False, "gesichert": "", "zurueck": False, "duplikat_geloescht": True,
                 "erkennung": vs.get("erkennung", {})}
            self._verlauf_dazu(h)
            self.z.set("vorschlaege", [x for x in vl if x["id"] != vid])
            self.stand_schreiben()
            return h

    def vorschlaege_aufraeumen(self) -> int:
        """Vorschläge, deren Datei nicht mehr im Eingang liegt (von Hand verschoben/gelöscht), still entfernen → Anzahl."""
        with self.z.sperre():
            vl = self.z.vorschlaege()
            bleiben = [x for x in vl if Path(x.get("datei", "")).exists()]
            if len(bleiben) != len(vl):
                self.z.set("vorschlaege", bleiben); self.stand_schreiben()
            return len(vl) - len(bleiben)

    def noch_einmal(self, vid: str) -> dict | None:
        """Vorschlag verwerfen und die Datei neu lesen (0.1.15, z. B. nachdem das Modell nicht geantwortet hat)."""
        with self.z.sperre():
            vl = self.z.vorschlaege(); x = next((v for v in vl if v["id"] == vid), None)
            if x is None:
                return None
            pfad = Path(x["datei"])
            if not pfad.is_file():
                raise FehltFehler(pfad.name)
            self.z.set("vorschlaege", [v for v in vl if v["id"] != vid])
            g = self.z.get("gesehen", {}); g.pop(str(pfad), None); self.z.set("gesehen", g)
        ein = next((e for e in self.z.eingaenge() if e.get("id") == x.get("ein_id")), None) or {
            "id": x.get("ein_id", ""), "name": x.get("ein", ""), "pfad": str(pfad.parent), "auto": False, "kopie": not x.get("app_datei"), "app": bool(x.get("app_datei"))}
        neu = self.verarbeiten(ein, pfad)
        if neu is None:                              # ein anderer liest gerade bzw. Fehler → der alte Vorschlag bleibt stehen
            with self.z.sperre():
                vl = self.z.vorschlaege()
                if not any(v.get("datei") == str(pfad) for v in vl):
                    vl.insert(0, x); self.z.set("vorschlaege", vl)
        return neu

    def ueberspringen(self, vid: str) -> None:
        with self.z.sperre():
            self.z.set("vorschlaege", [x for x in self.z.vorschlaege() if x["id"] != vid])
            self.stand_schreiben()

    def zurueck(self, hid: str) -> str:
        with self.z.sperre():
            v = self.z.verlauf()
            h = next((x for x in v if x["id"] == hid), None)
            if h is None:
                raise KeyError(hid)
            pfad = ab.rueckgaengig(h)
            self.z.set("verlauf", v)
            gesehen = self.z.get("gesehen", {})
            try:
                gesehen[pfad] = kennzeichen(Path(pfad))      # zurückgelegt → nicht sofort wieder verarbeiten
            except OSError:
                pass
            self.z.set("gesehen", gesehen)
            self.stand_schreiben()
            return pfad

    def regel_dazu(self, r: dict) -> None:
        with self.z.sperre():
            rl = self.z.regeln(); rl.append(r); self.z.set("regeln", rl)

    # ---------- Durchsehen ----------
    def durchsehen(self, eingang: dict) -> int:
        """Eingang einmal durchgehen (Start, Aufwachen, Nachtfenster) → Zahl verarbeiteter Dateien."""
        d = pfad_aufloesen(eingang["pfad"])
        schluessel = eingang.get("id") or eingang.get("name")
        if not d.is_dir():
            # Ordner fehlt (iCloud abgemeldet, Netzlaufwerk weg, Ordner umbenannt) — einmal ins Protokoll statt still (Punkt 8)
            with self.z.sperre():
                st = self.z.get("eingang_stand", {}); alt = st.get(schluessel) or {}
                neu = not alt.get("fehlt")
                st[schluessel] = {**alt, "fehlt": True}; self.z.set("eingang_stand", st)
            if neu:
                self.melden(f"{eingang.get('name')}: Ordner nicht erreichbar ({d}) – es wird nichts gelesen, bis er wieder da ist.")
            return 0
        if (self.z.get("eingang_stand", {}).get(schluessel) or {}).get("fehlt"):
            with self.z.sperre():
                st = self.z.get("eingang_stand", {}); st[schluessel] = {**(st.get(schluessel) or {}), "fehlt": False}; self.z.set("eingang_stand", st)
            self.melden(f"{eingang.get('name')}: Ordner wieder erreichbar")
        if not ab.jetzt_lesen(eingang, self.uhr()):
            return 0
        n = 0
        self.z.set("arbeitet", {"datei": "", "eingang": eingang.get("name", ""), "seit": time.time()}); self._stand_still()
        self._durchsehen_laeuft = True
        try:
            for p in sorted(d.iterdir()):
                if p.is_file() and cloud_platzhalter(p):
                    self.cloud_anstossen(p); continue
                if p.is_file() and self.ist_kandidat(p):
                    if self.verarbeiten(eingang, p):
                        n += 1
            with self.z.sperre():
                st = self.z.get("eingang_stand", {}); st[schluessel] = {"zeit": self.uhr().isoformat(timespec="seconds"), "neu": n}
                self.z.set("eingang_stand", st)
        finally:
            self._durchsehen_laeuft = False
            self.z.set("arbeitet", {}); self._stand_still()
        if n:      # „nichts Neues“ nicht ins Protokoll (Peter 19.12.: alle 3 s eine Zeile) — „durchgesehen um …“ steht oben auf der Seite
            self.melden(f"{eingang.get('name')} durchgesehen: {n} neu")
        return n


class Beobachter:
    """Ereignisse aus den Eingangsordnern (watchdog → FSEvents auf dem Mac). Keine Abfrage im Takt; nur ein Wecker für „nachts“."""

    def __init__(self, ablage: Ablage):
        self.a = ablage
        self._obs = None
        self._warteschlange: dict[str, tuple[dict, float, int]] = {}
        self._lock = threading.Lock()
        self._wecker = None
        self._halt = threading.Event()
        self._arbeiter = None

    def starten(self) -> None:
        """Beobachten (bzw. nach einer Änderung der Eingänge neu planen). EIN Observer für die ganze Laufzeit: bei geänderten Eingängen
        werden nur die Ordner neu eingeplant — FSEvents auf dem Mac verträgt häufiges Anhalten/Neustarten schlecht."""
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer
        beob = self

        class H(FileSystemEventHandler):
            def __init__(self, eingang):
                self.eingang = eingang

            def on_created(self, ev):
                if not ev.is_directory:
                    beob.melden_datei(self.eingang, Path(ev.src_path))

            def on_moved(self, ev):
                if not ev.is_directory:
                    beob.melden_datei(self.eingang, Path(ev.dest_path))

            def on_modified(self, ev):
                if not ev.is_directory:
                    beob.melden_datei(self.eingang, Path(ev.src_path))

        self._halt.clear()
        try:
            self.a.standardordner_anlegen()
        except Exception:  # noqa: BLE001
            pass
        ordner = [(e, pfad_aufloesen(e["pfad"])) for e in self.a.z.eingaenge()]
        ordner = [(e, d) for e, d in ordner if d.is_dir()]
        if self._obs is None and ordner:
            self._obs = Observer(); self._obs.daemon = True; self._obs.start()
        if self._obs is not None:
            try:
                self._obs.unschedule_all()
            except Exception:  # noqa: BLE001
                pass
            for e, d in ordner:
                self._obs.schedule(H(e), str(d), recursive=False)
        if self._arbeiter is None or not self._arbeiter.is_alive():
            self._arbeiter = threading.Thread(target=self._abarbeiten, name="ablage", daemon=True)
            self._arbeiter.start()
        threading.Thread(target=self.nachholen, name="ablage-nachholen", daemon=True).start()
        if self._wecker:
            self._wecker.cancel(); self._wecker = None
        self._wecker_stellen()
        self.a.stand_schreiben(True)

    def anhalten(self) -> None:
        """Nicht mehr beobachten (z. B. weil der Hintergrunddienst übernimmt) — der Observer bleibt, nur ohne Ordner."""
        if self._obs is not None:
            try:
                self._obs.unschedule_all()
            except Exception:  # noqa: BLE001
                pass
        if self._wecker:
            self._wecker.cancel(); self._wecker = None

    def stoppen(self) -> None:
        """Beim Beenden der App."""
        self._halt.set()
        self.anhalten()
        if self._obs is not None:
            obs, self._obs = self._obs, None
            threading.Thread(target=lambda: (obs.stop(), obs.join(5)), daemon=True).start()

    def melden_datei(self, eingang: dict, p: Path) -> None:
        if cloud_platzhalter(p):
            self.a.cloud_anstossen(p); return
        if not self.a.ist_kandidat(p):
            return
        with self._lock:
            try:
                g = p.stat().st_size
            except OSError:
                return
            self._warteschlange[str(p)] = (eingang, time.monotonic(), g)

    def _abarbeiten(self) -> None:
        """Wartet, bis eine gemeldete Datei fertig kopiert ist (Größe ruhig), dann verarbeiten. Wacht nur bei Ereignissen auf."""
        while not self._halt.wait(0.5):
            fertig = []
            with self._lock:
                for k, (e, t, g) in list(self._warteschlange.items()):
                    try:
                        jetzt_g = Path(k).stat().st_size
                    except OSError:
                        self._warteschlange.pop(k, None); continue
                    if jetzt_g != g:
                        self._warteschlange[k] = (e, time.monotonic(), jetzt_g)
                    elif time.monotonic() - t >= RUHE_S:
                        fertig.append((e, Path(k))); self._warteschlange.pop(k, None)
            for e, p in fertig:
                if not ab.jetzt_lesen(e, self.a.uhr()):
                    continue                 # „nur nachts“: der Wecker sieht den Eingang um 22 Uhr durch
                try:
                    self.a.verarbeiten(e, p)
                except Exception as ex:  # noqa: BLE001
                    self.a.melden(f"{p.name}: {ex}")

    def nachholen(self) -> int:
        n = 0
        for e in self.a.z.eingaenge():
            try:
                n += self.a.durchsehen(e)
            except Exception as ex:  # noqa: BLE001
                self.a.melden(f"{e.get('name')}: {ex}")
        return n

    def _wecker_stellen(self) -> None:
        if not any(e.get("wann") == "nachts" for e in self.a.z.eingaenge()):
            return
        jetzt = self.a.uhr()
        ziel = ab.naechste_nacht(jetzt)
        warte = max(1.0, (ziel - jetzt).total_seconds()) if ziel > jetzt else 1.0
        if ab.in_nachtfenster(jetzt):
            warte = 8 * 3600            # im Fenster: nach dem Nachholen erst wieder in der nächsten Nacht

        def los():
            self.nachholen(); self._wecker_stellen()
        self._wecker = threading.Timer(warte, los); self._wecker.daemon = True; self._wecker.start()
