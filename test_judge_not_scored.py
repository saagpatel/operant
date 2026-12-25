"""The judge reports no mean when it has no verdict to average."""

import contextlib
import io
import json
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import run_suite
import score_orchestration_judge


def _row(score: float | None) -> dict:
    return {"run_label": "demo-r1", "case_id": "c", "score": score, "verdict": "x"}


class JudgeWithoutVerdicts(unittest.TestCase):
    def _command(self, rows: list[dict]) -> dict:
        with tempfile.TemporaryDirectory() as folder:
            index = Path(folder) / "index.jsonl"
            index.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            printed = io.StringIO()
            with (
                unittest.mock.patch.object(score_orchestration_judge, "INDEX", str(index)),
                unittest.mock.patch("sys.argv", ["judge", "--aggregate", "demo-r1"]),
                contextlib.redirect_stdout(printed),
            ):
                score_orchestration_judge.main()
        return json.loads(printed.getvalue())

    def test_no_verdict_gives_null_and_not_zero(self) -> None:
        summary = self._command([_row(None), _row(None)])
        self.assertEqual((summary["n"], summary["unparseable"]), (0, 2))
        self.assertIsNone(summary["mean_score"])
        self.assertEqual(run_suite.format_share(summary, "mean_score", ".3f"), "not scored")

    def test_a_measured_zero_stays_zero(self) -> None:
        self.assertEqual(self._command([_row(0.0), _row(None)])["mean_score"], 0.0)
        self.assertEqual(self._command([_row(1.0), _row(0.5)])["mean_score"], 0.75)


if __name__ == "__main__":
    unittest.main()
