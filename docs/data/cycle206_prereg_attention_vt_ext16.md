# Pre-registration: attention_vt_ext16 (NEW EVIDENCE — closest strategy, longer window)
Cycle: 206
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. c200
(attention-VT) is the closest result ever (all 5 gates pass, sole-fail WF
1.98). c205 proved the extended window binds DD harder (+6pp on MOM). The
combined question: does attention-VT survive 2016+ with DD intact, and does
extra bear evidence FIX its WF consistency (more crash quarters to learn
from... no — WF just measures; more windows, same fragility unless the
mechanism generalizes)?
Rule (frozen, identical to c200 except universe+window): monthly top-10
20d/63d volume-ratio + 20% vol-target overlay (clip [0.25,1.0], per-null
rescale), T+1 ffill W5, on the 100-name extended universe (rule: universe.json
tickers with first bar <= 2016-03-01 and >=2400 bars, QQQ excluded),
2016-01-04..2026-08-07.
Rationale (frozen): c200's DD margin (0.267 vs 0.35 = 8.3pp) may absorb the
extra bears; its WF fragility (8/30 negative quarters) gets MORE windows to
prove or bury it. If WF passes on the longer window with DD intact, ACCEPT
path opens (independent re-run required next). Highest-EV single run available.
Prediction: DD ~0.30-0.38 (borderline!), perm hopefully ≤0.05, WF genuinely open.

## Strategy Spec (frozen)
id: attention_vt_ext16
family: volume_attention_voltarget_extended
universe: 100 extended names (same rule as c205), SPY twin same window.
execution: monthly signal/T+1/scale+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on FINAL turnover (identical machinery).
stats battery: standard with n=actual + perm K=200 seed 7 with per-null rescale.
L056 checklist: print tmin + scale + bars, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: extra bears likely expand DD past the 8pp margin; WF may
  worsen with more windows; small-cap costs.
