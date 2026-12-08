# Pre-registration: xasset_momentum
Cycle: 201
Date: 2026-09-13 04:48:20
Spec-SHA256: e671f64ac55e59da2a7b292004addc6e6f531fc2c209f77bbb7eb91af1e7e21d

## Claim
Cross-asset risk-parity trend (NEW family xasset_momentum): 5 ETFs [SPY,TLT,GLD,HYG,UUP] own-200d-gated, inverse-63d-vol weighted, monthly T+1, always-invested; flight-to-quality economics differ from equity-beta timing; clears Track 5

## Strategy Spec
```yaml
id: xasset_h33
name: "Cross-Asset H33 (risk-parity trend: 5-ETF own-200d gate x inverse-63d-vol, monthly, always-invested)"
family: xasset_momentum
venue: alpaca
universe: "5 cross-asset ETFs [SPY, TLT, GLD, HYG, UUP], daily OHLCV 2019-2026 (dropna-aligned, T=1910 bars)"
pre_registration_ref: "docs/data/cycle201_prereg_xasset_momentum.md (freeze before backtest; NEW family FAM_N=1; H1-H32 combos + equity formation-rank banned as signal)"
gates_passed: "0/5"
verdict: "PENDING"
eval_records: "hunts/xasset/20260912-h33-xasset/results/eval_xasset_h33.json"
status: "paper"
version: 1
signal:
  entry: "Monthly month-end: leg passes if close > trailing-200d SMA (past-only iloc[t-200:t], full window required else excluded). Passing legs weighted by inverse trailing-63d daily vol (iloc[t-63:t], full window, vol>0), normalized to sum 1. Zero passing -> equal-weight all 5. Weights ffill daily; T+1 execution; never cash (warmup SPY=1)."
  exit: "Leg exits at next monthly rebalance when it fails the 200d gate (weight redistributed to passing legs); scales exit nothing"
  sizing: "Inverse-vol normalized over passing legs (fractional shares); gross=1 every row (always-invested)"
  caps:
    max_concurrent_positions: 5
  rebalance: "monthly month-end, all inputs past-only"
parameters:
  legs: [SPY, TLT, GLD, HYG, UUP]
  trend_sma: 200
  vol_lookback: 63
  rebalance: monthly_month_end
  exec_delay: 1
  zero_pass_fallback: equal_weight_all_5
  warmup_fallback: SPY_1
  fam_trials_N: 1
indicators:
  - "Trailing-200d SMA own-trend gate per leg"
  - "Trailing-63d inverse volatility weights"
position_sizing:
  - "Inverse-vol normalized over passing legs, gross=1"
  - "Fractional shares via Alpaca paper API"
fee_model:
  commission: "$0 (Alpaca) + 2.5bp W5"

```
