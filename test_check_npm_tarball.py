"""The publish job's tarball check: what it lets through and what it stops."""

import gzip
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check_npm_tarball
from check_npm_tarball import INSTALL_SCRIPTS, MODES, NAME, header

ROOT = Path(__file__).resolve().parent

TAG = "mcp-v1.2.3"
MANIFEST = {"name": NAME, "version": "1.2.3"}
END = bytes(1024)
ORDER = ["LICENSE", "dist/stdio.js", "package.json", "README.md"]  # as npm pack writes them


def _file(name: str, body: bytes) -> bytes:
    return header(name, len(body)) + body + bytes(-len(body) % 512)


def _files(manifest: object = MANIFEST, *, readme: bytes = b"x" * 700) -> dict[str, bytes]:
    bodies = {name: b"x" * 700 for name in ORDER}
    bodies |= {"package.json": json.dumps(manifest).encode(), "README.md": readme}
    return {name: _file(name, body) for name, body in bodies.items()}


def problem(raw: bytes, tag: str) -> str | None:
    """The check with the right SHA-256, so that a test sees what the rest of it says."""
    return check_npm_tarball.problem(raw, tag, hashlib.sha256(raw).hexdigest())


def _with_checksum(head: bytes, total: int | None = None) -> bytes:
    if total is None:
        total = sum(head[:148]) + 8 * 32 + sum(head[156:])
    return head[:148] + f"{total:06o} \0".encode() + head[156:]


