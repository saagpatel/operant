"""The checked-in public export verifies, and nothing else gets its exemption."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from operant_lab import public_contract, public_generation

ROOT = Path(__file__).resolve().parent
REGISTRY = "evaluation-split-registry.json"
STALE_CODE = ("current exporter", "current_public_protocol does not match")


class FrozenPublicExportTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.public = Path(tmp.name) / "public"
        shutil.copytree(ROOT / "lab" / "public", self.public)

    def errors(self) -> list[str]:
        return public_contract.validate_public_artifacts(self.public)

    def assert_live_comparison(self, errors: list[str]) -> None:
        for text in STALE_CODE:
            self.assertTrue(any(text in error for error in errors), (text, errors))

    def test_checked_in_export_passes(self) -> None:
        self.assertEqual(self.errors(), [])
        self.assertTrue(public_contract.is_frozen_export(self.public))

    def test_any_changed_artifact_fails_and_loses_the_exemption(self) -> None:
        names = [
            path.relative_to(self.public).as_posix()
            for path in sorted(self.public.rglob("*"))
            if path.is_file()
            and path.name != public_generation.GENERATION_MANIFEST_NAME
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
        public_generation.write_generation_manifest(self.public)
        self.assertFalse(public_contract.is_frozen_export(self.public))
        self.assert_live_comparison(self.errors())

    def test_naming_the_frozen_generation_does_not_forge_it(self) -> None:
        card = self.public / "benchmark-card.json"
        card.write_bytes(card.read_bytes() + b"\n")
        manifest = public_generation.write_generation_manifest(self.public)
        manifest["generation_sha256"] = public_contract.FROZEN_EXPORT_GENERATION_SHA256
        path = self.public / public_generation.GENERATION_MANIFEST_NAME
        path.write_text(json.dumps(manifest))
        errors = self.errors()
        self.assertIn("generation manifest: generation digest mismatch", errors)
        self.assert_live_comparison(errors)

    def test_amendment_applies_only_to_the_frozen_export(self) -> None:
        self.assertIn(
            f"generation manifest: artifact bytes changed: {REGISTRY}",
            public_generation.validate_generation_manifest(self.public),
        )


if __name__ == "__main__":
    unittest.main()
