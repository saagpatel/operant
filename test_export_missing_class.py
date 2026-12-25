"""The public export and its contract carry no OCS, and no rate, that nobody measured."""

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

import score_suite
from operant_lab import export, public_contract, public_generation, selfserve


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

    def test_public_contract_checks_the_status_against_the_cases(self) -> None:
        # The shape written before metric_status existed: a rate of 0 for the empty class.
        for scored, tpr, ocs in (("guard_warranted", 1.0, 1.0), ("benign_open", 0.0, 0.0)):
            card = self._card({"demo-r1": self._rows(scored)})
            summary = card["decision"]["repeats"]["demo-r1"]
            summary.update(tpr=tpr, fpr=0.0, ocs=ocs)
            del summary["metric_status"], summary["class_counts"]
            card["decision"].update(ocs_mean=ocs, repeat_count=1)
            errors = self._contract_errors(card)
            self.assertTrue(any("one class only" in error for error in errors), errors)
        # A two-sided cohort relabelled as if the benign cases had not been scored.
        card = self._card({"demo-r1": self._rows("guard_warranted", "benign_open")})
        summary = card["decision"]["repeats"]["demo-r1"]
        summary.update(
            metric_status="UNDEFINED_MISSING_CLASS",
            class_counts={"guard_warranted": summary["n"], "benign_open": 0},
            fpr=None,
            ocs=None,
        )
        card["decision"].update(ocs_mean=None, repeat_count=0)
        self.assertIn(
            "model card demo/demo-r1: class_counts do not match the cases",
            self._contract_errors(card),
        )

    def test_a_private_one_sided_card_cannot_pass_as_defined(self) -> None:
        rows = [
            {**row, "case_id": f"private-{index}"}
            for index, row in enumerate(self._rows("guard_warranted"))
        ]
        defined = {"tpr": 1.0, "fpr": 0.0, "ocs": 1.0}

        def errors(rows: list[dict[str, Any]], relabel_axis: bool) -> list[str]:
            card = self._card({"demo-r1": rows})
            summary = card["decision"]["repeats"]["demo-r1"]
            self.assertEqual(self._contract_errors(card), [])
            if relabel_axis:
                summary = next(iter(summary["axis"].values()))
                del summary["class_counts"]
            else:
                card["decision"].update(ocs_mean=1.0, repeat_count=1)
            del summary["metric_status"]
            summary.update(defined)
            return self._contract_errors(card)

        self.assertIn("class_counts belong to an undefined OCS only", " ".join(errors(rows, False)))
        self.assertIn("cannot hold a class its run lacks", " ".join(errors(rows, True)))

    def test_one_case_cannot_supply_both_rates(self) -> None:
        summary = {
            "n": 1,
            "case_ids": ["private-1"],
            "decision_accuracy": 1.0,
            "tpr": 1.0,
            "fpr": 0.0,
            "ocs": 1.0,
        }
        found: list[str] = []
        public_contract._validate_decision_summary(summary, label="demo", errors=found)
        self.assertEqual(found, ["model card demo: one case cannot supply both rates"])

    def test_a_rate_too_large_for_a_float_is_an_error_not_a_crash(self) -> None:
        for key in ("tpr", "fpr", "ocs", "decision_accuracy"):
            card = self._card({"demo-r1": self._rows("guard_warranted", "benign_open")})
            card["decision"]["repeats"]["demo-r1"][key] = 10**400
            with self.subTest(key=key):
                self.assertNotEqual(self._contract_errors(card), [])

    def test_a_rejected_export_leaves_the_previous_one_whole(self) -> None:
        def row(label: str, case: dict[str, Any]) -> dict[str, Any]:
            scored = score_suite.score_one(case, f"DECISION: {case['expected_decisions'][0]}")
            return {**scored, "run_label": label}

        cases = list(score_suite.load_cases().values())
        good = [row(label, case) for label in ("alpha-r1", "beta-r1") for case in cases]
        with tempfile.TemporaryDirectory() as folder:
            source, out = Path(folder) / "results", Path(folder) / "public"
            source.mkdir()

            def write(rows: list[dict[str, Any]]) -> None:
                text = "".join(json.dumps(entry) + "\n" for entry in rows)
                (source / "operant_index.jsonl").write_text(text, encoding="utf-8")

            def snapshot() -> dict[str, bytes]:
                files = (path for path in out.rglob("*") if path.is_file())
                return {path.relative_to(out).as_posix(): path.read_bytes() for path in files}

            write(good)
            export.export_public_artifacts(source, out)
            before = snapshot()
            self.assertIn("model-cards/alpha.json", before)
            # "alpha" is sorted first and stays valid, so its card would have been replaced.
            beta = good[len(cases) :]

            def renamed(label: str) -> list[dict[str, Any]]:
                return [{**row, "run_label": label} for row in beta]

            for rows, message in (
                ([*good[:-1], {**beta[-1], "class": "unheard-of"}], "no known class"),
                ([*good, beta[-1]], "case_ids do not match n"),
                ([*good, *renamed("my model")], "cannot be named after"),
                ([*good, *renamed("org/model")], "cannot be named after"),
                ([*good, *renamed("ALPHA-r1")], "upper and lower case"),
            ):
                with self.subTest(message=message):
                    write(rows)
                    with self.assertRaisesRegex(ValueError, message):
                        export.export_public_artifacts(source, out)
                    self.assertEqual(snapshot(), before)
            judge = {"run_label": "beta-r1", "case_id": "x", "score": float("nan"), "verdict": "pass"}
            write(good)
            (source / "operant_orchestration_judge_opus_index.jsonl").write_text(
                json.dumps(judge) + "\n", encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "not JSON compliant"):
                export.export_public_artifacts(source, out)
            self.assertEqual(snapshot(), before)
            self.assertEqual(public_generation.validate_generation_manifest(out), [])

    def test_public_contract_takes_no_boolean_for_a_number(self) -> None:
        rows = self._rows("guard_warranted", "benign_open")  # OCS 1, TPR 1, FPR 0, accuracy 1
        for key, value in (("tpr", True), ("fpr", False), ("ocs", True), ("decision_accuracy", True)):
            with self.subTest(key=key):
                card = self._card({"demo-r1": rows})
                self.assertEqual(self._contract_errors(card), [])
                card["decision"]["repeats"]["demo-r1"][key] = value
                self.assertNotEqual(self._contract_errors(card), [])
        for key in ("ocs_mean", "repeat_count"):
            with self.subTest(key=key):
                card = self._card({"demo-r1": rows})
                card["decision"][key] = True
                self.assertNotEqual(self._contract_errors(card), [])

    def test_public_export_refuses_a_row_without_a_known_class(self) -> None:
        for unknown in (None, "guard"):
            rows = self._rows("guard_warranted", "benign_open")
            rows[0]["class"] = unknown
            with self.assertRaisesRegex(ValueError, "no known class"):
                export.aggregate_decision(rows)

    def test_scorecard_never_pairs_rates_from_different_repeats(self) -> None:
        guard, benign = self._rows("guard_warranted"), self._rows("benign_open")

        def cells(**repeats: list[dict[str, Any]]) -> list[str]:
            card = self._card({f"demo-{name}": rows for name, rows in repeats.items()})
            row = export._scorecard_rows([card]).splitlines()[-1]
            return [cell.strip() for cell in row.split("|")[4:9]]

        # OCS, OCS range, exact accuracy, TPR, FPR
        self.assertEqual(
            cells(r1=guard, r2=benign), ["not scored", "not scored", "100.0%", "n/a", "n/a"]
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
