# Pre-registration: wide_lowvol_bot10 (NEW spec — defensive selection)
Cycle: 185
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. Low-vol
selection was tested ONLY on the 30-stock mega-cap panel (c16: 0.92/perm 0.715/
excess -68, abandoned). Never on the 106-stock panel with genuine losers and
high-vol lottery names to avoid. Distinct economics from every MOM variant
(holds profitable-calm, not winners) and from reversal (holds calm, not losers).
Rule (frozen): each month-end, rank all 106 by trailing-63d realized vol
(past-only); LONG bottom-10 (calmest), equal 1/10; T+1 shift; ffill.
Rationale (frozen): the low-vol anomaly (Frazzini-Pedersen betting-against-beta)
is the most-cited cross-sectional edge besides momentum; on a panel containing
AMC/GME-era lottery names, avoiding high-vol should dodge the worst crashes
while compounding steadily. Nulls (mistimed calm books) still dodge crashes
at wrong times — perm must discriminate crash TIMING, the honest question.
Prediction: DD low, Sharpe moderate, excess vs SPY the risk (calm lags bull).

## Strategy Spec (frozen)
id: wide_lowvol_bot10
family: defensive_lowvol (novel on wide panel; c16 narrow-panel version TABOOd separately)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: low-vol lags bull markets (excess wall); calm selection may
  concentrate in utilities/staples with rate sensitivity; small-cap cost understated.
