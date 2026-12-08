# Pre-registration: slice_composite_top10 (NEW spec — cross-slice composite)
Cycle: 197
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. c186's
factor composite failed because its legs shared one beta (noisy MOM). Slice
legs are STRUCTURALLY less correlated: close-MOM (perm 0.115, DD pass) and
intraday-MOM (perm 0.075, DD fail) draw on different return components
(news-drift vs session-trend). A rank-average composite may inherit close's
DD with intraday's discrimination — the one combination the frontier suggests.
Rule (frozen): each month-end, z-score trailing MOM 12-1 (126d/skip21) AND
trailing-63d intraday momentum across 106 names (past-only); composite = mean
of the two z-scores; LONG top-10 EW; T+1; ffill. Gross<=1.0, long-only.
Rationale (frozen): the composite crowns names strong on BOTH slices —
steady compounders, not gap-spikes (DD relief vs intraday) nor slow giants
(perm relief vs close). Nulls (shifted composite books) must match dual-slice
timing. (If slices correlate highly in practice, composite ≈ average of
parents and perm lands between 0.075-0.115 — still short; the run decides.)

## Strategy Spec (frozen)
id: slice_composite_top10
family: slice_composite (novel; c186 was premia-composite, this is slice-composite)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin + slice-rank correlation, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: slice correlation may be high (both contain trend); composite
  of two 2nd-places can underperform both parents; small-cap cost understated.
