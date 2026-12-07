# Pre-registration: high_exposure_momentum
Cycle: 205
Date: 2026-09-21 00:12:52
Spec-SHA256: 30dff3a9faa4e1521c9bb1f247b03dcdcfe7c9e230283065dbff4b433d2ef2d1

## Claim
Rank by 252d formation skip 21d (12-1 Jegadeesh-Titman); top 8 by cumulative return where 20d vol >1.2x median_60; equal weight; monthly rebalance last trading day, forward-filled daily holding. High-exposure momentum edge: slow diversified momentum with vol confirmation captures persistent momentum premium; distinct from H4/H6 by 10-symbol mega-cap panel + vol filter.

## Strategy Spec
```yaml
id: high_exposure_momentum_h2
name: "High-Exposure Momentum H2 (252/21/8 slow diversified)"
family: high_exposure_momentum
venue: alpaca
universe: "10-symbol mega-cap panel (SPY/QQQ/AAPL/MSFT/NVDA/AMD/META/GOOGL/AMZN/TSLA, daily OHLCV 2019-2026)"
pre_registration_ref: "docs/data/ (preregister freeze BEFORE backtest; ref filled by freeze output)"
gates_passed: "0/5"
verdict: "PENDING"
eval_records: "hunts/high_exposure_momentum/20260911-h2-momentum/results/eval_high_exposure_momentum_h2.json"
status: "paper"
version: 1
signal:
  entry: "Rank by 252d formation skip 21d (12-1 Jegadeesh-Titman); top 8 by cumulative return where 20d vol >1.2x median_60; equal weight; monthly rebalance last trading day, forward-filled daily holding"
  exit: "Re-rank monthly; exit when symbol drops out of top 8 or vol confirmation fails; cash if zero names pass filter"
  sizing: "Equal weight 1/N_active (max 8); fractional shares; T+1 execution"
  caps:
    max_concurrent_positions: 8
  rebalance: "monthly, forward-filled daily"
parameters:
  lookback: 252
  skip: 21
  top_n: 8
  vol_confirm: 1.2
  exec_delay: 1
  drift_rebal: 0.05
  fam_trials_N: 53
indicators:
  - "252d cumulative return formation"
  - "21d skip (reversal avoidance)"
  - "20d rolling std vs 60d median vol_scalar (W5 tiered cost vol_scalar)"
position_sizing:
  - "Equal weight up to 8 concurrent positions"
  - "Fractional shares via Alpaca paper API"
fee_model:
  commission: "$0 (Alpaca) + 2.5bp W5"
  slippage: "5-7bps slippage + vol_scalar scale 2 cap 2 (W5 tiered cost)"
  settlement: "T+1"
benchmark_result:
  benchmark: "SPY identical-window twin (1910 bars)"
feasibility_at_100:
  - "8 positions x ~$12 fractional; ~2 rebalances/mo; T+1"
risks:
  - "High exposure tmin>=0.70 => DD risk vs 35% cap; priors failed DD 0.456-0.514"
  - "Momentum crash / crowding reversal; survivorship bias in mega-cap panel"

```
