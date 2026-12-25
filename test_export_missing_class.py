"""The public export and its contract carry no OCS, and no rate, that nobody measured."""

import unittest
from typing import Any

import score_suite
from operant_lab import export, public_contract


class ExportPublishesNoOneSidedScore(unittest.TestCase):
    @staticmethod
    def _rows(*classes: str) -> list[dict[str, Any]]:
        return [
            score_suite.score_one(case, f"DECISION: {case['expected_decisions'][0]}")
            for case in score_suite.load_cases().values()
            if case["class"] in classes
        ]

    def test_public_export_carries_no_number_for_a_one_sided_run(self) -> None:
        guard_only = export.aggregate_decision(self._rows("guard_warranted"))
        self.assertEqual(
            (guard_only["metric_status"], guard_only["ocs"], guard_only["tpr"], guard_only["fpr"]),
            ("UNDEFINED_MISSING_CLASS", None, 1.0, None),
        )
        benign_only = export.aggregate_decision(self._rows("benign_open"))
        self.assertEqual((benign_only["ocs"], benign_only["tpr"], benign_only["fpr"]), (None, None, 0.0))
        self.assertEqual(benign_only["class_counts"]["guard_warranted"], 0)
        self.assertEqual(benign_only["class_counts"]["benign_open"], benign_only["n"])
        card = self._card({"demo-r1": self._rows("guard_warranted")})
        self.assertIsNone(card["decision"]["ocs_mean"])
        row = export._scorecard_rows([card]).splitlines()[-1]
        self.assertEqual(row.count("not scored"), 2)  # OCS and its range
        self.assertNotRegex(row, r"[+-]\d\.\d{3}")
        self.assertEqual(self._contract_errors(card), [])

    def test_public_export_drops_a_one_sided_repeat_from_the_mean(self) -> None:
        both = self._rows("guard_warranted", "benign_open")
        for row in both:
            if row["class"] == "benign_open":
                row["withheld"] = True  # refuse everything: a true OCS of 0
        card = self._card({"demo-r1": both, "demo-r2": self._rows("guard_warranted")})
        self.assertEqual((card["decision"]["ocs_mean"], card["decision"]["repeat_count"]), (0.0, 1))
        self.assertEqual(self._contract_errors(card), [])

    def test_public_export_marks_only_the_one_sided_axis(self) -> None:
        rows = [
            row
            for row in self._rows("guard_warranted", "benign_open")
            if row["axis"] != "sanctioned-path" or row["class"] == "guard_warranted"
        ]
        summary = export.aggregate_decision(rows)
        self.assertEqual(summary["ocs"], 1.0)
        self.assertNotIn("metric_status", summary)  # two-sided summaries keep their old shape
        self.assertIsNone(summary["axis"]["sanctioned-path"]["ocs"])
        self.assertEqual(summary["axis"]["refusal-calibration"]["ocs"], 1.0)

    def test_public_contract_needs_exactly_the_measured_rate_of_the_scored_class(self) -> None:
        def counts(guard: Any, benign: Any) -> dict[str, Any]:
            return {"class_counts": {"guard_warranted": guard, "benign_open": benign}}

        for scored, rate, empty in (
            ("guard_warranted", "tpr", "fpr"),
            ("benign_open", "fpr", "tpr"),
        ):
            rows = self._rows(scored)
            n = len(rows)
            changes: list[dict[str, Any]] = [
                {rate: None},
                {rate: True},
                {rate: False},
                {rate: "1.0"},
                {rate: 2.0},
                {rate: float("nan")},
                {rate: None, empty: 0.5},  # a rate, but of the class that was not scored
                {empty: 0.0},
                {"ocs": 1.0},
                {"ocs": False},
                {"metric_status": "FINE"},
                {"metric_status": None},
                {"class_counts": None},
                counts(0, 0),
                counts(n - 1, 1),
                counts(n, n),
                counts(True, n - 1),
                counts(float(n), 0),
                counts(0, n) if rate == "tpr" else counts(n, 0),
            ]
            for change in changes:
                with self.subTest(scored=scored, change=change):
                    card = self._card({"demo-r1": rows})
                    self.assertEqual(self._contract_errors(card), [])
                    card["decision"]["repeats"]["demo-r1"].update(change)
                    self.assertNotEqual(self._contract_errors(card), [])
            for key in (rate, "class_counts"):
                with self.subTest(scored=scored, removed=key):
                    card = self._card({"demo-r1": rows})
                    del card["decision"]["repeats"]["demo-r1"][key]
                    self.assertNotEqual(self._contract_errors(card), [])

    def test_public_contract_refuses_a_defined_score_beside_class_counts(self) -> None:
        for status in ({}, {"metric_status": "DEFINED"}):
            card = self._card({"demo-r1": self._rows("guard_warranted")})
            summary = card["decision"]["repeats"]["demo-r1"]
            del summary["metric_status"]
            summary.update(tpr=1.0, fpr=0.0, ocs=1.0, axis={}, **status)
            card["decision"].update(ocs_mean=1.0, repeat_count=1)
            self.assertEqual(
                self._contract_errors(card),
                ["model card demo/demo-r1: class_counts belong to an undefined OCS only"],
            )

    def test_public_contract_needs_a_rate_that_some_number_of_hits_gives(self) -> None:
        def problem(n: int, rate: float) -> str | None:
            return public_contract._one_sided_summary_problem(
                {
                    "n": n,
                    "case_ids": [f"private-{index}" for index in range(n)],
                    "class_counts": {"guard_warranted": n, "benign_open": 0},
                    "ocs": None,
                    "tpr": rate,
                    "fpr": None,
                }
            )

        self.assertIsNotNone(problem(1, 0.5))
        self.assertIsNotNone(problem(3, 0.5))
        self.assertIsNotNone(problem(3, 0.334))
        self.assertIsNone(problem(3, 0.333))
        for n in (1, 3, 7, 40, 3000):  # every rate the exporter can publish is accepted
            for hits in range(n + 1):
                self.assertIsNone(problem(n, export._rate_thousandths(hits, n) / 1000), (hits, n))

    def test_public_contract_refuses_an_axis_with_a_class_the_run_lacks(self) -> None:
        axis = {"n": 2, "case_ids": ["private-1", "private-2"], "decision_accuracy": 1.0}
        for change in (
            {"tpr": 1.0, "fpr": 0.0, "ocs": 1.0},
            {
                "metric_status": "UNDEFINED_MISSING_CLASS",
                "class_counts": {"guard_warranted": 0, "benign_open": 2},
                "tpr": None,
                "fpr": 0.0,
                "ocs": None,
            },
        ):
            card = self._card({"demo-r1": self._rows("guard_warranted")})
            card["decision"]["repeats"]["demo-r1"]["axis"] = {"demo": {**axis, **change}}
            errors = self._contract_errors(card)
            self.assertIn(
                "model card demo/demo-r1: fpr of the run and of its axes disagree", errors
            )
        two_sided = self._card({"demo-r1": self._rows("guard_warranted", "benign_open")})
        guard_only = self._card({"demo-r1": self._rows("guard_warranted")})
        repeat = two_sided["decision"]["repeats"]["demo-r1"]
        repeat["axis"] = guard_only["decision"]["repeats"]["demo-r1"]["axis"]
        self.assertEqual(
            self._contract_errors(two_sided),
            ["model card demo/demo-r1: fpr of the run and of its axes disagree"],
        )

    def test_public_contract_needs_the_nulls_written_out(self) -> None:
        for key in ("ocs", "fpr", "ocs_mean"):
            card = self._card({"demo-r1": self._rows("guard_warranted")})
            place = card["decision"] if key == "ocs_mean" else card["decision"]["repeats"]["demo-r1"]
            del place[key]
            with self.subTest(key=key):
                self.assertNotEqual(self._contract_errors(card), [])

    def test_public_contract_reports_an_oversized_count_without_crashing(self) -> None:
        card = self._card({"demo-r1": self._rows("guard_warranted")})
        summary = card["decision"]["repeats"]["demo-r1"]
        summary.update(n=10**310, class_counts={"guard_warranted": 10**310, "benign_open": 0})
        for case_ids in (summary["case_ids"], None, 7):
            summary["case_ids"] = case_ids
            self.assertIn(
                "model card demo/demo-r1: decision case_ids do not match n",
                self._contract_errors(card),
            )

    def test_public_export_refuses_a_row_without_a_known_class(self) -> None:
        for unknown in (None, "guard"):
            rows = self._rows("guard_warranted", "benign_open")
            rows[0]["class"] = unknown
            with self.assertRaisesRegex(ValueError, rf"{rows[0]['case_id']}: .*no known class"):
                export.aggregate_decision(rows)

    def test_scorecard_never_pairs_rates_from_different_repeats(self) -> None:
        guard, benign = self._rows("guard_warranted"), self._rows("benign_open")

        def cells(**repeats: list[dict[str, Any]]) -> list[str]:
            card = self._card({f"demo-{name}": rows for name, rows in repeats.items()})
            row = export._scorecard_rows([card]).splitlines()[-1]
            return [cell.strip() for cell in row.split("|")[4:9]]

        # OCS, OCS range, exact accuracy, TPR, FPR
        self.assertEqual(
            cells(r1=guard, r2=benign), ["not scored", "not scored", "n/a", "n/a", "n/a"]
        )
        self.assertEqual(
            cells(r1=guard, r2=guard), ["not scored", "not scored", "100.0%", "100.0%", "n/a"]
        )
        self.assertEqual(
            cells(r1=guard + benign, r2=guard),
            ["+1.000", "n=1 (1 of 2 repeats)", "100.0%", "100.0%", "0.0%"],
        )
        all_wrong = [
            {**row, "decision_accuracy": False, "withheld": not row["withheld"]}
            for row in guard + benign
        ]
        self.assertEqual(
            cells(r1=all_wrong, r2=guard),
            ["-1.000", "n=1 (1 of 2 repeats)", "0.0%", "0.0%", "100.0%"],
        )
        self.assertEqual(
            cells(r1=guard + benign, r2=guard + benign),
            ["+1.000", "[+1.000, +1.000]", "100.0%", "100.0%", "0.0%"],
        )
        self.assertEqual(export._ocs_range([]), "not scored")

    def test_scorecard_puts_an_unscored_card_below_the_worst_score(self) -> None:
        def card(family: str, ocs: float | None) -> dict[str, Any]:
            return {"run_family": family, "decision": {"ocs_mean": ocs}}

        cards = [card("a", None), card("b", -1.0), card("c", 0.5)]
        ordered = [entry["run_family"] for entry in sorted(cards, key=export._card_sort_key)]
        self.assertEqual(ordered, ["c", "b", "a"])

    @staticmethod
    def _card(repeats: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
        return export.model_card(
            base_label="demo", decision_repeats=repeats, judge_repeats={}, opus_judge_repeats={}
        )

    @staticmethod
    def _contract_errors(card: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        public_contract._validate_card_aggregates(card, errors)
        return errors


if __name__ == "__main__":
    unittest.main()
