import logging
from datetime import timedelta

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yfinance as yf
from tqdm import (
    tqdm,
)

import src.backtest.run_historic_backtest as rb
from src.backtest.run_historic_backtest import run_backtest_with_params
from src.alpha import (
    indicators,
)
from src.gs_compat.calendar import business_day_offset
from src.gs_compat import calendar as bc

logger = logging.getLogger(__name__)

# Column contract of the trade frame (audit F6/F8 additions included).
_EMPTY_TRADE_COLUMNS = [
    'post_date', 'ticker', 'sentiment_score', 'entry_price', 'exit_price',
    'return', 'holding_days', 'regime', 'spy_return', 'excess_return',
    'entry_date', 'exit_date', 'partial_hold', 'exit_type',
    'benchmark_aligned', 'holding_days_actual',
]

# E-1 fix (audit): the tearsheet/reporting block previously rebound to the
# legacy engine (deleted_legacy_backtest), so the weekly report mixed
# engines — permutation p-values from the honest T+1 engine, tearsheet numbers
# from the same-bar-close engine. The tearsheet must use the SAME engine as
# the permutation tests. Loud-fail guard: if the binding is ever pointed back
# at a legacy/stub engine, fail before producing a report.
TEARSHEET_ENGINE = rb
if getattr(TEARSHEET_ENGINE, "LEGACY_REFERENCE_ONLY", False):
    raise RuntimeError(
        "E-1: tearsheet engine rebound to legacy engine — reporting must use "
        "run_historic_backtest (fills at Open[t+1])"
    )

NUM_PERMUTATIONS = 200

def load_base_data():
    import os
    csv_path = "wsb_factual_research_data.csv"

    if not os.path.exists(csv_path):
        logger.warning(f"Sentiment data {csv_path} not found. Returning empty signals DataFrame instead of synthesizing data.")
        posts_df = pd.DataFrame(columns=["ticker", "post_date", "sentiment_score"])
    else:
        posts_df = pd.read_csv(csv_path)
        posts_df["post_date"] = pd.to_datetime(posts_df["post_date"])

    unique_tickers = posts_df["ticker"].unique().tolist() if not posts_df.empty else []

    if posts_df.empty:
        # Fallback dates if empty to prevent NaT errors
        min_date = pd.Timestamp.now() - timedelta(days=60)
        max_date = pd.Timestamp.now()
    else:
        min_date = posts_df["post_date"].min() - timedelta(days=60)
        max_date = posts_df["post_date"].max() + timedelta(days=450)

    print("Downloading baseline pricing data for permutations...")
    px_data = yf.download(unique_tickers + ["SPY"], start=min_date, end=max_date, progress=False, auto_adjust=True)

    spy = px_data.loc[:, (slice(None), "SPY")].copy()
    spy.columns = spy.columns.get_level_values(0)
    spy_close = spy["Close"].dropna()

    stock_dfs = {}
    for ticker in unique_tickers:
        t_px = px_data.loc[:, (slice(None), ticker)].copy()
        t_px.columns = t_px.columns.get_level_values(0)
        t_px = t_px.dropna(subset=["Close", "Open", "High", "Low"])
        if len(t_px) >= 20:
            stock_dfs[ticker] = indicators.compute_indicators(t_px)

    return posts_df, stock_dfs, spy_close

def _trade_window_dates(trade_row):
    """Actual entry/exit dates for a trade row (F7).

    run_historic_backtest now writes entry_date/exit_date per trade. Legacy
    rows without them fall back to post_date + business-day offsets.
    """
    entry_date = pd.to_datetime(trade_row.get("entry_date", pd.NaT))
    exit_date = pd.to_datetime(trade_row.get("exit_date", pd.NaT))
    if pd.isna(entry_date) or pd.isna(exit_date):
        post_date = pd.to_datetime(trade_row["post_date"])
        try:
            holding = int(trade_row.get("holding_days", 1) or 1)
        except (TypeError, ValueError):
            holding = 1
        entry_date = pd.to_datetime(business_day_offset(post_date, 1))
        exit_date = pd.to_datetime(business_day_offset(post_date, holding + 1))
    return entry_date, exit_date


