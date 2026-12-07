# Pre-registration: high_exposure_momentum
Cycle: 201
Date: 2026-09-20 22:15:32
Spec-SHA256: f0389639b03344bb779dd602576dbb1d88130166eb7b4c3e9441d649205245d0

## Claim
H23 persistence (annual 12-1 top-decile + SPY-fill) PLUS portfolio-level deleverage-only vol-target 15% [0.5,1.0] trailing-63d. High-exposure momentum edge: vol-target overlay stabilizes returns across regimes without reducing gross exposure; distinct from H23 by portfolio-level vol overlay.

## Strategy Spec
```yaml
id: persist_h24
name: "Persistence H24 (12-1 annual top-decile, SPY slot-fill, deleverage-only vol-target 15% [0.5,1.0])"
family: high_exposure_momentum
venue: alpaca
universe: "31-name rotation_universe broad panel, daily OHLCV 2019-2026 (dropna-aligned, T=1910 bars)"
pre_registration_ref: "docs/data/cycle192_prereg_high_exposure_momentum.md (freeze before backtest; H23 persistence + deleverage-only trailing-63d vol-target overlay; H23 unscaled combo banned for reuse)"
gates_passed: "0/5"
verdict: "PENDING"
eval_records: "hunts/persistence/20260912-h24-persist/results/eval_persist_h24.json"
status: "paper"
version: 1
signal:
  entry: "Rank 31 names by 252d cumulative formation return with 21d skip (12-1) at each year-end (last trading day); take top decile ceil(0.1*31)=4 names; fill 5 equal-weight slots with picks first then SPY (tmin guard, always invested). Forward-fill daily holding, T+1 execution."
  exit: "Re-rank annually; exit names dropping out of top decile at year-end reselection"
  sizing: "Equal weight 1/5 per slot (4 decile picks + SPY fill as needed) times deleverage-only vol-target scale: clip(0.15 / trailing-63d unscaled-sleeve ann vol, 0.5, 1.0), past-only, T+1-aligned, warmup 1.0; fractional shares; T+1 execution"
  caps:
    max_concurrent_positions: 5
  rebalance: "annual (last trading day of year) picks, forward-filled daily; vol scale daily past-only trailing-63d"
parameters:
  lookback: 252
  skip: 21
  decile: 0.1
  top_n: 4
  slots: 5
  fill_asset: SPY
  reselection: annual_last_trading_day_of_year
  exec_delay: 1
  vol_target_ann: 0.15
  vol_lookback: 63
  scale_min: 0.5
  scale_max: 1.0
  fam_trials_N: 55
indicators:
  - "252d cumulative return formation"
  - "21d skip (reversal avoidance)"
  - "Top-decile cross-sectional rank"
  - "Trailing-63d unscaled-sleeve annualized vol (deleverage-only scale)"
position_sizing:
  - "Equal weight 1/5 across 5 slots (decile picks + SPY fill) times vol-target scale in [0.5, 1.0]"
  - "Fractional shares via Alpaca paper API"
fee_model:
  commission: "$0 (Alpaca) + 2.5bp W5"
  slippage: "5-7bps slippage + vol_scalar scale 2 cap 2 (W5 tiered cost on scaled notionals)"
  settlement: "T+1"
benchmark_result:
  benchmark: "SPY identical-window twin (1910 bars)"
feasibility_at_100:
  - "5 positions x ~$20 fractional scaled to >=50% notional; 1 rebalance/yr + daily scale drift; T+1"
risks:
  - "4-stock concentration => crash DD risk vs 35% cap; deleverage floor 0.5 still bears >=50% equity beta"
  - "Only 6 annual reselections in window; single-regime luck dominates; survivorship bias in panel"
  - "DSR at min(lineage-N, fam-N=55) is a harsh bar for a 6-bet strategy; perm improvement via smoothing NOT assumed"

```
