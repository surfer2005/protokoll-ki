"""Fenster „Brief“: Anschrift, Betreff und Text änderbar, dann als PDF auf das Briefpapier (brief.py). Gespeichert im Speicherort der
Protokolle (Einstellungen → Protokolle → Speichern) im Unterordner „Briefe“; nie überschrieben. Versendet wird nichts."""
from pathlib import Path

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout

from . import ausgabe, brief, macos
from .aussehen import primaer, ton
from .werkbank import brief_aus, speicher_aus


def pdf_speichern(b: dict, cfg: dict) -> Path:
    """Brief → PDF im Ordner „Briefe“ des Speicherorts → Pfad (wirft ausgabe.SpeicherFehler, wenn der Ort fehlt)."""
    ordner = ausgabe.ziel_ordner(speicher_aus(cfg)["pfad"]) / "Briefe"
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ausgabe._frei(ordner / brief.dateiname(b))
    return brief.pdf_erstellen(b, brief_aus(cfg), cfg.get("verfasser", ""), ziel)


class BriefDialog(QDialog):
    def __init__(self, parent, b: dict, cfg: dict):
        super().__init__(parent)
        self.cfg, self.brief, self.geaendert = cfg, dict(b), False
        self.setWindowTitle("Brief"); self.resize(620, 640)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b>Anschrift</b> – je Zeile ein Teil"))
        self.an = QPlainTextEdit("\n".join(b.get("anschrift") or [])); self.an.setMaximumHeight(110); v.addWidget(self.an)
        v.addWidget(QLabel("<b>Betreff</b>")); self.betreff = QLineEdit(b.get("betreff", "")); v.addWidget(self.betreff)
        v.addWidget(QLabel("<b>Text</b> – mit Anrede und Gruß; der Name darunter kommt aus Einstellungen → Protokolle → Name"))
        self.text = QPlainTextEdit(b.get("text", "")); v.addWidget(self.text, 1)
        hinweis = QLabel("Logo, Absenderzeile, Informationen und Fußzeile: Einstellungen → Protokolle → Briefpapier. "
                         "Lücken in [ eckigen Klammern ] erscheinen gelb – vor dem Versand füllen.")
        hinweis.setWordWrap(True); ton(hinweis, "leise"); v.addWidget(hinweis)
        self.meldung = QLabel(""); self.meldung.setWordWrap(True); v.addWidget(self.meldung)
        z = QHBoxLayout(); z.addStretch()
        ab = QPushButton("Schließen"); ab.clicked.connect(self._schliessen); z.addWidget(ab)
        pdf = QPushButton("Als PDF auf Briefpapier"); primaer(pdf); pdf.clicked.connect(self._pdf); z.addWidget(pdf)
        v.addLayout(z)

    def _uebernehmen(self) -> None:
        neu = {"anschrift": [x.strip() for x in self.an.toPlainText().splitlines() if x.strip()],
               "betreff": self.betreff.text().strip(), "text": self.text.toPlainText().strip()}
        if neu != {k: self.brief.get(k) for k in neu}:
            self.brief.update(neu); self.geaendert = True

    def _schliessen(self) -> None:
        self._uebernehmen(); self.accept()

    def _pdf(self) -> None:
        self._uebernehmen()
        try:
            p = pdf_speichern(self.brief, self.cfg)
        except Exception as ex:  # noqa: BLE001
            self.meldung.setText(f"Das PDF ging nicht: {ex}"); return
        self.brief["pdf"] = str(p); self.geaendert = True
        self.meldung.setText(f"Gespeichert: {p}")
        macos.oeffnen(str(p))
