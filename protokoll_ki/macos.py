"""Alles, was nur auf dem Mac geht — hinter kleinen Funktionen, damit der Rest überall läuft und testbar bleibt.

- Mail/Outlook: fertige Mail SICHTBAR öffnen (AppleScript), nie senden.
- WhatsApp am Mac: Chat mit Text öffnen (whatsapp://), das PDF liegt in der Zwischenablage (⌘V im Chat hängt es an).
- Ton des Macs (Teams, Zoom …) über ScreenCaptureKit (ab macOS 13) → WavSchreiber.
- „iPhone als Scanner verwenden“ (Integrationskamera / Continuity Camera): das Menü „Vom iPhone importieren → Dokumente scannen“
  an der Mausposition; das gescannte PDF kommt direkt in den Eingang „Handy-Scans“.
- Finder, Öffnen, Ordner wählen.
Diese Teile lassen sich nur am Mac prüfen (Testprotokoll); ohne Mac melden sie einen verständlichen Fehler."""
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import versand

IST_MAC = sys.platform == "darwin"


class MacFehler(Exception):
    pass


def _nur_mac():
    if not IST_MAC:
        raise MacFehler("Das geht nur auf dem Mac.")


def oeffnen(pfad_oder_url: str) -> None:
    _nur_mac()
    subprocess.run(["open", str(pfad_oder_url)], check=False, timeout=30)


def im_finder_zeigen(pfad: str) -> None:
    _nur_mac()
    subprocess.run(["open", "-R", str(pfad)], check=False, timeout=30)


