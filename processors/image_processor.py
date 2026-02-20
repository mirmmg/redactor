"""Image redaction pipeline: OCR → PII detection → yellow box overlay."""

from dataclasses import dataclass
from typing import List, Optional, Tuple
from io import BytesIO

import pytesseract
from PIL import Image, ImageDraw, ImageEnhance
from presidio_analyzer import AnalyzerEngine

from pii_engine.analyzer import analyze_text
from pii_engine.custom_rules_engine import find_custom_rule_matches
from config.custom_rules import CustomRedactionRule
from config.settings import (
    TESSERACT_CMD,
    OCR_LANGUAGE,
    REDACTION_FILL_COLOR_IMAGE,
    REDACTION_REPLACEMENT_TEXT,
    IMAGE_OUTPUT_QUALITY,
)
from utils.redaction_map import RedactionMap, RedactionEntry


@dataclass
class _OCRWord:
    """A word extracted by OCR with its bounding box and character offsets."""

    text: str
    left: int
    top: int
    width: int
    height: int
    char_start: int
    char_end: int


def process_image(
    file_bytes: bytes,
    analyzer: AnalyzerEngine,
    custom_rules: Optional[List[CustomRedactionRule]] = None,
) -> Tuple[bytes, dict, RedactionMap]:
    """
    Full image redaction pipeline.

    Opens image, runs OCR for text + bounding boxes, detects PII,
    draws yellow rectangles over detected regions.

    Returns (redacted_image_bytes, stats_dict, redaction_map).
    """
    img = Image.open(BytesIO(file_bytes))
    original_format = img.format or "PNG"

    # Convert to RGB if needed (RGBA, P, L modes can cause issues)
    if img.mode not in ("RGB",):
        img = img.convert("RGB")

    # Handle multi-page TIFF
    n_frames = getattr(img, "n_frames", 1)
    if n_frames > 1 and original_format.upper() == "TIFF":
        return _process_multipage_tiff(img, n_frames, analyzer, custom_rules, original_format)

    redaction_map = RedactionMap(file_type=original_format.lower())

    img = _process_single_image(img, analyzer, custom_rules, redaction_map, page_index=1)

    output = BytesIO()
    _save_image(img, output, original_format)

    stats = redaction_map.to_stats_dict()
    stats["ocr_used"] = True
    return output.getvalue(), stats, redaction_map


def _process_multipage_tiff(
    img: Image.Image,
    n_frames: int,
    analyzer: AnalyzerEngine,
    custom_rules: Optional[List[CustomRedactionRule]],
    original_format: str,
) -> Tuple[bytes, dict, RedactionMap]:
    """Process each frame of a multi-page TIFF."""
    redaction_map = RedactionMap(file_type="tiff")
    pages = []

    for frame_num in range(n_frames):
        img.seek(frame_num)
        frame = img.copy()
        if frame.mode != "RGB":
            frame = frame.convert("RGB")
        frame = _process_single_image(
            frame, analyzer, custom_rules, redaction_map, page_index=frame_num + 1
        )
        pages.append(frame)

    output = BytesIO()
    if pages:
        pages[0].save(output, format="TIFF", save_all=True, append_images=pages[1:])

    stats = redaction_map.to_stats_dict()
    stats["ocr_used"] = True
    return output.getvalue(), stats, redaction_map


def _preprocess_for_ocr(img: Image.Image) -> Image.Image:
    """Preprocess an image for better OCR accuracy.

    Returns a grayscale, contrast-enhanced, sharpened, binarized copy.
    The original image is not modified.
    """
    ocr_img = img.convert("L")

    # Upscale small images so Tesseract can read small text
    if ocr_img.width < 2000:
        ocr_img = ocr_img.resize(
            (ocr_img.width * 2, ocr_img.height * 2), Image.LANCZOS
        )

    ocr_img = ImageEnhance.Contrast(ocr_img).enhance(1.5)
    ocr_img = ImageEnhance.Sharpness(ocr_img).enhance(2.0)

    # Binarize: convert to pure black-and-white to eliminate noise
    ocr_img = ocr_img.point(lambda x: 255 if x > 140 else 0)

    return ocr_img


