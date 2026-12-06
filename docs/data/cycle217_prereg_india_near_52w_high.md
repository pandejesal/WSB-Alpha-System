# Pre-registration: india_near_52w_high
Cycle: 217
Date: 2026-12-06 14:07:55
Spec-SHA256: 70daaa95f6f7b275c1a6d882abc219708548d925caa3c669c2a93a7f91024613

## Claim
Stocks near their trailing 252-day maximum close on a point-in-time survivorship-free NSE universe above a Rs1cr/day traded-value floor outperform the equal-weight universe net of verified Indian costs at a Rs3,500 ticket.

## Freeze Block (Machine-Checkable)
```yaml
spec_hash: 70daaa95f6f7b275c1a6d882abc219708548d925caa3c669c2a93a7f91024613
frozen_at: '2026-12-06T14:07:55.720481'
frozen_by: unknown
hypothesis: Stocks trading near their trailing 252-day maximum close, within a point-in-time
  survivorship-free NSE universe above a Rs1 crore/day median traded-value floor,
  outperform the equal-weight universe over the following 3-6 months, net of the verified
  Indian cost model at a Rs3,500 ticket.
parameter_grid:
  lookback_days:
  - 126
  - 189
  - 252
  skip_days:
  - 0
  top_n:
  - 1
  - 3
  - 5
  rebalance_days:
  - 21
  - 63
parameter_selection_rule: Maximum OOS Sharpe, then deflate for the full enumerated
  trial count via DSR. No post-hoc expansion of the grid. Every combination is logged
  as a trial.
indicator_definitions:
  near_52w_high: 'ratio(t) = close(t) / max(close over trailing lookback_days bars).
    A value near 1.0 means the stock is at its window high. Long-only by construction:
    it selects names that have been strong and needs no short leg.'
  universe_membership: investable(t) = (observed closes up to t >= min_history_days)
    AND (trailing 63-day median traded value >= Rs1 crore) AND (close(t) is not NaN).
    Computed from data available ON date t only.
  adjustment: ISIN-keyed back-adjustment using stocks.events factor table. Covers
    split/bonus/consolidation ONLY. Dividends, rights and demergers are NOT adjusted,
    so returns are price-return.
gate_thresholds:
  framework: india-venue-2026-12-06
  G1_is_sharpe_min: 0.3
  G2_max_drawdown_max: 0.55
  G3_oos_tstat_min: 2.0
  G3_oos_min_bars: 250
  G4_perm_p_max: 0.05
  G4_perm_n_min: 200
  G5_wf_min_folds: 3
  G5_wf_purge_bars: 21
  G5_wf_embargo_bars: 21
  G6_excess_bps_min: 0.0
  G7_min_viable_live_sharpe: 0.5
  G7_decay_haircut: 0.42
  min_trades: 30
benchmark_definition: Equal-weight daily return of the same point-in-time investable
  universe. A PRICE index, not a TRI, because the adjustment table omits dividends.
fee_model_spec:
  source: src/backtest/india_costs.py (verified 2026-12-06 against NSE circulars)
  segment: delivery
  broker: zerodha
  ticket_rupees: 3500
  statutory_round_trip_bps: 22.25
  dp_fee_rupees: 15.34
  components:
    stt: 0.1% on BOTH buy and sell
    stamp_duty: 0.015% on BUY only
    exchange_nse: 0.00307% per leg
    sebi_turnover: Rs10 per crore per leg
    gst: 18% on (brokerage + exchange + SEBI) ONLY, never on STT or stamp duty
    dp_charge: Rs15.34 flat per scrip per delivery SELL
  measured_round_trip_bps:
    rs1000: 175.6
    rs3500: 66.1
    rs10000: 37.6
    rs100000: 23.8
  diversification_penalty: 'More names RAISES cost per rupee at this account size:
    1 name 37.6 bps, 3 names 68.3 bps, 10 names 175.6 bps.'
sample_split_rule:
  is_start: '2015-01-01'
  is_end: '2021-12-31'
  oos_start: '2022-01-01'
  oos_end: '2026-11-30'
  rationale: Fixed by calendar, not by result. Identical to the momentum candidate
    so the two are directly comparable on the same window.
trial_count: 18
multiple_testing_correction: DSR using the ACTUAL enumerated trial count (18), not
  REGISTRY_N_FLOOR=215. G3 hurdle 2.0 rather than the US gate's 3.0, for the reasons
  documented in src/ops/india_gate_spec.py. The two candidates are evaluated against
  the same venue gate but with their own trial counts, and the total trial count across
  this Indian hunt is 36 + 18 = 54, which is reported in the ledger.
permutation_details:
  method: circular_shift_signal_ranks
  n_permutations: 200
  seed: 20261206
  what_is_shifted: The SIGNAL panel. A returns-level circular shift preserves the
    mean exactly and can never reject the null; that version now raises NotImplementedError.
  banned: iid shuffle
  known_blind_spot: A signal whose cross-sectional ordering is time-invariant cannot
    be detected by a time-shift null. A near-52-week-high ratio is closer to time-invariant
    than momentum, because a stock that has been strong tends to stay near its high.
    This blind spot therefore applies MORE to this candidate than to the momentum
    one, and is recorded here explicitly.
walk_forward_windows:
  folds: 3
  type: expanding
  purge_bars: 21
  embargo_bars: 21
data_version: NSE bhavcopy archive, 2,941 sessions 2015-01-01..2026-11-30, 4,993,000
  rows, 3,880 symbols, EQ series only, including the Saturday sessions 2020-11-14
  (Muhurat) and 2025-02-01 (Union Budget). 898 symbols end before the panel end, preserving
  delisted and suspended names.
universe_hash: Point-in-time, computed from data available ON date t only. Median
  780 investable names/day, minimum 807 across the OOS window, first membership 2016-03-17
  after the 300-bar warmup.
point_in_time_flag: true
code_version: 2dafcb2 plus src/backtest/india_hunt.py, src/ops/india_gate_spec.py
  and tools/fetch_nse_history.py.
seed: 20261206
replication_instructions: PYTHONPATH=. python tools/fetch_nse_history.py PYTHONPATH=.
  python tools/validate_nse_cache.py PYTHONPATH=. python tools/verify_india_hunt_engine.py
  PYTHONPATH=. python tools/run_india_hunt.py --family india_near_52w_high
cost_sensitivity:
- 0.5
- 1.0
- 2.0
regime_notes: Same OOS window as the momentum candidate, spanning the documented Sep-2024-to-Jan-2026
  momentum drawdown. If 52-week-high genuinely has weaker reversals than momentum,
  it should show a shallower drawdown in this window; that is the discriminating observation
  between the two candidates. CLOSE_PRICE methodology changed 2026-08-03, affecting
  81 OOS sessions.
known_limitations: "1. Dividends, rights and demergers NOT adjusted; returns are price-return.\
  \ 2. Benchmark is a price index for the same reason. 3. No free point-in-time index\
  \ membership; universe is a traded-value\n   ranking, not an index replica.\n4.\
  \ Costs at a fixed Rs3,500 ticket, no impact beyond the Rs1cr floor. 5. 2026-08-03\
  \ close-methodology discontinuity affects 81 OOS sessions. 6. Concentration forced:\
  \ 1-3 names at a Rs3,500 ticket. 7. G3 hurdle 2.0 is a deliberate venue-specific\
  \ deviation from the US 3.0. 8. The primary supporting author (Raju) is not independent\
  \ of the momentum\n   literature, and the beta confound is unresolved."
next_steps: 'If PASS: pre-register a paper-trading track with a 6-month minimum, and
  explicitly test the beta confound by regressing against the equal-weight universe
  before treating the excess as alpha. If HONEST_ABANDON: record in the failure ledger.
  Do not retry without a structural change (e.g. an explicit beta neutralisation)
  rather than a parameter change.'
parent_hunt: null

```

