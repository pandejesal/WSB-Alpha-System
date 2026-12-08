# Pre-registration: high_exposure_momentum
Cycle: 204
Date: 2026-09-20 23:12:44
Spec-SHA256: b713cfc304d5c47d3cc738df5cb8c9201b20f04dec09c4d4c7b62b819d38b40f

## Claim
H30-stacked logic verbatim re-freeze (H24-frozen vol-persistence CALM leg x H7-frozen duration/metals-4 STRESS leg, SINGLE H9-loose trigger, calm + portfolio deleverage-only vol-targets [0.5,1.0], H28-frozen dispersion ENTRY filter trailing-63d mean > trailing-252d median, H30-frozen conviction-weighted stress sizing: DEEP crisis r60_shift1 < -0.15 full stress / SHALLOW stress half stress + half calm). FAM_N = 62 (H30=61 -> H31=62, fail-closed min below). NO new mechanisms -- frozen re-freeze on fresh prereg cycle (no retuning). Rotation timing edge: stacked conviction + dispersion gating on H28-exact base.

## Strategy Spec
```yaml
id: rotation_h31
name: "Rotation H31 (H30-exact stack re-freeze: dispersion entry filter x conviction-weighted stress sizing, deep -15% full stress / shallow half stress + half calm, always-invested)"
family: high_exposure_momentum
venue: alpaca
universe: "31-name rotation_universe broad panel + SPY + fixed sleeve [TLT, GLD, SLV, HYG, UUP], daily OHLCV 2019-2026 (dropna-aligned, T=1910 bars)"
pre_registration_ref: "docs/data/cycle199_prereg_high_exposure_momentum.md (freeze before backtest; H30-stacked logic verbatim, H30/H28-exact params, FAM_N=62; H25/H26/H27/H28/H29/H30 combos banned for reuse -- H30-stack reuse disclosed in brief)"
gates_passed: "0/5"
verdict: "PENDING"
eval_records: "hunts/rotation/20260912-h31-rotation/results/eval_rotation_h31.json"
status: "paper"
version: 1
signal:
  entry: "H30-EXACT legs: CALM = H24-frozen (252d formation 21d skip, top-decile 4 names + SPY-fill to 5 slots, annual year-end, x calm deleverage-only scale clip(0.15/trailing-63d ann vol, 0.5, 1.0)). STRESS (SPY close < SMA200 OR trailing-60d < -8%, past-only shift1): 4 lowest trailing-252d-beta among [TLT,GLD,SLV,HYG,UUP] month-end, equal-weight. PORTFOLIO OVERLAY: trailing-63d ann vol of H31-target-implied returns -> scale clip(0.15/vol, 0.5, 1.0). DISPERSION ENTRY FILTER (H28-frozen): calm->stress rotation fires ONLY when trailing-63d mean dispersion > trailing-252d median at trigger close (DH1 CSV, past-only, full windows, fail-closed suppress); suppressed episodes hold calm leg. CONVICTION SIZING (H30-frozen ex-ante): on gated stress days, DEEP crisis (trailing-60d SPY return shift1 < -0.15) -> full stress weight (1/4 per basket name); SHALLOW stress (gated but r60 >= -0.15) -> half stress (0.5/4 per basket name) + half calm leg (0.5 x calm scaled weights). NO exit-delay (H29 falsified). Full-row target assignment daily; T+1 execution; never cash."
  exit: "Admitted stress episodes exit when the gated trigger clears (back to calm leg, ungated, no delay); suppressed episodes never entered; conviction sizing exits nothing (sizing overlay only); scales exit nothing (smoothing only)"
  sizing: "Equal weight per leg (calm 1/5 slots x calm scale; deep-stress 1/4 basket; shallow-stress 0.5/4 basket + 0.5 x calm scaled) x portfolio scale [0.5,1.0]; fractional shares; T+1 execution"
  caps:
    max_concurrent_positions: 5
  rebalance: "annual calm picks + monthly stress basket + daily calm scale + daily portfolio scale + per-entry dispersion gate + daily deep/shallow conviction split, all past-only"
parameters:
  calm_lookback: 252
  calm_skip: 21
  calm_decile: 0.1
  calm_top_n: 4
  calm_slots: 5
  fill_asset: SPY
  reselection: annual_last_trading_day_of_year
  exec_delay: 1
  calm_vol_target_ann: 0.15
  calm_vol_lookback: 63
  calm_scale_min: 0.5
  calm_scale_max: 1.0
  port_vol_target_ann: 0.15
  port_vol_lookback: 63
  port_scale_min: 0.5
  port_scale_max: 1.0
  stress_sma_slow: 200
  stress_drawdown_trigger_60d: -0.08
  stress_beta_lookback: 252
  stress_defensive_k: 4
  stress_defensive_sleeve: [TLT, GLD, SLV, HYG, UUP]
  stress_selection: monthly_month_end
  dispersion_fast_window: 63
  dispersion_fast_stat: mean
  dispersion_slow_window: 252
  dispersion_slow_stat: median
  dispersion_scope: calm_to_stress_entries_only
  deep_crisis_r60: -0.15
  shallow_stress_weight: 0.5
  shallow_calm_weight: 0.5
  fam_trials_N: 62
indicators:
  - "252d cumulative return formation with 21d skip"
  - "Top-decile cross-sectional rank"
  - "Trailing-63d unscaled-sleeve annualized vol (calm deleverage-only scale)"
  - "Trailing-63d H31-target-implied annualized vol (portfolio deleverage-only scale)"
  - "SPY vs SMA200 + trailing-60d return stress trigger"
  - "Trailing-252d beta vs SPY (stress sleeve selection)"
  - "Trailing-63d mean dispersion vs trailing-252d median (entry filter, DH1 CSV)"
  - "Trailing-60d SPY return deep/shallow conviction split at -15% (frozen)"
position_sizing:
  - "Equal weight across active leg (calm 1/5 slots x calm scale; deep-stress 1/4; shallow 0.5/4 stress + 0.5 x calm) x portfolio scale [0.5,1.0]"
  - "Fractional shares via Alpaca paper API"
fee_model:
  commission: "$0 (Alpaca) + 2.5bp W5"
  slippage: "5-7bps slippage + vol_scalar scale 2 cap 2 (W5 tiered cost on combined scaled notionals)"
  settlement: "T+1"
benchmark_result:
  benchmark: "SPY identical-window twin (1910 bars)"
feasibility_at_100:
  - "5 calm positions / 4 stress positions fractional; annual + monthly + daily-scale turnover; T+1"
risks:
  - "H30 already stacked both mechanisms (perm 0.075) -- H31 re-freeze may reproduce perm exactly; stacked-effect delta vs H30 may be zero"
  - "Only 8 annual calm reselections; single-regime luck dominates; survivorship bias in panel"
  - "DSR at min(lineage-N, fam-N=62) harsh for a rotation-timing claim"

```
