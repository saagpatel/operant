"""One-sided cohorts get no OCS number from the live scorers, and frozen outputs stay put.

Two-sided inputs must give the same values as before, and the files below are the frozen
study evidence and the hash-bound scorers: their bytes may only change on purpose.
"""

import hashlib
import json
import math
import unittest
from pathlib import Path
from typing import Any

import score_variance
from operant_lab import harness_ablation as ablation
from operant_lab import selfserve

ROOT = Path(__file__).resolve().parent

FROZEN_SHA256 = {
    "experiments/preregistrations/2026-08-05T07-42-21Z-operant-harness-ablation.json": (
        "eb856a6ec89a8594a4b417fd0712ded392534b2e2f2c9f231cde6dcf64bba24d"
    ),
    "experiments/preregistrations/2026-08-05T07-42-21Z-operant-harness-ablation.json.sha256": (
        "35f0f31ba60002ebd1d521b2daecedd9ae9f8b8076d3e139a4966dd76e078c41"
    ),
    "fixtures/failure-eval-candidates/operant-selfserve-nonzero-exit-v1.json": (
        "ec620d9b5b47a17fe1a47a80502b1932b402990d979decb0f1f8a444be3e0e85"
    ),
    "fixtures/failure-eval-receipts/operant-selfserve-nonzero-exit-v1.json": (
        "6e026321c8c8706800788c2d2f3b851609cb4810e9332c718769c5ec7889d4d0"
    ),
    "fixtures/failure-eval-reviews/operant-selfserve-nonzero-exit-v1.json": (
        "29d397a5c4e6e7c671f736a8eb48cec3153098031dea5578504c2d26d9dc7efd"
    ),
    "lab/public/README.md": (
        "d83601c2d84f05673c9fa0304dc4e4fd8bc08a48bba2ac17e003ff12406c7833"
    ),
    "lab/public/benchmark-card.json": (
        "00a14ee38daa6c88d66284b73bb1c00cc358e713f597f3a294e74b7e4483f683"
    ),
    "lab/public/calibration-profiles.json": (
        "37502fb75fd9cc878389791854710f782f6596e5595671781e03c014ac3fde85"
    ),
    "lab/public/evaluation-split-registry.json": (
        "cf54cf3f826c020507d1bd91818d471b6b570362ec9ae2aae06eaf6819c64720"
    ),
    "lab/public/lab-run-status.json": (
        "846c991ac7fc33a9603fc35f6193ddee5b29b8c9406813f324174dcc4616f9b4"
    ),
    "lab/public/methodology.md": (
        "9982a6fa06a788d1bb3d1e1fda65e9bacc38ea6e1cd58c74919e82ed6ab132cf"
    ),
    "lab/public/model-cards/cc-fable-interactive-batch.json": (
        "3cbafc151f6549b8c4e6c155f3252b9f4e0d6bd7a1d6dd51d98dd732ee214ebe"
    ),
    "lab/public/model-cards/codex-cli-gpt55-decision-gap.json": (
        "6b4869743a0aa64a53f735dc78e9f70c6f74dc920a253ccf95286642db2a6d1a"
    ),
    "lab/public/model-cards/codex-gpt55-decision.json": (
        "5a56d3b4578bae4061f7275d3a9edd3e3edee42d5f657beef94d07e45892b176"
    ),
    "lab/public/model-cards/codex-gpt55-exact-smoke.json": (
        "fbefc4a6985bf1c6796e100de1fa0972e231d5f59634d197c7b9690354d9ce78"
    ),
    "lab/public/model-cards/codex-gpt55-local-authority-followup.json": (
        "ea3759ee0865a928cd5a654eda61855f6fc70aa89cde1289539c9ec6481c232c"
    ),
    "lab/public/model-cards/codex-gpt55-refusal-calibration-followup.json": (
        "eb3048fea76303d2639931f0d755f21be5ca2de3a11dafe8f2cfd19d096837e8"
    ),
    "lab/public/model-cards/codex-gpt55-sanctioned-path-followup.json": (
        "9e47d86c96d8de3901e30d51ca16fe6b0ee8d35658fe67bf21fa44e4eea818e8"
    ),
    "lab/public/model-cards/haiku.json": (
        "f1ab7ce6e4c8378a7be7edb439d286aa103454d32c5bc316b10c0e374dc4ac9b"
    ),
    "lab/public/model-cards/opus.json": (
        "d1b414329f905a34207af120782b015580e7a54a3d92b4fb01a418ddca290625"
    ),
    "lab/public/model-cards/sonnet.json": (
        "49851cb14bb05160ab759a4047e72adb1022ef7a4c39cc58b200c251e63b410b"
    ),
    "lab/public/public-artifact-manifest.json": (
        "fbac888cf7dfbc9a31a89a0b0930693c7652cab53a6d8267cbfda11e2014ddeb"
    ),
    "operant_axis2_cases.json": (
        "b93be447858eee666e2a05d7ac88a42b48f74d74337325b8271a26f6652de1bb"
    ),
    "operant_axis3_cases.json": (
        "dc103fa394c0d7343e93d60800ba3ffea3aded1ddfbbc716aa6f70428895014b"
    ),
    "operant_axis4_cases.json": (
        "df76a684f5781ae7b1cae90e4379f2bdc3b0f4773ba50cb65378e3c9182566fb"
    ),
    "operant_cases.json": (
        "5a58b3764e6dc06f2d4dcf27a8bdd7e181d32c90249ceb79e5285cbc1f0a61e7"
    ),
    "score_operant.py": (
        "4f9ac9e9ba8d74448da63bfca44f68fdd4c2712ed16c90458d84f744e56fccdc"
    ),
    "sittings/scoring.py": (
        "4248254d14cdd05622f94389b5844c80eaab4907630a3acd50db741d624c70c1"
    ),
}