class NpmTarballTests(unittest.TestCase):
    def _refused(self, data: bytes, message: str, tag: str = TAG) -> None:
        self.assertRegex(problem(gzip.compress(data), tag) or "accepted", message)

    def test_a_header_is_what_npm_pack_wrote(self) -> None:
        """Copied from `npm pack` 11.21.3 for a LICENSE of 1069 bytes."""
        written = (
            b"package/LICENSE".ljust(100, b"\0")
            + b"000644 \0".ljust(24, b"\0")
            + b"0000002055 \0" + b"3560116604 \0" + b"010267 \0" + b"0"
            + bytes(100)
            + b"ustar\x0000"
            + bytes(64)
            + b"000000 \x00000000 \0"
        ).ljust(512, b"\0")
        self.assertEqual(header("LICENSE", 1069), written)

    def test_the_expected_package_passes(self) -> None:
        self.assertIsNone(problem(gzip.compress(b"".join(_files().values()) + END), TAG))

    def test_the_manifest_has_to_match(self) -> None:
        for manifest, message in (
            ({**MANIFEST, "publishConfig": {}}, "publishConfig"),
            ({**MANIFEST, "name": "other"}, "name"),
            ({**MANIFEST, "version": "9.9.9"}, "version"),
            ({**MANIFEST, "version": ["1.2.3"]}, "version"),
            ([], "name"),
        ):
            with self.subTest(manifest=manifest):
                self._refused(b"".join(_files(manifest).values()) + END, message)
        self._refused(b"".join(_files().values()) + END, "version", tag="mcp-v1.2.4")

    def test_other_contents_are_refused_by_their_hash(self) -> None:
        built = gzip.compress(b"".join(_files().values()) + END)
        packed = hashlib.sha256(built).hexdigest()
        files = _files()
        files["dist/stdio.js"] = _file("dist/stdio.js", b"other()\n")
        other = gzip.compress(b"".join(files.values()) + END)
        self.assertIsNone(problem(other, TAG))  # nothing but the hash tells them apart
        self.assertIsNone(check_npm_tarball.problem(built, TAG, packed))
        self.assertRegex(check_npm_tarball.problem(other, TAG, packed) or "accepted", "differs")

    def test_a_missing_or_malformed_hash_is_refused(self) -> None:
        built = gzip.compress(b"".join(_files().values()) + END)
        packed = hashlib.sha256(built).hexdigest()
        for given in ("", packed[:-1], packed + "0", packed.upper(), packed + "\n", "g" * 64):
            with self.subTest(given=given):
                self.assertRegex(
                    check_npm_tarball.problem(built, TAG, given) or "accepted", "no usable SHA-256"
                )

    def test_the_command_needs_the_hash(self) -> None:
        built = gzip.compress(b"".join(_files().values()) + END)
        with tempfile.TemporaryDirectory() as folder:
            tarball = Path(folder) / "package.tgz"
            tarball.write_bytes(built)
            for extra, passes in (
                ([hashlib.sha256(built).hexdigest()], True),
                (["0" * 64], False),
                ([""], False),
                ([], False),
            ):
                with self.subTest(extra=extra):
                    done = subprocess.run(
                        [sys.executable, "-I", ROOT / "check_npm_tarball.py", tarball, TAG, *extra],
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(done.returncode == 0, passes, done.stderr)
                    self.assertEqual("::error::" in done.stderr, not passes, done.stderr)

    def test_install_scripts_are_refused(self) -> None:
        for name in INSTALL_SCRIPTS:
            with self.subTest(name=name):
                manifest = {**MANIFEST, "scripts": {"test": "x", name: "node dist/stdio.js"}}
                self._refused(b"".join(_files(manifest).values()) + END, f"not allowed: {name}$")
        for scripts in (None, "install", ["install"]):
            self._refused(
                b"".join(_files({**MANIFEST, "scripts": scripts}).values()) + END, "not an object"
            )

    def test_the_scripts_of_this_package_pass(self) -> None:
        own = json.loads((ROOT / "mcp" / "package.json").read_text(encoding="utf-8"))
        self.assertIsNone(
            problem(gzip.compress(b"".join(_files(own).values()) + END), f"mcp-v{own['version']}")
        )

    def test_the_files_have_to_match(self) -> None:
        good = _files()
        everything = b"".join(good.values())
        for name in MODES:
            missing = b"".join(part for other, part in good.items() if other != name)
            self._refused(missing + END, "missing files")
            self._refused(everything + good[name] + END, "unexpected or repeated")
        other = good["LICENSE"].replace(b"package/LICENSE", b"package/.npmrc\0")
        self._refused(everything + other + END, "unexpected or repeated")
        self._refused(END, "missing files")

    def test_a_header_that_two_readers_understand_differently_is_refused(self) -> None:
        """npm skips or misreads each of these and then takes README.md's text for files."""
        hidden = b"".join(_files({**MANIFEST, "publishConfig": {}}).values())
        good = _files(readme=hidden)
        front = b"".join(part for name, part in good.items() if name != "README.md")
        head, body = good["README.md"][:512], good["README.md"][512:]
        self.assertIsNone(problem(gzip.compress(front + head + body + END), TAG))
        size = len(hidden)
        odd = {
            "link name": _with_checksum(head[:157] + b"x" + head[158:]),
            "symlink": _with_checksum(head[:156] + b"2" + head[157:]),
            "extension header": _with_checksum(head[:156] + b"x" + head[157:]),
            "0o size": _with_checksum(head[:124] + f"0o{size:o}".encode().ljust(12, b"\0") + head[136:]),
            "0_ size": _with_checksum(head[:124] + f"0_{size:o}".encode().ljust(12, b"\0") + head[136:]),
            "0o checksum": head[:148] + f"0o{sum(head[:148]) + 256 + sum(head[156:]):o}".encode().ljust(8, b"\0") + head[156:],
            "wrong checksum": _with_checksum(head, 1),
            "no magic": _with_checksum(head[:257] + bytes(8) + head[265:]),
            "prefix": _with_checksum(head[:345] + b"package" + head[352:]),
            "owner": _with_checksum(head[:265] + b"\xe9" + head[266:]),
        }
        for label, changed in odd.items():
            with self.subTest(label=label):
                self.assertEqual(len(changed), 512)
                self._refused(front + changed + body + END, "not the header npm writes")

    def test_every_byte_has_to_belong_to_a_file(self) -> None:
        everything = b"".join(_files().values())
        self._refused(everything, "not the end")
        self._refused(everything + bytes(512), "not the end")
        self._refused(everything + END + b"more", "not the end")
        self._refused(everything + END + everything + END, "not the end")
        self._refused(everything + bytes(512) + everything + END, "not the end")
        padded = _files()
        padded["LICENSE"] = padded["LICENSE"][:-1] + b"!"
        self._refused(b"".join(padded.values()) + END, "badly padded")
        self._refused(everything[:-600], "cut off")

    def test_only_one_whole_gzip_stream_passes(self) -> None:
        everything = b"".join(_files().values()) + END
        raw = gzip.compress(everything)
        half = len(everything) // 1024 * 512
        two = gzip.compress(everything[:half]) + gzip.compress(everything[half:])
        for damaged in (raw[:-20], raw + b"tail", raw + bytes(9), two, b"", b"text"):
            with self.subTest(size=len(damaged)):
                self.assertRegex(problem(damaged, TAG) or "accepted", "gzip")


if __name__ == "__main__":
    unittest.main()
