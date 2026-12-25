"""The publish job's tarball check: what it lets through and what it stops."""

import gzip
import io
import json
import tarfile
import unittest

from check_npm_tarball import FILES, NAME, problem

TAG = "mcp-v1.2.3"
MANIFEST = {"name": NAME, "version": "1.2.3"}


def _tar(manifest: object = MANIFEST, *, names: list[str] | None = None, link: str = "") -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name in sorted(FILES) if names is None else names:
            info = tarfile.TarInfo(f"package/{name}")
            body = json.dumps(manifest).encode() if name == "package.json" else b"x" * 700
            if name == link:
                info.type, info.linkname, body = tarfile.SYMTYPE, "elsewhere", b""
            info.size = len(body)
            archive.addfile(info, io.BytesIO(body))
    return out.getvalue()


class NpmTarballTests(unittest.TestCase):
    def _refused(self, data: bytes, message: str, tag: str = TAG) -> None:
        self.assertRegex(problem(gzip.compress(data), tag) or "accepted", message)

    def test_the_expected_package_passes(self) -> None:
        self.assertIsNone(problem(gzip.compress(_tar()), TAG))

    def test_the_manifest_has_to_match(self) -> None:
        for manifest, message in (
            ({**MANIFEST, "publishConfig": {}}, "publishConfig"),
            ({**MANIFEST, "publishConfig": {"registry": "https://example.invalid"}}, "publishConfig"),
            ({**MANIFEST, "name": "other"}, "name"),
            ({**MANIFEST, "version": "9.9.9"}, "version"),
            ({**MANIFEST, "version": ["1.2.3"]}, "version"),
            ([], "name"),
        ):
            with self.subTest(manifest=manifest):
                self._refused(_tar(manifest), message)
        self._refused(_tar(), "version", tag="mcp-v1.2.4")

    def test_the_files_have_to_match(self) -> None:
        names = sorted(FILES)
        self._refused(_tar(names=[*names, ".npmrc"]), "unexpected or missing")
        self._refused(_tar(names=[*names, "package.json"]), "unexpected or missing")
        self._refused(_tar(names=[*names, "dist/../package.json"]), "unexpected or missing")
        self._refused(_tar(names=names[1:]), "unexpected or missing")
        self._refused(_tar(names=[]), "unexpected or missing")
        self._refused(_tar(link="dist/stdio.js"), "not a plain file")
        self._refused(_tar(link="package.json"), "not a plain file")

    def test_every_byte_has_to_belong_to_a_file(self) -> None:
        good = _tar()
        end = len(good.rstrip(b"\0")) // 512 * 512 + 512
        self._refused(good + b"more", "data after")
        self._refused(good + good, "data after")
        self._refused(good[:end] + b"\0" * 512 + _tar({**MANIFEST, "publishConfig": {}}), "data after")
        for kind in (tarfile.XHDTYPE, tarfile.XGLTYPE):  # npm would read names from these
            extra = io.BytesIO()
            with tarfile.open(fileobj=extra, mode="w", format=tarfile.USTAR_FORMAT) as archive:
                info = tarfile.TarInfo("pax")
                body = b"19 comment=whatever\n"
                body = f"{len(body)}".encode() + body[2:]
                info.type, info.size = kind, len(body)
                archive.addfile(info, io.BytesIO(body))
            with self.subTest(kind=kind):
                self._refused(extra.getvalue()[:1024] + good, "extension header|not a plain file")

    def test_a_damaged_file_is_refused(self) -> None:
        raw = gzip.compress(_tar())
        for damaged in (raw[:-20], raw + b"tail", b"", b"text"):
            with self.subTest(size=len(damaged)):
                self.assertIsNotNone(problem(damaged, TAG))


if __name__ == "__main__":
    unittest.main()