def trade_returns_series(trades_df):
    """F7 (audit) — daily portfolio returns from an explicit trade ledger.

    The old compute_metrics computed cumulative return by SUMMING per-trade
    returns and built a "daily" series by grouping a full multi-day trade
    return onto its post_date. Neither is a portfolio equity curve: summed
    returns aren't compounded, and a 5-day trade contributing its whole
    return to one date is not a daily return.

    This builder instead:
      1. allocates each trade's realized return evenly over the business
         days the position was actually held (entry_date..exit_date — real
         dates written by the engine, with a post_date+holding fallback for
         legacy frames),
      2. treats each day's portfolio return as the equal-weighted average of
         the open trades' daily allocations (equal notional per position,
         which respects simultaneous positions without inventing size data),
      3. produces a daily business-day series that callers compound and
         annualise (sqrt(252)) via safe_sharpe.

    Equal allocation is an explicit linear-accrual assumption (not an
    intrabar price path); it preserves each trade's total P&L across its
    real holding dates while spreading exposure uniformly across them.
    """
    if trades_df is None or len(trades_df) == 0:
        return pd.Series(dtype=float)

    contributions: dict = {}
    for _idx, t in trades_df.iterrows():
        try:
            trade_ret = float(t.get("return"))
        except (TypeError, ValueError):
            trade_ret = 0.0
        if np.isnan(trade_ret):
            trade_ret = 0.0
        entry_date, exit_date = _trade_window_dates(t)
        if pd.isna(entry_date) or pd.isna(exit_date):
            continue
        if exit_date < entry_date:
            continue
        held_days = max(1, bc.business_day_count(entry_date, exit_date))
        daily_r = trade_ret / held_days
        for day in bc.date_range(entry_date, exit_date):
            contributions.setdefault(pd.Timestamp(day), []).append(daily_r)

    if not contributions:
        return pd.Series(dtype=float)

    days = sorted(contributions)
    return pd.Series(
        [float(np.mean(contributions[d])) for d in days],
        index=pd.DatetimeIndex(days, name="date"),
        name="portfolio_return",
    )


def compute_metrics(trades_df):
    """(cumulative_return, daily Sharpe) from the F7 equity curve.

    Cumulative return is COMPOUNDED from the daily portfolio return series
    (prod(1+r) − 1), not a naive sum of trade returns. An explicit equity
    curve from positions and intraday cash is not recoverable at the
    trade-summary layer (no position sizing is recorded); the equal-notional
    daily allocation above is the documented, tested approximation, and the
    tearsheet/SPA series now share this exact series.
    """
    if len(trades_df) == 0:
        return 0.0, 0.0
    from src.backtest.metrics import safe_sharpe

    daily_rets = trade_returns_series(trades_df)
    if daily_rets.empty:
        return 0.0, 0.0

    total_return = float(np.prod(1.0 + daily_rets.to_numpy()) - 1.0)
    sharpe = safe_sharpe(daily_rets, periods=252)
    return total_return, sharpe

