# Pre-registration: india_momentum_6_12m
Cycle: 217
Date: 2026-12-06 14:04:06
Spec-SHA256: 063be0f9c7070df05f4d821ff3460991157347ad5e061ae365074e4d1c79f452

## Claim
Top-decile 6-12m momentum on a point-in-time survivorship-free NSE universe above a Rs1cr/day traded-value floor outperforms the equal-weight universe net of verified Indian costs at a Rs3,500 ticket.

## Freeze Block (Machine-Checkable)
```yaml
spec_hash: 063be0f9c7070df05f4d821ff3460991157347ad5e061ae365074e4d1c79f452
frozen_at: '2026-12-06T14:04:06.566750'
frozen_by: unknown
hypothesis: Stocks in the top decile of 6-12 month trailing returns, measured on a
  point-in-time survivorship-free NSE universe restricted to names trading above a
  Rs1 crore/day median traded-value floor, continue to outperform the equal-weight
  universe over the following 3-6 months, net of the verified Indian cost model at
  a Rs3,500 ticket.
parameter_grid:
  lookback_days:
  - 126
  - 189
  - 252
  skip_days:
  - 0
  - 21
  top_n:
  - 1
  - 3
  - 5
  rebalance_days:
  - 21
  - 63
parameter_selection_rule: Maximum OOS Sharpe, then deflate for the full enumerated
  trial count via DSR. No post-hoc expansion of the grid. Every combination in the
  frozen grid is logged as a trial.
indicator_definitions:
  momentum: cumulative_return(t) = close(t - skip_days) / close(t - skip_days - lookback_days)
    - 1, computed on corporate-action-adjusted closes. NaN where history is insufficient;
    NaN is never filled, because a filled signal is a fabricated trade.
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
  universe, so the comparison isolates the selection rule from market exposure. A
  PRICE index, not a TRI, because the adjustment table omits dividends; benchmarking
  price-return against a TRI would grant an unearned ~1.2-1.5%/yr advantage.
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
  note: Cost is a function of trade VALUE, never a flat bps figure. The US flat 9.5
    bps/side model understates India by 3.9x at a Rs3,000 ticket because the flat
    DP fee is 87.3% of cost at Rs1,000 and 66.3% at Rs3,500.
  diversification_penalty: 'More names RAISES cost per rupee: 1 name 37.6 bps, 3 names
    68.3 bps, 10 names 175.6 bps. The DP fee is charged per scrip per sell. A ''portfolio''
    strategy at this account size is a 1-3 name concentrated bet.'
sample_split_rule:
  is_start: '2015-01-01'
  is_end: '2021-12-31'
  oos_start: '2022-01-01'
  oos_end: '2026-11-30'
  rationale: IS/OOS split is fixed by calendar, not by result. OOS spans 2022-2026,
    which includes the documented Sep-2024-to-Jan-2026 momentum drawdown of -16.3%
    on the Nifty500 Momentum 50 TRI -- so OOS is not a benign window.
trial_count: 36
multiple_testing_correction: 'Deflated Sharpe Ratio using the ACTUAL enumerated trial
  count (36), NOT the hard-coded REGISTRY_N_FLOOR=215 in evolve_real.py:79, which
  would inflate the required Sharpe to >= 1.32 regardless of how many trials ran.
  The G3 t-stat hurdle is 2.0 rather than the US 3.0: Harvey-Liu-Zhu''s 3.0 is a hurdle
  for publishing a new factor across many markets, whereas here the hypothesis is
  pre-registered, the trial count is small and enumerated, DSR carries the multiple-testing
  burden, and permutation plus walk-forward add independent evidence. Requiring 3.0
  on top of all that is a bar no liquid long-only Indian strategy can clear -- and
  the empirical record says so.'
permutation_details:
  method: circular_shift_signal_ranks
  n_permutations: 200
  seed: 20261206
  what_is_shifted: The SIGNAL panel, not the realised return vector. A circular shift
    of the return vector preserves its arithmetic mean exactly (np.roll only reorders),
    so the test statistic is identical under every offset and the p-value collapses
    to ~1.0 regardless of edge. That is a gate which can never pass -- worse than
    no gate, because it looks rigorous. The returns-level version now raises NotImplementedError.
  banned: iid shuffle (destroys autocorrelation, yields a null too easy to beat)
  known_blind_spot: A signal whose cross-sectional ordering is time-invariant cannot
    be detected by a time-shift null, because the shifted null still selects the same
    names. Momentum is not time-invariant, so this does not apply here, but it is
    recorded so the limitation is not mistaken for a working gate.
walk_forward_windows:
  folds: 3
  type: expanding
  purge_bars: 21
  embargo_bars: 21
  rationale: Purge and embargo both exceed the maximum holding period. If they did
    not, a training label would leak into its own test window.
data_version: NSE bhavcopy archive, 2,941 sessions 2015-01-01..2026-11-30, 4,993,000
  rows, 3,880 symbols, EQ series only. Includes the real Saturday sessions 2020-11-14
  (Muhurat, 1,589 symbols) and 2025-02-01 (Union Budget, 2,007 symbols). 898 symbols
  (23.1%) end before the panel end, preserving delisted and suspended names.
universe_hash: 'Point-in-time: investable(t) computed from data available ON date
  t only. Median 780 investable names/day, max 1,349, minimum 807 across the OOS window.
  First membership date 2016-03-17, i.e. after the 300-bar warmup, so there is no
  look-ahead.'
point_in_time_flag: true
code_version: 2dafcb2 plus src/backtest/india_hunt.py, src/ops/india_gate_spec.py
  and tools/fetch_nse_history.py. Engine statistics independently verified by tools/verify_india_hunt_engine.py
  against known-answer series.
seed: 20261206
replication_instructions: 'PYTHONPATH=. python tools/fetch_nse_history.py          #
  ~42 min, resumable PYTHONPATH=. python tools/validate_nse_cache.py        # data
  contract PYTHONPATH=. python tools/verify_india_hunt_engine.py  # statistics contract
  PYTHONPATH=. python tools/run_india_hunt.py --family india_momentum_6_12m'
cost_sensitivity:
- 0.5
- 1.0
- 2.0
regime_notes: 'OOS 2022-2026 spans the documented Sep-2024-to-Jan-2026 momentum drawdown
  (-16.3% on Nifty500 Momentum 50 TRI while the parent index was flat) and the May-2009-style
  crash signature (Athani: the 6/6 spread collapsed 49% in a single month). India''s
  momentum crash risk is amplified relative to the US because the short leg is inaccessible,
  so risk control aimed at the long book is aimed at the wrong leg. CLOSE_PRICE for
  F&O-eligible scrips changed definition on 2026-08-03 (closing-auction equilibrium
  price vs 30-min VWAP), so 81 sessions in the OOS window use a different close methodology.'
known_limitations: "1. Dividends, rights and demergers are NOT adjusted, so returns\
  \ are\n   price-return and understate total return for dividend-heavy names. This\n\
  \   is a real handicap for a long-only strategy that would in practice\n   collect\
  \ dividends.\n2. Benchmark is a price index for the same reason; a TRI would grant\
  \ an\n   unearned advantage.\n3. No free point-in-time index membership exists;\
  \ the universe is a\n   bhavcopy-derived traded-value ranking, not an index replica.\n\
  4. Costs are modelled at a fixed Rs3,500 ticket with no market impact beyond\n \
  \  the Rs1 crore/day liquidity floor.\n5. The 2026-08-03 close-methodology discontinuity\
  \ affects 81 OOS sessions. 6. Concentration is forced: at a Rs3,500 ticket the book\
  \ holds 1-3 names, so\n   idiosyncratic variance can swamp factor variance. A strategy\
  \ that passes\n   on 3 concentrated names may not be implementable as a diversified\
  \ book.\n7. The G3 hurdle of 2.0 is lower than the US gate's 3.0. This is a\n  \
  \ deliberate, documented venue-specific deviation, not an oversight."
next_steps: 'If PASS: pre-register a paper-trading track with a 6-month minimum before
  any further capital discussion, and test whether the edge survives at a Rs20,000
  ticket where the DP fee falls below 8bps of the ticket. If HONEST_ABANDON: record
  the verdict in the failure ledger with the failed gates, and do not retry this family
  without a structural change (e.g. a regime filter or a short leg) rather than a
  parameter change.'
parent_hunt: null

```

