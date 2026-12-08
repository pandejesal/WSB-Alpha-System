# Pre-registration: wide_mom_voltarget (NEW spec — VT on winning base)
Cycle: 202
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. Last
untested combination with precedent: c32 VT preserved perm on sentiment
(0.44->0.415) and c200 VT preserved perm on attention (0.035->0.01) while
fixing DD both times. Applied to W1 (perm 0.115, DD 0.324): expectation per
precedents is DD relief + Sharpe intact + perm STATIC (~0.1) — i.e., likely
abandon at sole-fail perm again. Run because the combination is unopened on
THIS base and precedents are 2/2, with eyes open.
Rule (frozen): c173 signal IDENTICAL (MOM12-1 top-10 monthly, T+1 ffill);
overlay: scale_t = 0.20/(rv20*sqrt(252)) of UNSCALED W1 book, past-only,
shift+1, clip [0.25,1.0], never lever. Perm with per-null rescale.
Rationale (frozen): third test of the overlay-preserves-perm regularity; DD
margin widens (0.324 -> ~0.26); if perm surprises downward past 0.05 while
all else holds, ACCEPT path opens (re-run required).

## Strategy Spec (frozen)
id: wide_mom_voltarget
family: wide_momentum_voltarget (overlay variant; signal identical to c173)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: signal shift+1, scale shift+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on FINAL turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 with per-null rescale.
L056 checklist: print tmin + scale stats, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: overlay adds turnover; precedents predict static perm (likely
  sole-fail repeat); small-cap cost understated.
