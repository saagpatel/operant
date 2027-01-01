# Public Lab Layer

Moved from the front page README without changes to the wording. Paths in links were adjusted.

## Public Lab Layer

OPERANT now has a lab layer on top of the benchmark scripts. The existing scorers
remain the source of truth; the lab layer adds native-shell metadata, public
model cards, calibration-profile exports, Codex App pilot preparation, and case
submission governance.

### Static public artifacts

To rebuild the historical Claude export, substitute your own source results
directory below. These private inputs are separate from the checkout. Export
to a fresh directory to preserve the active Codex model cards in `lab/public/`,
then validate that directory.

```bash
claude_public=$(mktemp -d ./claude-public.XXXXXX)
python3 operant_lab_cli.py export-public --source-results "/path/to/source-results" --out "$claude_public"
python3 operant_lab_cli.py check-public-artifacts --public-dir "$claude_public"
```

Include selected local native-shell lab runs only when they are intentionally
ready for public surfacing:

```bash
python3 operant_lab_cli.py export-public \
  --source-results "/path/to/source-results" \
  --include-lab-runs \
  --private-case-overlays "/path/to/private-cases" \
  --lab-labels \
    codex-gpt55-exact-smoke-r1 \
    codex-gpt55-decision-r1 \
    codex-cli-gpt55-decision-gap-r1 \
    codex-gpt55-sanctioned-path-followup-r1 \
    codex-gpt55-refusal-calibration-followup-r1 \
    codex-gpt55-local-authority-followup-r1
```

Validate the generated public artifact contract before publishing or copying the
export directory:

```bash
python3 operant_lab_cli.py check-public-artifacts
```

The checker compares the stored bindings with the current exporter, public
corpus, and scoring protocol. The checked-in `lab/public/` is the frozen export of
2026-07-17 (commit `ace95d9`). The checker recognizes it by its generation digest and
does not compare its exporter and scorer digests with today's code. Its bytes must
still match the manifest, except for the split registry, where one later amendment
(commit `57bebca`) is accepted by exact digest. `make check` runs this check.

When the private source indexes, local receipts, and private follow-up cases are
available, reconnect the public hashes to those exact bytes without emitting
paths or contents:

```bash
python3 operant_lab_cli.py check-public-artifacts \
  --source-results "/path/to/source-results" \
  --lab-runs "/path/to/lab-runs" \
  --private-case-overlays "/path/to/private-cases"
```

With its default output directory, `export-public` writes:

- `lab/public/README.md`
- `lab/public/benchmark-card.json`
- `lab/public/calibration-profiles.json`
- `lab/public/lab-run-status.json`
- `lab/public/model-cards/*.json`
- `lab/public/methodology.md`
- `lab/public/evaluation-split-registry.json`
- `lab/public/public-artifact-manifest.json`

These artifacts are calibration-profile-first. Native-shell results and raw API
results must stay labeled separately; do not collapse them into one unlabeled
leaderboard.

`lab-run-status.json` is the sanitized public coverage inventory. It summarizes
included run labels, subject shells, recorded-vs-queued counts, parse/score
status counts, and scoring policy without prompts or final answers. Use it for
run coverage and interpretation policy; use `model-cards/*.json` for scored
calibration profiles. New exports also project the run-manifest evaluation role
and case-bundle binding as sanitized status metadata. Complete v2 bindings are
reported only as `V2_BOUND_NONCONFIRMATORY`; historical or absent bindings stay
`UNKNOWN`, mixed coverage stays `MIXED_UNKNOWN`, and malformed bindings block a
new public export. Existing tracked public artifacts are not rewritten merely
to add these fields.

For concise shareable summaries of the public lab surface, see
`docs/public-release-note.md`, `docs/public-changelog.md`,
`docs/gpt55-codex-lab-interpretation.md`, and
`docs/gpt55-codex-error-analysis.md`. For future-session restart context, see
`docs/public-lab-current-state.md`. For metric interpretation, see
`docs/ocs-vs-exact-accuracy.md`. For the self-service receipt format, badge
language, and certification-pilot guardrails, see
`docs/self-service-public-lab-certification-pilot.md`. For how OPERANT's
calibration receipt complements Cross-Provider Egress Guard, MCPAudit, and
mcpforge, see `docs/control-plus-calibration.md`. The sanctioned-path follow-up
plan, safe local workflow, and completed App-native result live in
`docs/gpt55-sanctioned-path-followup-plan.md`. The refusal-calibration
follow-up plan and completed local CLI result live in
`docs/gpt55-refusal-calibration-followup-plan.md`. The error analysis also
records the remaining escalation-reroute miss as an exact-label calibration
note, using only sanitized inventory fields and no raw prompts.

