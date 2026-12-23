"""Seite „Chat“ (übernommen aus KAI KI, erweitert nach dem Klick-Dummy „Protokoll KI“): Fragen an das Modell auf diesem Mac,
Antwort beim Schreiben, „Vorlesen“ unter jeder Antwort, Gesprächsliste links (suchen, umbenennen, löschen).

Zusätzlich für Protokolle:
- „● Aufnehmen“: Quelle wählen (Nur Mikrofon | Mikrofon + Ton des Macs), bei Mac-Ton die Pflicht-Bestätigung „alle einverstanden“
  (§ 201 StGB), Aufnahme mit Uhr, danach Abschrift (Whisper) als eigene Nachricht im Chat — der Ton wird danach gelöscht.
- „Protokoll erstellen“ (absicht.py): Vorlage aus der Bitte, sonst Rückfrage mit Knöpfen (Standard markiert) → Entwurf → Karte
  „Entwurf öffnen und prüfen“.
- „Was ist heute reingekommen?“, „Wo liegt …?“ (Ablage), „schick das Protokoll (per WhatsApp)“ (Versand).
"""
import base64
import html
import json
import re
import subprocess
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QTextDocument
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QMenu, QPlainTextEdit, QTextBrowser,
                               QToolButton, QVBoxLayout, QWidget)

from .umgebung import neue_datei
from . import verlauf
from .aussehen import farbe, symbol, ton
from . import absicht
from .engine import chat_nachrichten
from .gespraech import system_text, vorlese_text, wav_aus_pcm
from .gespraechsliste import GespraechsListe
from .seite import texterkennung, zu_png
from . import modelle

LEER = ("## Hallo!\n\nFrag mich etwas – oder nimm eine Besprechung auf und sag einfach „Protokoll erstellen“.\n\n"
        "*Das Modell startet beim ersten Senden von selbst (das erste Mal dauert etwas).*")
MARKIERUNG = "Alles läuft auf diesem Mac. Der Ton wird gelöscht, sobald die Abschrift fertig ist."
VORSCHLAEGE = ["Protokoll erstellen", "Mail-Notiz erstellen", "Brief schreiben", "Kurz zusammenfassen", "Welche Aufgaben wurden vergeben?", "Was ist heute reingekommen?"]
TITEL_FRAGE = ("Gib diesem Gespräch einen kurzen deutschen Titel aus höchstens sechs Wörtern. Antworte nur mit dem Titel, ohne "
               "Anführungszeichen.\n\nFrage: {frage}\n\nAntwort: {antwort}")


class ChatBote(QObject):
    text = Signal(str)
    fertig = Signal(str, str)        # Antwort, Fehler
    erkannt = Signal(str, str)       # Text, Fehler
    vorgelesen = Signal(int, str)    # Lauf des Vorlesens, Fehler (leer = fertig)
    hinweis = Signal(str)
    titel = Signal(str, str)         # Gesprächs-ID, Titel von der KI
    tokens = Signal(int, int, float)  # Tokens hinein, heraus, Sekunden (Aktivität)
    abschrift = Signal(str, str, str, str)   # Tondatei (0.1.10): Text, Dauer, Quelle, Fehler — wie die Aufnahme-Karte


class Eingabe(QPlainTextEdit):
    """Mehrzeilig, Enter sendet, Umschalt+Enter macht eine neue Zeile; wächst bis zu sechs Zeilen mit."""
    senden = Signal()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
            self.senden.emit(); return
        super().keyPressEvent(e)


def tabellen_frei(md: str) -> str:
    """Eine Markdown-Tabelle direkt unter einer Textzeile (ohne Leerzeile) erkennt Qt nicht als Tabelle — Leerzeile davor einfügen."""
    z = md.split("\n")
    raus = []
    for i, zeile in enumerate(z):
        kopf = zeile.lstrip().startswith("|") and i + 1 < len(z) and re.match(r"^\s*\|?\s*:?-{3,}", z[i + 1] or "")
        if kopf and raus and raus[-1].strip() and not raus[-1].lstrip().startswith("|"):
            raus.append("")
        raus.append(zeile)
    return "\n".join(raus)


def md_html(md: str) -> str:
    """Markdown → HTML-Stück (Qt: QTextDocument), für den Verlauf mit Sprechblasen."""
    d = QTextDocument(); d.setMarkdown(tabellen_frei(md or ""))
    m = re.search(r"<body[^>]*>(.*)</body>", d.toHtml(), re.S)
    return m.group(1) if m else ""


def dauer_text(s) -> str:
    if s is None:
        return ""
    return f"{round(s)} s" if s < 60 else f"{round(s / 60)} min"


def verlauf_html(nachrichten: list, laufend: str | None = None, spricht: int | None = None, cache: dict | None = None,
                 vorlesen: bool = True) -> str:
    """Verlauf wie im Klick-Dummy: Frage als Sprechblase rechts, Antwort als Text, darunter „Vorlesen“ (Verweis vorlesen:<nr>; während
    des Sprechens „wird gesprochen …“; nur mit vorlesen=True — Einstellungen → Chat) mit Modell und Dauer. laufend = Antwort im
    Entstehen. cache: Markdown → HTML (spart Arbeit beim Schreiben)."""
    cache = {} if cache is None else cache

    def umwandeln(md: str) -> str:
        if md not in cache:
            cache[md] = md_html(md)
        return cache[md]
    teile = []
    for i, m in enumerate(nachrichten):
        if m["role"] == "user" and m.get("abschrift"):
            kurz = html.escape(m["content"][:600] + (" …" if len(m["content"]) > 600 else "")).replace("\n", "<br>")
            teile.append(f'<table width="100%" cellspacing="0" cellpadding="0" style="margin-top:16px;margin-bottom:10px"><tr><td width="25%"></td>'
                         f'<td align="right"><table cellpadding="10" cellspacing="0" style="background-color:{farbe("primaer_weich")}">'
                         f'<tr><td><b>Aufnahme · {html.escape(m.get("dauer", ""))} · {html.escape(m.get("quelle", ""))}</b><br>'
                         f'<span style="color:{farbe("leise")};font-size:12px">{kurz}</span></td></tr></table></td></tr></table>')
            continue
        if m["role"] == "assistant" and m.get("wahl"):
            knoepfe = " &nbsp; ".join(f'<a href="vorlage:{html.escape(k)}" style="color:{farbe("primaer")};font-weight:600;text-decoration:none">'
                                      f'[ {html.escape(n)}{" (Standard)" if std else ""} ]</a>' for k, n, std in m["wahl"])
            teile.append(f"<p>{html.escape(m['content'])}</p><p>{knoepfe}</p>")
            continue
        if m["role"] == "assistant" and m.get("entwurf"):
            teile.append(umwandeln(m["content"]))
            e = m["entwurf"]
            teile.append(f'<table cellpadding="10" cellspacing="0" style="background-color:{farbe("flaeche2")};margin-bottom:10px"><tr><td>'
                         f'<b>Entwurf: {html.escape(e.get("vorlage", ""))}</b><br>{html.escape(e.get("titel", ""))} · {html.escape(e.get("karte", ""))}<br>'
                         f'<span style="color:{farbe("leise")}">Vorlage „{html.escape(e.get("vorlage", ""))}“ · mit deinem Briefpapier</span><br>'
                         f'<a href="entwurf:{html.escape(e.get("id", ""))}" style="color:{farbe("primaer")};font-weight:700;text-decoration:none">'
                         f'Entwurf öffnen und prüfen →</a></td></tr></table>')
            continue
        if m["role"] == "assistant" and m.get("brief"):          # Brief auf Briefpapier (Peter 21.12.)
            br = m["brief"]
            teile.append(f'<p>{html.escape(m["content"])}</p>')
            an = "<br>".join(html.escape(z) for z in br.get("anschrift") or [])
            text = html.escape(br.get("text", "")).replace("\n", "<br>")
            teile.append(f'<table cellpadding="10" cellspacing="0" style="background-color:{farbe("flaeche2")};margin-bottom:10px"><tr><td>'
                         f'<b>Brief</b><br><br>{an}<br><br><b>{html.escape(br.get("betreff", "") or "")}</b><br><br>{text}<br><br>'
                         f'<a href="briefpdf:{i}" style="color:{farbe("primaer")};font-weight:700;text-decoration:none">Ansehen, ändern, als PDF →</a>'
                         '</td></tr></table>')
            continue
        if m["role"] == "assistant" and m.get("mail"):
            ml = m["mail"]
            teile.append(f'<p>{html.escape(m["content"])}</p>')
            text = html.escape(ml.get("text", "")).replace("\n", "<br>")
            teile.append(f'<table cellpadding="10" cellspacing="0" style="background-color:{farbe("flaeche2")};margin-bottom:10px"><tr><td>'
                         f'<b>Mail-Notiz</b> · Betreff: {html.escape(ml.get("betreff", "") or "–")}<br><br>{text}<br><br>'
                         f'<a href="mailsenden:{i}" style="color:{farbe("primaer")};font-weight:700;text-decoration:none">Senden per E-Mail →</a>'
                         f'&nbsp;&nbsp;&nbsp;&nbsp;<a href="wasenden:{i}" style="color:{farbe("primaer")};font-weight:700;text-decoration:none">'
                         f'Senden per WhatsApp →</a></td></tr></table>')
            continue
        if m["role"] == "user":
            anh = f"📎 {html.escape(m['anhang'])}<br>" if m.get("anhang") else ""
            text = html.escape(m["content"]).replace("\n", "<br>")
            teile.append(f'<table width="100%" cellspacing="0" cellpadding="0" style="margin-top:16px;margin-bottom:10px"><tr><td width="25%"></td>'
                         f'<td align="right"><table cellpadding="10" cellspacing="0" style="background-color:{farbe("primaer_weich")}">'
                         f'<tr><td>{anh}{text}</td></tr></table></td></tr></table>')
        elif m["role"] == "assistant":
            an = spricht == i
            info = " · ".join(x for x in (m.get("modell"), dauer_text(m.get("dauer_s"))) if x)
            teile.append(umwandeln(m["content"]))
            verweis = (f'<a href="vorlesen:{i}" style="color:{farbe("primaer")};text-decoration:none;font-weight:600">'
                       f'<img src="symbol:lautsprecher" width="15" height="15"> {"wird gesprochen …" if an else "Vorlesen"}</a>'
                       f'&nbsp;&nbsp;&nbsp;' if vorlesen else "")
            if verweis or info:
                teile.append(f'<p style="margin-top:4px;margin-bottom:10px">{verweis}'
                             + (f'<span style="color:{farbe("leise")};font-size:12px">{html.escape(info)}</span>' if info else "")
                             + "</p>")
    if laufend is not None:
        teile.append(md_html((laufend or "…") + " ▍"))
    return "\n".join(teile)


