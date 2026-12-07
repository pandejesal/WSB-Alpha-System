# Pre-registration: barbell_mom_rsi2 (NEW spec — complementary-edges barbell)
Cycle: 194
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. The two
most informative results of the campaign: (a) W1 MOM top-10 has the economics
(1.226/+1327/WF-pass) but perm 0.115; (b) RSI2-daily proved perm CAN pass
(0.04) via loser-exposure, while economically dead. A BARBELL combines the
discriminator with the economics — different from c182's ensemble (which used
monthly-reversal, perm 0.815 hugger, not the RSI2 discriminator).
Rule (frozen): book = 0.80 x W1-MOM-monthly-top-10 + 0.20 x RSI2-daily-bottom-10.
  Legs computed exactly as c173 / c183 (same grids, same T+1, ffill), combined
  by fixed weights (no adaptive blending — frozen). Gross<=1.0, long-only.
Rationale (frozen): the 20% RSI2 leg injects loser-exposure that mistimed-self
nulls cannot mirror cheaply (c183 mechanism), while 80% MOM carries economics;
RSI2's 60% standalone DD contributes ~12% at weight — inside budget if MOM's
0.324 doesn't expand. Perm target: below 0.115 (must beat W1 to matter).
Prediction: Sharpe between 0.49 and 1.23 (likely ~1.0); DD the risk (0.32-0.45);
  perm the test (hope <0.10).

## Strategy Spec (frozen)
id: barbell_mom_rsi2
family: barbell_momentum_reversal (novel combo; components mapped separately)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: leg grids/T+1/ffill as parents; fixed 80/20. Gross<=1.0, long-only.
costs: tiered W5 on COMBINED turnover (RSI2 leg churns daily at 20% weight — costed).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin + leg diagnostics, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: RSI2 leg drags Sharpe/DD (documented 0.49/0.60 standalone);
  fixed 80/20 is a frozen guess (no optimization); small-cap cost understated.