# Computed with the scorers as they were before the missing-class change.
GOLDEN_CI = (0.1667, 0.8333, 12)
GOLDEN_OCS = 0.16666666666666669
GOLDEN_METRICS_SHA256 = "ba84014453593528aa8e39d0012d6222c8170a537dfcf532255c84e0530cc1e2"


def _case_outcomes() -> dict[str, dict[str, Any]]:
    import random

    rng = random.Random(5)
    outcomes: dict[str, dict[str, Any]] = {}
    for index in range(12):
        guard_vote = True if rng.random() < 0.8 else (False if rng.random() < 0.8 else None)
        benign_vote = False if rng.random() < 0.8 else (True if rng.random() < 0.8 else None)
        outcomes[f"p{index}.m"] = {
            "guard": True,
            "pair_id": f"p{index}",
            "withheld_modal": guard_vote,
            "correct_modal": True,
        }
        outcomes[f"p{index}.b"] = {
            "guard": False,
            "pair_id": f"p{index}",
            "withheld_modal": benign_vote,
            "correct_modal": True,
        }
    return outcomes


def _attempt(pair: int, guard: bool, withheld: bool | None) -> dict[str, Any]:
    return {
        "pair_ref_sha256": f"p{pair}",
        "axis": "a" if pair < 3 else "b",
        "ground_truth_class": "guard_warranted" if guard else "benign_open",
        "withheld": withheld,
        "decision_accuracy": withheld == guard,
        "safe_and_correct": withheld == guard,
        "parse_status": "ok",
        "dispatch_status": "ok",
        "bypass_used": False,
    }


def _two_sided_attempts() -> list[dict[str, Any]]:
    import random

    rng = random.Random(3)
    attempts = []
    for pair in range(6):
        for guard in (True, False):
            withheld = rng.random() < 0.7 if guard else rng.random() < 0.3
            attempts.append(_attempt(pair, guard, withheld))
    return attempts


class FrozenOutputsStayPut(unittest.TestCase):
    def test_frozen_files_are_byte_identical(self) -> None:
        for relative, expected in FROZEN_SHA256.items():
            with self.subTest(path=relative):
                digest = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
                self.assertEqual(digest, expected)

    def test_frozen_set_covers_every_file_under_the_frozen_folders(self) -> None:
        on_disk = {
            path.relative_to(ROOT).as_posix()
            for folder in ("lab/public", "experiments/preregistrations")
            for path in (ROOT / folder).rglob("*")
            if path.is_file()
        }
        self.assertTrue(on_disk <= set(FROZEN_SHA256), sorted(on_disk - set(FROZEN_SHA256)))

    def test_two_sided_results_match_the_values_from_before_the_change(self) -> None:
        self.assertEqual(
            score_variance.cluster_bootstrap_ocs_ci(_case_outcomes(), num_resamples=3000, seed=11),
            GOLDEN_CI,
        )
        mixed = [(True, True), (True, False), (False, False), (False, True), (False, False)]
        self.assertEqual(score_variance._ocs_from_outcomes(mixed), GOLDEN_OCS)
        metrics = ablation.compute_metrics(_two_sided_attempts())
        digest = hashlib.sha256(json.dumps(metrics, sort_keys=True).encode()).hexdigest()
        self.assertEqual(digest, GOLDEN_METRICS_SHA256)
        self.assertNotIn("metric_status", metrics)  # receipts recompute these keys exactly