## Strategy Spec
```yaml
family: india_near_52w_high
id: india_52wh_h1
name: Indian 52-week-high proximity, liquid large/mid caps, long-only
venue: nse_bhavcopy

hypothesis: >-
  Stocks trading near their trailing 252-day maximum close, within a
  point-in-time survivorship-free NSE universe above a Rs1 crore/day median
  traded-value floor, outperform the equal-weight universe over the following
  3-6 months, net of the verified Indian cost model at a Rs3,500 ticket.

mechanism: >-
  George & Hwang (2004) anchoring: investors underreact to good news when a
  stock is near its 52-week high because the anchor makes them reluctant to buy
  what looks 'expensive', and the capital-gains overhang of holders near the
  high suppresses selling. Raju (SSRN 4587697, Oct 2004-Aug 2023) reports the
  effect is distinct and robust in India with more stable alpha than academic
  momentum and weaker long-term reversals. Mandhyan (SSRN 2026, 431 stocks
  2015-2023) finds 52-week-high beats momentum in mid-caps (0.987%/month vs
  0.740%).

  HONEST CAVEATS, recorded before any result is seen:
  (a) Raju is also the author of the NIFTY100 momentum paper, so this is NOT an
      independent replication of the momentum result.
  (b) The beta critique is the weak point: 'near-high' may be a disguised
      high-beta or market-timing bet, since it selects winners which load on
      beta. If so, the alpha evaporates against a market factor.
  (c) The reason to prefer it over raw momentum for a small unlevered account
      is precisely the weaker reversal, which should mean smaller drawdowns --
      but that is a hypothesis, not a finding.

parameter_grid:
  lookback_days: [126, 189, 252]
  skip_days: [0]
  top_n: [1, 3, 5]
  rebalance_days: [21, 63]

parameter_selection_rule: >-
  Maximum OOS Sharpe, then deflate for the full enumerated trial count via DSR.
  No post-hoc expansion of the grid. Every combination is logged as a trial.

indicator_definitions:
  near_52w_high: >-
    ratio(t) = close(t) / max(close over trailing lookback_days bars). A value
    near 1.0 means the stock is at its window high. Long-only by construction:
    it selects names that have been strong and needs no short leg.
  universe_membership: >-
    investable(t) = (observed closes up to t >= min_history_days)
    AND (trailing 63-day median traded value >= Rs1 crore)
    AND (close(t) is not NaN). Computed from data available ON date t only.
  adjustment: >-
    ISIN-keyed back-adjustment using stocks.events factor table. Covers
    split/bonus/consolidation ONLY. Dividends, rights and demergers are NOT
    adjusted, so returns are price-return.

gate_thresholds:
  framework: india-venue-2026-12-06
  G1_is_sharpe_min: 0.30
  G2_max_drawdown_max: 0.55
  G3_oos_tstat_min: 2.0
  G3_oos_min_bars: 250
  G4_perm_p_max: 0.05
  G4_perm_n_min: 200
  G5_wf_min_folds: 3
  G5_wf_purge_bars: 21
  G5_wf_embargo_bars: 21
  G6_excess_bps_min: 0.0
  G7_min_viable_live_sharpe: 0.50
  G7_decay_haircut: 0.42
  min_trades: 30

benchmark_definition: >-
  Equal-weight daily return of the same point-in-time investable universe. A
  PRICE index, not a TRI, because the adjustment table omits dividends.

fee_model_spec:
  source: src/backtest/india_costs.py (verified 2026-12-06 against NSE circulars)
  segment: delivery
  broker: zerodha
  ticket_rupees: 3500
  statutory_round_trip_bps: 22.25
  dp_fee_rupees: 15.34
  components:
    stt: 0.1% on BOTH buy and sell
    stamp_duty: 0.015% on BUY only
    exchange_nse: 0.00307% per leg
    sebi_turnover: Rs10 per crore per leg
    gst: 18% on (brokerage + exchange + SEBI) ONLY, never on STT or stamp duty
    dp_charge: Rs15.34 flat per scrip per delivery SELL
  measured_round_trip_bps:
    rs1000: 175.6
    rs3500: 66.1
    rs10000: 37.6
    rs100000: 23.8
  diversification_penalty: >-
    More names RAISES cost per rupee at this account size: 1 name 37.6 bps,
    3 names 68.3 bps, 10 names 175.6 bps.

sample_split_rule:
  is_start: '2015-01-01'
  is_end: '2021-12-31'
  oos_start: '2022-01-01'
  oos_end: '2026-11-30'
  rationale: >-
    Fixed by calendar, not by result. Identical to the momentum candidate so
    the two are directly comparable on the same window.

trial_count: 18

multiple_testing_correction: >-
  DSR using the ACTUAL enumerated trial count (18), not REGISTRY_N_FLOOR=215.
  G3 hurdle 2.0 rather than the US gate's 3.0, for the reasons documented in
  src/ops/india_gate_spec.py. The two candidates are evaluated against the
  same venue gate but with their own trial counts, and the total trial count
  across this Indian hunt is 36 + 18 = 54, which is reported in the ledger.

permutation_details:
  method: circular_shift_signal_ranks
  n_permutations: 200
  seed: 20261206
  what_is_shifted: >-
    The SIGNAL panel. A returns-level circular shift preserves the mean
    exactly and can never reject the null; that version now raises
    NotImplementedError.
  banned: iid shuffle
  known_blind_spot: >-
    A signal whose cross-sectional ordering is time-invariant cannot be
    detected by a time-shift null. A near-52-week-high ratio is closer to
    time-invariant than momentum, because a stock that has been strong tends
    to stay near its high. This blind spot therefore applies MORE to this
    candidate than to the momentum one, and is recorded here explicitly.

walk_forward_windows:
  folds: 3
  type: expanding
  purge_bars: 21
  embargo_bars: 21

data_version: >-
  NSE bhavcopy archive, 2,941 sessions 2015-01-01..2026-11-30, 4,993,000 rows,
  3,880 symbols, EQ series only, including the Saturday sessions 2020-11-14
  (Muhurat) and 2025-02-01 (Union Budget). 898 symbols end before the panel
  end, preserving delisted and suspended names.

universe_hash: >-
  Point-in-time, computed from data available ON date t only. Median 780
  investable names/day, minimum 807 across the OOS window, first membership
  2016-03-17 after the 300-bar warmup.

point_in_time_flag: true

code_version: >-
  2dafcb2 plus src/backtest/india_hunt.py, src/ops/india_gate_spec.py and
  tools/fetch_nse_history.py.

seed: 20261206

replication_instructions: >-
  PYTHONPATH=. python tools/fetch_nse_history.py
  PYTHONPATH=. python tools/validate_nse_cache.py
  PYTHONPATH=. python tools/verify_india_hunt_engine.py
  PYTHONPATH=. python tools/run_india_hunt.py --family india_near_52w_high

cost_sensitivity: [0.5, 1.0, 2.0]

regime_notes: >-
  Same OOS window as the momentum candidate, spanning the documented
  Sep-2024-to-Jan-2026 momentum drawdown. If 52-week-high genuinely has weaker
  reversals than momentum, it should show a shallower drawdown in this window;
  that is the discriminating observation between the two candidates.
  CLOSE_PRICE methodology changed 2026-08-03, affecting 81 OOS sessions.

known_limitations: >-
  1. Dividends, rights and demergers NOT adjusted; returns are price-return.
  2. Benchmark is a price index for the same reason.
  3. No free point-in-time index membership; universe is a traded-value
     ranking, not an index replica.
  4. Costs at a fixed Rs3,500 ticket, no impact beyond the Rs1cr floor.
  5. 2026-08-03 close-methodology discontinuity affects 81 OOS sessions.
  6. Concentration forced: 1-3 names at a Rs3,500 ticket.
  7. G3 hurdle 2.0 is a deliberate venue-specific deviation from the US 3.0.
  8. The primary supporting author (Raju) is not independent of the momentum
     literature, and the beta confound is unresolved.

next_steps: >-
  If PASS: pre-register a paper-trading track with a 6-month minimum, and
  explicitly test the beta confound by regressing against the equal-weight
  universe before treating the excess as alpha.
  If HONEST_ABANDON: record in the failure ledger. Do not retry without a
  structural change (e.g. an explicit beta neutralisation) rather than a
  parameter change.

parent_hunt: null

```
