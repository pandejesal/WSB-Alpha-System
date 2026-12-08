# Pre-registration: dist_pairs_top5 (NEW family — high-active-share exotica)
Cycle: 36
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: L047 last untested axis (high active
share outside timing/selection-on-mega-caps). Distance-method pairs
(Gatev et al.): market-neutral, active share ~100%, nulls = mistimed pair
books with real dispersion (no bull subsidy, no SPY-hug).
RECONSTRUCTED 2026-09-12 (cycle43 audit found the original prereg file
missing from docs/data/ while eval + script remained; content restored
verbatim from session record; eval docs/data/cycle36_eval_dist_pairs.json
and script tools/run_c36_dist_pairs.py unchanged).

## Strategy Spec (frozen)
id: dist_pairs_top5
family: statarb_pairs (novel; no pairs family in hunts/evolve)
venue: alpaca (paper; shorts = easy-to-borrow 30 large-caps assumption)
universe: 30-stock rotation_universe, 1910 bars. Same SPY twin.
construction (frozen params, classic Gatev, NO stationarity test — honestly
  labeled DISTANCE pairs, not cointegration-tested):
  - Books stepped every 6 months: formation = trailing 252 trading days,
    trading = next 126 trading days. First formation 2019-01..12, first
    trades 2020-01. Between books: flat (cash) during 1-day handover only.
  - Formation: normalized log-price SSD over all 435 pairs; rank; top-5.
    (No name-overlap constraint — disclosed.)
  - Spread per pair: logP_A - beta*logP_B, beta = formation OLS slope
    clipped to [0.3, 3.0]. mu/sd from formation.
  - Trading signal (daily, past-only): z = (spread-mu)/sd.
    enter |z|>2 (long loser / short winner, dollar-biased by beta),
    exit |z|<0.5 or book end (force-flat last trading day).
sizing (frozen): per-pair gross target 0.20 of book (0.10 per leg side at
  beta=1; beta scaling adjusts notionals, gross capped 1.0 across 5 pairs).
execution: positions shifted +1 (T+1). Gross<=1.0, net ~0 by construction.
costs: W5 turnover on |dW| + 3%-ann borrow on short legs (same as c33).
stats battery: standard (Sharpe/OOS-last30%/maxDD/trips/excess/DSR/perm
  K=200 seed7/boot/WF/check_track).
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO distance-pairs. (If THIS fails, all L044 axes exhausted:
  next cycle files exhaustion assessment + 4/5-watchlist memo per loop STOP.)
risks disclosed: post-2000 pairs decay/crowding, 2020-03 correlation-1
  (spreads blow past stops with no exit fill modeled — exits at close,
  disclosed), beta drift intra-book, only 5 pairs concentration, formation
  lookahead NONE (all trailing).
