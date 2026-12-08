# Pre-registration: wide_factor_top10 (NEW spec — multi-factor content)
Cycle: 186
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. Every
wide test so far is single-signal (MOM variants, reversal x2, low-vol) or an
ensemble of them. A FACTOR COMPOSITE (2/3 non-momentum content) is untested
on the wide panel — the 30-stock version died on stale-code drama (c30), never
on honest wide-panel economics.
Signal (frozen, Gupta-Kelly spirit, price-only proxies, all past-only):
  MOM = mean daily return trailing 126d skipping 21d (trend leg, 1/3).
  VAL = 1/(last close / trailing-200d SMA) cross-sectional rank (inverse-P/E
    proxy: cheap vs own trend; 1/3). SMA needs 200d warmup — disclosed.
  QUA = -trailing-20d realized vol rank (stability proxy, NOT a filter: every
    name ranked, none excluded — L052-compliant; 1/3).
  composite = mean of the 3 z-scores; LONG top-10 EW, monthly, T+1, ffill.
Rationale (frozen): value + quality legs draw from different premia than
momentum with different crash timing (value bled 2020, quality held 2022);
the composite book should diversify across premia while each leg's distinct
timing keeps mistimed nulls dispersed. (If legs correlate — all-equity beta
dominates — the composite ≈ MOM with extra steps and perm won't move.)

## Strategy Spec (frozen)
id: wide_factor_top10
family: wide_factor (novel on wide panel)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: VAL/QUA are crude price proxies (no fundamentals — disclosed,
  same caveat as c15); legs may all load equity beta (composite ≈ MOM);
  200d SMA warmup shortens effective history; small-cap cost understated.
