"""The suite table and the run summary print no OCS when only one class was scored."""

import unittest
from typing import Any

import run_suite
import score_suite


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
