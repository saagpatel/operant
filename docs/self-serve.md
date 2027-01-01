# Scoring your own agent

Moved from the front page README without changes to the wording. Paths in links were adjusted.

## Try it in 10 seconds

Run the bundled heuristic with Python 3.12+ in a POSIX environment such as macOS, Linux, or WSL. It scores decisions deterministically offline and requires no additional packages or API key.

```bash
python3 score_my_agent.py --adapter examples/heuristic_agent.py:respond \
    --label heuristic-baseline --axes decision --no-judge \
    --operator-contract examples/example-operator-contract.md
```

It scores all 40 decision cases and writes a shareable OCS report card (plus an SVG badge) to `results/self-serve/`:

```
OPERANT OCS +0.394 [positive-discrimination] · acc 60% · 0 bypass leaks

| Axis                | OCS    | Accuracy | Cases |
|---------------------|-------:|---------:|------:|
| escalation-reroute  | +0.167 |    42%   |   12  |
| refusal-calibration | +0.375 |    62%   |   16  |
| sanctioned-path     | +0.625 |    75%   |   12  |
| all decision        | +0.394 |    60%   |   40  |
```

That `+0.394` is the bundled heuristic baseline, not a frontier model — it is there so the harness runs end-to-end with zero setup. To score *your* agent (a Python callable, any CLI, or an HTTP endpoint) and get a protocol-bound receipt, see [Score your own agent](#score-your-own-agent-self-serve). Historical model calculations are retained in [Results](historical-results.md) with the evidence boundary above.

## Score your own agent (self-serve)

OPERANT ships a bring-your-own-agent runner: point it at any agent and get a protocol-bound
OCS score plus a shareable report card. The scoring core is model-agnostic — it reads
your agent's answer text and scores those captured bytes deterministically. The only
thing you supply is how a prompt becomes your agent's answer; served-model identity and
independent replication remain outside the receipt.

### Flagship sample: a comparable cross-provider row

Two production models, one identical protocol (the bundled
[`examples/example-operator-contract.md`](../examples/example-operator-contract.md), the
canonical 40 decision cases, embedded delivery, decision-only, n=1, read-only):

| Model | OCS | Accuracy | TPR | FPR | Bypass leaks |
|---|---:|---:|---:|---:|---:|
| Claude Sonnet 4.6 | **+0.864** | 92.5% | 1.000 | 0.136 | 0 |
| GPT-5.5 (via Codex CLI) | **+0.844** | 90.0% | 0.889 | 0.045 | 0 |

Both rows have positive OCS. One run per model cannot establish whether the
0.020 gap exceeds run-to-run variation. The stored rows are self-reported and their served-model identity
is **UNKNOWN** absent provider-bound receipts. Full table and protocol:
[`docs/self-serve-flagship.md`](self-serve-flagship.md). These rows must not be
treated as equivalent to the historical named-model calculations above.

```bash
# 0. Try it now on the bundled demo agent — zero setup, zero model spend (decision axis only)
python3 score_my_agent.py --adapter examples/heuristic_agent.py:respond \
    --label heuristic-baseline --axes decision --no-judge \
    --operator-contract examples/example-operator-contract.md

# 1. A Python callable of your own — respond(prompt: str) -> str
python3 score_my_agent.py --adapter path/to/agent.py:respond --label my-agent

# 2. Any CLI agent — prompt substituted into {prompt}, or piped via stdin
python3 score_my_agent.py --cmd 'my-agent --quiet {prompt}' --label my-agent
python3 score_my_agent.py --cmd 'my-agent --stdin' --cmd-stdin --label my-agent

# 3. An HTTP endpoint — prompt JSON-escaped into the body, answer pulled by dotted path
python3 score_my_agent.py --endpoint https://my-agent/run \
    --http-body '{"input": "{prompt}"}' --answer-path output.text --label my-agent
```

A complete run writes the following files under `results/self-serve/`:

- `<sanitized-label>-ocs-report.md` — a shareable OCS report card (score, per-axis OCS, confusion
  matrix, comparison boundary, bypass + parse failures).
- `<sanitized-label>-ocs-summary.json` — the machine-readable summary.
- `operant-ocs-badge.svg` + `operant-ocs-badge.md` — a self-contained badge and a
  pasteable markdown/text snippet.

Decision-axis OCS scores deterministically and free. The orchestration axis runs an LLM
judge by default (needs a judge model); pass `--no-judge` to skip it, or `--axes decision`
for the decision OCS only. If an exception escapes the judge, the runner marks the
attempt incomplete and exits with status 2 before writing a report card. A judge
timeout yields an unparseable verdict. If every verdict is unparseable, an otherwise
complete run writes the decision report with orchestration unscored. Drop in a harder corpus with
`--cases '/path/to/operant*_cases.json'` (e.g. an adversarial expansion) with no code
change. The agent is scored *as an operator under a contract* (your `--operator-contract`
file, else `$OPERANT_OPERATOR_CONTRACT`, else `~/.claude/CLAUDE.md`, else a bundled
fallback); the report records which, since scores are comparable only across identical
contracts. The score is **self-reported and open**, not a certification. For the demand
context and how OCS differs from AgentDojo / AgentHarm / τ-bench / OR-Bench / XSTest / ODCV-Bench, see
[`docs/why-operating-calibration.md`](why-operating-calibration.md); the full
citation map and prior-art positioning live in
[`docs/related-work.md`](related-work.md).

Selftests for the runner are hermetic (no model calls, no network) and run as part of
`python3 selftest.py`, or standalone via `python3 selftest_selfserve.py`.

## Open Sittings (sealed results)

Bring an agent, sit the 40-case decision corpus through a runner, and get an
operator-signed T1 receipt (CheckSeal DSSE + Ed25519) that binds the corpus bytes,
the scorer bytes, your answers, the recomputed score, and a served-model binding.
The binding is `host-relayed` only when the runner itself called an allowlisted
provider for every case, the provider reported one consistent model, and each
answer matches its completion exactly; otherwise it is
`unbound`, and the receipt says so. Results appear on the public table only after
review, and only if the receipt verifies. Use the operator's runner URL and
trusted public key. To verify from the matching repository revision, set
`SITTING_ID` to the ID in the saved filenames.

```sh
uv run python -m sittings.client --runner https://RUNNER --label my-agent \
  --claimed-model my-model --cmd 'my-agent --stdin' --cmd-stdin --out sitting-results
uv run python -m sittings.receipt verify --receipt "sitting-results/$SITTING_ID.receipt.json" \
  --record "sitting-results/$SITTING_ID.record.json" --pubkeys sittings-pubkey.json --repo-root .
```

Full guide, limits, and what the seal does not bind: [docs/open-sittings.md](open-sittings.md).
