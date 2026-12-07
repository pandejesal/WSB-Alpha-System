# Pre-registration: wide_value_top10 (NEW spec — standalone value premia)
Cycle: 190
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. Value
was buried 1/3 inside the c186 composite (which behaved as noisy MOM) and in
the 30-stock c15 rehab — NEVER tested standalone on the wide panel. In a
growth-dominated 2019-2026 window this is the contrarian tile: deep-value
names the bull left behind.
Rule (frozen): each month-end, VAL = 1/(last close / trailing-200d SMA)
(inverse-P/E proxy: cheap vs own trend, past-only); LONG bottom... LONG TOP-10
by VAL (cheapest), equal 1/10; T+1; ffill. SMA needs 200d warmup (disclosed;
early months hold fewer qualifiers — drop months with <10 qualified, disclosed).
Rationale (frozen): value crashes differ from momentum crashes (value bled
2020 lockdowns, paid 2021-2022 recovery); a value book's null structure (cheap
names at wrong times = value traps) is genuinely different from MOM nulls.
Prediction: excess the hard wall (growth bull punishes cheap); DD moderate;
perm unknown — the honest question.

## Strategy Spec (frozen)
id: wide_value_top10
family: wide_value (novel standalone; c15/c186 buried versions TABOOd separately)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin + qualified-months, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: crude price proxy, no fundamentals (same caveat as c15);
  value traps concentrate (cheap-for-a-reason names); warmup gaps early;
  small-cap cost understated.
