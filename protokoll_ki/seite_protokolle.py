"""Seiten „Protokolle“ (Liste) und „Neues Protokoll“ (4 Schritte: Vorlage & Rahmendaten · Aufnahme · Entwurf prüfen · Freigegeben)
mit dem Blatt zum Ändern (gelb = fehlt) und dem Versenden — nach dem Klick-Dummy „Protokoll KI“."""
import threading
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDateEdit, QFileDialog, QFormLayout, QFrame,
                               QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPlainTextEdit, QPushButton, QRadioButton, QScrollArea, QStackedWidget, QTableWidget, QTableWidgetItem,
                               QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from .ui_gemeinsam import brechbar
from . import ausgabe, macos, versand
from .aufnahme import QUELLEN, AufnahmeFehler, tondatei_wav
from .aufnahme_ui import AufnahmeKarte
from .aussehen import farbe, primaer, ton
from .protokolle import datum_de, namen_vorne
from .vorlagen import LUECKE, GesperrtFehler, LueckenFehler, ist_luecke
from .werkbank import speicher_aus

GELB = "#FFF3B0"
SCHRITTE = ["Vorlage & Rahmendaten", "Aufnahme", "Entwurf prüfen", "Freigegeben"]
ARTEN_ORT = ["Teams", "Vor Ort", "Telefon"]


def leise(t: str) -> QLabel:
    l = QLabel(t); l.setWordWrap(True); ton(l, "leise"); return l


def karte(titel: str = "") -> tuple[QFrame, QVBoxLayout]:
    k = QFrame(); k.setObjectName("karte")
    v = QVBoxLayout(k); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(8)
    if titel:
        h = QLabel(f"<b>{titel}</b>"); v.addWidget(h)
    return k, v


# ---------- Liste ----------
class ProtokollListe(QWidget):
    oeffnen = Signal(str)
    neu = Signal()

    def __init__(self, werkbank, cfg_holen):
        super().__init__()
        self.wb, self.cfg_holen = werkbank, cfg_holen
        v = QVBoxLayout(self)
        z = QHBoxLayout()
        self.suche = QLineEdit(); self.suche.setPlaceholderText("Suchen …"); self.suche.setMaximumWidth(320)
        self.suche.textChanged.connect(self.zeichnen)
        b = QPushButton("+ Neues Protokoll im Chat"); primaer(b); b.clicked.connect(self.neu.emit)
        b.setToolTip("Im Chat aufnehmen (● Aufnehmen), erzählen oder eine Tondatei in die Seitenleiste ziehen – dann „Protokoll erstellen“.")
        z.addWidget(self.suche); z.addWidget(b); z.addStretch(); v.addLayout(z)
        self.ort = leise(""); v.addWidget(self.ort)
        self.tab = QTableWidget(0, 5); self.tab.setHorizontalHeaderLabels(["Datum", "Titel", "Vorlage", "Stand", "Datei"])
        self.tab.setEditTriggers(QAbstractItemView.NoEditTriggers); self.tab.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tab.verticalHeader().hide(); self.tab.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tab.cellDoubleClicked.connect(lambda r, _c: self.oeffnen.emit(self.tab.item(r, 0).data(Qt.UserRole)))
        self.tab.cellClicked.connect(lambda r, _c: self.oeffnen.emit(self.tab.item(r, 0).data(Qt.UserRole)))
        v.addWidget(self.tab, 1)

    def zeichnen(self):
        s = speicher_aus(self.cfg_holen())
        name = ausgabe.ORTE.get(s.get("ort"), ("Ordner",))[0]
        self.ort.setText(f"Gespeichert in: <b>{name}</b> · <code>{brechbar(s['pfad'])}</code>")
        l = self.wb.protokolle.liste("", self.suche.text())
        self.tab.setRowCount(len(l))
        for i, p in enumerate(l):
            werte = [datum_de(p["datum"]), p["titel"], p["vorlage_name"], "Freigegeben" if p["stand"] == "freigegeben" else "Entwurf",
                     " · ".join(Path(x).name for x in (p.get("dateien") or {}).values()) or "–"]
            for j, w in enumerate(werte):
                it = QTableWidgetItem(w)
                if j == 0:
                    it.setData(Qt.UserRole, p["id"])
                if j == 3:
                    it.setBackground(Qt.transparent)
                self.tab.setItem(i, j, it)

    def showEvent(self, e):
        self.zeichnen(); super().showEvent(e)


