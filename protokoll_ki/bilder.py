"""Bildschirmfotos jeder Seite der FERTIGEN App (0.1.10, Peter 19.12.: „ich bin Stunden am Einspielen, Prüfen und wieder von vorn“) —
der Mac-Bau ruft `Protokoll KI --bilder <ordner>` auf und hängt die Bilder an den Lauf; so sehe ich jede Seite hell und dunkel, bevor
eine Fassung zu Peter geht. Nur Ansehen: es wird nichts gespeichert, kein Modell geladen, keine Aufnahme gestartet."""
import time
from pathlib import Path


def _warten(app, s: float = 0.6) -> None:
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        app.processEvents(); time.sleep(0.03)


def alle(app, f, ordner: Path) -> list[Path]:
    ordner = Path(ordner); ordner.mkdir(parents=True, exist_ok=True)
    raus = []

    def foto(name: str) -> None:
        _warten(app)
        p = ordner / f"{name}.png"; f.grab().save(str(p)); raus.append(p)

    for modus in ("hell", "dunkel"):
        f.aussehen(modus, speichern_=False); _warten(app, 1.0)
        for key in f.seiten:
            f.zeigen(key); foto(f"{modus}-{key}")
            if key == "ablage":
                for i in range(f.ablage_seite.reiter.count()):
                    f.ablage_seite.reiter.setCurrentIndex(i); foto(f"{modus}-ablage-{i}")
            if key == "einstellungen":
                for i in range(f.einst.reiter.count()):
                    f.einst.reiter.setCurrentIndex(i); foto(f"{modus}-einstellungen-{i}")
                # 0.1.14: Briefpapier-Vorschau groß (Klick aufs Vorschaubild)
                try:
                    f.einst.reiter.setCurrentIndex(1); _warten(app); f.einst.papier_vorschau.zeichnen()
                    g = f.einst.papier_vorschau.gross_oeffnen(modal=False); _warten(app, 1.2)
                    p = ordner / f"{modus}-briefpapier-gross.png"; g.grab().save(str(p)); raus.append(p); g.close()
                except Exception:  # noqa: BLE001
                    pass
            if key == "chat" and f.chat.aufnahme_bauen is not None:
                try:
                    f.chat.aufnahme_karte.show(); foto(f"{modus}-chat-aufnahme"); f.chat.aufnahme_karte.hide()
                except Exception:  # noqa: BLE001
                    pass
        # 0.1.13: Fenster „Brief“ mit Vorschau (Beispielbrief)
        try:
            from .brief_dialog import BriefDialog
            from .briefvorschau import BEISPIEL
            d = BriefDialog(f, BEISPIEL, f.cfg); d.show(); _warten(app, 1.2)
            p = ordner / f"{modus}-brief.png"; d.grab().save(str(p)); raus.append(p); d.close()
        except Exception:  # noqa: BLE001
            pass
    return raus
