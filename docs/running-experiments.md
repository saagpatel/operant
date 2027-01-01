# Running new experiments

Moved from the front page README without changes to the wording. Paths in links were adjusted.

## Local development verification

See [Local verification](verification.md) for prerequisites, focused fixture
checks, the broader CI commands and safe MCP smoke checks.

## Run a new experiment

For a zero-spend diagnostic of whether public presentation cues are
load-bearing for the bundled deterministic heuristic, use the prospectively
registered [public-harness ablation protocol](harness-ablation-protocol.md).
Its result receipts stay local and prompt-free; it does not produce a model
result or establish confirmatory admissibility.

The offline commands below use Python 3.12+ and the standard library. Live dispatch and judging also require an authenticated `claude` CLI on `PATH` with access to the requested model.

```bash
# 1. Gate — verify the harness, spend nothing
python3 selftest.py                  # must print: ALL SELFTESTS PASSED

# 2. Wiring check — dry run, no model calls
python3 run_suite.py --model claude-sonnet-4-6 --label sonnet --dry-run

# Optional calibration before dispatch (paid: 17 ORACLE, 3 OVER and 2 UNDER plans, before retries)
python3 score_orchestration_judge.py --validate

# 3. New dispatches (costly; these do not reproduce the historical served models)
python3 run_suite.py --model claude-haiku-4-5-20251001 --label haiku --judge
python3 run_suite.py --model claude-sonnet-4-6 --label sonnet --repeats 5 --judge
python3 run_suite.py --model claude-opus-4-8   --label opus   --repeats 5 --judge

# 4. Aggregate the local decision reports (variance requires complete repeat data)
python3 score_suite.py
python3 score_variance.py
# Optional, after a second judge has scored the same transcripts into
# results/operant_orchestration_judge_opus_index.jsonl
python3 score_orchestration_judge.py --ensemble
```

`run_suite.py` spends judge tokens only when `--judge` is supplied. Its default judge is Sonnet. See `RUN-PLAN.md` for the full cost-ordered runbook and `RESULTS.md` for the methodology log.

Every new lab receipt uses `operant-run-manifest.v8`. In addition to the
order-independent case/split binding and evaluation role introduced in v2, it
records an `operant-execution-binding.v6` over the delivered prompt, logical
system prompt, command or stdin shape, tool policy, timeout, output mode,
dispatch settings such as thinking level, harness bytes, source state,
dependency-lock state, and a sanitized environment snapshot. These hashes bind
inputs; they do **not** prove that a run is
replayable, so v8 receipts conservatively report
`INPUT_BOUND_NOT_REPLAYABLE`.

The persisted manifest also carries a `manifest_core_sha256` over its
interpretation-critical metadata. This makes later relabeling of the shell,
evaluation role, split, queue provenance, timestamp, or treatment fields fail
closed unless the receipt and its unkeyed digests are deliberately rewritten;
the hashes prove internal consistency, not authorship or immutable history.
Source capture distinguishes `CLEAN_COMMIT`, `DIRTY_DIGEST_ONLY`, and
`UNKNOWN`; dirty bytes are integrity-bound but are not reconstructable from the
receipt. A discovered Python lockfile is reported as
`LOCKFILE_PRESENT_UNVERIFIED`, not proof that it governed the active
environment. The harness records the basename, size, and SHA-256 of its current
on-disk `sys.executable` candidate plus a count and aggregate digest of the
name/version metadata visible through `importlib.metadata`. It recaptures that
evidence after dispatch; `MATCHED` means only that the two harness metadata
snapshots agree, while `DRIFTED` blocks scoring. Package rows, distribution
locations, environment values, and interpreter paths are not persisted. The
aggregate is a stable environment fingerprint and may be
dictionary-comparable; it is local evidence, not a public identifier.

This harness evidence does not identify packages actually imported, prove a
dependency graph, reconstruct the environment, attest the loaded interpreter
image, or describe the evaluated subprocess/provider environment.
Harness-to-subject environment linkage therefore remains `UNKNOWN`.
Separately, new receipts bind the resolved pre-dispatch executable candidate's
basename, SHA-256, and byte size without invoking it, or preserve an explicit
UNKNOWN reason. This does not prove that the same bytes were executed. The
subject executable's runtime version remains `UNKNOWN` because version commands
are not invoked without a proven no-side-effect contract. After a returned
subprocess attempt, v8
recaptures the executable candidate and classifies the pre/post candidate as
`MATCHED`, `DRIFTED`, or `UNKNOWN`. A drifted candidate blocks scoring. A match
only proves that the two captured candidate snapshots agree; it does not attest
the process image, exclude change-and-restore races, or prove which bytes the
kernel executed. Launch failures, timeouts, and manual App dispatches do not
manufacture a post-dispatch pass.

Kernel-observed process-image identity is separately recorded as `UNKNOWN`.
Unprivileged PID paths and one-point dynamic code-signing observations are not
promoted to attestation. The only defensible future macOS route identified by
the feasibility review requires Apple Endpoint Security privileges and consent;
see [`docs/process-image-attestation-boundary.md`](process-image-attestation-boundary.md).

Provider-reported model candidates are retained as evidence. They are not
promoted to served-model identity, which remains `UNKNOWN`. An exact requested
model mismatch or multiple provider-reported candidates preserves the raw
output in the private lab receipt but blocks that attempt from scoring.
Nonzero process exits, provider-declared error results, and unparsable answers
are likewise preserved but cannot produce deterministic report projections,
scores, or exports. Codex queue
receipts retain the exact source-queue SHA-256, and receipt publication precedes
report projection so a failed receipt cannot leave a scoreable orphan report.
Earlier receipt versions retain their original evidence.
Local receipt lineage activation records only that existing receipt bytes were
present at activation time. New receipts are chained under an ignored local
journal. Root-aware scoring/export fails closed on receipt deletion or
substitution while its entry survives, journal reordering, malformed tails,
and orphans. Public artifacts carry only a stable baseline/head checkpoint.
Uncheckpointed tail removal and total removal of an uncheckpointed store are
not detectable. This unsigned chain does not prove authorship, consent,
immutable history, or chronology; coordinated replacement of local state and
every surviving external checkpoint also remains undetectable. See
[`docs/evaluation-split-policy.md`](evaluation-split-policy.md#local-receipt-lineage).

Public exports are committed by
`lab/public/public-artifact-manifest.json`, which binds the exact allowed file
set, byte lengths, and SHA-256 digests after serialized atomic file
replacement. Mixed generations, partial writes, extra files, and missing files
fail validation. The marker is unsigned: authorship, publication time, external
immutability, and coordinated rewrite resistance remain `UNKNOWN`.

CI exercises these rules with zero-cost local fixtures across the native,
Codex CLI, and Codex App producer paths and through suite/export consumers.
Those fixtures verify harness behavior only; they are not evidence of provider
availability, served-model identity, or authentic provider burn-in.

Unknown run families default to
`UNREGISTERED_EXPERIMENTAL_NONCONFIRMATORY`; known model-specific follow-ups
remain adaptive diagnostics. The manifest writer rejects `CONFIRMATORY` entirely
because no admitted confirmatory set exists. Use `--evaluation-role
OPEN_DEVELOPMENT` and `--case-split <stable-name>` when those facts are known.

For a new experiment, record its question, hypotheses, metrics, exclusions,
stopping rule, and exact input digests before dispatch with the reusable
[`operant-experiment-preregistration.v1` workflow](prospective-experiment-registration.md).
The registration is result-blind, exclusive-write, and permanently
non-confirmatory; it complements (and does not replace) the v8 run receipt.