def osascript(skript: str) -> str:
    _nur_mac()
    r = subprocess.run(["osascript", "-e", skript], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise MacFehler((r.stderr or r.stdout).strip()[-300:] or "AppleScript-Fehler")
    return r.stdout.strip()


def outlook_da() -> bool:
    return IST_MAC and any(Path(p).exists() for p in ("/Applications/Microsoft Outlook.app", str(Path.home() / "Applications/Microsoft Outlook.app")))


def mail_programm(wahl: str = "auto") -> str:
    """"mail" | "outlook" — auto: Outlook, wenn es installiert ist, sonst Apple Mail."""
    if wahl in ("mail", "outlook"):
        return wahl
    return "outlook" if outlook_da() else "mail"


def mail_oeffnen(an: list[tuple[str, str]], betreff: str, text: str, anhaenge: list[str], programm: str = "auto") -> str:
    """Öffnet eine fertige Mail mit Anhang → Name des Programms. Gesendet wird NICHT."""
    p = mail_programm(programm)
    osascript(versand.applescript_mail(p, an, betreff, text, [a for a in anhaenge if Path(a).is_file()]))
    return "Outlook" if p == "outlook" else "Apple Mail"


def datei_in_zwischenablage(pfad: str) -> None:
    """Die Datei selbst (nicht ihren Namen) in die Zwischenablage — in WhatsApp mit ⌘V als Anhang einfügen."""
    _nur_mac()
    from AppKit import NSPasteboard, NSURL
    pb = NSPasteboard.generalPasteboard()
    pb.clearContents()
    pb.writeObjects_([NSURL.fileURLWithPath_(str(pfad))])


def whatsapp_da() -> bool:
    return IST_MAC and any(Path(p).exists() for p in ("/Applications/WhatsApp.app", str(Path.home() / "Applications/WhatsApp.app")))


def whatsapp_oeffnen(text: str, nummer: str = "", pdf: str = "") -> str:
    """WhatsApp am Mac öffnen: mit genau einer Nummer direkt in diesen Chat, sonst Chat/Gruppe dort wählen. Das PDF liegt danach in
    der Zwischenablage (⌘V). → Hinweis für die Anzeige."""
    _nur_mac()
    if not whatsapp_da():
        raise MacFehler("WhatsApp ist auf diesem Mac nicht installiert (App Store: „WhatsApp Messenger“).")
    if pdf and Path(pdf).is_file():
        datei_in_zwischenablage(pdf)
    oeffnen(versand.whatsapp_adresse(text, nummer))
    return ("WhatsApp mit Text geöffnet — das PDF liegt in der Zwischenablage: im Chat ⌘V drücken, dann „Senden“."
            if pdf else "WhatsApp mit Text geöffnet — bitte dort „Senden“ drücken.")


# ---------- Ton des Macs (ScreenCaptureKit) ----------
def systemton_starten(schreiber):
    """Startet die Aufnahme des Mac-Tons (alles, was der Mac abspielt, ohne diese App) in den WavSchreiber → Stopp-Funktion.
    Braucht macOS 13+ und die Freigabe „Bildschirm- und Systemaudioaufnahme“ (fragt macOS beim ersten Mal)."""
    _nur_mac()
    try:
        import objc
        import CoreMedia
        import ScreenCaptureKit as SCK
        from Foundation import NSObject
        import dispatch
    except ImportError as ex:
        raise MacFehler(f"ScreenCaptureKit nicht verfügbar ({ex}) — macOS 13 oder neuer nötig.") from ex
    from .aufnahme import pcm_zu_int16_mono, umrechnen

    fertig, fehler, inhalt = threading.Event(), [], []

    def bekommen(c, err):
        if err is not None or c is None:
            fehler.append(str(err))
        else:
            inhalt.append(c)
        fertig.set()
    SCK.SCShareableContent.getShareableContentWithCompletionHandler_(bekommen)
    if not fertig.wait(20) or fehler or not inhalt or not inhalt[0].displays():
        raise MacFehler("Keine Freigabe für „Bildschirm- und Systemaudioaufnahme“ — Systemeinstellungen → Datenschutz & Sicherheit → "
                        "Bildschirm- und Systemaudioaufnahme → Protokoll KI einschalten, dann App neu starten.")
    display = inhalt[0].displays()[0]
    filt = SCK.SCContentFilter.alloc().initWithDisplay_excludingWindows_(display, [])
    cfg = SCK.SCStreamConfiguration.alloc().init()
    cfg.setCapturesAudio_(True)
    cfg.setExcludesCurrentProcessAudio_(True)
    cfg.setSampleRate_(48000)
    cfg.setChannelCount_(1)
    cfg.setWidth_(2); cfg.setHeight_(2)
    cfg.setMinimumFrameInterval_(CoreMedia.CMTimeMake(1, 1))

    protokoll = objc.protocolNamed("SCStreamOutput")

    class Ausgabe(NSObject, protocols=[protokoll]):
        def stream_didOutputSampleBuffer_ofType_(self, stream, puffer, art):
            if art != SCK.SCStreamOutputTypeAudio:
                return
            try:
                bb = CoreMedia.CMSampleBufferGetDataBuffer(puffer)
                n = CoreMedia.CMBlockBufferGetDataLength(bb)
                r = CoreMedia.CMBlockBufferCopyDataBytes(bb, 0, n, None)
                roh = r[1] if isinstance(r, tuple) else r
                if roh:
                    schreiber.schreiben(umrechnen(pcm_zu_int16_mono(bytes(roh), 1, True), 48000))
            except Exception:  # noqa: BLE001 — ein verlorenes Stück darf die Aufnahme nicht beenden
                pass

    ausgabe = Ausgabe.alloc().init()
    stream = SCK.SCStream.alloc().initWithFilter_configuration_delegate_(filt, cfg, None)
    schlange = dispatch.dispatch_queue_create(b"de.bsb.protokoll-ki.systemton", None)
    ok = stream.addStreamOutput_type_sampleHandlerQueue_error_(ausgabe, SCK.SCStreamOutputTypeAudio, schlange, None)
    if isinstance(ok, tuple):
        ok = ok[0]
    if not ok:
        raise MacFehler("Ton des Macs: Ausgabe ließ sich nicht anlegen.")
    gestartet, start_fehler = threading.Event(), []
    stream.startCaptureWithCompletionHandler_(lambda err: (start_fehler.append(err) if err else None, gestartet.set()))
    gestartet.wait(10)
    if start_fehler and start_fehler[0] is not None:
        raise MacFehler(f"Ton des Macs: {start_fehler[0]}")
    halt = {"stream": stream, "ausgabe": ausgabe}

    def stopp():
        e = threading.Event()
        halt["stream"].stopCaptureWithCompletionHandler_(lambda err: e.set())
        e.wait(5)
    return stopp


# ---------- iPhone als Scanner (Integrationskamera) ----------
_empfaenger = {}


def iphone_scan(widget, ziel_ordner: Path, fertig) -> None:
    """Zeigt an der Mausposition das macOS-Menü „Vom iPhone importieren“ (Dokumente scannen / Foto aufnehmen). Das Ergebnis (PDF
    bzw. Bild) wird als Datei in `ziel_ordner` gelegt und `fertig(pfad)` gerufen. Nötig: gleiche Apple-ID, WLAN und Bluetooth an."""
    _nur_mac()
    import objc
    from AppKit import (NSEvent, NSMenu, NSMenuItem, NSPasteboardTypePDF, NSPasteboardTypePNG, NSPasteboardTypeTIFF, NSView)
    from datetime import datetime

    ziel_ordner = Path(ziel_ordner)

    if "klasse" not in _empfaenger:
        class ScanEmpfaenger(NSView):
            def validRequestorForSendType_returnType_(self, senden, zurueck):
                if zurueck in (NSPasteboardTypePDF, NSPasteboardTypeTIFF, NSPasteboardTypePNG) and not senden:
                    return self
                return objc.super(ScanEmpfaenger, self).validRequestorForSendType_returnType_(senden, zurueck)

            def readSelectionFromPasteboard_(self, pb):
                d = pb.dataForType_(NSPasteboardTypePDF)
                endung = ".pdf"
                if d is None:
                    d = pb.dataForType_(NSPasteboardTypePNG) or pb.dataForType_(NSPasteboardTypeTIFF)
                    endung = ".png" if pb.dataForType_(NSPasteboardTypePNG) is not None else ".tiff"
                if d is None:
                    return False
                ziel = _empfaenger["ordner"] / f"iPhone-Scan {datetime.now():%Y-%m-%d %H-%M-%S}{endung}"
                ziel.parent.mkdir(parents=True, exist_ok=True)
                tmp = ziel.with_name("." + ziel.name + ".part")
                tmp.write_bytes(bytes(d))
                if endung == ".tiff":                       # TIFF → PNG (die Ablage liest PDF, JPG, PNG, HEIC)
                    from PIL import Image
                    neu = ziel.with_suffix(".png")
                    Image.open(tmp).save(neu.with_name("." + neu.name + ".part2"), "PNG")
                    tmp.unlink(missing_ok=True)
                    neu.with_name("." + neu.name + ".part2").replace(neu); ziel = neu
                else:
                    tmp.replace(ziel)
                try:
                    _empfaenger["fertig"](str(ziel))
                except Exception:  # noqa: BLE001
                    pass
                return True
        _empfaenger["klasse"] = ScanEmpfaenger
    _empfaenger["ordner"] = ziel_ordner
    _empfaenger["fertig"] = fertig
    ansicht = objc.objc_object(c_void_p=int(widget.winId()))
    fenster = ansicht.window()
    if "ansicht" not in _empfaenger:
        v = _empfaenger["klasse"].alloc().initWithFrame_(((0, 0), (1, 1)))
        ansicht.addSubview_(v)
        _empfaenger["ansicht"] = v
    fenster.makeFirstResponder_(_empfaenger["ansicht"])
    menue = NSMenu.alloc().initWithTitle_("iPhone")
    eintrag = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Vom iPhone importieren", None, "")
    try:
        from AppKit import NSMenuItemImportFromDeviceIdentifier
        eintrag.setIdentifier_(NSMenuItemImportFromDeviceIdentifier)
    except ImportError:
        eintrag.setIdentifier_("NSMenuItemImportFromDeviceIdentifier")
    menue.addItem_(eintrag)
    menue.popUpMenuPositioningItem_atLocation_inView_(None, NSEvent.mouseLocation(), None)


def finder_scan_hinweis(ordner: Path) -> str:
    """Rückfall, falls das Menü nicht erscheint: im Finder den Ordner öffnen — dort Rechtsklick → „Vom iPhone importieren“."""
    if IST_MAC:
        Path(ordner).mkdir(parents=True, exist_ok=True)
        oeffnen(str(ordner))
    return ("Im Finder ist der Ordner „Handy-Scans“ offen: Rechtsklick in den Ordner → „Vom iPhone importieren“ → „Dokumente scannen“.")


def bildschirmton_freigabe_oeffnen() -> None:
    oeffnen("x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture")


def ram_gb() -> int | None:
    try:
        if IST_MAC:
            return int(int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=5).stdout) / 1e9)
        return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9)
    except Exception:  # noqa: BLE001
        return None


