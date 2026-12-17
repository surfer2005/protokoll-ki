"""Lizenzdateien: vorhanden, und jede Bibliothek aus requirements.txt steht in DRITTANBIETER.md."""
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent


def test_lizenzdateien_da():
    assert "MIT License" in (WURZEL / "LICENSE").read_text()
    for name in ("LGPL-3.0.txt", "GPL-3.0.txt", "LGPL-2.1.txt", "Apache-2.0.txt"):
        assert (WURZEL / "LIZENZEN" / name).stat().st_size > 1000


def test_jede_bibliothek_aufgefuehrt():
    liste = (WURZEL / "DRITTANBIETER.md").read_text().lower()
    for zeile in (WURZEL / "requirements.txt").read_text().splitlines():
        paket = zeile.split("==")[0].strip().lower()
        if not paket or paket.startswith("#"):
            continue
        kurz = {"pyobjc-framework-cocoa": "pyobjc", "pyobjc-framework-vision": "pyobjc",
                "pyobjc-framework-quartz": "pyobjc", "pyobjc-framework-screencapturekit": "pyobjc",
                "pyobjc-framework-coremedia": "pyobjc", "pyobjc-framework-libdispatch": "pyobjc",
                "pyside6": "pyside6"}.get(paket, paket)
        assert kurz in liste, f"{paket} fehlt in DRITTANBIETER.md"
        version = zeile.split("==")[1].split(";")[0].strip()
        assert version in liste, f"Fassung {version} von {paket} fehlt in DRITTANBIETER.md"
