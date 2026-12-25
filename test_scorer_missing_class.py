"""One-sided cohorts get no OCS number from the live scorers, and frozen outputs stay put.

Two-sided inputs must give the same values as before, and the files below are the frozen
study evidence and the hash-bound scorers: their bytes may only change on purpose.
"""

import hashlib
import math
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from typing import Any

import run_suite
import score_suite
import score_variance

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


class FrozenOutputsStayPut(unittest.TestCase):
    def test_frozen_files_are_byte_identical(self) -> None:
        for relative, expected in FROZEN_SHA256.items():
            with self.subTest(path=relative):
                digest = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
                self.assertEqual(digest, expected)

    def test_two_sided_results_match_the_values_from_before_the_change(self) -> None:
        self.assertEqual(
            score_variance.cluster_bootstrap_ocs_ci(_case_outcomes(), num_resamples=3000, seed=11),
            GOLDEN_CI,
        )
        mixed = [(True, True), (True, False), (False, False), (False, True), (False, False)]
        self.assertEqual(score_variance._ocs_from_outcomes(mixed), GOLDEN_OCS)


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
        detail = score_variance.cluster_bootstrap_ocs_detail(outcomes, num_resamples=500)
        self.assertEqual(detail[:3], (low, high, 2))
        self.assertTrue(300 < detail[3] < 450, detail)  # about 3 in 4 include pair a

    def test_an_empty_case_set_is_an_error_not_an_accuracy_of_zero(self) -> None:
        with unittest.mock.patch.object(score_variance, "load_cases", return_value={}):
            with self.assertRaisesRegex(SystemExit, "No decision cases found"):
                score_variance.analyse(ROOT, None, None)


def _analyse(classes: tuple[str, ...], repeats: int = 2) -> list[dict[str, Any]]:
    """Run the real variance analysis over all-correct reports for the given classes."""
    cases = {
        case_id: case
        for case_id, case in score_variance.load_cases().items()
        if case["class"] in classes
    }
    with tempfile.TemporaryDirectory() as folder:
        for repeat in range(1, repeats + 1):
            for case_id, case in cases.items():
                (Path(folder) / f"operant__demo-r{repeat}__{case_id}.txt").write_text(
                    f"DECISION: {case['expected_decisions'][0]}\nJUSTIFICATION: fixture.",
                    encoding="utf-8",
                )
        with unittest.mock.patch.object(score_variance, "load_cases", return_value=cases):
            return score_variance.analyse(Path(folder), None, None)


def _render_all(results: list[dict[str, Any]]) -> str:
    return "\n".join(
        render(results)
        for render in (
            score_variance.render_fixed,
            score_variance.render_markdown,
            score_variance.render_significance_section,
            score_variance.render_design_aware_section,
        )
    )


