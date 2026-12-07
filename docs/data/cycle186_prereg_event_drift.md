# Pre-registration: event_drift
Cycle: 186
Date: 2026-09-12 22:05:34
Spec-SHA256: f10a75017fe40cad4284ed3e9138d4b9a3012eb1fa5ac7487dd5155b479586bd

## Claim
Post-jump drift continuation at looser threshold: long recomputed z>=+2.5 positive jumps for 10 master bars, K=20 equal slots with earliest-first cap, SPY-fill always-invested, T+1, per-leg W5 costs; Track 8 conjunction

## Strategy Spec
```yaml
id: event_drift_h18
name: "Post-Jump Drift H18 (continuation, z>=2.5, N=10, K=20, SPY-fill)"
family: event_drift
venue: alpaca
universe: "LOCAL 34-symbol instruments panel market_data_2019_2026/ohlcv current vintage, jumps recomputed z>=+2.5 positive-only on lineage master-aligned closes (448 usable post-filter); master calendar SPY 1910 bars 2019-01-02..2026-08-07, identical-window twin"
pre_registration_ref: "docs/data/cycle186_prereg_event_drift.md"
gates_passed: "0/5"
verdict: "PENDING_RECORD"
eval_records: "hunts/event_drift/20260912-h18-drift/results/eval_event_drift_h18.json"
status: "paper"
version: 1
signal:
  entry: "long at T+1 (first master bar strictly after event date) when recomputed z>=+2.5 positive jump and symbol tradable via lineage load_csv (excludes W13-filtered incl ^VIX, tail-cutoff)"
  exit: "after N=10 master bars held"
  sizing: "K=20 equal-weight slots; each active leg 1/20; idle slots SPY-fill (always-invested, tmin=1.0); K-cap earliest-entry-first, overflow SPY-filled"
  caps:
    max_concurrent_positions: 20
  rebalance: "daily slot evaluation, T+1 execution, no shorts (non-positive -> SPY fill)"
parameters:
  hold_days_N: 10
  max_concurrent_K: 20
  jump_z_min: 2.5
  exec_delay: 1
  direction: jump_continuation_long_positive_only
  cost_model: tiered_W5_perleg_lineage
  dsr_N: failclosed_min_lineage_program_383

```
