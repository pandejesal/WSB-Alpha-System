"""F7 (audit) — equity-curve-based portfolio metrics.

compute_metrics must build a daily portfolio return series from each
trade's real holding window (positions + overlap aware), compound it into a
cumulative return, and derive Sharpe from that daily series — not sum trade
returns and lump whole multi-day trades onto post_date.
"""
import numpy as np
import pandas as pd
import pytest

from src.backtest.validation import (
    compute_metrics,
    trade_returns_series,
)


def _row(post_date, ret, holding_days, entry_date=None, exit_date=None):
    return {
        "post_date": pd.Timestamp(post_date),
        "ticker": "TEST",
        "sentiment_score": 1.0,
        "entry_price": 100.0,
        "exit_price": 100.0 * (1 + ret),
        "return": ret,
        "holding_days": holding_days,
        "regime": "NEUTRAL",
        "spy_return": 0.0,
        "excess_return": 0.0,
        "entry_date": entry_date,
        "exit_date": exit_date,
        "partial_hold": False,
        "exit_type": "time_based",
        "benchmark_aligned": False,
        "holding_days_actual": holding_days,
    }


def test_empty_trades_metric():
    assert compute_metrics(pd.DataFrame()) == (0.0, 0.0)
    assert trade_returns_series(pd.DataFrame()).empty


def test_single_trade_daily_allocation_known_answer():
    # +2% realized over a 2-business-day hold (Mon->Tue): each day carries
    # half the trade return. Compounded total of 1% per day is 1.01^2 - 1
    # (=2.01%), not the naive 2.00% sum — the equity curve compounds.
    trades = pd.DataFrame([
        _row("2026-01-05", 0.02, 2, entry_date="2026-01-05", exit_date="2026-01-06")
    ])
    daily = trade_returns_series(trades)
    assert list(daily.index) == [pd.Timestamp("2026-01-05"), pd.Timestamp("2026-01-06")]
    assert daily.iloc[0] == pytest.approx(0.01)
    assert daily.iloc[1] == pytest.approx(0.01)

    total, sharpe = compute_metrics(trades)
    assert total == pytest.approx(1.01 ** 2 - 1)
    # constant daily returns: zero variance guard -> documented 0.0

    assert sharpe == pytest.approx(0.0)


def test_multi_day_trade_not_lumped_on_post_date():
    # Regression for audit F7: a two-day trade must contribute on BOTH held
    # days, not contribute its entire return once on post_date.
    trades = pd.DataFrame([
        _row("2026-01-05", 0.02, 2, entry_date="2026-01-05", exit_date="2026-01-06"),
        _row("2026-01-05", 0.02, 2, entry_date="2026-01-05", exit_date="2026-01-06"),
    ])
    daily = trade_returns_series(trades)
    # Old grouping produced a single day accumulating 4%; now 2 days of the
    # equal-weighted pair contribution
    assert len(daily) == 2
    assert daily.max() == pytest.approx(0.01)


def test_overlapping_trades_equal_weight_detection():
    # Trade A: +4% over Mon-Tue (2%/day). Trade B: +10% over Tue-Wed
    # (5%/day). Day1: A alone -> 2%. Day2: mean(2%, 5%) = 3.5%.
    # Day3: B alone -> 5%. Compounded: 1.02*1.035*1.05 - 1.
    trades = pd.DataFrame([
        _row("2026-01-05", 0.04, 2, entry_date="2026-01-05", exit_date="2026-01-06"),
        _row("2026-01-06", 0.10, 2, entry_date="2026-01-06", exit_date="2026-01-07"),
    ])
    daily = trade_returns_series(trades)
    assert list(daily.values) == pytest.approx([0.02, 0.035, 0.05])
    total, _ = compute_metrics(trades)
    assert total == pytest.approx(1.02 * 1.035 * 1.05 - 1)


def test_weekend_gap_is_bridge_gap_not_missing_day():
    # A trade entered Thursday and exited Monday must allocate across the
    # three business days without inventing a Saturday/Sunday return.
    trades = pd.DataFrame([
        _row("2026-01-08", 0.06, 2, entry_date="2026-01-08", exit_date="2026-01-12")
    ])
    daily = trade_returns_series(trades)
    # Thu 01-08, Fri 01-09, Mon 01-12 (weekend skipped) -> 3 days of 6%/3
    assert list(daily.index) == [
        pd.Timestamp("2026-01-08"), pd.Timestamp("2026-01-09"), pd.Timestamp("2026-01-12"),
    ]
    assert np.allclose(daily.values, [0.06 / 3] * 3, rtol=1e-12)


def test_legacy_rows_fallback_to_post_date_window():
    # Rows without entry_date/exit_date (older artifacts) fall back to
    # post_date + business-day offsets. NOTE the engine's holding semantics:
    # exit_iloc = entry_iloc + holding_days, so the position spans
    # holding_days + 1 business dates (both endpoints included): a Friday
    # post (01-09) with 5-day hold enters Mon 01-12 and exits Mon 01-19 ->
    # 6 held dates.
    trades = pd.DataFrame([_row("2026-01-09", 0.05, 5)])
    daily = trade_returns_series(trades)
    assert len(daily) == 6
    assert np.allclose(daily.values, [0.05 / 6] * 6, rtol=1e-12)
    total, _ = compute_metrics(trades)
    assert total == pytest.approx((1 + 0.05 / 6) ** 6 - 1)


def test_allocation_preserves_per_trade_total():
    # Internal consistency: a single trade's own daily allocations sum to
    # the trade's realized return (here -8% over 4 business days).
    trades = pd.DataFrame([
        _row("2026-01-06", -0.08, 4, entry_date="2026-01-06", exit_date="2026-01-09"),
    ])
    daily = trade_returns_series(trades)
    assert not daily.empty
    # Tue-Fri are 4 business days in Jan 2026
    assert daily.sum() == pytest.approx(-0.08)
