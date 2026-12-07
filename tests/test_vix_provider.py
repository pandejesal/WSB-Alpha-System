"""Tests for the 7.8 VIX crash-input adapter (fail-closed, no execution surface)."""

from __future__ import annotations

import inspect
from dataclasses import FrozenInstanceError

import pandas as pd
import pytest

from src.data.providers.vix_provider import CrashInputs, VixProvider


class _EmptyProvider:
    def fetch_ohlcv(self, tickers, start_date, end_date):
        return pd.DataFrame()


class _FixedProvider:
    def __init__(self, df):
        self._df = df

    def fetch_ohlcv(self, tickers, start_date, end_date):
        return self._df


def _ohlcv_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"Ticker": "^VIX", "Date": pd.Timestamp("2026-09-18"), "Close": 18.5},
            {"Ticker": "^VIX9D", "Date": pd.Timestamp("2026-09-18"), "Close": 17.0},
            {"Ticker": "^VIX3M", "Date": pd.Timestamp("2026-09-18"), "Close": 20.5},
            {"Ticker": "SPY", "Date": pd.Timestamp("2026-09-18"), "Close": 550.0},
        ]
    )


class TestCrashInputs:
    def test_frozen(self) -> None:
        ci = CrashInputs(vix=18.5, source="unit")
        with pytest.raises(FrozenInstanceError):
            ci.vix = 99.0  # type: ignore[misc]

    def test_term_slope_auto_compute(self) -> None:
        ci = CrashInputs(vix=18.5, vix3m=20.5)
        assert ci.term_slope == pytest.approx(2.0)


class TestFailClosed:
    def test_all_missing_returns_none(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr(
            "src.data.providers.vix_provider.VixProvider._fetch_via_yfinance",
            lambda self, as_of=None: None,
        )
        p = VixProvider(
            data_provider=_EmptyProvider(),
            local_csv_path=str(tmp_path / "missing.csv"),
            alt_paths=[],
        )
        assert p.fetch_crash_inputs() is None

    def test_never_raises_on_garbage(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr(
            "src.data.providers.vix_provider.VixProvider._fetch_via_yfinance",
            lambda self, as_of=None: None,
        )
        p = VixProvider(
            data_provider=_EmptyProvider(),
            local_csv_path=str(tmp_path / "missing.csv"),
            alt_paths=[],
        )
        # Must not raise even with a nonsense as_of.
        assert p.fetch_crash_inputs(as_of="not-a-date") is None

    def test_negative_vix_yields_none(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr(
            "src.data.providers.vix_provider.VixProvider._fetch_via_yfinance",
            lambda self, as_of=None: None,
        )
        bad = tmp_path / "vix.csv"
        bad.write_text("date,close\n2026-09-18,-5\n")
        p = VixProvider(data_provider=_EmptyProvider(), local_csv_path=str(bad), alt_paths=[])
        assert p.fetch_crash_inputs() is None


class TestLocalCsvFallback:
    def test_csv_fallback_returns_vix(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr(
            "src.data.providers.vix_provider.VixProvider._fetch_via_yfinance",
            lambda self, as_of=None: None,
        )
        csv = tmp_path / "^VIX.csv"
        csv.write_text("date,open,high,low,close,volume\n2026-09-17,18,19,17,18.0,0\n2026-09-18,18,19,17,19.25,0\n")
        p = VixProvider(data_provider=_EmptyProvider(), local_csv_path=str(csv), alt_paths=[])
        got = p.fetch_crash_inputs()
        assert got is not None
        assert got.vix == pytest.approx(19.25)
        assert "local_csv" in got.source

    def test_repo_vix_csv_readable(self) -> None:
        # Offline-friendly: the bundled ^VIX.csv must parse (skip if absent).
        import os

        cands = [
            "market_data_2019_2026/ohlcv/^VIX.csv",
            os.path.join(os.path.dirname(__file__), "..", "market_data_2019_2026", "ohlcv", "^VIX.csv"),
        ]
        for c in cands:
            if os.path.exists(c):
                p = VixProvider(data_provider=_EmptyProvider(), local_csv_path=c, alt_paths=[])
                # Patch yfinance to force CSV path.
                p._fetch_via_yfinance = lambda as_of=None: None  # type: ignore[method-assign]
                got = p.fetch_crash_inputs()
                assert got is not None and got.vix is not None and got.vix > 0
                return
        pytest.skip("bundled ^VIX.csv not present")


class TestMathAndWiring:
    def test_term_slope_math_via_injected(self, monkeypatch) -> None:
        monkeypatch.setattr(
            "src.data.providers.vix_provider.VixProvider._fetch_via_yfinance",
            lambda self, as_of=None: None,
        )
        p = VixProvider(data_provider=_FixedProvider(_ohlcv_frame()), local_csv_path="missing.csv", alt_paths=[])
        got = p.fetch_crash_inputs()
        assert got is not None
        assert got.vix == pytest.approx(18.5)
        assert got.vix3m == pytest.approx(20.5)
        assert got.term_slope == pytest.approx(2.0)
        assert got.spy_close == pytest.approx(550.0)
        assert got.source == "injected"


class TestNoExecutionSurface:
    FORBIDDEN = {
        "alpaca",
        "ccxt",
        "requests",
        "websocket",
        "urllib",
        "http",
        "socket",
        "subprocess",
        "aiohttp",
        "broker",
        "execution",
        "order",
    }

    def test_no_forbidden_imports_or_strings(self) -> None:
        import src.data.providers.vix_provider as mod

        src = inspect.getsource(mod)
        roots: set[str] = set()
        for line in src.splitlines():
            s = line.strip()
            if s.startswith("import ") or s.startswith("from "):
                # Skip lazy yfinance import inside methods (data fetch, not execution).
                if "yfinance" in s:
                    continue
                roots.add(s.split()[1].split(".")[0])
        assert roots.isdisjoint(self.FORBIDDEN), f"forbidden roots: {roots & self.FORBIDDEN}"
        # Execution-call strings (code-level; docstring mentions are allowed).
        for bad in ("place_order", "submit_order", "cancel_order", "os.system", "os.popen", "subprocess"):
            assert bad not in src
