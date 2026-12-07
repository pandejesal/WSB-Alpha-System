# Volatility-Forecasting Brief: Where Regime Info Should Enter — 2026-09-12 (loop #39)

Volatility query (7 hits) → two verified abstracts (lead paper PDF-only per
loop #9 rule; abstracts substantive).

## Paper 1: RG-ResMoE (abstract-level)

`abs/2608.12251` (Aug 2026): 5-day realized-vol forecasts, 1,027 US equities,
rolling walk-forward. Core architectural finding: regime information
DESTABILIZES neural training when fed as direct features — route it through
expert gating instead (base predictor on stock features + gating network
routing residual corrections by regime state). Beats capacity-matched MLP on
accuracy AND training stability; replicated on Japanese panel.

Transferable rules for any evolve-loop ML work: (a) regime variables route,
they don't predict — same separation as loop #7's detection-not-prediction;
(b) matched-everything evaluation (capacity, tuning budget, seeds) as the
comparison protocol — unmatched comparisons are the documented cheat mode;
(c) independent-panel replication (Japan) as the generalization bar.

## Paper 2: SPX regime-switching vol toolkit (abstract-level)

`abs/2510.03236`: 11y SPX realized vol from 5-min bars; three regime methods
(soft Markov switching, distributional spectral clustering + XGBoost
assignment at prediction time, HAR-coefficient regimes via Mood-test
segmentation) plus forward-looking sentiment features. A ready-made toolkit
for the VIX-sizing input (loop #6) and the SJM-vs-HMM bake-off (loop #9) —
third and fourth contestants, same OOS protocol required.

## Repro (discovery query)

    # export.arxiv.org: cat:q-fin.ST+AND+all:%22volatility+forecasting%22+AND+all:regime (7 hits)

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
