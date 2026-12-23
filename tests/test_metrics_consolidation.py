"""Phase 4 C1 — canonical backtest metric helpers.

Known-answer tests for the single implementations in src/backtest/metrics.py
and for the modules that now delegate to them.
"""
import math

import numpy as np
import pandas as pd
import pytest

from src.backtest.metrics import max_drawdown, profit_factor, safe_sharpe


def test_max_drawdown_known_answer():
    # Equity path: 1 -> 1.1 -> 0.99 -> 1.089 ; peak 1.1, trough 0.99
    # drawdown = (0.99 - 1.1) / 1.1 = -0.1 exactly.
    returns = pd.Series([0.10, -0.10, 0.10])
    assert max_drawdown(returns) == pytest.approx(-0.1)


def test_max_drawdown_monotone_up_is_zero():
    assert max_drawdown(pd.Series([0.01, 0.02, 0.03])) == pytest.approx(0.0)


def test_max_drawdown_empty_and_nan():
    assert max_drawdown(pd.Series(dtype=float)) == 0.0
    # NaNs are treated as flat days, never as gaps in the curve
    dd = max_drawdown(pd.Series([0.1, np.nan, -0.2]))
    assert math.isfinite(dd) and dd < 0


def test_profit_factor_known_answer():
    returns = pd.Series([0.10, 0.05, -0.05, -0.025])
    # gross profit 0.15 / gross loss 0.075 = 2.0
    assert profit_factor(returns) == pytest.approx(2.0)


def test_profit_factor_no_losses_is_inf():
    assert profit_factor(pd.Series([0.1, 0.2])) == float("inf")
    # degenerate all-zero case preserved from the incubation implementation
    assert profit_factor(pd.Series([0.0, 0.0])) == float("inf")


def test_safe_sharpe_zero_variance_guard():
    assert safe_sharpe([1, 1, 1, 1]) == 0.0
    assert safe_sharpe([]) == 0.0


def test_safe_sharpe_matches_manual_formula():
    r = pd.Series([0.01, -0.005, 0.02, 0.0])
    expected = (r.mean() / r.std()) * np.sqrt(252)
    assert safe_sharpe(r) == pytest.approx(expected)


def test_qlib_topk_delegates_to_canonical_metrics():
    from src.backtest.qlib_topk import compute_metrics

    rets = pd.Series([0.01, -0.02, 0.03, 0.005])
    frame = pd.DataFrame({
        "portfolio_return": rets,
        "turnover": [0.1, 0.2, 0.1, 0.2],
    })
    m = compute_metrics(frame, periods_per_year=252)
    assert m["sharpe"] == pytest.approx(safe_sharpe(rets, periods=252))
    assert m["max_drawdown"] == pytest.approx(max_drawdown(rets))
    assert m["turnover"] == pytest.approx(0.15)
    # total return keeps the frame's long-standing convention (from eq[0])
    eq = (1 + rets).cumprod()
    assert m["total_return"] == pytest.approx(eq.iloc[-1] / eq.iloc[0] - 1)


def test_incubation_manager_delegates(tmp_path):
    from src.backtest.incubation_manager import StrategyStateManager

    mgr = StrategyStateManager(
        db_path=str(tmp_path / "inc.db"),
        state_file=str(tmp_path / "states.json"),
    )
    df = pd.DataFrame({"pnl_pct": [0.10, 0.05, -0.05, -0.025]})
    m = mgr.calculate_metrics(df)
    assert m["profit_factor"] == pytest.approx(2.0)
    assert m["max_drawdown"] == pytest.approx(max_drawdown(df["pnl_pct"]))
    assert m["trade_count"] == 4
    # empty frame keeps the documented zeros
    assert mgr.calculate_metrics(pd.DataFrame()) == {
        "profit_factor": 0.0, "max_drawdown": 0.0, "trade_count": 0,
    }


def test_self_learning_agent_delegates(tmp_path):
    from src.research.self_learning_agent import SelfOptimizer

    # calculate_metrics uses no instance state; bypass __init__ (it builds a
    # Gemini client and requires an API key) instead of faking credentials.
    agent = SelfOptimizer.__new__(SelfOptimizer)
    df = pd.DataFrame({"pnl_pct": [0.01, -0.02, 0.03, 0.005]})
    m = agent.calculate_metrics(df)
    trades_per_year = (len(df) / 30.0) * 252
    assert m["sharpe"] == pytest.approx(safe_sharpe(df["pnl_pct"], periods=trades_per_year))
    assert m["max_drawdown"] == pytest.approx(max_drawdown(df["pnl_pct"]))
    assert m["win_rate"] == pytest.approx(3 / 4)
