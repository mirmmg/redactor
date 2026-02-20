import fitz  # PyMuPDF
from dataclasses import dataclass
from typing import List, Optional, Tuple
from io import BytesIO

from presidio_analyzer import AnalyzerEngine, RecognizerResult
from pii_engine.analyzer import analyze_text
from pii_engine.custom_rules_engine import find_custom_rule_matches, CustomRuleMatch
from processors.ocr_pipeline import is_page_scanned, ocr_page_pymupdf
from config.custom_rules import CustomRedactionRule
from config.settings import (
    REDACTION_FILL_COLOR_PDF,
    REDACTION_TEXT_COLOR_PDF,
    REDACTION_REPLACEMENT_TEXT,
)
from utils.redaction_map import RedactionMap, RedactionEntry


@dataclass
class _RedactionItem:
    """Unified redaction item for both PII and custom rule matches."""

    search_text: str
    replacement_text: str
    entity_type: str
    score: float
    start: int
    end: int


def process_pdf(
    file_bytes: bytes,
    analyzer: AnalyzerEngine,
    custom_rules: Optional[List[CustomRedactionRule]] = None,
) -> Tuple[bytes, dict, RedactionMap]:
    """
    Full PDF redaction pipeline.

    Returns (redacted_pdf_bytes, stats_dict, redaction_map).
    """
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as e:
        raise ValueError(f"Cannot open PDF: {e}")

    redaction_map = RedactionMap(file_type="pdf")
    ocr_used = False

    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text")

        # Check if this page is scanned (image-based)
        if is_page_scanned(page, text):
            ocr_used = True
            text = ocr_page_pymupdf(page)
            if not text.strip():
                continue

        if not text.strip():
            continue

        # Detect PII
        pii_results = analyze_text(analyzer, text)

        # Build unified redaction items from PII results
        items: List[_RedactionItem] = []
        for r in pii_results:
            pii_text = text[r.start : r.end]
            if not pii_text.strip():
                continue
            items.append(
                _RedactionItem(
                    search_text=pii_text,
                    replacement_text=REDACTION_REPLACEMENT_TEXT,
                    entity_type=r.entity_type,
                    score=r.score,
                    start=r.start,
                    end=r.end,
                )
            )

        # Add custom rule matches
        if custom_rules:
            custom_matches = find_custom_rule_matches(text, custom_rules)
            for cm in custom_matches:
                items.append(
                    _RedactionItem(
                        search_text=cm.find_text,
                        replacement_text=cm.replace_text,
                        entity_type="CUSTOM_RULE",
                        score=1.0,
                        start=cm.start,
                        end=cm.end,
                    )
                )

        # Remove overlapping items (custom rules added last but sorted by position)
        items = _deduplicate_items(items)

        # Apply redaction annotations
        redaction_count = _apply_redactions_to_page(page, items)

        # Commit all redactions on this page
        if redaction_count > 0:
            page.apply_redactions()

        # Populate redaction map
        for item in items:
            redaction_map.add_entry(
                RedactionEntry(
                    original_text=item.search_text,
                    entity_type=item.entity_type,
                    score=item.score,
                    location_type="page",
                    location_index=page_num + 1,
                    char_start=item.start,
                    char_end=item.end,
                    replacement_text=item.replacement_text,
                )
            )

    output = BytesIO()
    doc.save(output, garbage=4)
    doc.close()

    stats = redaction_map.to_stats_dict()
    stats["ocr_used"] = ocr_used
    return output.getvalue(), stats, redaction_map


def _deduplicate_items(items: List[_RedactionItem]) -> List[_RedactionItem]:
    """Remove overlapping items. Custom rules (score=1.0) win ties at same position."""
    if not items:
        return []
    # Sort: by start, then custom rules first (higher score), then longer span
    items.sort(key=lambda x: (x.start, -x.score, -(x.end - x.start)))
    filtered: List[_RedactionItem] = [items[0]]
    for item in items[1:]:
        if item.start >= filtered[-1].end:
            filtered.append(item)
    return filtered


def _apply_redactions_to_page(
    page: fitz.Page,
    items: List[_RedactionItem],
) -> int:
    """
    For each redaction item, find the matched text on the page and add
    a yellow-filled redaction annotation with the appropriate replacement text.
    """
    count = 0
    for item in items:
        rects = page.search_for(item.search_text)
        for rect in rects:
            page.add_redact_annot(
                rect,
                text=item.replacement_text,
                fontsize=8,
                fill=REDACTION_FILL_COLOR_PDF,
                text_color=REDACTION_TEXT_COLOR_PDF,
            )
            count += 1
    return count
