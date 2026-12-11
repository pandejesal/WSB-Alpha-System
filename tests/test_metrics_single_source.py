"""Single-source pins for canonical metrics + costs (Phase-1 consolidation).

Hand-rolled mean/std*sqrt Sharpe annualizations bypassing
src/backtest/metrics.safe_sharpe caused the L013 bug class (x252 without
sqrt). These tests pin the consolidated sites to the canonical functions.
"""

import inspect
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.backtest import costs
from src.backtest.metrics import safe_sharpe, safe_sortino


def _synthetic_close(n=200, seed=7):
    rng = np.random.default_rng(seed)
    rets = rng.normal(0.0005, 0.01, size=n)
    closes = 100.0 * np.cumprod(1.0 + rets)
    idx = pd.date_range("2023-01-02", periods=n, freq="B")
    return pd.Series(closes, index=idx)


def test_safe_sharpe_known_values():
    s = pd.Series([0.01, -0.005, 0.02, 0.0, 0.005, -0.01, 0.015])
    expected = float(s.mean() / s.std() * np.sqrt(252))
    assert safe_sharpe(s) == pytest.approx(expected)
    assert safe_sharpe([0.01, 0.01, 0.01]) == 0.0  # near-zero/zero std guard
    assert safe_sharpe([0.01]) == 0.0  # len < 2 guard
    assert safe_sortino([0.01, 0.01, 0.01]) == 0.0


def test_canonical_engine_uses_safe_sharpe():
    from src.backtest.engines import canonical

    assert not hasattr(canonical, "_safe_sharpe"), "private _safe_sharpe must stay deleted"
    close = _synthetic_close(60)
    spy = _synthetic_close(60, seed=11)
    signal = pd.Series([1.0, 0.0] * 30, index=close.index)
    out = canonical.backtest(signal, close, spy)
    pos = signal.shift(1).fillna(0.0)
    strat = close.pct_change().fillna(0.0) * pos
    turnover = pos.diff().abs().fillna(pos.abs())
    net = strat - turnover * 0.0005
    assert out["sharpe"] == pytest.approx(safe_sharpe(net))


def test_lightweight_engine_no_handrolled_sharpe():
    import src.backtest.lightweight_engine as lightweight

    source = Path(lightweight.__file__).read_text(encoding="utf-8")
    assert "sqrt(252)" not in source
    assert "safe_sharpe" in source


def test_agentquant_sharpe_delegates():
    from src.evolution.agentquant_harness import _compute_sharpe

    src = inspect.getsource(_compute_sharpe)
    assert "safe_sharpe" in src
    assert "sqrt(252)" not in src
    rets = pd.Series([0.01, -0.02, 0.03, 0.0, 0.005])
    assert _compute_sharpe(rets) == pytest.approx(safe_sharpe(rets))
    assert _compute_sharpe(rets, annualize=False) == pytest.approx(safe_sharpe(rets, periods=1))


def _reference_tiered(close: pd.Series, family: str, commission: float) -> pd.Series:
    """Pre-extraction evolve_real formula, transcribed for equivalence pinning."""
    rets = close.pct_change()
    vol20 = rets.rolling(20).std()
    vol_med = vol20.rolling(60).median()
    vol_scalar = vol20 / vol_med.replace(0, np.nan)
    vol_scalar = vol_scalar.fillna(1.0).clip(lower=0.5, upper=3.0)
    is_btc = family in costs.BTC_FAMILIES
    base = 15.0 if is_btc else 5.0
    scale = 10.0 if is_btc else 2.0
    cap = 10.0 if is_btc else 2.0
    vol_term = (vol_scalar - 1.0).clip(lower=0) * scale
    vol_term = vol_term.clip(upper=cap)
    cost = base + commission + vol_term
    fb = costs.fallback_cost_bps(family)
    return cost.fillna(fb).clip(lower=fb)


@pytest.mark.parametrize("family", ["wide_momentum", "btc_vol"])
def test_tiered_cost_matches_reference(family):
    close = _synthetic_close()
    got = costs.tiered_cost_bps(close, family, commission_bps=2.5)
    want = _reference_tiered(close, family, 2.5)
    pd.testing.assert_series_equal(got, want, check_exact=False, rtol=1e-12, atol=1e-12)
    assert float(got.min()) >= costs.fallback_cost_bps(family)


def test_evolve_real_cost_delegation_preserves_commission_lever():
    import evolve_real

    close = _synthetic_close()
    got = evolve_real._tiered_cost_bps(close, "wide_momentum")
    want = costs.tiered_cost_bps(
        close, "wide_momentum", commission_bps=evolve_real.COST_COMMISSION_BPS)
    pd.testing.assert_series_equal(got, want, check_exact=False, rtol=1e-12, atol=1e-12)
    assert evolve_real._fallback_cost_bps("btc_vol") == costs.BTC_FALLBACK_BPS
    assert evolve_real._fallback_cost_bps("wide_momentum") == costs.EQUITY_FALLBACK_BPS
