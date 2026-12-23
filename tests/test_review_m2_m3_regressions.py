"""Regression tests from the 2026-12-21 branch review (M2, M3)."""
import numpy as np
import pandas as pd

from src.backtest.metrics import safe_sharpe
from src.ops.paper_analytics import monthly_pnl


def test_safe_sharpe_with_infinite_returns_is_zero_not_nan():
    # M2: std is NaN when the series contains inf; the old guard
    # (`std < 1e-12`) let NaN through and callers got NaN.
    result = safe_sharpe(pd.Series([1.0, np.inf, -1.0]))
    assert result == 0.0
    assert np.isfinite(result)


def test_monthly_pnl_skips_confirmed_fill_without_timestamp():
    # M3: month_key("") == "" and the old `mk is None` check bucketed the fill
    # into a phantom "" month that counted toward the paper GO verdict.
    doc = {
        "run_id": "test",
        "fills": [
            {
                "client_order_id": "c1",
                "sleeve_id": "s1",
                "status": "FILLED",
                "ticker": "SPY",
                "side": "sell",
                "qty": 1.0,
                "avg_px": 100.0,
                "fee": 0.0,
                "ts": "",
            }
        ],
    }
    assert monthly_pnl(doc) == {}
