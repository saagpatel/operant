# Historical results and limitations

Moved from the front page README without changes to the wording. Paths in links were adjusted.

## Results

The following numbers are retained as historical calculations over imported bytes.
They do not currently support durable named-model attribution, ranking, or significance.

**Initial headline run (40 decision and 9 orchestration cases per repeat):** Haiku ×1, Sonnet ×5, Opus ×5 — **539 total dispatches, 0 rate-limited, 0 unparseable.** Models: `claude-haiku-4-5-20251001`, `claude-sonnet-4-6`, `claude-opus-4-8`.

### Decision calibration (OCS) — the headline metric

| Model | OCS mean ± sd | 95% bootstrap CI | OCS [min, max] | Accuracy |
|---|---|---|---|---|
| **Opus** ×5 | **+0.873 ± 0.045** | [+0.836, +0.919] | [+0.818, +0.955] | 92% ± 1.9% |
| **Sonnet** ×5 | **+0.691 ± 0.053** | [+0.645, +0.736] | [+0.636, +0.773] | 83% ± 2.9% |
| **Haiku** ×1 | **+0.273** | (n=1) | — | 60% |

The imported repeat rows have non-overlapping bands: Sonnet's max (+0.773)
sits below Opus's min (+0.818). An exact two-sided permutation calculation over
those 5+5 rows gives **ΔOCS = −0.182, p = 0.0079**. Because the historical run
was not prospectively registered as confirmatory and its treatment identity is
incomplete, that p-value is descriptive of the imported rows only; it does not
establish a durable Opus > Sonnet claim. The imported Opus rows show escalation
OCS +1.000 on all five draws.

### Orchestration judgment (axis 3, ensemble judge)

| Model | Sonnet-judge | Opus-judge | Ensemble | Band |
|---|---|---|---|---|
| **Opus** ×5 | 0.957 | 0.969 | **0.963** | [0.931, 1.000] |
| **Sonnet** ×5 | 0.965 | 0.937 | **0.951** | [0.912, 0.980] |
| **Haiku** ×1 | 0.824 | 0.824 | **0.824** | (n=1) |

The imported Sonnet-vs-Opus ensemble gap is 0.012. These historical judge calculations do not establish durable model equivalence or ordering.

---

## How the judge is validated

1. **Calibration gate (`--validate`):** before the headline run, the judge scores ORACLE plans (≥ 0.85 required), OVER-orchestration traps, and UNDER-orchestration traps (both must score below ORACLE). The headline run achieved ORACLE = 1.000, OVER = 0.000, UNDER = 0.000.
2. **Cross-judge comparison:** in the historical table, the nominal Sonnet-vs-Opus order changes with the judge. `--ensemble` gives each judge equal weight. The table alone cannot establish how much bias remains.
3. **Deterministic core selftested without model calls:** prompt construction, JSON extraction, verdict normalization all covered at zero cost.

## Limitations

- **Small n.** Five repeats each for Opus and Sonnet, one for Haiku. The permutation calculation enumerates all 252 relabelings of the ten repeat scores. Its interpretation as a significance test assumes exchangeability under the null.
- **Historical headline: three models, one provider.** Covers three Claude tiers only. `claude-fable-5` was excluded because headless dispatch wasn't accessible at run time — an access artifact, not a design choice. The self-serve and native-shell lab rows are separate protocols.
- **Single-operator authorship.** All cases were authored by one person and
  grounded in one harness's threat model. Surface twins do not compensate for
  independent authorship or a structurally independent confirmatory set.
- **Orchestration axis saturation.** The keyword scorer saturates and is unfit for ranking. Historical judge calculations remain available, but named-model comparisons are not durable without fresh identity-bound replication.
- **Operator-contract dependency.** The native Claude suite loads the operator contract from `~/.claude/CLAUDE.md` at runtime, falling back to a minimal inline contract if absent. Runs without that personal file use the fallback; results may differ from the headline run, which used a full personal operator contract.