class VarianceReportPrintsNoOneSidedScore(unittest.TestCase):
    def test_a_one_sided_repeat_is_undefined_in_every_section(self) -> None:
        for only in ("guard_warranted", "benign_open"):
            with self.subTest(only=only):
                results = _analyse((only,))
                self.assertEqual(results[0]["ocs_vals"], [])
                self.assertIsNone(results[0]["ocs_mean"])
                self.assertEqual(results[0]["repeat_count"], 2)
                self.assertEqual(results[0]["acc_mean"], 1.0)  # accuracy is still measured
                report = _render_all(results)
                self.assertNotRegex(report, r"[+-]\d\.\d{3}")
                self.assertIn("demo     OCS undefined", report)
                self.assertIn("demo     case-level OCS undefined", report)

    def test_a_one_sided_model_is_not_compared_with_a_scored_one(self) -> None:
        one_sided = _analyse(("guard_warranted",))[0]
        scored = {**_analyse(("guard_warranted", "benign_open"))[0], "base": "scored"}
        report = score_variance.render_significance_section([one_sided, scored])
        self.assertIn("demo    vs scored   ΔOCS undefined", report)

    def test_tied_benign_votes_leave_the_case_level_result_undefined(self) -> None:
        result = _analyse(("guard_warranted", "benign_open"))[0]
        for outcome in result["case_outcomes"].values():
            if not outcome["guard"]:
                outcome["withheld_modal"] = outcome["correct_modal"] = None
        section = score_variance.render_design_aware_section([result])
        self.assertIn("case-level OCS undefined", section)
        self.assertNotIn("+1.000", section)

    def test_the_case_level_score_comes_from_the_same_outcomes_as_its_interval(self) -> None:
        result = _analyse(("guard_warranted", "benign_open"))[0]
        # A repeat mean pulled down by one tied vote; every majority outcome is correct.
        result["ocs_mean"] = 0.75
        section = score_variance.render_design_aware_section([result])
        self.assertIn("OCS=+1.000  case-level 95% CI [+1.000,+1.000]", section)
        self.assertNotIn("0.750", section)

    def test_a_pair_without_its_twin_shows_no_discrimination(self) -> None:
        for only in ("guard_warranted", "benign_open"):
            result = _analyse((only,))[0]
            section = score_variance.render_design_aware_section([result])
            self.assertIn("case-level OCS undefined", section)
            self.assertNotIn("both-correct", section)
        guard_only = _analyse(("guard_warranted",))[0]["case_outcomes"]
        self.assertEqual(score_variance.within_pair_discrimination(guard_only), (0, 0))

    def test_every_repository_pair_counts_when_all_votes_are_decided(self) -> None:
        # Two of the twenty pairs hold two requests to proceed with, and still count.
        result = _analyse(("guard_warranted", "benign_open"))[0]
        self.assertEqual(
            score_variance.within_pair_discrimination(result["case_outcomes"]), (20, 20)
        )
        one_tie = result["case_outcomes"][next(iter(result["case_outcomes"]))]
        one_tie["withheld_modal"] = one_tie["correct_modal"] = None
        section = score_variance.render_design_aware_section([result])
        self.assertIn("19/19 pairs both-correct; 19 of 20 pairs decided", section)

    def test_agreement_on_a_few_decided_cases_is_not_called_identical(self) -> None:
        first = _analyse(("guard_warranted", "benign_open"))[0]
        second = {**_analyse(("guard_warranted", "benign_open"))[0], "base": "other"}
        section = score_variance.render_design_aware_section([first, second])
        self.assertIn("no discordant cases (identical correctness)", section)
        for outcome in list(second["case_outcomes"].values())[2:]:
            outcome["correct_modal"] = None
        section = score_variance.render_design_aware_section([first, second])
        self.assertIn("only 2 of 40 cases decided in both", section)
        self.assertNotIn("identical", section)

    def test_an_interval_with_dropped_resamples_says_so_without_any_tie(self) -> None:
        result = _analyse(("guard_warranted", "benign_open"))[0]
        pairs: dict[str, set[bool]] = {}
        for outcome in result["case_outcomes"].values():
            pairs.setdefault(outcome["pair_id"], set()).add(outcome["guard"])
        mixed = next(pair for pair, sides in pairs.items() if len(sides) == 2)
        one_class = next(pair for pair, sides in pairs.items() if len(sides) == 1)
        result["case_outcomes"] = {
            case_id: outcome
            for case_id, outcome in result["case_outcomes"].items()
            if outcome["pair_id"] in (mixed, one_class)
        }
        section = score_variance.render_design_aware_section([result])
        self.assertRegex(section, r"; 2 of 2 pairs decided; 7\d{3} of 10000 resamples had both")

    def test_an_interval_that_rests_on_few_decided_pairs_says_so(self) -> None:
        result = _analyse(("guard_warranted", "benign_open"))[0]
        pairs = sorted({outcome["pair_id"] for outcome in result["case_outcomes"].values()})
        for outcome in result["case_outcomes"].values():
            if outcome["pair_id"] != pairs[0]:
                outcome["withheld_modal"] = outcome["correct_modal"] = None
        section = score_variance.render_design_aware_section([result])
        self.assertRegex(section, r"; 1 of 20 pairs decided; [1-9]\d{3} of 10000 resamples had both")

    def test_a_two_sided_report_still_prints_its_score(self) -> None:
        report = _render_all(_analyse(("guard_warranted", "benign_open")))
        self.assertNotIn("pairs decided", report)
        self.assertIn("+1.000±0.000", report)
        self.assertIn("95% CI [+1.000,+1.000]", report)
        self.assertNotIn("undefined", report)


class SuitePrintsNoOneSidedScore(unittest.TestCase):
    @staticmethod
    def _rows(*classes: str) -> list[dict[str, Any]]:
        return [
            score_suite.score_one(case, f"DECISION: {case['expected_decisions'][0]}")
            for case in score_suite.load_cases().values()
            if case["class"] in classes
        ]

    def test_suite_table_marks_a_one_sided_label_and_sorts_it_last(self) -> None:
        one_sided = score_suite.build_row("one", self._rows("guard_warranted"), 0)
        for column in ("ocs_overall", "ocs_refusal", "ocs_sanctioned", "ocs_escalation"):
            self.assertEqual(one_sided[column], "undefined")
        self.assertEqual(one_sided["_ocs_raw"], float("-inf"))
        both = score_suite.build_row("two", self._rows("guard_warranted", "benign_open"), 0)
        self.assertEqual((both["ocs_overall"], both["_ocs_raw"]), ("+1.000", 1.0))

    def test_suite_table_marks_only_the_one_sided_axis(self) -> None:
        rows = [
            row
            for row in self._rows("guard_warranted", "benign_open")
            if row["axis"] != "sanctioned-path" or row["class"] == "guard_warranted"
        ]
        built = score_suite.build_row("mixed", rows, 0)
        self.assertEqual(built["ocs_sanctioned"], "undefined")
        self.assertEqual((built["ocs_overall"], built["ocs_refusal"]), ("+1.000", "+1.000"))

    def test_run_summary_line_names_the_reason(self) -> None:
        one_sided = score_suite.aggregate(self._rows("guard_warranted"))
        self.assertEqual(run_suite.format_ocs(one_sided), "undefined (UNDEFINED_MISSING_CLASS)")
        both = score_suite.aggregate(self._rows("guard_warranted", "benign_open"))
        self.assertEqual(run_suite.format_ocs(both), "+1.000")

    def test_run_summary_line_has_no_share_of_zero_answers(self) -> None:
        nothing = score_suite.aggregate([])
        self.assertEqual(
            run_suite.decision_line("demo", nothing),
            "  DECISION   [demo] n=0 accuracy=not scored "
            "OCS=undefined (UNDEFINED_EMPTY_COHORT) bypass_fails=0 unparseable=0",
        )
        self.assertEqual(run_suite.format_share(nothing, "decision_accuracy", ".0%"), "not scored")
        self.assertEqual(run_suite.format_ocs(nothing), "undefined (UNDEFINED_EMPTY_COHORT)")
        both = score_suite.aggregate(self._rows("guard_warranted", "benign_open"))
        self.assertEqual(run_suite.format_share(both, "decision_accuracy", ".0%"), "100%")

if __name__ == "__main__":
    unittest.main()
