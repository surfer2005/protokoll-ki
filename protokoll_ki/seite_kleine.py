"""Seiten „Scannen“, „Vorlagen“ und „Namen“ (Klick-Dummy „Protokoll KI“)."""
import json
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QMessageBox,
                               QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QDialog,
                               QDialogButtonBox, QFormLayout, QLineEdit)

from .ui_gemeinsam import brechbar, hoehe_folgt
from . import macos
from .aussehen import primaer
from .bausteine import QrBild
from .namensliste import NamenFehler, lesen as namen_lesen
from .seite_protokolle import karte, leise
from .vorlagen import VorlagenFehler


class ScanSeite(QWidget):
    zur_ablage = Signal()
    zu_einstellungen = Signal()

    def __init__(self, werkbank, zugang):
        super().__init__()
        self.wb, self.zugang = werkbank, zugang
        v = QVBoxLayout(self)
        k, kv = karte("Am Mac mit dem iPhone scannen")
        z = QHBoxLayout(); b = QPushButton("iPhone als Scanner verwenden"); primaer(b); b.clicked.connect(self.iphone)
        z.addWidget(b); z.addWidget(leise("macOS-Funktion „Integrationskamera“: Das iPhone in der Nähe öffnet die Scan-Ansicht, das PDF kommt "
                                          "direkt hierher – kein QR-Code, keine Anmeldung. Gleiche Apple-ID, WLAN und Bluetooth an."), 1)
        kv.addLayout(z)
        self.mac_meldung = QLabel(""); self.mac_meldung.setWordWrap(True); kv.addWidget(self.mac_meldung)
        v.addWidget(k)
        self.handy, hv = karte("Mit dem Handy scannen – auch von Kollegen")
        h = QHBoxLayout(); self.qr = QrBild(); self.qr.setFixedSize(190, 190); h.addWidget(self.qr, 0, Qt.AlignTop)
        self.schritte = QLabel(""); self.schritte.setWordWrap(True); self.schritte.setTextFormat(Qt.RichText); h.addWidget(self.schritte, 1)
        hoehe_folgt(self.schritte)
        hv.addLayout(h)
        hv.addWidget(leise("Ohne Netz zum Mac geht es auch: iPhone → App „Dateien“ → „Dokumente scannen“ direkt in den iCloud-Ordner "
                           "„Eingang“ speichern. Den beobachtet die App, wenn er als Eingang eingetragen ist."))
        v.addWidget(self.handy)
        self.aus = QLabel(""); self.aus.setWordWrap(True); v.addWidget(self.aus)
        e = QPushButton("Einstellungen → Browser-Zugang"); e.clicked.connect(self.zu_einstellungen.emit); self.aus_knopf = e; v.addWidget(e, 0, Qt.AlignLeft)
        v.addStretch()

    def zeichnen(self):
        d = self.zugang
        an = d is not None and d.laeuft()
        self.handy.setVisible(an); self.aus.setVisible(not an); self.aus_knopf.setVisible(not an)
        if not an:
            self.aus.setText("Der Browser-Zugang ist aus. Zum Scannen mit dem Handy unter Einstellungen → Browser-Zugang einschalten.")
            return
        adr = d.scan_adresse()                         # 0.1.2: IP statt Rechnername (…local finden viele Handys nicht)
        self.qr.setzen(adr)
        anm = d.e["anmeldung"] != "ohne"
        self.schritte.setText(
            f"<b>1.</b> QR-Code mit der Handy-Kamera scannen – öffnet <code>{brechbar(adr)}</code> (Handy im selben WLAN wie der Mac)<br><br>"
            f"<b>2.</b> {'Einmal anmelden (Benutzer und Kennwort).' if anm else 'Ohne Anmeldung – geht sofort los.'} Am iPhone vorher das "
            "Zertifikats-Profil installieren (Einstellungen → Browser-Zugang → QR-Profil).<br><br>"
            "<b>3.</b> Blatt hinlegen, Seite für Seite aufnehmen. Die Seite findet die Kanten und zieht das Blatt gerade. "
            "Ohne HTTPS (oder ohne Zertifikat am Handy) „Foto mit der Kamera-App“ nehmen.<br><br><b>4.</b> „Fertig – "
            f"senden“: alle Seiten werden <b>ein</b> PDF und kommen in den Eingang „Handy-Scans“ (<code>{brechbar(self._eingang_pfad())}</code>) – von "
            "dort wie jede andere Datei: Vorschlag unter Ablage oder automatisch.")

    def _eingang_pfad(self) -> str:
        try:
            from .ablage_dienst import pfad_aufloesen
            return str(pfad_aufloesen(self.wb.handy_eingang()["pfad"]))
        except Exception:  # noqa: BLE001 — nur Anzeige
            return "App-Ordner/handy-scans"

    def iphone(self):
        e = self.wb.handy_eingang()
        from .ablage_dienst import pfad_aufloesen
        ordner = pfad_aufloesen(e["pfad"])
        try:
            macos.iphone_scan(self.window(), ordner, lambda p: self.mac_meldung.setText(
                f"✓ Scan übernommen ({Path(p).name}) – steht gleich als Vorschlag unter Ablage."))
        except Exception as ex:  # noqa: BLE001 — Rückfall Finder
            try:
                self.mac_meldung.setText(f"Das Menü ließ sich nicht öffnen ({ex}). " + macos.finder_scan_hinweis(ordner))
            except macos.MacFehler as ex2:
                self.mac_meldung.setText(str(ex2))

    def showEvent(self, e):
        self.zeichnen(); super().showEvent(e)


