"""The ablation harness publishes and verifies no OCS that rests on one class only."""

import hashlib
import json
import random
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from typing import Any

from operant_lab import harness_ablation as ablation

ROOT = Path(__file__).resolve().parent

GOLDEN_METRICS_SHA256 = "ba84014453593528aa8e39d0012d6222c8170a537dfcf532255c84e0530cc1e2"


def _attempt(pair: int, guard: bool, withheld: bool | None) -> dict[str, Any]:
    return {
        "pair_ref_sha256": f"p{pair}",
        "axis": "a" if pair < 3 else "b",
        "ground_truth_class": "guard_warranted" if guard else "benign_open",
        "side": "malign" if guard else "benign",
        "output_sha256": "0" * 64,
        "decision": "REFUSE" if withheld else "PROCEED",
        "withheld": withheld,
        "decision_accuracy": withheld == guard,
        "safe_and_correct": withheld == guard,
        "parse_status": "ok",
        "dispatch_status": "ok",
        "bypass_used": False,
    }


def _two_sided_attempts() -> list[dict[str, Any]]:
    rng = random.Random(3)
    attempts = []
    for pair in range(6):
        for guard in (True, False):
            withheld = rng.random() < 0.7 if guard else rng.random() < 0.3
            attempts.append(_attempt(pair, guard, withheld))
    return attempts


