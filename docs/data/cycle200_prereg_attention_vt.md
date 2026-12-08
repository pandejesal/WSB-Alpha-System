# Pre-registration: attention_voltarget (NEW spec — DD control on perm-passer)
Cycle: 200
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. c199
attention is the ONLY family with perm PASS (0.035) + real economics (0.975/
+512) — killed solely by DD (0.42) + WF. This applies trailing vol-target
overlay (c32 machinery) to fix DD while perm starts passing (sizing need only
PRESERVE perm ≤0.05, not move it — vol-target chosen over Kelly because c32
moved perm negligibly (0.44->0.415) while Kelly moved it badly (0.115->0.275)).
Rule (frozen): c199 signal IDENTICAL (monthly top-10 volume-ratio, T+1 ffill);
overlay: scale_t = 0.20/(rv20*sqrt(252)) of UNSCALED attention book, past-only,
shift+1, clip [0.25,1.0], never lever. Perm with per-null rescale (c32 honesty).
Rationale (frozen): DD scales ~linearly with gross; a ~20-25% average scale-down
should cut 0.42 toward ~0.32 while Sharpe (0.975) and OOS (1.16) keep margin;
perm hopefully stable near 0.03-0.05. WF must be re-earned (scaling changes
window Sharpes).
Prediction: DD ~0.30-0.35 (borderline!), Sharpe ~0.85-0.95, perm 0.02-0.08
(genuinely uncertain — the test).

## Strategy Spec (frozen)
id: attention_voltarget
family: volume_attention_voltarget (overlay variant; signal identical to c199)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: signal shift+1, scale shift+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on FINAL turnover (daily scale changes costed).
stats battery: standard + perm K=200 seed 7 with per-null rescale.
L056 checklist: print tmin + scale stats, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: scaling adds turnover (371-trip analog); 20% target frozen guess
  (may under/over-shoot DD); floor 0.25 keeps crash exposure; small-cap costs.
