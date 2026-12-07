# Pre-registration: wide_intraday_mom (NEW spec — intraday return slice)
Cycle: 196
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. c195
validated the OVERNIGHT slice (0.95/+616, crashier). This tests the mirror:
INTRADAY returns (close_t/open_t-1... precisely: close_t/open_t) compounded
trailing-63d — the retail-dominated slice. Lou-Polk-Skouras tug-of-war predicts
opposite character (intraday continuation vs overnight news drift).
Rule (frozen): each month-end, IDRET = compounded trailing-63d intraday
returns (close/open per bar, past-only); LONG top-10, EW; T+1; ffill.
Gross<=1.0, long-only.
Rationale (frozen): if retail intraday trends persist differently than
institutional overnight trends, the book differs from BOTH c173 (close) and
c195 (overnight) with its own null — third slice of the same price action,
completing the decomposition (close = overnight x intraday, approx).
Prediction: genuinely open; intraday likely noisier (lower Sharpe) but
possibly calmer in crashes (day-session mean-reversion cushions gaps).

## Strategy Spec (frozen)
id: wide_intraday_mom
family: intraday_momentum (novel slice)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: open-price staleness for small-caps (first-print noise);
  intraday slice may be pure noise (test decides); small-cap cost understated.