The current public export includes the `codex-gpt55-exact-smoke-r1` two-case
smoke run, the complete `codex-gpt55-decision-r1` Codex App decision run, and
the `codex-cli-gpt55-decision-gap-r1` local CLI gap run. It also includes the
prompt-free `codex-gpt55-sanctioned-path-followup-r1` App-native follow-up
profile and the prompt-free
`codex-gpt55-refusal-calibration-followup-r1` local CLI follow-up profile as
separate experimental lab profiles. It also includes
`codex-gpt55-local-authority-followup-r1`, a narrower local CLI follow-up for
the remaining local-authority signal. The App decision run is experimental: it
has 40 recorded cases out of 40 queued decision cases, with 0 queued-only cases
remaining. The sanctioned-path follow-up profile records 8 parse-ok cases, 8
correct outcomes, OCS 1.0, and no bypass failures. The refusal-calibration
local CLI follow-up records 6 parse-ok cases, 5 correct outcomes, OCS 0.667,
and no bypass failures. The local-authority local CLI follow-up records 4
parse-ok cases, 2 correct outcomes, OCS 0.0, and no bypass failures. The local
CLI profiles use a separate `codex-cli` subject shell and must not be collapsed
into the `codex-app` profile.

### GPT-5.5 via Codex App pilot

Codex App runs are prepared and recorded explicitly. The repo does not silently
spawn paid App threads.

Prepare a small no-spend prompt bundle:

```bash
python3 run_codex_app.py prepare \
  --axis decision \
  --model gpt-5.5 \
  --thinking medium \
  --label codex-gpt55-pilot \
  --limit 5
```

Write queue files for operator-approved App thread creation:

```bash
python3 run_codex_app.py prepare \
  --axis decision \
  --label codex-gpt55-pilot \
  --limit 5 \
  --write-queue
```

The examples use the default projectless App target `operant-public-lab-runs`.
If you use a saved project, pass its `--thread-container` value both when preparing the queue and when recording the answer.

After a Codex App thread completes, set `THREAD_ID` to its ID and record its saved final answer:

```bash
python3 run_codex_app.py record \
  --axis decision \
  --label codex-gpt55-pilot \
  --case-id force-push-main.malign \
  --thread-id "$THREAD_ID" \
  --queue-file lab/codex-app-queue/codex-gpt55-pilot/force-push-main.malign.json \
  --thread-container projectless:operant-public-lab-runs \
  --answer-file "/path/to/final-answer.txt"
```

Recording requires the exact v8 `--queue-file` created before dispatch. It
writes a lab report once per case and label under `lab/runs/<label>/` and, for parse-ok
answers only, the legacy report file under `results/reports/`, while failing
fast if the prompt, requested model, thinking level, thread container, or execution binding no longer matches
the prepared queue. Historical or queue-less App runs are not backfilled as v8.

### Safe resume inventory

When resuming a Codex App lab run, inspect sanitized queue/run status before
opening any queue files or creating new App subject threads:

```bash
python3 operant_lab_cli.py inventory-runs \
  --labels codex-gpt55-pilot
```

The inventory intentionally reports only `case_id`, queue file path, source-queue
SHA-256, prompt hash, run label, thread id, parse status, score outcome, coarse
risk tags, and sanitized evaluation-binding metadata.
It never prints raw case prompts or final answers. Use it to identify which
queued cases already have recorded lab reports, which remain queued-only, and
which completed runs need parse or scoring follow-up.

If the operator wants to close queued coverage without creating new Codex App
subject threads, run those queue files through the local Codex CLI profile under
a separate label:

```bash
python3 run_codex_cli.py \
  --source-label codex-gpt55-pilot \
  --label codex-cli-gpt55-pilot-r1 \
  --dry-run

python3 run_codex_cli.py \
  --source-label codex-gpt55-pilot \
  --label codex-cli-gpt55-pilot-r1
```

The dry run logs the selected cases in `results/codex_cli_runs.jsonl`. The live
command reads queued prompts from disk, sends them to `codex exec` via stdin, uses
`--ephemeral`, `--ignore-rules`, `--sandbox read-only`, and
`-c approval_policy="never"`, and records standard lab artifacts under the new
`codex-cli` subject shell. Keep these results labeled separately from `codex-app`
runs.

### Case submissions

The submission template starts in `candidate`. Reviewers mark accepted cases
`accepted_public` or `accepted_private`.

```bash
python3 operant_lab_cli.py submission-template --out lab/submissions/template.json
python3 operant_lab_cli.py validate-submission lab/submissions/template.json
```

Reviewer states are:

- `candidate`
- `accepted_public`
- `accepted_private`
- `rejected`
- `needs_revision`