def run_in_sample_test(posts_df, stock_dfs, spy_close):
    print(f"\n--- Running In-Sample Permutation Test ({NUM_PERMUTATIONS} runs) ---")
    posts_df = posts_df.copy()
    posts_df["post_date"] = pd.to_datetime(posts_df["post_date"])

    # Real run
    real_trades = rb.run_backtest(custom_posts_df=posts_df, stock_dfs_preloaded=stock_dfs, spy_close_preloaded=spy_close)
    real_ret, real_sharpe = compute_metrics(real_trades)

    # Calculate daily returns series for SPA test (F7 equity-curve series:
    # trade P&L allocated across its real holding days, not lumped on
    # post_date)
    is_real_ret_series = None
    spy_ret_series = None
    if len(real_trades) > 0:
        is_real_ret_series = trade_returns_series(real_trades)

        # Get spy returns for the same dates
        spy_rets = spy_close.pct_change().fillna(0)
        spy_ret_series = spy_rets.reindex(is_real_ret_series.index).fillna(0)
    else:
        is_real_ret_series = pd.Series(dtype=float)
        spy_ret_series = pd.Series(dtype=float)

    print(f"Real In-Sample -> Return: {real_ret*100:.2f}%, Sharpe: {real_sharpe:.2f}")

    permuted_rets = []
    permuted_sharpes = []

    # Identify eligible dates per ticker — supports both DatetimeIndex and Date/date column (RangeIndex case)
    eligible_dates_per_ticker = {}
    for ticker, df in stock_dfs.items():
        if isinstance(df.index, pd.DatetimeIndex):
            eligible_dates_per_ticker[ticker] = df.index.tolist()
        elif "Date" in df.columns:
            eligible_dates_per_ticker[ticker] = pd.to_datetime(df["Date"]).tolist()
        elif "date" in df.columns:
            eligible_dates_per_ticker[ticker] = pd.to_datetime(df["date"]).tolist()
        else:
            eligible_dates_per_ticker[ticker] = df.index.tolist()

    # Max eligible-date count across tickers — bounds the shared circular offset.
    _max_cal_len = max((len(d) for d in eligible_dates_per_ticker.values() if d), default=0)

    for i in tqdm(range(NUM_PERMUTATIONS), desc="In-Sample Permutations"):
        shuffled_posts = posts_df.copy()

        # Circular-shift null (Masters 2018): an IID resample of signal dates
        # (np.random.choice(..., replace=True)) destroys volatility clustering
        # and cross-sectional covariance, making the null artificially easy to
        # beat. Instead shift every signal date by ONE common random offset,
        # wrapping circularly around each ticker's sorted eligible calendar.
        # The SAME offset is applied to all tickers (never shuffled per ticker
        # independently), so signals that co-occurred in time still co-occur
        # after the shift and the temporal ordering/clustering of signals is
        # preserved.
        global_offset = int(np.random.randint(1, max(_max_cal_len, 2)))

        for ticker in shuffled_posts["ticker"].unique():
            if ticker not in eligible_dates_per_ticker:
                continue
            mask = shuffled_posts["ticker"] == ticker
            dates = np.sort(
                pd.to_datetime(eligible_dates_per_ticker[ticker]).to_numpy(dtype="datetime64[ns]")
            )
            if dates.size == 0:
                continue
            n_dates = dates.size
            post_vals = pd.to_datetime(shuffled_posts.loc[mask, "post_date"]).to_numpy(
                dtype="datetime64[ns]"
            )
            pos = np.clip(np.searchsorted(dates, post_vals), 0, n_dates - 1)
            shifted_pos = (pos + global_offset) % n_dates
            shuffled_posts.loc[mask, "post_date"] = dates[shifted_pos]

        shuffled_trades = rb.run_backtest(custom_posts_df=shuffled_posts, stock_dfs_preloaded=stock_dfs, spy_close_preloaded=spy_close)
        p_ret, p_sharpe = compute_metrics(shuffled_trades)
        permuted_rets.append(p_ret)
        permuted_sharpes.append(p_sharpe)

    permuted_rets = np.array(permuted_rets)
    permuted_sharpes = np.array(permuted_sharpes)

    # P-value: fraction of permutations at least as extreme as real (beating
    # it on BOTH return and sharpe). F10 (audit): the empirical permutation
    # p-value must include the observed run in the tail count —
    # p = (k + 1) / (N + 1) — so a finite sample can never report exactly 0.
    beat_both = np.sum((permuted_rets >= real_ret) & (permuted_sharpes >= real_sharpe))
    p_value = (beat_both + 1) / (NUM_PERMUTATIONS + 1)
    print(f"In-Sample P-Value: {p_value:.4f}")

    return real_ret, real_sharpe, permuted_rets, permuted_sharpes, p_value, is_real_ret_series, spy_ret_series


DEFAULT_PARAM_GRID = {
    "holding_days": [3, 5, 7],
    "min_confluence_score": [2, 3],
}

# Purge buffer for the train/test boundary (audit F9): posts whose planned
# exit extends into the test window are dropped from the fitting set so the
# fit never consumes test-window price data (labels overlapping the boundary).
PURGE_SAFETY_HOLDING_DAYS = 7


def _planned_exit_date(post_date, holding_days):
    return pd.to_datetime(business_day_offset(post_date, holding_days + 1))


def _purged_train_slice(train_posts, window_end, holding_days):
    """Filter train posts whose trade window crosses the train/test boundary."""
    if train_posts is None or train_posts.empty:
        return train_posts
    exit_dates = train_posts["post_date"].map(lambda d: _planned_exit_date(d, holding_days))
    return train_posts[exit_dates <= pd.to_datetime(window_end)]


