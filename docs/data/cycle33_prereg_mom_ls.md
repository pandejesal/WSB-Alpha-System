# Pre-registration: mom_ls_30stk (NEW family — first short-leg test)
Cycle: 33
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: L044 — perm wall is structural to
long-only bull panels; a long/short book has null mean ~0-costs, so a real
edge MUST show perm<=0.05 if it exists. This is the null-immune test.

## Strategy Spec (frozen)
id: mom_ls_30stk
family: momentum_longshort (novel; all prior families long-only)
venue: alpaca (paper; shorting allowed on Alpaca paper, easy-to-borrow largecaps assumed)
universe: 30-stock rotation_universe (same panel list as tools/run_w11_backtest.py),
  full 1910-bar window 2019-01-02..2026-08-07, identical-window SPY twin.
signal (frozen, minimal params):
  - MOM 12-1: mean daily return over trailing 126d skipping most recent 21d,
    computed past-only at each month-end (first-trading-day grid).
  - LONG top-3, SHORT bottom-3. Equal weight: each name |w|=1/6
    (gross 1.0: 0.5 long / 0.5 short, net ~0, drifts between rebalances).
  - NO quality filter, NO composite, NO vol overlay (one idea, minimal params).
execution: weights shifted +1 (T+1), forward-filled. NEVER levered (gross<=1.0).
costs (frozen, honest):
  - turnover: tiered W5 via _tiered_cost_bps(spy,'momentum_longshort') on
    |dW| of the full 30-col weight frame (both legs), fallback 5bps.
  - short borrow: 3.0% annualized on short-side notional, charged daily
    (0.03/252 per unit short). Hard-to-borrow spikes NOT modeled: disclosed
    limitation (all 30 are large-cap, easy-to-borrow in practice).
stats battery: same as c31/c32 (Sharpe/OOS-last30%/maxDD/trips/excess/DSR
  T=1910 N=30,100,200 / circular perm K=200 seed 7 / stationary boot /
  WalkForwardValidator 252/63 / check_track()).
  perm nulls: rolled long/short books (same construction) — null mean ~0
  minus costs, no bull subsidy.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO long/short-MOM on this panel. Pass ALL + independent
  re-run -> ACCEPT path (registry paper entry, still never live).
 risks disclosed: momentum crash months (2021 value snapback), short squeeze
  gaps, borrow assumption, 6-name concentration, quant crowding.
