"""Fenster „Brief“: Anschrift, Betreff und Text änderbar, dann als PDF auf das Briefpapier (brief.py). Gespeichert im Speicherort der
Protokolle (Einstellungen → Protokolle → Speichern) in der Ablage unter „Briefe“ bzw. in „Briefe“ neben „Protokolle“; nie überschrieben. Versendet wird nichts."""
from pathlib import Path

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout

from . import ausgabe, brief, macos
from .aussehen import primaer, ton
from .werkbank import brief_aus, ordner_fuer


def pdf_speichern(b: dict, cfg: dict) -> Path:
    """Brief → PDF im Ordner „Briefe“ des Speicherorts → Pfad (wirft ausgabe.SpeicherFehler, wenn der Ort fehlt)."""
    ordner = ordner_fuer(cfg, "Brief")
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ausgabe._frei(ordner / brief.dateiname(b))
    return brief.pdf_erstellen(b, brief_aus(cfg), _name(cfg), ziel)


def _name(cfg: dict) -> str:
    from .meine_angaben import angaben, anzeigename
    return anzeigename(angaben(cfg)) or (cfg.get("verfasser") or "")


class BriefDialog(QDialog):
    def __init__(self, parent, b: dict, cfg: dict):
        super().__init__(parent)
        from .briefvorschau import BriefVorschau
        from .meine_angaben import gruss_bereinigen
        self.cfg, self.brief, self.geaendert = cfg, dict(b), False
        self.setWindowTitle("Brief"); self.resize(1180, 780)
        aussen = QHBoxLayout(self); aussen.setSpacing(20)
        v = QVBoxLayout(); aussen.addLayout(v, 5)
        v.addWidget(QLabel("<b>Anschrift</b> – je Zeile ein Teil"))
        self.an = QPlainTextEdit("\n".join(b.get("anschrift") or [])); self.an.setMaximumHeight(110); v.addWidget(self.an)
        v.addWidget(QLabel("<b>Betreff</b>")); self.betreff = QLineEdit(b.get("betreff", "")); v.addWidget(self.betreff)
        v.addWidget(QLabel("<b>Text</b> – mit Anrede und Gruß; der Name darunter kommt aus Meine Angaben"))
        # Was die KI unter den Gruß geschrieben hat (z. B. „[Name des Absenders]“), fällt weg — die App setzt den Namen (0.1.13)
        self.text = QPlainTextEdit(gruss_bereinigen(b.get("text", ""), _name(cfg))); v.addWidget(self.text, 1)
        hinweis = QLabel("Logo und Fußzeile: Einstellungen → Protokolle → Briefpapier. Absenderzeile, Telefon, E-Mail und Name: "
                         "Einstellungen → Allgemein → Meine Angaben. Lücken in [ eckigen Klammern ] erscheinen gelb – vor dem Versand füllen.")
        hinweis.setWordWrap(True); ton(hinweis, "leise"); v.addWidget(hinweis)
        self.meldung = QLabel(""); self.meldung.setWordWrap(True); v.addWidget(self.meldung)
        z = QHBoxLayout(); z.addStretch()
        ab = QPushButton("Schließen"); ab.clicked.connect(self._schliessen); z.addWidget(ab)
        pdf = QPushButton("Als PDF auf Briefpapier"); primaer(pdf); pdf.clicked.connect(self._pdf); z.addWidget(pdf)
        v.addLayout(z)
        # Vorschau rechts: die erste Seite so, wie sie gedruckt wird — mit dem echten Brief (0.1.13)
        # 0.1.14 (Rückmeldung 22.12.): volle Höhe, Seitenbreite = Spaltenbreite, scharf; „Groß anzeigen“ bzw. Klick aufs Blatt → Fenster mit Zoom
        rv = QVBoxLayout(); rv.addWidget(QLabel("<b>Vorschau</b>"))
        self.vorschau = BriefVorschau(self._vorschau_holen, fuellen=True); rv.addWidget(self.vorschau, 1)
        aussen.addLayout(rv, 4)
        for feld in (self.an, self.text):
            feld.textChanged.connect(self.vorschau.neu)
        self.betreff.textChanged.connect(self.vorschau.neu)
        self.vorschau.zeichnen()

    def _vorschau_holen(self):
        b = {"anschrift": [x.strip() for x in self.an.toPlainText().splitlines() if x.strip()],
             "betreff": self.betreff.text().strip(), "text": self.text.toPlainText().strip()}
        return b, brief_aus(self.cfg), _name(self.cfg)

    def _uebernehmen(self) -> None:
        neu = {"anschrift": [x.strip() for x in self.an.toPlainText().splitlines() if x.strip()],
               "betreff": self.betreff.text().strip(), "text": self.text.toPlainText().strip()}
        if neu != {k: self.brief.get(k) for k in neu}:
            self.brief.update(neu); self.geaendert = True

    def _schliessen(self) -> None:
        self._uebernehmen(); self.accept()

    def reject(self) -> None:
        """Esc bzw. Fenster schließen: Änderungen bleiben am Brief im Chat (0.1.14, Durchsicht 22.12.: gingen vorher still verloren)."""
        self._uebernehmen(); super().reject()

    def _pdf(self) -> None:
        self._uebernehmen()
        # Unverändert noch einmal geklickt → dieselbe Datei öffnen, keine Kopie „(2)“, „(3)“ (0.1.15)
        stand = repr(({k: v for k, v in self.brief.items() if k not in ("pdf", "pdf_stand")}, brief_aus(self.cfg), _name(self.cfg)))
        if self.brief.get("pdf_stand") == stand and Path(self.brief.get("pdf") or "").is_file():
            self.meldung.setText(f"Schon gespeichert: {self.brief['pdf']}"); macos.oeffnen(self.brief["pdf"]); return
        try:
            p = pdf_speichern(self.brief, self.cfg)
        except Exception as ex:  # noqa: BLE001
            self.meldung.setText(f"Das PDF ging nicht: {ex}"); return
        self.brief["pdf"] = str(p); self.brief["pdf_stand"] = stand; self.geaendert = True
        self.meldung.setText(f"Gespeichert: {p}")
        macos.oeffnen(str(p))
