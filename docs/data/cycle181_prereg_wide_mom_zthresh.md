# Pre-registration: wide_mom_zthresh (NEW spec — significance-threshold axis)
Cycle: 181
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation L057/L058: last single-signal axis before
ensemble-voting. Top-N forces holding the Nth-best name even when mediocre;
a cross-sectional significance threshold holds ONLY statistically strong
trends and varies the count with opportunity.
Rule (frozen): each month-end, z-score MOM 12-1 (126d mean skip 21d) across
all 106 names (past-only, cross-sectional mean/std); HOLD names with z > +1.0,
equal weight; if NONE qualify that month, hold SPY 1.0 (defensive fallback —
keeps exposure; disclosed SPY-hugger risk in prolonged droughts, L047).
Rationale (frozen): the book holds only right-tail trends (typically 8-20
names; count varies), so mistimed-self nulls rotate through significance
windows they don't belong in — crash-formed spikes enter nulls at the worst
times while actual holds confirmed trends. (If z>1 merely recovers top-10,
result ≈ c173 and perm won't move — the run decides.)

## Strategy Spec (frozen)
id: wide_mom_zthresh
family: wide_momentum
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin (also fallback asset).
execution: shift+1 T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery; variable-count books change turnover, costed).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin + qualifying-count stats, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: z-threshold is one frozen value (+1.0), no sweep; drought months hug SPY;
  spike-chasing (fresh z>1 breakouts that immediately reverse); small-cap cost understated.
