# Pre-registration: ensemble
Cycle: 37
Date: 2026-09-12 17:57:18
Spec-SHA256: 9297d793728cdcfc57f278aebd0bec1e7d818acb56c4a42280c26cfd948267fe

## Claim
H14 frozen 50/50 weights-level blend of H6 quarterly rotation (189/21/28, vol-target12) + H11 inv-vol tilt (vol63, mom252-21, gain0.5, monthly, all-31): inter-sleeve rho<0.85 lifts combined Sharpe above PC-calibrated ~1.29 bar for DSR>=0.90 (N=215/T=1910) where parts failed DSR (0.646/0.734) and perm (0.645/0.295); excess averages ~+90pp, DD diversifies <=0.35, tmin>=0.95, turnover netting under W5 costs (Track 5 high_exposure_momentum; tail_risk_sentinel fallback watch)

## Strategy Spec
```yaml
id: ensemble_h14
name: "Ensemble H14 (frozen 50/50 weights blend: H6 quarterly rotation + H11 inv-vol tilt)"
family: ensemble
venue: alpaca
universe: "31-symbol rotation_universe panel (config/universe.json; SPY excluded, twin benchmark only), daily OHLCV 2019-2026"
pre_registration_ref: "docs/data/cycle32_prereg_ensemble.md (freeze BEFORE backtest; bytes frozen)"
gates_passed: "0/5"
verdict: "PENDING"
eval_records: "hunts/ensemble/20260912-h14-ensemble/results/eval_ensemble_h14.json"
status: "paper"
version: 1
signal:
  entry: "Sleeve A (H6 frozen): rank by 189d formation skip 21d; top 28 equal weight; QUARTERLY reselection Jan/Apr/Jul/Oct, forward-filled daily; gross scale = clip(0.12 / trailing-60d sleeve ann vol, 0.7, 1.0). Sleeve B (H11 frozen): monthly inverse-63d-vol x clip(1+0.5*z(252-21 momentum), 0.25, 2.0), all 31 held, gross 1.0; warmup (<316 bars) equal weight. Blend: w = 0.5*w_A + 0.5*w_B on aligned index; NaN-init + ffill + T+1 shift(1)"
  exit: "Sleeve exits per frozen rules (quarterly re-rank drop-out; monthly re-tilt); blend exits implicitly via weight decay"
  sizing: "Fixed 0.5/0.5 weights-level blend (equal-risk prior, both sleeves gross ~= 1.0); blend gross in [0.85, 1.0], never cash-flat; fractional shares; T+1 execution"
  caps:
    max_concurrent_positions: 31
  rebalance: "inherited: quarterly (sleeve A) + monthly (sleeve B); blend weights recomputed from frozen sleeves, no fitting"
parameters:
  sleeve_A: H6_frozen_189_21_28_quarterly_voltarget12
  sleeve_B: H11_frozen_vol63_mom252-21_gain0.5_monthly_all31
  weight_A: 0.5
  weight_B: 0.5
  blend_level: weights
  exec_delay: 1
  fam_trials_N: lineage_cross_family_via_dsr_n_trials
indicators:
  - "189d cumulative return formation with 21d skip (sleeve A)"
  - "60d trailing sleeve vol target 12% ann, quarterly past-only (sleeve A)"
  - "63d inverse-vol base x 252-21 momentum z-tilt, monthly past-only (sleeve B)"
position_sizing:
  - "Frozen 0.5/0.5 weights-level blend; no post-hoc weight tuning"
  - "Blend gross [0.85, 1.0]; floor keeps tmin high"
  - "Fractional shares via Alpaca paper API"
fee_model:
  commission: "$0 (Alpaca) + 2.5bp W5"
  slippage: "5-7bps slippage + vol_scalar scale 2 cap 2 (W5 tiered cost on blended turnover)"
  settlement: "T+1"
benchmark_result:
  benchmark: "SPY identical-window twin (~1910 bars)"
feasibility_at_100:
  - "31 positions max x ~$3 fractional; monthly+quarterly cadence; T+1"
risks:
  - "Both sleeves perm-dead beta-like (0.645/0.295); blend likely inherits perm death — EXPECTED kill path"
  - "DSR>=0.90 at N=215 needs Sharpe ~=1.29+; needs rho <= ~0.80 between sleeves"
  - "High exposure tmin>=0.70 => DD risk vs 35% cap; survivorship bias in large-cap panel (acknowledged)"
dedup:
  - "Registry 16 rows, zero ensemble rows; tail_v3 absent from checkout, not used"
  - "New combination mechanism (inter-family frozen weights blend) vs GA intra-family bagging"
  - "Sleeves reused FROZEN (no re-search): H6 cycle21 + H11 cycle27 params byte-identical"

```
