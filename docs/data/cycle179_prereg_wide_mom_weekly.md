# Pre-registration: wide_mom_weekly (NEW spec — rebalance-frequency axis)
Cycle: 179
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation L054/L055: formation length can't change
monthly rotation (trips ~= parent); the frequency itself is the remaining
rotation lever. Weekly rebalance genuinely changes WHAT rotates week to week.
Rule (frozen): MOM 12-1 (126d mean skip 21d, past-only) ranked every Friday
close (last trading bar of each ISO week); LONG top-10 equal 1/10; T+1
(effective next trading bar); forward-filled intra-week.
Rationale (frozen): weekly picks diverge faster across time, so mistimed-self
nulls hold materially different books than actual — perm should drop vs 0.115
if timing carries edge. Costs: weekly turnover ~4x monthly, fully costed by
identical W5 machinery (no adjustment — the drag is the hypothesis cost).
Prediction: trips ~200-250; Sharpe must stay >=0.8 net of the extra turnover.
(If whipsaw dominates, Sharpe/DD fail while perm passes — still abandon, and
the frequency tradeoff gets logged.)

## Strategy Spec (frozen; deltas vs c173 ONLY weekly grid)
id: wide_mom_weekly
family: wide_momentum
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: Friday-signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: script prints tmin and ABORTS (no eval written) if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: whipsaw drag; Friday-holiday weeks shift signal day (uses
  last available bar of week — disclosed); small-cap cost understated.
