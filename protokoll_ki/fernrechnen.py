"""Rechnen auf einem anderen Mac (0.1.14): ein kleiner Mac lässt das Modell auf einem großen Mac im eigenen Netz rechnen (z. B. über VPN).
Kein Weg über fremde Server — die beiden Macs sprechen direkt miteinander.

Sicherheit:
  Koppeln   Am großen Mac einen Code erzeugen (XXXX-XXXX, 10 Minuten, einmal, nach 5 Fehlversuchen verfallen). Der kleine Mac schickt
            einen X25519-Schlüssel mit HMAC(Code) mit, der große antwortet genauso → beide leiten denselben 256-Bit-Schlüssel ab (HKDF).
            Der Code selbst geht nie über die Leitung; wer nur mithört, bekommt den Schlüssel nicht.
  Anfragen  Jede Anfrage und jede Antwort ist mit diesem Schlüssel verschlüsselt und geprüft (AES-256-GCM, Geräte-Kennung als
            Zusatzdaten). Zeitstempel (± 5 Minuten) und Anfrage-Kennung verhindern das Wiedereinspielen. Ohne gültigen Schlüssel antwortet
            der Dienst nur mit einem Fehler — kein offener Rechendienst.
  Lösen     Am großen Mac eine Kopplung entfernen → der Schlüssel des kleinen Macs gilt nicht mehr.

Schnitt: `Kanal` (Ende-zu-Ende-Verschlüsselung) ist unabhängig vom `Transport`. Heute `DirektTransport` (HTTP im eigenen Netz); später
ein Vermittler — dann wird nur der Transport getauscht, Schlüssel und Inhalte bleiben gleich."""
import base64
import collections
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT_VORGABE = 47820
CODE_MINUTEN = 10
CODE_ZEICHEN = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
MAX_BYTES = 60 * 1024 * 1024
ZEITFENSTER_S = 300
PROTOKOLL = b"protokoll-ki-fern-1"


class FernFehler(Exception):
    pass


# ---------- Bausteine ----------
def b64(x: bytes) -> str:
    return base64.b64encode(x).decode()


def unb64(x: str) -> bytes:
    return base64.b64decode(str(x or "").encode())


def code_neu() -> str:
    z = "".join(secrets.choice(CODE_ZEICHEN) for _ in range(8))
    return z[:4] + "-" + z[4:]


def code_norm(code: str) -> bytes:
    return "".join(c for c in str(code or "").upper() if c.isalnum()).encode()


def _mac(code: str, *teile: bytes) -> str:
    return hmac.new(code_norm(code), b"|".join((PROTOKOLL, *teile)), hashlib.sha256).hexdigest()


def schluessel_ableiten(geheim: bytes, code: str, kpub: bytes, spub: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=hashlib.sha256(code_norm(code)).digest(),
                info=PROTOKOLL + b"|" + kpub + spub).derive(geheim)


