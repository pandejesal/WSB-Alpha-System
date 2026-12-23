"""Point-in-time and determinism proofs for the 20261221-dh-leadlag hunt.

Run from this directory:  python -m pytest test_pit_leadlag.py -q

Claims proven here:
 1. Leader correlation windows end strictly before the rebalance date they
    are used on (no lookahead in leader assignment).
 2. Signals computed on truncated history equal signals from the full sample
    on every overlapping date (no future information enters features).
 3. Replacing all future prices with noise leaves past signals unchanged.
 4. Forward outcomes start at open(t+1), not close(t).
 5. Rebuilds are bit-for-bit deterministic; the circular-shift null is seeded.
 6. The estimator has power: a synthetic driver is recovered as leader and a
    synthetic predictive signal is detected against the shift null.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "leadlag_build", HERE / "build_leadlag_features.py"
)
ll = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ll)

T0 = pd.Timestamp("2021-06-30")
SIGNAL_COLS = [
    "date",
    "ticker",
    "leader",
    "leader_ret5",
    "own_ret5",
    "own_mom_decile",
    "resid_signal",
]


@pytest.fixture(scope="module")
def prices():
    return ll.load_prices()


@pytest.fixture(scope="module")
def panel(prices):
    close, open_ = prices
    tickers, _, _ = ll.select_panel(close, open_)
    return tickers


@pytest.fixture(scope="module")
def full(prices, panel):
    close, open_ = prices
    return ll.build_features(close, open_, panel)


def _build(close, open_, tickers):
    return ll.build_features(close, open_, tickers)


def _overlap(a: pd.DataFrame, b: pd.DataFrame, cutoff: pd.Timestamp) -> None:
    a = a[a["date"] <= cutoff].reset_index(drop=True)
    b = b[b["date"] <= cutoff].reset_index(drop=True)
    assert len(a) > 0
    pd.testing.assert_frame_equal(a, b, check_exact=True)


# --------------------------------------------------------------------------- #
# 1. universe + leader-window discipline
# --------------------------------------------------------------------------- #
def test_universe_is_equity_only_and_documented(panel):
    assert len(panel) == 104                     # documented exact size
    for etf in ("SPY", "QQQ", "GLD", "TLT", "AGG"):
        assert etf not in panel
    assert panel == sorted(panel)


def test_rebalance_windows_strictly_past(full):
    rl = full["rebalance_log"]
    assert len(rl) == 91
    reb = pd.to_datetime(rl["rebalance_date"])
    wend = pd.to_datetime(rl["window_end"])
    wstart = pd.to_datetime(rl["window_start"])
    assert (wend < reb).all(), "correlation window must end before rebalance date"
    assert ((reb - wend).dt.days >= 1).all()
    assert ((wend - wstart).dt.days >= 300).all()  # ~252 sessions span ~1y
    lm = full["leader_map"]
    first = full["calendar"].get_loc(reb.iloc[0])
    assert (lm[:first] == -1).all()
    assert (lm[first:] >= 0).all()


def test_no_self_leader(full):
    lm = full["leader_map"]
    n = lm.shape[1]
    for s in range(n):
        col = lm[:, s]
        assert np.all(col[col >= 0] != s)


# --------------------------------------------------------------------------- #
# 2-3. point-in-time invariance
# --------------------------------------------------------------------------- #
def test_truncated_history_gives_identical_signals(prices, panel, full):
    close, open_ = prices
    cut = close.loc[:T0], open_.loc[:T0]
    trunc = _build(*cut, panel)
    _overlap(full["features"][SIGNAL_COLS], trunc["features"][SIGNAL_COLS], T0)


def test_future_noise_does_not_change_past_signals(prices, panel, full):
    close, open_ = prices
    rng = np.random.default_rng(20261221)
    future = close.index > T0
    noisy_close = close.copy()
    noisy_open = open_.copy()
    scale = np.exp(rng.normal(0.0, 0.25, size=(int(future.sum()), close.shape[1])))
    noisy_close.loc[future] = noisy_close.loc[future].to_numpy() * scale
    noisy_open.loc[future] = noisy_open.loc[future].to_numpy() * scale
    noisy = _build(noisy_close, noisy_open, panel)
    _overlap(full["features"][SIGNAL_COLS], noisy["features"][SIGNAL_COLS], T0)


# --------------------------------------------------------------------------- #
# 4. forward outcome enters at the next open
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("h", [5, 10, 21])
def test_forward_return_uses_next_open(prices, panel, full, h):
    close, open_ = prices
    F = full["fwd"][h]
    valid = np.isfinite(F).all(axis=1).to_numpy()
    i = int(np.argmax(valid))
    for s in panel[:5]:
        expected = np.log(close.iloc[i + h][s] / open_.iloc[i + 1][s]) - np.log(
            close.iloc[i + h][ll.SPY] / open_.iloc[i + 1][ll.SPY]
        )
        assert F.iloc[i][s] == pytest.approx(expected, rel=1e-12, abs=1e-12)
        # a close(t) entry would be a different number -> proves open(t+1) is used
        wrong = np.log(close.iloc[i + h][s] / close.iloc[i][s]) - np.log(
            close.iloc[i + h][ll.SPY] / close.iloc[i][ll.SPY]
        )
        assert abs(expected - wrong) > 1e-6


# --------------------------------------------------------------------------- #
# 5. determinism
# --------------------------------------------------------------------------- #
def test_deterministic_rebuild(prices, panel):
    close, open_ = prices
    sl = slice("2020-01-01", "2022-12-31")
    c, o = close.loc[sl], open_.loc[sl]
    a = _build(c, o, panel)["features"]
    b = _build(c, o, panel)["features"]
    pd.testing.assert_frame_equal(a, b, check_exact=True)
    assert a.to_csv(index=False) == b.to_csv(index=False)


def test_circular_null_is_seeded():
    rng = np.random.default_rng(0)
    Zs = ll._unit_rows(rng.normal(size=(200, 15)))
    Zf = ll._unit_rows(rng.normal(size=(200, 15)))
    a = ll.circular_null(Zs, Zf, 99, 10, seed=1)
    b = ll.circular_null(Zs, Zf, 99, 10, seed=1)
    c = ll.circular_null(Zs, Zf, 99, 10, seed=2)
    np.testing.assert_array_equal(a, b)
    assert not np.array_equal(a, c)


# --------------------------------------------------------------------------- #
# 6. power / sanity controls
# --------------------------------------------------------------------------- #
def test_assign_leaders_recovers_synthetic_driver():
    rng = np.random.default_rng(3)
    T, N = 900, 12
    cal = pd.bdate_range("2015-01-01", periods=T)
    r = rng.normal(0, 0.01, size=(T, N))
    r[:, 3] = 0.9 * r[:, 7] + 0.1 * r[:, 3]   # stock 3 follows stock 7
    r[:, 5] = r[:, 4]                        # stock 5 duplicates stock 4
    r[:, 9] = r[:, 4]                        # stock 9 duplicates stock 4 too
    cols = [f"S{i:02d}" for i in range(N)]
    ret = pd.DataFrame(r, index=cal, columns=cols)
    lm, _, log = ll.assign_leaders(ret, panel_start=str(cal[0].date()))
    assert len(log) > 0
    p = len(cal) - 1
    assert lm[p, 3] == 7
    assert lm[p, 5] == 4, "tie between S04 and S09 must break alphabetically"
    assert lm[p, 9] == 4


def test_ic_machinery_detects_injected_signal():
    rng = np.random.default_rng(1)
    T, N = 500, 60
    S = rng.normal(size=(T, N))
    F = 0.15 * S + rng.normal(size=(T, N))
    ic = ll._row_pearson(S, F)
    assert ic.mean() > 0.10
    Zs, Zf = ll._unit_rows(S), ll._unit_rows(F)
    null = ll.circular_null(Zs, Zf, 199, 10, seed=7)
    assert (np.abs(null) >= abs(ic.mean())).mean() < 0.05