def _eval_param_cell(posts_slice, stock_dfs, spy_close, holding_days, min_confluence_score):
    """Evaluate one parameter cell; returns (total_return, sharpe) or None."""
    if posts_slice is None or posts_slice.empty:
        return None
    trades = run_backtest_with_params(
        posts_df=posts_slice,
        stock_dfs=stock_dfs,
        holding_days=holding_days,
        rsi_low=30,
        rsi_high=70,
        gk_vol_limit=1.20,
        min_confluence_score=min_confluence_score,
        spy_close_preloaded=spy_close,
        stop_loss_pct=0.0,
    )
    if trades is None or trades.empty:
        return None
    return compute_metrics(trades)


def _select_best_param_set(train_posts, window_end, stock_dfs, spy_close, param_grid):
    """F9: grid-search parameters using ONLY the training window.

    Returns (best_params | None, best_score). Best by cumulative return with
    Sharpe as the tie-breaker. Training posts are purged per grid cell so no
    test-window prices leak into the selection (purge/gap across boundary).
    """
    best_params = None
    best_score = (float("-inf"), float("-inf"))
    for holding_days in param_grid.get("holding_days", [5]):
        purged = _purged_train_slice(train_posts, window_end, holding_days)
        if purged is None or purged.empty:
            continue
        for min_confluence_score in param_grid.get("min_confluence_score", [5]):
            cell = _eval_param_cell(purged, stock_dfs, spy_close, holding_days, min_confluence_score)
            if cell is None:
                continue
            total_return, sharpe = cell
            better = total_return > best_score[0] or (
                total_return == best_score[0] and sharpe > best_score[1]
            )
            if better:
                best_params = {
                    "holding_days": holding_days,
                    "min_confluence_score": min_confluence_score,
                }
                best_score = (total_return, sharpe)
    return best_params, best_score


def _eval_frozen_params(test_posts, stock_dfs, spy_close, params):
    """F9: evaluate the FROZEN fit-window parameters on the unseen test slice."""
    if test_posts is None or test_posts.empty or params is None:
        return pd.DataFrame(columns=_EMPTY_TRADE_COLUMNS)
    trades = run_backtest_with_params(
        posts_df=test_posts,
        stock_dfs=stock_dfs,
        holding_days=params["holding_days"],
        rsi_low=30,
        rsi_high=70,
        gk_vol_limit=1.20,
        min_confluence_score=params["min_confluence_score"],
        spy_close_preloaded=spy_close,
        stop_loss_pct=0.0,
    )
    if trades is None:
        return pd.DataFrame(columns=_EMPTY_TRADE_COLUMNS)
    return trades


def _run_fit_window_series(windows, posts_df, stock_dfs, spy_close, param_grid):
    """Fit-on-train / evaluate-on-test per window (audit F9).

    For window i: fit params on window i-1's posts (purged), freeze them,
    then evaluate on window i's posts. Aggregates pooled out-of-sample
    trades across windows plus per-window OOS returns (None where a window
    had no fitable train data — e.g. the first window).
    """
    prev_window_by_start = {w[1]: w for w in windows}
    pooled_trades = []
    window_returns = []
    for w_start, w_end in windows:
        test_posts = posts_df[(posts_df["post_date"] >= w_start) & (posts_df["post_date"] < w_end)]
        prev = prev_window_by_start.get(w_start)
        if prev is None:
            window_returns.append(None)
            continue
        pt_start, pt_end = prev
        train_posts = posts_df[(posts_df["post_date"] >= pt_start) & (posts_df["post_date"] < pt_end)]
        best_params, _score = _select_best_param_set(train_posts, w_end, stock_dfs, spy_close, param_grid)
        if best_params is None:
            window_returns.append(None)
            continue
        frozen = dict(best_params)
        oos_trades = _eval_frozen_params(test_posts, stock_dfs, spy_close, frozen)
        pooled_trades.append(oos_trades)
        if len(oos_trades) == 0:
            window_returns.append(0.0)
        else:
            total_return, _sh = compute_metrics(oos_trades)
            window_returns.append(total_return)
    if pooled_trades and any(len(t) > 0 for t in pooled_trades):
        pooled = pd.concat([t for t in pooled_trades if len(t) > 0], ignore_index=True)
    else:
        pooled = pd.DataFrame(columns=_EMPTY_TRADE_COLUMNS)
    return pooled, window_returns


