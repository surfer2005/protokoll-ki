"""Alle Prüfungen laufen in einem eigenen, leeren Ordner (nie im echten ~/Library) und ohne Bildschirm (Qt offscreen)."""
import os
import tempfile

_ordner = tempfile.mkdtemp(prefix="protokoll-ki-test-")
os.environ.setdefault("PROTOKOLL_KI_ORDNER", _ordner)
os.environ.setdefault("PROTOKOLL_KI_HEIM", os.path.join(_ordner, "heim"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
