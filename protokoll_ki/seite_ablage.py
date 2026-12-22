"""Seite „Ablage“ (wie Hazel, Klick-Dummy „Protokoll KI“): Eingangsordner mit Schalter „Automatisch ablegen“ (aus = Testbetrieb),
Kopie/Verschieben, sofort/nur nachts; darunter Vorschläge · Verlauf (mit Rückgängig) · Regeln (gehen vor KI) mit Dateinamen-Muster
und Arten."""
import secrets
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QScrollArea, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from .ui_gemeinsam import brechbar, tabelle_spalte_passend, zeilen_knoepfe
from . import ablage as ab
from .ablage_dienst import neuer_eingang, pfad_aufloesen
from .aussehen import farbe, primaer, ton
from .bausteine import Schalter
from .seite_protokolle import karte, leise


def mailablage_frei(p: Path) -> Path:
    """Freier Name im Zwischenordner (zwei gleich benannte Dateien aus verschiedenen Unterordnern überschreiben sich nicht)."""
    from .mailablage import frei
    return frei(p)


def protokoll_datei(text: str, abgelegt: dict) -> str:
    """Protokollzeile „Abgelegt: <Name> → <Ordner>“ → Pfad der abgelegten Datei (aus dem Verlauf), sonst ""."""
    if not text.startswith("Abgelegt: ") or " → " not in text:
        return ""
    return abgelegt.get(text[len("Abgelegt: "):].rsplit(" → ", 1)[0], "") or ""


def ergebnis_text(name: str, r) -> str:
    """Eine Zeile für die Fläche „Hierher ziehen“: wohin es ging (Peter 20.12.: „Fortschritt, am besten auch wohin es ging“)."""
    if not r:
        return f"– {name}: schon bekannt, nicht noch einmal abgelegt"
    if "je_teil" in r:                                   # Mail: PDF + Anhänge
        zeilen = [ergebnis_text(t.get("name", "Teil"), t) for t in r["je_teil"]] or [f"– {name}: leer"]
        return f"✉ {name}\n" + "\n".join(zeilen)
    if r.get("id"):
        return f"⚠ {r.get('name') or name}: wartet unter „Zu prüfen“"
    return f"✓ {r.get('name') or name} → {r.get('ziel') or 'abgelegt'}"

def verlauf_detail(h: dict) -> str:
    """Alles zu einem Verlaufseintrag (Darüberfahren / Doppelklick)."""
    e = h.get("erkennung") or {}
    erk = " · ".join(str(e.get(k)) for k in ("art", "absender", "datum", "nummer", "betrag") if ab.bekannt(e.get(k)))
    return "\n".join(x for x in (
        f"Datei: {h.get('datei', '')}",
        f"Gelesen aus: {h.get('ein') or 'Eingang'} – {h.get('quelle', '')}",
        "Original: " + ("liegt noch im Eingang (Kopie abgelegt)" if h.get("kopie") else "verschoben"),
        f"Abgelegt als: {h.get('ziel_pfad') or (h.get('ziel', '') + '/' + h.get('name', ''))}",
        f"Erkannt: {erk}" if erk else "",
        f"Wie: {h.get('wie', '')}" + (" · durchsuchbar (Texterkennung)" if h.get("durchsuchbar") else ""),
        f"Wann: {str(h.get('zeit', '')).replace('T', ' ')}",
        "Rückgängig gemacht" if h.get("zurueck") else "") if x)


