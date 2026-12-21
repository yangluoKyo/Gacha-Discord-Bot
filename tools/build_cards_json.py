"""Generate and atomically replace one series manifest in staging."""

import json
import os
import re
import stat
import sys
import tempfile
from collections.abc import Collection
from pathlib import Path
from unicodedata import normalize

_REGISTRY = Path(__file__).resolve().with_name("card_ranges.json")
_SERIES = re.compile(r"[a-z0-9_-]{1,32}")
_RARITIES = ("N", "R", "SR", "SSR", "UR")
MAX_CARD_IMAGE_BYTES = 20 * 1024 * 1024
MAX_CARD_TITLE_LENGTH = 256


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


def _is_link(path: Path) -> bool:
    # Path.is_junction is available from Python 3.12.
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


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
            if _is_link(other):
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


def _published_cards(series_dir: Path, issued: Collection[str]) -> list[dict]:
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


def _validate_cards(cards: list, bounds: tuple[int, int], used: set[str]) -> None:
    start, end = bounds
    names = set()
    for card in cards:
        if not isinstance(card, dict):
            raise ValueError("Expected a card object")
        number = card.get("id")
        if (
            not isinstance(number, str)
            or not re.fullmatch(r"[1-9][0-9]*", number)
            or len(number) > len(str(end))
            or not start <= int(number) <= end
            or number in used
        ):
            raise ValueError(f"INVALID_CARD_ID: {number!r}")
        used.add(number)

        name = card.get("name")
        rarity = card.get("rarity")
        filename = card.get("image_path")
        if (
            not isinstance(name, str)
            or not name
            or not isinstance(card.get("display_name", ""), str)
            or rarity not in _RARITIES
            or not isinstance(filename, str)
            or any(part in filename for part in ("/", "\\", "..", "\0"))
            or Path(filename).suffix not in (".png", ".jpg", ".jpeg")
            or Path(filename).stem != f"[{rarity}]{name}"
        ):
            raise ValueError(f"Invalid card fields: {number}")
        # Discord.js counts the embed title "[RARITY] text" in UTF-16 code units.
        title = f"[{rarity}] {card.get('display_name', name)}"
        if len(title.encode("utf-16-le")) // 2 > MAX_CARD_TITLE_LENGTH:
            raise ValueError(f"CARD_TITLE_TOO_LONG: {number} {filename}")
        normalized = normalize("NFC", name)
        if normalized in names:
            raise ValueError(f"Duplicate card name: {filename}")
        names.add(normalized)
        weight = card.get("weight")
        if type(weight) is not int or not 1 <= weight <= 10000:
            raise ValueError(f"Invalid weight: {filename}")


def _prepare_series(series_dir: Path) -> tuple[dict, dict]:
    """Return a candidate manifest and issue record without writing either."""
    series_dir = Path.cwd() / series_dir
    series = series_dir.name
    if not _SERIES.fullmatch(series):
        raise ValueError(f"Invalid series identifier: {series!r}")
    if (
        _is_link(series_dir)
        or series_dir.resolve().parts[-4:-1] != ("staging", "data", "cards")
    ):
        raise ValueError("Expected a staging/data/cards/<series> directory")
    issued = _read_issued(series_dir.parent)
    published = _published_cards(series_dir, issued)
    if not series_dir.is_dir():
        raise ValueError("Expected a staging/data/cards/<series> directory")
    start, end = get_card_range(series_dir)
    images = _scan_images(series_dir, published)

    used = set()
    _validate_cards(published, (start, end), used)
    cards = []
    for card in published:
        filename = card["image_path"]
        image = images.pop(filename, None)
        if not image or card.get("rarity") != image["rarity"]:
            raise ValueError(f"Duplicate or inconsistent published image: {filename}")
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


def _validate_staging(series_dir: Path, manifest: dict, record: dict) -> bool:
    """Recheck staged input against the candidate. Return True on first issue."""
    root = series_dir.parent
    series = series_dir.name
    ranges = _load_ranges()
    issued = set(_read_issued(root))
    if record != {"series": sorted(issued | {series})}:
        raise ValueError("ISSUE_RECORD_MISMATCH: unexpected candidate record")
    if (
        not isinstance(manifest, dict)
        or manifest.get("series") != series
        or not isinstance(manifest.get("cards"), list)
    ):
        raise ValueError(f"Invalid candidate manifest: {series}")

    directories = {}
    for entry in root.iterdir():
        if _is_link(entry):
            raise ValueError(f"Invalid linked staging entry: {entry}")
        if entry.is_dir():
            directories[entry.name] = entry
    missing = issued - directories.keys()
    if missing:
        raise ValueError(f"PUBLISHED_MANIFEST_MISSING: {sorted(missing)}")
    if series not in directories:
        raise ValueError(f"Missing exact staging directory: {series}")

    used = set()
    for name, directory in directories.items():
        original = _published_cards(directory, issued)
        if name != series and name not in issued:
            continue  # Another new series can still be awaiting generation.
        if name not in ranges:
            raise CardRangeError("CARD_RANGE_NOT_FOUND", name)
        # Count the target exactly once, using the proposed cards, not both lists.
        cards = manifest["cards"] if name == series else original
        _validate_cards(cards, ranges[name], used)
        if name == series:
            by_file = {card["image_path"]: card for card in cards}
            for old in original:
                if by_file.get(old["image_path"]) != old:
                    raise ValueError(f"Changed published card: {series}/{old['id']}")
            files = {p.name for p in directory.iterdir() if p.name != "cards.json"}
            if by_file.keys() != files:
                raise ValueError("Candidate does not match staged images")
    return series not in issued


def _file_mode(path: Path) -> int:
    # NamedTemporaryFile is always 0600 on POSIX. C§8.2 requires the service
    # account to read staged content, so keep the old mode or apply the umask.
    try:
        return stat.S_IMODE(path.stat().st_mode)
    except FileNotFoundError:
        umask = os.umask(0)
        os.umask(umask)
        return 0o666 & ~umask


def _atomic_write(path: Path, data: bytes) -> None:
    mode = _file_mode(path)
    stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            if stream.write(data) != len(data):
                raise OSError(f"Incomplete write: {path}")
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _json_bytes(data: dict) -> bytes:
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    return (text + "\n").encode("utf-8")


def _main(args: list[str]) -> int:
    if len(args) != 1:
        print("Usage: build_cards_json.py staging/data/cards/<series>", file=sys.stderr)
        return 2
    try:
        target = Path.cwd() / args[0]
        manifest, record = _prepare_series(target)
        first_issue = _validate_staging(target, manifest, record)
        content = _json_bytes(manifest)
        if first_issue:
            _atomic_write(target.parent / "issued_series.json", _json_bytes(record))
        # Never roll back the record if this fails. A retry must detect the loss.
        _atomic_write(target / "cards.json", content)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
