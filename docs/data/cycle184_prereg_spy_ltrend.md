# Pre-registration: spy_ltrend
Cycle: 184
Date: 2026-09-12 20:24:57
Spec-SHA256: 59fdb17a43c079f437ec4bfa19fdbf716397adc6af1b4eaf240bcfe9e9b18518

## Claim
SPY close > trailing-298d SMA (past-only shift-1), T+1, W5 costs, 1910-bar window, clears GATESPEC38 Track 5 high_exposure_momentum (sharpe>=0.75 dd<=0.35 oos>=0.50 excess>=+0.05pp dsr>=0.90 tmin>=0.70 trips>=6 perm/boot<=0.05); Track 4 watch only

## Strategy Spec
```yaml
id: spy_ltrend_h16
name: "SPY Long-Trend H16 (window 298, ledger-top reconstruction)"
family: spy_ltrend
venue: alpaca
universe: "SPY single-name daily OHLCV 2019-01-02..2026-08-07 (market_data_2019_2026/ohlcv/SPY.csv, 1910 bars, identical-window twin)"
pre_registration_ref: "docs/data/cycle184_prereg_spy_ltrend.md"
gates_passed: "0/5"
verdict: "PENDING_RECORD"
eval_records: "hunts/spy_ltrend/20260912-h16-ltrend/results/eval_spy_ltrend_h16.json"
status: "paper"
version: 1
signal:
  entry: "long SPY at t+1 when close_t > SMA_298(close)_t-1 (SMA shifted 1 bar, past-only); warmup first 298 bars flat"
  exit: "flat at t+1 when close_t <= SMA_298(close)_t-1"
  sizing: "binary 1.0 long / 0.0 flat, no leverage, no shorts"
  caps:
    max_concurrent_positions: 1
  rebalance: "daily signal evaluation, T+1 execution"
parameters:
  window: 298
  exec_delay: 1
  warmup_bars: 298
  cost_model: tiered_W5_equities_lineage
  dsr_N: honest_selection_383_and_lineage

```
