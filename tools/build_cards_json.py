"""Read the repository's card range registry before assigning any card IDs."""

import json
import re
from pathlib import Path

_REGISTRY = Path(__file__).resolve().with_name("card_ranges.json")
_SERIES = re.compile(r"[a-z0-9_-]{1,32}")


class CardRangeError(ValueError):
    """A range conflict with a documented generation error code (S§7.5)."""

    def __init__(self, code: str, detail: str):
        self.code = code
        super().__init__(f"{code}: {detail}")


def _unique_object(pairs):
    # A normal JSON decode silently replaces an earlier value for the same key.
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _load_ranges() -> dict[str, tuple[int, int]]:
    with _REGISTRY.open(encoding="utf-8") as source:
        registry = json.load(source, object_pairs_hook=_unique_object)
    if not isinstance(registry, dict):
        raise ValueError("card_ranges.json must contain an object")

    ranges = {}
    for series, entry in registry.items():
        if not _SERIES.fullmatch(series):
            raise ValueError(f"Invalid series identifier: {series!r}")
        if not isinstance(entry, dict):
            raise ValueError(f"{series}: expected a range object")
        for field in ("start_id", "reserved_count"):
            value = entry.get(field)
            # JSON booleans become Python bool, a subclass of int.
            if type(value) is not int or value <= 0:
                raise ValueError(f"{series}.{field} must be a positive integer")
        start = entry["start_id"]
        ranges[series] = (start, start + entry["reserved_count"] - 1)

    ordered = sorted(ranges, key=lambda name: ranges[name][0])
    for left, right in zip(ordered, ordered[1:]):
        if ranges[right][0] <= ranges[left][1]:
            raise CardRangeError(
                "CARD_ID_RANGE_OVERLAP",
                f"{left} {ranges[left]} and {right} {ranges[right]}",
            )
    return ranges


def get_card_range(series_dir: Path) -> tuple[int, int]:
    """Return inclusive bounds for a directory after validating all entries."""
    ranges = _load_ranges()
    series = series_dir.name
    if series not in ranges:
        raise CardRangeError("CARD_RANGE_NOT_FOUND", series)
    return ranges[series]
