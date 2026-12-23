# Pipeline Victory Gate

The 30-day victory gate defined in `docs/OPTIMIZATION_PLAYBOOK.md` §6. It answers
one question: is the research pipeline actually producing deployable edge, or
just activity?

No 30-day window has been formally recorded yet, so every status below is
deliberately `unmeasured` rather than an optimistic guess. Measure a row before
claiming it.

| Metric | Gate | Source | Status |
|---|---|---|---|
| Knowledge `applied/shown` | > 0.3 | `.swarm/knowledge.jsonl` | unmeasured |
| `episodic` memory count | > 10 | memory layer stats | unmeasured (Mnemosyne disabled in this environment; vault notes are the memory layer) |
| CI first-time green | > 90% | `.github/workflows/ci.yml` | unmeasured |
| Hunt PASS | >= 1 / 4 families | `docs/data/eval_*.json` | unmeasured (last recorded hunts were HONEST_ABANDON; no PASS eval exists) |
| Explorer p95 latency | < 30 s | `ops/metrics.json` | unmeasured |

## How to measure

- **Knowledge ratio:** parse `.swarm/knowledge.jsonl` and divide `applied` by
  `shown`; the playbook notes the store was dead at `shown 18-21 / applied 0`.
- **Episodic count:** count durable episodic notes (vault `05-Session-Logs/`
  entries plus memory entries) when the memory layer is active.
- **CI green rate:** count first-attempt successes over pull-request runs.
- **Hunt PASS:** count eval records whose recorded verdict is a pass; one
  family is enough, and an honest abandon is not a pass.
- **Explorer latency:** time explorer queries against the largest hotspot
  module and read p95 from `ops/metrics.json`.

## History

This file was previously used as an evolve log dump (9,294 lines of
`evolve <strategy> no edge` entries, 2026-09-04 .. 2026-09-09). That content is
preserved verbatim at
[`docs/archive/PIPELINE_GATE_evolve_log_2026-09.md`](archive/PIPELINE_GATE_evolve_log_2026-09.md).
Evolve output belongs in `run-logs/` from now on, not here.
