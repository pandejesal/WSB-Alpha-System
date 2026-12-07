# Kelly Sizing Theory: Fractional Framework + Meta-CTA Crowding — 2026-09-12 (loop #35)

Kelly query (8 hits) → two papers serving the sizing thread (loop #6's
Kelly/VIX brief was empirical; this is the theory complement).

## Paper 1: fractional growth portfolios (full text)

`ar5iv.org/html/2109.10814v1` — OK, 42,580 chars (Brockwell, 2021 review).
Core results (from cached full text):
- Theorem 2.1: explicit distributional relation between fractional
  coefficient, Sharpe, and log-returns — the growth-vs-variance tradeoff
  quantified, so the fraction is chosen from a curve, not lore.
- Full Kelly maximizes long-run growth "but with distressingly large
  drawdowns along the way"; fractional Kelly buys drawdown relief at priced
  growth cost.
- Under reasonable assumptions fractional Kelly IS Markowitz mean-variance —
  the two sizing religions are one framework; leverage prescription identical.
- Flagged extension: GBM → jump-diffusion for skewed/heavy-tailed returns
  (converges with our heavy-tail regime notes, loops #27/#29).

Sizing prescription for the position-sizer review: pick the Kelly fraction
off Theorem-2.1-style curves (growth given up per unit of DD removed — same
tradeoff language as loop #10's cointegration sleeve), default to fractional
never full, and note the Markowitz equivalence kills "Kelly vs mean-variance"
debates before they start.

## Paper 2: Meta-CTA (abstract-level)

`abs/1610.10029` (2016): CTAs as Kelly optimizers with power-law price impact
→ deterministic price dynamics with phase diagram; meta-strategies avoid
critical zones or go contrarian opportunistically. Toy model, no OOS —
file as mental model, not evidence: trend-crowding creates its own
predictability (impact footprints), and the edge is in AVOIDING critical
phases, which rhymes with our regime-overlay work (loops #7/#9) from the
market-microstructure side.

## Repro (discovery query)

    # export.arxiv.org: cat:q-fin.PM+AND+all:%22Kelly+criterion%22+AND+all:trading (8 hits)

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