## Strategy Spec
```yaml
family: india_momentum_6_12m
id: india_momentum_h1
name: Indian 6-12m Cross-Sectional Momentum, liquid large/mid caps, long-only
venue: nse_bhavcopy

hypothesis: >-
  Stocks in the top decile of 6-12 month trailing returns, measured on a
  point-in-time survivorship-free NSE universe restricted to names trading
  above a Rs1 crore/day median traded-value floor, continue to outperform the
  equal-weight universe over the following 3-6 months, net of the verified
  Indian cost model at a Rs3,500 ticket.

mechanism: >-
  Slow information diffusion and retail underreaction in a retail-dominated
  market. India's momentum premium is documented as winner-driven rather than
  loser-driven (Maheshwari & Dhankar 2017), which suits a long-only book, and
  Chui et al. (2023, Pacific-Basin Finance Journal, 3,956 BSE stocks) find
  momentum is MORE significant in the most liquid portfolio and persists 12
  months -- the opposite of the US illiquidity confound. The counterparty is
  early value sellers and late retail chasers; SEBI's August 2026 study found
  87.7% of individual F&O traders lost money in FY26, so the marginal
  leveraged participant is systematically on the wrong side of this flow.

  HONEST CAVEAT, recorded before any result is seen: Athani (2026) replicates
  Jegadeesh-Titman on 5,723 delisted-inclusive NSE symbols and finds the
  LONG-SHORT 6/6 spread earns +1.28%/month net of Indian costs at t=3.07, but
  the LONG-ONLY top-500 portfolio has beta 1.18 and alpha 0.25%/month that is
  NOT statistically significant. The alpha may therefore sit mostly in the
  short leg, which is inaccessible to a long-only cash account. This candidate
  is a test of whether the long leg alone can clear costs, and the prior is
  that it may not.

parameter_grid:
  lookback_days: [126, 189, 252]
  skip_days: [0, 21]
  top_n: [1, 3, 5]
  rebalance_days: [21, 63]

parameter_selection_rule: >-
  Maximum OOS Sharpe, then deflate for the full enumerated trial count via DSR.
  No post-hoc expansion of the grid. Every combination in the frozen grid is
  logged as a trial.

indicator_definitions:
  momentum: >-
    cumulative_return(t) = close(t - skip_days) / close(t - skip_days - lookback_days) - 1,
    computed on corporate-action-adjusted closes. NaN where history is
    insufficient; NaN is never filled, because a filled signal is a fabricated
    trade.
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
  Equal-weight daily return of the same point-in-time investable universe, so
  the comparison isolates the selection rule from market exposure. A PRICE
  index, not a TRI, because the adjustment table omits dividends; benchmarking
  price-return against a TRI would grant an unearned ~1.2-1.5%/yr advantage.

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
  note: >-
    Cost is a function of trade VALUE, never a flat bps figure. The US flat
    9.5 bps/side model understates India by 3.9x at a Rs3,000 ticket because
    the flat DP fee is 87.3% of cost at Rs1,000 and 66.3% at Rs3,500.
  diversification_penalty: >-
    More names RAISES cost per rupee: 1 name 37.6 bps, 3 names 68.3 bps,
    10 names 175.6 bps. The DP fee is charged per scrip per sell. A
    'portfolio' strategy at this account size is a 1-3 name concentrated bet.

sample_split_rule:
  is_start: '2015-01-01'
  is_end: '2021-12-31'
  oos_start: '2022-01-01'
  oos_end: '2026-11-30'
  rationale: >-
    IS/OOS split is fixed by calendar, not by result. OOS spans 2022-2026,
    which includes the documented Sep-2024-to-Jan-2026 momentum drawdown of
    -16.3% on the Nifty500 Momentum 50 TRI -- so OOS is not a benign window.

trial_count: 36

multiple_testing_correction: >-
  Deflated Sharpe Ratio using the ACTUAL enumerated trial count (36), NOT the
  hard-coded REGISTRY_N_FLOOR=215 in evolve_real.py:79, which would inflate the
  required Sharpe to >= 1.32 regardless of how many trials ran. The G3 t-stat
  hurdle is 2.0 rather than the US 3.0: Harvey-Liu-Zhu's 3.0 is a hurdle for
  publishing a new factor across many markets, whereas here the hypothesis is
  pre-registered, the trial count is small and enumerated, DSR carries the
  multiple-testing burden, and permutation plus walk-forward add independent
  evidence. Requiring 3.0 on top of all that is a bar no liquid long-only
  Indian strategy can clear -- and the empirical record says so.

permutation_details:
  method: circular_shift_signal_ranks
  n_permutations: 200
  seed: 20261206
  what_is_shifted: >-
    The SIGNAL panel, not the realised return vector. A circular shift of the
    return vector preserves its arithmetic mean exactly (np.roll only
    reorders), so the test statistic is identical under every offset and the
    p-value collapses to ~1.0 regardless of edge. That is a gate which can
    never pass -- worse than no gate, because it looks rigorous. The
    returns-level version now raises NotImplementedError.
  banned: iid shuffle (destroys autocorrelation, yields a null too easy to beat)
  known_blind_spot: >-
    A signal whose cross-sectional ordering is time-invariant cannot be
    detected by a time-shift null, because the shifted null still selects the
    same names. Momentum is not time-invariant, so this does not apply here,
    but it is recorded so the limitation is not mistaken for a working gate.

walk_forward_windows:
  folds: 3
  type: expanding
  purge_bars: 21
  embargo_bars: 21
  rationale: >-
    Purge and embargo both exceed the maximum holding period. If they did not,
    a training label would leak into its own test window.

data_version: >-
  NSE bhavcopy archive, 2,941 sessions 2015-01-01..2026-11-30, 4,993,000 rows,
  3,880 symbols, EQ series only. Includes the real Saturday sessions
  2020-11-14 (Muhurat, 1,589 symbols) and 2025-02-01 (Union Budget, 2,007
  symbols). 898 symbols (23.1%) end before the panel end, preserving delisted
  and suspended names.

universe_hash: >-
  Point-in-time: investable(t) computed from data available ON date t only.
  Median 780 investable names/day, max 1,349, minimum 807 across the OOS
  window. First membership date 2016-03-17, i.e. after the 300-bar warmup, so
  there is no look-ahead.

point_in_time_flag: true

code_version: >-
  2dafcb2 plus src/backtest/india_hunt.py, src/ops/india_gate_spec.py and
  tools/fetch_nse_history.py. Engine statistics independently verified by
  tools/verify_india_hunt_engine.py against known-answer series.

seed: 20261206

replication_instructions: >-
  PYTHONPATH=. python tools/fetch_nse_history.py          # ~42 min, resumable
  PYTHONPATH=. python tools/validate_nse_cache.py        # data contract
  PYTHONPATH=. python tools/verify_india_hunt_engine.py  # statistics contract
  PYTHONPATH=. python tools/run_india_hunt.py --family india_momentum_6_12m

cost_sensitivity: [0.5, 1.0, 2.0]

regime_notes: >-
  OOS 2022-2026 spans the documented Sep-2024-to-Jan-2026 momentum drawdown
  (-16.3% on Nifty500 Momentum 50 TRI while the parent index was flat) and
  the May-2009-style crash signature (Athani: the 6/6 spread collapsed 49% in
  a single month). India's momentum crash risk is amplified relative to the US
  because the short leg is inaccessible, so risk control aimed at the long
  book is aimed at the wrong leg. CLOSE_PRICE for F&O-eligible scrips changed
  definition on 2026-08-03 (closing-auction equilibrium price vs 30-min
  VWAP), so 81 sessions in the OOS window use a different close methodology.

known_limitations: >-
  1. Dividends, rights and demergers are NOT adjusted, so returns are
     price-return and understate total return for dividend-heavy names. This
     is a real handicap for a long-only strategy that would in practice
     collect dividends.
  2. Benchmark is a price index for the same reason; a TRI would grant an
     unearned advantage.
  3. No free point-in-time index membership exists; the universe is a
     bhavcopy-derived traded-value ranking, not an index replica.
  4. Costs are modelled at a fixed Rs3,500 ticket with no market impact beyond
     the Rs1 crore/day liquidity floor.
  5. The 2026-08-03 close-methodology discontinuity affects 81 OOS sessions.
  6. Concentration is forced: at a Rs3,500 ticket the book holds 1-3 names, so
     idiosyncratic variance can swamp factor variance. A strategy that passes
     on 3 concentrated names may not be implementable as a diversified book.
  7. The G3 hurdle of 2.0 is lower than the US gate's 3.0. This is a
     deliberate, documented venue-specific deviation, not an oversight.

next_steps: >-
  If PASS: pre-register a paper-trading track with a 6-month minimum before
  any further capital discussion, and test whether the edge survives at a
  Rs20,000 ticket where the DP fee falls below 8bps of the ticket.
  If HONEST_ABANDON: record the verdict in the failure ledger with the failed
  gates, and do not retry this family without a structural change (e.g. a
  regime filter or a short leg) rather than a parameter change.

parent_hunt: null

```
