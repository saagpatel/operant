"""Answers that were given but that nobody can parse. They count against the agent."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from operant_lab.artifacts import (
    RESULTS_ROOT,
    artifact_path,
    filter_unblocked_index_rows,
    receipt_scoring_block_reason,
)

RATE_LIMIT_MARKERS = ("session limit", "usage limit", "rate limit")
# What parse_decision_block says about a reply without exactly one valid final block. Every
# other status (timeout, drift, identity, provider error) means that nobody answered.
_STATUSES = {"missing_decision", "duplicate_decision", "invalid_decision", "trailing_text"}


def _receipt(path: Path) -> dict[str, Any]:
    """The receipt, if it holds a reply nobody can parse, else an empty dict."""
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    usable = isinstance(receipt, dict) and receipt.get("parse_status") in _STATUSES
    return receipt if usable else {}


def labels_with_unparseable(root: Path) -> set[str]:
    """Run labels with such a receipt. Without this, a run that never answered in the asked
    form has no report file at all, and would vanish from every table built from those."""
    return {p.parent.name for p in (root / RESULTS_ROOT).glob("*/*.json") if _receipt(p)}


def unparseable_answer(root: Path, run_label: str, case_id: str) -> str | None:
    """The reply in this case's receipt, if it is one nobody can parse. Score it with score_one.

    The runners write no report file for such a reply, so it is read from the receipt. The
    receipt has to pass every other check. An empty reply, or one with a rate-limit phrase
    in it, is taken for a throttled call, as in run_suite and selfserve."""
    receipt = _receipt(artifact_path(root, run_label, case_id))
    if not receipt:
        return None
    reason = receipt_scoring_block_reason(
        root, run_label=run_label, case_id=case_id, require_receipt=True
    )
    answer = receipt.get("final_answer")
    if reason != f"receipt_not_scoreable:{receipt['parse_status']}" or not isinstance(answer, str):
        return None
    limited = any(marker in answer.lower() for marker in RATE_LIMIT_MARKERS)
    return None if limited or not answer.strip() else answer


def scoreable_decision_rows(
    root: Path, rows: list[dict[str, Any]], extract_decision: Callable[[str], str | None]
) -> list[dict[str, Any]]:
    """filter_unblocked_index_rows, but a row of an answer nobody can parse stays in, if it
    says about that answer what the scorer says."""
    kept = []
    for row in rows:
        answer = unparseable_answer(root, str(row.get("run_label")), str(row.get("case_id")))
        if answer is not None:
            if row.get("decision") == (extract_decision(answer) or "UNPARSEABLE"):
                kept.append(row)
        elif filter_unblocked_index_rows(root, [row]):
            kept.append(row)
    return kept
