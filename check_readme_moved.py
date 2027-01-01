#!/usr/bin/env python3
"""Check that every sentence removed from the front page README now lives in docs/.

The front page was cut down and its text moved to docs/ unchanged. This reads the
README as it was at a base commit, splits it into sentences, and requires each one
to appear in the current README or under docs/, ignoring whitespace and the
targets of links (which changed with the files). Exit 0 means nothing was lost.

    python3 check_readme_moved.py [BASE_COMMIT]
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_BASE = "70be4e0"
LINK_TARGET = re.compile(r"\]\([^)]*\)")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def normalize(text: str) -> str:
    return " ".join(LINK_TARGET.sub("](#)", text).split())


def sentences(text: str) -> list[str]:
    found: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or set(line) <= {"-", "|", ":", " "}:
            continue
        found.extend(s for s in SENTENCE_END.split(line) if s.strip())
    return found


def main(argv: list[str]) -> int:
    base = argv[1] if len(argv) > 1 else DEFAULT_BASE
    old = subprocess.run(
        ["git", "show", f"{base}:README.md"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout
    corpus = normalize(
        "\n".join(
            [(ROOT / "README.md").read_text(encoding="utf-8")]
            + [p.read_text(encoding="utf-8") for p in sorted((ROOT / "docs").glob("*.md"))]
        )
    )
    missing = [s for s in sentences(old) if normalize(s) not in corpus]
    total = len(sentences(old))
    for s in missing:
        print(f"MISSING: {s[:120]}")
    print(f"{total - len(missing)}/{total} sentences of the old README found; {len(missing)} missing")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
