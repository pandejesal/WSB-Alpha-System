# Pre-registration: event_drift
Cycle: 185
Date: 2026-09-12 21:06:57
Spec-SHA256: d7e20dc261ee1436370b66c94298a4a8a0d8669e4cc992e594af9819fafe906b

## Claim
Post-jump drift continuation: long positive-kind |z|>=3.671 jumps for 10 master bars, K=10 equal slots, SPY-fill always-invested, T+1, per-leg W5 costs; Track 8 conjunction

## Strategy Spec
```yaml
id: event_drift_h17
name: "Post-Jump Drift H17 (continuation, N=10, K=10, SPY-fill)"
family: event_drift
venue: alpaca
universe: "LOCAL jump panel market_data_2019_2026/events/events_all.json (120 filed, 102 tradable post-filter) x market_data_2019_2026/ohlcv current vintage; master calendar SPY 1910 bars 2019-01-02..2026-08-07, identical-window twin"
pre_registration_ref: "docs/data/cycle185_prereg_event_drift.md"
gates_passed: "0/5"
verdict: "PENDING_RECORD"
eval_records: "hunts/event_drift/20260912-h17-drift/results/eval_event_drift_h17.json"
status: "paper"
version: 1
signal:
  entry: "long at T+1 (first master bar strictly after event date) when filed event kind=positive and symbol tradable in current vintage (excludes ^VIX, pre-2021 crypto dates, tail-cutoff)"
  exit: "after N=10 master bars held"
  sizing: "K=10 equal-weight slots; each active leg 1/10; idle slots SPY-fill (always-invested, tmin=1.0)"
  caps:
    max_concurrent_positions: 10
  rebalance: "daily slot evaluation, T+1 execution, no shorts (negative-kind -> SPY fill)"
parameters:
  hold_days_N: 10
  max_concurrent_K: 10
  exec_delay: 1
  direction: jump_continuation_long_positive_only
  cost_model: tiered_W5_perleg_lineage
  dsr_N: failclosed_min_lineage_215_program_383

```
