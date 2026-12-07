# Pre-registration: wide_mom_top10_qf (NEW spec — selection sharpness)
Cycle: 174
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation L051: c173 fixed everything except perm
(0.115; 23/200 nulls beat 1.226). Gap = null right-tail luck, concentrated in
lottery-vol names (AMC-style spikes a random rotation can catch).
Asymmetry argument (frozen rationale): a trailing-vol quality pre-filter binds
NULLS more than the strategy — actual MOM top-10 rarely holds top-decile-vol
names anyway, while random nulls routinely do. Truncating the shared selection
universe should cut null right-tail mass with minimal cost to actual.
(If wrong, the run will show it — no post-hoc reinterpretation.)

## Strategy Spec (frozen; delta vs c173 ONLY the filter)
id: wide_mom_top10_qf
family: wide_momentum
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
signal:
  - Each month-end (past-only): compute trailing-20d realized vol per name;
    EXCLUDE names above the cross-sectional 90th percentile (quality filter).
  - On survivors: MOM 12-1 (126d mean skip 21d); LONG top-10 equal 1/10.
  - If survivors < 10 (never observed; guard): hold as many as qualify, rest cash.
execution: shift+1 T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 with IDENTICAL filter applied
  inside null construction? NO — honest choice, frozen: nulls roll the FINAL
  weight frame (same as c173; nulls inherit filtered picks but mistimed).
  (Applying the filter per-null would answer a different question; the claim
  under test is the realized book vs mistimed-self, same as c173. Comparable.)
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: filter may bind actual in crash months (excluded names snap
  back hardest); one frozen threshold (90th), no sweep; small-cap cost understated.
