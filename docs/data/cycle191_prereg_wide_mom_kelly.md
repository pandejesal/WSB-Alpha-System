# Pre-registration: wide_mom_kelly (NEW spec — dynamic sizing overlay)
Cycle: 191
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. Last
untested box on the winning base (W1 raw top-10, perm 0.115): DYNAMIC SIZING.
Honesty upfront: expectation LOW — c32's vol-target overlay on sentiment fixed
DD without moving perm (0.44->0.415), and sizing changes arithmetic, not null
structure. Run because the box is unopened on THIS base, not because theory favors it.
Rule (frozen, half-Kelly on trailing book):
  each day t (past-only): mu, sig2 = mean/var of UNSCALED W1-book daily returns
  over trailing 63 trading days (min 20 obs); f_raw = 0.5 * mu/sig2 (half-Kelly);
  scale_t = clip(f_raw, 0.25, 1.0); final_w = w_W1_shifted * scale_shifted(+1, no lookahead).
  Floor 0.25 preserves exposure (no timing-to-cash collapse); cap 1.0 never levered.
Rationale (frozen, weak): Kelly de-risks after volatility clusters (which precede
DD) and sizes up in calm compounding regimes; if DD falls enough with Sharpe
intact, G2 margin widens — but perm moves only if nulls suffer the scaling
differentially (they get identical per-null rescale treatment; likely static).
Prediction: DD down vs 0.324, Sharpe roughly flat, perm ~= 0.1 (static).

## Strategy Spec (frozen)
id: wide_mom_kelly
family: wide_momentum_kelly (sizing variant; signal identical to c173)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
signal: c173 MOM12-1 top-10 EW monthly (unchanged).
execution: signal shift+1, scale shift+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on FINAL turnover (daily scale changes costed).
stats battery: standard + perm K=200 seed 7 with PER-NULL rescale (same honesty as c32).
L056 checklist: print tmin + scale stats, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: Kelly on noisy 63d estimates whipsaws scale (adds turnover);
  floor/cap chosen, not optimized (frozen); small-cap cost understated.
