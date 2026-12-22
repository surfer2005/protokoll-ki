"""Einrichtung beim ersten Start (0.1.8, Peter 19.12.): wer die App neu hat, soll ohne Einstellungen suchen loslegen — Posteingang,
Ablage-Ziel, Kopie oder Verschieben, im Hintergrund laufen. Erscheint nur, solange noch kein Eingangsordner da ist und nicht
„Später“ gewählt wurde. Dazu die Seite „So geht's“ (die fünf Alltagsdinge)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton,
                               QVBoxLayout, QWidget)

from .aussehen import primaer

POSTEINGANG = Path.home() / "Documents" / "00_Posteingang"
ABLAGE = Path.home() / "Documents" / "Ablage"


def _erklaerung(text: str) -> QLabel:
    from .aussehen import ton
    l = QLabel(text); l.setWordWrap(True); l.setContentsMargins(24, 0, 0, 4); ton(l, "leise")
    return l


class ErsteEinrichtung(QDialog):
    def __init__(self, eltern=None):
        super().__init__(eltern)
        self.setWindowTitle("Protokoll KI einrichten"); self.setMinimumWidth(560)
        v = QVBoxLayout(self); v.setSpacing(10)
        t = QLabel("<h3>Willkommen bei Protokoll KI</h3>Zwei Ordner, dann legt die App neue Dokumente selbst ab — auch wenn das Fenster zu ist.")
        t.setWordWrap(True); v.addWidget(t)
        self.ein = self._ordner(v, "1. Posteingang – hier legst du Dokumente und Mails hinein", POSTEINGANG)
        self.ziel = self._ordner(v, "2. Ablage – hierhin sortiert die App (Rechnungen, Verträge, Protokolle …)", ABLAGE)
        v.addWidget(QLabel("3. Was passiert mit dem Dokument im Posteingang?"))
        g = QButtonGroup(self)
        # Knöpfe kurz, Erklärung darunter umbrechend (0.1.14, Durchsicht 22.12.: lange Knopftexte wurden rechts abgeschnitten)
        self.verschieben = QRadioButton("Verschieben (empfohlen)")
        self.kopie = QRadioButton("Kopie ablegen")
        self.verschieben.setChecked(True); g.addButton(self.verschieben); g.addButton(self.kopie)
        v.addWidget(self.verschieben); v.addWidget(_erklaerung("Der Posteingang wird leer – man sieht sofort, was noch offen ist."))
        v.addWidget(self.kopie); v.addWidget(_erklaerung("Das Original bleibt im Posteingang."))
        self.hintergrund = QCheckBox("Im Hintergrund laufen lassen (empfohlen)"); self.hintergrund.setChecked(True)
        v.addWidget(self.hintergrund); v.addWidget(_erklaerung("Dann legt die App auch ab, wenn das Fenster zu ist."))
        z = QHBoxLayout(); z.addStretch()
        spaeter = QPushButton("Später"); spaeter.clicked.connect(self.reject)
        ok = QPushButton("Einrichten"); primaer(ok); ok.clicked.connect(self.accept); ok.setDefault(True)
        z.addWidget(spaeter); z.addWidget(ok); v.addLayout(z)

    def _ordner(self, v, text: str, vorgabe: Path) -> QLineEdit:
        l = QLabel(text); l.setWordWrap(True); v.addWidget(l)
        z = QHBoxLayout(); f = QLineEdit(str(vorgabe)); b = QPushButton("Wählen …")
        b.clicked.connect(lambda: (lambda d: d and f.setText(d))(QFileDialog.getExistingDirectory(self, text, f.text())))
        z.addWidget(f, 1); z.addWidget(b); v.addLayout(z)
        return f

    def werte(self) -> dict:
        return {"eingang": self.ein.text().strip(), "ziel": self.ziel.text().strip(), "kopie": self.kopie.isChecked(),
                "hintergrund": self.hintergrund.isChecked()}


def anwenden(ablage, w: dict, dienst_setzen=None) -> None:
    """Ordner anlegen, Eingang + Ablage-Ziel eintragen, Hintergrund einschalten."""
    from .ablage_dienst import neuer_eingang
    ein, ziel = Path(w["eingang"]).expanduser(), Path(w["ziel"]).expanduser()
    ein.mkdir(parents=True, exist_ok=True); ziel.mkdir(parents=True, exist_ok=True)
    e = neuer_eingang(ein.name or "Posteingang", str(ein), auto=True, kopie=bool(w.get("kopie")))
    ablage.z.set("eingaenge", ablage.z.eingaenge() + [e])
    st = ablage.z.einstellung(); st["ziel_basis"] = str(ziel); ablage.z.set("einstellung", st)
    if w.get("hintergrund") and dienst_setzen:
        dienst_setzen(True)


SO_GEHTS = [
    ("Dokument ablegen", "PDF, Foto, Word, Excel … in den Posteingang legen (Finder) — die App liest es, benennt es um und legt es in die "
                         "Ablage. Was sie nicht sicher erkennt, steht unter Ablage → „Zu prüfen“."),
    ("Mail ablegen", "Mail aus Apple Mail oder Outlook auf die Fläche „Hierher ziehen“ unten in der Seitenleiste ziehen "
                     "(oder irgendwo ins Fenster). Die Mail wird ein PDF, jeder Anhang eine eigene Datei, alles wird abgelegt."),
    ("Zu prüfen", "Ablage → „Zu prüfen“: Ziel ansehen, „Ablegen“ oder „Ziel ändern“. Eine Mitteilung meldet neue Dokumente."),
    ("Protokoll erstellen", "Im Chat erzählen oder aufnehmen (● Aufnehmen) – oder eine Tonaufnahme (z. B. vom iPhone) auf die Fläche unten "
                            "in der Seitenleiste ziehen. Dann „Protokoll erstellen“. Fertige Protokolle stehen unter „Protokolle“ zum Prüfen und Freigeben."),
    ("Meine Angaben", "Einstellungen → Allgemein → Meine Angaben (oder oben in der Seitenleiste auf „Guten Tag, …“ klicken): Name, "
                      "Firma, Anschrift, Telefon, E-Mail. Daraus kommen Absenderzeile, Gruß, Ansprechpartner, der Stempel beim Freigeben und "
                      "dein Eintrag „Ich“ in der Namensliste."),
    ("Brief schreiben", "Im Chat „Bitte Brief an … wegen …“ oder „Brief schreiben“. Fehlt die Anschrift, fragt die App zuerst danach, "
                        "dann schreibt die KI Betreff und Text und das Fenster „Brief“ öffnet sich mit Vorschau. „Als PDF auf Briefpapier“ "
                        "(Logo, Farbe, Fußzeile: Einstellungen → Protokolle → Briefpapier) speichert ihn in der Ablage unter „Briefe“ (Einstellungen → Protokolle → Speichern)."),
    ("Namensliste", "Seite „Namen“: Nachname, Vorname, Funktion, E-Mail, Handy — für Teilnehmer und Empfänger. Löschen über den "
                    "Papierkorb in der Zeile. Excel mit den Spalten Nachname; Vorname; Funktion; E-Mail; Handy übernehmen."),
    ("Fehler", "Geht etwas nicht, steht der Grund in einer Meldung. Unerwartete Fehler stehen unter Einstellungen → Allgemein → „Fehler“ — "
               "„Kopieren“ und in eine Nachricht einfügen."),
    ("Fristen", "Zahlungsziele und Fristen liest die App mit. Ablage → „Fristen“, eine Woche vorher kommt eine Mitteilung; „In Kalender“ "
                "legt einen Termin an."),
    ("Besprechung am Handy aufnehmen", "Im Browser (Einstellungen → Browser-Zugang, mit HTTPS) → Protokolle → „Besprechung aufnehmen“: Zustimmung "
                                       "ankreuzen, starten, Bildschirm anlassen. Danach schreibt der Mac ab, der Text steht in den Notizen."),
    ("Diktieren", "Im Chat: 🎤 = schnell (Diktat von macOS), 🎤 mit Wellen = genau (Whisper)."),
    ("Suchen", "Im Chat fragen: „Wo ist die Police der Allianz?“ — die App sucht in Namen, Ordnern und im Inhalt."),
    ("Rückgängig", "Ablage → Verlauf → „Rückgängig“ holt jedes Dokument mit altem Namen zurück in den Posteingang."),
]


def so_gehts_seite() -> QWidget:
    w = QWidget(); v = QVBoxLayout(w); v.setSpacing(14)
    for titel, text in SO_GEHTS:
        l = QLabel(f"<b>{titel}</b><br>{text}"); l.setWordWrap(True); l.setTextInteractionFlags(Qt.TextSelectableByMouse); v.addWidget(l)
    v.addStretch()
    return w
