"""Refuse an npm tarball that is not exactly the package this repository publishes.

npm reads publishConfig (registry, proxy) from the tarball before it asks for the publish
credential, so the publish job runs this first. Another reader can understand an unusual
archive differently from npm and miss what npm finds. So nothing here interprets the archive:
its bytes have to be the ones `npm pack` writes for these four files, or it is refused.
Usage: python3 -I check_npm_tarball.py TARBALL TAG
"""

import json
import sys
import zlib

NAME = "saagar-operant-mcp"
MODES = {"LICENSE": 0o644, "README.md": 0o644, "dist/stdio.js": 0o755, "package.json": 0o644}
BLOCK = 512
MAX_BYTES = 50_000_000


def header(name: str, size: int) -> bytes:
    """The 512 bytes `npm pack` puts before a file: fixed date, no owner, no extras."""
    fields = [
        (100, f"package/{name}"),
        (24, f"{MODES[name]:06o} "),  # mode, then no user and no group
        (12, f"{size:010o} "),
        (12, "3560116604 "),  # npm's date for every file: Oct 26, 1985
        (8, " " * 8),  # the checksum counts as spaces while it is computed
        (101, "0"),  # a plain file, no link name
        (72, "ustar\x0000"),
        (8, "000000 "),
        (175, "000000 "),
    ]
    block = b"".join(text.encode().ljust(width, b"\0") for width, text in fields)
    return block[:148] + f"{sum(block):06o} \0".encode() + block[156:]


def problem(raw: bytes, tag: str) -> str | None:
    """Say what is wrong with the tarball, or None."""
    stream = zlib.decompressobj(wbits=31)
    try:
        data = stream.decompress(raw, MAX_BYTES)
    except zlib.error as exc:
        return f"not a gzip file: {exc}"
    if not stream.eof or stream.unused_data:
        return "not exactly one gzip stream"
    files: dict[str, bytes] = {}
    position = 0
    while data[position : position + BLOCK].strip(b"\0"):
        head = data[position : position + BLOCK]
        name = head[:100].rstrip(b"\0").decode("utf-8", "replace").removeprefix("package/")
        if name not in MODES or name in files:
            return f"unexpected or repeated file: {name!r}"
        digits = head[124:134]
        if not digits.isdigit() or head != header(name, size := int(digits, 8)):
            return f"not the header npm writes for {name}"
        start = position + BLOCK
        position = start + -(-size // BLOCK) * BLOCK
        files[name] = data[start : start + size]
        if len(data) < position or data[start + size : position].strip(b"\0"):
            return f"cut off or badly padded: {name}"
    if data[position:] != bytes(2 * BLOCK):
        return "not the end npm writes"
    if files.keys() != MODES.keys():
        return f"missing files: {sorted(MODES.keys() - files.keys())}"
    try:
        manifest = json.loads(files["package.json"].decode("utf-8"))
    except (ValueError, RecursionError) as exc:
        return f"unreadable package.json: {exc}"
    if not isinstance(manifest, dict) or manifest.get("name") != NAME:
        return "another package name"
    version = manifest.get("version")
    if not isinstance(version, str) or f"mcp-v{version}" != tag:
        return "the version is not the tag's"
    if "publishConfig" in manifest:
        return "publishConfig is not allowed"
    return None


if __name__ == "__main__":
    with open(sys.argv[1], "rb") as handle:
        found = problem(handle.read(), sys.argv[2])
    if found:
        sys.exit(f"::error::{found}")
