"""Tests for the VIX-confirm overlay (fail-closed, INACTIVE, never standalone)."""

from __future__ import annotations

import pytest

from src.data.providers.vix_provider import CrashInputs
from src.signals.tail_hedge_signal import (
    SLEEVE_STATUS,
    tail_hedge_signal_from_vix,
)


def _backwardation() -> CrashInputs:
    return CrashInputs(vix=25.0, vix9d=24.0, vix3m=22.0, spy_close=550.0, source="unit")


def _contango() -> CrashInputs:
    return CrashInputs(vix=18.0, vix9d=17.0, vix3m=20.0, spy_close=550.0, source="unit")


class TestVixOverlay:
    def test_none_inputs_flat(self) -> None:
        s = tail_hedge_signal_from_vix()
        assert s.signal == "FLAT" and s.status == SLEEVE_STATUS

    def test_vix_only_never_triggers(self) -> None:
        s = tail_hedge_signal_from_vix(_backwardation())
        assert s.signal == "FLAT"
        assert "full IV surface" in s.reason

    def test_long_requires_backwardation(self) -> None:
        s = tail_hedge_signal_from_vix(_backwardation(), iv_skew=8.0, put_call_skew=1.5)
        assert s.signal == "LONG"
        assert "vix-confirm" in s.reason

    def test_contango_vetoes(self) -> None:
        # Same extreme skews score LONG on their own (70 > 60) but VIX vetoes.
        s = tail_hedge_signal_from_vix(_contango(), iv_skew=8.0, put_call_skew=1.5)
        assert s.signal == "FLAT"
        assert "vix-veto" in s.reason

    def test_calm_stays_flat(self) -> None:
        s = tail_hedge_signal_from_vix(_contango(), iv_skew=2.0, put_call_skew=1.0, term_slope=2.0)
        assert s.signal == "FLAT"

    def test_garbage_never_raises(self) -> None:
        for bad in ("abc", 123, [1], {"vix": 1}):
            s = tail_hedge_signal_from_vix(bad, iv_skew=8.0, put_call_skew=1.5)  # type: ignore[arg-type]
            assert s.signal == "FLAT"
        s = tail_hedge_signal_from_vix(_backwardation(), iv_skew="abc", put_call_skew=1.5)  # type: ignore[arg-type]
        assert s.signal == "FLAT"

    def test_inactive_status_preserved(self) -> None:
        s = tail_hedge_signal_from_vix(_backwardation(), iv_skew=8.0, put_call_skew=1.5)
        assert s.status == "INACTIVE" == SLEEVE_STATUS
