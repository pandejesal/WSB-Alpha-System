# Full-Text Paper Ingestion via ar5iv + "Retail Trader's Ruin" Gate Diff — 2026-09-12 (loop #5)

Loop #4 recommended pulling the full text of 2607.20093. Done this cycle,
through the same plain-tier `ScraplingProvider` — no new tooling.

## Ingestion result (live, this session)

| URL | Result |
|---|--------|
| `https://ar5iv.org/html/2607.20093v1` | OK — 46,873 chars, full paper text with sections, citations, limitations |
| `https://arxiv.org/abs/2607.20093` | OK — 5,333 chars (abstract page, as expected) |

Finding: the research queue can ingest FULL paper text, not just abstracts.
Lane = ar5iv HTML (`ar5iv.org/html/<id>vN`). Cached under
`docs/data/scrape_cache/` so repeat reads cost zero network.
(`arxiv.org/html/` variant untested — ar5iv sufficed.)

## Paper substance (extracted from cached full text)

"Retail Trader's Ruin" (Darmanin, Hecatus Research, Malta, July 2026 —
not peer-reviewed; AI-assisted via Claude Code with author responsibility
accepted; replication code promised on publication).

Three predeclared gates, ALL required (conjunction):
- (a) Statistical edge after multiplicity correction: stationary-bootstrap
  CIs, hierarchical Benjamini-Yekutieli control, one-sided claim-exclusion
  tests, equivalence tests. Three-way verdicts: SUPPORTED / REFUTED /
  INCONCLUSIVE (unresolved, not failure).
- (b) Economic viability net of trading costs (parametric fixed-bps cost
  model — disclosed approximation, no margin/borrow/liquidity dataset).
- (c) Finite-bankroll survival under leverage (FINRA- and ESMA-anchored
  margin scenarios).

Results: oscillator, volume, calendar, candlestick = REFUTED (4/6); trend +
diversified momentum calibration benchmark = INCONCLUSIVE (CIs too wide),
none SUPPORTED. Validity signature: the momentum positive control is never
falsely falsified — INCONCLUSIVE across the full sensitivity grid, proving
the design has power discipline, not just a trigger-happy null.

## Gate diff vs our 5-gate spec (candidate additions to evaluate)

1. Equivalence testing + claim-exclusion tests: our spec refutes via p-value
   thresholds; the paper adds formal "prove it is NOT material" machinery and
   a third verdict (INCONCLUSIVE ≠ fail). Consider: does our registry
   distinguish "refuted" from "unresolved"? If not, we risk discarding
   underpowered-but-real edges — or promoting wide-CI noise.
2. Positive-control requirement: every methodology change should be checked
   against a known-real benchmark that must NOT flip to REFUTED. Cheap
   validity signature we could adopt for evolve-loop changes.
3. Survival gate: paper finds survival non-binding at US retail leverage but
   discriminating at higher EU leverage. Our spec has maxDD but no
   leverage-scenario survival test — relevant if any family ever uses margin.
4. Caveat the paper itself flags: fixed-bps costs, no peer review, single
   author + AI assistance. Treat as methodology reference, not gospel.

## Recommended next step (research queue, not this loop)

Fetch the replication code when published; reproduce the trend-family
INCONCLUSIVE result as the positive-control harness for our own gate changes.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2607.20093v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
