# Protokoll KI — freie KI auf dem Mac

Eine eigenständige Mac-App (keine Verbindung zu KAI): **KI-Chat**, der zusätzlich **Protokolle** schreibt, eine **Ablage wie Hazel**
für Eingangsordner und **Scannen** mit iPhone oder Handy. Alles rechnet auf diesem Mac. Ins Internet geht die App nur, wenn unter
*Einstellungen → Allgemein → Modelle auf diesem Mac* ausdrücklich ein Modell geladen wird.

Grundlage: die Mac-App „KAI KI“ (Modelle mit fester Version und Prüfsumme, llama.cpp, Whisper, feste Vorlese-Stimme, Netzwache,
Aussehen, Autostart, Browser-Zugang). Alles, was mit KAI zu tun hatte (Kopplung, Aufträge, Training, Aufräumen/Postfach), ist entfernt.

## Installieren
1. Release laden: <https://github.com/surfer2005/protokoll-ki/releases/latest> → `Protokoll-KI-macOS-….dmg` (oder `.zip`).
2. „Protokoll KI“ in *Programme* ziehen. Die App ist **nicht bei Apple signiert**: beim ersten Öffnen **Rechtsklick → Öffnen**
   (bzw. *Systemeinstellungen → Datenschutz & Sicherheit → „Trotzdem öffnen“*).
3. *Einstellungen → Allgemein → Modelle auf diesem Mac*: das Antwortmodell (Vorgabe Qwen3.5 9B, ca. 6,6 GB) und **Whisper** (Abschrift)
   laden; für „Vorlesen“ zusätzlich Qwen3-TTS.
4. *Einstellungen → Protokolle*: deinen Namen (für den Stempel), Briefpapier (Logo, Firma, Farbe, Fußzeile) und den Speicherort.

Voraussetzung: Mac mit Apple-Chip (M1–M4), macOS 13 oder neuer (Ton des Macs aufnehmen braucht ScreenCaptureKit).

## Was die App kann
- **Chat** mit Gesprächsliste (suchen, umbenennen, löschen) und „Vorlesen“ unter jeder Antwort (feste Männerstimme).
  Im Chat auch: „Protokoll erstellen“, „Was ist heute reingekommen?“, „Wo liegt …?“, „schick das Protokoll (per WhatsApp)“.
  Dokumente wie bei Claude: „Erstell mir ein Besprechungsprotokoll mit Teilnehmer …, Thema A …“ → Entwurf direkt im Chat; danach
  „Bei Thema A ist Herr Weber verantwortlich, ergänze Thema C …“ → derselbe Entwurf wird geändert (bis zur Freigabe). Ebenso
  „Schreib daraus eine Mail“ / „Mach sie kürzer“. Was gemeint ist, entscheidet die KI (`dokument_ki.py`), feste Regeln als Rückfall.
- **Aufnahme**: nur Mikrofon oder Mikrofon + Ton des Macs (Teams, Zoom …). Vor „Ton des Macs“ Pflicht-Bestätigung
  „Alle Teilnehmer wurden informiert und sind einverstanden“ (§ 201 StGB). Abschrift mit Whisper; **der Ton wird danach gelöscht**.
- **Protokolle** nach Vorlage (Besprechungsprotokoll · Telefonnotiz · Begehung / Abnahme, eigene Vorlagen als Datei weitergebbar).
  Was die KI nicht verstanden hat, steht gelb als „? – bitte ergänzen“. **Freigeben** geht erst, wenn alles ausgefüllt ist; danach
  Stempel „FREIGEGEBEN · Datum · Name“, das Protokoll ist gesperrt, PDF und Word liegen im Speicherort (Mac, Netzlaufwerk,
  iCloud- oder OneDrive-Ordner).
- **Versenden**: fertige Mail in Apple Mail bzw. Outlook mit Anhang öffnen oder WhatsApp am Mac mit Text (PDF in der Zwischenablage,
  ⌘V im Chat) — **gesendet wird nie von der App**, „Senden“ drückst du. Empfänger aus Teilnehmern/Namensliste, Textvorschlag förmlich,
  kollegial oder kurz, Versand-Vermerk am Protokoll.
- **Namen**: Name, Funktion, E-Mail, Handy; Übernahme aus Excel/CSV.
- **Ablage wie Hazel**: Eingangsordner beobachten (Ereignisse, kein Takt), PDFs/Bilder lesen (PDF-Text, sonst Apples Texterkennung),
  Art/Absender/Datum/Nummer/Betrag erkennen, nach Muster umbenennen, in Zielordner legen. Je Eingang „Automatisch ablegen“
  (aus = Testbetrieb, nur Vorschläge; an = ab 80 % selbst), Kopie oder Verschieben, sofort oder nur nachts (22–6 Uhr).
  Seite Ablage: Zu prüfen · Verlauf mit Rückgängig · Regeln (gehen vor der KI) · Protokoll (was Fenster und Hintergrund getan haben). Eingangsordner einrichten unter Einstellungen → Ablage (0.1.7). Die feste Männerstimme liegt der App bei (kein Stimmentwurf mehr nötig).
