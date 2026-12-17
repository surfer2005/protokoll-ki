"""Abgelegte Dokumente durchsuchbar machen (Peter 17.12.: „ist es jetzt richtig, dass ich das Dokument durchsuchen kann? OCR“).

Bilder (JPG, HEIC, TIFF …) und PDFs ohne Text (Kopierer, „iPhone als Scanner“) bekommen beim Ablegen eine UNSICHTBARE Textebene — dieselbe
Technik wie der Handy-Scan (seite.scan_pdf, Apples Texterkennung auf diesem Mac). Danach findet Spotlight/Finder sie über den Inhalt.
Ein PDF ohne Text wird dafür neu aufgebaut (Seiten mit gut 200 dpi); PDFs mit Text bleiben unverändert. Ohne Texterkennung (nicht am Mac)
geschieht nichts davon — dann wie bisher."""
import io
from pathlib import Path

MAX_SEITEN = 60
SCHWELLE_TEXT = 30            # so viele Zeichen Textebene → das PDF ist schon durchsuchbar


def _jpeg(im) -> bytes:
    buf = io.BytesIO(); im.convert("RGB").save(buf, "JPEG", quality=85); return buf.getvalue()


def seiten_aus_bild(quelle: Path) -> list[bytes]:
    from PIL import Image
    try:
        import pillow_heif  # noqa: F401 — HEIC, falls vorhanden
        pillow_heif.register_heif_opener()
    except Exception:  # noqa: BLE001
        pass
    raus = []
    with Image.open(quelle) as im:
        try:
            for i in range(min(getattr(im, "n_frames", 1), MAX_SEITEN)):
                im.seek(i); raus.append(_jpeg(im))
        except EOFError:
            pass
        return raus or [_jpeg(im)]


def braucht_textebene(pdf: Path) -> bool:
    from .ablage_lesen import pdf_text
    try:
        return len(pdf_text(Path(pdf), seiten=3).strip()) < SCHWELLE_TEXT
    except Exception:  # noqa: BLE001 — kaputtes PDF: lieber unverändert ablegen
        return False


def seiten_aus_pdf(pdf: Path, skala: float = 2.8) -> list[bytes]:
    import pypdfium2 as pdfium
    from .seite import PDFIUM_SPERRE
    raus = []
    with PDFIUM_SPERRE:
        doc = pdfium.PdfDocument(str(pdf))
        try:
            if len(doc) > MAX_SEITEN:
                return []                                  # sehr lange PDFs: unverändert ablegen
            for i in range(len(doc)):
                raus.append(_jpeg(doc[i].render(scale=skala).to_pil()))
        finally:
            doc.close()
    return raus


def anlegen(quelle: Path, ziel: Path, kaesten) -> bool:
    """Durchsuchbares PDF nach `ziel` schreiben → True. False = nicht nötig/nicht möglich (Aufrufer legt wie bisher ab)."""
    from .ablage import BILDER
    from .seite import scan_pdf
    if kaesten is None or Path(ziel).suffix.lower() != ".pdf":
        return False
    e = Path(quelle).suffix.lower()
    if e in BILDER:
        seiten = seiten_aus_bild(quelle)
    elif e == ".pdf" and braucht_textebene(quelle):
        seiten = seiten_aus_pdf(quelle)
    else:
        return False
    if not seiten:
        return False
    tmp = Path(ziel).with_name(f".{Path(ziel).name}.entsteht")
    try:
        scan_pdf(seiten, tmp, kaesten)
        tmp.replace(ziel)
        return True
    except Exception:  # noqa: BLE001
        tmp.unlink(missing_ok=True)
        return False
