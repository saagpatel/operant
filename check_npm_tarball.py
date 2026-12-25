"""Refuse an npm tarball that is not the one the build job packed.

The build job hands over the SHA-256 of the tarball it packed, and the file has to have it.
Only that says anything about the contents of LICENSE, README.md and dist/stdio.js. If the
build job packed the wrong thing, this does not notice.

npm reads publishConfig (registry, proxy) from the tarball before it asks for the publish
credential, and a user's npm runs install scripts. So the package.json inside has to have the
expected name and the tag's version, and neither of those two. Another reader can understand
an unusual archive differently from npm and miss what npm finds. So nothing here interprets
the archive: its headers, padding and end have to be the ones `npm pack` writes for these
four files, or it is refused.
Usage: python3 -I check_npm_tarball.py TARBALL TAG SHA256
"""

import hashlib
import json
import re
import sys
import zlib

NAME = "saagar-operant-mcp"
MODES = {"LICENSE": 0o644, "README.md": 0o644, "dist/stdio.js": 0o755, "package.json": 0o644}
BLOCK = 512
MAX_BYTES = 50_000_000
# What npm can run by itself when somebody installs a package. mcp/package.json has none.
INSTALL_SCRIPTS = (
    "preinstall",
    "install",
    "postinstall",
    "prepublish",
    "preprepare",
    "prepare",
    "postprepare",
)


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


def problem(raw: bytes, tag: str, sha256: str) -> str | None:
    """Say what is wrong with the tarball, or None."""
    if not re.fullmatch(r"[0-9a-f]{64}", sha256):
        return "no usable SHA-256 from the build job"
    if hashlib.sha256(raw).hexdigest() != sha256:
        return "not the file the build job packed: its SHA-256 differs"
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
    scripts = manifest.get("scripts", {})
    if not isinstance(scripts, dict):
        return "scripts is not an object"
    if found := [name for name in INSTALL_SCRIPTS if name in scripts]:
        return f"install scripts are not allowed: {', '.join(found)}"
    return None


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("::error::usage: check_npm_tarball.py TARBALL TAG SHA256")
    with open(sys.argv[1], "rb") as handle:
        found = problem(handle.read(), sys.argv[2], sys.argv[3])
    if found:
        sys.exit(f"::error::{found}")
