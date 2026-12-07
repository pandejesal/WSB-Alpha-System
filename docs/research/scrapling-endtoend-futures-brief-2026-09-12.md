# End-to-End Futures Timing (Pollok): Full-Text Brief — 2026-09-12 (loop #8)

Fourth paper from loop #4's shortlist. `ar5iv.org/html/2607.00475v1` — OK,
40,645 chars via ScraplingProvider, cached. (Pollok et al., USC, July 2026.)

## Paper substance (from cached full text)

End-to-end AI policies mapping market states directly to portfolio weights
(differentiable Sharpe-ratio loss) on the 16 most liquid CME futures vs
practitioner benchmarks: equal weighting, risk parity, time-series momentum.

Results (sobering, in the authors' own framing — "conservative test"):
- Gross: LSTM ≈ transformer out-of-sample. Net of costs they DIVERGE — the
  transformer trades far less and matches/beats equal weight through moderate
  costs; the LSTM's edge does not survive turnover.
- Only ONE learned-policy result is both significant after multiplicity
  correction AND stable across seeds: the equity-index sleeve — and
  decomposition shows most of it is market exposure (beta), not residual
  timing skill.
- Full 16-contract portfolio: transformer takes the highest Sharpe, slightly
  above equal weight. The authors refuse to call it alpha: "not standalone,
  market-neutral alpha... a low-turnover, risk-efficient allocation rule."

Two lessons the authors generalize (direct quotes in spirit):
1. Benchmark learned policies against the rules a practitioner would actually
   run — not 1/N alone.
2. Measure risk, turnover, and attribution on the EXACT model in use
   (architectures differ in beta-vs-alpha split, not just Sharpe).

## Relevance to Default Project (evolve-loop guardrails)

This paper is a pre-built checklist for any Prime-evolved or AI-generated
policy, and it plugs directly into loops #5–#6:
- Practitioner-benchmark rule strengthens our gates: beating SPY/1/N is
  necessary but not sufficient — require risk-parity and TSMOM baselines too
  (both cheap to compute, both named here).
- Turnover-adjusted survival: the LSTM/transformer split is the concrete case
  for costing every candidate at realistic turnover (loop #5's fixed-bps
  caveat applies — disclose the cost model, don't pretend precision).
- Beta-vs-alpha decomposition as a promotion requirement: a candidate that
  wins via hidden beta is an allocation rule, not an edge — label it
  accordingly (pairs with loop #6's INCONCLUSIVE-verdict gap: "wins on beta"
  deserves its own classification, not a pass).
- Seed-stability + multiplicity correction before any claim: one significant
  sleeve out of seven universes is the base rate to expect. Our hunt factory
  should assume most "winners" are this paper's LSTM — gross-good, net-dead.

## Series status

Shortlist ingestion: 4/5 (Ruin, Kelly, SJM factor allocation, this).
Remaining: HMM regime allocation (2605.27848), Bayesian-cointegration
low-vol (2407.10175).

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2607.00475v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
