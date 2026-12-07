# Pre-registration: high_exposure_momentum
Cycle: 1
Date: 2026-09-12 04:02:20
Spec-SHA256: dec722057b90733239998747403c68d9095dee7eb2d16581e502ff5247e8c13e

## Claim
Bagged-tilt-ensemble-vs-perm-wall

## Strategy Spec
```yaml
id: ga_bagged_tilt_ensemble
name: "GA-Beater bagged multi-horizon tilt ensemble (inv-vol63 base x mean of 63/126/252-21 momentum z-tilts, monthly, all-31 always held)"
family: high_exposure_momentum
venue: alpaca
universe: "31-symbol rotation_universe panel (config/universe.json; SPY excluded from panel, identical-window twin benchmark only), daily OHLCV 2019-2026"
pre_registration_ref: "hunts/ga_beater_20260911/docs/cycle1_prereg_high_exposure_momentum.md (freeze BEFORE backtest; bytes frozen)"
gates_passed: "0/5"
verdict: "PENDING"
eval_records: "hunts/ga_beater_20260911/results/eval_ga_bagged_tilt_ensemble.json"
status: "paper"
version: 1
signal:
  entry: "NO entry/exit to cash and NO selection cutoff: every bar holds ALL 31 names. At each monthly signal date m (past-only closes.loc[:m]): base = 1/vol63 (std of past-63 daily returns, floor 1e-6); three tilt signals mom63-21, mom126-21, mom252-21 (close[m-21]/close[m-L]-1, L in 63/126/252); each z-scored cross-sectionally; mult_k = clip(1 + 0.5*z_k, 0.25, 2.0); mult = mean(mult_63, mult_126, mult_252); w = base*mult / sum(base*mult). Warmup (<316 bars history) holds equal-weight panel (1/31 each, still fully invested, tmin=1.0)."
  exit: "No exit; weights only re-tilt at next monthly refresh; gross stays 1.0 so tmin=1.0 by construction; never fewer than 20 names (always 31), never cash"
  sizing: "Full panel inverse-vol-weighted with bagged momentum tilt; renormalized to gross 1.0; never levered, never flat; fractional shares; T+1 execution"
  caps:
    max_concurrent_positions: 31
  rebalance: "monthly signal refresh (first trading day), forward-filled daily"
parameters:
  vol_lookback: 63
  mom_lookbacks: [63, 126, 252]
  mom_skip: 21
  tilt_gain: 0.5
  tilt_clip: [0.25, 2.0]
  bagging: mean_of_3_tilts
  signal_refresh: monthly
  names_held: 31
  exec_delay: 1
  fam_trials_N: 60
indicators:
  - "63d realized-vol inverse base (past-only, no SMA)"
  - "bagged momentum z-tilt: mean of 63-21 / 126-21 / 252-21 clips (past-only, continuous, no cutoff)"
  - "always-invested panel aggregation (gross 1.0, 31 names)"
position_sizing:
  - "w = (1/vol63)*mean_k(clip(1+0.5*z_k,0.25,2.0)), renormalized to 1.0"
  - "Gross 1.0 always; fractional shares via Alpaca paper API"
fee_model:
  commission: "$0 (Alpaca) + 2.5bp W5"
  slippage: "5-7bps slippage + vol_scalar scale 2 cap 2 (W5 tiered cost)"
  settlement: "T+1"
benchmark_result:
  benchmark: "SPY identical-window twin (~1910 bars)"
feasibility_at_100:
  - "31 positions x fractional; ~1 tilt refresh/month; T+1"
risks:
  - "High exposure tmin=1.0 => DD tracks panel DD vs 35% cap; ensemble averaging may hug index (low active share) toward weak excess/perm"
  - "Inverse-vol concentrates defensives; momentum tilts lag sharp reversals; survivorship bias in large-cap panel (acknowledged)"
  - "DSR>=0.90 at fam N=60 needs Sharpe ~=1.3+; perm<=0.05 requires genuine multi-horizon time-specific content"
dedup:
  - "Differs from H2/H4/H6 formation-rank rotation: zero ranking cutoff, zero top_n selection; all 31 held"
  - "Differs from H8 own-trend SMA halves: zero SMA anywhere; raw-return inputs only"
  - "Differs from H10 breakout-membership: zero breakout entry, zero proximity gate, no SPY-fill"
  - "Differs from H11 single-tilt: H11 used ONE 252-21 tilt (perm 0.295); this bags THREE horizons (63/126/252) so circular shift must misalign all three gradients at once"
  - "Differs from H12 slow dual-trend regime basket (SMA200 level+slope, quarterly, perm 0.85): zero SMA, monthly refresh, continuous tilt not binary full/half funding"

```