- **0.1.8:** Mails ablegen (ins Fenster ziehen oder „Markierte Mail ablegen“ aus Apple Mail/Outlook → Mail als PDF, jeder Anhang einzeln) ·
  Fristen (KI liest Zahlungsziele/Fristen, Reiter „Fristen“, Mitteilung eine Woche vorher, „In Kalender“) · Mitteilung bei neuen „Zu prüfen“ ·
  Suche im Inhalt · zwei Mikrofone im Chat (🎤 schnell = Diktat von macOS, 🎤 mit Wellen = Whisper) · Einrichtung beim ersten Start ·
  Seite „So geht's“ · „Nach neuer Version suchen“ (Einstellungen → Allgemein, lädt, prüft die Prüfsumme, ersetzt die App, startet neu) ·
  Besprechung im Browser aufnehmen (Heimnetz mit HTTPS → Protokolle, Mikrofon des Geräts, Stücke alle 20 s an den Mac, Whisper schreibt ab).
- **Hintergrunddienst** (wie HazelHelper): startet beim Anmelden ohne Fenster, Symbol in der Menüleiste (Stand, Pausieren, Ablage,
  Scannen). Getrennt davon: „Protokoll KI beim Anmelden öffnen“. Das Modell lädt der Dienst nur, wenn eine Datei kommt.
- **Scannen**: „iPhone als Scanner verwenden“ (Integrationskamera) und für Kollegen die Handy-Scan-Seite über den Browser-Zugang
  (Kanten finden, Zuschnitt mit ziehbaren Ecken, Drehen/Helligkeit/Kontrast/SW — wie der Beleg-Scanner in KAI; mehrere Seiten = ein PDF
  im Eingang „Handy-Scans“, durchsuchbar über Apples Texterkennung).
- **Browser-Zugang** im Firmennetz: HTTPS mit eigenem Zertifikat (QR-Profil fürs iPhone, Zertifikat für Windows), Port wählbar,
  Schalter „Anmeldung mit Benutzer und Kennwort“ (an = Benutzer je Person, jeder sieht nur Eigenes; aus = ohne Anmeldung, alle sehen
  alles). Im Browser: Chat, Protokolle (Entwurf aus Notizen, Lücken füllen, freigeben, PDF laden), Scannen.
- **Einstellungen**: Protokolle · Chat & Stimme · Browser-Zugang · Allgemein (Sprache DE/EN, Hell/Wie macOS/Dunkel, Modelle laden/
  entfernen mit Prüfung, Verbindungen nach außen).

## Datenschutz und Netz
- Daten: `~/Library/Application Support/Protokoll-KI/` (Einstellungen, Protokolle, Gespräche, Ablage-Zustand, Modelle).
- Jede ausgehende Verbindung wird protokolliert (`verbindungen/verbindungen.jsonl`) und unter *Einstellungen → Allgemein* angezeigt;
  erlaubt sind lokales Netz und ausdrücklich ausgelöste Vorgänge (Laden von Modellen). Nichts wird verhindert — nachweisbar.
- Modelle und llama.cpp: feste Revision + SHA-256 (`protokoll_ki/pruefung.py`); weicht eine Datei ab, startet sie nicht.
- OpenCV.js 4.9.0 für den Handy-Scan liegt in der App (`protokoll_ki/web/`, Apache 2.0, Prüfsumme in `scanner_dateien.py`).

## Freigaben, die macOS beim ersten Mal fragt
Mikrofon · „Bildschirm- und Systemaudioaufnahme“ (Ton des Macs) · Automation für Mail/Outlook (Mail öffnen).

## Entwickeln
Quelle liegt im KAI-Repo unter `edge/protokoll-ki/` und wird hierher gespiegelt. Prüfungen: `python -m pytest -q tests`
(laufen auch unter Linux, Fenster ohne Bildschirm). Release: Version in `protokoll_ki/__init__.py` anheben, Tag `vX.Y.Z` pushen →
GitHub baut die App (macOS arm64), prüft den Start und legt ZIP + DMG ans Release.

Nur am Mac prüfbar (Testprotokoll): Aufnahme Mac-Ton (ScreenCaptureKit), Mikrofon, Whisper/llama.cpp/Stimme, Apples Texterkennung,
Continuity Camera, Menüleiste und LaunchAgent, Mail/Outlook/WhatsApp öffnen, Kamera im Handy-Browser.

Abhängigkeiten: PySide6 (LGPL), requests (Apache), pypdfium2 (Apache/BSD), Pillow (HPND), reportlab (BSD), python-docx (MIT),
openpyxl (MIT), watchdog (Apache), pyobjc (MIT), OpenCV.js (Apache). Modelle: Qwen (Apache 2.0), Whisper (MIT).

## Lizenz

