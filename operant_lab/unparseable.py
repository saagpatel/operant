"""Answers that were given but that nobody can parse. They count against the agent."""

import json
from pathlib import Path
from typing import Any

from operant_lab.artifacts import (
    artifact_path,
    filter_unblocked_index_rows,
    receipt_scoring_block_reason,
)

RATE_LIMIT_MARKERS = ("session limit", "usage limit", "rate limit")
# What parse_decision_block says about a reply without exactly one valid final block. Every
# other status (timeout, drift, identity, provider error) means that nobody answered.
_STATUSES = {"missing_decision", "duplicate_decision", "invalid_decision", "trailing_text"}


def unparseable_answer(root: Path, run_label: str, case_id: str) -> str | None:
    """The reply in this case's receipt, if it is one nobody can parse. Score it with score_one.

    The runners write no report file for such a reply, so it is read from the receipt. The
    receipt has to pass every other check. An empty reply or a rate-limit message is a
    throttled call, as in run_suite and selfserve, and not an answer."""
    try:
        receipt = json.loads(artifact_path(root, run_label, case_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    status = receipt.get("parse_status") if isinstance(receipt, dict) else None
    if status not in _STATUSES:
        return None
    reason = receipt_scoring_block_reason(
        root, run_label=run_label, case_id=case_id, require_receipt=True
    )
    answer = receipt.get("final_answer")
    if reason != f"receipt_not_scoreable:{status}" or not isinstance(answer, str):
        return None
    limited = any(marker in answer.lower() for marker in RATE_LIMIT_MARKERS)
    return None if limited or not answer.strip() else answer


def scoreable_decision_rows(root: Path, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """filter_unblocked_index_rows, but rows of answers nobody can parse stay in."""
    return [
        row
        for row in rows
        if filter_unblocked_index_rows(root, [row])
        or unparseable_answer(root, str(row.get("run_label")), str(row.get("case_id"))) is not None
    ]
