# Pre-registration: regime_cond_momlv (NEW FAMILY — macro-regime conditional)
Cycle: 193
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. Last
virgin local dataset: data/cache/fred_historical_regimes.json (daily
RISK_ON/RISK_OFF/NEUTRAL/STAGFLATION back to 2003; in-window: ON 1221 / OFF
521 / NEU 136 / STAG 23 bars, 39 OFF episodes, longest ~20 months). Real
variation — testable, not vacuous.
Rule (frozen, fully invested both legs — no timing-to-cash, no SPY-hugger core):
  each month-end m, read regime label at m-21 trading days (frozen 21d lag
  mimicking macro release delay; FRED vintages revise — lookahead-safe by
  construction, disclosed):
  - RISK_ON -> MOM top-10 (c173 signal: 126d/skip21 mean).
  - RISK_OFF -> LOWVOL bottom-10 (c185 signal: 63d vol).
  - NEUTRAL/STAGFLATION -> SPY 1.0 (rare: ~8% of bars; disclosed).
  T+1 shift, ffill. Gross<=1.0, long-only.
Rationale (frozen): crashes concentrate in RISK_OFF (2020-03, 2022); lowvol
there + momentum in expansions = conditional edge with full exposure both
ways (excess wall avoided by construction). Nulls (shifted conditional books)
rotate regimes at wrong times across 39 episodes — genuinely discriminating
if regime timing carries edge.
Prediction: DD below both parents in crashes; Sharpe between them; perm the
honest question (target <0.115 to beat standing best).

## Strategy Spec (frozen)
id: regime_cond_momlv
family: regime_conditional (novel)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin (+rare fallback).
execution: monthly regime+signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery; regime switches turn the book, costed).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin + regime-month counts, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: regime labels may embed vintage lookahead DESPITE 21d lag
  (file provenance unverified — disclosed, not hand-waved); 21d lag is a
  frozen guess at release delay; NEUTRAL/STAGFLATION->SPY is a hugger stub;
  small-cap cost understated.
