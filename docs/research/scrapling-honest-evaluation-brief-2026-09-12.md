# Honest-Evaluation Thread: Leaky Oracles Survive DSR — 2026-09-12 (loop #15)

New thread: backtest-overfitting methodology, serving loops #5–#6's verified
gate gaps directly. Discovery query `cat:q-fin.ST + "backtest overfitting"`
→ 4 hits, first-try. Lead paper is PDF-only (ar5iv = abs chrome, 5,427
chars), but its abstract is substantive enough for a full brief.

## Lead paper (abstract-level)

`abs/2608.27734` — "What survives honest evaluation?" (Gencay, Aug 2026).
LLM strategy-discovery system with structural (not procedural) corrections,
453-stock point-in-time US universe + 39-ETF multi-asset, realistic
transaction/impact/borrow costs:

1. LEAKY ORACLE POSTING SHARPE 35 SURVIVES DSR AND PBO COMPLETELY. Statistical
   correction cannot substitute for structural leakage prevention. The
   guardrail (registry-validated tools whose feature space excludes look-ahead
   BY CONSTRUCTION) is proven non-redundant by demonstration, not argument.
2. Search-aware deflation: every evaluation the search performs is recorded;
   reported performance is deflated by that trial count. Best in-sample
   Sharpe climbs with each trial — the deflation threshold climbs faster.
3. Honest evaluation REJECTS EVERY LLM-discovered strategy (2 frontier
   models, ≤100 candidates, 5 runs) via complementary instruments catching
   selection luck, predicted rank degradation, and OOS collapse — while
   CERTIFYING passive benchmarks (OOS CIs excluding zero) and scoring a human
   trader's production system under identical instruments.
4. Formal result: pre-registered hypotheses earn LOWER evidential bars than
   brute search, with quantified sample sizes for credible certification of
   moderate edges.

## Relevance to Default Project (highest of any loop so far)

- Point 1 is the single strongest external justification for our
  point-in-time / no-look-ahead architecture: DSR + PBO pass a Sharpe-35
  fraud. Any future proposal to "just add another statistical test" instead
  of enforcing PIT discipline is answered by this paper.
- Point 2 maps exactly onto `docs/research/SESSION-REPORT-TRIAL-LEDGER-DSR-*`:
  the trial ledger is not bookkeeping, it IS the deflation instrument. Gap to
  close: verify the ledger records EVERY evaluation (including discarded
  candidates — the paper's mechanism only works on complete trial counts).
- Point 3 gives us the comparator protocol: run passive benchmarks AND a
  frozen reference strategy through every new gate version (loop #6's
  positive-control harness, now with a published template).
- Point 4 operationalizes loop #5's pre-registration item: fewer trials +
  pre-registered hypothesis = lower bar, quantified. The hunt factory should
  price search budgets explicitly (each candidate generated raises the bar
  for all of them).

## Other hits (queued)

- 2608.23808 — "MinervaScore as Statistical Robustness Grade" (luck-vs-edge
  grading incl. trial counts, OOS survival, history sufficiency). Direct
  complement; ingest next.
- 2209.05559 — DRL crypto backtest-overfitting practice; 2008.09481 —
  low-frequency JSE patterns. Lower priority.

## Repro (discovery query)

    # https://export.arxiv.org/api/query?search_query=cat:q-fin.ST+AND+all:%22backtest+overfitting%22&sortBy=submittedDate&sortOrder=descending&max_results=10

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
