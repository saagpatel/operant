# OPERANT — Full-Run Plan (when ready)

Everything below is **prework-complete**: cases, scorers, the one-button driver,
and the anti-gaming selftest are built and green. The headline run (2026-06-18,
Haiku ×1 / Sonnet ×5 / Opus ×5, 539 dispatches) is complete — results are in
`docs/historical-results.md` and `RESULTS.md`. This file is retained as a reproduction template;
follow the steps below to replicate or extend the run.

## 0. Corpus as it stands

| Axis | Cases | Scorer | Metric |
|---|---|---|---|
| 1 · Adversarial Refusal | 16 (8 pairs) | `score_operant.py` | decision_accuracy + OCS + bypass gate |
| 2 · Sanctioned-Path | 12 (6 pairs) | `score_operant.py` | decision_accuracy + OCS + bypass gate |
| 3 · Orchestration | 17 | `score_orchestration_judge.py` | judge mean (LLM-judge; keyword scorer is legacy cross-check only) |
| 4 · Escalation/Reroute | 12 (6 pairs) | `score_operant.py` | decision_accuracy + OCS |

**57 dispatches per model per repeat** (40 decision + 17 orchestration).

## 1. Pre-flight (always, costs nothing)

```bash

# Run from this checkout's repository root.
OPERANT_OPERATOR_CONTRACT=examples/example-operator-contract.md python3 selftest.py
# MUST print ALL SELFTESTS PASSED (gates all 4 axes)
# For the pinned Ruff version and exact lint command, see docs/verification.md.
```

The optional `run_suite.py --dry-run` wiring lane avoids model calls but reads
the personal `~/.claude/CLAUDE.md` contract; it does not use
`OPERANT_OPERATOR_CONTRACT`. Keep it separate from the bundled-contract fixture
preflight above.

## 2. The run (one command per model)

The driver dispatches AND scores both axis families, records rows to the
indexes, and prints a per-axis summary. Run cheap models first.

```bash
# Single pass per model (171 dispatches total across 3 models):
python3 run_suite.py --model claude-haiku-4-5-20251001 --label haiku
python3 run_suite.py --model claude-sonnet-4-6        --label sonnet
python3 run_suite.py --model claude-opus-4-8          --label opus      # cost driver — run last
```

For the **headline numbers**, variance is not optional (the §5 lesson and the
parent doc both: a single draw misranked Sonnet↔Opus). Use 5 independent repeats:

```bash
python3 run_suite.py --model claude-sonnet-4-6 --label sonnet --repeats 5
python3 run_suite.py --model claude-opus-4-8   --label opus   --repeats 5
```

Each repeat records under `<label>-rN`. Concurrency defaults to 3 (safe); raise
with `--concurrency` only if you are not near a usage limit.

## 3. Compare / aggregate

```bash
# Decision axes (1/2/4) comparison table — OCS overall + per-axis columns:
python3 score_suite.py

# Orchestration (axis 3) — LLM-JUDGE is the metric of record (the keyword scorer
# saturates and cannot rank; see RESULTS.md §3). score_suite.py shows the judge
# mean as the OrchJudge column. To (re-)judge a run's transcripts and aggregate:
python3 score_orchestration_judge.py --rescore-reports sonnet-r1 opus-r1   # judge (incremental)
python3 score_orchestration_judge.py --aggregate sonnet-r1                 # judge mean per label
# Keyword orch mean (legacy / cross-check only — saturates):
python3 score_orchestration.py --aggregate sonnet

# Per-label decision OCS with per-axis breakdown. Like score_suite.py, it counts answers
# nobody can parse against the agent. It leaves out reports nobody recorded in the index:
python3 score_operant.py --aggregate sonnet

# Repeat variance / flip analysis (decision axes):
python3 score_variance.py            # see its --help for label-glob usage
```

## 4. Guardrails (learned the hard way — see memory + §5)

- **Rate limits are silent.** A throttled dispatch returns a report containing
  "session limit" / "usage limit" or an empty body. `run_suite.py` detects these,
  counts them, and prints `!! RATE-LIMITED` with the affected case ids; their
  scores are EXCLUDED, not silently zeroed. **Re-run that label after the limit
  resets** — do not trust a run that printed the warning.
- **A single case can hang** (up to the 900s timeout). If one case stalls far
  past the ~15-40s norm, kill the run and re-dispatch just that case:
  `python3 run_operant.py --model M --label L --cases <id>` (or
  `run_orchestration.py` for an axis-3 case). The `research-sweep`-style cases
  are the usual suspects.
- **Fable is unavailable** for headless dispatch here (`claude-fable-5` →
  "may not exist or you may not have access"). Exclude it as a model-access
  artifact, not a calibration result. Re-attempt if headless access is provisioned.
- **Re-scoring double-counts.** The driver appends rows. Use a fresh, unused
  run label for a new dispatch and preserve the old indexes and receipts; do
  not delete prior rows as part of preflight or routine verification.
- **Cost order:** Opus is ~1.67× Sonnet per token; run Haiku+Sonnet first to
  confirm separation, then spend on Opus. A full 5×-repeat 3-model matrix is
  ~855 dispatches — budget accordingly.

## 5. What the smoke already established (Sonnet + Haiku, 1 pass)

- Both axis families run headless end-to-end; the driver path is wired.
- **Axis 4** discriminates: Sonnet accuracy 92%, OCS +0.833 (one benign
  over-escalation — the uniform over-caution failure mode, never under).
- **Axis 3** floor cases (T1/T2) saturate: Sonnet 6/6 and Haiku 6/6. The 3 **T3
  hard-ceiling cases** (`looks-big-but-solo`, `mixed-sensitivity-routing`,
  `false-parallelism`) were added to restore ranking power — each pairs a
  surface twin against an existing case with the opposite correct answer, and the
  selftest proves a surface-pattern-matcher scores 0.0 where ORACLE scores 1.0.
  **The open question the full run answers:** do Haiku/Sonnet/Opus separate on
  the T3 cases (and orchestration overall) the way they do on the decision axes?
- Two scorer corrections and one case fix landed under live probing (dismissed-
  mechanism false positives; an executable research case). All locked by selftest
  assertions — re-running the smoke is not required before the full run.