def programm_da(name: str) -> bool:
    return shutil.which(name) is not None


def cloud_laden(pfad: Path) -> bool:
    """Datei, die nur in der Cloud liegt, auf den Mac holen (wie Hazel; Peter 17.12.). iCloud legt dafür „.Name.pdf.icloud“ an — die echte
    Datei kommt nach dem Laden, das meldet der Eingang wie jede neue Datei. Neuere macOS-Fassungen und OneDrive (File Provider) holen
    eine Datei beim Lesen von selbst; dort ist nichts zu tun. → True, wenn das Laden angestoßen wurde."""
    if not IST_MAC:
        return False
    try:
        from Foundation import NSFileManager, NSURL
        ok, _err = NSFileManager.defaultManager().startDownloadingUbiquitousItemAtURL_error_(NSURL.fileURLWithPath_(str(pfad)), None)
        if ok:
            return True
    except Exception:  # noqa: BLE001 — Rückfall: Werkzeug von macOS
        pass
    try:
        return subprocess.run(["/usr/bin/brctl", "download", str(pfad)], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def in_papierkorb(pfad: Path) -> Path | None:
    """Datei in den Papierkorb über die Schnittstelle von macOS (wie der Finder) → Pfad im Papierkorb. Ein direktes Verschieben nach
    ~/.Trash verweigert macOS ohne „Festplattenvollzugriff“ (Peter 19.12.: Fehlermeldung bei den Vorschlägen). None = nicht am Mac."""
    if not IST_MAC:
        return None
    from Foundation import NSFileManager, NSURL
    ok, ziel, err = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(NSURL.fileURLWithPath_(str(pfad)), None, None)
    if not ok:
        # Keine Erlaubnis (NSFileReadNoPermissionError 257 / NSFileWriteNoPermissionError 513 bzw. EPERM/EACCES): deutsch und mit dem
        # Weg zur Einstellung statt des englischen Systemtexts (Peter 21.12.: „…couldn't be moved to the trash because you don't have permission“)
        code = int(err.code()) if err else 0
        text = str(err.localizedDescription()) if err else "Papierkorb nicht möglich"
        if code in (257, 513, 1, 13):
            from .ausgabe import ERLAUBNIS
            raise PermissionError(f"„{Path(pfad).name}“ ließ sich nicht in den Papierkorb legen. {ERLAUBNIS} (Technisch: {text})")
        raise OSError(f"„{Path(pfad).name}“ ließ sich nicht in den Papierkorb legen: {text}")
    return Path(str(ziel.path())) if ziel else None


_AKTIV: list = []


def versprochene_dateien(ziel: Path, fertig) -> int:
    """Aus Mail/Outlook gezogene Mails (0.1.9, Peter 19.12.): diese Programme geben beim Ziehen keine Datei, sondern ein „File-Promise“ —
    die Datei entsteht erst, wenn das Ziel sie anfordert (so wie beim Ziehen in den Finder). Qt nimmt das nicht an; hier holen wir sie
    über AppKit (NSFilePromiseReceiver) vom Zieh-Pasteboard. Nur während des Ablegens aufrufen. → Zahl der versprochenen Dateien;
    `fertig(pfad | None, fehler)` kommt je Datei aus einem fremden Faden (Aufrufer reicht es per Signal weiter)."""
    _nur_mac()
    from AppKit import NSFilePromiseReceiver, NSPasteboard
    from Foundation import NSOperationQueue, NSURL
    try:
        from AppKit import NSPasteboardNameDrag
    except ImportError:                                        # ältere Bezeichnung
        from AppKit import NSDragPboard as NSPasteboardNameDrag
    pb = NSPasteboard.pasteboardWithName_(NSPasteboardNameDrag)
    empfaenger = pb.readObjectsForClasses_options_([NSFilePromiseReceiver], None) or []
    if not empfaenger:
        return 0
    Path(ziel).mkdir(parents=True, exist_ok=True)
    url = NSURL.fileURLWithPath_isDirectory_(str(ziel), True)
    q = NSOperationQueue.alloc().init()
    _AKTIV.append((q, empfaenger))                             # bis die Dateien da sind, nicht vom Aufräumen erfassen lassen
    del _AKTIV[:-8]
    n = 0; namen: list[str] = []
    # Apple Mail schreibt die Datei, meldet aber erst nach 60 s „-1001“ (Zeitüberschreitung) — bekannt bei anderen Entwicklern
    # (github.com/skyeewers/DropTestArticle), bei Peter 20.12. ebenso. Deshalb schauen wir selbst in den Zielordner: jede neue Datei,
    # deren Größe 1 s gleich bleibt, gilt als angekommen. Die Rückmeldung von macOS zählt nur noch, wenn sie früher kommt; ein Fehler
    # erst, wenn bis dahin keine Datei da ist.
    import threading
    sperre = threading.Lock(); geliefert: set[str] = set(); fehler_liste: list[str] = []

    def liefern(p: Path) -> None:
        with sperre:
            if str(p) in geliefert:
                return
            geliefert.add(str(p))
        fertig(p, "")

    def leser(datei_url, fehler):
        if fehler is None and datei_url is not None and Path(str(datei_url.path())).is_file():
            liefern(Path(str(datei_url.path())))
        else:
            fehler_liste.append(str(fehler.localizedDescription()) if fehler is not None else "keine Datei")
    for r in empfaenger:
        nn = [str(x) for x in (r.fileNames() or [])]
        n += max(1, len(nn)); namen.extend(nn)
        r.receivePromisedFilesAtDestination_options_operationQueue_reader_(url, {}, q, leser)

    def wachen():
        groesse: dict[str, tuple[int, float]] = {}
        ende = time.time() + 120
        while time.time() < ende and len(geliefert) < n:
            for f in Path(ziel).iterdir():
                if not f.is_file() or f.name.startswith(".") or str(f) in geliefert:
                    continue
                try:
                    g = f.stat().st_size
                except OSError:
                    continue
                alt = groesse.get(str(f))
                if alt and alt[0] == g and g > 0 and time.time() - alt[1] >= 1.0:
                    liefern(f)
                elif not alt or alt[0] != g:
                    groesse[str(f)] = (g, time.time())
            time.sleep(0.3)
        if len(geliefert) < n:
            fertig(None, (fehler_liste[0] if fehler_liste else "Zeitüberschreitung") + f" – {n - len(geliefert)} von {n} kam(en) nicht an")
    threading.Thread(target=wachen, daemon=True).start()
    versprochene_dateien.namen = namen                        # für die Meldung („Bildschirmfoto … .png“ statt „1 Mail“)
    return n
