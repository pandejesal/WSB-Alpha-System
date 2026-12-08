# Pre-registration: wide_clv_accum (NEW spec — accumulation micro-content)
Cycle: 207
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. All
tested signals rank on returns, vol, volume, sentiment, filings, or regimes.
Nobody ranks on WITHIN-BAR price location: CLV = (close-low)/(high-low)
measures where the close sits in the day's range — persistent high CLV =
accumulation (buyers lift closes), persistent low CLV = distribution. Virgin
micro-content from already-owned H/L/C columns.
Rule (frozen): each month-end, CLV63 = mean trailing-63d daily CLV per name
(past-only; flat days high==low contribute 0.5, disclosed); LONG top-10 by
CLV63, equal 1/10; T+1; ffill. Gross<=1.0, long-only.
Rationale (frozen): accumulation persistence (Chaikin-family logic) differs
from return momentum (a slow grinder can rank low on MOM but high on CLV);
distribution-phase names populate nulls at wrong times with real downside.
Prediction: genuinely open; likely lower Sharpe than MOM (softer signal),
possibly calmer DD (accumulated names cushioned?); perm unknown.

## Strategy Spec (frozen)
id: wide_clv_accum
family: accumulation_clv (novel micro-content)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: CLV noisy on small-caps (wide spreads distort high/low);
  accumulation without trend may mark dead money; small-cap cost understated.