class AblageSeite(QWidget):
    eingaenge_geaendert = Signal()
    _versprochen = Signal(str, str)          # (Pfad, Fehler) — aus Mail/Outlook gezogene Mail, aus dem Faden von macOS
    neu_gelesen = Signal()                   # „Noch einmal lesen“ fertig (aus dem Faden) → Liste neu
    fortschritt = Signal(str)                # was gerade mit Hineingezogenem passiert → Fläche „Hierher ziehen“ (Peter 20.12.)

    def __init__(self, ablage, wer: str = ""):
        super().__init__()
        self.neu_gelesen.connect(lambda: self.auffrischen())
        self.a = ablage
        self.wer = wer
        self.edit = None
        self.regel_vorschlag = None
        # Eingangsordner einrichten = Einstellungen → Ablage (0.1.7, Peter 19.12.); diese Seite zeigt nur, was zu entscheiden ist —
        # ohne zweiten Scrollbalken (die Reiter füllen die Seite, gerollt wird nur im Reiter).
        self.einrichtung = QWidget(); ev = QVBoxLayout(self.einrichtung); ev.setContentsMargins(0, 0, 0, 0)
        ev.addWidget(leise("Die App beobachtet Eingangsordner, liest neue Dokumente (PDF, Bilder, Office, Mac, Mails …), benennt sie um und legt sie ab – wie Hazel, aber "
                           "die KI liest den Inhalt. Alles auf diesem Mac."))
        self.eingaenge = QVBoxLayout(); ev.addLayout(self.eingaenge)
        z = QHBoxLayout()
        b = QPushButton("+ Eingangsordner"); b.clicked.connect(self.eingang_neu)
        z.addWidget(b); z.addStretch(); ev.addLayout(z); ev.addStretch()
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        kopf = QHBoxLayout()
        self.kurz = leise(""); self.kurz.setWordWrap(True); kopf.addWidget(self.kurz, 1)

        v.addLayout(kopf)
        self.reiter = QTabWidget(); v.addWidget(self.reiter, 1)
        self.vs = QWidget(); self.vs_lay = QVBoxLayout(self.vs)
        vs_rollen = QScrollArea(); vs_rollen.setWidgetResizable(True); vs_rollen.setWidget(self.vs); vs_rollen.setFrameShape(QFrame.NoFrame)
        self.reiter.addTab(vs_rollen, "Zu prüfen")
        self.verlauf = QTableWidget(0, 5); self.verlauf.setHorizontalHeaderLabels(["Wann", "Datei", "Abgelegt als", "Wie", ""])
        self.verlauf.setWordWrap(False); self.verlauf.setTextElideMode(Qt.ElideMiddle)   # Anfang und Ende des Namens bleiben lesbar
        self.verlauf.cellDoubleClicked.connect(self._verlauf_detail)
        self.verlauf.verticalHeader().hide(); self.verlauf.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.verlauf.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        vw = QWidget(); vl = QVBoxLayout(vw); vl.addWidget(self.verlauf)
        vz = QHBoxLayout()
        vz.addWidget(leise("Rückgängig legt die Datei wieder mit altem Namen in den Eingang und löscht die Kopie bzw. holt das Original zurück."), 1)
        vweg = QPushButton("Verlauf löschen …"); vweg.clicked.connect(self._verlauf_loeschen); vz.addWidget(vweg); vl.addLayout(vz)
        self.reiter.addTab(vw, "Verlauf")
        self.regeln_w = QWidget(); self._regeln_bauen(); self.reiter.addTab(self.regeln_w, "Regeln")
        # Protokoll (0.1.7): was Fenster und Hintergrunddienst getan haben — gelesen, abgelegt, zu prüfen, Fehler
        self.prot = QTableWidget(0, 4); self.prot.setHorizontalHeaderLabels(["Wann", "Wer", "Was", ""])
        self.prot.verticalHeader().hide(); self.prot.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.prot.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        pw = QWidget(); pl = QVBoxLayout(pw); pl.setContentsMargins(0, 0, 0, 0); pl.addWidget(self.prot, 1)
        pz = QHBoxLayout(); pz.addStretch(); pweg = QPushButton("Protokoll löschen …"); pweg.clicked.connect(self._protokoll_loeschen)
        pz.addWidget(pweg); pl.addLayout(pz)
        self.reiter.addTab(pw, "Protokoll")
        # Fristen (0.1.8): Zahlungsziel, Einspruchs-/Widerspruchsfrist … aus den Dokumenten; Erinnerung kommt als Mitteilung
        self.fr = QTableWidget(0, 4); self.fr.setHorizontalHeaderLabels(["Frist", "Was", "Dokument", ""])
        self.fr.verticalHeader().hide(); self.fr.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.fr.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        fw = QWidget(); fl = QVBoxLayout(fw); fl.setContentsMargins(0, 0, 0, 0); fl.addWidget(self.fr, 1)
        fl.addWidget(leise("Die KI liest Zahlungsziele und Fristen aus den Dokumenten. Eine Woche vorher erinnert die App mit einer Mitteilung. "
                           "„In Kalender“ legt einen Termin mit Erinnerung drei Tage vorher an (Kalender bzw. Outlook fragt nach)."))
        self.reiter.insertTab(1, fw, "Fristen")
        self.setAcceptDrops(True)
        self._versprochen.connect(self._versprochen_da)
        self.uhr = QTimer(self); self.uhr.timeout.connect(self.auffrischen_wenn_geaendert); self._stand = None

    # ---------- Eingänge ----------
    def _eingaenge_zeigen(self):
        while self.eingaenge.count():
            w = self.eingaenge.takeAt(0).widget()
            if w:
                w.deleteLater()
        for e in self.a.z.eingaenge():
            k, kv = karte()
            kopf = QHBoxLayout(); kopf.addWidget(QLabel(f"<b>{e['name']}</b>")); kopf.addStretch()
            plak = QLabel("Aktiv – legt selbst ab" if e.get("auto") else "Testbetrieb – alles kommt zu „Zu prüfen“")
            plak.setStyleSheet(f"background:{farbe('primaer_weich') if e.get('auto') else '#FFF3B0'}; color:#222; border-radius:8px; padding:1px 8px")
            kopf.addWidget(plak)
            weg = QPushButton("Entfernen"); weg.clicked.connect(lambda _=False, e=e: self.eingang_weg(e)); kopf.addWidget(weg)
            kv.addLayout(kopf)
            da = pfad_aufloesen(e["pfad"]).is_dir()
            st = self.a.z.get("eingang_stand", {}).get(e.get("id") or e.get("name"))
            gelesen = (" · zuletzt durchgesehen " + st["zeit"][8:10] + "." + st["zeit"][5:7] + ". " + st["zeit"][11:16]) if st else " · noch nie durchgesehen"
            kv.addWidget(leise(f"{e.get('ort', '')} · <code>{brechbar(e['pfad'])}</code> · PDF, Bilder, Office, Pages/Numbers/Keynote, LibreOffice, Mails, XML" + ("" if da else " · <b style='color:#B5432F'>Ordner nicht erreichbar</b>") + gelesen))
            sz = QHBoxLayout(); sch = Schalter("Automatisch ablegen"); sch.setChecked(bool(e.get("auto")))
            sch.toggled.connect(lambda an, e=e: self._setzen(e, auto=an))
            text = QLabel("<b>Automatisch ablegen</b><br>" + ("Sichere Treffer (ab 80 %) legt die App selbst ab. Unsichere kommen zu „Zu prüfen“."
                                                            if e.get("auto") else "Aus: Testbetrieb. Jede Datei kommt zu „Zu prüfen“ und wird "
                                                            "erst nach deinem Klick abgelegt."))
            text.setWordWrap(True)
            sz.addWidget(sch, 0, Qt.AlignTop); sz.addWidget(text, 1); kv.addLayout(sz)
            r = QHBoxLayout()
            kop = QComboBox(); kop.addItem("Kopie ablegen, Original bleibt im Eingang", True); kop.addItem("Original verschieben", False)
            kop.setCurrentIndex(0 if e.get("kopie", True) else 1); kop.activated.connect(lambda _i, e=e, kop=kop: self._setzen(e, kopie=kop.currentData()))
            wann = QComboBox(); wann.addItem("Sofort, sobald eine Datei kommt", "sofort"); wann.addItem("Nur nachts (22–6 Uhr)", "nachts")
            wann.setCurrentIndex(1 if e.get("wann") == "nachts" else 0)
            wann.activated.connect(lambda _i, e=e, w=wann: self._setzen(e, wann=w.currentData()))
            r.addWidget(QLabel("Original")); r.addWidget(kop, 1); r.addWidget(QLabel("Wann lesen")); r.addWidget(wann, 1)
            kv.addLayout(r)
            self.eingaenge.addWidget(k)

    def _setzen(self, e: dict, **werte):
        with self.a.z.sperre():
            l = self.a.z.eingaenge()
            for x in l:
                if x["id"] == e["id"]:
                    x.update(werte)
            self.a.z.set("eingaenge", l)
        self.eingaenge_geaendert.emit()
        QTimer.singleShot(0, self.auffrischen)

    def eingang_neu(self):
        pfad = QFileDialog.getExistingDirectory(self, "Eingangsordner wählen (Mac, Netzlaufwerk, iCloud- oder OneDrive-Ordner)", str(Path.home()))
        if not pfad:
            return
        name, ok = QInputDialog.getText(self, "Eingangsordner", "Name:", text=Path(pfad).name)
        if not ok or not name.strip():
            return
        ort = ("Netzlaufwerk" if pfad.startswith("/Volumes/") else "iCloud Drive" if "Mobile Documents" in pfad
               else "OneDrive / SharePoint" if "CloudStorage" in pfad else "Auf diesem Mac")
        with self.a.z.sperre():
            l = self.a.z.eingaenge(); l.append(neuer_eingang(name, pfad, ort)); self.a.z.set("eingaenge", l)
        self.eingaenge_geaendert.emit(); self.auffrischen()

    def eingang_weg(self, e):
        if QMessageBox.question(self, "Eingang entfernen", f"„{e['name']}“ nicht mehr beobachten? (Dateien bleiben, wo sie sind.)") != QMessageBox.Yes:
            return
        with self.a.z.sperre():
            self.a.z.set("eingaenge", [x for x in self.a.z.eingaenge() if x["id"] != e["id"]])
        self.eingaenge_geaendert.emit(); self.auffrischen()

    # ---------- Vorschläge ----------
    def _vorschlaege_zeigen(self):
        while self.vs_lay.count():
            it = self.vs_lay.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()       # sofort weg, nicht erst beim Löschen (sonst kurz übereinander)
            elif it.layout():
                while it.layout().count():
                    x = it.layout().takeAt(0).widget()
                    if x:
                        x.hide(); x.deleteLater()
        self.a.vorschlaege_aufraeumen()
        vl = self.a.z.vorschlaege()
        self.reiter.setTabText(0, f"Zu prüfen ({len(vl)})" if vl else "Zu prüfen")
        if self.regel_vorschlag:
            k, kv = karte()
            r = self.regel_vorschlag
            kv.addWidget(QLabel(f"Abgelegt. Daraus eine Regel machen? <b>{ab.regel_text(r)}</b> → <code>{brechbar(r['ziel'])}</code>"))
            z = QHBoxLayout(); ja = QPushButton("Regel anlegen"); primaer(ja); nein = QPushButton("Nein")
            ja.clicked.connect(self._regel_ja); nein.clicked.connect(lambda: (setattr(self, "regel_vorschlag", None), self.auffrischen()))
            z.addWidget(ja); z.addWidget(nein); z.addStretch(); kv.addLayout(z); self.vs_lay.addWidget(k)
        if not vl:
            self.vs_lay.addWidget(leise("Nichts zu prüfen.")); self.vs_lay.addStretch(); return
        z = QHBoxLayout(); alle = QPushButton("Alle sicheren ablegen"); primaer(alle); alle.clicked.connect(self._alle)
        test = any(not e.get("auto") for e in self.a.z.eingaenge())
        z.addWidget(alle); z.addWidget(leise("Testbetrieb: nichts wird ohne deinen Klick verschoben oder kopiert." if test
                                              else "Hier warten nur noch unsichere Treffer auf dich."), 1)
        w = QWidget(); w.setLayout(z); self.vs_lay.addWidget(w)
        basis = pfad_aufloesen(self.a.z.einstellung()["ziel_basis"])
        from .ablage_lesen import unterordner
        from .ablage_dienst import standardordner
        ziele = sorted(set(unterordner(basis)) | set(standardordner({**ab.ART_ORDNER, **(self.a.z.einstellung().get("art_ordner") or {})})))
        for x in vl:
            k, kv = karte()
            if int(x.get("sicher") or 0) < 60:
                k.setStyleSheet(k.styleSheet().replace(farbe("linie"), "#C9A227"))
            kopf = QHBoxLayout(); dn = QLabel(f"<b><code>{brechbar(Path(x['datei']).name)}</code></b>"); dn.setWordWrap(True); kopf.addWidget(dn, 1)
            kopf.addWidget(QLabel(f"sicher {x.get('sicher', 0)} %")); kv.addLayout(kopf)
            d = x.get("doppelt")
            if d:
                dl = QLabel(("⚠ " if d.get("art") == "exakt" else "⚠ ") + d.get("text", "")); dl.setWordWrap(True); dl.setObjectName("doppelt")
                kv.addWidget(dl)
            e = x.get("erkennung") or {}
            erkannt = ("<span style='background:#FFF3B0;color:#222'>? – bitte zuordnen</span>" if not ab.bekannt(e.get("art")) else
                       " · ".join(str(e.get(k)) for k in ("art", "absender", "datum", "nummer", "betrag") if ab.bekannt(e.get(k))))
            kv.addWidget(QLabel(f"<span style='color:{farbe('leise')}'>Erkannt</span><br>{erkannt}"))
            nn = QLabel(f"<span style='color:{farbe('leise')}'>Neuer Name</span><br><code>{brechbar(x['name'])}</code>"); nn.setWordWrap(True); kv.addWidget(nn)
            if self.edit == x["id"]:
                cb = QComboBox(); cb.setEditable(True); cb.addItem(""); cb.addItems(ziele); cb.setCurrentText(x.get("ziel") or "")
                ok = QPushButton("Übernehmen"); ok.clicked.connect(lambda _=False, x=x, cb=cb: self._ablegen(x, cb.currentText().strip()))
                z = QHBoxLayout(); z.addWidget(QLabel("Zielordner")); z.addWidget(cb, 1); z.addWidget(ok); kv.addLayout(z)
            else:
                kv.addWidget(QLabel(f"<span style='color:{farbe('leise')}'>Zielordner</span><br>" + (f"<code>{brechbar(x['ziel'])}</code>" if x.get("ziel")
                                    else "<span style='background:#FFF3B0;color:#222'>? – bitte wählen</span>")))
            kv.addWidget(leise(f"Warum: {x.get('wie', '')}"))
            z = QHBoxLayout()
            if d:
                dl_ = QPushButton("Duplikat löschen"); primaer(dl_); dl_.clicked.connect(lambda _=False, x=x: self._duplikat_loeschen(x))
                z.addWidget(dl_)
            b = QPushButton("Trotzdem ablegen" if d else "Ablegen")
            if not d:
                primaer(b)
            b.setEnabled(bool(x.get("ziel"))); b.clicked.connect(lambda _=False, x=x: self._ablegen(x, None))
            ae = QPushButton("Ziel ändern"); ae.clicked.connect(lambda _=False, x=x: (setattr(self, "edit", x["id"]), self.auffrischen()))
            ue = QPushButton("Liegen lassen" if d else "Überspringen"); ue.clicked.connect(lambda _=False, x=x: (self.a.ueberspringen(x["id"]), self.auffrischen()))
            an = QPushButton("Datei ansehen"); an.clicked.connect(lambda _=False, x=x: self._ansehen(x["datei"]))
            nl = QPushButton("Noch einmal lesen"); nl.clicked.connect(lambda _=False, x=x, kn=nl: self._noch_einmal(x, kn))
            for w_ in ((b, ae, ue, an) if d else (b, nl, ae, ue, an)):
                z.addWidget(w_)
            z.addStretch(); kv.addLayout(z)
            self.vs_lay.addWidget(k)
        self.vs_lay.addStretch()

    def _noch_einmal(self, x, knopf):
        import threading
        knopf.setEnabled(False); knopf.setText("Wird gelesen …")

        def los():
            try:
                self.a.noch_einmal(x["id"])
            except Exception as ex:  # noqa: BLE001
                from .fehlerprotokoll import ausnahme
                ausnahme("Noch einmal lesen", ex); self.a.melden(f"{Path(x['datei']).name}: {ex}")
            self.neu_gelesen.emit()
        threading.Thread(target=los, daemon=True).start()

    def _ansehen(self, p):
        from . import macos
        try:
            macos.oeffnen(p)
        except macos.MacFehler as ex:
            QMessageBox.information(self, "Datei", str(ex))

    def _ablegen(self, x, ziel):
        try:
            _h, regel = self.a.ablegen(x["id"], ziel=ziel if ziel is not None else None, wer=self.wer)
        except KeyError:
            self.auffrischen(); return                     # schon erledigt (z. B. vom Hintergrund)
        except Exception as ex:  # noqa: BLE001 — nie abstürzen, immer verständlich melden
            QMessageBox.warning(self, "Ablegen", str(ex)); self.auffrischen(); return
        self.edit = None
        self.regel_vorschlag = regel
        self.auffrischen()

    def _duplikat_loeschen(self, x):
        if QMessageBox.question(self, "Duplikat löschen", f"„{Path(x['datei']).name}“ in den Papierkorb legen?\n"
                                "Im Verlauf lässt sich das rückgängig machen.") != QMessageBox.Yes:
            return
        try:
            self.a.duplikat_loeschen(x["id"], wer=self.wer)
        except KeyError:
            pass
        except Exception as ex:  # noqa: BLE001
            QMessageBox.warning(self, "Duplikat löschen", str(ex))
        self.auffrischen()

    def _alle(self):
        n = self.a.alle_sicheren(self.wer)
        self.regel_vorschlag = None; self.auffrischen()
        QMessageBox.information(self, "Ablage", f"{n} Dateien abgelegt.")

    def _regel_ja(self):
        self.a.regel_dazu(self.regel_vorschlag); self.regel_vorschlag = None; self.auffrischen()

    # ---------- Verlauf ----------
    def _verlauf_zeigen(self):
        """Kurz je Zeile (Name, Eingang, Ziel) — alles Weitere beim Darüberfahren und per Doppelklick (Peter 20.12.: lange Pfade,
        abgeschnittene Knöpfe)."""
        v = self.a.z.verlauf()[:300]
        self._verlauf_liste = v
        self.verlauf.setRowCount(len(v))
        for i, h in enumerate(v):
            lang = verlauf_detail(h)
            werte = [h["zeit"].replace("T", " ")[:16], f"{h['datei']} · {h.get('ein') or 'Eingang'}", f"{h['ziel']}/{h['name']}",
                     h["wie"]]
            for j, w in enumerate(werte):
                it = QTableWidgetItem(w); it.setToolTip(lang); self.verlauf.setItem(i, j, it)
            self.verlauf.removeCellWidget(i, 4)
            if h.get("zurueck"):
                self.verlauf.setItem(i, 4, QTableWidgetItem("rückgängig gemacht"))
            else:
                k = []
                if h.get("ziel_pfad"):              # zur Kontrolle direkt zur abgelegten Datei (Peter 20.12.)
                    k.append(("Im Finder", lambda p=h["ziel_pfad"]: self._im_finder(p), "Abgelegte Datei im Finder zeigen"))
                k.append(("Rückgängig", lambda h=h: self._zurueck(h), "Datei mit altem Namen zurück in den Eingang"))
                self.verlauf.setCellWidget(i, 4, zeilen_knoepfe(*k))
        self.verlauf.resizeColumnToContents(0); self.verlauf.resizeColumnToContents(1); self.verlauf.resizeColumnToContents(3)
        self.verlauf.setColumnWidth(1, min(self.verlauf.columnWidth(1), 230)); self.verlauf.setColumnWidth(3, min(self.verlauf.columnWidth(3), 180))
        tabelle_spalte_passend(self.verlauf, 4)
        self.verlauf.resizeRowsToContents()

    def _verlauf_detail(self, zeile: int, _spalte: int = 0) -> None:
        v = getattr(self, "_verlauf_liste", [])
        if 0 <= zeile < len(v):
            QMessageBox.information(self, "Abgelegt", verlauf_detail(v[zeile]))

    def _zurueck(self, h):
        try:
            self.a.zurueck(h["id"])
        except Exception as ex:  # noqa: BLE001
            QMessageBox.warning(self, "Rückgängig", f"Ging nicht: {ex}")
        self.auffrischen()

    # ---------- Regeln ----------
    def _regeln_bauen(self):
        v = QVBoxLayout(self.regeln_w)
        k, kv = karte("Regeln"); kv.addWidget(leise("Regeln gehen vor. Die KI entscheidet nur, wo keine Regel passt."))
        self.regeln = QTableWidget(0, 4); self.regeln.setHorizontalHeaderLabels(["Wenn", "Dann ablegen in", "Entstanden", ""])
        self.regeln.verticalHeader().hide(); self.regeln.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.regeln.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch); kv.addWidget(self.regeln)
        b = QPushButton("+ Regel"); b.clicked.connect(self._regel_neu); kv.addWidget(b, 0, Qt.AlignLeft); v.addWidget(k)
        k, kv = karte("Dateiname")
        self.muster = QLineEdit(); self.muster.editingFinished.connect(self._muster); kv.addWidget(self.muster)
        kv.addWidget(leise("Bausteine: {Datum} {Absender} {Art} {Nummer} {Betrag} {Jahr} {Monat}. Beispiel: "
                           "<code>2026-12-10_Bootswerft-Seeblick_Rechnung_R-2026-1234.pdf</code>"))
        z = QHBoxLayout(); z.addWidget(QLabel("Ablageordner (Ziel)")); self.basis = QLineEdit(); self.basis.editingFinished.connect(self._basis)
        w = QPushButton("Ordner wählen …"); w.clicked.connect(self._basis_waehlen); z.addWidget(self.basis, 1); z.addWidget(w); kv.addLayout(z)
        v.addWidget(k)
        k, kv = karte("Arten"); arten = QLabel(" · ".join(ab.ARTEN)); arten.setWordWrap(True); kv.addWidget(arten); kv.addWidget(leise("Diese Arten erkennt die KI.")); v.addWidget(k)
        v.addStretch()

    def _regeln_zeigen(self):
        rl = self.a.z.regeln()
        self.regeln.setRowCount(len(rl))
        for i, r in enumerate(rl):
            self.regeln.setItem(i, 0, QTableWidgetItem(ab.regel_text(r))); self.regeln.setItem(i, 1, QTableWidgetItem(r["ziel"]))
            self.regeln.setItem(i, 2, QTableWidgetItem(r.get("quelle", "")))
            self.regeln.setCellWidget(i, 3, zeilen_knoepfe(("Löschen", lambda r=r: self._regel_weg(r))))
        e = self.a.z.einstellung()
        self.muster.setText(e["muster"]); self.basis.setText(e["ziel_basis"])

    def _regel_neu(self):
        feld, ok = QInputDialog.getItem(self, "Regel", "Wenn …", ["Absender enthält", "Art ist", "Text enthält"], 0, False)
        if not ok:
            return
        wert, ok = QInputDialog.getText(self, "Regel", f"{feld} …")
        if not ok or not wert.strip():
            return
        ziel, ok = QInputDialog.getText(self, "Regel", "Dann ablegen in (Unterordner, Bausteine wie {Jahr} erlaubt):")
        if not ok or not ziel.strip():
            return
        f = {"Absender enthält": ("absender", "enthaelt"), "Art ist": ("art", "ist"), "Text enthält": ("text", "enthaelt")}[feld]
        self.a.regel_dazu(ab.neue_regel(f[0], wert, ziel, f[1])); self.auffrischen()

    def _regel_weg(self, r):
        with self.a.z.sperre():
            self.a.z.set("regeln", [x for x in self.a.z.regeln() if x.get("id") != r.get("id")])
        self.auffrischen()

    def _muster(self):
        self._einst(muster=self.muster.text().strip() or ab.MUSTER)

    def _basis(self):
        self._einst(ziel_basis=self.basis.text().strip())
        try:
            self.a.standardordner_anlegen()           # neuer Ablageordner → gleich alle Oberordner anlegen
        except Exception:  # noqa: BLE001
            pass

    def _basis_waehlen(self):
        p = QFileDialog.getExistingDirectory(self, "Ablageordner", self.basis.text() or str(Path.home()))
        if p:
            self.basis.setText(p); self._basis()

    def _einst(self, **w):
        with self.a.z.sperre():
            e = self.a.z.get("einstellung", {}); e.update(w); self.a.z.set("einstellung", e)

    # ---------- Auffrischen ----------
    def _verlauf_loeschen(self):
        """Verlauf leeren (0.1.7, Peter 19.12.). Die abgelegten Dateien bleiben, wo sie sind; danach gibt es für diese Einträge kein Rückgängig."""
        n = len(self.a.z.verlauf())
        if not n:
            return
        if QMessageBox.question(self, "Verlauf löschen", f"Alle {n} Einträge im Verlauf löschen?\n\nDie abgelegten Dateien bleiben, wo sie sind. "
                                "„Rückgängig“ ist für diese Einträge danach nicht mehr möglich.") != QMessageBox.Yes:
            return
        self.a.verlauf_loeschen(); self.auffrischen()

    def _protokoll_loeschen(self):
        if QMessageBox.question(self, "Protokoll löschen", "Alle Einträge im Protokoll löschen?") != QMessageBox.Yes:
            return
        self.a.z.set("protokoll", []); self.auffrischen()

    def _protokoll_zeigen(self):
        z = self.a.z.get("protokoll", [])[:200]
        self.prot.setRowCount(len(z))
        abgelegt = {h.get("name"): h.get("ziel_pfad") for h in self.a.z.verlauf()[:2000] if h.get("ziel_pfad") and not h.get("zurueck")}
        for i, p in enumerate(z):
            for j, k in enumerate(("zeit", "wer", "text")):
                it = QTableWidgetItem(str(p.get(k, ""))); it.setToolTip(str(p.get("text", ""))); self.prot.setItem(i, j, it)
            self.prot.removeCellWidget(i, 3)
            pfad = protokoll_datei(str(p.get("text", "")), abgelegt)
            if pfad:                                 # „Abgelegt: Name → Ordner“ → direkt zur Datei (Peter 20.12.)
                self.prot.setCellWidget(i, 3, zeilen_knoepfe(("Im Finder", lambda x=pfad: self._im_finder(x), "Abgelegte Datei im Finder zeigen")))
        self.prot.resizeColumnToContents(0); self.prot.resizeColumnToContents(1); tabelle_spalte_passend(self.prot, 3)

    def _im_finder(self, pfad: str) -> None:
        if not Path(pfad).exists():
            QMessageBox.information(self, "Im Finder", f"Die Datei liegt nicht mehr dort:\n{pfad}"); return
        import sys
        if sys.platform == "darwin":
            from . import macos
            macos.im_finder_zeigen(pfad)

    def _kurz_zeigen(self):
        ein = self.a.z.eingaenge(); st = self.a.z.get("eingang_stand", {})
        teile = []
        for e in ein:
            s = st.get(e.get("id") or e.get("name"))
            da = pfad_aufloesen(e["pfad"]).is_dir()
            wann = (s["zeit"][8:10] + "." + s["zeit"][5:7] + ". " + s["zeit"][11:16]) if s else "noch nie"
            teile.append(f"<b>{e['name']}</b> " + ("<span style='color:#B5432F'>nicht erreichbar</span>" if not da else f"durchgesehen {wann}"))
        ar = self.a.z.get("arbeitet", {})
        jetzt = ""
        if ar and time.time() - ar.get("seit", 0) < 600:
            was = f"liest gerade: {ar['datei']}" if ar.get("datei") else f"sieht gerade durch: {ar.get('eingang', '')}"
            jetzt = f"<span style='color:#1F6E5C'><b>⟳ {was}</b></span> · "
        self.kurz.setText(jetzt + (" · ".join(teile) if teile else "Noch kein Eingangsordner – unter Einstellungen → Ablage anlegen."))

    # ---------- Fristen ----------
    def _fristen_zeigen(self):
        f = self.a.fristen()
        offen = [x for x in f if x["tage"] >= 0]
        self.reiter.setTabText(1, f"Fristen ({len(offen)})" if offen else "Fristen")
        self.fr.setRowCount(len(f))
        for i, x in enumerate(f):
            t = x["tage"]
            wann = "heute" if t == 0 else "morgen" if t == 1 else f"in {t} Tagen" if t > 1 else "abgelaufen"
            a = QTableWidgetItem(f"{x['frist'].strftime('%d.%m.%Y')}\n{wann}")
            if 0 <= t <= 7:
                a.setForeground(Qt.red)
            self.fr.setItem(i, 0, a)
            self.fr.setItem(i, 1, QTableWidgetItem(f"{x['art']}\n{x['absender']}"))
            self.fr.setItem(i, 2, QTableWidgetItem(f"{x['name']}\n{x['quelle']}"))
            self.fr.setCellWidget(i, 3, zeilen_knoepfe(("Öffnen", lambda p=x["pfad"]: self._ansehen(p)),
                                                        ("In Kalender", lambda x=x: self._kalender(x), "Termin mit Erinnerung drei Tage vorher")))
        self.fr.resizeColumnToContents(0); self.fr.resizeColumnToContents(1); tabelle_spalte_passend(self.fr, 3)
        self.fr.resizeRowsToContents()

    def _kalender(self, x):
        import tempfile
        p = Path(tempfile.mkdtemp()) / f"Frist {x['frist'].strftime('%Y-%m-%d')}.ics"
        p.write_text(ab.ics(x), encoding="utf-8")
        self._ansehen(str(p))

    # ---------- Mail ablegen ----------
    def _mail_eingang(self) -> dict:
        """Wohin hereingezogene/markierte Mails zählen: der erste Eingang (für den Namen im Verlauf); die Teile verschiebt die App immer."""
        ein = self.a.z.eingaenge()
        e = dict(ein[0]) if ein else {"id": "mail", "name": "Mail", "auto": True}
        return {**e, "kopie": False, "app": True}

    def _im_hintergrund(self, dateien: list[Path], ordner: Path | None = None):
        """Hineingezogenes nacheinander ablegen — EINE Warteschlange, auch wenn mehrere Mails einzeln ankommen (Frage des Chefs 20.12.:
        „gehen auch mehrere Mails auf einmal?“). Vorher bekam jede ankommende Mail ihren eigenen Faden und das Modell las parallel."""
        import queue
        import threading
        if not hasattr(self, "_schlange"):
            self._schlange = queue.Queue()

            def arbeiter():
                while True:
                    d = self._schlange.get()
                    rest = self._schlange.qsize()
                    self.fortschritt.emit(f"⟳ liest {d.name} …" + (f" (noch {rest} danach)" if rest else ""))
                    try:
                        self.fortschritt.emit(ergebnis_text(d.name, self.a.verarbeiten(self._mail_eingang(), d)))
                    except Exception as ex:  # noqa: BLE001
                        self.a.melden(f"{d.name}: {ex}"); self.fortschritt.emit(f"✕ {d.name}: {ex}")
            threading.Thread(target=arbeiter, daemon=True).start()
        for d in dateien:
            self._schlange.put(d)

    def dragEnterEvent(self, e):
        e.acceptProposedAction()

    def dropEvent(self, e):
        self.hineinziehen(e.mimeData())

    def hineinziehen(self, mime) -> int:
        """Hineingezogen (Seitenleiste „Mail oder Datei hierher ziehen“ oder irgendwo ins Fenster, 0.1.9): Dateien aus dem Finder (auch
        .eml/.msg) als Kopie, Mails direkt aus Apple Mail oder Outlook über das File-Promise von macOS (macos.versprochene_dateien —
        derselbe Weg wie beim Ziehen in den Finder). Alles landet im Zwischenordner und wird wie jedes Dokument abgelegt. → Anzahl."""
        import shutil as _sh
        import sys
        ordner = self.a.z.o / "mailimport" / (time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)); ordner.mkdir(parents=True, exist_ok=True)
        dateien = []
        for u in (mime.urls() if mime.hasUrls() else []):
            if u.isLocalFile():
                p = Path(u.toLocalFile())
                # ein ganzer Ordner aus dem Finder (z. B. gesicherte Mails): alles darin, auch in Unterordnern (Frage des Chefs 20.12.)
                kandidaten = sorted(x for x in p.rglob("*") if x.is_file() and not x.name.startswith(".")) if p.is_dir() else [p]
                for q in kandidaten:
                    if q.is_file() and q.suffix.lower() in ab.DATEITYPEN and len(dateien) < 500:
                        ziel = mailablage_frei(ordner / q.name); _sh.copy2(q, ziel); dateien.append(ziel)   # Kopie — das Original bleibt
        versprochen = 0
        if not dateien and sys.platform == "darwin":
            from . import macos
            try:
                versprochen = macos.versprochene_dateien(ordner, lambda p, f: self._versprochen.emit(str(p or ""), f))
            except Exception as ex:  # noqa: BLE001
                QMessageBox.warning(self, "Ablegen", f"Die Mail ließ sich nicht übernehmen: {ex}"); return 0
        if dateien:
            self.a.melden(f"{len(dateien)} Datei(en) hineingezogen – werden abgelegt")
            self.fortschritt.emit(f"⟳ {len(dateien)} Datei(en) übernommen")
            self._im_hintergrund(dateien)
        elif versprochen:
            namen = ", ".join(getattr(macos.versprochene_dateien, "namen", []) or []) or f"{versprochen} Element(e)"
            self.a.melden(f"Hineingezogen: {namen} – wird geholt und abgelegt")
            self.fortschritt.emit(f"⟳ wird geholt: {namen} …")
        else:
            QMessageBox.information(self, "Ablegen", "Damit kann die App nichts anfangen. Mails aus Apple Mail oder Outlook und Dateien aus "
                                    "dem Finder lassen sich hierher ziehen.")
        return len(dateien) + versprochen

    def _versprochen_da(self, pfad: str, fehler: str) -> None:
        if not pfad:
            self.a.melden(f"Mail kam nicht an: {fehler or 'unbekannt'}"); self.fortschritt.emit(f"✕ Mail kam nicht an: {fehler or 'unbekannt'}"); return
        p = Path(pfad)
        if p.suffix.lower() not in ab.DATEITYPEN:
            self.a.melden(f"{p.name}: diese Art Datei kann die App nicht ablegen"); return
        self._im_hintergrund([p])

    def auffrischen(self):
        self._fristen_zeigen(); self._kurz_zeigen(); self._eingaenge_zeigen(); self._vorschlaege_zeigen(); self._verlauf_zeigen(); self._regeln_zeigen(); self._protokoll_zeigen()
        self._stand = self._kennung()

    def _kennung(self):
        try:
            o = self.a.z.o
            return tuple((o / f"{n}.json").stat().st_mtime if (o / f"{n}.json").exists() else 0 for n in ("vorschlaege", "verlauf", "protokoll", "eingang_stand", "arbeitet"))
        except OSError:
            return None

    def auffrischen_wenn_geaendert(self):
        if self._kennung() != self._stand and self.edit is None:
            self.auffrischen()

    def showEvent(self, e):
        self.auffrischen(); self.uhr.start(1000); super().showEvent(e)

    def hideEvent(self, e):
        self.uhr.stop(); super().hideEvent(e)
