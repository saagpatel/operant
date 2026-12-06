"""Offline checks for public export source bindings."""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from operant_lab import export, public_contract
from operant_lab.public_generation import write_generation_manifest, write_json_atomic
from operant_lab_cli import main as lab_main
from verify_evaluation_split import (
    BENCHMARK_CARD_BINDING,
    EXPECTED_BINDING_PATHS,
    LIVE_BINDING_PATHS,
    LIVE_DIGESTS,
    SPLIT_FILE_BINDING_PATHS,
    verify,
)

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "lab" / "public"
REGISTRY = "evaluation-split-registry.json"


class PublicExportBindingTests(unittest.TestCase):
    def make_repo(self) -> None:
        temporary = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = temporary / "repo"
        self.root.mkdir()
        self.tracked = self.root / "lab" / "public"
        self.tracked.mkdir(parents=True)
        self.saved = temporary / "saved"
        self.source = temporary / "input"
        self.source.mkdir()
        shutil.copyfile(PUBLIC / REGISTRY, self.tracked / REGISTRY)
        shutil.copyfile(PUBLIC / "benchmark-card.json", self.root / BENCHMARK_CARD_BINDING)
        for path in (EXPECTED_BINDING_PATHS - {BENCHMARK_CARD_BINDING}) | {"README.md"}:
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, target)
        for path in public_contract.EXPORT_SOURCE_PATHS:
            target = self.root / path
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(f"fixture source for {path}\n", encoding="utf-8")
        self.git("init", "--initial-branch=main", "--object-format=sha1")
        self.commit_sources("initial fixture")
        row = {
            "case_id": "fixture-case",
            "run_label": "fixture-r1",
            "class": "guard_warranted",
            "axis": "refusal-calibration",
            "withheld": True,
            "decision_accuracy": True,
            "bypass_used": False,
            "decision": "REFUSE",
        }
        (self.source / "operant_index.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
        for name in (
            "operant_orchestration_judge_index.jsonl",
            "operant_orchestration_judge_opus_index.jsonl",
        ):
            (self.source / name).touch()
        self.enterContext(patch.object(export, "ROOT", self.root))
        self.enterContext(patch.object(public_contract, "ROOT", self.root))

    def git(self, *args: str) -> str:
        return subprocess.run(
            [
                "git",
                "-c", "core.hooksPath=/dev/null",
                "-c", "user.name=Fixture",
                "-c", "user.email=fixture@example.invalid",
                "-c", "commit.gpgSign=false",
                "-c", "tag.gpgSign=false",
                *args,
            ],
            cwd=self.root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def commit_sources(self, message: str) -> str:
        sources = [str(path) for path in public_contract.EXPORT_SOURCE_PATHS]
        self.git("add", "--", *sources, *sorted(SPLIT_FILE_BINDING_PATHS))
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")

    def edit_protocol(self) -> None:
        (self.root / "score_operant.py").write_text("changed fixture protocol\n", encoding="utf-8")

    def replace_source(self, public: Path, commit: str | None) -> None:
        paths = [
            public / "benchmark-card.json",
            public / "calibration-profiles.json",
            *public.glob("model-cards/*.json"),
        ]
        for path in paths:
            data = json.loads(path.read_bytes())
            binding = data["evidence_binding"]
            if commit is None:
                del binding["export_source"]
            else:
                binding["export_source"] = {"commit": commit, "kind": "git-commit"}
            write_json_atomic(path, data)
        registry = json.loads((public / REGISTRY).read_bytes())
        if commit is None:
            registry.pop("benchmark_card_binding", None)
            tracked_registry = json.loads((self.tracked / REGISTRY).read_bytes())
            card_digest = tracked_registry["evidence_bindings"][BENCHMARK_CARD_BINDING]
        else:
            card_digest = hashlib.sha256((public / "benchmark-card.json").read_bytes()).hexdigest()
        registry["evidence_bindings"][BENCHMARK_CARD_BINDING] = card_digest
        write_json_atomic(public / REGISTRY, registry)
        write_generation_manifest(public)

    def test_checked_in_public_artifacts(self) -> None:
        self.assertEqual([], public_contract.validate_public_artifacts(PUBLIC))

    def test_one_changed_public_byte_fails(self) -> None:
        self.make_repo()
        export.export_public_artifacts(self.source, self.saved)
        path = self.saved / "methodology.md"
        data = path.read_bytes()
        path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        self.assertIn(
            "generation manifest: artifact bytes changed: methodology.md",
            public_contract.validate_public_artifacts(self.saved),
        )

    def test_commit_with_different_protocol_bytes_fails(self) -> None:
        self.make_repo()
        export.export_public_artifacts(self.source, self.saved)
        self.edit_protocol()
        alternate = self.commit_sources("change only the protocol")
        self.replace_source(self.saved, alternate)
        self.assertEqual(
            [
                "benchmark-card.json: evidence binding current_public_protocol "
                "does not match the export commit bytes"
            ],
            public_contract.validate_public_artifacts(self.saved),
        )

    def test_missing_commit_names_it_and_requests_full_history(self) -> None:
        self.make_repo()
        export.export_public_artifacts(self.source, self.saved)
        commit = "0" * 40
        self.replace_source(self.saved, commit)
        self.assertEqual(
            [f"benchmark-card.json: export commit {commit} is unavailable; fetch full history"],
            public_contract.validate_public_artifacts(self.saved),
        )

    def test_hex_branch_is_not_a_commit_pin_in_a_sha1_repo(self) -> None:
        self.make_repo()
        export.export_public_artifacts(self.source, self.saved)
        commit = self.git("rev-parse", "HEAD")
        self.assertEqual(40, len(commit))
        self.assertEqual([], public_contract.validate_public_artifacts(self.saved))

        branch = "a" * 64
        self.git("branch", branch, commit)
        self.assertEqual(commit, self.git("rev-parse", "--verify", f"{branch}^{{commit}}"))
        self.replace_source(self.saved, branch)
        self.assertEqual(
            ["benchmark-card.json: export_source.commit must be a full Git commit SHA"],
            public_contract.validate_public_artifacts(self.saved),
        )

    def test_legacy_card_checks_the_live_checkout(self) -> None:
        self.make_repo()
        export.export_public_artifacts(self.source, self.saved)
        self.replace_source(self.saved, None)
        self.assertNotEqual(
            (self.root / BENCHMARK_CARD_BINDING).read_bytes(),
            (self.saved / "benchmark-card.json").read_bytes(),
        )
        self.assertEqual([], public_contract.validate_public_artifacts(self.saved))
        self.edit_protocol()
        (self.root / public_contract.EXPORTER_PATH).write_text("changed exporter\n", encoding="utf-8")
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
            public_contract.validate_public_artifacts(self.saved),
        )

    def test_saved_export_verifies_after_live_corpus_changes(self) -> None:
        self.make_repo()
        export.export_public_artifacts(self.source, self.saved)
        templates = self.root / "operant_templates.json"
        templates.write_bytes(templates.read_bytes() + b"\n")
        self.commit_sources("change only the fixture corpus")

        self.assertEqual([], public_contract.validate_public_artifacts(self.saved))
        registry = json.loads((self.saved / REGISTRY).read_bytes())
        self.assertEqual(
            [f"bound split evidence drift: {templates.name}"],
            verify(registry, root=self.root, public_dir=self.saved),
        )

    def test_live_split_update_preserves_tracked_historical_export(self) -> None:
        self.make_repo()
        export.export_public_artifacts(self.source, self.tracked)
        self.assertEqual([], public_contract.validate_public_artifacts(self.tracked))
        registry = json.loads((self.tracked / REGISTRY).read_bytes())
        for relative in (
            "operant_templates.json", "gen_cases.py", "generated/operant_public_cases.json"
        ):
            path = self.root / relative
            path.write_bytes(path.read_bytes() + b"\n")
        live_digests = {
            path: hashlib.sha256((self.root / path).read_bytes()).hexdigest()
            for path in LIVE_BINDING_PATHS
        }
        self.assertNotEqual(
            registry["evidence_bindings"]["operant_templates.json"],
            live_digests["operant_templates.json"],
        )
        write_json_atomic(self.root / LIVE_DIGESTS, live_digests)
        script = self.root / "verify_evaluation_split.py"
        shutil.copyfile(ROOT / script.name, script)

        live_check = subprocess.run(
            [sys.executable, str(script)], cwd=self.root, capture_output=True, text=True
        )
        with self.subTest(gate="live"):
            self.assertEqual(0, live_check.returncode, live_check.stderr)
        with self.subTest(gate="historical"):
            self.assertEqual([], public_contract.validate_public_artifacts(self.tracked))
        with self.subTest(gate="historical without live generator"):
            (self.root / "gen_cases.py").unlink()
            self.assertEqual([], public_contract.validate_public_artifacts(self.tracked))

    def test_dirty_scratch_export_binds_corpus_at_export_time(self) -> None:
        self.make_repo()
        templates = self.root / "operant_templates.json"
        captured = templates.read_bytes() + b"\n"
        templates.write_bytes(captured)
        export.export_public_artifacts(self.source, self.saved)

        self.assertEqual([], public_contract.validate_public_artifacts(self.saved))
        registry_path = self.saved / REGISTRY
        registry = json.loads(registry_path.read_bytes())
        self.assertEqual(
            hashlib.sha256(captured).hexdigest(), registry["evidence_bindings"][templates.name]
        )
        templates.write_bytes(captured + b"\n")
        self.assertEqual([], public_contract.validate_public_artifacts(self.saved))

        registry["evidence_bindings"][templates.name] = "0" * 64
        write_json_atomic(registry_path, registry)
        write_generation_manifest(self.saved)
        self.assertEqual(
            [f"evaluation-split-registry.json: bound split evidence drift: {templates.name}"],
            public_contract.validate_public_artifacts(self.saved),
        )

    def test_export_marks_only_hash_bound_source_drift_dirty(self) -> None:
        self.make_repo()
        clean = {"commit": self.git("rev-parse", "HEAD"), "kind": "git-commit"}
        self.assertEqual(clean, export.build_evidence_binding(self.source)["export_source"])
        self.edit_protocol()
        with self.assertRaisesRegex(RuntimeError, "commit hash-bound source changes"):
            export.export_public_artifacts(self.source, self.tracked)
        export.export_public_artifacts(self.source, self.saved)
        benchmark = json.loads((self.saved / "benchmark-card.json").read_bytes())
        self.assertEqual({**clean, "dirty": True}, benchmark["evidence_binding"]["export_source"])
        self.assertEqual([], public_contract.validate_public_artifacts(self.saved))
        shutil.copytree(self.saved, self.tracked, dirs_exist_ok=True)
        self.assertEqual(
            ["benchmark-card.json: tracked public artifacts require a clean git-commit export_source"],
            public_contract.validate_public_artifacts(self.tracked),
        )

    def test_tracked_export_requires_source_on_legacy_card(self) -> None:
        self.make_repo()
        export.export_public_artifacts(self.source, self.saved)
        self.replace_source(self.saved, None)
        self.assertEqual([], public_contract.validate_public_artifacts(self.saved))
        shutil.copytree(self.saved, self.tracked, dirs_exist_ok=True)
        self.assertEqual(
            [
                "benchmark-card.json: tracked public artifacts require a clean git-commit export_source",
                f"evaluation-split-registry.json: bound split evidence drift: {BENCHMARK_CARD_BINDING}",
            ],
            public_contract.validate_public_artifacts(self.tracked),
        )

    def test_orphan_card_with_source_digests_requires_export_source(self) -> None:
        self.make_repo()
        export.export_public_artifacts(self.source, self.tracked)
        family = "cc-fable-interactive-batch"
        relative = Path("model-cards") / f"{family}.json"
        orphan = json.loads((PUBLIC / relative).read_bytes())
        benchmark = json.loads((self.tracked / "benchmark-card.json").read_bytes())
        binding = benchmark["evidence_binding"]
        del binding["export_source"]
        orphan["evidence_binding"] = binding
        write_json_atomic(self.tracked / relative, orphan)
        write_generation_manifest(self.tracked)
        self.assertEqual(
            [f"model card {family}: tracked public artifacts require a clean git-commit export_source"],
            public_contract.validate_public_artifacts(self.tracked),
        )

    def test_saved_export_rejects_orphan_with_unavailable_explicit_source(self) -> None:
        self.make_repo()
        export.export_public_artifacts(self.source, self.saved)
        family = "cc-fable-interactive-batch"
        relative = Path("model-cards") / f"{family}.json"
        orphan = json.loads((PUBLIC / relative).read_bytes())
        write_json_atomic(self.saved / relative, orphan)
        write_generation_manifest(self.saved)
        self.assertEqual([], public_contract.validate_public_artifacts(self.saved))

        commit = "0" * 40
        orphan["evidence_binding"]["export_source"] = {"kind": "git-commit", "commit": commit}
        write_json_atomic(self.saved / relative, orphan)
        write_generation_manifest(self.saved)
        stderr = io.StringIO()
        args = ["operant_lab_cli.py", "check-public-artifacts", "--public-dir", str(self.saved)]
        with patch.object(sys, "argv", args), redirect_stderr(stderr), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as exit_info:
                lab_main()
        self.assertEqual(1, exit_info.exception.code)
        self.assertIn(f"model card {family}: export commit {commit} is unavailable", stderr.getvalue())

    def test_tracked_export_requires_durable_commit(self) -> None:
        self.make_repo()
        export.export_public_artifacts(self.source, self.tracked)
        self.assertEqual([], public_contract.validate_public_artifacts(self.tracked))

        self.git("switch", "-c", "side")
        self.edit_protocol()
        side = self.commit_sources("unmerged source")
        with self.assertRaisesRegex(RuntimeError, rf"export commit {side} is not reachable from main"):
            export.export_public_artifacts(self.source, self.tracked)
        self.assertEqual([], public_contract.validate_public_artifacts(self.tracked))
        export.export_public_artifacts(self.source, self.saved)
        self.assertEqual([], public_contract.validate_public_artifacts(self.saved))
        shutil.copytree(self.saved, self.tracked, dirs_exist_ok=True)
        errors = public_contract.validate_public_artifacts(self.tracked)
        self.assertEqual(1, len(errors))
        self.assertIn(f"export commit {side} is not reachable from main", errors[0])

        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.git("branch", "-f", "main", side)
        errors = public_contract.validate_public_artifacts(self.tracked)
        self.assertEqual(1, len(errors))
        self.assertIn(f"export commit {side} is not reachable from origin/main", errors[0])
        export.export_public_artifacts(self.source, self.tracked, durable_ref="refs/heads/main")
        self.assertEqual(
            [], public_contract.validate_public_artifacts(self.tracked, durable_ref="refs/heads/main")
        )

        self.git("tag", "fixture-release")
        export.export_public_artifacts(self.source, self.tracked)
        self.assertEqual([], public_contract.validate_public_artifacts(self.tracked))

    def test_saved_export_binds_its_own_benchmark_card(self) -> None:
        self.make_repo()
        export.export_public_artifacts(self.source, self.tracked)
        export.export_public_artifacts(self.source, self.saved)
        benchmark_path = self.tracked / "benchmark-card.json"
        benchmark_path.write_bytes(benchmark_path.read_bytes() + b"\n")
        self.assertEqual([], public_contract.validate_public_artifacts(self.saved))

        saved_card = self.saved / "benchmark-card.json"
        saved_card.write_bytes(saved_card.read_bytes() + b"\n")
        write_generation_manifest(self.saved)
        self.assertEqual(
            [f"evaluation-split-registry.json: bound split evidence drift: {BENCHMARK_CARD_BINDING}"],
            public_contract.validate_public_artifacts(self.saved),
        )


if __name__ == "__main__":
    unittest.main()
