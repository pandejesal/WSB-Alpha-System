# Pre-registration: event_drift
Cycle: 189
Date: 2026-09-12 23:16:02
Spec-SHA256: d79bb34db427cd449fa88482af7237ba4d8b1bb2f97054fe90240b0ca396e053

## Claim
H20 long-only post-jump drift (z>=+2.5 positive, N=21, K=20, T+1, SPY-fill, W5) gated by dispersion regime: jump-drift positions only when trailing-63d mean dispersion exceeds trailing-252d median (past-only at event close), else SPY; drift alpha concentrates in high cross-sectional vol (DH1 Spearman IC +0.07 p=0.040); pre-freeze filtered episodes 266 of 448, starvation bar 15 passed

## Strategy Spec
```yaml
id: event_drift_h21
name: "Post-Jump Slow Drift x Dispersion-Regime H21 (z>=2.5, N=21, K=20, high-disp only, SPY-fill)"
family: event_drift
venue: alpaca
universe: "LOCAL 34-symbol instruments panel market_data_2019_2026/ohlcv current vintage, jumps recomputed z>=+2.5 positive-only on lineage master-aligned closes; master calendar SPY 1910 bars 2019-01-02..2026-08-07, identical-window twin; dispersion regime from hunts/data_hunt_20260911/breadth_features_20260912.csv"
pre_registration_ref: "docs/data/cycle189_prereg_event_drift.md"
gates_passed: "0/5"
verdict: "PENDING_RECORD"
eval_records: "hunts/event_drift/20260912-h21-drift/results/eval_event_drift_h21.json"
status: "paper"
version: 1
signal:
  entry: "long at T+1 (first master bar strictly after event date) when recomputed z>=+2.5 positive jump AND high-dispersion regime (trailing-63d mean dispersion > trailing-252d median, past-only incl event bar, min 252 bars else SPY) and symbol tradable via lineage load_csv (excludes W13-filtered incl ^VIX, tail-cutoff N=21)"
  exit: "after N=21 master bars held"
  sizing: "K=20 equal-weight slots; each active leg 1/20; idle slots SPY-fill (always-invested, tmin=1.0, never cash); K-cap earliest-entry-first, overflow SPY-filled"
  caps:
    max_concurrent_positions: 20
  rebalance: "daily slot evaluation, T+1 execution, no shorts (non-positive -> SPY fill; low-dispersion episodes -> SPY fill)"
parameters:
  hold_days_N: 21
  max_concurrent_K: 20
  jump_z_min: 2.5
  exec_delay: 1
  direction: jump_continuation_long_positive_only
  regime_gate: dispersion_high_only_63dmean_vs_252dmedian_past_only
  cost_model: tiered_W5_perleg_lineage
  dsr_N: failclosed_min_lineage_program_383

```
