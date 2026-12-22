"""„Nach neuer Version suchen“ (0.1.8, Peter 19.12.): nur auf Knopfdruck ins Netz (GitHub surfer2005/protokoll-ki, öffentliche
Veröffentlichungen). Gefunden → laden, Prüfsumme (GitHub assets[].digest, sha256) vergleichen, entpacken (ditto, behält die
App-Struktur), alte App in den Papierkorb, neue an dieselbe Stelle, neu starten. Darf die App dort nicht schreiben (kein Admin),
öffnet sie den Ordner mit der neuen Fassung — dann von Hand in „Programme“ ziehen.

Weil die App die Datei selbst lädt, trägt sie keine „aus dem Internet geladen“-Markierung — macOS fragt beim Update nicht nach."""
from __future__ import annotations

import hashlib
import os
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import __version__

AGENT = "Protokoll-KI"
API = "https://api.github.com/repos/surfer2005/protokoll-ki/releases/latest"


class UpdateFehler(Exception):
    pass


def zahlen(v: str) -> tuple:
    return tuple(int(x) for x in str(v).lstrip("vV").split(".") if x.isdigit())


def neuer(neu: str, jetzt: str = __version__) -> bool:
    return zahlen(neu) > zahlen(jetzt)


def neueste(holen=None) -> dict:
    """→ {version, zip_url, sha256, groesse, seite} der neuesten Veröffentlichung."""
    from . import netzwache
    with netzwache.freigabe("Nach neuer Version suchen", "Update"):
        if holen:
            roh = holen(API)
        else:                     # requests bringt die Zertifikate mit (certifi) — urllib fand sie in der gebauten App nicht (Peter 19.12.)
            import requests
            kopf = {"User-Agent": AGENT, "Accept": "application/vnd.github+json"}
            if os.environ.get("PROTOKOLL_KI_GITHUB_TOKEN"):          # nur im Mac-Bau: geteilte Rechner treffen sonst die Abfragegrenze (403)
                kopf["Authorization"] = "Bearer " + os.environ["PROTOKOLL_KI_GITHUB_TOKEN"]
            try:
                r = requests.get(API, headers=kopf, timeout=20)
            except requests.RequestException as ex:      # 0.1.14: ohne Netz verständlich statt „HTTPSConnectionPool(… Max retries …)“
                raise UpdateFehler("Keine Verbindung zum Internet (GitHub nicht erreichbar) – bitte später noch einmal.") from ex
            if r.status_code in (403, 429):
                raise UpdateFehler("GitHub nimmt gerade zu viele Abfragen von diesem Anschluss an – bitte in einer Stunde noch einmal.")
            if r.status_code != 200:
                raise UpdateFehler(f"GitHub antwortet mit {r.status_code}.")
            roh = r.content
    d = json.loads(roh)
    z = next((a for a in d.get("assets", []) if a.get("name", "").endswith(".zip")), None)
    if not z:
        raise UpdateFehler("In der neuesten Veröffentlichung fehlt die App-Datei.")
    digest = str(z.get("digest") or "")
    return {"version": str(d.get("tag_name", "")).lstrip("vV"), "zip_url": z["browser_download_url"],
            "sha256": digest.split(":", 1)[1] if digest.startswith("sha256:") else "", "groesse": int(z.get("size") or 0),
            "seite": d.get("html_url", "")}


def laden(info: dict, fortschritt=lambda p: None) -> Path:
    """Zip laden und prüfen → Pfad der entpackten neuen App (in einem Zwischenordner)."""
    from . import netzwache
    if not info.get("sha256"):
        raise UpdateFehler("Für diese Fassung gibt es keine Prüfsumme — aus Sicherheitsgründen nicht automatisch installiert.")
    tmp = Path(tempfile.mkdtemp(prefix="protokoll-ki-update-"))
    zipf = tmp / "neu.zip"
    h = hashlib.sha256()
    with netzwache.freigabe("Neue Version laden", "Update"):
        import requests
        try:
            with requests.get(info["zip_url"], headers={"User-Agent": AGENT}, timeout=60, stream=True) as r, open(zipf, "wb") as f:
                if r.status_code != 200:
                    raise UpdateFehler(f"Laden ging nicht (GitHub antwortet mit {r.status_code}).")
                gesamt, n = info.get("groesse") or 0, 0
                for b in r.iter_content(1 << 20):
                    if not b:
                        continue
                    f.write(b); h.update(b); n += len(b)
                    if gesamt:
                        fortschritt(min(99, n * 100 // gesamt))
        except requests.RequestException as ex:
            raise UpdateFehler("Die Verbindung ist beim Laden abgerissen – bitte noch einmal „Nach neuer Version suchen“.") from ex
    if h.hexdigest() != info["sha256"]:
        raise UpdateFehler("Die geladene Datei stimmt nicht mit der Prüfsumme überein — nicht installiert.")
    r = subprocess.run(["ditto", "-x", "-k", str(zipf), str(tmp / "app")], capture_output=True, text=True)
    if r.returncode != 0:
        raise UpdateFehler("Entpacken ging nicht: " + (r.stderr or "").strip())
    app = next((tmp / "app").glob("*.app"), None)
    if not app:
        raise UpdateFehler("In der geladenen Datei ist keine App.")
    fortschritt(100)
    return app


def ersetzen(neu: Path, alt: Path) -> Path:
    """Alte App in den Papierkorb, neue an dieselbe Stelle → Pfad der neuen App. Kein Schreibrecht → UpdateFehler (Aufrufer zeigt die
    neue App im Finder)."""
    from . import macos
    ziel = Path(alt)
    if not ziel.parent.exists() or not os.access(ziel.parent, os.W_OK):
        raise UpdateFehler(f"Keine Berechtigung für „{ziel.parent}“ — bitte die neue App von Hand nach „Programme“ ziehen.")
    if ziel.exists():
        if not macos.in_papierkorb(ziel):
            raise UpdateFehler("Die alte App ließ sich nicht in den Papierkorb legen.")
    shutil.move(str(neu), str(ziel))
    return ziel


def neu_starten(app: Path) -> None:
    """Neue App öffnen, sobald diese beendet ist (kleines Hilfsskript wartet 2 s)."""
    subprocess.Popen(["/bin/sh", "-c", f'sleep 2; open -n "{app}"'], start_new_session=True)
