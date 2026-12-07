# Dynamic Factor Allocation (Shu/Mulvey) Full-Text Brief — 2026-09-12 (loop #7)

Third paper from loop #4's shortlist, ingested full-text via the proven
ar5iv lane. `ar5iv.org/html/2410.14841v1` — OK, 73,834 chars through
`ScraplingProvider`, cached.

## Paper substance (from cached full text)

Shu & Mulvey (Princeton, Oct 2024). U.S. equity universe: market + six
long-only style factors (value, size, momentum, quality, low volatility,
growth). Pipeline:
1. Per-factor bull/bear regime inference with the sparse jump model (SJM) —
   temporal clustering with a transition penalty + per-feature weights.
   Features: factor active-return risk/return measures + broad market
   environment variables. Claimed more stable/interpretable than classic
   regime-switching models.
2. Validation via hypothetical single-factor long-short strategy per factor:
   positive Sharpe across ALL factors, low cross-correlation — i.e. the
   regime signals carry independent information per factor.
3. Regime views fed into Black–Litterman to build a fully-invested long-only
   multi-factor portfolio with dynamic tilts.

Core philosophy (quoted in spirit): regime analysis does NOT predict when a
shift will occur — it identifies that one HAS occurred, then tilts. Detection,
not forecasting.

## Relevance to Default Project

- Direct factor overlap: momentum, low volatility, quality = our
  us_momentum / us_lowvol / quality families. A paper that allocates across
  exactly our factors with a regime overlay is a design reference, not background.
- SJM vs HMM: loop #4 surfaced an HMM regime paper (2605.27848); this paper
  claims SJM beats traditional regime-switching on stability. If
  `regime_detection` docs currently assume HMM/Markov-switching, SJM is the
  named alternative to trial — stable regimes matter more than clever ones
  for allocation (whipsaw kills).
- Detection-not-prediction is a guardrail for our own regime work: any regime
  overlay that implicitly forecasts turning points should be re-examined; the
  paper's identification framing is the safer specification.
- Black–Litterman as the combiner for multi-family tilts (dual_momentum /
  ensemble context): views = regime inferences, which keeps allocation
  disciplined instead of ad-hoc weighting.
- Caveat: long-only, fully-invested U.S. index universe; single-factor
  long-short validation is hypothetical (frictionless). Net-of-cost proof is
  missing — same fixed-cost skepticism from loop #5 applies.

## Series status

Loop #4 shortlist ingestion: 3/5 full texts done (Ruin #5, Kelly #6, this).
Remaining: end-to-end futures timing (2607.00475), HMM regime allocation
(2605.27848), Bayesian-cointegration low-vol (2407.10175).

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2410.14841v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
