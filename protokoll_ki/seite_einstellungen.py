"""Einstellungen mit den Reitern Allgemein · Protokolle · Chat & Stimme · Browser-Zugang (· Ablage aus app.py) (Klick-Dummy „Protokoll KI“)."""
import html
import shutil
import time
from pathlib import Path

from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtWidgets import (QDoubleSpinBox, QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                               QRadioButton, QScrollArea, QSpinBox, QTabWidget, QTableWidget, QTableWidgetItem, QToolButton,
                               QVBoxLayout, QWidget)

from .ui_gemeinsam import brechbar
from . import ausgabe, autostart, heimnetz, netzwache
from .aussehen import farbe, primaer, ton
from .einstellungen import ORDNER, modelle_verfuegbar
from .bausteine import QrBild, Schalter, Spalten
from .seite_protokolle import karte, leise


def schalter_zeile(text: str, hinweis: str, an: bool, beim) -> tuple[QWidget, Schalter, QLabel]:
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
    s = Schalter(text); s.setChecked(an); s.toggled.connect(beim)
    t = QLabel(f"<b>{text}</b>"); hl = leise(hinweis)
    v = QVBoxLayout(); v.addWidget(t); v.addWidget(hl)
    h.addWidget(s, 0, Qt.AlignTop); h.addLayout(v, 1)
    return w, s, hl


def rollen(inhalt: QWidget) -> QScrollArea:
    r = QScrollArea(); r.setWidget(inhalt); r.setWidgetResizable(True); r.setFrameShape(QScrollArea.NoFrame)
    r.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)          # 0.1.14: nichts ragt über den rechten Rand, die Seite bricht um
    return r


class MmFeld(QDoubleSpinBox):
    """Zahlenfeld, das beim Blättern der Seite nicht aus Versehen verstellt wird (Mausrad nur mit Eingabe im Feld)."""
    def __init__(self):
        super().__init__(); self.setFocusPolicy(Qt.StrongFocus); self.setFixedWidth(104)
        self.setLocale(QLocale(QLocale.German, QLocale.Germany))

    def wheelEvent(self, e):
        super().wheelEvent(e) if self.hasFocus() else e.ignore()


