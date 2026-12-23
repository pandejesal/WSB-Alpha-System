# Pre-registration: pead_sue_wide_v1
Cycle: 219
Date: 2026-12-11 23:08:06
Spec-SHA256: 423a5e99aede808390662f3f8bcfacb1de137e04c362dbfc825320b8fbd84214

## Claim
On the frozen 106-name Alpaca equity panel (2019-01-02..2026-08-07), a long-only equal-weight portfolio of the five highest standardized-unexpected-earnings (SUE) scores, built only from as-filed 10-Q/10-K EPS accepted by SEC EDGAR (never restated), entered T+1 and held 20 trading sessions, earns positive net excess over identical-window SPY after W5 tiered costs and passes the strict-2026-09-22 gate set.

## Freeze Block (Machine-Checkable)
```yaml
spec_hash: 423a5e99aede808390662f3f8bcfacb1de137e04c362dbfc825320b8fbd84214
frozen_at: '2026-12-11T23:08:06.543624'
frozen_by: unknown
hypothesis: 'Post-earnings drift from standardized unexpected earnings (SUE) is still
  detectable on a wide mid/small-cap panel when SUE is built strictly from as-filed
  SEC EDGAR EPS: the top-5 SUE names at each 10-Q/10-K acceptance, entered T+1 and
  held 20 sessions, beat identical-window SPY net of W5 tiered costs.'
parameter_grid:
  hold_days:
  - 10
  - 20
  top_n:
  - 5
  - 10
  primary_cell:
    hold_days: 20
    top_n: 5
  max_concurrent: 5
parameter_selection_rule: NONE. The primary cell (hold_days=20, top_n=5) is pre-committed
  before any backtest. The other three cells are evaluated and logged for DSR deflation
  (N=4) and robustness disclosure only; no cell is selected on results and a passing
  non-primary cell can never replace the primary.
indicator_definitions:
  eps_quarterly: 'As-filed diluted EPS (USD/share) for one fiscal quarter: XBRL tag
    EarningsPerShareDiluted, qtrs=1, ddate equal to the filing period end, from the
    FIRST 10-Q or 10-K accepted for that (CIK, period end). 10-Q/A, 10-K/A, NT 10-Q,
    NT 10-K, 10-QT and 10-KT excluded. Restated or amended values are never used.'
  eps_q4: 'Derived at 10-K acceptance: annual diluted EPS (qtrs=4) minus the sum of
    the three as-filed 10-Q quarterly EPS values, each split-adjusted to the 10-K
    share basis. Any missing component means no Q4 event.'
  split_adjustment: 'Point-in-time only: each historical EPS is multiplied by the
    product of split factors with ex-date after that EPS filing acceptance and on
    or before the current event acceptance. Splits after the event are never applied.
    A >5 percent unexplained EPS discontinuity without a matching filed split disclosure
    drops the event (never winsorized).'
  seasonal_diff: D_q = EPS_q - EPS_{q-4}, both split-adjusted to the current event
    basis.
  sue: SUE_q = D_q / sd(D_{q-1} .. D_{q-8}, ddof=1), requiring at least 6 non-NaN
    prior diffs and sd > 0. Prior diffs use only filings accepted strictly before
    the current acceptance timestamp.
  event_time: Entry is the close of the first trading session strictly after the SEC
    acceptance date (T+1); exit is the close 20 sessions later. No entry or exit uses
    information from after its own decision time.
  price_filter: Adjusted close at the signal session >= 5.00 USD. Adjusted close is
    at or below raw close, so the screen is conservative, never permissive.
  universe_membership: Common-stock equity names in the frozen Alpaca panel with exactly
    one CIK. ETFs (QQQ, GLD, TLT, AGG) and SPY are excluded from the cross-section;
    SPY is the benchmark only.
gate_thresholds:
  framework: strict-2026-09-22
  G1_sharpe_min: 0.8
  G2_max_dd_max: 0.35
  G3_oos_tstat_min: 3.0
  G3_oos_min_bars: 573
  G3_hac_lag: 21
  G4_perm_p_max: 0.05
  G4_perm_n_min: 200
  G4_boot_p_max: 0.05
  G5_wf_min_windows: 3
  G5_wf_avg_oos_sharpe_min: 0.4
  G5_wf_consistency_max: 1.5
  G5_wf_positive_frac_min: 0.6667
  G5_cpcv_positive_paths_min: 7
  G5_cpcv_mean_test_sharpe_min: 0.3
  G5_cpcv_purge_bars_min: 5
  G5_cpcv_embargo_bars_min: 5
  G6_excess_pp_min: 0.0
  G7_min_viable_live_sharpe: 0.5
  G7_decay_rate: 0.55
  G7_decay_haircut: 0.45
  G7_cost_haircut_required: true
  trips_min: 10
  dsr_min: 0.9
  dsr_trial_count: 4
benchmark_definition: SPY buy-and-hold over the identical 2019-01-02..2026-08-07 window,
  T+1 execution, the same W5 tiered cost charged once on entry and once on exit, no
  leverage. Excess = strategy cumulative net return minus SPY cumulative net return,
  in percentage points; the gate requires strictly greater than zero.
fee_model_spec:
  source: evolve_real.py _tiered_cost_bps (W5 tier) plus docs/OPTIMIZATION_PLAYBOOK.md
    cost footnote
  venue: alpaca
  execution_delay_bars: 1
  equities:
    base_slippage_bps: 5.0
    commission_bps: 2.5
    vol_term: (vol_scalar - 1).clip(lower=0) * 2.0
    vol_scalar: rolling_std(close, 20) / rolling_median(close, 60)
    total_bps_range: 7.5 .. 9.5
    fallback_bps: 7.5
  borrow_bps_if_short: 10.0
  shorting_allowed: false
  playbook_variant: The W5 2026-09-08 footnote text (5-7 bps slippage + 1 bp commission)
    predates the B4a retail commission (2.5 bps) implemented in evolve_real; the code
    value is authoritative and the 0.5x sensitivity spans the gap.
sample_split_rule:
  is_start: '2019-01-02'
  oos_bars: 573
  oos_start: bar index 1337 of 1910 (last 30 percent); exact date resolved from the
    frozen panel index at build
  oos_end: '2026-08-07'
  rationale: The 70/30 split is fixed by bar count, not by result, and matches the
    573-bar OOS convention recorded in cycle216.
trial_count: 4
multiple_testing_correction: Deflated Sharpe Ratio (Bailey and Lopez de Prado 2014)
  with N=4 (the four frozen cells), T=1910 daily net returns of the primary cell;
  DSR >= 0.90 required. The primary cell is never selected, so N=4 is the true number
  of evaluated variants. OOS HAC t >= 3.0 and permutation/bootstrap p-values are independent
  additional hurdles.
permutation_details:
  method: block_circular_event_calendar_shift
  n_permutations: 200
  seed: 7
  offset_range_sessions:
  - 21
  - 1889
  what_is_shifted: 'The entire event calendar: every event (ticker, SUE, signal session)
    is moved by one common offset in trading sessions, drawn uniformly without replacement.
    Entry T+1, max-5 concurrency, equal weight, W5 costs and the benchmark are recomputed
    by the same code path on each shifted calendar.'
  statistic: Annualized net Sharpe of the primary cell (20-day hold, top-5).
  p_value: wins / 200 where wins = number of shifted Sharpes >= observed Sharpe.
  banned: iid shuffle, plain shuffle, and rolling the return vector.
walk_forward_windows:
  engine: src/backtest/walk_forward_engine.py WalkForwardValidator
  type: rolling
  train_bars: 252
  test_bars: 63
  purge_bars: 21
  embargo_bars: 21
  min_windows: 3
  avg_oos_sharpe_min: 0.4
  consistency_max: 1.5
  consistency_formula: std(fold OOS Sharpe) / (abs(mean(fold OOS Sharpe)) + 1e-9)
  positive_windows_min_frac: 0.6667
  cpcv:
    n_groups: 5
    k_test: 2
    paths: 10
    purge_bars: 21
    embargo_bars: 21
    signal_level: true
    positive_paths_min: 7
    mean_test_sharpe_min: 0.3
data_version: 'Prices: Alpaca daily bars, default feed, adjustment=all, frozen panel,
  1910 bars per name, 2019-01-02..2026-08-07 (docs/data/panel_alpaca_manifest_20260912.json).
  EPS: SEC EDGAR as-filed financial statement data sets (FSDS sub.txt + num.txt),
  2009Q1..2026Q3, keyed by accession; SHA-256 of the sorted event table recorded at
  build.'
universe_hash: SHA-256 of the sorted eligible common-stock ticker list plus a separate
  SHA-256 of the ticker-to-CIK mapping; both stamped at build and stored in the eval
  JSON.
point_in_time_flag: true
code_version: 'PENDING: git HEAD SHA at run (recorded in eval JSON, not frozen here)'
seed: 7
replication_instructions: (1) Freeze this spec at cycle 219 via scripts/preregister.py
  freeze. (2) Build the as-filed event table with the frozen rules in this document.
  (3) Run the frozen backtest and gate battery; write eval JSON under hunts/pead_sue/20261211-h34-pead/results/.
  (4) Record via scripts/preregister.py record --cycle 219 --eval-path <eval JSON>.
  Freeze and record are separate commands; no step skipped or reordered.
cost_sensitivity:
- 0.5
- 1.0
- 2.0
regime_notes: COVID 2020 has extreme earnings dispersion; 2022 is hostile to a long-only
  book; 2023-2026 mega-cap concentration can make an equal-weight mid/small book lag
  SPY; events cluster in January, April, July and October so the max-5 cap binds seasonally.
  Regime Sharpes are WARN-only, not gates.
known_limitations: 'Survivorship: the 106-name panel contains current survivors only,
  which inflates returns. The event is the 10-Q/10-K acceptance, which lags the earnings
  announcement by weeks, so this tests post-filing drift, not the announcement reaction.
  SUE here is the seasonal-random-walk surprise (Foster 1977), not analyst-consensus
  SUE. Effective trades overlap heavily (5 concurrent, 20-day holds), so the OOS t-stat
  has few independent episodes. The W5 cost model was calibrated on large caps; mid/small-cap
  slippage is understated (the 2.0x sensitivity row bounds it).'
next_steps: 'On HONEST_ABANDON: append to docs/data/failure_ledger.jsonl, keep the
  family inactive, reopen only on new data (8-K timestamps, analyst-consensus history,
  300+ name universe, or intraday fills). On ACCEPT: paper-only registry entry (never
  live), independent re-run, fresh prereg before any promotion.'
parent_hunt: null

```

