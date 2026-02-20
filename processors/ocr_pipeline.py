import fitz  # PyMuPDF
import pytesseract
from PIL import Image
from io import BytesIO

from config.settings import TESSERACT_CMD, OCR_DPI, OCR_LANGUAGE


def configure_tesseract() -> None:
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD


def is_page_scanned(page: fitz.Page, extracted_text: str) -> bool:
    """
    Heuristic: a page is 'scanned' if it has very little extractable text
    but contains at least one large image covering most of the page.
    """
    if len(extracted_text.strip()) > 50:
        return False

    images = page.get_images(full=True)
    if not images:
        return False

    page_area = abs(page.rect)
    if page_area == 0:
        return False

    for img in images:
        xref = img[0]
        try:
            img_rects = page.get_image_rects(xref)
            for rect in img_rects:
                if abs(rect) / page_area > 0.8:
                    return True
        except Exception:
            continue

    return False


def ocr_page_pymupdf(page: fitz.Page) -> str:
    """
    Use PyMuPDF's built-in OCR support (calls Tesseract internally).
    Preserves text position data so page.search_for() still works.
    """
    try:
        tp = page.get_textpage_ocr(dpi=OCR_DPI, language=OCR_LANGUAGE, full=True)
        return page.get_text("text", textpage=tp)
    except Exception:
        return ocr_page_pytesseract(page)


def ocr_page_pytesseract(page: fitz.Page) -> str:
    """
    Fallback: render the page to a PIL image, then run pytesseract directly.
    """
    configure_tesseract()

    zoom = OCR_DPI / 72
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat)

    img = Image.open(BytesIO(pix.tobytes("png")))
    text = pytesseract.image_to_string(img, lang=OCR_LANGUAGE)
    return text
