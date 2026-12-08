"""F8 (audit) — entry/exit assumption realism in run_historic_backtest.

Covers: gap-through-stop fills, independent exit-side slippage, explicit
partial-hold clamping at end-of-data, and SPY benchmark interval alignment.
"""
import numpy as np
import pandas as pd
import pytest

from src.backtest.run_historic_backtest import run_backtest_with_params
from src.gs_compat.calendar import business_day_offset


def _business_dates(n, start="2026-01-02"):
    return [business_day_offset(start, i) for i in range(n)]


def _fixture(opens=None, highs=None, lows=None, closes=None, atrs=None, n=14):
    if opens is not None:
        n = len(opens)
    dates = _business_dates(n)
    opens = opens if opens is not None else np.linspace(10, 23, n)
    closes = closes if closes is not None else [o + 0.2 for o in opens]
    lows = lows if lows is not None else [o - 0.5 for o in opens]
    highs = highs if highs is not None else [o + 0.5 for o in opens]
    atrs = atrs if atrs is not None else [1.0] * n
    return pd.DataFrame({
        "Date": dates,
        "Open": opens,
        "High": highs,
        "Low": lows,
        "Close": closes,
        "RSI_14": [50] * n,
        "GK_Vol": [0.5] * n,
        "EMA_20": [10.0] * n,
        "MACD_Hist": [0.0] * n,
        "ATR_14": atrs,
    })


def _run(frame, stop_loss_pct=0.0, post=None, spy_close=None, spy_open=None, holding_days=5):
    post = post if post is not None else _business_dates(2)[1]
    posts = pd.DataFrame({
        "post_date": [post],
        "ticker": ["TEST"],
        "sentiment_score": [1.0],
    })
    return run_backtest_with_params(
        posts_df=posts,
        stock_dfs={"TEST": frame},
        holding_days=holding_days,
        rsi_low=30,
        rsi_high=70,
        gk_vol_limit=1.2,
        min_confluence_score=0,
        stop_loss_pct=stop_loss_pct,
        spy_close_preloaded=spy_close,
        spy_open_preloaded=spy_open,
    )


def test_exit_slippage_independent_of_entry_atr():
    # Identical bars except the EXIT bar's ATR: entry slippage comes from
    # the entry bar, exit slippage from the exit bar (audit F8).
    entry_slip = 1.0 * 0.05  # ATR 1.0 * 0.05 within clamp bounds

    exits_low_atr = _run(_fixture())
    exits_high_atr = _run(_fixture(atrs=[1.0] * 7 + [2.0] * 7))

    t_low = exits_low_atr.iloc[0]
    t_high = exits_high_atr.iloc[0]
    assert t_low["exit_type"] == "time_based"
    # Bigger exit ATR -> bigger exit slip -> worse long return
    assert t_high["return"] < t_low["return"]
    # Difference equals the exit-slip delta over the (slippage-adjusted) entry
    expected_delta = (2.0 * 0.05 - entry_slip) / t_low["entry_price"]
    assert (t_low["return"] - t_high["return"]) == pytest.approx(expected_delta, rel=1e-6)


def test_gap_through_stop_fills_at_worse_open():
    # Long with 5% stop. On the bar after entry the stock OPENS 10% below
    # the stop: the stop becomes a market order at that open, worse than
    # the stop price itself.
    entry_open = 12.0  # opens built so entry bar = index 2 (Open 12)
    entry_slip = 1.0 * 0.05
    actual_entry = entry_open + entry_slip
    stop_price = actual_entry * 0.95

    opens = [10 + i for i in range(12)]
    opens[3] = stop_price * 0.90      # harsh gap-down open on the day after entry
    lows = [o - 0.5 for o in opens]
    lows[3] = stop_price * 0.995      # breach triggered that day

    frame = _fixture(opens=opens, lows=lows)
    trades = _run(frame, stop_loss_pct=0.05)

    assert len(trades) == 1
    t = trades.iloc[0]
    assert t["exit_type"] == "stop_loss"
    # Loss exceeds the nominal stop distance (gap worsened it)
    assert t["return"] < -0.05
    assert t["return"] == pytest.approx(
        (stop_price * 0.90 - (1.0 * 0.05) * 1 - actual_entry) / actual_entry,
        rel=1e-6,
    )


