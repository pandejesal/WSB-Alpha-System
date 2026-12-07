# Pre-registration: ens3_mom_rev_lv (NEW FAMILY — ensemble voting)
Cycle: 182
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation L057/L059: last preregistered idea. All
single-signal wide-MOM variants mapped (raw best at perm 0.115). An ENSEMBLE
is a different family (new return-generating structure), not a tweak: three
sleeves with distinct economics whose errors partially cancel.
Sleeves (frozen, 1/3 book each):
  S1 MOM-TREND: MOM 12-1 (126d mean skip 21d) top-5, EW (concentration
    accepted inside sleeve; ensemble diversifies across sleeves).
  S2 REVERSAL: prior-21d total return BOTTOM-5 (Jegadeesh-1990 short-term
    reversal), EW. Genuinely new signal content (never tested). Buys recent
    losers incl. crash names — high active share, real null dispersion.
  S3 LOWVOL: trailing-20d vol BOTTOM-5, EW (defensive ballast; standalone
    failed c16 but never as ensemble ballast).
Rationale (frozen): MOM bleeds in reversals while REVERSAL pays there (and
vice versa in trends); LOWVOL dampens both tails. The COMBINED book should
show smoother compounding (Sharpe/DD) while each sleeve's distinct timing
keeps mistimed-self nulls (which scramble all three legs at once) dispersed.
(If sleeves correlate in crashes — 2020-03 correlation-1 — the hedge fails
and DD stays; the run decides.)

## Strategy Spec (frozen)
id: ens3_mom_rev_lv
family: ensemble_3sleeve (novel)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
rebalance: month-end grid, all sleeves recomputed past-only; T+1 shift;
  ffill. Sleeve weights fixed 1/3 each (no adaptive weighting — frozen).
execution: gross<=1.0 (3 x 1/3), long-only, no short legs anywhere.
costs: tiered W5 on COMBINED book turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable; nulls
  scramble the 3-sleeve book jointly).
L056 checklist: print tmin + per-sleeve day counts, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: reversal sleeve catches falling knives (single-name -50%
  months at 1/15 book weight = 3.3% event risk per name); sleeves may
  correlate exactly when needed (crash correlation-1); turnover ≈ sum of
  three sleeves (reversal leg turns fast); small-cap cost understated.
