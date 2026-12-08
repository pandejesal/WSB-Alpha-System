"""F6 (audit) — 4-state sentiment policy.

Neutral or missing/invalid sentiment must NOT become a short direction.
A strictly positive score is +1, strictly negative is -1, neutral (0) and
missing (NaN/None/non-numeric) are NO-TRADE.
"""
import numpy as np
import pandas as pd
import pytest

from src.backtest.run_historic_backtest import (
    classify_sentiment_signal,
    run_backtest_with_params,
)
from src.gs_compat.calendar import business_day_offset


def _business_dates(n, start="2026-01-02"):
    return [business_day_offset(start, i) for i in range(n)]


def _fixture(n=10):
    """Simple trending frame with all indicator columns present."""
    dates = _business_dates(n)
    frame = pd.DataFrame({
        "Date": dates,
        "Open": np.linspace(10, 18, n),
        "High": np.linspace(10.5, 18.5, n),
        "Low": np.linspace(9.5, 17.5, n),
        "Close": np.linspace(10.2, 18.2, n),
        "RSI_14": [50] * n,
        "GK_Vol": [0.5] * n,
        "EMA_20": [10.0] * n,
        "MACD_Hist": [0.0] * n,
        "ATR_14": [1.0] * n,
    })
    # HA_* and BB_* absent on purpose -> engine falls back to Close/close*0.95
    return frame


_MISSING = object()


def _run(sentiment_value):
    posts = pd.DataFrame({
        "post_date": [_business_dates(1)[0]],
        "ticker": ["TEST"],
        "sentiment_score": [np.nan] if sentiment_value is _MISSING else [sentiment_value],
    })
    return run_backtest_with_params(
        posts_df=posts,
        stock_dfs={"TEST": _fixture()},
        holding_days=1,
        rsi_low=30,
        rsi_high=70,
        gk_vol_limit=1.2,
        min_confluence_score=0,
    )


@pytest.mark.parametrize("value,expected", [
    (0.75, 1),
    (-0.75, -1),
    (0.0, 0),
    (np.nan, 0),
    (None, 0),
    (True, 0),
    ("0.3", 1),
    ("-2.5", -1),
    ("not-a-number", 0),
    (float("nan"), 0),
])
def test_classify_sentiment_signal_four_states(value, expected):
    assert classify_sentiment_signal(value) == expected


def test_positive_sentiment_trades_long():
    trades = _run(1.0)
    assert len(trades) == 1
    # Fixture trends up: a long with pessimistic slippage still profits
    assert trades.iloc[0]["return"] > 0


def test_negative_sentiment_trades_short():
    positive = _run(1.0).iloc[0]
    negative = _run(-1.0).iloc[0]
    assert len(_run(-1.0)) == 1
    # For the same bar, a short's fill (sell) is worse: entry - slippage
    assert negative["entry_price"] < positive["entry_price"]


def test_neutral_sentiment_is_no_trade():
    trades = _run(0.0)
    assert len(trades) == 0


def test_missing_sentiment_is_no_trade():
    trades = _run(_MISSING)
    assert len(trades) == 0


def test_sentiment_column_absent_is_no_trade():
    dates = _business_dates(1)
    posts = pd.DataFrame({
        "post_date": dates,
        "ticker": ["TEST"],
    })
    trades = run_backtest_with_params(
        posts_df=posts,
        stock_dfs={"TEST": _fixture()},
        holding_days=1,
        rsi_low=30,
        rsi_high=70,
        gk_vol_limit=1.2,
        min_confluence_score=0,
    )
    assert len(trades) == 0