## Strategy Spec
```yaml
id: pead_sue_wide_v1
name: "Wide-panel PEAD from as-filed EDGAR SUE"
family: pead_sue_wide_v1
venue: alpaca
status: HUNT_CANDIDATE
version: 1
universe: >-
  Frozen Alpaca daily panel (config/universe.json; 106 common-stock equity
  names; 1910 bars, 2019-01-02..2026-08-07; default feed, adjustment=all),
  excluding QQQ/GLD/TLT/AGG from the cross-section; SPY is the benchmark.
hypothesis: >-
  Post-earnings drift from standardized unexpected earnings (SUE) is still
  detectable on a wide mid/small-cap panel when SUE is built strictly from
  as-filed SEC EDGAR EPS: the top-5 SUE names at each 10-Q/10-K acceptance,
  entered T+1 and held 20 sessions, beat identical-window SPY net of W5 tiered
  costs.
parameter_grid:
  hold_days: [10, 20]
  top_n: [5, 10]
  primary_cell:
    hold_days: 20
    top_n: 5
  max_concurrent: 5
parameter_selection_rule: >-
  NONE. The primary cell (hold_days=20, top_n=5) is pre-committed before any
  backtest. The other three cells are evaluated and logged for DSR deflation
  (N=4) and robustness disclosure only; no cell is selected on results and a
  passing non-primary cell can never replace the primary.
indicator_definitions:
  eps_quarterly: >-
    As-filed diluted EPS (USD/share) for one fiscal quarter: XBRL tag
    EarningsPerShareDiluted, qtrs=1, ddate equal to the filing period end, from
    the FIRST 10-Q or 10-K accepted for that (CIK, period end). 10-Q/A, 10-K/A,
    NT 10-Q, NT 10-K, 10-QT and 10-KT excluded. Restated or amended values are
    never used.
  eps_q4: >-
    Derived at 10-K acceptance: annual diluted EPS (qtrs=4) minus the sum of the
    three as-filed 10-Q quarterly EPS values, each split-adjusted to the 10-K
    share basis. Any missing component means no Q4 event.
  split_adjustment: >-
    Point-in-time only: each historical EPS is multiplied by the product of
    split factors with ex-date after that EPS filing acceptance and on or
    before the current event acceptance. Splits after the event are never
    applied. A >5 percent unexplained EPS discontinuity without a matching
    filed split disclosure drops the event (never winsorized).
  seasonal_diff: 'D_q = EPS_q - EPS_{q-4}, both split-adjusted to the current event basis.'
  sue: >-
    SUE_q = D_q / sd(D_{q-1} .. D_{q-8}, ddof=1), requiring at least 6 non-NaN
    prior diffs and sd > 0. Prior diffs use only filings accepted strictly
    before the current acceptance timestamp.
  event_time: >-
    Entry is the close of the first trading session strictly after the SEC
    acceptance date (T+1); exit is the close 20 sessions later. No entry or
    exit uses information from after its own decision time.
  price_filter: >-
    Adjusted close at the signal session >= 5.00 USD. Adjusted close is at or
    below raw close, so the screen is conservative, never permissive.
  universe_membership: >-
    Common-stock equity names in the frozen Alpaca panel with exactly one CIK.
    ETFs (QQQ, GLD, TLT, AGG) and SPY are excluded from the cross-section; SPY
    is the benchmark only.
gate_thresholds:
  framework: strict-2026-09-22
  G1_sharpe_min: 0.80
  G2_max_dd_max: 0.35
  G3_oos_tstat_min: 3.00
  G3_oos_min_bars: 573
  G3_hac_lag: 21
  G4_perm_p_max: 0.05
  G4_perm_n_min: 200
  G4_boot_p_max: 0.05
  G5_wf_min_windows: 3
  G5_wf_avg_oos_sharpe_min: 0.40
  G5_wf_consistency_max: 1.50
  G5_wf_positive_frac_min: 0.6667
  G5_cpcv_positive_paths_min: 7
  G5_cpcv_mean_test_sharpe_min: 0.30
  G5_cpcv_purge_bars_min: 5
  G5_cpcv_embargo_bars_min: 5
  G6_excess_pp_min: 0.0
  G7_min_viable_live_sharpe: 0.50
  G7_decay_rate: 0.55
  G7_decay_haircut: 0.45
  G7_cost_haircut_required: true
  trips_min: 10
  dsr_min: 0.90
  dsr_trial_count: 4
benchmark_definition: >-
  SPY buy-and-hold over the identical 2019-01-02..2026-08-07 window, T+1
  execution, the same W5 tiered cost charged once on entry and once on exit,
  no leverage. Excess = strategy cumulative net return minus SPY cumulative
  net return, in percentage points; the gate requires strictly greater than
  zero.
fee_model_spec:
  source: 'evolve_real.py _tiered_cost_bps (W5 tier) plus docs/OPTIMIZATION_PLAYBOOK.md cost footnote'
  venue: alpaca
  execution_delay_bars: 1
  equities:
    base_slippage_bps: 5.0
    commission_bps: 2.5
    vol_term: '(vol_scalar - 1).clip(lower=0) * 2.0'
    vol_scalar: 'rolling_std(close, 20) / rolling_median(close, 60)'
    total_bps_range: '7.5 .. 9.5'
    fallback_bps: 7.5
  borrow_bps_if_short: 10.0
  shorting_allowed: false
  playbook_variant: >-
    The W5 2026-09-08 footnote text (5-7 bps slippage + 1 bp commission)
    predates the B4a retail commission (2.5 bps) implemented in evolve_real;
    the code value is authoritative and the 0.5x sensitivity spans the gap.
sample_split_rule:
  is_start: '2019-01-02'
  oos_bars: 573
  oos_start: 'bar index 1337 of 1910 (last 30 percent); exact date resolved from the frozen panel index at build'
  oos_end: '2026-08-07'
  rationale: >-
    The 70/30 split is fixed by bar count, not by result, and matches the
    573-bar OOS convention recorded in cycle216.
trial_count: 4
multiple_testing_correction: >-
  Deflated Sharpe Ratio (Bailey and Lopez de Prado 2014) with N=4 (the four
  frozen cells), T=1910 daily net returns of the primary cell; DSR >= 0.90
  required. The primary cell is never selected, so N=4 is the true number of
  evaluated variants. OOS HAC t >= 3.0 and permutation/bootstrap p-values are
  independent additional hurdles.
permutation_details:
  method: block_circular_event_calendar_shift
  n_permutations: 200
  seed: 7
  offset_range_sessions: [21, 1889]
  what_is_shifted: >-
    The entire event calendar: every event (ticker, SUE, signal session) is
    moved by one common offset in trading sessions, drawn uniformly without
    replacement. Entry T+1, max-5 concurrency, equal weight, W5 costs and the
    benchmark are recomputed by the same code path on each shifted calendar.
  statistic: 'Annualized net Sharpe of the primary cell (20-day hold, top-5).'
  p_value: 'wins / 200 where wins = number of shifted Sharpes >= observed Sharpe.'
  banned: 'iid shuffle, plain shuffle, and rolling the return vector.'
walk_forward_windows:
  engine: 'src/backtest/walk_forward_engine.py WalkForwardValidator'
  type: rolling
  train_bars: 252
  test_bars: 63
  purge_bars: 21
  embargo_bars: 21
  min_windows: 3
  avg_oos_sharpe_min: 0.40
  consistency_max: 1.50
  consistency_formula: 'std(fold OOS Sharpe) / (abs(mean(fold OOS Sharpe)) + 1e-9)'
  positive_windows_min_frac: 0.6667
  cpcv:
    n_groups: 5
    k_test: 2
    paths: 10
    purge_bars: 21
    embargo_bars: 21
    signal_level: true
    positive_paths_min: 7
    mean_test_sharpe_min: 0.30
data_version: >-
  Prices: Alpaca daily bars, default feed, adjustment=all, frozen panel,
  1910 bars per name, 2019-01-02..2026-08-07
  (docs/data/panel_alpaca_manifest_20260912.json). EPS: SEC EDGAR as-filed
  financial statement data sets (FSDS sub.txt + num.txt), 2009Q1..2026Q3,
  keyed by accession; SHA-256 of the sorted event table recorded at build.
universe_hash: >-
  SHA-256 of the sorted eligible common-stock ticker list plus a separate
  SHA-256 of the ticker-to-CIK mapping; both stamped at build and stored in
  the eval JSON.
point_in_time_flag: true
code_version: 'PENDING: git HEAD SHA at run (recorded in eval JSON, not frozen here)'
seed: 7
replication_instructions: >-
  (1) Freeze this spec at cycle 219 via scripts/preregister.py freeze.
  (2) Build the as-filed event table with the frozen rules in this document.
  (3) Run the frozen backtest and gate battery; write eval JSON under
  hunts/pead_sue/20261211-h34-pead/results/. (4) Record via
  scripts/preregister.py record --cycle 219 --eval-path <eval JSON>.
  Freeze and record are separate commands; no step skipped or reordered.
cost_sensitivity: [0.5, 1.0, 2.0]
regime_notes: >-
  COVID 2020 has extreme earnings dispersion; 2022 is hostile to a long-only
  book; 2023-2026 mega-cap concentration can make an equal-weight mid/small
  book lag SPY; events cluster in January, April, July and October so the
  max-5 cap binds seasonally. Regime Sharpes are WARN-only, not gates.
known_limitations: >-
  Survivorship: the 106-name panel contains current survivors only, which
  inflates returns. The event is the 10-Q/10-K acceptance, which lags the
  earnings announcement by weeks, so this tests post-filing drift, not the
  announcement reaction. SUE here is the seasonal-random-walk surprise
  (Foster 1977), not analyst-consensus SUE. Effective trades overlap heavily
  (5 concurrent, 20-day holds), so the OOS t-stat has few independent
  episodes. The W5 cost model was calibrated on large caps; mid/small-cap
  slippage is understated (the 2.0x sensitivity row bounds it).
next_steps: >-
  On HONEST_ABANDON: append to docs/data/failure_ledger.jsonl, keep the
  family inactive, reopen only on new data (8-K timestamps,
  analyst-consensus history, 300+ name universe, or intraday fills). On
  ACCEPT: paper-only registry entry (never live), independent re-run, fresh
  prereg before any promotion.
parent_hunt: null
signal:
  event: 'First 10-Q/10-K per (CIK, fiscal period end); acceptance timestamp from the submissions API.'
  sue: 'See indicator_definitions.sue.'
  entry: >-
    On each session t, rank all events whose entry session is t by SUE
    descending (ticker ascending tie-break) and fill available slots up to 5.
    Enter at close t with W5 cost. Skip a ticker already held.
  exit: 'Close on the 20th session after entry. No stop, no early exit, no rebalance.'
  sizing: >-
    Equal weight 1/5 of sleeve equity per position (constant per-name weight,
    not 1/n_active); unfilled slots stay in cash. Gross <= 1.0, long-only, no
    leverage.
  caps:
    max_concurrent_positions: 5
params:
  hold_days: 20
  top_n: 5
  max_concurrent: 5
  exec_delay: 1
  price_floor: 5.0
  reentry_while_held: false
variant_grid:
  hold_days: [10, 20]
  top_n: [5, 10]
  primary:
    hold_days: 20
    top_n: 5
  selection: none

```