# ---------- Blatt bearbeiten ----------
class BlattEditor(QWidget):
    """Das Blatt als Formular: je Abschnitt Felder, Tabelle, Text oder Liste. Gelb = Lücke. Jede Änderung wird gespeichert."""
    geaendert = Signal()

    def __init__(self, werkbank):
        super().__init__()
        self.wb = werkbank
        self.p = None
        self.v = QVBoxLayout(self); self.v.setContentsMargins(0, 0, 0, 0)
        self._speichern_spaeter = QTimer(self); self._speichern_spaeter.setSingleShot(True); self._speichern_spaeter.timeout.connect(self._speichern)
        self.felder = {}

    def laden(self, p: dict):
        self.p = p
        while self.v.count():
            w = self.v.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.felder = {}
        vorlage = self.wb.vorlagen.holen(p["vorlage"])
        gesperrt = p["stand"] == "freigegeben"
        k, kv = karte()
        kopf = QLabel(f"<b>{vorlage['name']}</b>"); kv.addWidget(kopf)
        self.titel = QLineEdit(p["titel"]); self.titel.setReadOnly(gesperrt); self._faerben(self.titel, p["titel"])
        self.titel.textChanged.connect(self._aendern); kv.addWidget(self.titel)
        self.v.addWidget(k)
        for a in vorlage["abschnitte"]:
            k, kv = karte(a["titel"])
            w = p["blatt"]["abschnitte"].get(a["id"])
            if a["art"] in ("felder", "unterschrift"):
                f = QFormLayout()
                for name in a["felder"]:
                    e = QLineEdit((w or {}).get(name, "")); e.setReadOnly(gesperrt); self._faerben(e, e.text())
                    e.textChanged.connect(self._aendern); f.addRow(name, e)
                    self.felder[(a["id"], name)] = e
                kv.addLayout(f)
            elif a["art"] == "tabelle":
                t = QTableWidget(len(w or []), len(a["spalten"])); t.setHorizontalHeaderLabels(a["spalten"])
                t.verticalHeader().hide(); t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); t.setWordWrap(True)
                for j, s in enumerate(a["spalten"]):
                    if s in ("Nr.", "Foto"):
                        t.horizontalHeader().setSectionResizeMode(j, QHeaderView.ResizeToContents)
                t.setStyleSheet(f"QHeaderView::section {{ background:{(self.wb.cfg_holen().get('brief') or {}).get('farbe') or '#1F3A5F'}; color:white; }}")
                for i, z in enumerate(w or []):
                    for j, s in enumerate(a["spalten"]):
                        wert = z.get(s, "")
                        if s == a.get("foto_spalte"):
                            n = len(z.get("_fotos") or [])
                            wert = f"{n} Foto{'s' if n != 1 else ''}" if n else "–"
                        it = QTableWidgetItem(wert)
                        if ist_luecke(wert):
                            it.setBackground(QColor(GELB)); it.setForeground(QColor("#222222"))
                        if gesperrt or s == a.get("foto_spalte"):
                            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                        t.setItem(i, j, it)
                t.itemChanged.connect(lambda it, t=t: (it.setBackground(QColor(GELB) if ist_luecke(it.text()) else QColor(0, 0, 0, 0)), self._aendern()))
                t.resizeRowsToContents()
                t.setMinimumHeight(min(360, 44 + sum(t.rowHeight(i) for i in range(t.rowCount())) + 10))
                # schmales Fenster: Zeilen wachsen mit, statt Text mit „…“ abzuschneiden (0.1.14, Durchsicht 22.12.)
                t.horizontalHeader().sectionResized.connect(lambda *_a, t=t: t.resizeRowsToContents())
                t.setTextElideMode(Qt.ElideNone)
                kv.addWidget(t)
                self.felder[(a["id"], None)] = t
                if not gesperrt:
                    z = QHBoxLayout()
                    plus = QPushButton("+ Zeile"); plus.clicked.connect(lambda _=False, t=t, a=a: self._zeile(t, a, 1))
                    minus = QPushButton("− Zeile"); minus.clicked.connect(lambda _=False, t=t, a=a: self._zeile(t, a, -1))
                    z.addWidget(plus); z.addWidget(minus)
                    if a.get("foto_spalte"):
                        fb = QPushButton("Foto zur gewählten Zeile …"); fb.clicked.connect(lambda _=False, t=t, a=a: self._foto(t, a))
                        z.addWidget(fb)
                    z.addStretch(); kv.addLayout(z)
            elif a["art"] == "liste":
                e = QPlainTextEdit("\n".join(w or [])); e.setReadOnly(gesperrt); e.setMaximumHeight(130)
                e.setPlaceholderText("Ein Punkt je Zeile"); e.textChanged.connect(self._aendern)
                kv.addWidget(e); self.felder[(a["id"], None)] = e
            else:
                e = QPlainTextEdit(w or ""); e.setReadOnly(gesperrt); e.setMaximumHeight(110); e.textChanged.connect(self._aendern)
                if ist_luecke(w):
                    e.setStyleSheet(f"background:{GELB}; color:#222")
                kv.addWidget(e); self.felder[(a["id"], None)] = e
            self.v.addWidget(k)
        self.v.addStretch()

    @staticmethod
    def _faerben(e: QLineEdit, wert: str):
        e.setStyleSheet(f"background:{GELB}; color:#222" if ist_luecke(wert) else "")

    def _zeile(self, t: QTableWidget, a: dict, d: int):
        if d > 0:
            t.insertRow(t.rowCount())
            for j, s in enumerate(a["spalten"]):
                it = QTableWidgetItem(str(t.rowCount()) if s == "Nr." else (LUECKE if s in (a.get("pflicht") or []) else ""))
                if s == a.get("foto_spalte"):
                    it.setText("–"); it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                t.setItem(t.rowCount() - 1, j, it)
        elif t.rowCount():
            t.removeRow(t.currentRow() if t.currentRow() >= 0 else t.rowCount() - 1)
        self._aendern()

    def _foto(self, t: QTableWidget, a: dict):
        r = t.currentRow()
        if r < 0:
            QMessageBox.information(self, "Foto", "Bitte zuerst eine Zeile (Mangel) wählen."); return
        pfade, _ = QFileDialog.getOpenFileNames(self, "Foto wählen", str(Path.home()), "Bilder (*.jpg *.jpeg *.png *.heic)")
        if not pfade:
            return
        import shutil
        ziel = self.wb.ordner / "fotos" / self.p["id"]; ziel.mkdir(parents=True, exist_ok=True)
        z = self.p["blatt"]["abschnitte"][a["id"]][r] if r < len(self.p["blatt"]["abschnitte"][a["id"]]) else {}
        neu, fehler = [], []
        for p in pfade:
            d = ausgabe._frei(ziel / Path(p).name)
            if Path(p).suffix.lower() == ".heic":            # iPhone-Fotos: PDF und Word brauchen JPEG (sonst fehlten sie still)
                from .ablage import heic_als_jpg
                try:
                    heic_als_jpg(Path(p), d.with_suffix(".jpg")); neu.append(str(d.with_suffix(".jpg")))
                except OSError as ex:
                    fehler.append(str(ex))
                continue
            shutil.copy2(p, d); neu.append(str(d))
        if fehler:
            QMessageBox.information(self, "Foto", "\n".join(fehler))
        if not neu:
            return
        self._fotos_extra = getattr(self, "_fotos_extra", {})
        self._fotos_extra.setdefault((a["id"], r), list(z.get("_fotos") or [])).extend(neu)
        n = len(self._fotos_extra[(a["id"], r)])
        t.item(r, a["spalten"].index(a["foto_spalte"])).setText(f"{n} Foto{'s' if n != 1 else ''}")
        self._aendern()

    def _aendern(self, *_):
        if self.p and self.p["stand"] != "freigegeben":
            self._speichern_spaeter.start(400)

    def blatt_lesen(self) -> dict:
        vorlage = self.wb.vorlagen.holen(self.p["vorlage"])
        b = {"titel": self.titel.text(), "abschnitte": {}}
        for a in vorlage["abschnitte"]:
            if a["art"] in ("felder", "unterschrift"):
                b["abschnitte"][a["id"]] = {n: self.felder[(a["id"], n)].text() for n in a["felder"]}
            elif a["art"] == "tabelle":
                t = self.felder[(a["id"], None)]
                alt = self.p["blatt"]["abschnitte"].get(a["id"]) or []
                zeilen = []
                for i in range(t.rowCount()):
                    z = {s: (t.item(i, j).text() if t.item(i, j) else "") for j, s in enumerate(a["spalten"]) if s != a.get("foto_spalte")}
                    if a.get("foto_spalte"):
                        z[a["foto_spalte"]] = ""
                        z["_fotos"] = getattr(self, "_fotos_extra", {}).get((a["id"], i), (alt[i].get("_fotos") if i < len(alt) else []) or [])
                    zeilen.append(z)
                b["abschnitte"][a["id"]] = zeilen
            elif a["art"] == "liste":
                b["abschnitte"][a["id"]] = [x.strip() for x in self.felder[(a["id"], None)].toPlainText().splitlines() if x.strip()]
            else:
                b["abschnitte"][a["id"]] = self.felder[(a["id"], None)].toPlainText()
        return b

    def _speichern(self):
        if not self.p or self.p["stand"] == "freigegeben":
            return
        try:
            b = self.blatt_lesen()
            self.p = self.wb.protokolle.aendern(self.p["id"], blatt=b, titel=b["titel"])
            self._fotos_extra = {}
        except GesperrtFehler:
            return
        for (aid, name), e in self.felder.items():
            if isinstance(e, QLineEdit):
                self._faerben(e, e.text())
        self._faerben(self.titel, self.titel.text())
        self.geaendert.emit()