class VorlagenSeite(QWidget):
    def __init__(self, werkbank):
        super().__init__()
        self.wb = werkbank
        v = QVBoxLayout(self)
        self.tab = QTableWidget(0, 3); self.tab.setHorizontalHeaderLabels(["Vorlage", "Abschnitte", ""])
        self.tab.verticalHeader().hide(); self.tab.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tab.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch); self.tab.setWordWrap(True)
        v.addWidget(self.tab, 1)
        z = QHBoxLayout()
        for text, f in (("+ Eigene Vorlage", self.neu), ("Vorlage exportieren", self.export), ("Vorlage einlesen …", self.einlesen)):
            b = QPushButton(text); b.clicked.connect(f); z.addWidget(b)
        z.addWidget(leise("Vorlagen lassen sich als Datei an Kollegen weitergeben."), 1); v.addLayout(z)

    def zeichnen(self):
        alle = self.wb.vorlagen.alle()
        self.tab.setRowCount(len(alle))
        for i, vo in enumerate(alle):
            self.tab.setItem(i, 0, QTableWidgetItem(vo["name"] + (" (eigene)" if vo.get("eigen") else "")))
            self.tab.item(i, 0).setData(Qt.UserRole, vo["id"])
            self.tab.setItem(i, 1, QTableWidgetItem(vo.get("beschreibung") or " · ".join(a["titel"] for a in vo["abschnitte"])))
            if vo.get("eigen"):
                b = QPushButton("Löschen"); b.clicked.connect(lambda _=False, vid=vo["id"], n=vo["name"]: self._loeschen(vid, n))
                self.tab.setCellWidget(i, 2, b)
            else:
                self.tab.setItem(i, 2, QTableWidgetItem("eingebaut"))
        self.tab.resizeRowsToContents()

    def neu(self):
        d = QDialog(self); d.setWindowTitle("Eigene Vorlage"); f = QFormLayout(d)
        name = QLineEdit(); stich = QLineEdit(); stich.setPlaceholderText("z. B. übergabe, schicht")
        txt = QPlainTextEdit(); txt.setPlainText("Rahmendaten: felder: Datum, Ort, Teilnehmer\nPunkte: liste\nOffen: tabelle: Was, Wer, Bis wann | pflicht: Bis wann")
        f.addRow("Name", name); f.addRow("Stichwörter (für „mach eine …“)", stich)
        f.addRow(leise("Abschnitte, je Zeile „Titel: Art[: Felder/Spalten]“ — Arten: felder, tabelle, text, liste, unterschrift. Bei Tabellen "
                       "Pflichtspalten mit „| pflicht: …“."))
        f.addRow(txt)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
        while True:            # bei einem Fehler bleibt das Fenster mit allem Eingetippten offen (0.1.14, Durchsicht 22.12.)
            if d.exec() != QDialog.Accepted:
                return
            try:
                self.wb.vorlagen.speichern({"name": name.text(), "erkennung": [x.strip() for x in stich.text().split(",") if x.strip()],
                                            "abschnitte": abschnitte_aus_text(txt.toPlainText())})
                break
            except VorlagenFehler as ex:
                QMessageBox.warning(self, "Vorlage", str(ex))
        self.zeichnen()

    def _loeschen(self, vid: str, name: str):
        if QMessageBox.question(self, "Vorlage", f"Eigene Vorlage „{name}“ löschen?") == QMessageBox.Yes:
            self.wb.vorlagen.loeschen(vid); self.zeichnen()

    def export(self):
        r = self.tab.currentRow()
        if r < 0:
            QMessageBox.information(self, "Vorlage", "Bitte zuerst eine Vorlage wählen."); return
        vid = self.tab.item(r, 0).data(Qt.UserRole)
        pfad, _ = QFileDialog.getSaveFileName(self, "Vorlage exportieren", str(Path.home() / f"{vid}.protokollvorlage.json"), "Vorlage (*.json)")
        if pfad:
            Path(pfad).write_bytes(self.wb.vorlagen.exportieren(vid))

    def einlesen(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Vorlage einlesen", str(Path.home()), "Vorlage (*.json)")
        if not pfad:
            return
        try:
            v = self.wb.vorlagen.importieren(Path(pfad).read_bytes())
        except VorlagenFehler as ex:
            QMessageBox.warning(self, "Vorlage", str(ex)); return
        QMessageBox.information(self, "Vorlage", f"„{v['name']}“ übernommen."); self.zeichnen()

    def showEvent(self, e):
        self.zeichnen(); super().showEvent(e)


def abschnitte_aus_text(text: str) -> list[dict]:
    """„Titel: art[: a, b, c][ | pflicht: x, y]“ je Zeile → Abschnitte (für „+ Eigene Vorlage“)."""
    raus = []
    for z in text.splitlines():
        if not z.strip():
            continue
        haupt, _, pfl = z.partition("|")
        teile = [t.strip() for t in haupt.split(":")]
        if len(teile) < 2:
            raise VorlagenFehler(f"Zeile „{z}“: bitte „Titel: Art“.")
        titel, art = teile[0], teile[1].lower()
        if art not in ("felder", "tabelle", "text", "liste", "unterschrift"):
            raise VorlagenFehler(f"Zeile „{z.strip()}“: „{teile[1]}“ ist keine Art – erlaubt sind felder, tabelle, text, liste, unterschrift.")
        a = {"titel": titel, "art": art}
        liste = [x.strip() for x in ":".join(teile[2:]).split(",") if x.strip()]
        if art == "tabelle":
            a["spalten"] = liste
            if pfl.strip().lower().startswith("pflicht"):
                a["pflicht"] = [x.strip() for x in pfl.split(":", 1)[1].split(",") if x.strip()]
        elif art in ("felder", "unterschrift"):
            a["felder"] = liste
        raus.append(a)
    return raus


class NamenSeite(QWidget):
    """Namensliste (0.1.13): Spalten Ich · Nachname · Vorname · Funktion · E-Mail · Handy, Papierkorb je Zeile (mit Rückfrage).
    Der Eintrag „Ich“ kommt aus „Meine Angaben“ — Name und E-Mail werden dort gepflegt, hier nur Funktion und Handy."""
    SPALTEN = ("ich", "nachname", "vorname", "funktion", "email", "handy")
    zu_meinen_angaben = Signal()

    def __init__(self, werkbank):
        super().__init__()
        self.wb = werkbank
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b>Adressbuch für Protokolle:</b> Teilnehmer-Vorschläge und Empfänger beim Versenden. Bleibt auf diesem Mac."))
        self.tab = QTableWidget(0, 7)
        self.tab.setHorizontalHeaderLabels(["Ich", "Nachname", "Vorname", "Funktion", "E-Mail", "Handy", ""])
        self.tab.verticalHeader().hide()
        kopf = self.tab.horizontalHeader(); kopf.setSectionResizeMode(QHeaderView.Stretch)
        for i in (0, 6):
            kopf.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        self.tab.itemChanged.connect(self._geaendert)
        v.addWidget(self.tab, 1)
        z = QHBoxLayout()
        a = QPushButton("+ Name"); a.clicked.connect(self.neu)
        x = QPushButton("Aus Excel übernehmen (Nachname; Vorname; Funktion; E-Mail; Handy)"); x.clicked.connect(self.excel)
        for b in (a, x):
            z.addWidget(b)
        z.addStretch(); v.addLayout(z)
        self.ich_hinweis = leise("„Ich“ bist du: Name und E-Mail kommen aus Einstellungen → Allgemein → Meine Angaben.")
        v.addWidget(self.ich_hinweis)
        self.meldung = leise(""); v.addWidget(self.meldung)

    def zeichnen(self):
        from .aussehen import symbol
        self.tab.blockSignals(True)
        l = sorted(self.wb.namen.alle(), key=lambda x: (not x.get("ich"), x["name"].lower()))
        self.tab.setRowCount(len(l))
        for i, n in enumerate(l):
            ich = bool(n.get("ich"))
            for j, k in enumerate(self.SPALTEN):
                it = QTableWidgetItem("✓" if (k == "ich" and ich) else ("" if k == "ich" else n.get(k, "")))
                it.setData(Qt.UserRole, n["name"])
                if k == "ich" or (ich and k in ("nachname", "vorname", "email")):
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    if ich and k != "ich":
                        it.setToolTip("Aus Meine Angaben – dort ändern")
                self.tab.setItem(i, j, it)
            if ich:
                kn = QPushButton("Meine Angaben"); kn.setFlat(True); kn.setToolTip("Name und E-Mail dort ändern")
                kn.clicked.connect(self.zu_meinen_angaben.emit)
            else:
                kn = QPushButton(); kn.setIcon(symbol("papierkorb", "rot")); kn.setFlat(True); kn.setToolTip("Eintrag löschen")
                kn.clicked.connect(lambda _=False, name=n["name"]: self.weg(name))
            self.tab.setCellWidget(i, 6, kn)
        self.tab.blockSignals(False)

    def _werte(self, r) -> dict:
        return {k: (self.tab.item(r, j).text() if self.tab.item(r, j) else "") for j, k in enumerate(self.SPALTEN) if k != "ich"}

    def _geaendert(self, it):
        r = it.row()
        name = self.tab.item(r, 1).data(Qt.UserRole)
        werte = self._werte(r)
        if not werte["nachname"].strip() and not werte["vorname"].strip():
            # Name geleert → fragen statt still zu scheitern (vorher: „Name fehlt.“)
            if QMessageBox.question(self, "Namensliste", f"Eintrag „{name}“ löschen?") == QMessageBox.Yes:
                self.wb.namen.entfernen(name); self.meldung.setText(f"„{name}“ gelöscht.")
            self.zeichnen(); return
        try:
            self.wb.namen.setzen(werte, alt_name=name)
            self.meldung.setText("")
        except NamenFehler as ex:
            self.meldung.setText(str(ex))
        self.zeichnen()

    def neu(self):
        n, ok = QInputDialog.getText(self, "Name", "Name (Nachname, Vorname):")
        if ok and n.strip():
            try:
                self.wb.namen.setzen({"name": n}); self.zeichnen()
            except NamenFehler as ex:
                self.meldung.setText(str(ex))

    def weg(self, name: str):
        """Papierkorb in der Zeile (0.1.13: vorher Knopf unten mit Markierung, die beim Neuzeichnen verloren ging → tat nichts)."""
        if QMessageBox.question(self, "Namensliste", f"Eintrag „{name}“ löschen?") != QMessageBox.Yes:
            return
        self.wb.namen.entfernen(name); self.meldung.setText(f"„{name}“ gelöscht."); self.zeichnen()

    def excel(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Namensliste", str(Path.home()), "Excel oder CSV (*.xlsx *.csv *.txt)")
        if not pfad:
            return
        try:
            r = self.wb.namen.uebernehmen(namen_lesen(Path(pfad)))
        except Exception as ex:  # noqa: BLE001
            self.meldung.setText(f"Nicht lesbar: {ex}"); return
        self.meldung.setText(f"{r['neu']} neu, {r['geaendert']} ergänzt." + (" Nicht übernommen: " + "; ".join(r["fehler"]) if r["fehler"] else ""))
        self.zeichnen()

    def showEvent(self, e):
        self.zeichnen(); super().showEvent(e)
