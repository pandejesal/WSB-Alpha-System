# Pre-registration: ensemble
Cycle: 200
Date: 2026-09-13 04:28:39
Spec-SHA256: e284e4011415c1aafd98758ea6035b7807987928de832622eb21c0eb7c0cbe7f

## Claim
H32 returns-level blend of H16 frozen spy_ltrend w298 (recorded cycle184: sharpe 1.073/dd 0.187/excess -96.62pp/tmin 0.6906/trips 10/perm 0.055) + H30 frozen conviction rotation (recorded cycle198: sharpe 1.593/dd 0.208/excess +234.37pp/tmin 0.9995/trips 12/perm 0.075) at risk-parity weights 0.5959/0.4041 (inverse trailing-63d vol, frozen pre-backtest): probe re-verified BOTH sleeves exact then measured inter-sleeve rho 0.6646 >= 0.50 kill bar (covid 0.0504/bear2022 0.4144) so NO blend backtest was run — HONEST_ABANDON with probe evidence; Track 5 high_exposure_momentum conjunction (sharpe>=0.75 dd<=0.35 oos>=0.50 excess>=0.05pp dsr>=0.90 tmin>=0.70 trips>=6 perm/boot<=0.05); distinct from banned H14/H15/H22 blends

## Strategy Spec
```yaml
id: ensemble_h32
name: "Ltrend-Drift Blend H32 (H16 spy_ltrend w298 + H30 conviction rotation, risk-parity returns blend)"
family: ensemble
venue: alpaca
universe: "SPY single-name 1910-bar master (sleeve L) + 31-symbol rotation_universe panel + SPY + 5-name duration/metals sleeve (sleeve R); daily OHLCV 2019-2026, identical-window intersection n=1910"
pre_registration_ref: "docs/data/cycle200_prereg_ensemble.md"
gates_passed: "0/5"
verdict: "PENDING_RECORD"
eval_records: "hunts/ensemble/20260912-h32-blend/results/probe_h32.json"
status: "paper"
version: 1
signal:
  entry: "returns-level blend net = 0.5959*sleeveL_net + 0.4041*sleeveR_net (risk-parity from trailing-63d vol, frozen pre-backtest; NEVER EXECUTED — corr kill-gate fired first)"
  exit: "N/A (continuous sleeves)"
  sizing: "sleeve L single-name trend level; sleeve R always-invested rotation; weights frozen"
  caps:
    max_concurrent_positions: 36
  rebalance: "sleeve L signal-driven / sleeve R annual+monthly+trigger / blend static"
parameters:
  sleeve_L: H16_frozen_spy_ltrend_w298_T1_W5
  sleeve_R: H30_frozen_conviction_rotation_deep-0.15_disp-gated
  weight_L: 0.5959
  weight_R: 0.4041
  weight_rule: risk_parity_inverse_trailing63d_vol_frozen_pre_backtest
  blend_level: returns
  exec_delay: 1
  corr_proceed_max: 0.5
  inter_sleeve_rho_measured: 0.6646
  inter_sleeve_rho_covid: 0.0504
  inter_sleeve_rho_bear2022: 0.4144
  probe_decision: ABANDON

```