Der Code von Protokoll KI steht unter der MIT-Lizenz (`LICENSE`). Mitgelieferte Bibliotheken behalten ihre eigene Lizenz –
PySide6/Qt (LGPL 3.0) und num2words (LGPL 2.1) liegen in der App als austauschbare Dateien. Übersicht, Quellen und
Austausch: `DRITTANBIETER.md`, Lizenztexte in `LIZENZEN/` (in der App unter `Contents/Resources/LIZENZEN/`).
- **0.1.9:** Mails ablegen über die Fläche „Mail oder Datei hierher ziehen“ unten in der Seitenleiste (Apple Mail und Outlook über das
  File-Promise von macOS, Dateien aus dem Finder); „Markierte Mail ablegen“ (AppleScript) entfernt. Diktat-Hinweis F5, Arten brechen um,
  Protokoll ohne „nichts Neues“, Knopf „Eingangsordner …“ nur noch in den Einstellungen. Webseite: Diktieren mit dem Gerät (iPhone: 🎤 der
  Tastatur, Windows: Windows-Taste + H, Mac: 🎤-Taste F5) + eigenes Mikrofon als „genau“.
- **0.1.10:** „Neues Protokoll“ nicht mehr in der Seitenleiste — ein Protokoll entsteht im Chat (aufnehmen, erzählen oder Tonaufnahme auf die
  Fläche in der Seitenleiste ziehen → Abschrift im Chat → „Protokoll erstellen“); ein geöffnetes Protokoll zeigt nur „Entwurf prüfen · Freigegeben“.
  Knopf „Scannen …“ auf der Ablage-Seite entfernt (steht in der Seitenleiste).
- **0.1.11:** Mails aus Apple Mail kommen an (die App sieht selbst im Zielordner nach, macOS meldet nach 60 s fälschlich „-1001“), Anhänge auch in verschachtelten Mails; Bildschirmfoto direkt aus dem Vorschaubild; Fortschritt und Ziel in „Hierher ziehen“; „Im Finder“ in Protokoll und Verlauf; Rechnungen wieder nach Jahr/Firma; Mail-PDF nennt das Ziel jedes Anhangs, Anhänge mit Finder-Kommentar; mehrere Mails nacheinander, ganze Ordner; neue Art „Werbung“ (Peter 20.12.).
- **0.1.12:** Chat flackert beim Schreiben nicht mehr; „Original verschieben“ nimmt auch früher als Kopie abgelegte Dateien aus dem Eingang (gesichert, Rückgängig geht); alle Oberordner der Ablage (Protokolle, Rechnungen, Mails …) werden beim Start angelegt; Mails nach Absender aus dem Mailkopf, das Muster je Art geht vor einem von der KI genannten anderen Ordner; Modell wird beim Start nicht mehr vom Leerlauf angehalten („'NoneType' … 'poll'“); Verlauf/Protokoll/Fristen kurz mit gleichen Knöpfen, alles Weitere beim Darüberfahren bzw. Doppelklick; Einstellungen beginnen mit „Allgemein“; neu: **Brief schreiben** im Chat → PDF nach DIN 5008 auf dem eigenen Briefpapier (Logo, Absenderzeile über der Anschrift, Informationen rechts oder links, Fußzeile — einstellbar unter Einstellungen → Protokolle → Briefpapier) (Peter 20./21.12.).
- **0.1.15:** Brief mit den Maßen der Papiervorlage (Anschrift, Absenderzeile, Block rechts mit Name, Firma, Anschrift, Telefon, E-Mail und Datum, kurze Linie unter dem Logo), weniger Platz unter dem Gruß; linker Rand, Höhe der Anschrift und Platz unter dem Gruß in Millimetern einstellbar. „Bitte Brief an …“ schreibt gleich den Brief (höchstens eine Rückfrage nach der Anschrift); die Anrede bleibt, wie du sie schreibst („Hallo Thomas“), der Gruß geht nicht mehr verloren. Ablage: antwortet das Modell nicht, steht der Grund da (und unter „Fehler“), die App versucht es selbst ein zweites Mal, dazu „Noch einmal lesen“; Fenster und Hintergrunddienst teilen sich ein geladenes Modell. Briefe kommen in die Ablage („Briefe/Jahr“), Protokolle der App bleiben im eigenen Ordner „Protokolle“; unveränderter Brief wird nicht doppelt gespeichert.
- **0.1.14:** Brief-Vorschau scharf und lesbar: in Einstellungen → Protokolle → Briefpapier ein kleines Vorschaubild, Klick öffnet die Seite groß (Zoom, Escape schließt); im Fenster „Brief“ die Seite in voller Spaltenbreite und Höhe, „Groß anzeigen“; Briefpapier-Karte in Spalten Logo · Farbe · Vorschau, bei schmalem Fenster untereinander, nichts ragt mehr über den Rand. Brief: Infoblock zweispaltig (Bezeichnung | Wert, kleinere Schrift), „+49(0)…“ ohne „(0)“, Leerzeile vor dem Gruß, unter dem Gruß nur Platz für die Unterschrift; lange Brief-Bitten werden als Brief erkannt.