class EinstellungenSeite(QWidget):
    aussehen_gewaehlt = Signal(str)
    sprache_gewaehlt = Signal(str)
    zugang_geaendert = Signal()
    dienst_geaendert = Signal(bool)
    modell_geaendert = Signal()
    angaben_geaendert = Signal()            # „Meine Angaben“ geändert → Begrüßung + Ich-Eintrag der Namensliste nachziehen
    _update_stand = Signal(str, str)          # (Zustand, Text) aus dem Faden der Update-Suche

    def __init__(self, cfg: dict, speichern, zugang, modellliste, chat_einstellungen_neu=lambda: None):
        super().__init__()
        self.cfg, self.speichern, self.zugang = cfg, speichern, zugang
        self.modellliste = modellliste
        self.chat_neu = chat_einstellungen_neu
        v = QVBoxLayout(self)
        self.reiter = QTabWidget(); v.addWidget(self.reiter)
        # „Allgemein“ zuerst (Peter 20.12.: seit die Aktualisierung geht, ist das der meistgebrauchte Reiter)
        allgemein = rollen(self._allgemein())
        self.reiter.addTab(rollen(self._protokolle()), "Protokolle")
        self.reiter.addTab(rollen(self._chat()), "Chat && Stimme")
        self.reiter.addTab(rollen(self._browser()), "Browser-Zugang")
        self.reiter.insertTab(0, allgemein, "Allgemein"); self.reiter.setCurrentIndex(0)

    def _setzen(self, **werte):
        self.cfg.update(werte); self.speichern(self.cfg)

    def _unter(self, schluessel, **werte):
        d = dict(self.cfg.get(schluessel) or {}); d.update(werte); self._setzen(**{schluessel: d})

    # ---------- Protokolle ----------
    def _protokolle(self) -> QWidget:
        w = QWidget(); v = QVBoxLayout(w)
        b = {**ausgabe.VORGABE_BRIEF, **(self.cfg.get("brief") or {})}
        k, kv = karte("Briefpapier")
        kv.addWidget(leise("Firma, Absenderzeile, Telefon, E-Mail und dein Name (Stempel, Gruß) kommen aus Einstellungen → Allgemein → "
                           "Meine Angaben."))
        kv.addSpacing(4)
        # 0.1.14 (Rückmeldung 22.12.): Spalten Logo | Farbe | Vorschau, bei schmalem Fenster untereinander; nichts ragt über den Rand
        reihe = Spalten(28)
        links = QWidget(); lv = QVBoxLayout(links); lv.setContentsMargins(0, 0, 0, 0); lv.setSpacing(8)
        oben = Spalten(28)
        logo = QWidget(); lo = QVBoxLayout(logo); lo.setContentsMargins(0, 0, 0, 0); lo.setSpacing(8)
        lo.addWidget(leise("Logo (PNG oder JPG – steht oben rechts)"))
        feld = QFrame(); feld.setObjectName("logofeld"); feld.setFixedHeight(64)
        fl = QHBoxLayout(feld); fl.setContentsMargins(12, 4, 12, 4)
        self.logo_vorschau = QLabel(); self.logo_vorschau.setAlignment(Qt.AlignVCenter | Qt.AlignLeft); fl.addWidget(self.logo_vorschau, 1)
        lo.addWidget(feld)
        z = QHBoxLayout(); z.setSpacing(8); lw = QPushButton("Logo wählen …"); lw.clicked.connect(self._logo); weg = QPushButton("Entfernen")
        weg.clicked.connect(lambda: (self._unter("brief", logo=""), self._logo_zeigen())); z.addWidget(lw); z.addWidget(weg); z.addStretch(); lo.addLayout(z)
        self.logo_text = QLineEdit(b.get("logo_text", "")); self.logo_text.setPlaceholderText("Text statt Logo, z. B. ein Kürzel")
        self.logo_text.editingFinished.connect(lambda: (self._unter("brief", logo_text=self.logo_text.text().strip()), self._logo_zeigen()))
        lo.addWidget(self.logo_text)
        oben.dazu(logo, 1)
        farben = QWidget(); fv = QVBoxLayout(farben); fv.setContentsMargins(0, 0, 0, 0); fv.setSpacing(8)
        fv.addWidget(leise("Farbe der Tabellenköpfe"))
        fz = QHBoxLayout(); fz.setSpacing(10); self.farb_knoepfe = {}
        for c in ausgabe.FARBEN:
            kn = QToolButton(); kn.setFixedSize(28, 28); kn.setCheckable(True); kn.setToolTip(f"Farbe {c}"); kn.setCursor(Qt.PointingHandCursor)
            kn.setProperty("farbpunkt", True); kn.setStyleSheet(f"QToolButton {{ background:{c}; }}")
            kn.clicked.connect(lambda _=False, c=c: self._farbe(c)); fz.addWidget(kn); self.farb_knoepfe[c] = kn
        fz.addStretch(); fv.addLayout(fz)
        oben.dazu(farben, 0)
        lv.addWidget(oben); lv.addSpacing(4)
        lv.addWidget(leise("Fußzeile (jede Zeile eine Zeile im Dokument)"))
        self.fuss = QPlainTextEdit(b.get("fuss", "")); self.fuss.setFixedHeight(76)
        self.fuss.textChanged.connect(lambda: (self._unter("brief", fuss=self.fuss.toPlainText()), self.papier_vorschau.neu()))
        lv.addWidget(self.fuss)
        lv.addWidget(leise("Telefon und E-Mail im Brief stehen"))
        self.infos_seite = QComboBox(); self.infos_seite.addItem("rechts neben der Anschrift (DIN 5008)", "rechts")
        self.infos_seite.addItem("links unter der Anschrift", "links")
        self.infos_seite.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); self.infos_seite.setMinimumContentsLength(18)
        self.infos_seite.setCurrentIndex(1 if b.get("infos_seite") == "links" else 0)
        self.infos_seite.activated.connect(lambda _i: (self._unter("brief", infos_seite=self.infos_seite.currentData()), self.papier_vorschau.neu()))
        lv.addWidget(self.infos_seite)
        # Feineinstellung in mm (22.12.): Abstände selbst anpassen, die Vorschau daneben zieht sofort mit
        from .brief import MASSE
        lv.addWidget(leise("Abstände im Brief (Millimeter)"))
        self.masse = {}
        for key, text in (("links", "Linker Rand"), ("anschrift_tiefer", "Anschrift tiefer (+) oder höher (−)"), ("unterschrift", "Platz zwischen Gruß und Name")):
            vor, von, bis = MASSE[key]
            z = QHBoxLayout(); z.setSpacing(8); f = MmFeld(); f.setRange(von, bis); f.setSingleStep(0.5); f.setDecimals(1); f.setSuffix(" mm")
            try:
                f.setValue(float(b.get(key, vor)))
            except (TypeError, ValueError):
                f.setValue(vor)
            f.valueChanged.connect(lambda w, key=key: (self._unter("brief", **{key: round(w, 1)}), self.papier_vorschau.neu()))
            t = QLabel(text); t.setWordWrap(True); z.addWidget(t, 1); z.addWidget(f); lv.addLayout(z); self.masse[key] = f
        zur = QPushButton("Abstände zurücksetzen"); zur.clicked.connect(lambda: [self.masse[k].setValue(MASSE[k][0]) for k in self.masse])
        z = QHBoxLayout(); z.addWidget(zur); z.addStretch(); lv.addLayout(z); lv.addStretch()
        reihe.dazu(links, 1)
        # Vorschau: kleines, scharfes Bild der ersten Seite; Klick öffnet sie groß (0.1.14)
        from .briefvorschau import BEISPIEL, BriefVorschau
        from .werkbank import brief_aus

        def _vorschau_holen():
            from .meine_angaben import angaben, anzeigename
            return BEISPIEL, brief_aus(self.cfg), anzeigename(angaben(self.cfg))
        rechts = QWidget(); rv = QVBoxLayout(rechts); rv.setContentsMargins(0, 0, 0, 0); rv.setSpacing(8)
        rv.addWidget(leise("Vorschau"))
        self.papier_vorschau = BriefVorschau(_vorschau_holen, 180); rv.addWidget(self.papier_vorschau); rv.addStretch()
        reihe.dazu(rechts, 0)
        kv.addWidget(reihe)
        v.addWidget(k)
        from .werkbank import speicher_aus
        s = speicher_aus(self.cfg)
        k, kv = karte("Speichern")
        o = QHBoxLayout(); self.ort_knoepfe = {}
        for key, (name, pfad) in ausgabe.ORTE.items():
            r = QRadioButton(f"{name}"); r.setToolTip(pfad); r.setChecked(s["ort"] == key)
            r.toggled.connect(lambda an, key=key: an and self._ort(key)); o.addWidget(r); self.ort_knoepfe[key] = r
        o.addStretch(); kv.addLayout(o)
        z = QHBoxLayout(); self.pfad = QLineEdit(s["pfad"]); self.pfad.editingFinished.connect(lambda: self.pfad.isModified() and (self.pfad.setModified(False), self._unter("speichern", pfad=self.pfad.text().strip())))
        wa = QPushButton("Ordner wählen …"); wa.clicked.connect(self._ordner); self.ordner_waehlen = wa
        self.pfad.setEnabled(s["ort"] != "ablage"); wa.setEnabled(s["ort"] != "ablage"); z.addWidget(QLabel("Ordner")); z.addWidget(self.pfad, 1); z.addWidget(wa)
        kv.addLayout(z)
        z = QHBoxLayout(); self.f_pdf = QCheckBox("PDF"); self.f_pdf.setChecked(s["pdf"]); self.f_docx = QCheckBox("Word (.docx)"); self.f_docx.setChecked(s["docx"])
        self.f_pdf.toggled.connect(lambda an: self._unter("speichern", pdf=an)); self.f_docx.toggled.connect(lambda an: self._unter("speichern", docx=an))
        z.addWidget(self.f_pdf); z.addWidget(self.f_docx); z.addStretch(); kv.addLayout(z)
        kv.addWidget(leise("Hier liegen die Protokolle, die die App schreibt. Briefe kommen in die Ablage unter „Briefe“ (bei Netzlaufwerk "
                           "oder Cloud in „Briefe“ neben diesen Ordner)."))
        kv.addWidget(leise("Cloud: Die App schreibt in den Ordner, den iCloud/OneDrive auf dem Mac einbindet – der Abgleich läuft über deren App. "
                           "Netzlaufwerk: im Finder verbinden (liegt dann unter /Volumes/…)."))
        v.addWidget(k)
        k, kv = karte("Versenden")
        z = QHBoxLayout(); z.addWidget(QLabel("E-Mail öffnen in")); self.mailprog = QComboBox()
        for key, n in (("auto", "Automatisch (Outlook, wenn installiert, sonst Apple Mail)"), ("mail", "Apple Mail"), ("outlook", "Microsoft Outlook")):
            self.mailprog.addItem(n, key)
        self.mailprog.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); self.mailprog.setMinimumContentsLength(18)
        self.mailprog.setCurrentIndex(max(0, self.mailprog.findData(self.cfg.get("mail_programm", "auto"))))
        self.mailprog.activated.connect(lambda _i: self._setzen(mail_programm=self.mailprog.currentData()))
        z.addWidget(self.mailprog, 1); kv.addLayout(z)
        kv.addWidget(leise("Die App sendet nie selbst: sie öffnet die fertige Mail bzw. WhatsApp — „Senden“ drückst du."))
        v.addWidget(k)
        v.addStretch()
        self._logo_zeigen(); self._farbe_zeigen()
        return w

    def _logo(self):
        p, _ = QFileDialog.getOpenFileName(self, "Logo", str(Path.home()), "Bilder (*.png *.jpg *.jpeg)")
        if not p:
            return
        ziel = ORDNER / "briefpapier"; ziel.mkdir(parents=True, exist_ok=True)
        d = ziel / f"logo{Path(p).suffix.lower()}"
        shutil.copy2(p, d); self._unter("brief", logo=str(d)); self._logo_zeigen()

    def _logo_zeigen(self):
        from PySide6.QtGui import QPixmap
        b = self.cfg.get("brief") or {}
        if b.get("logo") and Path(b["logo"]).is_file():
            d = self.logo_vorschau.devicePixelRatioF() or 1.0
            pm = QPixmap(b["logo"]).scaledToHeight(int(48 * d), Qt.SmoothTransformation); pm.setDevicePixelRatio(d)
            self.logo_vorschau.setPixmap(pm)
        elif b.get("logo_text"):
            # Das Feld ist weiß wie das Papier — Farben deshalb fest (wie im gedruckten Brief), nicht nach Hell/Dunkel
            self.logo_vorschau.setText(f"<b style='font-size:22px;color:{b.get('farbe') or ausgabe.FARBEN[0]}'>{html.escape(b['logo_text'])}</b>"
                                       f"&nbsp;&nbsp;<span style='color:#57625A;font-size:12px'>Text statt Logo</span>")
        else:
            self.logo_vorschau.setText("<span style='color:#57625A'>Noch kein Logo – oben rechts bleibt frei</span>")
        if hasattr(self, "papier_vorschau"):
            self.papier_vorschau.neu()

    def _farbe(self, c):
        self._unter("brief", farbe=c); self._farbe_zeigen(); self._logo_zeigen()

    def _farbe_zeigen(self):
        c = (self.cfg.get("brief") or {}).get("farbe") or ausgabe.FARBEN[0]
        for k, b in self.farb_knoepfe.items():
            b.setChecked(k == c)

    def _ort(self, key):
        pfad = ausgabe.ORTE[key][1]
        self._unter("speichern", ort=key, pfad=pfad)
        if key == "ablage":
            from .werkbank import speicher_aus
            pfad = speicher_aus(self.cfg)["pfad"]
        self.pfad.setText(pfad); self.pfad.setEnabled(key != "ablage"); self.ordner_waehlen.setEnabled(key != "ablage")

    def _ordner(self):
        from .ablage_dienst import pfad_aufloesen
        p = QFileDialog.getExistingDirectory(self, "Speicherort", str(pfad_aufloesen(self.pfad.text())))
        if p:
            self.pfad.setText(p); self._unter("speichern", pfad=p)

    # ---------- Chat & Stimme ----------
    def _chat(self) -> QWidget:
        w = QWidget(); v = QVBoxLayout(w)
        k, kv = karte("Antworten")
        z = QHBoxLayout(); z.addWidget(QLabel("Antwortmodell")); self.modell = QComboBox(); z.addWidget(self.modell, 1); kv.addLayout(z)
        self.modell.activated.connect(self._modell)
        kv.addWidget(leise("Zur Auswahl steht nur, was unter Allgemein → Modelle auf diesem Mac liegt."))
        v.addWidget(k)
        k, kv = karte("Mikrofon")
        zz, self.mikro_sch, _ = schalter_zeile("Diktieren im Chat", "Zwei Knöpfe im Chat: 🎤 schnell (Diktat von macOS) und 🎤≋ genau (Whisper auf diesem Mac). Für Teams-Ton zusätzlich einmal die "
                                              "Freigabe „Bildschirm- und Systemaudioaufnahme“.", self.cfg.get("chat_mikro", True) is not False,
                                              lambda an: (self._setzen(chat_mikro=an), self.chat_neu()))
        kv.addWidget(zz)
        b = QPushButton("Freigabe „Bildschirm- und Systemaudioaufnahme“ öffnen …"); b.clicked.connect(self._freigabe_ton); kv.addWidget(b, 0, Qt.AlignLeft)
        v.addWidget(k)
        k, kv = karte("Vorlesen")
        kv.addWidget(QLabel("Stimme: feste Männerstimme (Qwen3-TTS)"))
        # 0.1.9 (Peter 19.12.: „ich sehe gar nichts von einer aufgenommenen Stimme“): sichtbar machen, woher die Stimme kommt
        from . import sprecher_qwen
        da = sprecher_qwen.mitgeliefert() is not None
        # 0.1.14 (Durchsicht 22.12.): für Kolleginnen ohne Vorwissen — kein „Mac mini“, „KAI-Videos“ oder „Stimmentwurf“ mehr
        kv.addWidget(leise("Stimmprobe: " + ("liegt der App bei ✓ – die Stimme klingt deshalb immer gleich." if da else
                                              "fehlt in dieser Fassung – dann wird die Stimme beim ersten Vorlesen erzeugt (dauert etwas).")))
        zz, self.stimme_sch, _ = schalter_zeile("Stimme geladen halten", "An: die Stimme bleibt geladen, der erste Satz kommt sofort. Aus: sie lädt beim "
                                                "ersten Vorlesen (dauert etwas) und gibt den Speicher 15 Minuten danach frei.", self.cfg.get("vorlesen_vorladen") is True,
                                                lambda an: self._setzen(vorlesen_vorladen=an))
        kv.addWidget(zz)
        zz, _s, _ = schalter_zeile("„Vorlesen“ unter jeder Antwort zeigen", "", self.cfg.get("chat_vorlesen", True) is not False,
                                   lambda an: (self._setzen(chat_vorlesen=an), self.chat_neu()))
        kv.addWidget(zz)
        v.addWidget(k); v.addStretch()
        self.modelle_fuellen()
        return w

    def modelle_fuellen(self):
        from . import modelle
        from .einstellungen import VORGABE_MODELL
        self.modell.clear()
        for key, m in modelle_verfuegbar().items():
            if modelle.auf_dem_mac(f"llm:{key}"):
                self.modell.addItem(m["name"], key)
        if not self.modell.count():
            self.modell.addItem("Noch kein Modell geladen — unter Allgemein → Modelle laden", "")
        i = self.modell.findData(self.cfg.get("modell") or VORGABE_MODELL)
        self.modell.setCurrentIndex(max(0, i))

    def _modell(self, _i):
        if self.modell.currentData():
            self._setzen(modell=self.modell.currentData()); self.modell_geaendert.emit()

    def _freigabe_ton(self):
        from . import macos
        try:
            macos.bildschirmton_freigabe_oeffnen()
        except macos.MacFehler as ex:
            QMessageBox.information(self, "Freigabe", str(ex))

    # ---------- Browser-Zugang ----------
    def _browser(self) -> QWidget:
        w = QWidget(); v = QVBoxLayout(w)
        e = heimnetz.einstellung(self.cfg)
        k, kv = karte("Zugriff über den Browser")
        self.web = QCheckBox("Kollegen im Firmennetz dürfen die App im Browser nutzen"); self.web.setChecked(e["an"])
        self.web.toggled.connect(lambda an: (self._unter("heimnetz", an=an), self.zugang_geaendert.emit(), self.browser_zeichnen()))
        kv.addWidget(self.web)
        self.adresse = QLabel(""); self.adresse.setWordWrap(True); self.adresse.setTextInteractionFlags(Qt.TextSelectableByMouse); kv.addWidget(self.adresse)
        self.anm_zeile, self.anm, _ = schalter_zeile("Anmeldung mit Benutzer und Kennwort", "", e["anmeldung"] != "ohne", self._anmeldung)
        kv.addWidget(self.anm_zeile)
        self.anm_hinweis = QLabel(""); self.anm_hinweis.setWordWrap(True); kv.addWidget(self.anm_hinweis)
        self.nutzer = QTableWidget(0, 4); self.nutzer.setHorizontalHeaderLabels(["Name", "Benutzer", "Zuletzt", ""])
        self.nutzer.verticalHeader().hide(); self.nutzer.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.nutzer.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch); self.nutzer.setMaximumHeight(200)
        kv.addWidget(self.nutzer)
        z = QHBoxLayout(); self.u_neu = QPushButton("+ Benutzer"); self.u_neu.clicked.connect(self._benutzer_neu); z.addWidget(self.u_neu); z.addStretch()
        kv.addLayout(z)
        kv.addWidget(leise("Läuft nur, solange dieser Mac an ist und im Firmennetz hängt."))
        self.fehler = QLabel(""); ton(self.fehler, "rot"); self.fehler.setWordWrap(True); kv.addWidget(self.fehler)
        v.addWidget(k)
        self.sicher_karte, kv = karte("Adresse und Sicherheit")
        z = QHBoxLayout(); z.addWidget(QLabel("Port")); self.port = QSpinBox(); self.port.setRange(1024, 65535); self.port.setValue(e["port"])
        self.port.editingFinished.connect(lambda: (self._unter("heimnetz", port=self.port.value()), self.zugang_geaendert.emit(), self.browser_zeichnen()))
        z.addWidget(self.port); z.addSpacing(20); self.zert = QLabel(""); z.addWidget(self.zert, 1); kv.addLayout(z)
        z = QHBoxLayout(); zw = QPushButton("Zertifikat für Windows-PCs speichern …"); zw.clicked.connect(self._zert_windows)
        self.qr_knopf = QPushButton("QR-Profil fürs iPhone"); self.qr_knopf.setCheckable(True); self.qr_knopf.toggled.connect(lambda _: self.browser_zeichnen())
        z.addWidget(zw); z.addWidget(self.qr_knopf); z.addStretch(); kv.addLayout(z)
        self.qr = QrBild(); self.qr.setFixedSize(200, 200); kv.addWidget(self.qr)
        self.qr_hinweis = leise("Mit der iPhone-Kamera scannen → Profil installieren → in Einstellungen → Allgemein → Info → Zertifikatsvertrauen "
                                "einschalten. Danach öffnet Safari die Adresse ohne Warnung, und Mikrofon und Kamera gehen.")
        kv.addWidget(self.qr_hinweis)
        v.addWidget(self.sicher_karte); v.addStretch()
        return w

    def _anmeldung(self, an: bool):
        self._unter("heimnetz", anmeldung="benutzer" if an else "ohne")
        self.zugang.sitzungen.beenden_fuer(None)
        self.zugang_geaendert.emit(); self.browser_zeichnen()

    def browser_zeichnen(self):
        e = heimnetz.einstellung(self.cfg)
        an = e["an"]
        for x in (self.anm_zeile, self.anm_hinweis, self.nutzer, self.u_neu, self.sicher_karte, self.adresse):
            x.setVisible(an)
        if not an:
            self.fehler.setText(""); return
        st = self.zugang.stand()
        self.fehler.setText(st.get("fehler") or "")
        adr = self.zugang.adressen()
        self.adresse.setText("Adresse: " + " oder ".join(f"<code>{brechbar(a)}</code>" for a in adr) +
                             (" · HTTPS mit eigenem Zertifikat (einmal auf dem PC einspielen) – nötig für Mikrofon und Kamera." if e["https"] else ""))
        ohne = e["anmeldung"] == "ohne"
        self.anm_hinweis.setText(
            "<div style='background:#FFF3B0;color:#222;padding:6px'><b>Ohne Anmeldung:</b> Wer im Firmennetz die Adresse kennt, kommt direkt "
            "hinein – ohne Benutzername und Kennwort. Alle sehen dann alle Protokolle und Gespräche, die über den Browser entstanden sind. "
            "Gedacht für einen festen Kreis, z. B. einen Raum-PC.</div>" if ohne else
            "Jeder meldet sich an und sieht nur seine eigenen Protokolle und Gespräche.")
        self.nutzer.setVisible(not ohne); self.u_neu.setVisible(not ohne)
        l = self.zugang.zugaenge.liste(); self.nutzer.setRowCount(len(l))
        for i, b in enumerate(l):
            self.nutzer.setItem(i, 0, QTableWidgetItem(b["name"])); self.nutzer.setItem(i, 1, QTableWidgetItem(b["kennung"]))
            self.nutzer.setItem(i, 2, QTableWidgetItem(heimnetz.zeit_text(b.get("zuletzt"))))
            z = QWidget(); h = QHBoxLayout(z); h.setContentsMargins(0, 0, 0, 0)
            kw = QPushButton("Kennwort"); kw.clicked.connect(lambda _=False, b=b: self._kennwort(b))
            weg = QPushButton("Entfernen"); weg.clicked.connect(lambda _=False, b=b: self._benutzer_weg(b))
            h.addWidget(kw); h.addWidget(weg); self.nutzer.setCellWidget(i, 3, z)
        try:
            z = heimnetz.zertifikate([self.zugang.rechner], heimnetz.lan_ips()) if e["https"] else None
            if z:
                import subprocess
                bis = subprocess.run(["openssl", "x509", "-enddate", "-noout", "-in", str(z["cert"])], capture_output=True, text=True,
                                     timeout=10).stdout.strip().replace("notAfter=", "")
                self.zert.setText(f"Zertifikat: eigenes Zertifikat dieses Macs · gültig bis {bis}")
        except Exception as ex:  # noqa: BLE001
            self.zert.setText(f"Zertifikat: {ex}")
        zeigen = self.qr_knopf.isChecked()
        self.qr.setVisible(zeigen); self.qr_hinweis.setVisible(zeigen)
        self.qr_knopf.setText("QR-Code ausblenden" if zeigen else "QR-Profil fürs iPhone")
        if zeigen:
            self.qr.setzen(self.zugang.einrichten_adresse())

    def _benutzer_neu(self):
        d = QDialog(self); d.setWindowTitle("Benutzer"); f = QFormLayout(d)
        n, k, p = QLineEdit(), QLineEdit(), QLineEdit(); p.setEchoMode(QLineEdit.Password)
        f.addRow("Name", n); f.addRow("Benutzer", k); f.addRow("Kennwort (mind. 6 Zeichen)", p)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
        if d.exec() != QDialog.Accepted:
            return
        try:
            self.zugang.zugaenge.anlegen(n.text(), k.text(), p.text())
        except heimnetz.HeimnetzFehler as ex:
            QMessageBox.warning(self, "Benutzer", str(ex)); return
        self.browser_zeichnen()

    def _kennwort(self, b):
        from PySide6.QtWidgets import QInputDialog
        pw, ok = QInputDialog.getText(self, "Kennwort", f"Neues Kennwort für {b['name']}:", QLineEdit.Password)
        if not ok:
            return
        try:
            self.zugang.zugaenge.kennwort_setzen(b["id"], pw); self.zugang.sitzungen.beenden_fuer(b["id"])
        except heimnetz.HeimnetzFehler as ex:
            QMessageBox.warning(self, "Kennwort", str(ex))

    def _benutzer_weg(self, b):
        if QMessageBox.question(self, "Benutzer", f"„{b['name']}“ entfernen? Seine Protokolle bleiben auf dem Mac.") == QMessageBox.Yes:
            self.zugang.zugaenge.entfernen(b["id"]); self.zugang.sitzungen.beenden_fuer(b["id"]); self.browser_zeichnen()

    def _zert_windows(self):
        try:
            z = heimnetz.zertifikate([self.zugang.rechner], heimnetz.lan_ips())
        except Exception as ex:  # noqa: BLE001
            QMessageBox.warning(self, "Zertifikat", str(ex)); return
        p, _ = QFileDialog.getSaveFileName(self, "Zertifikat speichern", str(Path.home() / "Protokoll-KI-Zertifikat.cer"), "Zertifikat (*.cer)")
        if p:
            Path(p).write_bytes(Path(z["ca_der"]).read_bytes())
            QMessageBox.information(self, "Zertifikat", "Gespeichert. Am Windows-PC doppelklicken → „Zertifikat installieren“ → "
                                    "„Vertrauenswürdige Stammzertifizierungsstellen“.")

    # ---------- Allgemein ----------
    # ---------- Version / Update ----------
    def _update_suchen(self):
        import threading
        from . import aktualisieren as akt
        self.upd_knopf.setEnabled(False); self.upd_text.setText("Suche nach einer neuen Fassung …")

        def los():
            try:
                info = akt.neueste()
            except Exception as ex:  # noqa: BLE001
                self._update_stand.emit("fehler", f"Suche ging nicht: {ex}"); return
            if not akt.neuer(info["version"]):
                self._update_stand.emit("aktuell", f"Diese Fassung ist aktuell ({info['version'] or '–'})."); return
            self._update_info = info
            self._update_stand.emit("da", info["version"])
        threading.Thread(target=los, daemon=True).start()

    def _update_zeigen(self, stand: str, text: str):
        if stand == "da":
            self.upd_knopf.setEnabled(True)
            if QMessageBox.question(self, "Neue Version", f"Protokoll KI {text} ist da.\n\nJetzt aktualisieren? Die App startet danach neu.") \
                    == QMessageBox.Yes:
                self._update_einspielen()
            else:
                self.upd_text.setText(f"{text} ist da — „Nach neuer Version suchen“ erneut drücken, um zu aktualisieren.")
            return
        if stand == "fortschritt":
            self.upd_text.setText(text); return
        if stand == "fertig":
            from PySide6.QtWidgets import QApplication
            self.upd_text.setText("Fertig — die App startet neu …")
            QApplication.instance().quit(); return
        if stand == "hand":
            self.upd_knopf.setEnabled(True); self.upd_text.setText(text)
            QMessageBox.information(self, "Neue Version", text); return
        self.upd_knopf.setEnabled(True); self.upd_text.setText(text)

    def _update_einspielen(self):
        import threading
        from . import aktualisieren as akt, macos
        info = self._update_info
        self.upd_knopf.setEnabled(False)

        def los():
            try:
                neu = akt.laden(info, lambda pz: self._update_stand.emit("fortschritt", f"Lade {info['version']} … {pz} %"))
            except Exception as ex:  # noqa: BLE001
                self._update_stand.emit("fehler", f"Laden ging nicht: {ex}"); return
            try:
                ziel = akt.ersetzen(neu, autostart.app_pfad())
            except Exception as ex:  # noqa: BLE001
                try:
                    macos.im_finder_zeigen(str(neu))
                except Exception:  # noqa: BLE001
                    pass
                self._update_stand.emit("hand", f"{ex}\n\nDie neue App ist im Finder markiert."); return
            if autostart.dienst_an():                       # der Hintergrund läuft noch mit der alten App → neu starten
                try:
                    autostart.dienst_setzen(False); autostart.dienst_setzen(True)
                except Exception:  # noqa: BLE001
                    pass
            akt.neu_starten(ziel)
            self._update_stand.emit("fertig", "")
        threading.Thread(target=los, daemon=True).start()

    def _allgemein(self) -> QWidget:
        w = QWidget(); v = QVBoxLayout(w)
        # Meine Angaben (0.1.13): EIN Ort für den App-Benutzer — daraus Absenderzeile, Telefon/E-Mail im Brief, Gruß, Ansprechpartner,
        # Freigabe-Stempel, Begrüßung in der Seitenleiste und der eigene Eintrag „Ich“ in der Namensliste
        from . import meine_angaben as ma
        k, kv = karte("Meine Angaben")
        self.meine_karte = k
        a = ma.angaben(self.cfg)
        f = QFormLayout(); self.angaben_felder = {}
        for key in ma.FELDER:
            e = QLineEdit(a.get(key, "")); e.editingFinished.connect(self._angaben_speichern)
            if key in ("plz",):
                e.setMaximumWidth(110)
            self.angaben_felder[key] = e; f.addRow(ma.NAMEN[key], e)
        kv.addLayout(f)
        kv.addWidget(leise("Daraus kommen automatisch: Absenderzeile, Telefon und E-Mail im Brief, Gruß und Ansprechpartner, der Stempel "
                           "beim Freigeben („FREIGEGEBEN · Datum · Name“) und dein Eintrag „Ich“ in der Namensliste."))
        v.addWidget(k)
        # Version (0.1.8): neue Fassung nur auf Knopfdruck suchen und selbst einspielen (aktualisieren.py)
        from . import __version__
        k, kv = karte("Version")
        z = QHBoxLayout(); z.addWidget(QLabel(f"Diese Fassung: <b>{__version__}</b>"))
        self.upd_knopf = QPushButton("Nach neuer Version suchen"); self.upd_knopf.clicked.connect(self._update_suchen); z.addWidget(self.upd_knopf)
        z.addStretch(); kv.addLayout(z)
        self.upd_text = leise("Die App geht dafür kurz ins Netz (GitHub). Eine neue Fassung wird geprüft (Prüfsumme), die alte App kommt in "
                              "den Papierkorb, die neue an dieselbe Stelle, dann startet sie neu."); kv.addWidget(self.upd_text)
        self._update_stand.connect(self._update_zeigen)
        v.addWidget(k)
        k, kv = karte("Darstellung und Start")
        z = QHBoxLayout(); z.addWidget(QLabel("Sprache")); self.sprache = QComboBox(); self.sprache.addItem("Deutsch", "de"); self.sprache.addItem("English", "en")
        self.sprache.setCurrentIndex(1 if self.cfg.get("sprache") == "en" else 0)
        self.sprache.activated.connect(lambda _i: (self._setzen(sprache=self.sprache.currentData()), self.sprache_gewaehlt.emit(self.sprache.currentData())))
        z.addWidget(self.sprache); z.addSpacing(30); z.addWidget(QLabel("Aussehen"))
        g = QButtonGroup(self)
        for key, n in (("hell", "Hell"), ("system", "Wie macOS"), ("dunkel", "Dunkel")):
            b = QToolButton(); b.setText(n); b.setCheckable(True); b.setProperty("chip", "true"); b.setCursor(Qt.PointingHandCursor); b.setChecked(self.cfg.get("aussehen", "system") == key)
            b.clicked.connect(lambda _=False, key=key: (self._setzen(aussehen=key), self.aussehen_gewaehlt.emit(key))); g.addButton(b); z.addWidget(b)
        z.addStretch(); kv.addLayout(z)
        zz, self.vorlade_sch, _ = schalter_zeile(
            "Modell beim Start der App laden", "An: das Modell lädt im Hintergrund, sobald die App aufgeht – die erste Antwort kommt ohne "
            "„Modell wird vorbereitet …“. Belegt dafür ab dem Start rund 6 GB Arbeitsspeicher.", self.cfg.get("modell_beim_start", True) is not False,
            lambda an: self._setzen(modell_beim_start=an))
        kv.addWidget(zz)
        zz, self.dienst_sch, self.dienst_text = schalter_zeile(
            "Ablage im Hintergrund laufen lassen", "", autostart.dienst_an(), self._dienst)
        kv.addWidget(zz)
        zz, self.auto_sch, _ = schalter_zeile("Protokoll KI beim Anmelden öffnen", "Öffnet zusätzlich das Fenster mit Chat und Protokollen – für "
                                              "den Browser-Zugang der Kollegen nötig.", autostart.ist_an(), self._autostart)
        kv.addWidget(zz)
        kv.addWidget(leise("Läuft nur, solange der Mac an und aufgeklappt ist und jemand angemeldet ist. Was im Ruhezustand im iCloud-Ordner "
                           "ankommt, holt der Dienst beim Aufwachen nach."))
        v.addWidget(k)
        k, kv = karte("Modelle auf diesem Mac")
        kv.addWidget(self.modellliste)
        kv.addWidget(leise("Jede Datei hat eine feste Version und Prüfsumme. Weicht eine ab, startet sie nicht. Ins Netz geht die App nur beim "
                           "Laden hier."))
        v.addWidget(k)
        k, kv = karte("Verbindungen nach außen")
        self.netz_zusammen = QLabel(""); self.netz_zusammen.setWordWrap(True); kv.addWidget(self.netz_zusammen)
        self.netz = QTableWidget(0, 4); self.netz.setHorizontalHeaderLabels(["Ziel", "Wann", "Wofür", "Erlaubt"])
        self.netz.verticalHeader().hide(); self.netz.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.netz.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.netz.setMaximumHeight(220)
        kv.addWidget(self.netz)
        kv.addWidget(leise("Jede Verbindung wird protokolliert, nichts wird verhindert – damit man es jederzeit nachweisen kann."))
        v.addWidget(k)
        # Fehler (0.1.13): unerwartete Fehler der App zum Kopieren — „bitte nie still scheitern“
        from . import fehlerprotokoll
        k, kv = karte("Fehler")
        self.fehler_text = QPlainTextEdit(); self.fehler_text.setReadOnly(True); self.fehler_text.setMaximumHeight(180)
        kv.addWidget(self.fehler_text)
        z = QHBoxLayout()
        kopieren = QPushButton("Kopieren"); kopieren.clicked.connect(self._fehler_kopieren)
        leer = QPushButton("Leeren"); leer.clicked.connect(lambda: (fehlerprotokoll.leeren(), self.fehler_zeigen()))
        z.addWidget(kopieren); z.addWidget(leer); z.addStretch(); kv.addLayout(z)
        self.fehler_hinweis = leise("Hier stehen die letzten unerwarteten Fehler der App. „Kopieren“ legt alles in die Zwischenablage – "
                                    "zum Einfügen in eine Nachricht. Kennwörter stehen nicht darin.")
        kv.addWidget(self.fehler_hinweis)
        v.addWidget(k); v.addStretch()
        self.fehler_zeigen()
        self._dienst_text()
        return w

    def fehler_zeigen(self):
        from . import fehlerprotokoll
        l = fehlerprotokoll.liste()
        self.fehler_text.setPlainText("Keine Fehler aufgezeichnet." if not l else
                                      "\n".join(f"{e.get('zeit')} · {e.get('wo')}: {(e.get('text') or '').strip().splitlines()[-1] if (e.get('text') or '').strip() else ''}"
                                                for e in reversed(l)))

    def _fehler_kopieren(self):
        from PySide6.QtWidgets import QApplication
        from . import fehlerprotokoll
        QApplication.clipboard().setText(fehlerprotokoll.als_text())
        self.fehler_hinweis.setText("In die Zwischenablage kopiert – jetzt in eine Nachricht einfügen (⌘V).")

    def _angaben_speichern(self):
        from . import meine_angaben as ma
        neu = {k: e.text().strip() for k, e in self.angaben_felder.items()}
        if neu == ma.angaben(self.cfg):
            return
        self.cfg["ich"] = neu; self.cfg["ich_uebernommen"] = True
        ma.abgeleitet_setzen(self.cfg); self.speichern(self.cfg)
        if hasattr(self, "papier_vorschau"):
            self.papier_vorschau.neu()
        self.angaben_geaendert.emit()

    def _dienst_text(self):
        self.dienst_text.setText(
            "Wie bei Hazel: ein kleiner Dienst startet beim Anmelden, beobachtet die Eingangsordner und legt ab – auch wenn dieses Fenster zu "
            "ist. Symbol oben in der Menüleiste. Das Sprachmodell wird nur geladen, wenn eine Datei kommt." if self.dienst_sch.isChecked() else
            "Aus: Eingänge werden nur beobachtet, solange dieses Fenster offen ist.")

    def _dienst(self, an: bool):
        try:
            autostart.dienst_setzen(an)
        except OSError as ex:
            QMessageBox.warning(self, "Hintergrunddienst", str(ex))
        self._dienst_text(); self.dienst_geaendert.emit(an)

    def _autostart(self, an: bool):
        try:
            autostart.setzen(an)
        except OSError as ex:
            QMessageBox.warning(self, "Autostart", str(ex))

    def netz_zeichnen(self):
        try:
            netzwache.jetzt_schreiben()
            l = netzwache.eintraege()
        except Exception:  # noqa: BLE001
            l = []
        unerw = [x for x in l if not x["erlaubt"]]
        self.netz_zusammen.setText(
            f"<b style='color:{farbe('rot')}'>Letzte 7 Tage: {len(unerw)} unerwartete Ziele</b>" if unerw else
            "Letzte 7 Tage: nur lokales Netz und ausdrücklich ausgelöste Vorgänge (Laden von Modellen) ✓")
        self.netz.setRowCount(len(l))
        for i, x in enumerate(l):
            wann = time.strftime("%d.%m. %H:%M", time.localtime(x["zuletzt"])) if x.get("zuletzt") else ""
            for j, t in enumerate((f"{x['ziel']}:{x['port']}", wann, f"{x['teil']} · {x['anzahl']}×", ("✓ " + x["grund"]) if x["erlaubt"] else "unerwartet")):
                it = QTableWidgetItem(t)
                if not x["erlaubt"]:
                    it.setForeground(Qt.red)
                self.netz.setItem(i, j, it)

    def showEvent(self, e):
        self.browser_zeichnen(); self.netz_zeichnen(); self.modelle_fuellen(); self.fehler_zeigen(); super().showEvent(e)

    def meine_angaben_zeigen(self):
        """Reiter Allgemein öffnen und zu „Meine Angaben“ (Klick auf die Begrüßung in der Seitenleiste)."""
        self.reiter.setCurrentIndex(0)
        self.angaben_felder["nachname"].setFocus()
