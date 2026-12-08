# Pre-registration: halfbase_mom50 (NEW spec — structural allocation + tilt)
Cycle: 210
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued + L085
prescription ("defense must be structural (allocation), not rotational").
50% fixed SPY base (never trades) + 50% W1-MOM-top-10 monthly rotation.
Rule (frozen): book = 0.50 SPY buy-hold + 0.50 x (MOM12-1 top-10 EW monthly,
T+1 ffill, same 106 panel). Fixed 50/50 (no adaptive weighting — frozen).
Gross = 1.0 always, long-only.
Rationale (frozen): base ballasts crashes structurally (DD relief without
timing decisions); rotating half provides excess + null dispersion (active
share 50% — above hugger territory, below full-concentration crash risk).
Nulls (shifted combined books) mismatch the rotating half's timing while the
base washes (identical in nulls) — perm tests the tilt, honestly.
Prediction: DD ~0.22-0.28 (below both SPY-alone-COVID and W1); Sharpe between
SPY (~0.7?) and W1 (1.23); excess ~half of W1's; perm unknown (the test).

## Strategy Spec (frozen)
id: halfbase_mom50
family: structural_blend (novel; first allocation+tilt structure)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin (SPY is also the base asset).
execution: base constant; tilt monthly/T+1/ffill. Gross<=1.0, long-only.
costs: tiered W5 on COMBINED turnover (base contributes ~0; identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: base dilutes excess in bulls (half the book hugs); crash
correlation still hits both halves (2020-03); small-cap cost understated on tilt.
