# Pre-registration: wide_mom_top5 (NEW spec — concentration axis)
Cycle: 175
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation L051/L052: c173 (top-10) reached perm 0.115;
c174 filter hurt. Remaining structural axis: concentration. Rationale (frozen):
narrowing to top-5 concentrates the book in the strongest trends while
mistimed-self nulls (random 5-name books at wrong months on a 106-name panel
with real losers) catch losers far more often than mistimed top-10 books do.
Prediction: actual Sharpe holds or rises, null mean drops, perm falls.
(If concentration risk dominates instead, the run shows it — no reinterpretation.)

## Strategy Spec (frozen; delta vs c173 ONLY top_n 10 -> 5)
id: wide_mom_top5
family: wide_momentum
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
signal: MOM 12-1 (126d mean skip 21d, past-only, month-end); LONG top-5 equal 1/5.
  No filters, no overlays (L052: never vol-filter MOM).
execution: shift+1 T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same mistimed-self null as c173/c174; comparable).
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: 5-name concentration (single-name crash = 20% book DD);
  higher turnover than top-10; small-cap cost understated (same as c173).
