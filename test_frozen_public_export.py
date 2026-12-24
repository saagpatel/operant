"""The frozen-export exemption applies to one exact export and nothing else.

Only the first test depends on which export is checked in. The others rebind a copy
to synthetic digests, so regenerating lab/public does not affect them.
"""

import hashlib
import json
import os
import shutil
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path
from typing import Any

from operant_lab import public_contract, public_generation

ROOT = Path(__file__).resolve().parent
REGISTRY = "evaluation-split-registry.json"
MANIFEST = public_generation.GENERATION_MANIFEST_NAME
OLD_DIGEST = "0" * 64
STALE_CODE = ("current exporter", "current_public_protocol does not match")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rebind(value: Any, exporter: str, protocol: dict[str, str]) -> None:
    """Point every evidence binding in a public JSON value at the given code."""
    if isinstance(value, list):
        for item in value:
            rebind(item, exporter, protocol)
    if not isinstance(value, dict):
        return
    if "exporter_sha256" in value and "current_public_protocol" in value:
        value["exporter_sha256"] = exporter
        value["current_public_protocol"] = protocol
        bound = {
            key: value[key]
            for key in (
                "source_indexes",
                "lab_receipts",
                "current_public_corpus",
                "current_public_protocol",
                "private_case_overlays",
                "receipt_lineage",
            )
        }
        value["source_bundle_sha256"] = hashlib.sha256(
            json.dumps(bound, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    for item in value.values():
        rebind(item, exporter, protocol)


class CheckedInExportTests(unittest.TestCase):
    def test_checked_in_export_passes(self) -> None:
        self.assertEqual(
            public_contract.validate_public_artifacts(ROOT / "lab" / "public"), []
        )


class FrozenExportExemptionTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.public = Path(tmp.name) / "public"
        shutil.copytree(ROOT / "lab" / "public", self.public)
        self.manifest = self.public / MANIFEST

    def bind(self, exporter: str, protocol: dict[str, str]) -> None:
        for path in self.public.rglob("*.json"):
            if path != self.manifest:
                value = json.loads(path.read_text())
                rebind(value, exporter, protocol)
                path.write_text(json.dumps(value))
        public_generation.write_generation_manifest(self.public)

    def record_old_registry(self) -> str:
        """Make the manifest record other registry bytes; return its digest."""
        manifest = json.loads(self.manifest.read_text())
        del manifest["generation_sha256"]
        manifest["artifacts"][REGISTRY]["sha256"] = OLD_DIGEST
        digest = public_generation._generation_sha256(manifest)
        self.manifest.write_text(json.dumps({**manifest, "generation_sha256": digest}))
        return digest

    def freeze(self) -> None:
        """Build an export of older code with an amended registry, and pin it."""
        names = public_contract.CURRENT_BINDING_PATHS["current_public_protocol"]
        self.bind(OLD_DIGEST, dict.fromkeys(names, OLD_DIGEST))
        pins = unittest.mock.patch.multiple(
            public_generation,
            FROZEN_EXPORT_GENERATION_SHA256=self.record_old_registry(),
            FROZEN_EXPORT_AMENDED_ARTIFACTS={REGISTRY: sha256(self.public / REGISTRY)},
        )
        pins.start()
        self.addCleanup(pins.stop)

    def errors(self) -> list[str]:
        return public_contract.validate_public_artifacts(self.public)

    def is_frozen(self) -> bool:
        return public_generation.verify_generation_manifest(self.public)[1]

    def assert_live_comparison(self, errors: list[str]) -> None:
        for text in STALE_CODE:
            self.assertTrue(any(text in error for error in errors), (text, errors))

    def test_frozen_export_passes(self) -> None:
        self.freeze()
        self.assertEqual(self.errors(), [])
        self.assertTrue(self.is_frozen())

    def test_regenerated_export_passes_the_live_comparison(self) -> None:
        paths = public_contract.CURRENT_BINDING_PATHS["current_public_protocol"]
        self.bind(
            sha256(ROOT / "operant_lab" / "export.py"),
            {name: sha256(ROOT / path) for name, path in paths.items()},
        )
        self.assertFalse(self.is_frozen())
        self.assertEqual(self.errors(), [])

    def test_any_changed_artifact_fails_and_loses_the_exemption(self) -> None:
        self.freeze()
        names = [
            path.relative_to(self.public).as_posix()
            for path in sorted(self.public.rglob("*"))
            if path.is_file() and path != self.manifest
        ]
        for name in names:
            with self.subTest(name=name):
                path = self.public / name
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                errors = self.errors()
                path.write_bytes(original)
                self.assertIn(
                    f"generation manifest: artifact bytes changed: {name}", errors
                )
                self.assert_live_comparison(errors)

    def test_rebuilt_manifest_gets_the_live_comparison(self) -> None:
        self.freeze()
        public_generation.write_generation_manifest(self.public)
        self.assertFalse(self.is_frozen())
        self.assert_live_comparison(self.errors())

    def test_naming_the_frozen_generation_does_not_forge_it(self) -> None:
        self.freeze()
        card = self.public / "benchmark-card.json"
        card.write_bytes(card.read_bytes() + b"\n")
        manifest = public_generation.write_generation_manifest(self.public)
        manifest["generation_sha256"] = (
            public_generation.FROZEN_EXPORT_GENERATION_SHA256
        )
        self.manifest.write_text(json.dumps(manifest))
        errors = self.errors()
        self.assertIn("generation manifest: generation digest mismatch", errors)
        self.assert_live_comparison(errors)

    def test_amendment_applies_only_to_the_frozen_export(self) -> None:
        self.freeze()
        # Another valid manifest that also records the registry's older digest.
        readme = self.public / "README.md"
        readme.write_bytes(readme.read_bytes() + b"\n")
        public_generation.write_generation_manifest(self.public)
        self.record_old_registry()
        errors = self.errors()
        self.assertEqual(
            [error for error in errors if error.startswith("generation manifest")],
            [f"generation manifest: artifact bytes changed: {REGISTRY}"],
        )
        self.assert_live_comparison(errors)

    def test_manifest_is_read_once(self) -> None:
        reads = []
        read_text = Path.read_text

        def counting(target: Path, *args: Any, **kwargs: Any) -> str:
            if target == self.manifest:
                reads.append(target)
            return read_text(target, *args, **kwargs)

        with unittest.mock.patch.object(Path, "read_text", counting):
            public_generation.verify_generation_manifest(self.public)
        self.assertEqual(len(reads), 1)

    def test_fifo_manifest_is_refused_without_opening_it(self) -> None:
        self.manifest.unlink()
        os.mkfifo(self.manifest)
        result: list[str] = []
        worker = threading.Thread(
            target=lambda: result.extend(self.errors()), daemon=True
        )
        worker.start()
        worker.join(timeout=20)
        self.assertFalse(worker.is_alive(), "the checker opened the FIFO")
        self.assertIn("generation manifest: missing regular commit marker", result)


if __name__ == "__main__":
    unittest.main()
