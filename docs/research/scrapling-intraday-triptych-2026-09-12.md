# Intraday-Falsification Triptych: Three Nulls, One Rule — 2026-09-12 (loop #31)

Two more #28-query hits complete a triptych with loop #28's MNQ study —
three independent null results on intraday edge, same data era (2021–25),
same verdict family. Both abstracts verified live this session.

## The three panels

1. `abs/2605.04004` (#28): 14 OHLCV signal families, none survive 2pt friction.
2. `abs/2605.17724` (this loop): LSTM vs gradient boosting on MNQ 5-min bars,
   944 days, expanding-window walk-forward, 3 OOS periods, target = close vs
   10:30 open ±10pts. No config beats the 51.8% base rate (GBM 50.00–50.89%,
   LSTM 50.59%; permutation p-values non-significant). Architecture doesn't
   matter when the signal isn't there — GBM ≈ LSTM ≈ coin.
3. `abs/2605.11423` (this loop): VVG day-classifier (overnight gap + first
   30-min return + first-bar volume vs 20-day baseline, expanding-window
   thresholds) finds a REAL intraday regime — morning continuation + late
   reversal on a small day subset. But no strategy built on it passes the
   program's criteria (OOS WF, net of costs, cross-year consistency).
   Author's own verdict: "descriptive rather than predictive."

## The rule for Default Project

Panel 3 draws the line the hunt factory must enforce: regime IDENTIFICATION
success ≠ strategy viability. A classifier that finds structure has produced
a feature, not an edge — tradability requires the full criteria stack
(sample size, friction, consistency). Panels 1–2 set the prior: intraday
OHLCV edge is absent until proven otherwise, and model sophistication
(LSTM/GBM/foundation-inspired) does not move the null.

Practical consequences:
- Any intraday proposal must pre-commit to the triptych's criteria
  (|t|≥2, ≥30 trades, net of stated friction, cross-year consistency) BEFORE
  results — the bar is published, no negotiation.
- Descriptive findings (like VVG regimes) route to the FEATURE backlog
  (conditioners for existing families, cf. loop #7/#9 regime notes), never
  directly to strategy promotion.
- This triptych is the evidentiary backbone of loop #23's boundary (no
  intraday LLM timing) extended to ALL intraday methods: three papers, three
  methods (rules, ML, regime-classification), one null.

## Repro (discovery query)

    # export.arxiv.org walk-forward-flavored query, 21 hits (see loop #28 doc)

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
