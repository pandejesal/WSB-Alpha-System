"""Tests for src.backtest.breakeven.breakeven_bps (break-even-bps metric)."""

import numpy as np
import pandas as pd
import pytest

from src.backtest.breakeven import attach_breakeven_info, breakeven_bps


def test_known_answer_edge_per_trade():
    """Synthetic +10 bps/trade edge -> breakeven ~= 10 bps."""
    n = 250
    turnover = np.ones(n)  # one full unit of equity traded per bar
    gross = np.full(n, 10.0 / 10000.0)  # +10 bps of equity per bar pre-cost
    assert breakeven_bps(gross, turnover) == pytest.approx(10.0)


def test_zero_turnover_returns_none():
    """Buy-and-hold with no trades has no per-trade breakeven."""
    gross = [0.001, 0.002, -0.0005, 0.001]
    assert breakeven_bps(gross, [0.0, 0.0, 0.0, 0.0]) is None
    assert breakeven_bps(gross, []) is None
    assert breakeven_bps([], [0.1, 0.2]) is None


def test_losing_strategy_returns_none():
    """Negative total gross -> no edge at any cost."""
    gross = [-0.001, -0.002, 0.0005, -0.001]
    turnover = [0.5, 0.5, 0.5, 0.5]
    assert breakeven_bps(gross, turnover) is None
    # exactly-flat gross is also no edge
    assert breakeven_bps([0.0, 0.0, 0.0], [0.5, 0.5, 0.5]) is None


def test_turnover_scaling_halves_breakeven():
    """Doubling turnover at fixed gross profit halves breakeven (invariance)."""
    gross = [0.004, 0.002, 0.006, -0.002]  # total +0.010
    base_turn = [0.5, 0.5, 0.5, 0.5]  # total 2.0 -> 50 bps
    dbl_turn = [1.0, 1.0, 1.0, 1.0]  # total 4.0 -> 25 bps
    assert breakeven_bps(gross, base_turn) == pytest.approx(50.0)
    assert breakeven_bps(gross, dbl_turn) == pytest.approx(25.0)


def test_input_types_and_nan_equivalence():
    """Lists, Series, and NaN-as-zero all agree."""
    gross = pd.Series([0.001, float("nan"), 0.002, 0.001])
    turn = pd.Series([0.5, 0.5, 0.0, 0.5])
    expected = (0.001 + 0.0 + 0.002 + 0.001) / 1.5 * 10000.0
    assert breakeven_bps(gross, turn) == pytest.approx(expected)
    assert breakeven_bps(list(gross), list(turn)) == pytest.approx(expected)


def test_length_mismatch_raises():
    """Mismatched series are a caller bug -- loud, not silent."""
    with pytest.raises(ValueError):
        breakeven_bps([0.01, 0.02], [0.5])


def test_attach_helper_is_nonmutating_and_informational():
    """attach_breakeven_info copies, never mutates, never raises."""
    rec = {"id": "demo", "sharpe": 1.2}
    out = attach_breakeven_info(rec, [0.01, 0.01], [1.0, 1.0])
    assert out["breakeven_bps"] == pytest.approx(100.0)
    assert "breakeven_bps" not in rec  # input untouched
    assert out["sharpe"] == 1.2  # existing fields unchanged
    # bad inputs -> None, still no raise
    out2 = attach_breakeven_info(rec, [0.01], [1.0, 1.0])
    assert out2["breakeven_bps"] is None