def _process_single_image(
    img: Image.Image,
    analyzer: AnalyzerEngine,
    custom_rules: Optional[List[CustomRedactionRule]],
    redaction_map: RedactionMap,
    page_index: int,
) -> Image.Image:
    """OCR a single image, detect PII, draw redaction boxes. Returns modified image."""
    # Configure tesseract
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

    # Preprocess for better OCR accuracy, then run OCR with bounding box data
    ocr_img = _preprocess_for_ocr(img)
    ocr_data = pytesseract.image_to_data(
        ocr_img, lang=OCR_LANGUAGE,
        output_type=pytesseract.Output.DICT,
        config="--psm 6 --oem 1",
    )

    # If the OCR image was upscaled, bounding boxes need to be scaled back
    scale = img.width / ocr_img.width if ocr_img.width != img.width else 1.0

    # Build word map with character offsets
    words, full_text = _build_word_map(ocr_data, scale=scale)

    if not full_text.strip():
        return img

    # Detect PII
    pii_results = analyze_text(analyzer, full_text)

    # Collect all regions to redact (PII + custom rules)
    redact_regions: List[Tuple[int, int, str, str, float]] = []  # start, end, entity, replacement, score

    for r in pii_results:
        redact_regions.append((r.start, r.end, r.entity_type, REDACTION_REPLACEMENT_TEXT, r.score))

    if custom_rules:
        custom_matches = find_custom_rule_matches(full_text, custom_rules)
        for cm in custom_matches:
            redact_regions.append((cm.start, cm.end, "CUSTOM_RULE", cm.replace_text, 1.0))

    if not redact_regions:
        return img

    # Deduplicate overlapping regions (custom rules win on tie)
    redact_regions.sort(key=lambda x: (x[0], -x[4]))
    filtered_regions = []
    last_end = 0
    for region in redact_regions:
        if region[0] >= last_end:
            filtered_regions.append(region)
            last_end = region[1]

    # Draw redaction boxes
    draw = ImageDraw.Draw(img)
    pad = 2  # Pixel padding around bounding boxes

    for start, end, entity_type, replacement, score in filtered_regions:
        # Find overlapping OCR words
        overlapping = _find_overlapping_words(words, start, end)

        original_text = full_text[start:end]

        # Draw yellow rectangle over each overlapping word
        for w in overlapping:
            rect = (
                max(0, w.left - pad),
                max(0, w.top - pad),
                w.left + w.width + pad,
                w.top + w.height + pad,
            )
            draw.rectangle(rect, fill=REDACTION_FILL_COLOR_IMAGE)

        # Add to redaction map
        redaction_map.add_entry(
            RedactionEntry(
                original_text=original_text,
                entity_type=entity_type,
                score=score,
                location_type="image",
                location_index=page_index,
                char_start=start,
                char_end=end,
                replacement_text=replacement,
            )
        )

    return img


def _build_word_map(ocr_data: dict, scale: float = 1.0) -> Tuple[List[_OCRWord], str]:
    """
    Build a list of OCRWord objects from pytesseract output,
    tracking character offsets into the reconstructed full text.

    If scale != 1.0, bounding box coordinates are scaled back to the
    original image size (needed when the OCR ran on an upscaled copy).

    Returns (word_list, full_text_string).
    """
    words: List[_OCRWord] = []
    text_parts: List[str] = []
    char_offset = 0
    prev_block = -1
    prev_line = -1

    n = len(ocr_data.get("text", []))
    for i in range(n):
        word = ocr_data["text"][i].strip()
        block = ocr_data["block_num"][i]
        line = ocr_data["line_num"][i]

        if not word:
            # Insert newline on block/line change
            if block != prev_block or line != prev_line:
                if text_parts and not text_parts[-1].endswith("\n"):
                    text_parts.append("\n")
                    char_offset += 1
            prev_block = block
            prev_line = line
            continue

        prev_block = block
        prev_line = line

        words.append(
            _OCRWord(
                text=word,
                left=int(ocr_data["left"][i] * scale),
                top=int(ocr_data["top"][i] * scale),
                width=int(ocr_data["width"][i] * scale),
                height=int(ocr_data["height"][i] * scale),
                char_start=char_offset,
                char_end=char_offset + len(word),
            )
        )
        text_parts.append(word)
        char_offset += len(word)

        # Add space between words
        text_parts.append(" ")
        char_offset += 1

    full_text = "".join(text_parts)
    return words, full_text


def _find_overlapping_words(
    words: List[_OCRWord], pii_start: int, pii_end: int
) -> List[_OCRWord]:
    """Find all OCR words whose character span overlaps with the PII range."""
    return [w for w in words if w.char_end > pii_start and w.char_start < pii_end]


def _save_image(img: Image.Image, output: BytesIO, original_format: str) -> None:
    """Save image to BytesIO with format-appropriate settings."""
    fmt = original_format.upper()
    if fmt in ("JPEG", "JPG"):
        img.save(output, format="JPEG", quality=IMAGE_OUTPUT_QUALITY)
    elif fmt == "TIFF":
        img.save(output, format="TIFF")
    elif fmt == "BMP":
        img.save(output, format="BMP")
    else:
        img.save(output, format="PNG")
