# Pre-registration: attention_slow639 (NEW spec — signal smoothness axis)
Cycle: 201
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. c200
(attention-VT) passes all 5 gates, sole-fails WF consistency (1.98): quarter
variance from -3s to +4s. The 20d/63d attention ratio whipsaws on event spikes
(fast in, fast out → violent quarter swings). A SLOWER ratio (63d mean /
252d median) captures sustained sponsorship instead of spikes — smoother
signal, smoother quarters, directly addressing the failing gate.
Rule (frozen): identical to c199/c200 base (monthly top-10, T+1, W5, 20%
vol-target overlay clip [0.25,1.0], per-null rescale) EXCEPT VRATIO =
63d mean / 252d median volume (vs 20d/63d). All else identical (isolates
smoothness as the single variable vs c200).
Rationale (frozen): sustained attention (institutional accumulation over a
quarter) persists; spike attention (single earnings/events) reverses. Slow
ratio selects the former — fewer violent entries/exits, lower quarter
variance, consistency down toward <1.5 while economics (0.975-class Sharpe)
mostly intact.
Prediction: trips down (~400-600), DD similar or better, Sharpe similar,
  consistency the test (hope <1.5), perm hopefully stable.

## Strategy Spec (frozen)
id: attention_slow639
family: volume_attention_slow (smoothness variant; c199/c200 fast versions TABOOd separately)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: monthly signal/T+1, ffill + vol overlay. Gross<=1.0, long-only.
costs: tiered W5 on FINAL turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 with per-null rescale.
L056 checklist: print tmin + scale stats, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: slow ratio lags fresh sponsorship (misses new breakouts);
  252d median needs long warmup (early months thin — disclosed); small-cap costs.
