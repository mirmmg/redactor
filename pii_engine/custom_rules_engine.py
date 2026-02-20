"""Engine for finding custom rule matches in text."""

from dataclasses import dataclass
from typing import List

from config.custom_rules import CustomRedactionRule


@dataclass
class CustomRuleMatch:
    """A single match of a custom rule in text."""

    start: int
    end: int
    find_text: str  # Original-case matched text from the source
    replace_text: str


def find_custom_rule_matches(
    text: str,
    rules: List[CustomRedactionRule],
) -> List[CustomRuleMatch]:
    """
    Find all matches for custom rules in the given text.

    Returns matches sorted by start position.
    On overlap, longer matches take priority; on tie, earlier rule wins.
    """
    if not rules or not text:
        return []

    matches: List[CustomRuleMatch] = []

    for rule in rules:
        if not rule.find:
            continue

        if rule.case_sensitive:
            search_text = text
            pattern = rule.find
        else:
            search_text = text.lower()
            pattern = rule.find.lower()

        start = 0
        while True:
            idx = search_text.find(pattern, start)
            if idx == -1:
                break
            # Use the original-case text from the source (important for PDF search_for)
            original_match = text[idx : idx + len(rule.find)]
            matches.append(
                CustomRuleMatch(
                    start=idx,
                    end=idx + len(rule.find),
                    find_text=original_match,
                    replace_text=rule.replace if rule.replace else "[REDACTED]",
                )
            )
            start = idx + 1

    # Sort by start position, then longer matches first
    matches.sort(key=lambda m: (m.start, -(m.end - m.start)))

    # Remove overlapping matches: earlier/longer matches win
    filtered: List[CustomRuleMatch] = []
    last_end = 0
    for m in matches:
        if m.start >= last_end:
            filtered.append(m)
            last_end = m.end

    return filtered
