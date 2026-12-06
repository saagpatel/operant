"""Offline checks for public export source bindings."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from operant_lab import export, public_contract
from operant_lab.public_generation import write_generation_manifest, write_json_atomic

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "lab" / "public"


class PublicExportBindingTests(unittest.TestCase):
    def copy_public(self) -> Path:
        temporary = self.enterContext(tempfile.TemporaryDirectory())
        return shutil.copytree(PUBLIC, Path(temporary) / "public")

    def rebind_copy(self, commit: str | None) -> Path:
        public = self.copy_public()
        benchmark = json.loads((public / "benchmark-card.json").read_bytes())
        for path in sorted(public.rglob("*.json")):
            data = json.loads(path.read_bytes())
            binding = data.get("evidence_binding")
            if binding == benchmark["evidence_binding"]:
                if commit is None:
                    del binding["export_source"]
                else:
                    binding["export_source"] = {"commit": commit, "kind": "git-commit"}
                write_json_atomic(path, data)
        write_generation_manifest(public)
        return public

    def test_checked_in_public_artifacts(self) -> None:
        self.assertEqual([], public_contract.validate_public_artifacts(PUBLIC))

    def test_one_changed_public_byte_fails(self) -> None:
        public = self.copy_public()
        path = public / "methodology.md"
        data = path.read_bytes()
        path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        self.assertIn(
            "generation manifest: artifact bytes changed: methodology.md",
            public_contract.validate_public_artifacts(public),
        )

    def test_commit_with_different_protocol_bytes_fails(self) -> None:
        # This later commit changed the scorer blobs while retaining the exporter.
        public = self.rebind_copy("57bebca2a69f9020aad01f5ae955950563058f31")
        self.assertEqual(
            [
                "benchmark-card.json: evidence binding current_public_protocol "
                "does not match the export commit bytes"
            ],
            public_contract.validate_public_artifacts(public),
        )

    def test_missing_commit_names_it_and_requests_full_history(self) -> None:
        commit = "0" * 40
        public = self.rebind_copy(commit)
        self.assertEqual(
            [f"benchmark-card.json: export commit {commit} is unavailable; fetch full history"],
            public_contract.validate_public_artifacts(public),
        )

    def test_legacy_card_checks_the_live_checkout(self) -> None:
        public = self.rebind_copy(None)
        exporter_error = (
            "benchmark-card.json: evidence binding exporter digest does not match "
            "the current exporter"
        )
        protocol_error = (
            "benchmark-card.json: evidence binding current_public_protocol does not match "
            "the current checkout bytes"
        )
        self.assertEqual(
            [exporter_error, protocol_error],
            public_contract.validate_public_artifacts(public),
        )

    def test_export_marks_only_hash_bound_source_drift_dirty(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        bound_paths = public_contract.EXPORT_SOURCE_PATHS
        for path in bound_paths:
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"fixture source\n")
        commit = "a" * 40
        digests = {
            path: hashlib.sha256((root / path).read_bytes()).hexdigest() for path in bound_paths
        }
        with (
            patch.object(export, "ROOT", root),
            patch.object(export, "git_export_head", return_value=commit),
            patch.object(export, "git_export_digests", return_value=digests),
        ):
            clean = export.build_evidence_binding(root / "results")
            (root / "score_operant.py").write_bytes(b"changed fixture source\n")
            dirty = export.build_evidence_binding(root / "results")
            with self.assertRaisesRegex(RuntimeError, "commit hash-bound source changes"):
                export.export_public_artifacts(root / "results", root / "lab" / "public")

        self.assertEqual({"commit": commit, "kind": "git-commit"}, clean["export_source"])
        self.assertEqual({**clean["export_source"], "dirty": True}, dirty["export_source"])


if __name__ == "__main__":
    unittest.main()
