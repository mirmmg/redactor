from dataclasses import dataclass
from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from typing import List, Optional, Tuple
from io import BytesIO

from presidio_analyzer import AnalyzerEngine, RecognizerResult
from pii_engine.analyzer import analyze_text
from pii_engine.custom_rules_engine import find_custom_rule_matches
from config.custom_rules import CustomRedactionRule
from config.settings import REDACTION_REPLACEMENT_TEXT
from utils.redaction_map import RedactionMap, RedactionEntry


@dataclass
class _RedactionSpan:
    """A text span to redact, with its own replacement text."""

    start: int
    end: int
    replacement: str
    entity_type: str
    score: float


def process_docx(
    file_bytes: bytes,
    analyzer: AnalyzerEngine,
    custom_rules: Optional[List[CustomRedactionRule]] = None,
) -> Tuple[bytes, dict, RedactionMap]:
    """
    Full DOCX redaction pipeline.

    Returns (redacted_docx_bytes, stats_dict, redaction_map).
    """
    try:
        doc = Document(BytesIO(file_bytes))
    except Exception as e:
        raise ValueError(f"Cannot open DOCX: {e}")

    redaction_map = RedactionMap(file_type="docx")
    para_index = 0

    # Process body paragraphs
    for paragraph in doc.paragraphs:
        para_index += 1
        _redact_paragraph(paragraph, analyzer, custom_rules, redaction_map, para_index, "Body")

    # Process tables
    for table_idx, table in enumerate(doc.tables, 1):
        for row_idx, row in enumerate(table.rows, 1):
            for cell_idx, cell in enumerate(row.cells, 1):
                for paragraph in cell.paragraphs:
                    para_index += 1
                    detail = f"Table {table_idx}, Row {row_idx}, Cell {cell_idx}"
                    _redact_paragraph(
                        paragraph, analyzer, custom_rules, redaction_map, para_index, detail
                    )

    # Process headers and footers
    for section_idx, section in enumerate(doc.sections, 1):
        for paragraph in section.header.paragraphs:
            para_index += 1
            _redact_paragraph(
                paragraph, analyzer, custom_rules, redaction_map, para_index,
                f"Header (Section {section_idx})",
            )
        for paragraph in section.footer.paragraphs:
            para_index += 1
            _redact_paragraph(
                paragraph, analyzer, custom_rules, redaction_map, para_index,
                f"Footer (Section {section_idx})",
            )

    output = BytesIO()
    doc.save(output)

    stats = redaction_map.to_stats_dict()
    return output.getvalue(), stats, redaction_map


def _redact_paragraph(
    paragraph,
    analyzer: AnalyzerEngine,
    custom_rules: Optional[List[CustomRedactionRule]],
    redaction_map: RedactionMap,
    para_index: int,
    location_detail: str,
) -> None:
    """
    Analyze a paragraph for PII + custom rules, then rebuild its runs
    with redacted text and yellow highlighting.
    """
    full_text = paragraph.text
    if not full_text.strip():
        return

    # Detect PII
    pii_results = analyze_text(analyzer, full_text)

    # Find custom rule matches
    custom_matches = []
    if custom_rules:
        custom_matches = find_custom_rule_matches(full_text, custom_rules)

    # Build unified spans
    spans = _merge_redaction_spans(pii_results, custom_matches)

    if not spans:
        return

    # Populate redaction map
    for span in spans:
        original_text = full_text[span.start : span.end]
        redaction_map.add_entry(
            RedactionEntry(
                original_text=original_text,
                entity_type=span.entity_type,
                score=span.score,
                location_type="paragraph",
                location_index=para_index,
                char_start=span.start,
                char_end=span.end,
                replacement_text=span.replacement,
                location_detail=location_detail,
            )
        )

    # Capture original formatting from first run
    original_font_name = None
    original_font_size = None
    original_bold = None
    if paragraph.runs:
        first_run = paragraph.runs[0]
        original_font_name = first_run.font.name
        original_font_size = first_run.font.size
        original_bold = first_run.font.bold

    # Clear all existing runs
    p_element = paragraph._element
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    for r_element in list(p_element.findall(f".//{ns}r")):
        p_element.remove(r_element)

    # Rebuild paragraph with interleaved clean and redacted segments
    cursor = 0
    for span in spans:
        if cursor < span.start:
            clean_run = paragraph.add_run(full_text[cursor : span.start])
            _apply_format(clean_run, original_font_name, original_font_size, original_bold)

        redacted_run = paragraph.add_run(span.replacement)
        redacted_run.font.highlight_color = WD_COLOR_INDEX.YELLOW
        _apply_format(redacted_run, original_font_name, original_font_size, original_bold)

        cursor = span.end

    if cursor < len(full_text):
        clean_run = paragraph.add_run(full_text[cursor:])
        _apply_format(clean_run, original_font_name, original_font_size, original_bold)


def _merge_redaction_spans(
    pii_results: List[RecognizerResult],
    custom_matches: list,
) -> List[_RedactionSpan]:
    """
    Merge PII results and custom rule matches into non-overlapping spans.
    Custom rules take priority over PII when spans overlap.
    """
    spans: List[_RedactionSpan] = []

    # Custom rules first (higher priority — they'll win on overlap)
    for cm in custom_matches:
        spans.append(
            _RedactionSpan(
                start=cm.start,
                end=cm.end,
                replacement=cm.replace_text,
                entity_type="CUSTOM_RULE",
                score=1.0,
            )
        )

    # Then PII results
    for r in pii_results:
        spans.append(
            _RedactionSpan(
                start=r.start,
                end=r.end,
                replacement=REDACTION_REPLACEMENT_TEXT,
                entity_type=r.entity_type,
                score=r.score,
            )
        )

    if not spans:
        return []

    # Sort by start position; custom rules come first on tie (added first, stable sort)
    spans.sort(key=lambda s: s.start)

    # Merge overlapping spans — earlier items win (custom rules added first)
    merged = [spans[0]]
    for s in spans[1:]:
        last = merged[-1]
        if s.start < last.end:
            # Overlapping: extend if needed, keep existing (higher priority) replacement
            if s.end > last.end:
                merged[-1] = _RedactionSpan(
                    last.start, s.end, last.replacement, last.entity_type, last.score
                )
        else:
            merged.append(s)

    return merged


def _apply_format(run, font_name, font_size, bold):
    if font_name:
        run.font.name = font_name
    if font_size:
        run.font.size = font_size
    if bold is not None:
        run.font.bold = bold