def verschluesseln(schluessel: bytes, daten: bytes, zusatz: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    return nonce + AESGCM(schluessel).encrypt(nonce, daten, zusatz)


def entschluesseln(schluessel: bytes, daten: bytes, zusatz: bytes) -> bytes:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        return AESGCM(schluessel).decrypt(daten[:12], daten[12:], zusatz)
    except (InvalidTag, ValueError) as ex:
        raise FernFehler("Nachricht ließ sich nicht entschlüsseln (falscher Schlüssel oder verändert)") from ex


def _x25519():
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    k = X25519PrivateKey.generate()
    return k, k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


def _tausch(priv, pub: bytes) -> bytes:
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
    return priv.exchange(X25519PublicKey.from_public_bytes(pub))


# ---------- Transport (tauschbar) ----------
class Transport:
    """Überträgt Bytes zum anderen Mac und zurück. Sieht nur verschlüsselte Inhalte (außer beim Koppeln die öffentlichen Schlüssel)."""
    def senden(self, pfad: str, koerper: bytes, timeout: float) -> bytes:
        raise NotImplementedError

    def beschreibung(self) -> str:
        return ""


class DirektTransport(Transport):
    """Direkt im eigenen Netz (auch über VPN): HTTP an <adresse>:<port>."""
    def __init__(self, adresse: str, port: int = PORT_VORGABE):
        self.adresse, self.port = str(adresse or "").strip(), int(port or PORT_VORGABE)
        if not self.adresse:
            raise FernFehler("Keine Adresse des anderen Macs eingetragen")

    def beschreibung(self) -> str:
        return f"{self.adresse}:{self.port}"

    def senden(self, pfad: str, koerper: bytes, timeout: float) -> bytes:
        import requests
        host = f"[{self.adresse}]" if ":" in self.adresse and not self.adresse.startswith("[") else self.adresse
        try:
            r = requests.post(f"http://{host}:{self.port}{pfad}", data=koerper, timeout=(5, timeout),
                              headers={"Content-Type": "application/octet-stream"})
        except requests.RequestException as ex:
            raise FernFehler(f"Anderer Mac nicht erreichbar ({self.beschreibung()}): {ex.__class__.__name__}") from ex
        if r.status_code >= 400:
            try:
                t = r.json().get("fehler") or r.text
            except ValueError:
                t = r.text
            raise FernFehler(f"Anderer Mac: {str(t)[:300]}")
        return r.content


# ---------- Kanal: Ende-zu-Ende ----------
class Kanal:
    def __init__(self, transport: Transport, geraet: str, schluessel: bytes):
        self.transport, self.geraet, self.schluessel = transport, str(geraet), schluessel

    def anfrage(self, art: str, daten: dict | None = None, timeout: float = 1800) -> dict:
        rid = secrets.token_hex(12)
        klar = json.dumps({"art": art, "zeit": time.time(), "id": rid, "daten": daten or {}}).encode()
        koerper = json.dumps({"v": 1, "geraet": self.geraet,
                              "inhalt": b64(verschluesseln(self.schluessel, klar, PROTOKOLL + b"|anfrage|" + self.geraet.encode()))}).encode()
        roh = self.transport.senden("/rechnen", koerper, timeout)
        try:
            inhalt = unb64(json.loads(roh)["inhalt"])
        except (ValueError, KeyError, TypeError) as ex:
            raise FernFehler("Antwort des anderen Macs unlesbar") from ex
        a = json.loads(entschluesseln(self.schluessel, inhalt, PROTOKOLL + b"|antwort|" + rid.encode()))
        if not a.get("ok"):
            raise FernFehler(str(a.get("fehler") or "Fehler auf dem anderen Mac"))
        return a.get("ergebnis") or {}


def koppeln(transport: Transport, code: str, name: str) -> dict:
    """Am kleinen Mac: mit dem Code vom großen Mac koppeln → {geraet, schluessel (base64), gegenstelle}."""
    priv, kpub = _x25519()
    koerper = json.dumps({"v": 1, "pub": b64(kpub), "name": str(name or "Mac")[:80], "mac": _mac(code, b"koppeln", kpub)}).encode()
    try:
        a = json.loads(transport.senden("/koppeln", koerper, 20))
        spub, geraet = unb64(a["pub"]), str(a["geraet"])
    except (ValueError, KeyError, TypeError) as ex:
        raise FernFehler("Antwort beim Koppeln unlesbar") from ex
    if not hmac.compare_digest(str(a.get("mac") or ""), _mac(code, b"antwort", kpub, spub, geraet.encode())):
        raise FernFehler("Der andere Mac hat sich nicht mit diesem Code ausgewiesen — Kopplung abgebrochen")
    schl = schluessel_ableiten(_tausch(priv, spub), code, kpub, spub)
    return {"geraet": geraet, "schluessel": b64(schl), "gegenstelle": str(a.get("name") or "")}


# ---------- Rechner am kleinen Mac (gleiche Aufrufe wie Engine) ----------
class FernRechner:
    def __init__(self, ziel: dict, transport: Transport | None = None):
        self.ziel = ziel or {}
        if not self.ziel.get("schluessel"):
            raise FernFehler("Noch nicht mit einem anderen Mac gekoppelt")
        self.transport = transport or DirektTransport(self.ziel.get("adresse"), self.ziel.get("port") or PORT_VORGABE)
        self.kanal = Kanal(self.transport, self.ziel.get("geraet", ""), unb64(self.ziel["schluessel"]))
        self.info: dict = {}

    @property
    def modell_name(self) -> str:
        return (self.info.get("modell") or "Modell") + f" auf {self.ziel.get('gegenstelle') or 'anderem Mac'}"

    def pruefen(self, timeout: float = 6) -> dict:
        self.info = self.kanal.anfrage("ping", timeout=timeout)
        return self.info

    def fragen(self, png: bytes, aufgabe: str, max_tokens: int, zaehler=None) -> tuple[str, int, int]:
        e = self.kanal.anfrage("fragen", {"png": b64(png), "aufgabe": aufgabe, "max_tokens": int(max_tokens)})
        return str(e.get("text") or ""), int(e.get("ein") or 0), int(e.get("aus") or 0)

    def json_fragen(self, system: str, text: str, max_tokens: int = 300) -> str:
        return str(self.kanal.anfrage("json_fragen", {"system": system, "text": text, "max_tokens": int(max_tokens)}).get("text") or "")


def rechner_waehlen(cfg: dict, lokal_holen, wunsch: str | None = None):
    """„Rechnen auf“: dieser Mac | anderer Mac. Anderer Mac nicht erreichbar → dieser Mac mit Hinweis. → (rechner, hinweis)."""
    auf = wunsch or cfg.get("rechnen_auf") or "hier"
    if auf == "fern":
        try:
            r = FernRechner(cfg.get("fern_ziel") or {})
            info = r.pruefen()
            return r, f"Rechnet auf {r.ziel.get('gegenstelle') or 'dem anderen Mac'} ({info.get('modell', 'Modell')})."
        except FernFehler as ex:
            return lokal_holen(), f"Anderer Mac nicht erreichbar ({ex}) — rechnet auf diesem Mac."
    return lokal_holen(), ""


# ---------- Dienst am großen Mac ----------
class FernDienst:
    """„Für andere Macs rechnen“: nimmt gekoppelte, verschlüsselte Anfragen im eigenen Netz an und rechnet mit dem eigenen Modell."""

    def __init__(self, cfg: dict, speichern, engine_holen, melden=print, name: str = ""):
        self.cfg, self._speichern, self.engine_holen, self.melden = cfg, speichern, engine_holen, melden
        self.name = name or _rechnername()
        self.server = None
        self.codes: dict[str, dict] = {}
        self._gesehen = collections.OrderedDict()
        self._sperre = threading.Lock()
        self._rechnen = threading.Lock()
        self.letzte = ""                     # Anzeige: letzte Anfrage

    # Einstellungen
    @property
    def e(self) -> dict:
        return self.cfg.setdefault("fern_dienst", {"an": False, "port": PORT_VORGABE, "geraete": {}})

    def geraete(self) -> dict:
        return self.e.setdefault("geraete", {})

    def speichern(self) -> None:
        try:
            self._speichern(self.cfg)
        except OSError:
            pass

    def entfernen(self, geraet: str) -> None:
        self.geraete().pop(geraet, None); self.speichern()

    def code_erzeugen(self) -> str:
        with self._sperre:
            self.codes = {k: v for k, v in self.codes.items() if v["bis"] > time.time()}
            c = code_neu()
            self.codes[c] = {"bis": time.time() + CODE_MINUTEN * 60, "fehl": 0}
            return c

    # Betrieb
    def laeuft(self) -> bool:
        return self.server is not None

    def anwenden(self) -> None:
        if self.e.get("an"):
            if not self.laeuft():
                self.starten()
        else:
            self.stoppen()

    def starten(self) -> None:
        dienst = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):        # nichts ins Terminal
                pass

            def _antwort(self, code: int, daten: dict) -> None:
                b = json.dumps(daten).encode()
                self.send_response(code); self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

            def do_GET(self):
                self._antwort(404, {"fehler": "nicht vorhanden"})

            def do_POST(self):
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n <= 0 or n > MAX_BYTES:
                        return self._antwort(413, {"fehler": "Anfrage zu groß"})
                    roh = self.rfile.read(n)
                    if self.path == "/koppeln":
                        return self._antwort(200, dienst.koppeln_annehmen(roh))
                    if self.path == "/rechnen":
                        return self._antwort(200, dienst.rechnen_annehmen(roh, self.client_address[0]))
                    return self._antwort(404, {"fehler": "nicht vorhanden"})
                except FernFehler as ex:
                    return self._antwort(403, {"fehler": str(ex)})
                except Exception as ex:  # noqa: BLE001
                    return self._antwort(500, {"fehler": f"{ex.__class__.__name__}"})

        port = int(self.e.get("port") or PORT_VORGABE)
        self.server = ThreadingHTTPServer(("0.0.0.0", port), H)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, name="fern-dienst", daemon=True).start()
        self.melden(f"Für andere Macs rechnen: an (Port {port})")

    def stoppen(self) -> None:
        if self.server:
            s, self.server = self.server, None
            try:
                s.shutdown(); s.server_close()
            except OSError:
                pass

    # Koppeln
    def koppeln_annehmen(self, roh: bytes) -> dict:
        try:
            d = json.loads(roh); kpub = unb64(d["pub"]); name = str(d.get("name") or "Mac")[:80]; mac = str(d.get("mac") or "")
        except (ValueError, KeyError, TypeError) as ex:
            raise FernFehler("Kopplung unlesbar") from ex
        if len(kpub) != 32:
            raise FernFehler("Kopplung unlesbar")
        with self._sperre:
            treffer = None
            for c, info in list(self.codes.items()):
                if info["bis"] < time.time():
                    self.codes.pop(c, None); continue
                if hmac.compare_digest(mac, _mac(c, b"koppeln", kpub)):
                    treffer = c
            if not treffer:
                for c, info in list(self.codes.items()):           # Fehlversuch zählt für alle offenen Codes
                    info["fehl"] += 1
                    if info["fehl"] >= 5:
                        self.codes.pop(c, None)
                raise FernFehler("Code falsch oder abgelaufen — am anderen Mac einen neuen Code erzeugen")
            self.codes.pop(treffer, None)                          # einmal
        priv, spub = _x25519()
        geraet = secrets.token_hex(8)
        schl = schluessel_ableiten(_tausch(priv, kpub), treffer, kpub, spub)
        self.geraete()[geraet] = {"name": name, "schluessel": b64(schl), "seit": time.strftime("%Y-%m-%d %H:%M"), "zuletzt": ""}
        self.speichern()
        self.melden(f"Gekoppelt: {name}")
        return {"pub": b64(spub), "geraet": geraet, "name": self.name, "mac": _mac(treffer, b"antwort", kpub, spub, geraet.encode())}

    # Rechnen
    def rechnen_annehmen(self, roh: bytes, von: str = "") -> dict:
        try:
            d = json.loads(roh); geraet = str(d["geraet"]); inhalt = unb64(d["inhalt"])
        except (ValueError, KeyError, TypeError) as ex:
            raise FernFehler("Anfrage unlesbar") from ex
        g = self.geraete().get(geraet)
        if not g:
            raise FernFehler("Dieser Mac ist nicht (mehr) gekoppelt")
        schl = unb64(g["schluessel"])
        a = json.loads(entschluesseln(schl, inhalt, PROTOKOLL + b"|anfrage|" + geraet.encode()))
        rid = str(a.get("id") or "")
        with self._sperre:
            if abs(time.time() - float(a.get("zeit") or 0)) > ZEITFENSTER_S or not rid or rid in self._gesehen:
                raise FernFehler("Anfrage veraltet oder doppelt")
            self._gesehen[rid] = time.time()
            while len(self._gesehen) > 5000:
                self._gesehen.popitem(last=False)
        try:
            ergebnis = {"ok": True, "ergebnis": self.ausfuehren(str(a.get("art")), a.get("daten") or {})}
        except Exception as ex:  # noqa: BLE001 — Ursache verschlüsselt zurück
            ergebnis = {"ok": False, "fehler": f"{ex}"[:400] or ex.__class__.__name__}
        g["zuletzt"] = time.strftime("%Y-%m-%d %H:%M"); self.letzte = f"{g['name']} · {g['zuletzt']}"
        return {"inhalt": b64(verschluesseln(schl, json.dumps(ergebnis).encode(), PROTOKOLL + b"|antwort|" + rid.encode()))}

    def ausfuehren(self, art: str, d: dict) -> dict:
        from . import __version__
        if art == "ping":
            name = ""
            try:
                name = self.engine_holen(starten=False).modell_name
            except Exception:  # noqa: BLE001
                pass
            return {"modell": name, "version": __version__, "name": self.name}
        if art not in ("fragen", "json_fragen"):
            raise FernFehler("unbekannte Anfrage")
        with self._rechnen:                                       # ein Modell, eine Frage zur Zeit
            e = self.engine_holen(starten=True)
            if art == "fragen":
                text, ein, aus = e.fragen(unb64(d.get("png")), str(d.get("aufgabe") or ""), int(d.get("max_tokens") or 2000))
                return {"text": text, "ein": ein, "aus": aus}
            return {"text": e.json_fragen(str(d.get("system") or ""), str(d.get("text") or ""), int(d.get("max_tokens") or 300))}


def _rechnername() -> str:
    import socket
    try:
        return socket.gethostname().split(".")[0][:60]
    except OSError:
        return "Mac"


def eigene_adressen() -> list[str]:
    """Adressen dieses Macs im Netz (zum Eintragen am kleinen Mac) — wie beim Browser-Zugang ermittelt."""
    try:
        from .heimnetz import lan_ips
        return lan_ips()
    except Exception:  # noqa: BLE001
        return []