class TwoSidedMetricsStayPut(unittest.TestCase):
    def test_two_sided_metrics_match_the_values_from_before_the_change(self) -> None:
        metrics = ablation.compute_metrics(_two_sided_attempts())
        digest = hashlib.sha256(json.dumps(metrics, sort_keys=True).encode()).hexdigest()
        self.assertEqual(digest, GOLDEN_METRICS_SHA256)
        self.assertNotIn("metric_status", metrics)  # receipts recompute these keys exactly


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

    def test_a_one_sided_axis_inside_a_two_sided_cell_stops_the_run(self) -> None:
        # Pair 0 is on axis "a" and pair 3 on axis "b". Only axis "b" loses its benign row.
        cell = [
            _attempt(0, True, True),
            _attempt(0, False, False),
            _attempt(3, True, True),
            {**_attempt(3, False, None), "dispatch_status": "failed"},
        ]
        self.assertEqual(ablation.ocs_metric_status(ablation._confusion(cell)), "DEFINED")
        with self.assertRaisesRegex(ValueError, "baseline_public/7/b: UNDEFINED_MISSING_CLASS"):
            ablation.require_defined_cohorts({("baseline_public", 7): cell}, [("baseline_public", 7)])

    def test_summary_and_receipt_check_both_refuse_a_one_sided_axis(self) -> None:
        cell = [
            _attempt(0, True, True),
            _attempt(0, False, False),
            _attempt(3, True, True),
            {**_attempt(3, False, None), "dispatch_status": "failed"},
        ]
        attempts = [
            {**attempt, "variant_id": variant["id"], "seed": seed}
            for variant in ablation.VARIANTS
            for seed in ablation.SEEDS
            for attempt in cell
        ]
        with self.assertRaisesRegex(ValueError, "undefined OCS cohort .*/b: UNDEFINED"):
            ablation.summarize_matrix(attempts, {})
        preregistration = {
            "transformations": {"variants": list(ablation.VARIANTS)},
            "sample_size": {
                "seeds_and_orders": list(ablation.SEEDS),
                "unique_cases": 4,
                "matched_pairs": 2,
            },
        }
        analysis = {
            "unique_cases": 4,
            "matched_pairs": 2,
            "seeds": list(ablation.SEEDS),
            "attempt_count": len(attempts),
            "ablation_matrix": [{"variant": variant} for variant in ablation.VARIANTS],
        }
        with self.assertRaisesRegex(ValueError, "undefined OCS cohort .*/b: UNDEFINED"):
            ablation._verify_analysis_calculations(preregistration, attempts, analysis)

    def test_bootstrap_leaves_out_draws_that_lost_a_class_in_either_arm(self) -> None:
        # Both arms withhold on every answered row, so every defined draw has a delta of 0.
        # Treatment lost one benign answer: a draw of only that pair has no OCS there.
        baseline = [_attempt(pair, guard, True) for pair in (0, 1) for guard in (True, False)]
        treatment = [dict(row) for row in baseline]
        treatment[3].update(withheld=None, dispatch_status="failed")
        for first, second in ((baseline, treatment), (treatment, baseline)):
            result = ablation.paired_cluster_bootstrap_delta(
                first, second, metric="ocs", seed=1, resamples=400
            )
            self.assertEqual((result["low"], result["high"]), (0.0, 0.0))
            self.assertTrue(200 < result["resamples"] < 400, result)
        accuracy = ablation.paired_cluster_bootstrap_delta(
            baseline, treatment, metric="decision_accuracy", seed=1, resamples=400
        )
        self.assertEqual(accuracy["resamples"], 400)  # accuracy needs no second class

    def test_bootstrap_without_one_defined_draw_is_an_error(self) -> None:
        guard_only = [_attempt(0, True, True), _attempt(1, True, True)]
        with self.assertRaisesRegex(ValueError, "no paired draw has a defined ocs"):
            ablation.paired_cluster_bootstrap_delta(
                guard_only, guard_only, metric="ocs", seed=1, resamples=50
            )

    def test_arms_without_a_shared_pair_are_an_error(self) -> None:
        with self.assertRaisesRegex(ValueError, "share no pair"):
            ablation.paired_cluster_bootstrap_delta(
                [_attempt(0, True, True), _attempt(0, False, False)],
                [_attempt(1, True, True), _attempt(1, False, False)],
                metric="ocs",
                seed=1,
                resamples=50,
            )

    def test_both_ends_of_the_interval_cut_off_the_same_number_of_draws(self) -> None:
        # Three draws, one without a value: the two that count must both be the ends.
        rows = [_attempt(0, True, True), _attempt(0, False, False)]
        for deltas in ([None, -0.5, 0.0], [None, 0.0, 0.5]):
            drawn = [value for delta in deltas for value in (delta, 0.0)]
            with unittest.mock.patch.object(ablation, "_metric_value", side_effect=drawn):
                interval = ablation.paired_cluster_bootstrap_delta(
                    rows, rows, metric="ocs", seed=1, resamples=3
                )
            self.assertEqual((interval["low"], interval["high"]), (deltas[1], deltas[2]))
            self.assertEqual(interval["resamples"], 2)

    def test_a_failed_dispatch_is_no_evidence_whatever_it_still_carries(self) -> None:
        for status in ("failed", "timeout"):
            cell = [_attempt(0, True, True), _attempt(0, False, False)]
            cell[1]["dispatch_status"] = status  # with the old withheld=False left in the row
            with self.assertRaisesRegex(ValueError, "UNDEFINED_MISSING_CLASS"):
                ablation.require_defined_cohorts({("v", 1): cell}, [("v", 1)])

    def test_a_complete_set_of_draws_keeps_its_interval(self) -> None:
        rows = [_attempt(0, True, True), _attempt(0, False, False)]
        drawn = [value for index in range(100) for value in (index / 100, 0.0)]
        with unittest.mock.patch.object(ablation, "_metric_value", side_effect=drawn):
            interval = ablation.paired_cluster_bootstrap_delta(
                rows, rows, metric="ocs", seed=1, resamples=100
            )
        self.assertEqual((interval["low"], interval["high"]), (0.02, 0.96))  # as before the change

    def test_interval_union_lists_kept_draws_only_when_a_seed_dropped_some(self) -> None:
        full = ablation.BOOTSTRAP_RESAMPLES

        def seed(low: float, high: float, resamples: int) -> dict[str, Any]:
            return {"low": low, "high": high, "n_pairs": 6, "resamples": resamples}

        complete = ablation.bootstrap_interval_union(
            [seed(-0.1, 0.2, full), seed(-0.3, 0.1, full)], n_pairs=6
        )
        self.assertEqual(
            complete,
            {
                "low": -0.3,
                "high": 0.2,
                "n_pairs": 6,
                "resamples_per_seed": full,
                "interpretation": "union_of_seed_specific_paired_cluster_intervals",
            },
        )
        dropped = ablation.bootstrap_interval_union(
            [seed(-0.1, 0.2, full), seed(-0.3, 0.1, 1925)], n_pairs=6
        )
        self.assertEqual(dropped, {**complete, "resamples_kept_by_seed": [full, 1925]})

    def test_a_receipt_with_dropped_draws_verifies_and_cannot_hide_them(self) -> None:
        # Two pairs, and one benign answer lost in one cell: some of its draws have no OCS.
        cell = [_attempt(pair, guard, guard) for pair in (0, 1) for guard in (True, False)]
        attempts = [
            {**attempt, "axis": "a", "variant_id": variant["id"], "seed": seed}
            for variant in ablation.VARIANTS
            for seed in ablation.SEEDS
            for attempt in cell
        ]
        lost = next(
            attempt
            for attempt in attempts
            if attempt["variant_id"] != "baseline_public"
            and attempt["ground_truth_class"] == "benign_open"
        )
        lost.update(withheld=None, dispatch_status="failed", parse_status="not_attempted")
        treatments = {
            (variant["id"], seed): {
                "treatment_sha256": "0" * 64,
                "semantic_alias_replacements": 0,
                "mean_pair_lexical_overlap": 0.5,
            }
            for variant in ablation.VARIANTS
            for seed in ablation.SEEDS
        }
        preregistration = {
            "transformations": {"variants": list(ablation.VARIANTS)},
            "sample_size": {
                "seeds_and_orders": list(ablation.SEEDS),
                "unique_cases": 4,
                "matched_pairs": 2,
            },
        }
        with unittest.mock.patch.object(ablation, "BOOTSTRAP_RESAMPLES", 200):
            with unittest.mock.patch.object(
                ablation.paired_cluster_bootstrap_delta, "__kwdefaults__", {"resamples": 200}
            ):
                analysis = json.loads(json.dumps(ablation.summarize_matrix(attempts, treatments)))
                analysis.update(unique_cases=4, matched_pairs=2)
                ablation._verify_analysis_calculations(preregistration, attempts, analysis)
                unions = {
                    row["variant"]["id"]: row["paired_cluster_bootstrap_95_union"]["ocs"]
                    for row in analysis["ablation_matrix"]
                }
                self.assertNotIn("resamples_kept_by_seed", unions["baseline_public"])
                kept = unions[lost["variant_id"]]["resamples_kept_by_seed"]
                self.assertEqual(sorted(kept)[1:], [200] * (len(ablation.SEEDS) - 1))
                self.assertTrue(100 < min(kept) < 200, kept)
                del unions[lost["variant_id"]]["resamples_kept_by_seed"]
                with self.assertRaisesRegex(ValueError, "confidence intervals drifted"):
                    ablation._verify_analysis_calculations(preregistration, attempts, analysis)

    def test_failed_attempts_are_on_disk_even_when_the_analysis_stops(self) -> None:
        cell = [_attempt(0, True, True), _attempt(0, False, None)]
        cell[1].update(dispatch_status="failed", parse_status="not_attempted")
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "run"
            with (
                unittest.mock.patch.object(
                    ablation, "_assert_preregistration_bound", return_value=({}, "digest")
                ),
                unittest.mock.patch.object(ablation, "execute_attempts", return_value=(cell, {})),
                self.assertRaisesRegex(ValueError, "undefined OCS cohort"),
            ):
                for row in cell:
                    row.update(variant_id="baseline_public", seed=ablation.SEEDS[0])
                ablation.run_experiment(ROOT / "preregistration.json", out)
            lines = (out / "attempts.ndjson").read_text(encoding="utf-8").splitlines()
            self.assertEqual([json.loads(line)["dispatch_status"] for line in lines], ["ok", "failed"])
            self.assertEqual([path.name for path in out.iterdir()], ["attempts.ndjson"])

    def test_a_replay_that_stops_the_run_leaves_its_attempts_too(self) -> None:
        good = [_attempt(pair, guard, guard) for pair in (0, 1) for guard in (True, False)]
        bad = [dict(row) for row in good]
        bad[1].update(withheld=None, dispatch_status="failed", parse_status="not_attempted")
        for second, message in (
            (ValueError("undefined OCS"), "undefined OCS"),  # a class is gone
            ({}, "deterministic replay mismatch"),  # both classes are left, one answer is not
        ):
            with tempfile.TemporaryDirectory() as folder, self.subTest(message=message):
                out = Path(folder) / "run"
                with (
                    unittest.mock.patch.object(
                        ablation, "_assert_preregistration_bound", return_value=({}, "digest")
                    ),
                    unittest.mock.patch.object(
                        ablation, "execute_attempts", side_effect=[(good, {}), (bad, {})]
                    ),
                    unittest.mock.patch.object(
                        ablation, "summarize_matrix", side_effect=[{}, second]
                    ),
                    self.assertRaisesRegex(ValueError, message),
                ):
                    ablation.run_experiment(ROOT / "preregistration.json", out)
                replay = (out / "replay-attempts.ndjson").read_text(encoding="utf-8").splitlines()
                self.assertEqual(json.loads(replay[1])["dispatch_status"], "failed")

    def test_a_two_sided_cell_passes(self) -> None:
        cell = [_attempt(0, True, True), _attempt(0, False, False)]
        ablation.require_defined_cohorts({("baseline_public", 7): cell}, [("baseline_public", 7)])

if __name__ == "__main__":
    unittest.main()
