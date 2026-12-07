# Pre-registration: ensemble
Cycle: 190
Date: 2026-09-12 23:46:50
Spec-SHA256: 8440879babee6a33021d6cd88e88fadebcdfb19efb912b084e0449f0e6cc9f34

## Claim
H22 returns-level blend of H20 frozen slow drift (z>=+2.5 positive-only, N=21, K=20, T+1, SPY-fill; recorded cycle188: sharpe 1.1432/dd 0.3247/excess +156.38/perm 0.025) + H11 frozen inv-vol tilt (vol63, mom252-21, gain0.5, monthly, all-31; recorded cycle27: sharpe 1.2455/dd 0.3098/excess +153.71) at risk-parity weights 0.4649/0.5351 (inverse trailing-63d vol, frozen pre-backtest): inter-sleeve rho<0.50 lifts combined Sharpe above PC-calibrated ~1.29 bar for DSR>=0.90 (N>=215/T=1910) where H14 (rho 0.96) and H15 (rho 0.66) died; Track 5 high_exposure_momentum conjunction (sharpe>=0.75 dd<=0.35 oos>=0.50 excess>=0.05pp dsr>=0.90 tmin>=0.70 trips>=6 perm/boot<=0.05); kill on sleeve mismatch or rho>=0.50

## Strategy Spec
```yaml
id: ensemble_h22
name: "Drift-Tilt Blend H22 (H20 slow drift + H11 inv-vol tilt, risk-parity returns blend)"
family: ensemble
venue: alpaca
universe: "34-symbol local panel x SPY 1910-bar master (sleeve D) + 31-symbol rotation_universe panel (sleeve T); daily OHLCV 2019-2026, identical-window intersection n=1910"
pre_registration_ref: "docs/data/cycle190_prereg_ensemble.md"
gates_passed: "0/5"
verdict: "HONEST_ABANDON"
eval_records: "hunts/ensemble/20260912-h22-blend/results/probe_h22.json"
status: "paper"
version: 1
signal:
  entry: "returns-level blend net = 0.4649*sleeveD_net + 0.5351*sleeveT_net (risk-parity from trailing-63d vol, frozen pre-backtest; NEVER EXECUTED — corr kill-gate fired first)"
  exit: "N/A (continuous sleeves)"
  sizing: "sleeve D K=20 SPY-filled episodic; sleeve T gross ~1.0 panel tilt; weights frozen"
  caps:
    max_concurrent_positions: 51
  rebalance: "sleeve D event-driven / sleeve T monthly / blend static"
parameters:
  sleeve_D: H20_frozen_z2.5-positive-only_N21_K20_T1_SPYfill_W5
  sleeve_T: H11_frozen_vol63_mom252-21_gain0.5_monthly_all31
  weight_D: 0.4649
  weight_T: 0.5351
  weight_rule: risk_parity_inverse_trailing63d_vol_frozen_pre_backtest
  blend_level: returns
  exec_delay: 1
  corr_proceed_max: 0.5
  inter_sleeve_rho_measured: 0.9278
  inter_sleeve_rho_covid: 0.9867
  inter_sleeve_rho_bear2022: 0.9628
  probe_decision: ABANDON

```
