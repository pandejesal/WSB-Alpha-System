# Pre-registration: event_drift
Cycle: 187
Date: 2026-09-12 22:29:37
Spec-SHA256: 994ebf2affce7ce2e0350cd4be57ad501a4f1b44474a683d6e9f3f882ddd543d

## Claim
LONG-SHORT post-jump drift: long z>=+2.5/r>=0 AND short z<=-2.5/r<=0 for 10 master bars, K=20 slots per side (40 gross) with ex-ante trailing-63d beta hedge ratio H on short sleeve + SPY residual always-invested, T+1, W5 costs both sides + 50bps short borrow model; Track 8 conjunction

## Strategy Spec
```yaml
id: event_drift_h19
name: "Post-Jump Drift H19 (long-short, |z|>=2.5, N=10, K=20/side, beta-hedged, SPY residual)"
family: event_drift
venue: alpaca
universe: "LOCAL 34-symbol instruments panel market_data_2019_2026/ohlcv current vintage, jumps recomputed |z|>=2.5 both tails on lineage master-aligned closes (448 long + 468 short usable post-filter); master calendar SPY 1910 bars 2019-01-02..2026-08-07, identical-window twin"
pre_registration_ref: "docs/data/cycle187_prereg_event_drift.md"
gates_passed: "0/5"
verdict: "PENDING_RECORD"
eval_records: "hunts/event_drift/20260912-h19-drift/results/eval_event_drift_h19.json"
status: "paper"
version: 1
signal:
  entry: "long at T+1 when recomputed z>=+2.5 with r>=0; short at T+1 when recomputed z<=-2.5 with r<=0; symbol tradable via lineage load_csv (excludes W13-filtered incl ^VIX, tail-cutoff)"
  exit: "after N=10 master bars held"
  sizing: "K=20 slots PER SIDE (40 gross); each active long leg 1/20 of 0.5 sleeve; each active short leg 1/20 of 0.5*H sleeve (H=ex-ante trailing-63d beta hedge ratio, clipped 0.5-2.0); SPY residual always-invested tmin=1.0; K-cap earliest-entry-first per side, overflow SPY-filled"
  caps:
    max_concurrent_positions: 40
  rebalance: "daily slot evaluation, T+1 execution, both tails"
parameters:
  hold_days_N: 10
  max_concurrent_K_per_side: 20
  jump_z_min: 2.5
  exec_delay: 1
  direction: jump_continuation_long_short_both_tails
  hedge_ratio_H: ex_ante_trailing63d_beta_ratio_clip_0.5_2.0
  borrow_model: short_50bps_annualized_cost_model_only
  cost_model: tiered_W5_perleg_both_sides_plus_borrow_lineage
  dsr_N: failclosed_min_lineage_program_383

```
