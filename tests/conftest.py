"""Alle Prüfungen laufen in einem eigenen, leeren Ordner (nie im echten ~/Library) und ohne Bildschirm (Qt offscreen)."""
import os
import tempfile

_ordner = tempfile.mkdtemp(prefix="protokoll-ki-test-")
os.environ.setdefault("PROTOKOLL_KI_ORDNER", _ordner)
os.environ.setdefault("PROTOKOLL_KI_HEIM", os.path.join(_ordner, "heim"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys

import pytest

# In der GEBAUTEN App (`Protokoll KI --tests`, Mac-Bau) laufen alle Prüfungen gegen das fertige Programm. Ausgenommen nur die, die den
# Quelltext lesen oder einen eigenen Python-Prozess starten — beides gibt es in der App nicht (sie laufen im normalen Prüfschritt).
NUR_QUELLTEXT = {"test_gleiche_knoepfe_in_allen_tabellen", "test_modell_start_wird_nicht_weggeraeumt",
                 "test_dienst_laeuft_nur_wenn_er_die_sperre_haelt", "test_hilfsprozess_protokolliert_ueber_sitecustomize"}


def pytest_collection_modifyitems(config, items):
    if not getattr(sys, "frozen", False):
        return
    for it in items:
        if it.name.split("[")[0] in NUR_QUELLTEXT or it.fspath.basename == "test_lizenz.py":
            it.add_marker(pytest.mark.skip(reason="liest Quelltext bzw. startet Python – nur im normalen Prüfschritt"))
