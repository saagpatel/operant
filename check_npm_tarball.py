"""Refuse an npm tarball that is not exactly the package this repository publishes.

npm reads publishConfig (registry, proxy) from the tarball before it asks for the publish
credential, so the publish job runs this first. Reads the file as data; standard library only.
Usage: python3 -I check_npm_tarball.py TARBALL TAG
"""

import gzip
import io
import json
import sys
import tarfile

NAME = "saagar-operant-mcp"
FILES = {"LICENSE", "README.md", "dist/stdio.js", "package.json"}


def problem(raw: bytes, tag: str) -> str | None:
    """Say what is wrong with the tarball, or None."""
    try:
        data = gzip.decompress(raw)
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
            members = archive.getmembers()
    except (OSError, EOFError, ValueError, tarfile.TarError) as exc:
        return f"not a readable tarball: {exc}"
    # Every byte has to belong to a plain file: header, content, padding, next header.
    # Extension headers, links, gaps and anything but zeros after the last file fail.
    position = 0
    for member in members:
        if member.type != tarfile.REGTYPE or member.offset != position:
            return f"not a plain file: {member.name!r}"
        if member.offset_data != position + tarfile.BLOCKSIZE:
            return f"extension header before {member.name!r}"
        blocks = -(-member.size // tarfile.BLOCKSIZE)
        position = member.offset_data + blocks * tarfile.BLOCKSIZE
    if data[position:].strip(b"\0"):
        return "data after the last file"
    if sorted(member.name for member in members) != sorted(f"package/{name}" for name in FILES):
        return "unexpected or missing files"
    start = next(m.offset_data for m in members if m.name == "package/package.json")
    size = next(m.size for m in members if m.name == "package/package.json")
    try:
        manifest = json.loads(data[start : start + size])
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
