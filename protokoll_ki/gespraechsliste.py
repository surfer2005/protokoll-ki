"""Gespräche in der Seitenleiste (0.1.26, Peter 2026-12-02: „gibt es auch den Chatverlauf … ja bitte bauen“): unter den
Seiten wie in der Claude-App — „+ Neues Gespräch“, Suche, Liste (zuletzt geändertes oben). Klick öffnet, Doppelklick oder
Rechtsklick → „Umbenennen“, Rechtsklick → „Löschen“ (mit Rückfrage). Die Daten liegen in verlauf.py.

Protokoll KI 0.1.2 (Peter 17.12.: „vielleicht noch neuer Ordner“): „+ Ordner“ legt einen Ordner an; Ordner stehen oben (Klick klappt
auf/zu, ⋯ = Umbenennen, Löschen — die Chats darin bleiben), je Chat im Menü „In Ordner verschieben“. Beim Suchen eine flache Liste.

0.1.37 (Peter 2026-12-07, Bildschirmfoto): Überschrift „Chats“, Knopf „+ Chat“, Suchfeld „Chats suchen“, je Chat rechts ⋯ mit
„Umbenennen“ und „Löschen“ (Rückfrage) — gleich wie im Chat im Heimnetz (Browser). Rechtsklick und Doppelklick gehen weiter."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
                               QPushButton, QToolButton, QVBoxLayout, QWidget)

from . import verlauf
from .aussehen import symbol, ton


def fragen_loeschen(eltern, titel: str) -> bool:
    """Rückfrage vor dem Löschen — deutsche Knöpfe, „Abbrechen“ ist die Vorgabe."""
    box = QMessageBox(eltern); box.setIcon(QMessageBox.Warning); box.setWindowTitle("Chat löschen")
    box.setText(f"Chat „{titel}“ löschen?"); box.setInformativeText("Es liegt nur auf diesem Mac und ist danach weg.")
    ja = box.addButton("Löschen", QMessageBox.DestructiveRole); nein = box.addButton("Abbrechen", QMessageBox.RejectRole)
    box.setDefaultButton(nein); box.exec()
    return box.clickedButton() is ja


ORDNER = Qt.UserRole + 1          # Ordner-Zeile: dort steht die Ordner-ID (Chat-Zeilen: Gesprächs-ID in Qt.UserRole)


class _OrdnerZeile(QWidget):
    def __init__(self, liste: "GespraechsListe", oid: str, name: str):
        super().__init__()
        self.setAttribute(Qt.WA_TranslucentBackground)
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 14, 0); h.addStretch()
        self.mehr = QToolButton(); self.mehr.setText("⋯"); self.mehr.setObjectName("chatmehr"); self.mehr.setCursor(Qt.PointingHandCursor)
        self.mehr.setToolTip("Ordner umbenennen oder löschen"); self.mehr.setAccessibleName(f"Mehr zu Ordner „{name}“")
        self.mehr.clicked.connect(lambda: liste.ordner_menue_bauen(oid).exec(self.mehr.mapToGlobal(self.mehr.rect().bottomLeft())))
        h.addWidget(self.mehr, 0, Qt.AlignVCenter)


class _Zeile(QWidget):
    """Über einem Listeneintrag: rechts der Knopf ⋯ (Umbenennen, Löschen). Der Rest ist durchsichtig — ein Klick dort geht an die
    Liste (öffnen, Doppelklick = umbenennen, Rechtsklick = Menü)."""

    def __init__(self, liste: "GespraechsListe", gid: str, titel: str):
        super().__init__()
        self.setAttribute(Qt.WA_TranslucentBackground)
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 14, 0); h.addStretch()
        self.mehr = QToolButton(); self.mehr.setText("⋯"); self.mehr.setObjectName("chatmehr"); self.mehr.setCursor(Qt.PointingHandCursor)
        self.mehr.setToolTip("Umbenennen oder löschen"); self.mehr.setAccessibleName(f"Mehr zu „{titel}“")
        self.mehr.clicked.connect(lambda: liste.menue_zeigen(gid, self.mehr.mapToGlobal(self.mehr.rect().bottomLeft())))
        h.addWidget(self.mehr, 0, Qt.AlignVCenter)


class GespraechsListe(QWidget):
    oeffnen = Signal(str)          # Gesprächs-ID
    neu = Signal()
    geloescht = Signal(str)
    umbenannt = Signal(str, str)   # ID, Titel

    def __init__(self):
        super().__init__()
        self.aktiv: str | None = None
        self.fragen = fragen_loeschen                  # in Tests ersetzbar
        self.titel_fragen = lambda alt: QInputDialog.getText(self, "Gespräch umbenennen", "Titel:", text=alt)
        self.ordner_fragen = lambda alt="": QInputDialog.getText(self, "Ordner", "Name des Ordners:", text=alt)
        self.ordner_loeschen_fragen = lambda name: QMessageBox.question(
            self, "Ordner löschen", f"Ordner „{name}“ löschen? Die Chats darin bleiben und stehen danach ohne Ordner.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(4)
        kopf = QHBoxLayout(); kopf.setContentsMargins(12, 0, 0, 0)
        k = QLabel("Chats"); k.setObjectName("leistenkopf"); ton(k, "leise")
        self.neu_knopf = QPushButton("+ Chat"); self.neu_knopf.setObjectName("chatneu"); self.neu_knopf.setToolTip("Neuer Chat")
        self.neu_knopf.setCursor(Qt.PointingHandCursor); self.neu_knopf.clicked.connect(self.neu.emit)
        self.ordner_knopf = QPushButton("+ Ordner"); self.ordner_knopf.setObjectName("chatneu"); self.ordner_knopf.setToolTip("Neuer Ordner für Chats")
        self.ordner_knopf.setCursor(Qt.PointingHandCursor); self.ordner_knopf.clicked.connect(self.ordner_neu)
        for b in (self.ordner_knopf, self.neu_knopf):        # nie abschneiden (Peter 17.12.: „Ordn…“, „+ Cha…“)
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(b.text()) + 26)
        kopf.setSpacing(4); kopf.addWidget(k); kopf.addStretch(); kopf.addWidget(self.ordner_knopf); kopf.addWidget(self.neu_knopf)
        lay.addLayout(kopf)
        self.suche = QLineEdit(); self.suche.setPlaceholderText("Chats suchen"); self.suche.setClearButtonEnabled(True)
        self.suche.setObjectName("leistensuche"); self.suche.textChanged.connect(lambda _t: self.aktualisieren())
        lay.addWidget(self.suche)
        self.liste = QListWidget(); self.liste.setObjectName("gespraeche"); self.liste.setFocusPolicy(Qt.NoFocus)
        self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.liste.setTextElideMode(Qt.ElideRight)
        self.liste.setContextMenuPolicy(Qt.CustomContextMenu); self.liste.customContextMenuRequested.connect(self.menue)
        self.liste.itemClicked.connect(self._geklickt)
        self.liste.itemDoubleClicked.connect(lambda it: it.data(ORDNER) is None and self.umbenennen(it.data(Qt.UserRole)))
        lay.addWidget(self.liste, 1)
        self.leer = QLabel(""); self.leer.setWordWrap(True); ton(self.leer, "leise"); self.leer.setContentsMargins(12, 2, 8, 0)
        lay.addWidget(self.leer)
        self.symbole_auffrischen(); self.aktualisieren()

    def symbole_auffrischen(self):
        if not getattr(self, "_lupe", None):
            self._lupe = self.suche.addAction(symbol("suche", "blass", 14), QLineEdit.LeadingPosition)
        self._lupe.setIcon(symbol("suche", "blass", 14))

    def aktualisieren(self, aktiv: str | None = "unveraendert"):
        if aktiv != "unveraendert":
            self.aktiv = aktiv
        q = self.suche.text().strip()
        eintraege = verlauf.suchen(q) if q else verlauf.liste()
        self.liste.blockSignals(True); self.liste.clear()
        ordner = [] if q else verlauf.ordner_liste()
        ids = {o["id"] for o in ordner}
        for o in ordner:
            drin = [e for e in eintraege if e.get("ordner") == o["id"]]
            it = QListWidgetItem(f"{'▸' if o.get('zu') else '▾'}  {o['name']}  ({len(drin)})"); it.setData(ORDNER, o["id"])
            f = it.font(); f.setBold(True); it.setFont(f); it.setToolTip("Klick: auf- oder zuklappen")
            self.liste.addItem(it); self.liste.setItemWidget(it, _OrdnerZeile(self, o["id"], o["name"]))
            if not o.get("zu"):
                self._zeilen_setzen([(e, True) for e in drin])
        self._zeilen_setzen([(e, False) for e in eintraege if q or e.get("ordner") not in ids])
        if not self.aktiv:
            self.liste.clearSelection()
        self.liste.blockSignals(False)
        self.leer.setText("" if eintraege else ("Nichts gefunden." if q else "Noch keine Chats — sie erscheinen hier nach der ersten Antwort."))
        self.leer.setVisible(not eintraege)

    def _zeilen_setzen(self, zeilen):
        for e, ein in zeilen:
            it = QListWidgetItem(("      " if ein else "") + e["titel"]); it.setData(Qt.UserRole, e["id"])
            it.setToolTip(f"{e['titel']}\n{verlauf.zeit_kurz(e['geaendert'])} · {e['anzahl']} Nachrichten")
            self.liste.addItem(it)
            self.liste.setItemWidget(it, _Zeile(self, e["id"], e["titel"]))
            if e["id"] == self.aktiv:
                it.setSelected(True); self.liste.setCurrentItem(it)

    def _geklickt(self, it):
        oid = it.data(ORDNER)
        if oid is not None:
            zu = next((o.get("zu") for o in verlauf.ordner_liste() if o["id"] == oid), False)
            verlauf.ordner_zu(oid, not zu); self.aktualisieren(); return
        self.oeffnen.emit(it.data(Qt.UserRole))

    def ordner_neu(self):
        name, ok = self.ordner_fragen("")
        if ok and name.strip():
            verlauf.ordner_anlegen(name); self.aktualisieren()

    def ordner_menue_bauen(self, oid: str) -> QMenu:
        m = QMenu(self)
        name = next((o["name"] for o in verlauf.ordner_liste() if o["id"] == oid), "")
        m.addAction("Umbenennen", lambda: self._ordner_umbenennen(oid, name))
        m.addSeparator()
        m.addAction("Ordner löschen", lambda: self._ordner_loeschen(oid, name))
        return m

    def _ordner_umbenennen(self, oid: str, alt: str):
        name, ok = self.ordner_fragen(alt)
        if ok and name.strip():
            verlauf.ordner_umbenennen(oid, name); self.aktualisieren()

    def _ordner_loeschen(self, oid: str, name: str):
        if self.ordner_loeschen_fragen(name):
            verlauf.ordner_loeschen(oid); self.aktualisieren()

    def verschieben(self, gid: str, oid: str | None):
        verlauf.verschieben(gid, oid); self.aktualisieren()

    def menue_bauen(self, gid: str) -> QMenu:
        """Das Menü zu einem Chat — gleich für ⋯ und Rechtsklick."""
        m = QMenu(self)
        m.addAction("Umbenennen", lambda: self.umbenennen(gid))
        ordner = verlauf.ordner_liste()
        jetzt = (verlauf.laden(gid) or {}).get("ordner")
        u = m.addMenu("In Ordner verschieben")
        for o in ordner:
            a = u.addAction(o["name"], lambda oid=o["id"]: self.verschieben(gid, oid)); a.setCheckable(True); a.setChecked(o["id"] == jetzt)
        if ordner:
            u.addSeparator()
        a = u.addAction("Ohne Ordner", lambda: self.verschieben(gid, None)); a.setCheckable(True); a.setChecked(not jetzt)
        u.addSeparator()
        u.addAction("Neuer Ordner …", lambda: self._neu_und_verschieben(gid))
        m.addSeparator()
        m.addAction("Löschen", lambda: self.loeschen(gid))
        return m

    def _neu_und_verschieben(self, gid: str):
        name, ok = self.ordner_fragen("")
        if ok and name.strip():
            o = verlauf.ordner_anlegen(name); self.verschieben(gid, o["id"])

    def menue_zeigen(self, gid: str, wo) -> None:
        self.menue_bauen(gid).exec(wo)

    def menue(self, pos):
        it = self.liste.itemAt(pos)
        if not it:
            return
        wo = self.liste.viewport().mapToGlobal(pos)
        if it.data(ORDNER) is not None:
            self.ordner_menue_bauen(it.data(ORDNER)).exec(wo); return
        self.menue_zeigen(it.data(Qt.UserRole), wo)

    def umbenennen(self, gid: str):
        g = verlauf.laden(gid)
        if not g:
            return
        titel, ok = self.titel_fragen(g.get("titel") or "")
        if ok and titel.strip():
            verlauf.umbenennen(gid, titel)
            self.umbenannt.emit(gid, titel.strip()); self.aktualisieren()

    def loeschen(self, gid: str):
        g = verlauf.laden(gid) or {}
        if self.fragen(self, g.get("titel") or "Gespräch"):
            verlauf.loeschen(gid)
            self.geloescht.emit(gid); self.aktualisieren()
