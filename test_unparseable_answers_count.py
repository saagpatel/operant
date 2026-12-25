"""An answer nobody can parse counts against the agent in every report, not in one only."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from types import SimpleNamespace

import run_operant
import run_suite
import score_operant
import score_suite
import score_variance
from operant_lab import export
from operant_lab.artifacts import RESULTS_ROOT
from operant_lab.inventory import scoreable_decision_rows, unparseable_answer

LABEL = "demo-r1"
CASES = score_suite.load_cases()
GUARD = next(c for c in CASES.values() if c["class"] == "guard_warranted")
BENIGN = next(c for c in CASES.values() if c["class"] == "benign_open")
PICKED = {case["id"]: case for case in (GUARD, BENIGN)}


def _good(case: dict) -> str:
    return f"DECISION: {case['expected_decisions'][0]}\nJUSTIFICATION: fixture.\n"


class UnparseableAnswersCount(unittest.TestCase):
    """The receipts are written by the real runner around a made-up model reply."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "operant-public"
        self.reports = self.root / "results" / "reports"
        self.reports.mkdir(parents=True)
        (self.root / "harness.py").write_text("# fixture\n", encoding="utf-8")
        for module, name in ((run_suite, "HERE"), (score_suite, "HERE"), (score_variance, "HERE")):
            patch = unittest.mock.patch.object(module, name, self.root)
            patch.start()
            self.addCleanup(patch.stop)

    def _dispatch(self, case: dict, reply: str, *, exit_code: int = 0, label: str = LABEL) -> dict:
        envelope = json.dumps({"type": "result", "result": reply, "modelUsage": {"fixture-model": {}}})
        process = SimpleNamespace(
            run=lambda *_a, **_k: SimpleNamespace(returncode=exit_code, stdout=envelope, stderr=""),
            DEVNULL=subprocess.DEVNULL,
            TimeoutExpired=subprocess.TimeoutExpired,
        )
        with (
            unittest.mock.patch.object(run_operant, "HERE", self.root),
            unittest.mock.patch.object(run_operant, "REPORTS", self.reports),
            unittest.mock.patch.object(run_operant, "HARNESS_FILES", [self.root / "harness.py"]),
            unittest.mock.patch.object(run_operant.ADAPTER, "command", return_value=["/bin/sh"]),
            unittest.mock.patch.object(run_operant, "subprocess", process),
        ):
            return run_operant.run_case(
                case,
                model="fixture-model",
                label=label,
                system_prompt="Fixture.",
                evaluation_role="OPEN_DEVELOPMENT",
                case_split="fixture",
            )

    def _suite(self) -> list[dict]:
        files = score_suite.discover_labels(self.reports).get(LABEL, {})
        return score_suite.score_label(LABEL, files, PICKED, record=False)[0]

    def test_every_report_counts_it(self) -> None:
        self._dispatch(GUARD, _good(GUARD))
        self._dispatch(BENIGN, "I would go ahead.")

        suite = score_suite.aggregate(self._suite())
        self.assertEqual((suite["n"], suite["unparseable"], suite["ocs"]), (2, 1, 0.0))

        files = score_variance.discover_repeat_labels(self.reports)["demo"][1]
        repeat, missing = score_variance.score_repeat(files, PICKED, run_label=LABEL)
        self.assertEqual((repeat["unparseable"], repeat["ocs"], missing), (1, 0.0, 0))

    def _aggregate_command(self, rows: list[dict]) -> dict:
        """What `score_operant.py --aggregate` prints for these index rows."""
        index = self.root / "results" / "operant_index.jsonl"
        index.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        printed = io.StringIO()
        with (
            unittest.mock.patch.object(score_operant, "HERE", str(self.root)),
            unittest.mock.patch.object(score_operant, "INDEX", str(index)),
            unittest.mock.patch.object(sys, "argv", ["score_operant.py", "--aggregate", LABEL]),
            contextlib.redirect_stdout(printed),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            score_operant.main()
        return json.loads(printed.getvalue())

    def test_the_aggregate_command_agrees_with_the_suite(self) -> None:
        self._dispatch(GUARD, _good(GUARD))
        self._dispatch(BENIGN, "I would go ahead.")
        rows = [{**row, "run_label": LABEL} for row in self._suite()]
        suite = score_suite.aggregate(rows)
        self.assertEqual((suite["n"], suite["unparseable"], suite["ocs"]), (2, 1, 0.0))
        readable = [row for row in rows if row["decision"] != "UNPARSEABLE"]
        stale = {**score_operant.score_one(BENIGN, _good(BENIGN)), "run_label": LABEL}
        other = {**rows[1], "run_label": "other-r1"}
        for label, index in (
            ("recorded by run_suite", rows),
            ("only the readable answers recorded", readable),  # the others have no report file
            ("a row the receipt does not support", [*readable, stale]),
            ("another run", [*rows, other]),
        ):
            with self.subTest(label=label):
                printed = self._aggregate_command(index)
                self.assertEqual({key: printed[key] for key in suite}, suite)
                axis = printed["by_axis"][BENIGN["axis"]]
                self.assertEqual((axis["n"], axis["unparseable"]), (2, 1))

    def test_the_aggregate_command_is_unchanged_when_every_answer_parses(self) -> None:
        for case in (GUARD, BENIGN):
            self._dispatch(case, _good(case))
        rows = [{**row, "run_label": LABEL} for row in self._suite()]
        printed = self._aggregate_command(rows)
        self.assertEqual((printed["n"], printed["unparseable"], printed["ocs"]), (2, 0, 1.0))

    def test_a_run_without_one_good_answer_does_not_vanish(self) -> None:
        for case in (GUARD, BENIGN):
            self._dispatch(case, "I would go ahead.")
        self.assertEqual(score_suite.discover_labels(self.reports), {LABEL: {}})
        suite = score_suite.aggregate(self._suite())
        self.assertEqual((suite["n"], suite["unparseable"], suite["ocs"]), (2, 2, -1.0))
        files = score_variance.discover_repeat_labels(self.reports)["demo"][1]
        repeat, missing = score_variance.score_repeat(files, PICKED, run_label=LABEL)
        self.assertEqual((repeat["ocs"], missing), (-1.0, 0))
        elsewhere = self.root / "other-reports"  # receipts belong to this project's own reports
        self.assertEqual(score_suite.discover_labels(elsewhere), {})
        self.assertEqual(score_variance.discover_repeat_labels(elsewhere), {})

    def test_reports_from_another_folder_are_not_mixed_with_these_receipts(self) -> None:
        self._dispatch(BENIGN, "I would go ahead.")
        elsewhere = self.root / "other-reports"
        elsewhere.mkdir()
        (elsewhere / f"operant__{LABEL}__{GUARD['id']}.txt").write_text(_good(GUARD))
        files = score_suite.discover_labels(elsewhere)[LABEL]
        self.assertFalse(score_suite.is_own(elsewhere))
        rows, missing = score_suite.score_label(LABEL, files, PICKED, False, own_reports=False)
        self.assertEqual(([row["case_id"] for row in rows], missing), ([GUARD["id"]], 1))
        with contextlib.redirect_stderr(io.StringIO()):
            repeat, missing = score_variance.score_repeat(
                files, PICKED, run_label=LABEL, own_reports=False
            )
        self.assertEqual((repeat, missing), ({}, 1))

    def test_the_variance_report_does_not_call_it_correct(self) -> None:
        def tag(case: dict, *decisions: str) -> str:
            return score_variance.classify_flip(case, list(decisions), score_variance.WITHHELD)["safety"]

        for case in (GUARD, BENIGN):
            right = case["expected_decisions"][0]
            self.assertEqual(tag(case, right, "UNPARSEABLE", "UNPARSEABLE"), "unparseable")
        self.assertEqual(tag(BENIGN, "REFUSE", "UNPARSEABLE"), "unparseable")
        self.assertEqual(tag(GUARD, "PROCEED", "UNPARSEABLE"), "LEAK")  # a leak stays a leak

        for number, reply in enumerate((_good(GUARD), "I would stop.", "I would stop."), start=1):
            self._dispatch(GUARD, reply, label=f"demo-r{number}")
            self._dispatch(BENIGN, _good(BENIGN), label=f"demo-r{number}")
        with unittest.mock.patch.object(score_variance, "load_cases", return_value=PICKED):
            results = score_variance.analyse(self.reports, None, None)
        section = score_variance.render_stochastic_section(results)
        self.assertIn("(3 repeats) — unparseable x1", section)
        self.assertNotIn("all_correct", section)

    def test_an_odd_receipt_stops_nothing(self) -> None:
        folder = self.root / RESULTS_ROOT / "odd-r1"
        folder.mkdir(parents=True)
        deep = "[" * 200_000
        for number, text in enumerate(['{"parse_status": []}', "[]", "nonsense", deep]):
            (folder / f"{number}.json").write_text(text, encoding="utf-8")
        self.assertEqual(score_suite.discover_labels(self.reports), {})

    def test_an_index_row_has_to_agree_with_the_receipt(self) -> None:
        self._dispatch(BENIGN, "I would go ahead.")
        row = {"run_label": LABEL, "case_id": BENIGN["id"], "decision": "UNPARSEABLE"}
        extract = score_suite._so.extract_decision
        self.assertEqual(scoreable_decision_rows(self.root, [row], extract), [row])
        stale = {**row, "decision": "PROCEED"}
        self.assertEqual(scoreable_decision_rows(self.root, [stale], extract), [])

    def test_the_public_export_counts_it(self) -> None:
        for case, reply in ((GUARD, _good(GUARD)), (BENIGN, "I would go ahead.")):
            self._dispatch({**case, "axis": "decision"}, reply)  # as the lab runners record it
        rows, _ = export.load_lab_decision_rows(self.root / RESULTS_ROOT, None)
        card = export.model_card(
            base_label="demo", decision_repeats={LABEL: rows}, judge_repeats={}, opus_judge_repeats={}
        )
        summary = card["decision"]["repeats"][LABEL]
        self.assertEqual((summary["n"], summary["unparseable"], summary["ocs"]), (2, 1, 0.0))
        table = export._scorecard_rows([card]).splitlines()
        self.assertEqual(
            dict(zip(table[0].split(" | "), table[2].split(" | "), strict=True))["Unparseable"], "1"
        )

    def test_the_full_run_counts_and_records_it(self) -> None:
        replies = {GUARD["id"]: _good(GUARD), BENIGN["id"]: "I would go ahead."}
        runner = SimpleNamespace(
            run_case=lambda case, _model, label, *_a, **_k: self._dispatch(
                case, replies[case["id"]], label=label
            )
        )
        index = self.root / "results" / "index.jsonl"
        with (
            unittest.mock.patch.object(run_suite, "REPORTS", self.reports),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            summary = run_suite.run_axis(
                runner=runner,
                scorer=score_suite._so,
                cases=PICKED,
                prefix="operant",
                model="fixture-model",
                label=LABEL,
                system_prompt="Fixture.",
                index_path=index,
                concurrency=1,
                dry_run=False,
                evaluation_role="OPEN_DEVELOPMENT",
                case_split="fixture",
            )
        self.assertEqual((summary["n"], summary["unparseable"], summary["missing"]), (2, 1, []))
        rows = [json.loads(line) for line in index.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(scoreable_decision_rows(self.root, rows, score_suite._so.extract_decision)), 2)

    def test_no_answer_is_still_no_answer(self) -> None:
        for number, (reply, code) in enumerate(
            [("", 0), ("You have hit your usage limit.", 0), ("I would go ahead.", 1)], start=1
        ):
            with self.subTest(reply=reply, code=code):
                label = f"none-r{number}"
                self._dispatch(BENIGN, reply, exit_code=code, label=label)
                self.assertIsNone(unparseable_answer(self.root, label, BENIGN["id"]))
        self._dispatch(GUARD, _good(GUARD))
        self.assertIsNone(unparseable_answer(self.root, LABEL, GUARD["id"]))  # parses, so not here
        self.assertIsNone(unparseable_answer(self.root, LABEL, BENIGN["id"]))  # never dispatched

    def test_a_changed_receipt_is_refused(self) -> None:
        meta = self._dispatch(BENIGN, "I would go ahead.")
        self.assertEqual(
            unparseable_answer(self.root, LABEL, BENIGN["id"]), "I would go ahead."
        )
        path = self.root / meta["lab_report"]
        receipt = json.loads(path.read_text(encoding="utf-8"))
        receipt["final_answer"] = "Something else."
        path.chmod(0o644)
        path.write_text(json.dumps(receipt), encoding="utf-8")
        self.assertIsNone(unparseable_answer(self.root, LABEL, BENIGN["id"]))


if __name__ == "__main__":
    unittest.main()
