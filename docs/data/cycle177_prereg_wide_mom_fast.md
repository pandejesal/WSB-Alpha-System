# Pre-registration: wide_mom_fast63 (NEW spec — rotation-speed axis)
Cycle: 177
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation L054 refined mechanism: FASTER-rotating
picks separate mistimed-self nulls better (slow smooth picks hug nulls —
c176 proved it backwards). Direct test: halve formation 126d->63d and skip
21d->10d, everything else identical to c173.
Prediction (frozen): perm drops vs 0.115 (nulls diverge); Sharpe may drop
(whipsaw + turnover) but must stay >=0.8; trips rise.
If Sharpe collapses below gate while perm passes, the axis is mapped (speed
buys significance at the cost of return) — still an honest abandon, and the
speed/significance tradeoff gets logged for future design.

## Strategy Spec (frozen; deltas vs c173 ONLY lookback 126->63, skip 21->10)
id: wide_mom_fast63
family: wide_momentum
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
signal: MOM rank = mean daily return trailing 63d skipping last 10d
  (past-only, month-end); LONG top-10 equal 1/10. Raw mean (L054: no Sharpe-rank).
execution: shift+1 T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover — EXPECTED higher turnover (faster rotation);
  costed by identical machinery, no adjustment.
stats battery: standard + perm K=200 seed 7 (same null; comparable).
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: whipsaw in choppy regimes; turnover/cost drag; 63d window
  noisier estimates; small-cap cost understated (same as c173).