def test_stop_intrabar_touch_fills_at_stop():
    # Control: stop touched intrabar with the open ABOVE the stop -> fill
    # at the stop price, loss ~ stop distance (plus exit slippage).
    entry_open = 12.0
    entry_slip = 1.0 * 0.05
    actual_entry = entry_open + entry_slip
    stop_price = actual_entry * 0.95

    opens = [10 + i for i in range(12)]
    lows = [o - 0.5 for o in opens]
    lows[3] = stop_price * 0.995  # breach but the open stays above stop

    frame = _fixture(opens=opens, lows=lows)
    trades = _run(frame, stop_loss_pct=0.05)
    t = trades.iloc[0]
    assert t["exit_type"] == "stop_loss"
    nominal = (stop_price - actual_entry) / actual_entry
    assert nominal < -0.049
    assert t["return"] == pytest.approx(
        nominal - (1.0 * 0.05) / actual_entry, rel=1e-6
    )
    # and strictly better than the gap-through fill on the same stop level
    gap_opens = [10 + i for i in range(12)]
    gap_opens[3] = stop_price * 0.90
    gap_lows = [o - 0.3 for o in gap_opens]
    gap_trades = _run(_fixture(opens=gap_opens, lows=gap_lows), stop_loss_pct=0.05)
    assert t["return"] > gap_trades.iloc[0]["return"]


def test_partial_hold_flag_at_end_of_data():
    # Post 3 bars before the last row with holding_days=5: the trade cannot
    # be held for its full window -> clamped + flagged, not silently short.
    post = _business_dates(10)[-3]
    trades = _run(_fixture(n=12), holding_days=5, post=post)
    assert len(trades) == 1
    t = trades.iloc[0]
    assert bool(t["partial_hold"])
    assert t["exit_type"] == "time_based"
    assert t["holding_days_actual"] < t["holding_days"]


def test_full_hold_is_not_partial():
    post = _business_dates(12)[-9]
    trades = _run(_fixture(n=12), holding_days=2, post=post)
    t = trades.iloc[0]
    assert not bool(t["partial_hold"])
    assert t["holding_days_actual"] == t["holding_days"]


def test_benchmark_interval_alignment_with_spy_open():
    # F8: with SPY opens supplied the benchmark spans entry-day open ->
    # exit-day close, same interval as the trade; flagged aligned.
    # NOTE: the engine normalizes Date columns to Timestamps, so preloaded
    # benchmark maps must be keyed the same way.
    frame = _fixture()
    post = _business_dates(2)[1]
    dates = [pd.Timestamp(d) for d in _business_dates(12)]
    entry_date, exit_date = dates[2], dates[7]

    spy_close = {exit_date: 110.0}
    spy_open = {entry_date: 100.0}
    trades = _run(frame, post=post, spy_close=spy_close, spy_open=spy_open, holding_days=5)
    t = trades.iloc[0]
    assert bool(t["benchmark_aligned"])
    assert t["spy_return"] == pytest.approx(0.10)


def test_benchmark_fallback_close_to_close_flagged_unaligned():
    frame = _fixture()
    post = _business_dates(2)[1]
    dates = [pd.Timestamp(d) for d in _business_dates(12)]
    entry_date, exit_date = dates[2], dates[7]
    spy_close = {entry_date: 100.0, exit_date: 112.0}
    trades = _run(frame, post=post, spy_close=spy_close, holding_days=5)
    t = trades.iloc[0]
    assert not bool(t["benchmark_aligned"])
    assert t["spy_return"] == pytest.approx(0.12)