# ---------- Versenden ----------
class VersandPanel(QFrame):
    geschlossen = Signal()
    vermerkt = Signal()
    sichtbar = Signal(bool)

    def showEvent(self, e):
        super().showEvent(e); self.sichtbar.emit(True)

    def hideEvent(self, e):
        super().hideEvent(e); self.sichtbar.emit(False)

    def __init__(self, werkbank, cfg_holen, cfg_speichern):
        super().__init__()
        self.wb, self.cfg_holen, self.cfg_speichern = werkbank, cfg_holen, cfg_speichern
        self.setObjectName("versand")
        self.p = None
        self.weg, self.ton_wahl = "mail", "foermlich"
        # Inhalt rollbar (0.1.14, Durchsicht 22.12.): auf einem kleineren Bildschirm lagen „Anhang“ und die Knöpfe sonst über dem Text
        aussen = QVBoxLayout(self); aussen.setContentsMargins(0, 0, 0, 0)
        rolle = QScrollArea(); rolle.setWidgetResizable(True); rolle.setFrameShape(QFrame.NoFrame)
        innen = QWidget(); innen.setObjectName("versand_innen"); rolle.setWidget(innen); aussen.addWidget(rolle)
        self._rolle = rolle
        v = QVBoxLayout(innen)
        kopf = QHBoxLayout(); kopf.addWidget(QLabel("<b>Versenden</b>")); kopf.addStretch()
        zu = QPushButton("Schließen"); zu.clicked.connect(lambda: (self.hide(), self.geschlossen.emit())); kopf.addWidget(zu); v.addLayout(kopf)
        self.meldung = QLabel(""); self.meldung.setWordWrap(True); v.addWidget(self.meldung)
        r = QHBoxLayout()
        self.weg_knoepfe = self._seg([("mail", "E-Mail"), ("whatsapp", "WhatsApp")], self._weg)
        self.ton_knoepfe = self._seg([("foermlich", "Förmlich"), ("kollegial", "Kollegial"), ("kurz", "Kurz")], self._ton)
        g1 = QVBoxLayout(); g1.addWidget(leise("Weg")); g1.addLayout(self.weg_knoepfe[0])
        g2 = QVBoxLayout(); g2.addWidget(leise("Ton des Vorschlags")); g2.addLayout(self.ton_knoepfe[0])
        r.addLayout(g1); r.addSpacing(30); r.addLayout(g2); r.addStretch(); v.addLayout(r)
        self.empf_titel = leise(""); v.addWidget(self.empf_titel)
        self.empf = QListWidget(); self.empf.setMaximumHeight(130); v.addWidget(self.empf)
        self.betreff = QLineEdit(); self.betreff_lab = leise("Betreff"); v.addWidget(self.betreff_lab); v.addWidget(self.betreff)
        v.addWidget(leise("Text (Vorschlag der KI – frei änderbar)"))
        self.text = QPlainTextEdit(); self.text.setMinimumHeight(200); v.addWidget(self.text)
        self.anhang = leise(""); v.addWidget(self.anhang)
        z = QHBoxLayout()
        self.senden = QPushButton("In Mail öffnen"); primaer(self.senden); self.senden.clicked.connect(self._oeffnen)
        neu = QPushButton("Text neu vorschlagen"); neu.clicked.connect(self._vorschlag)
        z.addWidget(self.senden); z.addWidget(neu); z.addStretch(); v.addLayout(z)
        self.erkl = leise(""); v.addWidget(self.erkl)
        self.auto = QCheckBox("Nach der Freigabe gleich „Versenden“ öffnen")
        self.auto.setChecked(self.cfg_holen().get("versand_auto", True) is not False)
        self.auto.toggled.connect(lambda an: self._cfg("versand_auto", an)); v.addWidget(self.auto)
        self.text.setMinimumHeight(140)

    def sizeHint(self):
        from PySide6.QtCore import QSize
        h = self._rolle.widget().sizeHint().height() + 6
        return QSize(super().sizeHint().width(), h)

    def _cfg(self, k, wert):
        c = self.cfg_holen(); c[k] = wert; self.cfg_speichern(c)

    def _seg(self, teile, beim):
        h = QHBoxLayout(); h.setSpacing(0); g = QButtonGroup(self); kn = {}
        for k, n in teile:
            b = QToolButton(); b.setText(n); b.setCheckable(True); b.clicked.connect(lambda _=False, k=k: beim(k)); g.addButton(b); h.addWidget(b); kn[k] = b
        return h, kn

    def oeffnen(self, p: dict, weg: str = "mail"):
        self.p = p
        self.weg = weg; self.ton_wahl = "kurz" if weg == "whatsapp" else "foermlich"
        self.meldung.setText("")
        self._vorschlag(); self.show()

    def _weg(self, k):
        self.weg = k
        if k == "whatsapp" and self.ton_wahl == "foermlich":
            self.ton_wahl = "kurz"
        self._vorschlag()

    def _ton(self, k):
        self.ton_wahl = k; self._vorschlag()

    def _vorschlag(self):
        if not self.p:
            return
        for k, b in self.weg_knoepfe[1].items():
            b.setChecked(k == self.weg)
        for k, b in self.ton_knoepfe[1].items():
            b.setChecked(k == self.ton_wahl)
        vs = self.wb.versand_vorschlag(self.p, self.weg, self.ton_wahl)
        kontakte = self.wb.namen.kontakte()
        alle = list(dict.fromkeys(vs["an"] + list(kontakte)))
        self.empf.clear()
        ziel = 0 if self.weg == "mail" else 1
        quelle = "dem Gesprächspartner" if self.p["vorlage"] == "telefon" else "den Teilnehmern"
        self.empf_titel.setText(f"Empfänger – vorgeschlagen aus {quelle}")
        for n in alle:
            k = kontakte.get(n, ("", ""))
            w = k[ziel] if len(k) > ziel else ""
            it = QListWidgetItem(f"{namen_vorne(n)}  —  {w or ('keine E-Mail' if self.weg == 'mail' else 'keine Handynummer')}")
            it.setData(Qt.UserRole, n)
            it.setFlags((it.flags() | Qt.ItemIsUserCheckable) if w else (it.flags() & ~Qt.ItemIsEnabled))
            it.setCheckState(Qt.Checked if (n in vs["an"] and w) else Qt.Unchecked)
            self.empf.addItem(it)
        self.betreff.setText(vs["betreff"])
        for w in (self.betreff, self.betreff_lab):
            w.setVisible(self.weg == "mail")
        self.text.setPlainText(vs["text"]); self.text.setMinimumHeight(120 if self.ton_wahl == "kurz" else 180)
        self.anhang.setText("Anhang: " + (" · ".join(Path(a).name for a in vs["anhaenge"]) or "noch keine Datei"))
        self.senden.setText("In Mail öffnen" if self.weg == "mail" else "In WhatsApp öffnen")
        self.erkl.setText("Öffnet eine fertige Mail in Apple Mail bzw. Outlook mit Anhang – du drückst nur noch „Senden“."
                          if self.weg == "mail" else "Öffnet WhatsApp am Mac mit Text; das PDF liegt in der Zwischenablage (⌘V im Chat). "
                          "Chat oder Gruppe wählst du dort; bei genau einem Empfänger öffnet sich sein Chat.")

    def gewaehlt(self) -> list[str]:
        return [self.empf.item(i).data(Qt.UserRole) for i in range(self.empf.count()) if self.empf.item(i).checkState() == Qt.Checked]

    def _oeffnen(self):
        an = self.gewaehlt()
        kontakte = self.wb.namen.kontakte()
        adr = versand.adressen(an, kontakte, self.weg)
        if not adr:
            self.meldung.setText("Bitte mindestens einen Empfänger wählen (mit E-Mail bzw. Handynummer in der Namensliste)."); return
        anh = self.wb.versand_vorschlag(self.p, self.weg, self.ton_wahl)["anhaenge"]
        try:
            if self.weg == "mail":
                prog = macos.mail_oeffnen(adr, self.betreff.text(), self.text.toPlainText(), anh, self.cfg_holen().get("mail_programm", "auto"))
                meld = f"Mail an {len(adr)} Empfänger in {prog} geöffnet – bitte dort „Senden“ drücken."
            else:
                meld = macos.whatsapp_oeffnen(self.text.toPlainText(), adr[0][1] if len(adr) == 1 else "", anh[0] if anh else "")
        except macos.MacFehler as ex:
            self.meldung.setText(f"Ging nicht: {ex}"); return
        self.p = self.wb.protokolle.versand_vermerken(self.p["id"], self.weg, [n for n, _ in adr])
        self.meldung.setText("✓ " + meld)
        self.vermerkt.emit()


