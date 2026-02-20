"""Custom redaction rules: data model and JSON persistence."""

import json
import os
from dataclasses import dataclass, asdict
from typing import List

DEFAULT_RULES_PATH = os.path.join(os.path.dirname(__file__), "custom_rules.json")


@dataclass
class CustomRedactionRule:
    """A user-defined find→replace redaction rule."""

    find: str
    replace: str
    case_sensitive: bool = False


def load_rules(path: str = DEFAULT_RULES_PATH) -> List[CustomRedactionRule]:
    """Load rules from JSON file. Returns empty list if file doesn't exist."""
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [
            CustomRedactionRule(
                find=r["find"],
                replace=r["replace"],
                case_sensitive=r.get("case_sensitive", False),
            )
            for r in data.get("rules", [])
        ]
    except (json.JSONDecodeError, KeyError, TypeError):
        return []


def save_rules(rules: List[CustomRedactionRule], path: str = DEFAULT_RULES_PATH) -> None:
    """Save rules to JSON file."""
    data = {
        "version": 1,
        "rules": [asdict(r) for r in rules],
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
