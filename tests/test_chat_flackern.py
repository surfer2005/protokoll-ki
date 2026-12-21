"""Peter 20.12.: beim Schreiben der Antwort flackerte der Chat — jedes Wort baute den ganzen Verlauf neu auf.
Jetzt höchstens alle 0,25 s, und nach der fertigen Antwort zeichnet kein verspäteter Zwischenstand mehr."""
import os, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication


def test_laufende_antwort_gebremst(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    from protokoll_ki.chatfenster import ChatFenster
    f = ChatFenster(lambda: None, lambda: None, lambda: None, {}, lambda *a, **k: None)
    gezeichnet = []
    echt = f.verlauf_zeigen
    f.verlauf_zeigen = lambda laufend=None, unten=True: (gezeichnet.append(laufend), echt(laufend, unten))
    f.laeuft = True
    for i in range(60):                      # 60 Wörter in einem Rutsch
        f.zeigen_laufend("Wort " * i)
        app.processEvents()
    ende = time.time() + 0.6
    while time.time() < ende:
        app.processEvents(); time.sleep(0.02)
    assert 1 <= len(gezeichnet) <= 3, gezeichnet
    assert gezeichnet[-1] == "Wort " * 59    # der neueste Stand kommt an
    # Antwort fertig: ein noch wartender Zwischenstand darf das Ergebnis nicht überschreiben
    f.zeigen_laufend("alt")
    f.laeuft = False; f.verlauf_zeigen()
    gezeichnet.clear(); ende = time.time() + 0.5
    while time.time() < ende:
        app.processEvents(); time.sleep(0.02)
    assert gezeichnet == []
