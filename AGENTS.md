# Purpose

OPERANT is an operating-agent calibration benchmark with public MCP access. The
root scripts score and validate benchmark runs; `operant_lab/` contains the
self-serve runner and local lab utilities.

# Layout

- `operant*.json`, `generated/`, and `operant_templates.json`: benchmark inputs
  and generated case data.
- `operant_lab/`, root `*.py`, and `examples/`: scoring, execution, lab tools,
  and fixtures.
- `sittings/`: sitting runner and client, receipt signing and verification, and
  review queue tools.
- `web/`: static published-sittings table and browser-side receipt checks.
- `proofs/`: Lean proofs for OCS invariants; `proofs/run-proofs.sh` checks them.
- `lab/public/`: sanitized public artifacts. Private run data stays under
  `lab/runs/` and `results/`.
- `mcp/`: read-only MCP server, scripts, tests, and generated corpus/manifest.
- `docs/`: benchmark policy, evidence limits, and operating guidance.

# Setup

Install `uv` 0.13.9 or any later 0.13.x and use Python 3.12 or newer. The repository's preferred
Python patch is in `.python-version`. Install Node.js from `.node-version` with
its bundled npm version, then run `make check` from the repository root.

# Checks

`make check` runs the frozen Python environment, compile and unit checks,
evaluation-split verification and Ruff lint, locked MCP install,
generated-file checks, typecheck, tests, CLI build and probe, and package
parity. It runs live manifest authentication when the independent
`MCP_TRUSTED_PUBLISHER_PUB` path is configured; otherwise it reports that
authentication was not run. The explicit `verify:manifest` command remains
fail-closed when the pin is missing. Before an authenticated live release,
provision that pin independently and run `make verify-manifest`. `make check`
does not dispatch paid providers.
Run the web checks alone with `make check-web`. Run the Lean proof checks with
`proofs/run-proofs.sh` when Lean 4 is installed.

# Boundaries

- Changing any of the four canonical case files (`operant_cases.json` and
  `operant_axis{2,3,4}_cases.json`) or their SHA-256 digests in
  `lab/public/evaluation-split-registry.json` requires the owner's separate,
  explicit approval. Record that approval in the commit or PR making the change.
  For experiments, keep new or modified cases in a separate file outside the
  default root `operant*_cases.json` glob. Select it with `OPERANT_CASES` for
  decision cases or `OPERANT_AXIS3_CASES` for orchestration cases. Leave the
  canonical files and registry untouched.
- `score_orchestration.py` and `score_orchestration_judge.py` are hash-bound.
- `lab/public/` and `mcp/src/*.generated.ts` are generated or hash-bound public
  evidence; preserve their bytes unless the task explicitly governs regeneration.
- `lab/` private run data and `results/` are user data. Do not read, overwrite,
  publish, or remove them without a task that requires it.
- Provider dispatch can incur cost. Keep routine checks offline; a paid dispatch
  is optional and requires explicit task authority.
- Do not publish, release, or deploy unless the task explicitly requests it.

# Delivery

Keep changes scoped to the requested outcome. Run the narrowest relevant checks
and `make check` when the task requires the full contract. Report actual results
and distinguish local checks from provider, production, or human acceptance.
Preserve unrelated changes and use small conventional commits when committing
is part of the task.
