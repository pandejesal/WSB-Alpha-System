# Pre-registration: sector_mom_top2_ext16 (NEW EVIDENCE — best family, longer window)
Cycle: 214
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. c213
sector rotation is the standing best (sole-fail perm 0.09, best MOM numbers).
c205 proved extra bear evidence improves perm (0.115->0.10) via crash-timing
dispersion. The 2016+ window adds energy-crash 2015-16 tail + 2018Q4 (sharp
sector rotation) — exactly the sector-crash timing nulls must mistime.
Rule (frozen, identical to c213 except window+universe): top-2 sectors by mean
MOM12-1 (126d/skip21), hold ALL constituents EW, T+1, ffill; sector map =
c213 hand map intersected with extended-window names (first bar <= 2016-03-01,
>=2400 bars; late-starters drop by rule, disclosed count); 2016-01-04..2026-08-07.
Rationale (frozen): sector crashes (energy 2015-16/2020, tech 2018Q4/2022)
are the null-killers; more of them → fewer matching nulls. Economics held on
extended for W1; sector economics should likewise persist.
Prediction: perm hopefully <0.09 toward 0.05 (the gap is ~8 nulls); DD the
risk (extra bears); Sharpe/OOS intact.

## Strategy Spec (frozen)
id: sector_mom_top2_ext16
family: sector_rotation_extended
universe: extended-window sector-mapped names, 2016+ window, SPY twin same window.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard with n=actual + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin + bars + names + sector coverage, abort if tmin<0.5.
L084 checklist: print bars + start date (extended files!); assert bars>2400.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: extra bears expand DD (c205 precedent: +6pp on MOM); late-starter
  sectors thin early (STAP/ENER lose members pre-2017? disclosed counts); small-cap costs.
