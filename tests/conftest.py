import os
import sys

HIER = os.path.dirname(__file__)
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.dirname(HIER))


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def keine_pausen(monkeypatch):
    import bewertung.daten as daten
    monkeypatch.setattr(daten, "INFO_PAUSE", 0.0)
