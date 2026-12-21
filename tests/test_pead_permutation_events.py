"""Contract tests for the cycle219 PEAD-SUE permutation.

The frozen prereg (docs/data/cycle219_prereg_pead_sue_wide_v1.md, permutation
details) requires shifting the ENTIRE EVENT CALENDAR by one common offset and
explicitly bans rolling the return vector. These tests lock that in.
"""

from __future__ import annotations

import importlib.util
import itertools
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _load_runner():
    spec = importlib.util.spec_from_file_location(
        "run_pead_sue_backtest", ROOT / "tools" / "run_pead_sue_backtest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_shifted_events_preserves_per_event_spacing_and_shifts_entry_indices():
    runner = _load_runner()
    events = [
        {"entry_idx": 10, "sue": 1.0, "ticker": "AAA"},
        {"entry_idx": 50, "sue": 2.0, "ticker": "BBB"},
        {"entry_idx": 90, "sue": 3.0, "ticker": "CCC"},
    ]
    n_days = 100

    shifted = runner.shifted_events(events, 7, n_days)

    # entry indices actually moved by the common offset
    assert [ev["entry_idx"] for ev in shifted] == [17, 57, 97]
    # per-event spacing is preserved exactly
    assert [b["entry_idx"] - a["entry_idx"] for a, b in itertools.pairwise(shifted)] == [40, 40]
    # ticker/SUE ride along with their event
    assert [(ev["ticker"], ev["sue"]) for ev in shifted] == [("AAA", 1.0), ("BBB", 2.0), ("CCC", 3.0)]
    # the input calendar is not mutated
    assert [ev["entry_idx"] for ev in events] == [10, 50, 90]

    wrapped = runner.shifted_events(events, 95, n_days)
    assert [ev["entry_idx"] for ev in wrapped] == [5, 45, 85]
    # spacing survives the circular wrap
    assert (wrapped[1]["entry_idx"] - wrapped[0]["entry_idx"]) % n_days == 40


def test_permutation_shifts_event_calendar_and_keeps_return_vectors(monkeypatch):
    runner = _load_runner()
    n_days, n_assets, n_perm = 120, 3, 6
    events = [
        {"entry_idx": 5, "sue": 1.0, "ticker": "AAA"},
        {"entry_idx": 60, "sue": 2.0, "ticker": "BBB"},
    ]
    returns = np.arange(n_days * n_assets, dtype=float).reshape(n_days, n_assets) / 1e4
    costs = np.full((n_days, n_assets), 1e-4)

    seen_calendars: list[list[dict]] = []
    net_inputs: list[tuple[np.ndarray, np.ndarray]] = []

    def build_cell(calendar):
        seen_calendars.append([dict(ev) for ev in calendar])
        return np.zeros((n_days, n_assets))

    def spy_net_returns(weights, r, c, cost_mult=1.0):
        net_inputs.append((np.array(r, copy=True), np.array(c, copy=True)))
        return np.zeros(n_days)

    monkeypatch.setattr(runner, "net_returns", spy_net_returns)

    _p_value, offsets = runner.permutation_pvalue(
        events, build_cell, returns, costs, observed_sharpe=0.5,
        n_days=n_days, n_perm=n_perm, seed=7)

    expected_offsets = np.random.default_rng(7).choice(
        np.arange(21, n_days - 21), size=n_perm, replace=False)
    assert np.array_equal(offsets, expected_offsets)
    assert len(seen_calendars) == n_perm
    for calendar, offset in zip(seen_calendars, offsets):
        # the permutation path receives the SHIFTED EVENT CALENDAR ...
        assert calendar == runner.shifted_events(events, int(offset), n_days)
    assert len(net_inputs) == n_perm
    for r, c in net_inputs:
        # ... while returns and costs are passed through UNROLLED every time
        assert np.array_equal(r, returns)
        assert np.array_equal(c, costs)


def test_permutation_pvalue_is_deterministic_for_fixed_seed():
    runner = _load_runner()
    n_days, n_assets, n_perm = 80, 2, 8
    events = [
        {"entry_idx": 5, "sue": 1.0, "ticker": "AAA"},
        {"entry_idx": 30, "sue": 2.0, "ticker": "BBB"},
        {"entry_idx": 55, "sue": 3.0, "ticker": "CCC"},
    ]
    rng = np.random.default_rng(123)
    returns = rng.normal(0.0005, 0.01, size=(n_days, n_assets))
    costs = np.full((n_days, n_assets), 1e-4)

    def build_cell(calendar):
        weights = np.zeros((n_days, n_assets))
        for ev in calendar:
            start = ev["entry_idx"] + 1
            stop = min(start + 4, n_days)
            if start < stop:
                weights[start:stop, 0] = 0.5
        return weights

    first = runner.permutation_pvalue(
        events, build_cell, returns, costs, 0.5, n_days, n_perm=n_perm, seed=7)
    second = runner.permutation_pvalue(
        events, build_cell, returns, costs, 0.5, n_days, n_perm=n_perm, seed=7)

    assert np.array_equal(first[1], second[1])
    assert first[0] == second[0]
    # Pinned under the repo numpy pin (2.2.0): seed 7 draw is stable.
    assert first[1].tolist() == [48, 57, 29, 51, 55, 41, 43, 50]
    assert first[0] == 0.75
