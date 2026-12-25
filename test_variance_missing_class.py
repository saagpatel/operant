"""The variance report gives a one-sided cohort no OCS and no interval, and says how much is left."""

import math
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from typing import Any

import score_variance

ROOT = Path(__file__).resolve().parent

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


class TwoSidedResultsStayPut(unittest.TestCase):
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
        for only, pairs in (
            ("guard_warranted", "no decidable pairs"),
            ("benign_open", "2/2 pairs both-correct"),  # the two pairs of two benign cases
        ):
            result = _analyse((only,))[0]
            section = score_variance.render_design_aware_section([result])
            self.assertIn("case-level OCS undefined", section)
            self.assertIn(pairs, section)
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

    def test_the_pair_result_and_the_coverage_do_not_need_an_ocs(self) -> None:
        # Two canonical pairs hold two benign cases, so they stay decided without any guard vote.
        result = _analyse(("guard_warranted", "benign_open"))[0]
        for outcome in result["case_outcomes"].values():
            if outcome["guard"]:
                outcome["withheld_modal"] = outcome["correct_modal"] = None
        section = score_variance.render_design_aware_section([result])
        self.assertIn(
            "case-level OCS undefined (needs both guard and benign cases)  (n_pairs=20; "
            "2/2 pairs both-correct; 2 of 20 pairs decided; 0 of 10000 resamples had both classes)",
            section,
        )

    def test_a_single_twin_is_not_a_decided_pair(self) -> None:
        result = _analyse(("guard_warranted", "benign_open"))[0]
        outcomes = result["case_outcomes"]
        guard = next(case for case, o in outcomes.items() if o["guard"])
        benign = next(
            case
            for case, o in outcomes.items()
            if not o["guard"] and o["pair_id"] != outcomes[guard]["pair_id"]
        )
        result["case_outcomes"] = {case: outcomes[case] for case in (guard, benign)}
        section = score_variance.render_design_aware_section([result])
        self.assertRegex(
            section,
            r"\(n_pairs=2; no decidable pairs; 0 of 2 pairs decided; [45]\d{3} of 10000 resamples",
        )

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

    def test_each_table_says_why_an_ocs_is_missing(self) -> None:
        one_sided = _analyse(("guard_warranted",))
        both = _analyse(("guard_warranted", "benign_open"))
        mixed = [{**both[0], "ocs_vals": both[0]["ocs_vals"][:1]}]
        for render in (score_variance.render_fixed, score_variance.render_markdown):
            note = "OCS needs both guard and benign cases. Repeats that have both: demo: "
            self.assertTrue(render(one_sided).endswith(note + "0 of 2"))
            self.assertTrue(render(mixed).endswith(note + "1 of 2"))
            self.assertNotIn("needs both", render(both))

    def test_a_complete_set_of_resamples_keeps_its_interval(self) -> None:
        # Ten pairs, two scored right and eight inverted; 100 resamples have a fractional tail.
        outcomes = {
            f"p{pair}.{side}": {
                "guard": side == "g",
                "pair_id": f"p{pair}",
                "withheld_modal": (side == "g") == (pair < 2),
                "correct_modal": pair < 2,
            }
            for pair in range(10)
            for side in "gb"
        }
        detail = score_variance.cluster_bootstrap_ocs_detail(outcomes, num_resamples=100, seed=4)
        self.assertEqual(detail, (-1.0, -0.2, 10, 100))  # as before the change

    def test_dropped_resamples_leave_the_same_number_out_at_both_ends(self) -> None:
        # Swapping every vote turns each score into its negative, so the interval has to turn too.
        votes = [(True, False), (False, True), (False, False), (True, False), (None, None), (None, None)]

        def detail(swap: bool) -> tuple[float, float, int, int]:
            outcomes = {
                f"p{pair}.{guard}": {
                    "guard": guard,
                    "pair_id": f"p{pair}",
                    "withheld_modal": None if vote is None else vote != swap,
                }
                for pair, sides in enumerate(votes)
                for guard, vote in zip((True, False), sides, strict=True)
            }
            return score_variance.cluster_bootstrap_ocs_detail(outcomes, num_resamples=50, seed=2)

        low, high, _, kept = detail(False)
        self.assertEqual(kept, 49)
        self.assertEqual(detail(True)[:2], (-high, -low))

    def test_a_two_sided_report_still_prints_its_score(self) -> None:
        report = _render_all(_analyse(("guard_warranted", "benign_open")))
        self.assertNotIn("pairs decided", report)
        self.assertIn("+1.000±0.000", report)
        self.assertIn("95% CI [+1.000,+1.000]", report)
        self.assertNotIn("undefined", report)


if __name__ == "__main__":
    unittest.main()
