import numpy as np
import pandas as pd

from src.backtest.adaptive_tp import AdaptiveTPSelector
from src.backtest.choppiness_filter import ChoppinessFilter
from src.gs_compat.calendar import business_day_offset
from src.research.strategy_decision_trace import DecisionTrace
from src.risk.fred_macro_provider import FredMacroProvider


def classify_sentiment_signal(score):
    """F6 (audit) — 4-state sentiment signal classification.

    Returns
    -------
    +1 : strictly positive sentiment (long signal)
    -1 : strictly negative sentiment (short signal)
     0 : neutral score (exactly 0) or missing/invalid value -> NO TRADE

    Missing/invalid covers NaN, None, booleans, and non-numeric strings.
    The old logic (`direction = 1 if sentiment_score > 0 else -1`) silently
    turned neutral/missing scores into shorts, which systematically skewed
    exposure whenever sentiment data was unavailable. A neutral or missing
    value is a no-trade unless some separately validated rule deliberately
    trades it; the test suite covers all four states.
    """
    if isinstance(score, bool):
        return 0
    try:
        value = float(score)
    except (TypeError, ValueError):
        return 0
    if np.isnan(value):
        return 0
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0


def run_backtest_with_params(posts_df, stock_dfs, holding_days, rsi_low, rsi_high, gk_vol_limit, min_confluence_score, spy_close_preloaded=None, stop_loss_pct=0.0, choppiness_filter=False, adaptive_tp=False, decision_trace=False, spy_open_preloaded=None):
    """Run backtest with specific parameter combination, with honest entry/exit rules."""
    if posts_df is None or posts_df.empty:
        return pd.DataFrame(columns=['post_date', 'ticker', 'sentiment_score', 'entry_price', 'exit_price', 'return', 'holding_days', 'regime', 'spy_return', 'excess_return', 'entry_date', 'exit_date', 'partial_hold', 'exit_type', 'benchmark_aligned', 'holding_days_actual'])

    filtered_posts = posts_df.copy()
    results = []

    # Real regime classification from FRED macro data (fails closed to NEUTRAL
    # when the API key is missing or data is unavailable)
    macro_provider = FredMacroProvider()
    historical_regimes = macro_provider.get_historical_regimes()

    # Pre-normalize per-ticker frames and date arrays once (semantics-preserving
    # speedup: replaces a full-frame boolean mask per post with np.searchsorted)
    ticker_frames = {}
    ticker_date_arrays = {}
    for ticker, df in stock_dfs.items():
        if df is None or df.empty:
            continue
        d = df
        if "Date" not in d.columns:
            d = d.reset_index()
            if "Date" not in d.columns and "Datetime" in d.columns:
                d = d.rename(columns={"Datetime": "Date"})
            # If index was unnamed, reset_index creates 'index' column - rename to 'Date'
            if "Date" not in d.columns and "index" in d.columns:
                d = d.rename(columns={"index": "Date"})
        if "Date" not in d.columns:
            continue
        if not pd.api.types.is_datetime64_any_dtype(d["Date"]):
            d["Date"] = pd.to_datetime(d["Date"])
        ticker_frames[ticker] = d
        ticker_date_arrays[ticker] = d["Date"].to_numpy()

    for idx, row in filtered_posts.iterrows():
        # Dynamic historical regime lookup
        post_date_str = pd.to_datetime(row["post_date"]).strftime("%Y-%m-%d")
        regime_label = historical_regimes.get(post_date_str, "NEUTRAL")
        post_date = row["post_date"]
        ticker = row["ticker"]
        sentiment_score = row.get("sentiment_score", np.nan)

        # F6 (audit): explicit 4-state sentiment policy. Neutral or
        # missing/invalid sentiment is a NO-TRADE — it must not become a
        # short. Only strictly positive/negative scores get a direction.
        direction = classify_sentiment_signal(sentiment_score)
        if direction == 0:
            continue

        if ticker not in ticker_frames:
            continue
        df = ticker_frames[ticker]

        exec_date = pd.to_datetime(business_day_offset(post_date, 1))
        exec_date = exec_date.normalize()

        pos = int(np.searchsorted(ticker_date_arrays[ticker], np.datetime64(exec_date)))
        if pos >= len(df):
            continue

        entry_iloc = pos

        # Lookahead Fix: compute decision indicators using the last closed bar
        # before the entry bar
        decision_iloc = entry_iloc - 1
        if decision_iloc < 0:
            continue

        decision_idx = df.index[decision_iloc]

        # GK Vol shield (evaluated on t-1)
        if "GK_Vol" in df.columns and df.loc[decision_idx, "GK_Vol"] >= gk_vol_limit:
            continue

        # RSI filter (evaluated on t-1)
        rsi_val = df.loc[decision_idx, "RSI_14"] if "RSI_14" in df.columns else 50
        if not (rsi_low < rsi_val < rsi_high):
            continue

        # Confluence check (evaluated on t-1)
        ha_close = df.loc[decision_idx, "HA_Close"] if "HA_Close" in df.columns else df.loc[decision_idx, "Close"]
        ha_open = df.loc[decision_idx, "HA_Open"] if "HA_Open" in df.columns else df.loc[decision_idx, "Close"]
        macd_hist = df.loc[decision_idx, "MACD_Hist"] if "MACD_Hist" in df.columns else 0
        close = df.loc[decision_idx, "Close"]
        bb_lower = df.loc[decision_idx, "BB_Lower"] if "BB_Lower" in df.columns else close * 0.95
        bb_upper = df.loc[decision_idx, "BB_Upper"] if "BB_Upper" in df.columns else close * 1.05
        ema_20 = df.loc[decision_idx, "EMA_20"] if "EMA_20" in df.columns else close

        # Confluence validates the direction subset only: bullish evidence
        # for longs, bearish evidence for shorts (driven by `direction`,
        # not by `sentiment_score > 0`).
        if direction == 1:
            score = int(ha_close > ha_open) + int((close > ema_20) and (macd_hist > 0)) + int(30 < rsi_val < 70) + int(close > bb_lower)
        else:
            score = int(ha_close < ha_open) + int((close < ema_20) and (macd_hist < 0)) + int(30 < rsi_val < 70) + int(close < bb_upper)

        if score < min_confluence_score:
            continue

        # ATR Choppiness Filter (opt-in, LuxAlgo Universal Signal Backtester concept)
        if choppiness_filter:
            cf = ChoppinessFilter()
            if cf.is_choppy(decision_idx, df):
                continue  # suppress this entry during chop

        # Adaptive TP Selector (opt-in, LuxAlgo "Sign Post" concept)
        tp_selector = None
        if adaptive_tp:
            tp_selector = AdaptiveTPSelector(n_tp_levels=3, lookback_days=20)

        # Decision Trace (opt-in, LuxAlgo "Sign Post" textual equivalent)
        trace = None
        if decision_trace:
            trace = DecisionTrace(strategy_id="backtest")

        # Fill at Open of the entry bar
        entry_idx = df.index[entry_iloc]
        entry_price = df.loc[entry_idx, "Open"]

        # ATR slippage (evaluated on t-1 for the entry)
        atr_val = df.loc[decision_idx, "ATR_14"] if "ATR_14" in df.columns else entry_price * 0.02
        raw_slippage = atr_val * 0.05
        min_slip = entry_price * 0.001
        max_slip = entry_price * 0.025
        slippage = max(min_slip, min(raw_slippage, max_slip))

        actual_entry = entry_price + (slippage * direction)

        exit_iloc = entry_iloc + holding_days
        # F8 (audit): end-of-data trades must be explicit — a position that
        # cannot be held for the full window is flagged instead of silently
        # evaluated over a shorter period.
        partial_hold = exit_iloc >= len(df)
        if partial_hold:
            exit_iloc = len(df) - 1

        exit_idx = df.index[exit_iloc]

        # Exit at Close of the exit bar (time-based), with an INDEPENDENT
        # exit-side slippage model (F8): ATR measured at the exit bar, not
        # the entry bar's slippage reused. Sign convention keeps both sides
        # pessimistic: longs sell below (−slip), shorts cover above (−slip*−1).
        exit_price = df.loc[exit_idx, "Close"]
        exit_atr = df.loc[exit_idx, "ATR_14"] if "ATR_14" in df.columns else exit_price * 0.02
        raw_exit_slip = exit_atr * 0.05
        exit_slippage = max(exit_price * 0.001, min(raw_exit_slip, exit_price * 0.025))
        actual_exit = exit_price - (exit_slippage * direction)
        trade_ret = (actual_exit - actual_entry) / actual_entry * direction
        exit_type = "time_based"

        # Opt-in stop loss logic via High/Low intraday breach
        is_stop_out = False
        if stop_loss_pct > 0.0:
            stop_price = actual_entry * (1.0 - stop_loss_pct) if direction == 1 else actual_entry * (1.0 + stop_loss_pct)
            for h_idx in range(entry_iloc, exit_iloc + 1):
                h_date = df.index[h_idx]
                h_low = df.loc[h_date, "Low"]
                h_high = df.loc[h_date, "High"]

                is_breached = direction == 1 and h_low <= stop_price or direction == -1 and h_high >= stop_price
                if not is_breached:
                    continue

                is_stop_out = True
                exit_type = "stop_loss"
                exit_idx = h_date
                # F8 gap-through-stop fill model: if the bar OPENED beyond
                # the stop (long: opened below it; short: opened above it),
                # the resting stop becomes a market order at that bar's open.
                # Assuming the exact stop price filled would be optimistic.
                h_open = df.loc[h_date, "Open"]
                stop_fill = min(stop_price, h_open) if direction == 1 else max(stop_price, h_open)
                # A stop-market order still pays independent exit slippage.
                actual_exit = stop_fill - (exit_slippage * direction)
                trade_ret = (actual_exit - actual_entry) / actual_entry * direction
                break

        actual_exec_date = df.loc[entry_idx, "Date"]
        exit_date_str = df.loc[exit_idx, "Date"]

        # SPY benchmark (F8): align the benchmark interval to the trade's.
        # The trade spans entry-bar open (slippage-adjusted) -> exit-bar
        # close; when SPY opens are supplied the benchmark spans SPY open on
        # the entry date -> SPY close on the exit date — the same interval.
        # Without SPY opens we fall back to close-to-close and the row is
        # flagged benchmark_aligned=False so downstream knows the comparison
        # interval differs from the trade return's interval.
        spy_ret = 0.0
        benchmark_aligned = False
        if spy_open_preloaded is not None and spy_close_preloaded is not None:
            spy_start = spy_open_preloaded.get(actual_exec_date)
            spy_end = spy_close_preloaded.get(exit_date_str)
            if spy_start is not None and spy_end is not None:
                spy_ret = (spy_end - spy_start) / spy_start * direction
                benchmark_aligned = True
        elif spy_close_preloaded is not None:
            spy_start = spy_close_preloaded.get(actual_exec_date)
            spy_end = spy_close_preloaded.get(exit_date_str)
            if spy_start is not None and spy_end is not None:
                spy_ret = (spy_end - spy_start) / spy_start * direction

        excess_return = trade_ret - spy_ret

        # Decision Trace logging (entry)
        if decision_trace and trace is not None:
            entry_reason = {
                "confluence_score": score,
                "rsi_val": rsi_val,
                "ha_close_gt_ha_open": ha_close > ha_open if direction == 1 else ha_close < ha_open,
                "close_gt_ema20_macd": (close > ema_20 and macd_hist > 0) if direction == 1 else (close < ema_20 and macd_hist < 0),
                "rsi_30_70": 30 < rsi_val < 70,
                "close_vs_bb": close > bb_lower if direction == 1 else close < bb_upper,
            }
            # Pass the actual date from the dataframe
            trace.log_entry(df["Date"].iloc[decision_iloc], ticker, entry_reason)

        holding_days_actual = int(max(0, exit_iloc - entry_iloc))

        # Decision Trace logging (exit)
        if decision_trace and trace is not None:
            exit_reason = {
                "trade_return": trade_ret,
                "spy_return": spy_ret,
                "excess_return": excess_return,
                "exit_type": exit_type,
                "partial_hold": partial_hold,
                "holding_days": holding_days,
                "holding_days_actual": holding_days_actual,
            }
            trace.log_exit(df.loc[exit_idx, "Date"], ticker, exit_reason)

        # Record adaptive TP outcome if enabled
        if adaptive_tp and tp_selector is not None:
            # For simplicity, record the default exit (holding_days) as TP0
            # In a full implementation, you'd track which TP level triggered
            tp_selector.record_outcome(0, trade_ret > 0)

        results.append({
            "post_date": post_date,
            "ticker": ticker,
            "sentiment_score": sentiment_score,
            "entry_price": actual_entry,
            "exit_price": actual_exit,
            "return": trade_ret,
            "holding_days": holding_days,
            "regime": regime_label,
            "spy_return": spy_ret,
            "excess_return": excess_return,
            "entry_date": actual_exec_date,
            "exit_date": exit_date_str,
            "partial_hold": partial_hold,
            "exit_type": exit_type,
            "benchmark_aligned": benchmark_aligned,
            "holding_days_actual": holding_days_actual,
        })

    # Save decision traces if enabled
    if decision_trace and trace is not None:
        trace.save()

    return pd.DataFrame(results)


def run_backtest(custom_posts_df=None, stock_dfs_preloaded=None, spy_close_preloaded=None, spy_open_preloaded=None):
    """
    Wrapper for the real backtest logic to match the validation.py interface.
    spy_open_preloaded (optional) enables F8 benchmark interval alignment
    (SPY entry-day open -> exit-day close, matching the trade span).
    """
    if custom_posts_df is None or stock_dfs_preloaded is None or spy_close_preloaded is None:
        raise ValueError("run_backtest requires custom_posts_df, stock_dfs_preloaded, and spy_close_preloaded to be provided.")

    return run_backtest_with_params(
        custom_posts_df,
        stock_dfs_preloaded,
        holding_days=5,
        rsi_low=30,
        rsi_high=70,
        gk_vol_limit=1.20,
        min_confluence_score=3,
        spy_close_preloaded=spy_close_preloaded,
        spy_open_preloaded=spy_open_preloaded,
        stop_loss_pct=0.0
    )