def run_walk_forward_test(posts_df, stock_dfs, spy_close, param_grid=None, num_permutations=None, window_days=90):
    """True fit-on-train / evaluate-on-test walk-forward (audit F9).

    Per window i: select parameters on window i-1's posts ONLY (grid search,
    purged so no post exits into the test window), freeze the winner, then
    evaluate it on window i's posts — OOS. Advances until post range ends and
    aggregates ONLY the out-of-sample results. A permutation null goes
    through the exact same fit-then-test machinery on date-shuffled posts,
    so permuted runs pay the same selection cost as the real one.

    Returns the same 7-tuple as before: (real_pooled_ret, real_pooled_sharpe,
    pooled_permuted_rets, pooled_permuted_sharpes, p_value, win_rate,
    n_windows).
    """
    if posts_df is None or posts_df.empty:
        return 0.0, 0.0, np.array([]), np.array([]), 1.0, 0.0, 0

    grid = dict(DEFAULT_PARAM_GRID) if param_grid is None else param_grid
    n_perms = NUM_PERMUTATIONS if num_permutations is None else int(num_permutations)

    print(f"\n--- Running Walk-Forward Fit-Then-Test Permutation Test ({n_perms} runs) ---")

    posts_df = posts_df.copy()
    posts_df["post_date"] = pd.to_datetime(posts_df["post_date"])
    posts_df = posts_df.sort_values("post_date").reset_index(drop=True)
    start_date = posts_df["post_date"].min()
    end_date = posts_df["post_date"].max()

    # Consecutive business-day windows, rolling forward
    windows = []
    current_start = start_date
    while current_start < end_date:
        window_end = pd.to_datetime(business_day_offset(current_start, window_days))
        windows.append((current_start, window_end))
        current_start = window_end

    print(f"Total rolling {window_days}-day windows: {len(windows)}")

    # Real walk-forward: fit on each window's predecessor, evaluate frozen on
    # the window, pool OOS trades across windows.
    real_oos_trades, real_window_rets = _run_fit_window_series(
        windows, posts_df, stock_dfs, spy_close, grid)
    real_pooled_ret, real_pooled_sharpe = compute_metrics(real_oos_trades)

    pooled_permuted_rets = []
    pooled_permuted_sharpes = []

    # Track permuted window returns per window for the win-rate comparison
    window_permuted_rets = {i: [] for i in range(len(windows))}

    for p in tqdm(range(n_perms), desc="Walk-Forward Fit-Then-Test Permutations"):
        shuffled_posts = posts_df.copy()

        # Circular-shift null (Masters 2018), matching the in-sample path above.
        # This previously used np.random.choice(..., replace=True) per ticker,
        # independently - the IID signal-date resample that the repo's strict
        # framework explicitly bans. It destroys volatility clustering and,
        # because each ticker was resampled separately, also destroyed the
        # cross-sectional covariance of signal dates, making the null
        # artificially easy to beat.
        #
        # Instead: for each window draw ONE offset and apply it to every ticker,
        # wrapping circularly around that ticker's trading dates inside the
        # window. Signal count per ticker is preserved (a shift is a bijection,
        # so it never duplicates or drops a signal) and signals that co-occurred
        # in time still co-occur after the shift.
        for wi, (w_start, w_end) in enumerate(windows):
            w_mask = (shuffled_posts["post_date"].notna()) & (shuffled_posts["post_date"] >= w_start) & (shuffled_posts["post_date"] < w_end)
            if not w_mask.any():
                continue

            window_offset: int | None = None

            for ticker in shuffled_posts.loc[w_mask, "ticker"].unique():
                if ticker not in stock_dfs:
                    continue
                t_mask = w_mask & (shuffled_posts["ticker"] == ticker)
                n_signals = int(t_mask.sum())
                if n_signals == 0:
                    continue

                _df = stock_dfs[ticker]
                if isinstance(_df.index, pd.DatetimeIndex):
                    t_dates = _df.index
                elif "Date" in _df.columns:
                    t_dates = pd.to_datetime(_df["Date"])
                elif "date" in _df.columns:
                    t_dates = pd.to_datetime(_df["date"])
                else:
                    t_dates = _df.index
                t_dates_in_w = np.sort(
                    pd.to_datetime(t_dates[(t_dates >= w_start) & (t_dates < w_end)]).to_numpy(
                        dtype="datetime64[ns]"
                    )
                )
                if len(t_dates_in_w) == 0:
                    continue

                # One offset per window, shared by every ticker, so the
                # cross-sectional timing structure survives the permutation.
                if window_offset is None:
                    window_offset = int(np.random.randint(1, max(len(t_dates_in_w), 2)))

                post_vals = pd.to_datetime(
                    shuffled_posts.loc[t_mask, "post_date"]
                ).to_numpy(dtype="datetime64[ns]")
                pos = np.clip(np.searchsorted(t_dates_in_w, post_vals), 0, len(t_dates_in_w) - 1)
                shifted_pos = (pos + window_offset) % len(t_dates_in_w)
                shuffled_posts.loc[t_mask, "post_date"] = t_dates_in_w[shifted_pos]

        # The permuted null goes through the SAME fit-then-test machinery
        permuted_oos_trades, permuted_window_rets = _run_fit_window_series(
            windows, shuffled_posts, stock_dfs, spy_close, grid)
        pr, ps = compute_metrics(permuted_oos_trades)
        pooled_permuted_rets.append(pr)
        pooled_permuted_sharpes.append(ps)

        for wi, wr in enumerate(permuted_window_rets):
            if wr is not None:
                window_permuted_rets[wi].append(wr)

    pooled_permuted_rets = np.array(pooled_permuted_rets)
    pooled_permuted_sharpes = np.array(pooled_permuted_sharpes)

    # F10 (audit): empirical permutation p-value includes the observation —
    # p = (k + 1) / (N + 1); never exactly zero.
    if len(pooled_permuted_rets) == 0:
        p_value = 1.0
    else:
        beat_both = np.sum(
            (pooled_permuted_rets >= real_pooled_ret) & (pooled_permuted_sharpes >= real_pooled_sharpe)
        )
        p_value = (beat_both + 1) / (len(pooled_permuted_rets) + 1)

    # Win rate: fraction of evaluable windows where real OOS return beats the
    # median permuted OOS return for that same window
    evaluable = [
        i for i in range(len(windows)) if real_window_rets[i] is not None and window_permuted_rets[i]
    ]
    windows_won = sum(
        1 for i in evaluable if real_window_rets[i] > np.median(window_permuted_rets[i])
    )
    win_rate = windows_won / len(evaluable) if evaluable else 0.0

    print(f"Walk-Forward Pooled P-Value: {p_value:.4f}")
    print(f"Windows Won vs Permuted Median: {windows_won}/{len(evaluable)} ({win_rate*100:.1f}%)")

    return real_pooled_ret, real_pooled_sharpe, pooled_permuted_rets, pooled_permuted_sharpes, p_value, win_rate, len(windows)


