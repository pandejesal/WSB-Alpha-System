# Pre-registration: xasset_mom_top2 (NEW family — non-equity universe)
Cycle: 34 | Date: 2026-09-12 | Hermes direct inline, serialized per L038
Frozen BEFORE backtest. L044/L045 motivation: null-immune direction #1.
RECONSTRUCTED x2 (cycle43 audit: this filename repeatedly absent from
docs/data/ while sibling eval+script persist; content verbatim from record).

## Spec (frozen)
id: xasset_mom_top2 | family: xasset_momentum (novel) | venue: alpaca paper, long-only spot
universe: SPY+QQQ+BTC+ETH; crypto inner-joined onto SPY trading index -> 1910 bars
  2019-01-02..2026-08-07; weekend jumps collapse into Monday (disclosed, no lookahead); same-window SPY twin.
signal: MOM 12-1 per asset (126d mean skip 21d, past-only, month-end grid); LONG top-2 equal 1/2; no filters/overlays.
execution: shift+1 T+1, ffill, gross<=1.0, never short.
costs: per-leg W5 — SPY/QQQ via _tiered_cost_bps(spy,<equity>) ~8bps; BTC/ETH via _tiered_cost_bps(btc,'btc_vol') ~22bps; script asserts BTC-leg median > eq-leg median.
stats: Sharpe/OOS-last30%/maxDD/trips/excess/DSR(T1910,N30,100,200)/perm K200 seed7/boot/WF252-63/check_track().
kill: fail ANY -> HONEST_ABANDON + registry inactive + TABOO. Pass ALL + re-run -> ACCEPT path (paper only).
risks: 2-asset concentration, weekend-gap collapse, single venue, whipsaw, 4-asset pair luck (6 pairs).
eval: docs/data/cycle34_eval_xasset_mom.json (verdict HONEST_ABANDON 3/5: 0.84/0.627/-0.06/22/+693/perm 0.485/WF FAILED).
