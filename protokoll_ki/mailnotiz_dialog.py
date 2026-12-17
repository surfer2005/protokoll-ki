"""Fenster „Mail-Notiz senden“: Empfänger aus der Namensliste, Betreff und Text änderbar, dann Apple Mail/Outlook bzw. WhatsApp öffnen.
Gesendet wird NIE von der App — „Senden“ drückt man dort selbst (wie beim Protokoll)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton,
                               QVBoxLayout)

from . import macos, versand
from .aussehen import primaer, ton


class MailNotizDialog(QDialog):
    def __init__(self, parent, betreff: str, text: str, kontakte: dict, weg: str = "mail", mail_programm: str = "auto"):
        super().__init__(parent)
        self.weg, self.kontakte, self.mail_programm = weg, kontakte, mail_programm
        self.setWindowTitle("Mail-Notiz senden" if weg == "mail" else "Mail-Notiz per WhatsApp")
        self.resize(560, 560)
        v = QVBoxLayout(self)
        ziel = 0 if weg == "mail" else 1
        v.addWidget(QLabel("<b>Empfänger</b> – aus der Namensliste (Seite „Namen“)"))
        self.empf = QListWidget(); self.empf.setMaximumHeight(150)
        for n in sorted(kontakte):
            k = kontakte.get(n) or ("", "")
            w = k[ziel] if len(k) > ziel else ""
            it = QListWidgetItem(f"{n}  —  {w or ('keine E-Mail' if weg == 'mail' else 'keine Handynummer')}")
            it.setData(Qt.UserRole, n)
            it.setFlags((it.flags() | Qt.ItemIsUserCheckable) if w else (it.flags() & ~Qt.ItemIsEnabled))
            it.setCheckState(Qt.Unchecked)
            self.empf.addItem(it)
        if not kontakte:
            leer = QLabel("Noch keine Namen eingetragen – du kannst die Empfänger auch erst im Mailprogramm bzw. in WhatsApp wählen.")
            leer.setWordWrap(True); ton(leer, "leise"); v.addWidget(leer)
        else:
            v.addWidget(self.empf)
        self.betreff = QLineEdit(betreff)
        if weg == "mail":
            v.addWidget(QLabel("<b>Betreff</b>")); v.addWidget(self.betreff)
        v.addWidget(QLabel("<b>Text</b> – frei änderbar"))
        self.text = QPlainTextEdit(text if weg == "mail" else (f"{betreff}\n\n{text}" if betreff else text)); v.addWidget(self.text, 1)
        self.meldung = QLabel(""); self.meldung.setWordWrap(True); v.addWidget(self.meldung)
        z = QHBoxLayout()
        self.los = QPushButton("In Mail öffnen" if weg == "mail" else "In WhatsApp öffnen"); primaer(self.los); self.los.clicked.connect(self._oeffnen)
        zu = QPushButton("Schließen"); zu.clicked.connect(self.reject)
        z.addStretch(); z.addWidget(zu); z.addWidget(self.los); v.addLayout(z)
        erkl = QLabel("Öffnet eine fertige Mail in Apple Mail bzw. Outlook – du drückst dort nur noch „Senden“." if weg == "mail" else
                      "Öffnet WhatsApp am Mac mit dem Text; bei genau einem Empfänger direkt seinen Chat, sonst wählst du Chat oder Gruppe dort.")
        erkl.setWordWrap(True); ton(erkl, "leise"); v.addWidget(erkl)

    def gewaehlt(self) -> list[str]:
        return [self.empf.item(i).data(Qt.UserRole) for i in range(self.empf.count()) if self.empf.item(i).checkState() == Qt.Checked]

    def _oeffnen(self):
        adr = versand.adressen(self.gewaehlt(), self.kontakte, self.weg)
        try:
            if self.weg == "mail":
                prog = macos.mail_oeffnen(adr, self.betreff.text(), self.text.toPlainText(), [], self.mail_programm)
                self.meldung.setText(f"✓ Mail in {prog} geöffnet – bitte dort „Senden“ drücken.")
            else:
                self.meldung.setText("✓ " + macos.whatsapp_oeffnen(self.text.toPlainText(), adr[0][1] if len(adr) == 1 else "", ""))
        except macos.MacFehler as ex:
            self.meldung.setText(f"Ging nicht: {ex}")
