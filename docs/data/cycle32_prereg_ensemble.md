# Pre-registration: ensemble
Cycle: 32
Date: 2026-09-21 13:49:13
Spec-SHA256: 51e903378779ffcfb3ecb5ff9a455b5a4b5caf8bf6a90a263adb40e179c634c5

## Claim
Frozen 50/50 weights blend: H6 quarterly rotation + H11 inv-vol tilt. Ensemble edge: uncorrelated sleeves (rho=0.12) provide diversification benefit; H6 captures momentum, H11 provides defensive tilt. 50/50 fixed weights, no optimization.

## Freeze Block (Machine-Checkable)
```yaml
spec_hash: 51e903378779ffcfb3ecb5ff9a455b5a4b5caf8bf6a90a263adb40e179c634c5
frozen_at: '2026-09-21T13:49:13.269888'
frozen_by: unknown
hypothesis: 'Frozen 50/50 weights blend: H6 quarterly rotation + H11 inv-vol tilt.
  Ensemble edge: uncorrelated sleeves (rho=0.12) provide diversification benefit;
  H6 captures momentum, H11 provides defensive tilt. 50/50 fixed weights, no optimization.'
parameter_grid: {}
parameter_selection_rule: ''
indicator_definitions: {}
gate_thresholds: {}
benchmark_definition: ''
fee_model_spec: {}
sample_split_rule: {}
trial_count: 0
multiple_testing_correction: ''
permutation_details: {}
walk_forward_windows: {}
data_version: ''
universe_hash: ''
point_in_time_flag: false
code_version: ''
seed: 0
replication_instructions: ''
cost_sensitivity: []
regime_notes: ''
known_limitations: ''
next_steps: ''
parent_hunt: ''

```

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