def rund(text: str, tip: str) -> QToolButton:
    b = QToolButton(); b.setText(text); b.setToolTip(tip); b.setFixedSize(34, 34); b.setCursor(Qt.PointingHandCursor)
    return b


class ChatFenster(QWidget):
    zu_modellen = Signal()                   # „Weitere … laden“ → Einstellungen → Modelle auf diesem Mac

    entwurf_oeffnen = Signal(str)            # Protokoll-ID → Seite „Neues Protokoll“ (Entwurf prüfen)
    versand_oeffnen = Signal(str, str)        # Protokoll-ID, Weg (mail|whatsapp)

    def __init__(self, engine_holen, hoerer_holen, sprecher_holen, cfg: dict, speichern, modelle_info=None, protokoll=None,
                 werkbank=None, ablage_holen=None, aufnahme_bauen=None):
        super().__init__()
        self.werkbank = werkbank                 # Protokolle (werkbank.py)
        self.ablage_holen = ablage_holen         # () → ablage_dienst.Ablage (für „Was ist heute reingekommen?“, „Wo liegt …?“)
        self.aufnahme_bauen = aufnahme_bauen     # () → aufnahme.Aufnahme
        self.rec = None
        self.engine_holen = engine_holen         # () → Engine (startet der Chat beim ersten Senden selbst)
        self.modelle_info = modelle_info or (lambda: [])   # () → [(Text, key, wählbar)] fürs Antwort-Modell
        self.protokoll = protokoll               # Aktivität (Chat auf diesem Mac mit Tokens)
        self._nr = 0
        self.hoerer_holen = hoerer_holen         # () → Hoerer (Whisper)
        self.sprecher_holen = sprecher_holen     # () → feste Stimme (SprecherWahl, Männerstimme · Qwen3-TTS)
        self.cfg, self.cfg_speichern = cfg, speichern
        self.abspielen = None                    # laufendes afplay
        self.spricht: int | None = None          # Nummer der Antwort, die gerade vorgelesen wird
        self._vorlese_lauf = 0                   # Zähler: ein Klick auf „anhalten“ verwirft einen noch laufenden Sprechauftrag
        self._html_cache: dict = {}
        self.nachrichten: list = []
        self.anhang: dict | None = None
        self.laeuft = False
        self.weiter = True
        self.aufnahme = None                     # (QAudioSource, QIODevice, bytearray, Format, Beginn)
        self.gid: str | None = None              # gespeichertes Gespräch (verlauf.py)
        self.bote = ChatBote(self)
        self.bote.text.connect(self.zeigen_laufend); self.bote.fertig.connect(self.antwort_fertig)
        self.bote.erkannt.connect(self.erkannt); self.bote.hinweis.connect(lambda t: self.hinweis.setText(t))
        self.bote.vorgelesen.connect(self.vorgelesen); self.bote.titel.connect(self.titel_bekommen)
        self.bote.tokens.connect(self.tokens_merken)

        # Gesprächsliste für die Seitenleiste (die App hängt sie unter die Seiten)
        self.liste = GespraechsListe()
        self.liste.oeffnen.connect(self.oeffnen); self.liste.neu.connect(self.neu)
        self.liste.geloescht.connect(lambda gid: gid == self.gid and self.neu(erzwingen=True))
        self.liste.umbenannt.connect(lambda gid, t: gid == self.gid and self.titel_zeigen(t))

        lay = QVBoxLayout(self)
        # Kopf: Titel des Gesprächs, darunter ausdrücklich „Allgemeiner Chat“; rechts der Weg zum KI-Chat in KAI
        kopf = QHBoxLayout(); kopf.setSpacing(10)
        kt = QVBoxLayout(); kt.setSpacing(0)
        self.titel = QLabel("Neuer Chat"); self.titel.setObjectName("chattitel")
        self.markierung = QLabel(MARKIERUNG); ton(self.markierung, "leise")
        kt.addWidget(self.titel); kt.addWidget(self.markierung)
        self.umb_knopf = QToolButton(); self.umb_knopf.setText("Umbenennen"); self.umb_knopf.setCursor(Qt.PointingHandCursor); self.umb_knopf.setProperty("chip", "true")
        self.umb_knopf.clicked.connect(lambda: self.gid and self.liste.umbenennen(self.gid))
        self.loe_knopf = QToolButton(); self.loe_knopf.setText("Löschen"); self.loe_knopf.setCursor(Qt.PointingHandCursor); self.loe_knopf.setProperty("chip", "true"); self.loe_knopf.setProperty("gefahr", "true")
        self.loe_knopf.clicked.connect(lambda: self.gid and self.liste.loeschen(self.gid))
        # Antwort-Modell des Chats (0.1.27): nur Geladenes; ein eigenes nur, wenn es neben dem KAI-Modell Platz hat. Ab 0.1.35 steht das
        # Feld unter Einstellungen → Chat (die App setzt es dort ein) — die Logik bleibt hier, beim Chat.
        self.modell_wahl = QComboBox(); self.modell_wahl.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.modell_wahl.setMinimumContentsLength(22); self.modell_wahl.view().setMinimumWidth(440)
        self.modell_wahl.setToolTip("Welches Modell im Chat (und im Heimnetz) antwortet. „Wie für KAI“ nimmt das Antwortmodell aus "
                                    "Einstellungen → KAI.")
        self.modell_wahl.activated.connect(self.modell_gewaehlt)
        # Zeile 1: Titel + KI-Chat in KAI; Zeile 2: „Allgemeiner Chat … ohne KAI-Daten“ (muss immer ganz zu lesen sein)
        kt.removeWidget(self.markierung)
        kopf.addLayout(kt, 1); kopf.addWidget(self.umb_knopf, 0, Qt.AlignVCenter); kopf.addWidget(self.loe_knopf, 0, Qt.AlignVCenter)
        lay.addLayout(kopf)
        self.markierung.setWordWrap(True); self.markierung.setMinimumWidth(200)
        lay.addWidget(self.markierung)
        self.anzeige = QTextBrowser(); self.anzeige.setOpenExternalLinks(False); self.anzeige.setOpenLinks(False)
        self.anzeige.setObjectName("chatverlauf"); self.anzeige.anchorClicked.connect(self.verweis_geklickt)
        self.anzeige.setMarkdown(LEER)
        lay.addWidget(self.anzeige, 1)

        # Aufnahme: Quelle + Zustimmung, dann Leiste mit Uhr (Klick-Dummy)
        from .aufnahme_ui import AufnahmeKarte
        self.aufnahme_karte = AufnahmeKarte(nur_mikro_und_mac=True); self.aufnahme_karte.hide()
        self.aufnahme_karte.gestartet.connect(self._aufnahme_laeuft); self.aufnahme_karte.fertig.connect(self._abschrift_fertig)
        self.bote.abschrift.connect(self._abschrift_fertig)
        self.aufnahme_karte.abgebrochen.connect(lambda: (self.aufnahme_karte.hide(), self.aufn_knopf.setEnabled(True)))
        lay.addWidget(self.aufnahme_karte)
        from .ui_gemeinsam import Fliesszeile
        chips_w = QWidget(); chips = Fliesszeile(chips_w)
        for v in VORSCHLAEGE:
            b = QToolButton(); b.setText(v); b.setCursor(Qt.PointingHandCursor); b.setProperty("chip", "true")
            b.clicked.connect(lambda _=False, v=v: self.vorschlag(v)); chips.addWidget(b)
        lay.addWidget(chips_w)
        # Eingabefeld wie in KAI: abgerundet, + links, Mikrofon und Senden rechts
        self.feld = QFrame(); self.feld.setObjectName("feld")
        zeile = QHBoxLayout(self.feld); zeile.setContentsMargins(8, 5, 6, 5); zeile.setSpacing(6)
        self.plus = rund("+", "Bild oder PDF anhängen"); self.plus.clicked.connect(self.anhang_waehlen)
        self.eingabe = Eingabe(); self.eingabe.setPlaceholderText("Nachricht … z. B. „Mach ein Protokoll daraus“  (↵ senden, ⇧↵ neue Zeile)")
        self.eingabe.setFrameShape(QFrame.NoFrame); self.eingabe.senden.connect(self.senden)
        self.eingabe.textChanged.connect(self.hoehe_anpassen)
        self.aufnahme_text = QLabel(""); self.aufnahme_text.hide()
        # Zwei Mikrofone nebeneinander (0.1.8, Peter 19.12.: „wenn er es dann doch genauer haben will“ — keine versteckte Einstellung):
        # links das Diktat von macOS (schnell, Text sofort im Feld), rechts Whisper (genauer, Aufnahme → Abschrift)
        self.diktat = rund("", "Diktieren – schnell (Diktat von macOS): antippen und sprechen, der Text erscheint sofort im Feld")
        self.diktat.setIconSize(QSize(18, 18)); self.diktat.clicked.connect(self.diktat_klick)
        self.mikro = rund("", "Genau diktieren (Whisper auf diesem Mac): antippen, sprechen, ■ zum Beenden – für längere oder schwierige Texte")
        self.mikro.setIconSize(QSize(18, 18)); self.mikro.clicked.connect(self.mikro_klick)
        self.mikro.setVisible(self.mikro_an()); self.diktat.setVisible(self.mikro_an() and self._ist_mac())
        self.senden_knopf = rund("↑", "Senden"); self.senden_knopf.setObjectName("senden"); self.senden_knopf.clicked.connect(self.senden_oder_stopp)
        self.aufn_knopf = QToolButton(); self.aufn_knopf.setText("● Aufnehmen"); self.aufn_knopf.setCursor(Qt.PointingHandCursor)
        self.aufn_knopf.setObjectName("aufnehmen")
        self.aufn_knopf.setToolTip("Besprechung oder Telefonat aufnehmen — danach „Protokoll erstellen“")
        self.aufn_knopf.clicked.connect(self.aufnahme_fragen)
        zeile.addWidget(self.plus, 0, Qt.AlignBottom)
        zeile.addWidget(self.eingabe, 1); zeile.addWidget(self.aufnahme_text, 1)
        zeile.addWidget(self.diktat, 0, Qt.AlignBottom); zeile.addWidget(self.mikro, 0, Qt.AlignBottom)
        zeile.addWidget(self.senden_knopf, 0, Qt.AlignBottom)
        lay.addWidget(self.feld)
        # Unter dem Eingabefeld (Klick-Dummy): „● Aufnehmen“ für Besprechung/Telefonat, daneben kurz, was danach kommt
        unten = QHBoxLayout(); unten.setContentsMargins(4, 2, 0, 0); unten.setSpacing(10)
        unten.addWidget(self.aufn_knopf)
        self.aufn_info = QLabel("Besprechung oder Telefonat aufnehmen – danach „Protokoll erstellen“"); ton(self.aufn_info, "leise")
        self.aufn_info.setWordWrap(True)
        unten.addWidget(self.aufn_info, 1)
        lay.addLayout(unten)
        self.hinweis = QLabel(""); ton(self.hinweis, "leise"); self.hinweis.setWordWrap(True)
        self.hinweis.linkActivated.connect(lambda u: self.verweis_geklickt(QUrl(u)))
        lay.addWidget(self.hinweis)
        # Vorlesen (0.1.34): keine Leiste unten mehr — „Vorlesen“ steht unter jeder Antwort im Verlauf (feste Stimme)
        self.auswahlen_fuellen(); self.symbole_auffrischen()
        self.stil(False); self.hoehe_anpassen()
        self.uhr = QTimer(self); self.uhr.timeout.connect(self.aufnahme_zeit)

    # ---------- Aussehen ----------
    def stil(self, rot: bool):
        """Eingabefeld wie in der Claude-App: abgerundete Karte, Farben aus dem aktuellen Modus (hell/dunkel)."""
        self._rot = rot
        self.feld.setProperty("rot", "true" if rot else "false")
        self.feld.style().unpolish(self.feld); self.feld.style().polish(self.feld)

    def aussehen_auffrischen(self):
        """Nach dem Umschalten Hell/Dunkel: Eingabefeld, Symbole und Verlauf (Sprechblasen) neu einfärben."""
        self.stil(getattr(self, "_rot", False)); self.symbole_auffrischen(); self.liste.symbole_auffrischen()
        if not self.laeuft:
            self.verlauf_zeigen(unten=False)

    def symbole_auffrischen(self):
        self.mikro.setIcon(QIcon() if self.aufnahme else symbol("mikro_genau", "leise", 18))
        self.diktat.setIcon(symbol("mikro", "leise", 18))
        # Lautsprecher für „Vorlesen“ unter den Antworten (Bild im Verlauf, in der Farbe des Modus)
        self._lautsprecher = symbol("lautsprecher", "primaer", 15).pixmap(30, 30).toImage()

    def verlauf_zeigen(self, laufend: str | None = None, unten: bool | None = True):
        """Verlauf (Sprechblasen, „Vorlesen“ unter jeder Antwort) bzw. der Leertext."""
        sb = self.anzeige.verticalScrollBar(); stand = sb.value()
        if unten is None:                 # beim Schreiben: unten bleiben nur, wenn man unten war
            unten = stand >= sb.maximum() - 40
        if laufend is None and getattr(self, "_laufend_uhr", None):
            self._laufend_uhr.stop(); self._laufend_text = None
        self.anzeige.setUpdatesEnabled(False)   # erst fertig aufbauen, dann einmal zeigen (kein Flackern)
        try:
            if not self.nachrichten and laufend is None:
                self.anzeige.setMarkdown(LEER)
            else:
                self.anzeige.document().addResource(QTextDocument.ImageResource, QUrl("symbol:lautsprecher"), self._lautsprecher)
                self.anzeige.setHtml(verlauf_html(self.nachrichten, laufend, self.spricht, self._html_cache, vorlesen=self.vorlesen_an()))
            sb.setValue(sb.maximum() if unten else stand)
        finally:
            self.anzeige.setUpdatesEnabled(True)

    def hoehe_anpassen(self):
        zeilen = max(1, min(6, int(self.eingabe.document().size().height())))
        h = int(self.eingabe.fontMetrics().lineSpacing() * zeilen + 14)
        self.eingabe.setFixedHeight(max(34, h))
        self.senden_knopf.setEnabled(self.laeuft or bool(self.eingabe.toPlainText().strip() or self.anhang))

    # ---------- Gespräch ----------
    def neu(self, erzwingen: bool = False):
        if self.laeuft and not erzwingen:
            self.hinweis.setText("Erst die laufende Antwort abwarten oder stoppen (■)."); return
        if self.laeuft:                      # gerade gelöschtes Gespräch: die noch laufende Antwort gehört nicht ins neue (0.1.14)
            self.weiter = False; self._verworfen = True
        self.vorlesen_anhalten()
        self._brief_wartet = None            # eine offene Frage nach der Anschrift gehört zum alten Gespräch
        self.nachrichten = []; self.anhang = None; self.hinweis.setText(""); self.gid = None
        self.verlauf_zeigen(); self.titel_zeigen("Neuer Chat"); self.liste.aktualisieren(None)
        self.eingabe.setFocus()

    def oeffnen(self, gid: str):
        """Gespeichertes Gespräch aus der Seitenleiste öffnen — weiterschreiben geht wie gewohnt."""
        if self.laeuft:
            self.hinweis.setText("Erst die laufende Antwort abwarten oder stoppen (■)."); self.liste.aktualisieren(self.gid); return
        g = verlauf.laden(gid)
        if not g:
            self.hinweis.setText("Chat nicht gefunden."); self.liste.aktualisieren(); return
        self.vorlesen_anhalten()
        if gid != self.gid:
            self._brief_wartet = None        # Frage nach der Anschrift gilt nur im Gespräch, in dem sie gestellt wurde
        self.gid = gid; self.nachrichten = list(g.get("nachrichten") or []); self.anhang = None; self.hinweis.setText("")
        self.titel_zeigen(g.get("titel") or "Chat")
        self.verlauf_zeigen()
        self.liste.aktualisieren(gid); self.eingabe.setFocus()

    def titel_zeigen(self, t: str):
        self.titel.setText(t); self.titel.setToolTip(t)

    def ablegen(self):
        """Gespräch auf diesem Mac speichern (nach der Frage und nach jeder Antwort)."""
        try:
            alt = verlauf.laden(self.gid) if self.gid else None
            g = verlauf.speichern({"id": self.gid or verlauf.neue_id(), "titel": (alt or {}).get("titel"),
                                   "angelegt": (alt or {}).get("angelegt") or verlauf.jetzt(), "nachrichten": self.nachrichten})
            self.gid = g["id"]; self.titel_zeigen(g["titel"]); self.liste.aktualisieren(self.gid)
        except OSError as e:
            self.hinweis.setText(f"Gespräch konnte nicht gespeichert werden: {e}")

    def titel_von_ki(self, engine, gid: str, frage: str, antwort: str):
        """Nach der ersten Antwort: kurzer Titel von der KI (im Hintergrund; schlägt es fehl, bleibt der Anfang der Frage)."""
        def los():
            try:
                n = [{"role": "user", "content": TITEL_FRAGE.format(frage=frage[:600], antwort=antwort[:600])}]
                t, _e, _a = engine.chat(n, 30, 0.2)
                t = verlauf.titel_saeubern(t)
                if t:
                    self.bote.titel.emit(gid, t)
            except Exception:  # noqa: BLE001 — Titel ist nur Komfort
                pass
        threading.Thread(target=los, daemon=True).start()

    def titel_bekommen(self, gid: str, titel: str):
        g = verlauf.laden(gid)
        if not g or g.get("titel") != verlauf.titel_vorlaeufig(next((m["content"] for m in g.get("nachrichten", []) if m["role"] == "user"), "")):
            return                                    # inzwischen von Hand umbenannt → nicht überschreiben
        verlauf.umbenennen(gid, titel); self.liste.aktualisieren()
        if gid == self.gid:
            self.titel_zeigen(titel)

    def anhang_waehlen(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Bild oder PDF anhängen", str(Path.home()), "Bilder und PDF (*.png *.jpg *.jpeg *.webp *.pdf)")
        if not pfad:
            return
        p = Path(pfad)
        mime = "application/pdf" if p.suffix.lower() == ".pdf" else "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
        self.anhang = {"name": p.name, "data": base64.b64encode(p.read_bytes()).decode(), "mime": mime}
        self.hinweis.setText(f"📎 {p.name} (bei PDF die erste Seite)"); self.hoehe_anpassen()

    def senden_oder_stopp(self):
        if self.laeuft:
            self.weiter = False
        else:
            self.senden()

    def vorschlag(self, text: str):
        if self.laeuft:
            return
        self.eingabe.setPlainText(text); self.senden()

    def senden(self):
        text = self.eingabe.toPlainText().strip()
        if self.laeuft or self.aufnahme or (not text and not self.anhang):
            return
        if text and not self.anhang and self.absicht_behandeln(text):
            return
        if text and not self.anhang and not getattr(self, "_nur_chat", False) and self.dokument_pruefen(text):
            return
        self._nur_chat = False
        engine = self.engine_holen()
        if not engine:
            self.hinweis.setText("Kein Antwort-Modell auf dem Mac — unter „Weitere Modelle laden …“ eines laden."); return
        if not engine.bereit() and not modelle.auf_dem_mac(f"llm:{engine.modell_key}"):
            self.hinweis.setText(f"{engine.modell_name} liegt noch nicht auf dem Mac — es lädt unter Einstellungen → Modelle "
                                 "(Stand in der Aktivität)."); return
        frage = {"role": "user", "content": text or "Was steht in diesem Anhang? Fasse das Wichtigste zusammen."}
        if self.anhang:
            frage["anhang"] = self.anhang["name"]; frage["seiten"] = [{"data": self.anhang["data"], "mime": self.anhang["mime"]}]
        self.nachrichten.append(frage); self.ablegen()
        self.anhang = None; self.eingabe.clear(); self.hinweis.setText("")
        self.laeuft, self.weiter = True, True
        self.senden_knopf.setText("■"); self.senden_knopf.setToolTip("Antwort stoppen"); self.senden_knopf.setEnabled(True)
        self.plus.setEnabled(False); self.mikro.setEnabled(False); self.diktat.setEnabled(False)
        self.zeigen_laufend("")
        self._nr += 1; self._schluessel = f"mac:{self._nr}"; self._beginn = time.time(); self._modell = getattr(engine, "modell_key", None)
        self._modell_name = str(getattr(engine, "modell_name", "") or "").replace(" (empfohlen)", "") or None
        if self.protokoll:
            self.protokoll.begonnen(self._schluessel, "Chat (Mac)", "chat_mac", frage["content"][:80], getattr(engine, "modell_key", None))
        threading.Thread(target=self._rechnen, args=(engine,), daemon=True).start()

    def _rechnen(self, engine):
        letzt = [0.0]

        def beim_schreiben(t: str) -> bool:
            if time.time() - letzt[0] > 0.08:
                letzt[0] = time.time(); self.bote.text.emit(t)
            return self.weiter
        try:
            if not engine.bereit():                   # erstes Senden: Modell starten (Stand im Hinweis)
                self.bote.hinweis.emit(f"{engine.modell_name} wird gestartet …")
                engine.starten(fortschritt=lambda t, _p: self.bote.hinweis.emit(t))
                self.bote.hinweis.emit("")
            # Anhänge nur an der jüngsten Frage mit Anhang mitschicken (Kontext des Modells ist klein)
            verlauf = [{"role": "system", "content": system_text(sprache=self.cfg.get("sprache") or "de")}]
            letzte_mit = max((i for i, m in enumerate(self.nachrichten) if m.get("seiten")), default=-1)
            for i, m in enumerate(self.nachrichten[-12:], start=max(0, len(self.nachrichten) - 12)):
                if m.get("wahl"):
                    continue
                e = {"role": m["role"], "content": ("Abschrift der Aufnahme:\n" + m["content"]) if m.get("abschrift") else m["content"]}
                if i == letzte_mit:
                    e["seiten"] = m["seiten"]
                verlauf.append(e)
            n = chat_nachrichten(verlauf, bild=lambda s: zu_png(s["data"], s.get("mime", "image/jpeg")), ocr=texterkennung)
            schluessel = self._schluessel

            def zaehler(live: dict) -> None:            # Tokens live in der Aktivität (0.1.30)
                self._live = live
                if self.protokoll and schluessel:
                    self.protokoll.zaehlen(schluessel, live)
            text, ein, aus = engine.chat(n, 1500, 0.4, beim_schreiben, zaehler=zaehler)
            self.bote.tokens.emit(int(ein or 0), int(aus or 0), time.time() - self._beginn)
            self.bote.fertig.emit(text, "")
        except Exception as e:  # noqa: BLE001
            self.bote.fertig.emit("", str(e))

    def zeigen_laufend(self, t: str):
        # Nicht bei jedem Wort neu zeichnen (flackerte, Peter 20.12.): höchstens alle 0,25 s den neuesten Stand
        self._laufend_text = t
        if not hasattr(self, "_laufend_uhr"):
            self._laufend_uhr = QTimer(self); self._laufend_uhr.setSingleShot(True)
            self._laufend_uhr.timeout.connect(self._laufend_zeichnen)
        if not self._laufend_uhr.isActive():
            self._laufend_uhr.start(250)

    def _laufend_zeichnen(self):
        if self.laeuft and self._laufend_text is not None:
            self.verlauf_zeigen(self._laufend_text, unten=None)

    def tokens_merken(self, ein: int, aus: int, sek: float):
        self._tokens = (ein, aus, sek)

    def antwort_fertig(self, text: str, fehler: str):
        if getattr(self, "_verworfen", False):
            # Antwort zu einem inzwischen gelöschten Gespräch — verwerfen, nicht in das neue schreiben (0.1.14, Durchsicht 22.12.)
            self._verworfen = False; self.laeuft = False; self._schluessel = None; self._tokens = None
            self.senden_knopf.setText("↑"); self.senden_knopf.setToolTip("Senden"); self.plus.setEnabled(True)
            self.mikro.setEnabled(True); self.diktat.setEnabled(True); self.hinweis.setText("")
            self.verlauf_zeigen(); self.hoehe_anpassen(); return
        if text.startswith("\x00auftrag:"):
            self.laeuft = False; self.hinweis.setText("")
            self.auftrag_ausfuehren(json.loads(text.split(":", 1)[1])); return
        if text.startswith("\x00geaendert:") or fehler.startswith("Ändern ging nicht"):
            self.laeuft = False; self.hinweis.setText(fehler)
            if text:
                self.entwurf_fertig(text.split(":", 1)[1], geaendert=True)
            else:
                self._sagen(fehler.replace("Ändern ging nicht: ", "Das konnte ich nicht ändern: "))
            return
        if text.startswith("\x00brief:") or fehler.startswith("Brief ging nicht"):
            self.laeuft = False; self.hinweis.setText(fehler)
            if text:
                from .brief import nachbessern, zerlegen as brief_zerlegen
                self._sagen("Hier ist der Brief. Prüfe ihn – unter „Ansehen, ändern, als PDF“ kannst du alles ändern und ihn auf das "
                            "Briefpapier setzen.", brief=nachbessern(brief_zerlegen(text.split(":", 1)[1]), *getattr(self, "_brief_bitte", ())))
                from PySide6.QtCore import QTimer
                nr = str(len(self.nachrichten) - 1)
                QTimer.singleShot(0, lambda: self.brief_oeffnen(nr))     # gleich das Brief-Fenster mit Vorschau (0.1.13)
            else:
                self.verlauf_zeigen()
            return
        if text.startswith("\x00mail:") or fehler.startswith("Mail-Notiz ging nicht"):
            self.laeuft = False; self.hinweis.setText(fehler)
            if text:
                from .mailnotiz import zerlegen
                from .meine_angaben import angaben, anzeigename
                self._sagen("Hier ist die Mail-Notiz. Prüfe sie und wähle, wie sie raus soll – „Senden“ drückst du im Mailprogramm bzw. in WhatsApp.",
                            mail=zerlegen(text.split(":", 1)[1], anzeigename(angaben(self.cfg)) or self.cfg.get("verfasser", "")))
            else:
                self.verlauf_zeigen()
            return
        if text.startswith("\x00entwurf:") or (fehler.startswith("Entwurf ging nicht") and not getattr(self, "_schluessel", None)):
            self.laeuft = False; self.hinweis.setText(fehler)
            if text:
                self.entwurf_fertig(text.split(":", 1)[1])
            else:
                self.verlauf_zeigen()
            return
        if self.protokoll and getattr(self, "_schluessel", None):
            ein, aus, sek = getattr(self, "_tokens", None) or (0, 0, time.time() - self._beginn)
            self.protokoll.beendet(self._schluessel, {"von": "Chat (Mac)", "art": "chat_mac", "ok": not fehler, "dauer_s": sek,
                                                      "tokens_ein": ein, "tokens_aus": aus, "fehler": fehler, "gestoppt": not self.weiter,
                                                      "je_s": (getattr(self, "_live", None) or {}).get("je_s"),
                                                      "modell": getattr(self, "_modell", None)})
            self._tokens_zuletzt = (ein, aus, sek)
            self._schluessel = None; self._tokens = None; self._live = None
        if fehler:
            self.hinweis.setText(f"Fehler: {fehler}")
        if text.strip():
            ein, aus, sek = (getattr(self, "_tokens_zuletzt", None) or getattr(self, "_tokens", None)
                             or (0, 0, time.time() - getattr(self, "_beginn", time.time())))
            self.nachrichten.append({"role": "assistant", "content": text.strip() + ("" if self.weiter else " …"),
                                     "modell": getattr(self, "_modell_name", None), "dauer_s": sek})
            erste = sum(1 for m in self.nachrichten if m["role"] == "assistant") == 1
            self.ablegen()
            engine = self.engine_holen()
            if erste and engine and self.gid:
                self.titel_von_ki(engine, self.gid, self.nachrichten[0]["content"], text.strip())
        self.laeuft = False; self._tokens_zuletzt = None; self._tokens = None
        self.senden_knopf.setText("↑"); self.senden_knopf.setToolTip("Senden"); self.plus.setEnabled(True); self.mikro.setEnabled(True); self.diktat.setEnabled(True)
        self.verlauf_zeigen()
        self.hoehe_anpassen(); self.eingabe.setFocus()

    # ---------- Antwort-Modell ----------
    WEITERE = "__laden"

    def auswahlen_fuellen(self):
        """Antwort-Modell: nur, was auf dem Mac liegt (Peter 2026-12-02), als letzter Eintrag „Weitere … laden“."""
        self.modell_wahl.blockSignals(True); self.modell_wahl.clear()
        for text, key, ok in self.modelle_info():
            self.modell_wahl.addItem(text, key)
            if not ok:
                self.modell_wahl.model().item(self.modell_wahl.count() - 1).setEnabled(False)
        self.modell_wahl.addItem("Weitere Modelle laden …", self.WEITERE)
        i = self.modell_wahl.findData(self.cfg.get("chat_modell") or "")
        self.modell_wahl.setCurrentIndex(i if i >= 0 and self.modell_wahl.model().item(i).isEnabled() else 0)
        self.modell_wahl.blockSignals(False)

    def modell_gewaehlt(self):
        if self.modell_wahl.currentData() == self.WEITERE:
            self.auswahlen_fuellen(); self.zu_modellen.emit(); return
        self.cfg["chat_modell"] = self.modell_wahl.currentData() or None; self.cfg_speichern(self.cfg)

    # ---------- Einstellungen → Chat (0.1.35) ----------
    def vorlesen_an(self) -> bool:
        return self.cfg.get("chat_vorlesen", True) is not False

    def mikro_an(self) -> bool:
        return self.cfg.get("chat_mikro", True) is not False

    def einstellungen_neu(self) -> None:
        """Nach dem Umschalten unter Einstellungen → Chat: Mikrofon-Knopf und „Vorlesen“ unter den Antworten."""
        if not self.mikro_an() and self.aufnahme:
            self.aufnahme_beenden()
        self.mikro.setVisible(self.mikro_an()); self.diktat.setVisible(self.mikro_an() and self._ist_mac())
        if not self.vorlesen_an():
            self.vorlesen_anhalten(neu_zeigen=False)
        if not self.laeuft:
            self.verlauf_zeigen(unten=False)

    # ---------- Vorlesen (feste Stimme, unter jeder Antwort) ----------
    def verweis_geklickt(self, url: QUrl):
        """Klick im Verlauf: „vorlesen:<nr>“ liest diese Antwort vor bzw. hält an, wenn sie gerade gesprochen wird."""
        if url.scheme() == "vorlage":
            self.protokoll_erstellen(url.path()); return
        if url.scheme() == "entwurf":
            if self.werkbank is not None and self.werkbank.protokolle.laden(url.path()) is None:
                self.hinweis.setText("Dieses Protokoll gibt es nicht mehr – es wurde gelöscht."); return
            self.entwurf_oeffnen.emit(url.path()); return
        if url.scheme() == "nachholen":
            self.abschrift_nachholen(); return
        if url.scheme() == "briefpdf":
            self.brief_oeffnen(url.path()); return
        if url.scheme() in ("mailsenden", "wasenden"):
            self.mailnotiz_senden(url.path(), "mail" if url.scheme() == "mailsenden" else "whatsapp"); return
        if url.scheme() != "vorlesen":
            if url.scheme() in ("http", "https"):
                QDesktopServices.openUrl(url)
            elif url.isLocalFile():                              # Treffer von „Wo liegt …?“
                from . import macos
                try:
                    if not Path(url.toLocalFile()).exists():
                        raise macos.MacFehler("Die Datei liegt dort nicht mehr (verschoben oder gelöscht).")
                    macos.im_finder_zeigen(url.toLocalFile())
                except macos.MacFehler as ex:
                    self.hinweis.setText(str(ex))
            return
        try:
            nr = int(url.path())
        except ValueError:
            return
        if self.spricht == nr:
            self.vorlesen_anhalten()
        else:
            self.vorlesen_nr(nr)

    def vorlesen_nr(self, nr: int):
        if not 0 <= nr < len(self.nachrichten) or self.nachrichten[nr]["role"] != "assistant" or not self.vorlesen_an():
            return
        self.vorlesen_anhalten(neu_zeigen=False)
        from .sprecher_wahl import fehlt, fehlt_text
        weg = fehlt("vorlesen")                         # fehlt ein Modell: gleich sagen, welches (statt still nichts)
        if weg:
            self.hinweis.setText(fehlt_text(weg))
            if not self.laeuft:
                self.verlauf_zeigen(unten=False)
            return
        self.spricht = nr; self._vorlese_lauf += 1
        self.hinweis.setText("")
        if not self.laeuft:
            self.verlauf_zeigen(unten=False)
        threading.Thread(target=self._sprechen, args=(vorlese_text(self.nachrichten[nr]["content"]), self._vorlese_lauf), daemon=True).start()

    def _afplay(self, wav: bytes, lauf: int) -> None:
        """Ein Stück abspielen (macOS afplay) — kehrt nach dem Ende zurück; angehalten → sofort."""
        if lauf != self._vorlese_lauf:
            return
        datei = neue_datei(suffix=".wav"); datei.write_bytes(wav)
        try:
            self.abspielen = subprocess.Popen(["afplay", str(datei)])
            self.abspielen.wait()
        finally:
            datei.unlink(missing_ok=True)

    def vorlesen_anhalten(self, neu_zeigen: bool = True):
        """Noch einmal geklickt (oder anderes Gespräch): Abspielen beenden, ein noch laufender Sprechauftrag wird nicht mehr abgespielt."""
        self._vorlese_lauf += 1
        if self.abspielen and self.abspielen.poll() is None:
            self.abspielen.terminate()
        war = self.spricht is not None
        self.spricht = None
        if war and neu_zeigen and not self.laeuft:
            self.verlauf_zeigen(unten=False)

    def _sprechen(self, text: str, lauf: int):
        """Satz für Satz (0.1.37): der erste Satz wird gesprochen, während der nächste schon berechnet wird — der erste Ton kommt nach
        wenigen Sekunden statt nach der ganzen Antwort. „Anhalten“ verwirft, was noch nicht gesprochen ist. In der Aktivität stehen
        Laden (falls), Zeit bis zum ersten Ton und Gesamtdauer."""
        from .vorlesen import satzweise, vorlese_stuecke
        sp = self.sprecher_holen()
        stuecke = vorlese_stuecke(text)
        weg = lambda: lauf != self._vorlese_lauf            # noqa: E731
        schluessel = f"vorlesen-mac-{lauf}"
        if self.protokoll:
            self.protokoll.begonnen(schluessel, "Chat (Mac)", "vorlesen_mac", text[:80])

        def erzeugen(stueck: str, messung: dict) -> bytes:
            wav, _sek = sp.sprechen(stueck, "de", fortschritt=lambda t: self.bote.hinweis.emit(t), zweck="vorlesen", messung=messung)
            return wav

        def abspielen(wav: bytes) -> None:
            self.bote.hinweis.emit("")
            self._afplay(wav, lauf)
        try:
            r = satzweise(stuecke, erzeugen, abspielen, abgebrochen=weg)
        except Exception as e:  # noqa: BLE001
            r = {"ok": False, "fehler": str(e), "gestoppt": False, "dauer_s": 0}
        if self.protokoll:
            self.protokoll.beendet(schluessel, {"von": "Chat (Mac)", "art": "vorlesen_mac", "ok": r["ok"], "dauer_s": r.get("dauer_s"),
                                                "fehler": r.get("fehler"), "gestoppt": r.get("gestoppt"), "laden_s": r.get("laden_s"),
                                                "erster_ton_s": r.get("erster_ton_s"), "stuecke": r.get("stuecke")})
        self.bote.vorgelesen.emit(lauf, "" if r["ok"] else r["fehler"])

    def vorgelesen(self, lauf: int, fehler: str):
        if lauf != self._vorlese_lauf:
            return
        self.spricht = None
        if fehler:
            self.hinweis.setText(f"Vorlesen fehlgeschlagen: {fehler}")
        if not self.laeuft:
            self.verlauf_zeigen(unten=False)

    # ---------- Mikrofon ----------
    def mikro_klick(self):
        if self.aufnahme:
            self.aufnahme_beenden()
        else:
            # macOS fragt einmal nach der Freigabe; ohne sie kommt nur Stille
            try:
                from PySide6.QtCore import QMicrophonePermission
                app = QApplication.instance(); erlaubnis = QMicrophonePermission()
                stand = app.checkPermission(erlaubnis)
                if stand == Qt.PermissionStatus.Undetermined:
                    app.requestPermission(erlaubnis, self, lambda *_: self.aufnahme_starten()); return
                if stand == Qt.PermissionStatus.Denied:
                    self.hinweis.setText("Das Mikrofon ist für Protokoll KI nicht freigegeben — Systemeinstellungen → Datenschutz & Sicherheit → Mikrofon."); return
            except Exception:  # noqa: BLE001 — ältere Qt ohne Rechte-Abfrage: einfach versuchen
                pass
            self.aufnahme_starten()

    @staticmethod
    def _ist_mac() -> bool:
        import sys
        return sys.platform == "darwin"

    def diktat_klick(self):
        if self.aufnahme:
            self.aufnahme_beenden()
        self._macos_diktat()

    def _macos_diktat(self) -> bool:
        """Diktat von macOS im Eingabefeld starten (0.1.8) → True, wenn es angestoßen wurde. Sonst (kein Mac, alte Qt) nimmt Whisper."""
        import sys
        if sys.platform != "darwin":
            return False
        self.eingabe.setFocus()
        try:
            from AppKit import NSApplication
            ok = NSApplication.sharedApplication().sendAction_to_from_("startDictation:", None, None)
        except Exception:  # noqa: BLE001
            ok = False
        if ok:
            self.hinweis.setText("Sprich jetzt – der Text erscheint im Feld. Fertig: 🎤-Taste (F5) noch einmal drücken oder ins Feld klicken.")
            return True
        self.hinweis.setText("Diktat von macOS ist aus – Systemeinstellungen → Tastatur → Diktat einschalten (oder unter Einstellungen → "
                             "Chat & Stimme „Whisper“ wählen).")
        return True

    def aufnahme_starten(self):
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
        geraet = QMediaDevices.defaultAudioInput()
        if geraet.isNull():
            self.hinweis.setText("Kein Mikrofon gefunden."); return
        fmt = QAudioFormat(); fmt.setSampleRate(16000); fmt.setChannelCount(1); fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if not geraet.isFormatSupported(fmt):
            fmt = geraet.preferredFormat()
        quelle = QAudioSource(geraet, fmt, self); daten = bytearray()
        io = quelle.start()
        io.readyRead.connect(lambda: daten.extend(io.readAll().data()))
        self.aufnahme = (quelle, io, daten, fmt, time.time())
        self.mikro.setText("■"); self.mikro.setIcon(QIcon()); self.mikro.setObjectName("rot"); self.mikro.setToolTip("Aufnahme beenden"); self.stil(True)
        self.eingabe.hide(); self.aufnahme_text.show(); self.aufnahme_zeit(); self.uhr.start(250)
        self.hinweis.setText("Fertig gesprochen? Auf ■ klicken. Erkannt wird auf diesem Mac (Whisper); der Text kommt zum Prüfen ins Feld.")

    def aufnahme_zeit(self):
        if self.aufnahme:
            s = int(time.time() - self.aufnahme[4])
            self.aufnahme_text.setText(f"<span style='color:{farbe('rot')}'>●</span> Aufnahme {s} s — sprich deine Frage")
            if s >= 120:
                self.aufnahme_beenden()

    def aufnahme_beenden(self):
        quelle, io, daten, fmt, _ = self.aufnahme
        try:
            daten.extend(io.readAll().data())
        except Exception:  # noqa: BLE001
            pass
        quelle.stop(); self.uhr.stop(); self.aufnahme = None
        self.mikro.setText(""); self.mikro.setIcon(symbol("mikro_genau", "leise", 18)); self.mikro.setObjectName("")
        self.mikro.setToolTip("Genau diktieren (Whisper auf diesem Mac): antippen, sprechen, ■ zum Beenden – für längere oder schwierige Texte"); self.stil(False)
        from PySide6.QtMultimedia import QAudioFormat
        gleit = fmt.sampleFormat() == QAudioFormat.SampleFormat.Float
        wav = wav_aus_pcm(bytes(daten), fmt.sampleRate(), fmt.channelCount(), gleit)
        if len(wav) < 44 + fmt.sampleRate():          # unter ~0,5 s: nichts zu erkennen
            self.eingabe.show(); self.aufnahme_text.hide(); self.hinweis.setText(""); return
        self.aufnahme_text.setText("erkenne Sprache …"); self.mikro.setEnabled(False); self.senden_knopf.setEnabled(False)
        threading.Thread(target=self._erkennen, args=(wav,), daemon=True).start()

    def _erkennen(self, wav: bytes):
        try:
            text = self.hoerer_holen().hoeren(wav, "de", fortschritt=lambda t: self.bote.hinweis.emit(t))
            self.bote.erkannt.emit(text, "")
        except Exception as e:  # noqa: BLE001
            self.bote.erkannt.emit("", str(e))

    def erkannt(self, text: str, fehler: str):
        self.aufnahme_text.hide(); self.eingabe.show(); self.mikro.setEnabled(True)
        self.hinweis.setText(f"Fehler bei der Spracherkennung: {fehler}" if fehler else "")
        if text.strip():
            alt = self.eingabe.toPlainText().strip()
            self.eingabe.setPlainText(f"{alt} {text.strip()}" if alt else text.strip())
            c = self.eingabe.textCursor(); c.movePosition(c.MoveOperation.End); self.eingabe.setTextCursor(c)
        self.hoehe_anpassen(); self.eingabe.setFocus()


    # ---------- Protokoll KI: Absichten, Aufnahme, Protokoll ----------
    def _sagen(self, text: str, **mehr) -> None:
        self.nachrichten.append({"role": "assistant", "content": text, "app": True, **mehr}); self.ablegen(); self.verlauf_zeigen()

    def absicht_behandeln(self, text: str) -> bool:
        """Bitten, die die App selbst erledigt (statt das Modell zu fragen) → True, wenn erledigt."""
        from . import brief as brief_mod
        if getattr(self, "_brief_wartet", None) is not None:
            # 0.1.13: die App hatte nach der Anschrift gefragt — diese Antwort IST die Anschrift, dann schreibt die KI den Brief
            bitte = self._brief_wartet; self._brief_wartet = None
            klein = text.strip().lower().rstrip(".!")
            if klein in ("abbrechen", "abbruch", "nein", "stopp", "doch nicht"):
                self.nachrichten.append({"role": "user", "content": text}); self.eingabe.clear(); self.ablegen()
                self._sagen("Gut, kein Brief."); return True
            art = absicht.erkennen(text)["art"]
            # 0.1.14 (22.12.): Knopf „Brief schreiben“ bzw. „ohne Anschrift“ statt einer Anschrift → Brief OHNE Anschrift schreiben
            # (vorher wurde „Brief schreiben“ als Anschrift genommen → leerer Brief). Eine andere Bitte an die App → Frage verwerfen.
            if art == "brief" and not brief_mod.hat_anschrift(text) or klein in ("ohne anschrift", "keine anschrift", "weiß nicht",
                                                                            "weiss nicht", "egal", "später", "spaeter", "weiter"):
                self.nachrichten.append({"role": "user", "content": text}); self.eingabe.clear(); self.ablegen()
                self.brief_erstellen(bitte, anschrift_da=True); return True
            if art != "chat":
                return self.absicht_behandeln(text)
            if text.rstrip().endswith("?") and not brief_mod.hat_anschrift(text):
                return False                   # eine Frage statt der Anschrift → normaler Chat, der Brief wartet nicht mehr
            self.nachrichten.append({"role": "user", "content": text}); self.eingabe.clear(); self.ablegen()
            self.brief_erstellen(f"{bitte}\nAnschrift des Empfängers:\n{text}", anschrift_da=True); return True
        a = absicht.erkennen(text)
        if a["art"] == "chat":
            return False
        self.nachrichten.append({"role": "user", "content": text}); self.eingabe.clear(); self.ablegen()
        if a["art"] == "mailnotiz":
            self.mailnotiz_erstellen(text); return True
        if a["art"] == "brief":
            self.brief_erstellen(text); return True
        if a["art"] == "protokoll":
            if self.werkbank is None:
                self._sagen("Protokolle sind hier nicht verfügbar."); return True
            if not self.notizen():
                self._sagen("Dafür brauche ich eine Besprechung: nimm sie auf („● Aufnehmen“) oder füge deine Notizen hier ein. "
                            "Dann sag einfach „Protokoll erstellen“."); return True
            from .vorlagen import VORGABE, vorlage_aus_bitte
            alle = self.werkbank.vorlagen.alle()
            vid = vorlage_aus_bitte(text, alle)
            if vid:
                self.protokoll_erstellen(vid, bitte=text)    # die Bitte steht schon im Verlauf (keine zweite Blase „Besprechungsprotokoll“)
            else:
                self._sagen("Welche Vorlage soll ich nehmen?", wahl=[(v["id"], v["name"], v["id"] == VORGABE) for v in alle])
            return True
        if a["art"] == "versenden":
            p = self._letztes_protokoll()
            if not p:
                self._sagen("Ich finde noch kein Protokoll. Erst eines erstellen und freigeben.")
            elif p["stand"] != "freigegeben":
                self._sagen("Das Protokoll ist noch nicht freigegeben. Erst prüfen und freigeben – dann bereite ich Mail oder WhatsApp vor.")
            else:
                self._sagen(f"Ich bereite {'WhatsApp' if a['weg'] == 'whatsapp' else 'die Mail'} für „{p['titel']}“ vor.")
                self.versand_oeffnen.emit(p["id"], a["weg"])
            return True
        abl = self.ablage_holen() if self.ablage_holen else None
        if abl is None:
            self._sagen("Die Ablage ist noch nicht eingerichtet (Seite „Ablage“)."); return True
        from . import ablage as ab
        if a["art"] == "eingang":
            self._sagen(ab.heute_text(abl.z.verlauf(), abl.z.vorschlaege()))
            return True
        from .ablage_dienst import pfad_aufloesen
        treffer = ab.suchen(a.get("begriff", ""), abl.z.verlauf(), pfad_aufloesen(abl.z.einstellung()["ziel_basis"]))
        if not treffer:
            # noch nicht abgelegt, aber unter „Zu prüfen“? (0.1.14, Durchsicht 22.12.: sonst hieß es „nichts gefunden“, obwohl die Datei da war)
            woerter = [ab.falten(w) for w in re.split(r"[\s_\-]+", a.get("begriff", "")) if len(w) > 2]
            woerter = [w for w in woerter if w not in ("von", "vom", "der", "die", "das", "den", "dem", "des", "fuer", "aus", "mit", "und")]
            wartet = [v for v in abl.z.vorschlaege() if woerter and all(w in ab.falten(" ".join(
                [Path(v.get("datei", "")).name, v.get("name", ""), v.get("ziel", "")] + [str(x) for x in (v.get("erkennung") or {}).values()]))
                for w in woerter)]
            if wartet:
                self._sagen(f"Noch nicht abgelegt – wartet unter Ablage → Zu prüfen:\n"
                            + "\n".join(f"- {Path(v.get('datei', '')).name} → {v.get('ziel') or '?'}" for v in wartet[:8]))
            else:
                self._sagen(f"Zu „{a.get('begriff', '')}“ habe ich in der Ablage nichts gefunden.")
        else:
            # 0.1.14: jeder Treffer ist ein Verweis „im Finder zeigen“ (vorher nur Text — die Datei war nicht zu erreichen)
            def zeile(t):
                ort = f"{t['ziel']}/{t['name']}" if t["ziel"] not in ("", ".") else t["name"]
                ort = ort.replace("[", "(").replace("]", ")")
                return f"- [{ort}]({QUrl.fromLocalFile(t['pfad']).toString(QUrl.FullyEncoded)})" + (f" ({t['hinweis']})" if t["hinweis"] else "")
            self._sagen("Gefunden (Klick zeigt die Datei im Finder):\n" + "\n".join(zeile(t) for t in treffer))
        return True

    def mailnotiz_erstellen(self, bitte: str):
        """Mail-Notiz (Peter 17.12., Variante 1): die KI schreibt aus Abschrift bzw. Gespräch eine kurze Mail mit Betreff."""
        from . import mailnotiz
        engine = self.engine_holen()
        if not engine or (not engine.bereit() and not modelle.auf_dem_mac(f"llm:{engine.modell_key}")):
            self._sagen("Dafür brauche ich das Modell – es liegt noch nicht auf diesem Mac (Einstellungen → Allgemein → Modelle)."); return
        if not mailnotiz.quelle(self.nachrichten, bitte) and len(bitte) < 60:
            self._sagen("Worum soll es in der Mail gehen? Schreib ein paar Stichworte oder nimm eine Besprechung auf („● Aufnehmen“) – "
                        "dann sag „Mail-Notiz erstellen“."); return
        nachr = mailnotiz.auftrag(self.nachrichten[:-1], bitte)
        self.laeuft = True; self.hinweis.setText("Die KI auf diesem Mac schreibt die Mail …"); self.verlauf_zeigen("")

        def los():
            try:
                if not engine.bereit():
                    self.bote.hinweis.emit(f"{engine.modell_name} wird gestartet …")
                    engine.starten(fortschritt=lambda t, _p: self.bote.hinweis.emit(t))
                    self.bote.hinweis.emit("Die KI auf diesem Mac schreibt die Mail …")
                antwort, _ein, _aus = engine.chat(nachr, 700, 0.3, lambda t: (self.bote.text.emit(t), True)[1])
                self.bote.fertig.emit("\x00mail:" + antwort, "")
            except Exception as ex:  # noqa: BLE001
                self.bote.fertig.emit("", f"Mail-Notiz ging nicht: {ex}")
        threading.Thread(target=los, daemon=True).start()

    def brief_erstellen(self, bitte: str, anschrift_da: bool = False):
        """Brief auf Briefpapier (Frage des Chefs, Peter 21.12.): die KI schreibt Anschrift, Betreff und Text aus Gespräch bzw. Abschrift."""
        from . import brief, mailnotiz
        engine = self.engine_holen()
        if not engine or (not engine.bereit() and not modelle.auf_dem_mac(f"llm:{engine.modell_key}")):
            self._sagen("Dafür brauche ich das Modell – es liegt noch nicht auf diesem Mac (Einstellungen → Allgemein → Modelle)."); return
        q = mailnotiz.quelle(self.nachrichten, bitte)
        if not q and len(bitte.split()) <= 5:
            self._sagen("An wen geht der Brief und worum geht es? Schreib ein paar Stichworte (Empfänger mit Anschrift, Anliegen) – "
                        "dann sag „Brief schreiben“."); return
        if not anschrift_da and not brief.hat_anschrift(q + "\n" + bitte):
            # Ablauf (0.1.13): fehlt die Anschrift, zuerst danach fragen — dann schreibt die KI, dann öffnet das Brief-Fenster
            self._brief_wartet = bitte
            self._sagen("An welche Anschrift geht der Brief? Schreib sie hier hinein (Firma oder Name, Straße und Hausnummer, PLZ und Ort) "
                        "oder schreib „ohne Anschrift“. Den Rest habe ich schon."); return
        nachr = brief.auftrag(q, bitte)
        self._brief_bitte = (bitte, q if len(q) <= 1500 else "")      # für Anrede und Gruß danach (brief.nachbessern)
        self.laeuft = True; self.hinweis.setText("Die KI auf diesem Mac schreibt den Brief …"); self.verlauf_zeigen("")

        def los():
            try:
                if not engine.bereit():
                    self.bote.hinweis.emit(f"{engine.modell_name} wird gestartet …")
                    engine.starten(fortschritt=lambda t, _p: self.bote.hinweis.emit(t))
                    self.bote.hinweis.emit("Die KI auf diesem Mac schreibt den Brief …")
                antwort, _ein, _aus = engine.chat(nachr, 1200, 0.3, lambda t: (self.bote.text.emit(t), True)[1])
                self.bote.fertig.emit("\x00brief:" + antwort, "")
            except Exception as ex:  # noqa: BLE001
                self.bote.fertig.emit("", f"Brief ging nicht: {ex}")
        threading.Thread(target=los, daemon=True).start()

    def brief_oeffnen(self, nr: str):
        try:
            i = int(nr); b = self.nachrichten[i]["brief"]
        except (ValueError, IndexError, KeyError):
            return
        from .brief_dialog import BriefDialog
        d = BriefDialog(self, b, self.cfg)
        d.exec()
        if d.geaendert:
            self.nachrichten[i]["brief"] = d.brief; self.ablegen(); self.verlauf_zeigen(unten=False)

    def mailnotiz_senden(self, nr: str, weg: str):
        try:
            m = self.nachrichten[int(nr)]["mail"]
        except (ValueError, IndexError, KeyError):
            return
        from .mailnotiz_dialog import MailNotizDialog
        kontakte = self.werkbank.namen.kontakte() if self.werkbank else {}
        MailNotizDialog(self, m.get("betreff", ""), m.get("text", ""), kontakte, weg, self.cfg.get("mail_programm", "auto")).exec()

    def notizen(self) -> str:
        """Die jüngste Abschrift im Gespräch, sonst längere eigene Notizen (eingefügter Text), sonst das, was der Nutzer im Chat
        geschrieben hat (Peter 18.12.: „Protokoll erstellen“ nach einem Chat ging nicht, die Mail-Notiz schon) — ohne die Bitten an
        die App selbst und ohne die Antworten der KI (dort stehen ihre Deutungen, nicht die Angaben)."""
        start = 0
        for i in range(len(self.nachrichten) - 1, -1, -1):
            if self.nachrichten[i]["role"] == "user" and self.nachrichten[i].get("abschrift"):
                start = i
                break
        teile = []
        for m in self.nachrichten[start:]:
            if m["role"] != "user" or m.get("anhang"):
                continue
            t = m["content"].strip()
            if m.get("abschrift"):
                teile.append("Abschrift:\n" + t); continue
            if m.get("aktion") in ("protokoll_aendern", "mail_aendern", "mail_neu"):
                continue                               # Änderungswünsche an Dokumente sind kein Inhalt
            if len(t) < 20 or (not m.get("aktion") and absicht.erkennen(t)["art"] != "chat"):
                continue                               # „Protokoll erstellen“, „Besprechungsprotokoll“ …
            teile.append(t)
        return "\n\n".join(teile)

    def _letztes_protokoll(self):
        ids = [m["entwurf"]["id"] for m in self.nachrichten if m.get("entwurf")]
        for pid in reversed(ids):
            p = self.werkbank.protokolle.laden(pid) if self.werkbank else None
            if p:
                return p
        l = self.werkbank.protokolle.liste("") if self.werkbank else []
        return l[0] if l else None

    def protokoll_erstellen(self, vid: str, bitte: str | None = None):
        if self.laeuft:
            return
        v = self.werkbank.vorlagen.holen(vid)
        if bitte is None and not any(m.get("role") == "user" and m.get("content") == v["name"] for m in self.nachrichten[-1:]):
            self.nachrichten.append({"role": "user", "content": v["name"]}); self.ablegen()
        text = self.notizen()
        self.laeuft = True; self.hinweis.setText("Die KI auf diesem Mac schreibt den Entwurf …"); self.verlauf_zeigen("")

        def los():
            try:
                eng = self.engine_holen()
                if eng and not eng.bereit():
                    self.bote.hinweis.emit(f"{eng.modell_name} wird gestartet …")
                    eng.starten(fortschritt=lambda t, _p: self.bote.hinweis.emit(t))
                p = self.werkbank.entwurf(vid, text, teilnehmer=self.cfg.get("letzte_teilnehmer") or [])
                self.bote.fertig.emit("\x00entwurf:" + p["id"], "")
            except Exception as ex:  # noqa: BLE001
                self.bote.fertig.emit("", f"Entwurf ging nicht: {ex}")
        threading.Thread(target=los, daemon=True).start()

    def entwurf_fertig(self, pid: str, geaendert: bool = False):
        from .dokument_ki import blatt_markdown
        from .entwurf import zusammenfassung
        p = self.werkbank.protokolle.laden(pid)
        v = self.werkbank.vorlagen.holen(p["vorlage"])
        n = len(self.werkbank.luecken(p))
        satz = ("Eine Stelle fehlt noch, sie ist markiert." if n == 1 else
                f"{n} Stellen fehlen noch, die sind markiert." if n else "Alles ausgefüllt.")
        kopf = (f"Geändert. {satz}" if geaendert else f"Fertig – nach der Vorlage „{v['name']}“. {satz}")
        self._sagen(f"{kopf} Sag mir einfach, was ich ändern oder ergänzen soll – oder öffne den Entwurf zum Freigeben.\n\n"
                    + blatt_markdown(p["blatt"], v),
                    entwurf={"id": pid, "vorlage": v["name"], "titel": p["titel"], "karte": zusammenfassung(p["blatt"], v, n)})

    # ---------- Dokumente wie bei Claude: die KI entscheidet (Peter 18.12.) ----------
    def _offener_entwurf(self):
        p = self._letztes_protokoll() if self.werkbank else None
        ids = {m["entwurf"]["id"] for m in self.nachrichten if m.get("entwurf")}
        return p if p and p["id"] in ids and p.get("stand") == "entwurf" else None

    def _letzte_mail(self):
        for i in range(len(self.nachrichten) - 1, -1, -1):
            if self.nachrichten[i].get("mail"):
                return i, self.nachrichten[i]["mail"]
        return None, None

    def dokument_pruefen(self, text: str) -> bool:
        """Sieht die Nachricht nach Protokoll/Mail oder einer Änderung daran aus, fragt die App die KI, was gemeint ist (im
        Hintergrund). → True, wenn das übernommen wurde; sonst antwortet die KI ganz normal."""
        from . import dokument_ki
        p = self._offener_entwurf()
        _i, mail = self._letzte_mail()
        if self.werkbank is None or not dokument_ki.kandidat(text, bool(p), bool(mail)):
            return False
        engine = self.engine_holen()
        if not engine or (not engine.bereit() and not modelle.auf_dem_mac(f"llm:{engine.modell_key}")):
            return False
        self.nachrichten.append({"role": "user", "content": text}); self.eingabe.clear(); self.ablegen()
        self.laeuft = True; self.hinweis.setText("Einen Moment …"); self.verlauf_zeigen("")
        vorlagen = self.werkbank.vorlagen.alle()
        system = dokument_ki.frage(p["titel"] if p else "", (mail or {}).get("betreff", "") or ("Mail" if mail else ""), vorlagen)

        def los():
            try:
                if not engine.bereit():
                    self.bote.hinweis.emit(f"{engine.modell_name} wird gestartet …")
                    engine.starten(fortschritt=lambda t, _p: self.bote.hinweis.emit(t))
                antwort = engine.json_fragen(system, text[:2000], max_tokens=60)
            except Exception:  # noqa: BLE001 — dann entscheiden die Regeln
                antwort = ""
            d = dokument_ki.lesen(antwort, text, bool(p), bool(mail), vorlagen)
            self.bote.fertig.emit("\x00auftrag:" + json.dumps({**d, "text": text}), "")
        threading.Thread(target=los, daemon=True).start()
        return True

    def auftrag_ausfuehren(self, d: dict):
        from .vorlagen import VORGABE, vorlage_aus_bitte
        text, a = d.get("text", ""), d.get("aktion")
        self.nachrichten[-1]["aktion"] = a
        if a == "protokoll_neu":
            vid = d.get("vorlage") or vorlage_aus_bitte(text, self.werkbank.vorlagen.alle()) or VORGABE
            self.protokoll_erstellen(vid, bitte=text)
        elif a == "protokoll_aendern":
            self.protokoll_ki_aendern(text)
        elif a == "mail_neu":
            self.mailnotiz_erstellen(text)
        elif a == "mail_aendern":
            self.mail_ki_aendern(text)
        else:                                          # normaler Chat: die Nachricht geht an die KI wie immer
            self.nachrichten.pop(); self.ablegen()
            self.eingabe.setPlainText(text); self._nur_chat = True; self.senden()

    def protokoll_ki_aendern(self, anweisung: str):
        p = self._offener_entwurf()
        if not p:
            self._sagen("Ich finde keinen offenen Entwurf zum Ändern."); return
        self.laeuft = True; self.hinweis.setText("Die KI auf diesem Mac ändert den Entwurf …"); self.verlauf_zeigen("")

        def los():
            try:
                q = self.werkbank.ki_aendern(p["id"], anweisung)
                self.bote.fertig.emit("\x00geaendert:" + q["id"], "")
            except Exception as ex:  # noqa: BLE001
                self.bote.fertig.emit("", f"Ändern ging nicht: {ex}")
        threading.Thread(target=los, daemon=True).start()

    def mail_ki_aendern(self, anweisung: str):
        from . import dokument_ki, mailnotiz
        _i, mail = self._letzte_mail()
        engine = self.engine_holen()
        if not mail or not engine:
            self._sagen("Ich finde keine Mail-Notiz zum Ändern."); return
        nachr = dokument_ki.mail_aendern_auftrag(mailnotiz.auftrag([], "")[0]["content"], mail, anweisung)
        self.laeuft = True; self.hinweis.setText("Die KI auf diesem Mac ändert die Mail …"); self.verlauf_zeigen("")

        def los():
            try:
                antwort, _e, _a = engine.chat(nachr, 700, 0.3, lambda t: (self.bote.text.emit(t), True)[1])
                self.bote.fertig.emit("\x00mail:" + antwort, "")
            except Exception as ex:  # noqa: BLE001
                self.bote.fertig.emit("", f"Mail-Notiz ging nicht: {ex}")
        threading.Thread(target=los, daemon=True).start()

    def aufnahme_fragen(self):
        if self.laeuft or self.aufnahme_karte.laeuft():
            return
        if self.aufnahme_bauen is None:
            self.hinweis.setText("Aufnahme ist hier nicht verfügbar."); return
        self.aufnahme_karte.vorbereiten(self.aufnahme_bauen(), self.hoerer_holen); self.aufnahme_karte.show()
        self.aufn_knopf.setEnabled(False)

    def _aufnahme_laeuft(self):
        self.hinweis.setText("")

    TONDATEIEN = (".m4a", ".mp3", ".wav", ".aac", ".caf")

    def tondatei_abschreiben(self, pfad) -> None:
        """Tondatei (0.1.10, Peter 19.12.: über die Fläche in der Seitenleiste) → Whisper → Abschrift im Chat, danach „Protokoll erstellen“.
        Gleicher Weg wie die Aufnahme: umwandeln (afconvert), abschreiben, Ton danach löschen (das Original bleibt, wo es war)."""
        import threading
        import wave
        from pathlib import Path
        from .aufnahme import QUELLEN, dauer_text as dt, tondatei_wav
        pfad = Path(pfad)
        if self.werkbank is None or not self.hoerer_holen:
            self.hinweis.setText("Abschreiben geht hier nicht (Whisper ist nicht eingerichtet)."); return
        self.aufn_knopf.setEnabled(False)
        self.hinweis.setText(f"„{pfad.name}“ wird umgewandelt und abgeschrieben (Whisper, auf diesem Mac) …")

        def los():
            from .abschrift import abschreiben
            try:
                ordner = Path(self.werkbank.ordner) / "aufnahmen"; ordner.mkdir(parents=True, exist_ok=True)
                wav = tondatei_wav(pfad, ordner / (pfad.stem + ".wav"))
                with wave.open(str(wav), "rb") as w:
                    sek = w.getnframes() / max(1, w.getframerate())
                text = abschreiben(wav, self.hoerer_holen().hoeren_datei, "de", lambda t: self.bote.hinweis.emit(t))
                self.bote.abschrift.emit(text, dt(sek), QUELLEN["datei"], "" if text.strip() else "In der Tondatei wurde keine Sprache erkannt.")
            except Exception as ex:  # noqa: BLE001
                self.bote.abschrift.emit("", "", "", f"Tondatei: {ex}")
        threading.Thread(target=los, daemon=True).start()

    # ---------- Abschrift nachholen (0.1.14, Durchsicht 22.12.) ----------
    # Scheitert die Abschrift (z. B. Whisper noch nicht geladen), bleibt der Ton im Ordner „aufnahmen“ liegen — versprochen war
    # „Abschrift nachholen“, gebaut war es nicht: die Besprechung war für die Nutzerin verloren. Jetzt: Verweis im Chat und unten im Hinweis.
    def offene_aufnahmen(self, min_alter: float = 30) -> list:
        """Aufnahmen ohne Abschrift (neueste zuerst) — ohne solche, in die gerade noch geschrieben wird (Aufnahme in der App oder im Browser)."""
        if self.werkbank is None or self.aufnahme_karte.laeuft() or getattr(self, "_holt_nach", False):
            return []
        from .abschrift import offene
        jetzt = time.time()
        raus = []
        for p in offene(Path(self.werkbank.ordner) / "aufnahmen"):
            try:
                if jetzt - p.stat().st_mtime >= min_alter and p.stat().st_size > 44:
                    raus.append(p)
            except OSError:
                pass
        return sorted(raus, key=lambda p: p.stat().st_mtime, reverse=True)

    def nachholen_anbieten(self) -> None:
        n = len(self.offene_aufnahmen())
        if n and not self.laeuft:
            self.hinweis.setText(f"<a href='nachholen:'>{n} Aufnahme{'n' if n != 1 else ''} ohne Abschrift – jetzt abschreiben</a>")

    def abschrift_nachholen(self) -> None:
        import wave
        offen = self.offene_aufnahmen(min_alter=5)
        if not offen:
            self.hinweis.setText("Keine Aufnahme ohne Abschrift."); return
        if self.laeuft or self.aufnahme or self.aufnahme_karte.laeuft():
            self.hinweis.setText("Erst die laufende Antwort bzw. Aufnahme beenden."); return
        wav = offen[0]
        self._holt_nach = True; self.aufn_knopf.setEnabled(False)
        self.hinweis.setText(f"Die Aufnahme vom {time.strftime('%d.%m. %H:%M', time.localtime(wav.stat().st_mtime))} wird abgeschrieben "
                             "(Whisper, auf diesem Mac) …")

        def los():
            from .abschrift import abschreiben
            from .aufnahme import dauer_text as dt
            try:
                with wave.open(str(wav), "rb") as w:
                    sek = w.getnframes() / max(1, w.getframerate())
                text = abschreiben(wav, self.hoerer_holen().hoeren_datei, "de", lambda t: self.bote.hinweis.emit(t))
                self.bote.abschrift.emit(text, dt(sek), "nachgeholt", "" if text.strip() else "In der Aufnahme wurde keine Sprache erkannt.")
            except Exception as ex:  # noqa: BLE001
                self.bote.abschrift.emit("", "", "", f"Abschrift ging nicht: {ex} — die Aufnahme bleibt auf diesem Mac.")
        threading.Thread(target=los, daemon=True).start()

    def _abschrift_fertig(self, text: str, dauer: str, quelle: str, fehler: str):
        self.aufnahme_karte.hide(); self.aufn_knopf.setEnabled(True); self._holt_nach = False
        if fehler:
            self.hinweis.setText(fehler)
            n = len(self.offene_aufnahmen(min_alter=0)) if "Abschrift ging nicht" in fehler or "Whisper" in fehler else 0
            if n:
                self._sagen(f"Die Abschrift hat nicht geklappt: {fehler}\n\nDie Aufnahme ist nicht verloren – sie liegt noch auf diesem Mac. "
                            "Sobald die Spracherkennung bereitsteht (Einstellungen → Allgemein → Modelle → Whisper): "
                            "[Abschrift jetzt nachholen](nachholen:)")
            return
        self.hinweis.setText("")                  # „… wird abgeschrieben“ ist erledigt
        self.nachrichten.append({"role": "user", "content": text, "abschrift": True, "dauer": dauer, "quelle": quelle})
        self._sagen("Abschrift fertig (Whisper, auf diesem Mac). Sag „Protokoll erstellen“, wenn du ein Protokoll willst – oder frag "
                    "mich etwas dazu.")