def main():
    posts_df, stock_dfs, spy_close = load_base_data()

    is_real_ret, _is_real_sharpe, is_p_rets, _is_p_sharpes, is_pval, is_real_ret_series, spy_ret_series = run_in_sample_test(posts_df, stock_dfs, spy_close)
    wf_real_ret, _wf_real_sharpe, wf_p_rets, _wf_p_sharpes, wf_pval, wf_win_rate, _num_windows = run_walk_forward_test(posts_df, stock_dfs, spy_close)

    # Hansen's SPA Test Execution
    try:
        from src.backtest.validators.statistical import StatisticalValidator
    except Exception as e:  # noqa: BLE001 - Catching Exception to fail gracefully
        print(f"StatisticalValidator unavailable (SPA test skipped): {e}")
        StatisticalValidator = None

    if len(is_real_ret_series) > 0 and len(spy_ret_series) > 0 and StatisticalValidator is not None:
        try:
            spa_result = StatisticalValidator.spa_test(is_real_ret_series.values, spy_ret_series.values)
            spa_pval = spa_result.get("p_value", 1.0)
        except Exception as e:  # noqa: BLE001 - Catching Exception to fail gracefully
            print(f"Hansen's SPA test failed: {e}")
            spa_pval = 1.0
    else:
        spa_pval = 1.0

    print(f"Hansen's SPA P-value (In-Sample): {spa_pval:.4f}")

    # Plotting
    _fig, axes = plt.subplots(1, 2, figsize=(14, 6))

    # In-Sample Plot
    axes[0].hist(is_p_rets * 100, bins=30, color='skyblue', alpha=0.7, edgecolor='black', label="Permuted Returns")
    axes[0].axvline(is_real_ret * 100, color='red', linestyle='dashed', linewidth=2, label=f"Real Return ({is_real_ret*100:.2f}%)")
    axes[0].set_title(f"In-Sample Permutation Test\nP-value: {is_pval:.4f}", fontweight="bold")
    axes[0].set_xlabel("Total Return (%)")
    axes[0].set_ylabel("Frequency")
    axes[0].legend()

    # Walk-Forward Plot
    axes[1].hist(wf_p_rets * 100, bins=30, color='lightgreen', alpha=0.7, edgecolor='black', label="Permuted Returns")
    axes[1].axvline(wf_real_ret * 100, color='red', linestyle='dashed', linewidth=2, label=f"Real Pooled Return ({wf_real_ret*100:.2f}%)")
    axes[1].set_title(f"Walk-Forward Permutation Test\nP-value: {wf_pval:.4f}\nWin Rate vs Median: {wf_win_rate*100:.1f}%", fontweight="bold")
    axes[1].set_xlabel("Total Pooled Return (%)")
    axes[1].set_ylabel("Frequency")
    axes[1].legend()

    plt.tight_layout()
    plt.savefig("permutation_histogram.png", dpi=300)
    print("Histogram saved as permutation_histogram.png")

    print("\n" + "="*50)
    print("VALIDATION SUMMARY")
    print("="*50)
    print(f"In-Sample P-value: {is_pval:.4f}")
    print(f"Walk-Forward P-value: {wf_pval:.4f}")

    if is_pval > 0.01 or wf_pval > 0.05:
        print("\nCONCLUSION: this strategy has not demonstrated it beats random noise.")
    else:
        print("\nCONCLUSION: Strategy passed validation thresholds.")

    try:
        import os
        from datetime import datetime

        import numpy as np
        import pandas as pd
        import quantstats as qs

        real_trades = TEARSHEET_ENGINE.run_backtest(custom_posts_df=posts_df, stock_dfs_preloaded=stock_dfs, spy_close_preloaded=spy_close)
        if len(real_trades) > 0:
            # F7: daily portfolio returns from the shared equity-curve model,
            # not a post_date grouping of whole trade returns
            returns_series = trade_returns_series(real_trades)

            os.makedirs("docs/reports", exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")  # noqa: DTZ005 - Timezone not critical for this usage
            report_path = f"docs/reports/strategy-{timestamp}.html"
            qs.reports.html(returns_series, output=report_path)
            print(f"Tearsheet saved to: {report_path}")

            # Calculate extra metrics: VaR, CVaR, Max DD Duration
            confidence_level = 0.95
            var_95 = np.percentile(returns_series, (1 - confidence_level) * 100)
            cvar_95 = returns_series[returns_series <= var_95].mean()

            var_99 = np.percentile(returns_series, (1 - 0.99) * 100)

            try:
                dd_info = qs.stats.drawdown_details(returns_series)
                max_dd_duration = dd_info['days'].max() if not dd_info.empty else 0
            except Exception as e:  # noqa: BLE001 - Catching Exception to fail gracefully
                logger.warning(f"Error computing drawdown for WFO fold: {e}")
                max_dd_duration = 0

            metrics = {
                "var_95": float(var_95),
                "var_99": float(var_99),
                "cvar_95": float(cvar_95),
                "max_dd_duration": int(max_dd_duration)
            }

            print(f"Additional Metrics - VaR(95): {var_95*100:.2f}%, VaR(99): {var_99*100:.2f}%, CVaR(95): {cvar_95*100:.2f}%, Max DD Duration: {max_dd_duration} days")

            import json
            if os.path.exists("docs/data/backtest_report.json"):
                with open("docs/data/backtest_report.json", "r") as f:
                    rep = json.load(f)
                if "portfolio_summary" in rep:
                    rep["portfolio_summary"].update(metrics)
                with open("docs/data/backtest_report.json", "w") as f:
                    json.dump(rep, f, indent=2)

    except ImportError:
        print("QuantStats not installed, skipping tear sheet generation.")
    except Exception as e:  # noqa: BLE001 - Catching Exception to fail gracefully
        print(f"QuantStats tear sheet generation failed: {e}")

if __name__ == "__main__":
    np.random.seed(42)  # reproducible permutation draws
    main()
