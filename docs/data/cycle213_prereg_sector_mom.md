# Pre-registration: sector_mom_top2 (NEW spec — sector rotation)
Cycle: 213
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. c189
tested sector-NEUTRAL (isolate stock picking; failed: neutral books crash
together). This tests the OPPOSITE: sector ROTATION (top-2 sectors by MOM,
hold ALL constituents) — the sector TREND is the edge, concentration its price.
Rule (frozen): each month-end, sector MOM = mean MOM12-1 (126d/skip21) across
member names (past-only); rank the 7 hand-map sectors (frozen c189 map
intersected to panel: TECH/CONSD/STAP/HEALTH/FIN/INDUS/ENER); hold ALL names
of the top-2 sectors, EW; T+1; ffill. Gross<=1.0, long-only.
Rationale (frozen): sector trends (energy 2022, tech 2023-24) persist for
quarters; holding whole winning sectors captures them without single-name
timing; mistimed-self nulls rotate sectors at wrong times (energy winter,
tech crash) with real dispersion — crash-concentrated nulls bleed.
Prediction: concentrated books (15-30 names), DD the risk (sector crash =
book crash); perm should discriminate via sector-crash timing.

## Strategy Spec (frozen)
id: sector_mom_top2
family: sector_rotation (novel; neutral version TABOOd separately)
universe: same mapped 105-stock/7-sector set as c189, 1910 bars, SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin + avg names + sector picks, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: sector concentration (a 2020-energy-style pick = book DD);
  7-sector menu is coarse (hand map); small-cap cost understated.
