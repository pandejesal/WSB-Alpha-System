# Pre-registration: ensemble
Cycle: 183
Date: 2026-09-12 19:47:22
Spec-SHA256: 132b1b3b85240864a45c11f82f795c08d1074e36305bca4c7ff643350662a73c

## Claim
H15 returns-level blend of H11 frozen momentum tilt (vol63, mom252-21, gain0.5, monthly, all-31) + tail_v3 frozen defensive timing (VIX60<=30, ATR3.0x, volcap0.25, SPY daily) at risk-parity weights 0.4505/0.5495 (inverse trailing-63d vol, frozen pre-backtest): inter-sleeve rho<0.50 lifts combined Sharpe above PC-calibrated ~1.29 bar for DSR>=0.90 (N>=215/T=1910) where H14 correlated blend failed (sharpe 1.214, rho 0.9609); Track 5 high_exposure_momentum conjunction (sharpe>=0.75 dd<=0.35 oos>=0.50 excess>=0.05pp dsr>=0.90 tmin>=0.70 trips>=6 perm/boot<=0.05); kill on sleeve-B perm>0.05 or rho>=0.50

## Strategy Spec
```yaml
id: ensemble_h15
name: "Uncorrelated Ensemble H15 (H11 momentum + tail_v3 defensive, risk-parity returns blend)"
family: ensemble
venue: alpaca
universe: "31-symbol rotation_universe panel (sleeve A) + SPY single-name (sleeve B); daily OHLCV 2019-2026, identical-window intersection"
pre_registration_ref: "docs/data/cycle38_prereg_ensemble.md"
gates_passed: "0/5"
verdict: "HONEST_ABANDON"
eval_records: "hunts/ensemble/20260912-h15-ensemble/results/probe_h15.json"
status: "paper"
version: 1
signal:
  entry: "returns-level blend net = 0.4505*sleeveA_net + 0.5495*sleeveB_net (risk-parity from trailing-63d vol, frozen pre-backtest)"
  exit: "N/A (continuous sleeves)"
  sizing: "sleeve A gross ~1.0 panel tilt; sleeve B 0/1 SPY timing; weights frozen"
  caps:
    max_concurrent_positions: 32
  rebalance: "sleeve A monthly / sleeve B daily / blend static"
parameters:
  sleeve_A: H11_frozen_vol63_mom252-21_gain0.5_monthly_all31
  sleeve_B: tail_v3_frozen_VIX60_30_ATR3.0_volcap0.25_SPY_daily
  weight_A: 0.4505
  weight_B: 0.5495
  weight_rule: risk_parity_inverse_trailing63d_vol_frozen_pre_backtest
  blend_level: returns
  exec_delay: 1
  corr_proceed_max: 0.5
  inter_sleeve_rho_measured: 0.6636
  probe_decision: ABANDON

```
