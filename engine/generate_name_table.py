"""Build the canonical equivalence table with the content tool's Unicode data."""

import sys
import unicodedata
from pathlib import Path


def generate(path: Path) -> None:
    with path.open("w", encoding="ascii") as out:
        for code in range(sys.maxunicode + 1):
            char = chr(code)
            order = unicodedata.combining(char)
            decomposed = unicodedata.normalize("NFD", char)
            if char == decomposed and not order:
                continue
            points = ", ".join(str(ord(c)) for c in decomposed)
            out.write(f"{{{code}, {order}, {{{points}}}}},\n")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
