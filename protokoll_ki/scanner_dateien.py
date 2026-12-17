"""Feste Dateien des Handy-Scanners — liegen IN der App, kein Laden aus dem Internet.

OpenCV.js 4.9.0 (Apache 2.0, Quelle https://docs.opencv.org/4.9.0/opencv.js — dieselbe Fassung wie der Beleg-Scanner in KAI) findet
im Browser des Handys die Kanten des Blatts. Prüfsumme wie bei den Modellen (pruefung.py): weicht die Datei ab, wird sie nicht
ausgeliefert. Die Texterkennung macht nicht der Browser, sondern dieser Mac (Apple Vision) beim Ablegen — deshalb kein Tesseract."""
import hashlib
import sys
from pathlib import Path

OPENCV = {"datei": "opencv-4.9.0.js", "sha256": "4d7b85e2e12ea0bd088f491c311d620a45b53d1489b7f065b4492a230bda243a",
          "bytes": 10257309, "quelle": "https://docs.opencv.org/4.9.0/opencv.js", "lizenz": "Apache-2.0"}
_cache: dict = {}


class PruefFehler(Exception):
    pass


def ordner() -> Path:
    basis = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    p = basis / "protokoll_ki" / "web"
    return p if p.is_dir() else Path(__file__).resolve().parent / "web"


def opencv() -> bytes:
    if "opencv" not in _cache:
        roh = (ordner() / OPENCV["datei"]).read_bytes()
        if len(roh) != OPENCV["bytes"] or hashlib.sha256(roh).hexdigest() != OPENCV["sha256"]:
            raise PruefFehler("OpenCV.js: Prüfsumme stimmt nicht — Datei wird nicht ausgeliefert.")
        _cache["opencv"] = roh
    return _cache["opencv"]
