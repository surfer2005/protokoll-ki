"""Handy-Scan (Protokoll KI 0.1.2, Peter 17.12.: „mit dem Barcode auf dem Handy öffnet sich die Seite nicht zum Scannen“)."""
from types import SimpleNamespace

from protokoll_ki import heimnetz
from protokoll_ki.heimnetz_seite import scan_seite


def test_qr_zeigt_auf_die_ip_nicht_auf_den_rechnernamen(monkeypatch):
    monkeypatch.setattr(heimnetz, "lan_ips", lambda: ["192.168.178.40"])
    cls = next(c for c in vars(heimnetz).values() if isinstance(c, type) and hasattr(c, "scan_adresse"))
    z = SimpleNamespace(e={"https": True, "port": 8443}, rechner="Peters-MacBook.local")
    assert cls.scan_adresse(z) == "https://192.168.178.40:8443/scan"
    z.e["https"] = False
    assert cls.scan_adresse(z) == "http://192.168.178.40:8443/scan"
    monkeypatch.setattr(heimnetz, "lan_ips", lambda: [])
    assert cls.scan_adresse(z) == "http://Peters-MacBook.local:8443/scan"


def test_scan_seite_hat_den_rueckfall_ueber_die_kamera_app():
    s = scan_seite("n")
    assert 'id="datei"' in s and 'capture="environment"' in s and "Foto mit der Kamera-App" in s
    assert "Handy-Scans" in s and "handy-scans" in s