# ---------- Neues Protokoll / Entwurf ----------
class _Bote(QObject):
    entwurf = Signal(str, str)        # Protokoll-ID, Fehler
    abschrift = Signal(str, str)      # Text, Fehler
    stand = Signal(str)


class NeuesProtokoll(QWidget):
    zur_liste = Signal()
    zum_chat = Signal()               # Rückweg, wenn der Entwurf aus dem Chat kam (Peter 17.12.)

    def __init__(self, werkbank, cfg_holen, cfg_speichern, engine_holen, hoerer_holen, aufnahme_bauen):
        super().__init__()
        self.wb, self.cfg_holen, self.cfg_speichern = werkbank, cfg_holen, cfg_speichern
        self.engine_holen, self.hoerer_holen, self.aufnahme_bauen = engine_holen, hoerer_holen, aufnahme_bauen
        self.bote = _Bote(self)
        self.bote.entwurf.connect(self._entwurf_da); self.bote.abschrift.connect(self._abschrift_da)
        self.bote.stand.connect(lambda t: self.kis.setText(t))
        self.p = None
        self.vorlage_id = "besprechung"
        self.quelle = "mic"
        self.herkunft = None              # 'chat' = aus dem Chat geöffnet → „← Zurück zum Chat“, Verwerfen führt dorthin zurück
        v = QVBoxLayout(self)
        self.zurueck = QPushButton("← Zurück zum Chat"); self.zurueck.setProperty("link", "true"); self.zurueck.setCursor(Qt.PointingHandCursor)
        self.zurueck.clicked.connect(self.zum_chat.emit); self.zurueck.hide()
        zr = QHBoxLayout(); zr.addWidget(self.zurueck); zr.addStretch(); v.addLayout(zr)
        self.stepper = QHBoxLayout(); self.stepper.setSpacing(6); self.schritt_chips = []
        for i, s_ in enumerate(SCHRITTE, 1):
            c = QLabel(s_ if i > 2 else f"{i} · {s_}"); c.setProperty("chip", "true"); self.schritt_chips.append(c); self.stepper.addWidget(c)
            c.setVisible(i > 2)     # 0.1.10: ein Protokoll entsteht im Chat — hier nur noch „Entwurf prüfen“ und „Freigegeben“
        self.stepper.addStretch(); v.addLayout(self.stepper)
        self.stapel = QStackedWidget(); v.addWidget(self.stapel, 1)
        self._schritt1(); self._schritt2(); self._schritt3()
        self.schritt(1)

    # --- Schritt 1 ---
    def _schritt1(self):
        w = QWidget(); v = QVBoxLayout(w)
        k, kv = karte("Vorlage"); self.vorlagen_box = QHBoxLayout(); kv.addLayout(self.vorlagen_box); v.addWidget(k)
        k, kv = karte("Rahmendaten"); g = QGridLayout()
        self.datum = QDateEdit(QDate.currentDate()); self.datum.setCalendarPopup(True); self.datum.setDisplayFormat("dd.MM.yyyy")
        self.art_ort = QComboBox(); self.art_ort.setEditable(True); self.art_ort.addItems(ARTEN_ORT)
        self.titel = QLineEdit()
        g.addWidget(QLabel("Datum"), 0, 0); g.addWidget(self.datum, 1, 0); g.addWidget(QLabel("Art / Ort"), 0, 1); g.addWidget(self.art_ort, 1, 1)
        g.addWidget(QLabel("Titel"), 2, 0, 1, 2); g.addWidget(self.titel, 3, 0, 1, 2); kv.addLayout(g)
        kv.addWidget(leise("Teilnehmer (aus der Namensliste der App)"))
        self.teil = QListWidget(); self.teil.setMaximumHeight(160); kv.addWidget(self.teil)
        v.addWidget(k)
        z = QHBoxLayout(); b = QPushButton("Weiter zur Aufnahme"); primaer(b); b.clicked.connect(lambda: self.schritt(2)); z.addWidget(b); z.addStretch()
        v.addLayout(z); v.addStretch()
        self.stapel.addWidget(w)

    def _vorlagen_zeigen(self):
        while self.vorlagen_box.count():
            x = self.vorlagen_box.takeAt(0).widget()
            if x:
                x.deleteLater()
        self._vorlage_knoepfe = {}
        for vo in self.wb.vorlagen.alle():
            b = QRadioButton(vo["name"]); b.setChecked(vo["id"] == self.vorlage_id)
            b.toggled.connect(lambda an, k=vo["id"]: an and setattr(self, "vorlage_id", k))
            self.vorlagen_box.addWidget(b); self._vorlage_knoepfe[vo["id"]] = b
        self.vorlagen_box.addStretch()
        gewaehlt = set(self.cfg_holen().get("letzte_teilnehmer") or [])
        self.teil.clear()
        for n in self.wb.namen.alle():
            it = QListWidgetItem(f"{n['name']}" + (f" · {n['funktion']}" if n.get("funktion") else "")); it.setData(Qt.UserRole, n["name"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if n["name"] in gewaehlt else Qt.Unchecked)
            self.teil.addItem(it)

    def teilnehmer(self) -> list[str]:
        return [self.teil.item(i).data(Qt.UserRole) for i in range(self.teil.count()) if self.teil.item(i).checkState() == Qt.Checked]

    # --- Schritt 2 ---
    def _schritt2(self):
        w = QWidget(); v = QVBoxLayout(w)
        k, kv = karte("Was wird aufgenommen?")
        q = QHBoxLayout(); self.quellen = {}
        for key in ("mic", "mac", "datei", "text"):
            r = QRadioButton(QUELLEN[key]); r.setChecked(key == "mic"); r.toggled.connect(lambda an, key=key: an and self._quelle(key))
            q.addWidget(r); self.quellen[key] = r
        q.addStretch(); kv.addLayout(q)
        self.aufn = AufnahmeKarte(); self.aufn.fertig.connect(lambda t, d, qu, f: self._abschrift_da(t, f))
        self.aufn.abgebrochen.connect(lambda: None)
        kv.addWidget(self.aufn)
        self.datei_knopf = QPushButton("Tondatei wählen … (m4a, mp3, wav)"); self.datei_knopf.clicked.connect(self._tondatei); kv.addWidget(self.datei_knopf)
        kv.addWidget(QLabel("Abschrift / Notizen"))
        self.tx = QPlainTextEdit(); self.tx.setMinimumHeight(180); self.tx.textChanged.connect(lambda: self.ent.setEnabled(bool(self.tx.toPlainText().strip())))
        kv.addWidget(self.tx)
        z = QHBoxLayout()
        zur = QPushButton("Zurück"); zur.clicked.connect(lambda: self.schritt(1))
        self.ent = QPushButton("Entwurf erstellen"); primaer(self.ent); self.ent.setEnabled(False); self.ent.clicked.connect(self._entwurf)
        self.kis = leise("")
        z.addWidget(zur); z.addWidget(self.ent); z.addWidget(self.kis, 1); kv.addLayout(z)
        v.addWidget(k); v.addStretch()
        self.stapel.addWidget(w)
        self._quelle("mic")

    def _quelle(self, k):
        self.quelle = k
        self.aufn.setVisible(k in ("mic", "mac"))
        if k in ("mic", "mac"):
            self.aufn.wahl[k].setChecked(True)
            if self.aufn.rec is None:
                self.aufn.vorbereiten(self.aufnahme_bauen(), self.hoerer_holen)
        self.datei_knopf.setVisible(k == "datei")

    def _tondatei(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Tondatei", str(Path.home()), "Ton (*.m4a *.mp3 *.wav *.aac *.caf)")
        if not pfad:
            return
        self.kis.setText("Tondatei wird umgewandelt und abgeschrieben …")

        def los():
            from .abschrift import abschreiben
            try:
                ordner = self.wb.ordner / "aufnahmen"; ordner.mkdir(parents=True, exist_ok=True)
                wav = tondatei_wav(Path(pfad), ordner / (Path(pfad).stem + ".wav"))
                self.bote.abschrift.emit(abschreiben(wav, self.hoerer_holen().hoeren_datei, "de", lambda t: self.bote.stand.emit(t)), "")
            except Exception as ex:  # noqa: BLE001
                self.bote.abschrift.emit("", f"Tondatei: {ex}")
        threading.Thread(target=los, daemon=True).start()

    def _abschrift_da(self, text, fehler):
        self.kis.setText(fehler)
        if text:
            alt = self.tx.toPlainText().strip()
            self.tx.setPlainText((alt + "\n\n" if alt else "") + text)

    def _entwurf(self):
        self.ent.setEnabled(False); self.kis.setText("Die KI auf diesem Mac schreibt den Entwurf …")
        teil = self.teilnehmer()
        c = self.cfg_holen(); c["letzte_teilnehmer"] = teil; self.cfg_speichern(c)
        args = (self.vorlage_id, self.tx.toPlainText(), self.titel.text().strip(), self.datum.date().toString("yyyy-MM-dd"), teil,
                self.art_ort.currentText())

        def los():
            try:
                eng = self.engine_holen()
                if eng and not eng.bereit():
                    self.bote.stand.emit(f"{eng.modell_name} wird gestartet …")
                    eng.starten(fortschritt=lambda t, _p: self.bote.stand.emit(t))
                p = self.wb.entwurf(*args)
                self.bote.entwurf.emit(p["id"], "")
            except Exception as ex:  # noqa: BLE001
                self.bote.entwurf.emit("", f"Entwurf ging nicht: {ex}")
        threading.Thread(target=los, daemon=True).start()

    def _entwurf_da(self, pid, fehler):
        self.ent.setEnabled(True); self.kis.setText(fehler)
        if pid:
            self.oeffnen(pid)

    # --- Schritt 3/4 ---
    def _schritt3(self):
        w = QWidget(); h = QHBoxLayout(w)
        links = QScrollArea(); links.setWidgetResizable(True); links.setFrameShape(QFrame.NoFrame)
        self.editor = BlattEditor(self.wb); self.editor.geaendert.connect(self._seite_rechts)
        self.vorschau = QTextBrowser(); self.vorschau.hide()
        # Blatt wie Papier: auch im dunklen Modus weiß (0.1.14, Durchsicht 22.12.: dunkle Schrift auf dunklem Grund war kaum lesbar)
        self.vorschau.setStyleSheet("QTextBrowser { background: #ffffff; color: #222222; }")
        lw = QWidget(); lv = QVBoxLayout(lw); lv.addWidget(self.editor); lv.addWidget(self.vorschau, 1); links.setWidget(lw)
        rechts = QWidget(); rechts.setMinimumWidth(250); rechts.setMaximumWidth(330); self.rv = QVBoxLayout(rechts)
        self.versand = VersandPanel(self.wb, self.cfg_holen, self.cfg_speichern); self.versand.hide()
        self.versand.vermerkt.connect(self._seite_rechts)
        spalte = QVBoxLayout(); spalte.addWidget(self.versand, 1)
        zwei_w = QWidget(); zwei = QHBoxLayout(zwei_w); zwei.setContentsMargins(0, 0, 0, 0); zwei.addWidget(links, 1); zwei.addWidget(rechts)
        spalte.addWidget(zwei_w, 1)
        # Beim Versenden hat das Fenster „Versenden“ den ganzen Platz — sonst war „In Mail öffnen“ auf kleineren Bildschirmen nur
        # durch Rollen erreichbar (0.1.14, Durchsicht 22.12.); „Schließen“ zeigt das Protokoll wieder
        self.versand.sichtbar.connect(lambda an: zwei_w.setVisible(not an))
        h.addLayout(spalte)
        self.r_titel = QLabel(""); self.r_text = QLabel(""); self.r_text.setWordWrap(True); self.r_text.setTextFormat(Qt.RichText)
        self.r_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.frei = QPushButton("Freigeben und speichern"); primaer(self.frei); self.frei.clicked.connect(self._freigeben)
        # Senden: zwei Knöpfe – E-Mail und WhatsApp (Peter 17.12.); stehen immer da, gehen erst nach der Freigabe
        self.v_mail = QPushButton("Senden per E-Mail"); primaer(self.v_mail); self.v_mail.clicked.connect(lambda: self.versand.oeffnen(self.p, "mail"))
        self.v_wa = QPushButton("Senden per WhatsApp"); primaer(self.v_wa); self.v_wa.clicked.connect(lambda: self.versand.oeffnen(self.p, "whatsapp"))
        self.v_hinweis = leise("Senden geht nach der Freigabe – erst „Freigeben und speichern“.")
        self.finder = QPushButton("Im Finder zeigen"); self.finder.clicked.connect(self._finder)
        self.zl = QPushButton("Zu den Protokollen"); self.zl.clicked.connect(self.zur_liste.emit)
        self.loe = QPushButton("Entwurf löschen"); self.loe.clicked.connect(self._loeschen)
        self.vermerke = leise("")
        for x in (self.r_titel, self.r_text, self.frei, self.v_mail, self.v_wa, self.v_hinweis, self.finder, self.vermerke, self.zl, self.loe):
            self.rv.addWidget(x)
        self.rv.addStretch()
        self.stapel.addWidget(w)

    def schritt(self, n: int):
        self._schritt = n
        self.stepper_zeichnen()
        if n == 1:
            self._vorlagen_zeigen()
        self.stapel.setCurrentIndex(min(n, 3) - 1)

    def stepper_zeichnen(self):
        """Schrittleiste in den Farben des aktuellen Modus (auch nach dem Umschalten Hell/Dunkel)."""
        n = getattr(self, "_schritt", 1)
        for i, c in enumerate(self.schritt_chips, 1):
            c.setProperty("an", "true" if i == n else "false"); c.style().unpolish(c); c.style().polish(c)

    def herkunft_setzen(self, h: str | None):
        self.herkunft = h; self.zurueck.setVisible(h == "chat")

    def neu(self):
        self.p = None; self.tx.clear(); self.titel.clear(); self.versand.hide(); self.schritt(1)

    def oeffnen(self, pid: str, versand_weg: str | None = None):
        self.p = self.wb.protokolle.laden(pid)
        if not self.p:
            return
        self.versand.hide()
        self.editor.laden(self.p)
        self._seite_rechts()
        self.schritt(4 if self.p["stand"] == "freigegeben" else 3)
        if versand_weg and self.p["stand"] == "freigegeben":
            self.versand.oeffnen(self.p, versand_weg)

    def _seite_rechts(self):
        self.p = self.wb.protokolle.laden(self.p["id"])
        frei = self.p["stand"] == "freigegeben"
        self.editor.setVisible(not frei); self.vorschau.setVisible(frei)
        if frei:
            self.vorschau.setHtml(self.wb.html(self.p))
            d = self.p.get("dateien") or {}
            name = ausgabe.ORTE.get(speicher_aus(self.cfg_holen()).get("ort"), ("Speicherort",))[0]
            self.r_titel.setText("<b>Freigegeben</b>")
            self.r_text.setText(f"Gespeichert ({name}):<br>" + "<br>".join(f"<code>{brechbar(x)}</code>" for x in d.values())
                                + "<br><br>Der Ton ist gelöscht. Das Protokoll ist gesperrt.")
            self.vermerke.setText("<br>".join("✓ " + x.get("text", "") for x in self.p.get("versand") or []))
        else:
            l = self.wb.luecken(self.p)
            self.r_titel.setText("<b>Entwurf prüfen</b>")
            self.r_text.setText("Im Blatt direkt ändern. Gelb = fehlt, bitte ergänzen."
                                + (f"<br><br><b>Noch offen ({len(l)}):</b><br>" + "<br>".join(
                                    f"• {x['titel']}" + (f" – {x['feld']}" if x["feld"] else "") + (f" (Zeile {x['zeile'] + 1})" if x["zeile"] is not None else "")
                                    for x in l) if l else "<br><br>✓ Keine Lücken mehr."))
            self.frei.setEnabled(not l)
            self.vermerke.setText("")
        for w in (self.frei, self.loe):
            w.setVisible(not frei)
        for w in (self.v_mail, self.v_wa):
            w.setEnabled(bool(frei))
        self.v_hinweis.setVisible(not frei)
        self.finder.setVisible(frei)

    def _freigeben(self):
        self.editor._speichern()
        wer = self.wb.verfasser()
        if not wer:
            QMessageBox.information(self, "Freigeben", "Bitte zuerst unter Einstellungen → Allgemein → Meine Angaben deinen Namen eintragen "
                                    "(für den Stempel)."); return
        try:
            self.p = self.wb.freigeben(self.p["id"], wer)
        except LueckenFehler as ex:
            QMessageBox.information(self, "Freigeben", str(ex)); return
        except ausgabe.SpeicherFehler as ex:
            QMessageBox.warning(self, "Speichern", f"Freigegeben, aber nicht gespeichert: {ex}\n\nDanach über „Im Finder zeigen“ die Dateien erneut erzeugen."); self.p = self.wb.protokolle.laden(self.p["id"])
        except Exception as ex:  # noqa: BLE001 — Freigeben darf nie still scheitern (21.12.)
            from . import fehlerprotokoll
            fehlerprotokoll.ausnahme("Freigeben", ex)
            QMessageBox.warning(self, "Freigeben", f"Freigeben hat nicht geklappt: {type(ex).__name__}: {ex}")
            self.p = self.wb.protokolle.laden(self.p["id"]) or self.p
            if self.p.get("stand") != "freigegeben":
                return
        self._seite_rechts(); self.schritt(4)
        if self.cfg_holen().get("versand_auto", True) is not False:
            self.versand.oeffnen(self.p)

    def _finder(self):
        d = (self.p.get("dateien") or {})
        if not d:
            try:
                self.p = self.wb.dateien_erzeugen(self.p); d = self.p.get("dateien") or {}
            except ausgabe.SpeicherFehler as ex:
                QMessageBox.warning(self, "Speichern", str(ex)); return
            self._seite_rechts()
        try:
            macos.im_finder_zeigen(next(iter(d.values())))
        except macos.MacFehler as ex:
            QMessageBox.information(self, "Finder", str(ex))

    def _loeschen(self):
        if QMessageBox.question(self, "Entwurf löschen", f"Entwurf „{self.p['titel']}“ wirklich löschen?") != QMessageBox.Yes:
            return
        self.wb.protokolle.loeschen(self.p["id"])
        (self.zum_chat if self.herkunft == "chat" else self.zur_liste).emit()
