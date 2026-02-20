"""Data model for tracking individual redaction details (the 'redaction map')."""

from dataclasses import dataclass, field
from typing import List
import csv
from io import StringIO

from config.settings import ENTITY_CATEGORIES


@dataclass
class RedactionEntry:
    """A single redacted item."""

    original_text: str
    entity_type: str
    score: float
    location_type: str  # "page", "paragraph", "image"
    location_index: int  # 1-based page/paragraph number
    char_start: int
    char_end: int
    replacement_text: str = "[REDACTED]"
    location_detail: str = ""  # e.g. "Table 1 Row 2 Cell 3", "Header"


@dataclass
class RedactionMap:
    """Collection of all redaction entries for a processed document."""

    entries: List[RedactionEntry] = field(default_factory=list)
    source_filename: str = ""
    file_type: str = ""

    def add_entry(self, entry: RedactionEntry) -> None:
        self.entries.append(entry)

    def to_stats_dict(self) -> dict:
        """Generate the existing stats dict format for backward compatibility."""
        entity_counts: dict = {}
        for e in self.entries:
            entity_counts[e.entity_type] = entity_counts.get(e.entity_type, 0) + 1

        unique_locations = set(e.location_index for e in self.entries)
        is_image = self.file_type in ("png", "jpg", "jpeg", "tiff", "tif", "bmp")

        stats: dict = {
            "total_redactions": len(self.entries),
            "entity_counts": entity_counts,
        }

        if self.file_type == "pdf" or is_image:
            stats["pages_processed"] = len(unique_locations)
        if self.file_type == "docx":
            stats["paragraphs_processed"] = len(unique_locations)
        if is_image:
            stats["ocr_used"] = True

        return stats

    def to_csv_string(self) -> str:
        """Export the redaction map as CSV."""
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Original Text",
            "Replaced With",
            "Entity Type",
            "Confidence",
            "Location",
            "Location #",
            "Position",
            "Detail",
        ])
        for e in self.entries:
            writer.writerow([
                e.original_text,
                e.replacement_text,
                e.entity_type,
                f"{e.score:.2f}",
                e.location_type,
                e.location_index,
                f"{e.char_start}-{e.char_end}",
                e.location_detail,
            ])
        return output.getvalue()

    def get_category_counts(self) -> dict:
        """Get count of entries per category for the filter tabs."""
        counts = {"All": len(self.entries)}
        for cat, types in ENTITY_CATEGORIES.items():
            counts[cat] = sum(1 for e in self.entries if e.entity_type in types)
        return counts

    def get_grouped_entries(self, category: str = "") -> list:
        """
        Group entries by (original_text, entity_type, replacement_text)
        and count occurrences. Returns list of dicts with keys:
        original, entity_type, replacement, count, score.
        """
        entries = self.entries
        if category and category != "All" and category in ENTITY_CATEGORIES:
            allowed = ENTITY_CATEGORIES[category]
            entries = [e for e in entries if e.entity_type in allowed]

        groups: dict = {}
        for e in entries:
            key = (e.original_text, e.entity_type, e.replacement_text)
            if key not in groups:
                groups[key] = {
                    "original": e.original_text,
                    "entity_type": e.entity_type,
                    "replacement": e.replacement_text,
                    "count": 0,
                    "score": e.score,
                }
            groups[key]["count"] += 1

        return sorted(groups.values(), key=lambda x: (-x["count"], x["original"]))
