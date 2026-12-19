"""Prepare a staged series manifest and issue record in memory."""

import json
import re
import sys
from pathlib import Path
from unicodedata import normalize

_REGISTRY = Path(__file__).resolve().with_name("card_ranges.json")
_SERIES = re.compile(r"[a-z0-9_-]{1,32}")
_RARITIES = ("N", "R", "SR", "SSR", "UR")
MAX_CARD_IMAGE_BYTES = 20 * 1024 * 1024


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


def _read_json(path: Path):
    with path.open(encoding="utf-8") as source:
        return json.load(source, object_pairs_hook=_unique_object)


def _read_issued(cards_dir: Path) -> list[str]:
    path = cards_dir / "issued_series.json"
    if path.is_symlink():
        raise ValueError(f"ISSUE_RECORD_MISMATCH: linked record {path}")
    try:
        record = _read_json(path)
    except FileNotFoundError:
        # Only the installer can authorize fresh installation. Never infer a
        # fresh candidate if even one other staged manifest already exists.
        for other in cards_dir.iterdir():
            if other.is_symlink():
                raise ValueError(f"Invalid linked staging entry: {other}") from None
            if other.is_dir() and (other / "cards.json").exists():
                raise ValueError(f"ISSUE_RECORD_MISMATCH: missing {path}") from None
        return []
    except ValueError as exc:
        raise ValueError(f"ISSUE_RECORD_MISMATCH: {path}: {exc}") from exc

    issued = record.get("series") if isinstance(record, dict) else None
    if (
        not isinstance(issued, list)
        or any(not isinstance(s, str) or not _SERIES.fullmatch(s) for s in issued)
        # Series identifiers are ASCII, so text order is also byte order.
        or issued != sorted(set(issued))
    ):
        raise ValueError(f"ISSUE_RECORD_MISMATCH: invalid series list in {path}")
    return issued


def _published_cards(series_dir: Path, issued: list[str]) -> list[dict]:
    path = series_dir / "cards.json"
    series = series_dir.name
    if path.is_symlink():
        raise ValueError(f"Invalid linked manifest: {path}")
    if series not in issued:
        if path.exists():
            raise ValueError(f"ISSUE_RECORD_MISMATCH: unrecorded {series}")
        return []
    if not path.is_file():
        raise ValueError(f"PUBLISHED_MANIFEST_MISSING: {series}")
    manifest = _read_json(path)
    if (
        not isinstance(manifest, dict)
        or manifest.get("series") != series
        or not isinstance(manifest.get("cards"), list)
    ):
        raise ValueError(f"Invalid manifest: {path}")
    return manifest["cards"]


def _scan_images(series_dir: Path, published: list[dict]) -> dict[str, dict]:
    files = {p.name: p for p in series_dir.iterdir() if p.name != "cards.json"}
    errors = []
    # Compare exact directory entries even on case-insensitive filesystems.
    for card in published:
        if not isinstance(card, dict) or not isinstance(card.get("image_path"), str):
            raise ValueError("Invalid published card or image_path")
        if card["image_path"] not in files:
            errors.append(f"PUBLISHED_CARD_MISSING: {card['image_path']}")

    images = {}
    by_name = {}
    for filename, path in files.items():
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a staged image file: {filename}")
        suffix = path.suffix
        if suffix.lower() not in (".png", ".jpg", ".jpeg"):
            errors.append(f"Unsupported image extension: {filename}")
            continue
        if suffix != suffix.lower():
            errors.append(f"Rename {filename} to {path.stem}{suffix.lower()}")
            continue
        prefix, _, name = path.stem.partition("]")
        rarity = prefix[1:]
        if (
            not prefix.startswith("[")
            or rarity not in _RARITIES
            or not name
            or ".." in filename
            or "\\" in filename
        ):
            errors.append(f"Invalid image filename: {filename}")
            continue
        size = path.stat().st_size
        if size > MAX_CARD_IMAGE_BYTES:
            errors.append(f"Image exceeds {MAX_CARD_IMAGE_BYTES} bytes: {filename}")
        elif size > 2 * 1024 * 1024:
            print(f"Warning: image exceeds 2 MiB: {filename}", file=sys.stderr)
        by_name.setdefault(normalize("NFC", name), []).append(filename)
        images[filename] = {"name": name, "rarity": rarity, "image_path": filename}

    for group in by_name.values():
        if len(group) > 1:
            errors.append("Duplicate card name: " + ", ".join(sorted(group)))
    if errors:
        raise ValueError("\n".join(sorted(errors)))
    return images


def _new_card_order(image: dict):
    return _RARITIES.index(image["rarity"]), normalize("NFC", image["image_path"])


def _prepare_series(series_dir: Path) -> tuple[dict, dict]:
    """Return a candidate manifest and issue record without writing either."""
    series_dir = Path.cwd() / series_dir
    series = series_dir.name
    if not _SERIES.fullmatch(series):
        raise ValueError(f"Invalid series identifier: {series!r}")
    if (
        series_dir.is_symlink()
        or series_dir.resolve().parts[-4:-1] != ("staging", "data", "cards")
        or not series_dir.is_dir()
    ):
        raise ValueError("Expected a staging/data/cards/<series> directory")
    start, end = get_card_range(series_dir)
    issued = _read_issued(series_dir.parent)
    published = _published_cards(series_dir, issued)
    images = _scan_images(series_dir, published)

    used = set()
    cards = []
    for card in published:
        filename = card["image_path"]
        image = images.pop(filename, None)
        if not image or card.get("rarity") != image["rarity"]:
            raise ValueError(f"Duplicate or inconsistent published image: {filename}")
        number = card.get("id")
        if (
            not isinstance(number, str)
            or not re.fullmatch(r"[1-9][0-9]*", number)
            or not start <= int(number) <= end
            or number in used
        ):
            raise ValueError(f"INVALID_CARD_ID: {number!r}")
        used.add(number)
        weight = card.get("weight")
        if type(weight) is not int or not 1 <= weight <= 10000:
            raise ValueError(f"Invalid weight: {filename}")
        cards.append({**card, **image})

    if len(images) > end - start + 1 - len(used):
        raise CardRangeError("CARD_ID_RANGE_EXHAUSTED", series)
    # Walk the interval lazily. Only new cards compete for the remaining IDs.
    available = (str(i) for i in range(start, end + 1) if str(i) not in used)
    for image in sorted(images.values(), key=_new_card_order):
        cards.append({"id": next(available), **image, "weight": 1})

    if series not in issued:
        issued = sorted([*issued, series])
    return {"series": series, "cards": cards}, {"series": issued}


def _main(args: list[str]) -> int:
    if len(args) != 1:
        print("Usage: build_cards_json.py staging/data/cards/<series>", file=sys.stderr)
        return 2
    try:
        _prepare_series(Path(args[0]))
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
