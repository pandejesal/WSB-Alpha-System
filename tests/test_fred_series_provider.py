"""Tests for FredSeriesProvider. All network access is mocked."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from src.data.providers.fred_series_provider import (
    FredSeriesProvider,
    InsufficientHistoryError,
    _normalize,
)


def _csv(rows):
    return pd.DataFrame(rows, columns=["observation_date", "SERIES"])


class TestNormalize(unittest.TestCase):
    def test_fred_dot_marker_becomes_nan_not_zero(self):
        """FRED writes '.' for missing. Coercing that to 0.0 would fabricate
        a flat macro series across every holiday."""
        raw = _csv(
            [
                ("2026-01-02", "17.24"),
                ("2026-01-03", "."),
                ("2026-01-04", "18.46"),
            ]
        )
        out = _normalize(raw, "VIXCLS")
        self.assertTrue(pd.isna(out.iloc[1]))
        self.assertNotEqual(out.iloc[1], 0.0)
        self.assertEqual(len(out), 3)

    def test_duplicate_dates_deduped_and_sorted(self):
        raw = _csv(
            [
                ("2026-01-04", "3.0"),
                ("2026-01-02", "1.0"),
                ("2026-01-02", "2.0"),
            ]
        )
        out = _normalize(raw, "X")
        self.assertTrue(out.index.is_monotonic_increasing)
        self.assertEqual(len(out), 2)
        self.assertEqual(out.loc[pd.Timestamp("2026-01-02")], 2.0)  # keep last


class TestIceCapGuard(unittest.TestCase):
    def test_ice_series_raises_by_default(self):
        p = FredSeriesProvider(cache_dir=tempfile.mkdtemp())
        with self.assertRaises(InsufficientHistoryError) as ctx:
            p.fetch("BAMLH0A0HYM2")
        # The error must name a usable alternative, not just complain.
        self.assertIn("NFCI", str(ctx.exception))

    def test_ice_series_fetchable_with_explicit_refresh(self):
        p = FredSeriesProvider(cache_dir=tempfile.mkdtemp(), min_start=None)
        with mock.patch("pandas.read_csv", return_value=_csv([("2026-01-02", "3.8")])):
            s = p.fetch("BAMLH0A0HYM2", refresh=True)
        self.assertEqual(len(s), 1)


class TestFetch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.p = FredSeriesProvider(cache_dir=self.tmp, min_start=None)
        self.raw = _csv(
            [
                ("2016-01-04", "1.0"),
                ("2026-01-02", "2.0"),
                ("2026-01-05", "3.0"),
            ]
        )

    def test_returns_float_series_sorted(self):
        with mock.patch("pandas.read_csv", return_value=self.raw):
            s = self.p.fetch("VIXCLS")
        self.assertTrue(s.index.is_monotonic_increasing)
        self.assertEqual(s.dtype, float)

    def test_start_and_end_are_inclusive(self):
        with mock.patch("pandas.read_csv", return_value=self.raw):
            s = self.p.fetch("VIXCLS", start="2026-01-02", end="2026-01-05")
        self.assertEqual(len(s), 2)
        self.assertEqual(s.index.min(), pd.Timestamp("2026-01-02"))
        self.assertEqual(s.index.max(), pd.Timestamp("2026-01-05"))

    def test_network_failure_raises_not_empty(self):
        with mock.patch("pandas.read_csv", side_effect=OSError("no route")), self.assertRaises(
            ConnectionError
        ):
            self.p.fetch("VIXCLS")

    def test_empty_response_raises(self):
        with mock.patch("pandas.read_csv", return_value=pd.DataFrame()), self.assertRaises(
            ConnectionError
        ):
            self.p.fetch("VIXCLS")

    def test_empty_window_raises(self):
        with mock.patch("pandas.read_csv", return_value=self.raw), self.assertRaises(
            InsufficientHistoryError
        ):
            self.p.fetch("VIXCLS", start="2027-01-01", end="2027-02-01")

    def test_cache_prevents_second_network_call(self):
        # Patch only the NETWORK read, not pandas.read_csv globally: the cache
        # read goes through pandas.read_csv too, so patching it wholesale makes
        # the cache impossible to hit and the assertion vacuous.
        real_read_csv = pd.read_csv
        calls = []

        def spy(filepath, **kw):
            calls.append(str(filepath))
            if str(filepath).startswith("http"):
                return self.raw
            return real_read_csv(filepath, **kw)

        with mock.patch(
            "src.data.providers.fred_series_provider.pd.read_csv", side_effect=spy
        ):
            self.p.fetch("VIXCLS")
            self.p.fetch("VIXCLS")

        net_calls = [c for c in calls if c.startswith("http")]
        self.assertEqual(len(net_calls), 1, f"expected one network read, got {calls}")
        self.assertTrue(Path(self.tmp, "VIXCLS.csv").exists())

    def test_refresh_bypasses_cache(self):
        real_read_csv = pd.read_csv
        calls = []

        def spy(filepath, **kw):
            calls.append(str(filepath))
            if str(filepath).startswith("http"):
                return self.raw
            return real_read_csv(filepath, **kw)

        with mock.patch(
            "src.data.providers.fred_series_provider.pd.read_csv", side_effect=spy
        ):
            self.p.fetch("VIXCLS")
            self.p.fetch("VIXCLS", refresh=True)

        net_calls = [c for c in calls if c.startswith("http")]
        self.assertEqual(len(net_calls), 2)

    def test_corrupt_cache_falls_back_to_fetch(self):
        # A single-column cache file parses fine, so the cache read succeeds and
        # is rejected by the shape guard rather than raising. Either way the
        # provider must recover by refetching, not return a bad series.
        Path(self.tmp, "VIXCLS.csv").write_text("not,a,valid\nframe", encoding="utf-8")
        real_read_csv = pd.read_csv
        calls = []

        def spy(filepath, **kw):
            calls.append(str(filepath))
            if str(filepath).startswith("http"):
                return self.raw
            return real_read_csv(filepath, **kw)

        with mock.patch(
            "src.data.providers.fred_series_provider.pd.read_csv", side_effect=spy
        ):
            s = self.p.fetch("VIXCLS")

        self.assertTrue(any(c.startswith("http") for c in calls), "must refetch after a bad cache")
        self.assertEqual(len(s), 3)


class TestMinStartGuard(unittest.TestCase):
    def test_short_history_raises(self):
        p = FredSeriesProvider(cache_dir=tempfile.mkdtemp(), min_start="2016-01-01")
        raw = _csv([("2023-12-05", "3.8")])
        with mock.patch("pandas.read_csv", return_value=raw), self.assertRaises(
            InsufficientHistoryError
        ):
            p.fetch("SOMESERIES", start="2016-01-01")

    def test_adequate_history_passes(self):
        p = FredSeriesProvider(cache_dir=tempfile.mkdtemp(), min_start="2016-01-01")
        raw = _csv([("2016-01-01", "3.8"), ("2026-01-02", "3.5")])
        with mock.patch("pandas.read_csv", return_value=raw):
            s = p.fetch("SOMESERIES", start="2016-01-01")
        self.assertEqual(len(s), 2)

    def test_first_observation_after_requested_start_is_tolerated(self):
        """A series may legitimately start a few days after a requested start
        (e.g. a holiday or a series that begins mid-window). The guard must not
        reject that; it exists to catch a multi-year truncation."""
        p = FredSeriesProvider(cache_dir=tempfile.mkdtemp(), min_start="2016-01-01")
        raw = _csv([("2016-01-04", "3.8"), ("2026-01-02", "3.5")])
        with mock.patch("pandas.read_csv", return_value=raw):
            s = p.fetch("SOMESERIES", start="2016-01-01")
        self.assertEqual(len(s), 2)


class TestFetchMany(unittest.TestCase):
    def test_partial_failure_raises_with_series_context(self):
        p = FredSeriesProvider(cache_dir=tempfile.mkdtemp(), min_start=None)
        raw = _csv([("2026-01-02", "1.0")])
        with mock.patch("pandas.read_csv", return_value=raw), self.assertRaises(
            InsufficientHistoryError
        ) as ctx:
            p.fetch_many(["VIXCLS", "BAMLH0A0HYM2"])
        self.assertIn("BAMLH0A0HYM2", str(ctx.exception))

    def test_wide_frame_columns_match_request(self):
        p = FredSeriesProvider(cache_dir=tempfile.mkdtemp(), min_start=None)
        raw = _csv([("2026-01-02", "1.0")])
        with mock.patch("pandas.read_csv", return_value=raw):
            df = p.fetch_many(["VIXCLS", "DFII10"])
        self.assertEqual(sorted(df.columns), ["DFII10", "VIXCLS"])


if __name__ == "__main__":
    unittest.main()