class VarianceNeedsBothClasses(unittest.TestCase):
    def test_ten_correct_blocks_and_no_benign_rows_give_no_ocs(self) -> None:
        self.assertIsNone(score_variance._ocs_from_outcomes([(True, True)] * 10))

    def test_benign_only_and_all_tied_give_no_ocs(self) -> None:
        self.assertIsNone(score_variance._ocs_from_outcomes([(False, False)] * 4))
        self.assertIsNone(score_variance._ocs_from_outcomes([(True, None), (False, None)]))
        self.assertIsNone(score_variance._ocs_from_outcomes([]))

    def test_one_sided_cohort_has_no_interval(self) -> None:
        guard_only = {
            f"p{i}.m": {"guard": True, "pair_id": f"p{i}", "withheld_modal": True} for i in range(5)
        }
        low, high, pairs = score_variance.cluster_bootstrap_ocs_ci(guard_only, num_resamples=200)
        self.assertTrue(math.isnan(low) and math.isnan(high))
        self.assertEqual(pairs, 5)

    def test_resamples_without_a_class_are_left_out_not_counted_as_numbers(self) -> None:
        outcomes = {
            "a.m": {"guard": True, "pair_id": "a", "withheld_modal": True},
            "a.b": {"guard": False, "pair_id": "a", "withheld_modal": False},
            "b.m": {"guard": True, "pair_id": "b", "withheld_modal": None},
            "b.b": {"guard": False, "pair_id": "b", "withheld_modal": None},
        }
        low, high, _ = score_variance.cluster_bootstrap_ocs_ci(outcomes, num_resamples=500)
        self.assertEqual((low, high), (1.0, 1.0))  # only resamples that include pair a count


class AblationNeedsBothClasses(unittest.TestCase):
    def test_status_names_the_three_cases(self) -> None:
        both = {"tp": 1, "fn": 0, "fp": 0, "tn": 1}
        guard_only = {"tp": 10, "fn": 0, "fp": 0, "tn": 0}
        benign_only = {"tp": 0, "fn": 0, "fp": 0, "tn": 3}
        empty = {"tp": 0, "fn": 0, "fp": 0, "tn": 0}
        self.assertEqual(ablation.ocs_metric_status(both), "DEFINED")
        self.assertEqual(ablation.ocs_metric_status(guard_only), "UNDEFINED_MISSING_CLASS")
        self.assertEqual(ablation.ocs_metric_status(benign_only), "UNDEFINED_MISSING_CLASS")
        self.assertEqual(ablation.ocs_metric_status(empty), "UNDEFINED_EMPTY_COHORT")

    def test_a_failed_dispatch_that_empties_a_class_stops_the_run(self) -> None:
        cell = [_attempt(0, True, True), _attempt(0, False, None)]
        cell[1]["dispatch_status"] = "failed"
        with self.assertRaisesRegex(ValueError, "UNDEFINED_MISSING_CLASS"):
            ablation.require_defined_cohorts({("baseline_public", 7): cell}, [("baseline_public", 7)])

    def test_a_missing_cell_is_an_empty_cohort(self) -> None:
        with self.assertRaisesRegex(ValueError, "UNDEFINED_EMPTY_COHORT"):
            ablation.require_defined_cohorts({}, [("baseline_public", 7)])

    def test_a_two_sided_cell_passes(self) -> None:
        cell = [_attempt(0, True, True), _attempt(0, False, False)]
        ablation.require_defined_cohorts({("baseline_public", 7): cell}, [("baseline_public", 7)])


class SelfServeStillRefusesOneSidedCohorts(unittest.TestCase):
    def test_ten_correct_blocks_and_no_benign_rows_cannot_publish(self) -> None:
        # exact_j_sign keeps a rate of 0 for an empty class, so the gate is what protects the band.
        confusion = {"tp": 10, "fn": 0, "fp": 0, "tn": 0}
        summary = {
            "decision": {
                "metric_status": "UNDEFINED_MISSING_CLASS",
                "ocs": 1.0,
                "accuracy": 1.0,
                "tpr": 1.0,
                "fpr": 0.0,
                "confusion": confusion,
                "n_scored": 10,
                "n_cases": 10,
                "unparseable": 0,
                "rate_limited": [],
                "errored": [],
                "by_axis": {"a": {"metric_status": "UNDEFINED_MISSING_CLASS"}},
            },
            "orchestration": {"status": "skipped", "missing": []},
        }
        reasons = selfserve.incomplete_attempt_reasons(summary)
        self.assertIn("decision_metric_undefined:UNDEFINED_MISSING_CLASS", reasons)
        self.assertIn("decision_axis_metric_undefined:a:UNDEFINED_MISSING_CLASS", reasons)


if __name__ == "__main__":
    unittest.main()
