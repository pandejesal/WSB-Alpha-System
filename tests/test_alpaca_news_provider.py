"""Tests for AlpacaNewsProvider. All network access is mocked."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from unittest import mock

import pandas as pd

from src.data.providers.alpaca_news_provider import (
    AlpacaNewsProvider,
    LookAheadError,
    assert_point_in_time,
)


class _FakeNews:
    """Minimal stand-in for alpaca-py ``News``."""

    def __init__(self, id, created_at, headline="h", symbols=None):
        self.id = id
        self.created_at = created_at
        self.updated_at = created_at
        self.headline = headline
        self.summary = "s"
        self.source = "benzinga"
        self.url = "http://example.com"
        self.author = "a"
        self.symbols = symbols or ["AAPL"]


class _FakeNewsSet:
    def __init__(self, data, next_page_token=None):
        self.data = data
        self.next_page_token = next_page_token


def _provider(client):
    p = AlpacaNewsProvider(api_key="k", secret_key="s")
    p.client = client
    return p


class TestCredentials(unittest.TestCase):
    def test_missing_keys_fail_closed(self):
        """An empty frame would be indistinguishable from a quiet news day."""
        p = AlpacaNewsProvider(api_key="", secret_key="")
        self.assertIsNone(p.client)
        with self.assertRaises(ConnectionError):
            p.fetch_news(symbols=["AAPL"])

    def test_fetch_ohlcv_not_applicable(self):
        p = AlpacaNewsProvider(api_key="k", secret_key="s")
        with self.assertRaises(NotImplementedError):
            p.fetch_ohlcv(["AAPL"], "2020-01-01", "2020-02-01")


class TestPagination(unittest.TestCase):
    def test_paginates_until_token_absent(self):
        page1 = _FakeNewsSet(
            [_FakeNews(1, datetime(2026, 1, 2, tzinfo=timezone.utc))], next_page_token="t2"
        )
        page2 = _FakeNewsSet(
            [_FakeNews(2, datetime(2026, 1, 3, tzinfo=timezone.utc))], next_page_token=None
        )
        client = mock.Mock()
        client.get_news.side_effect = [page1, page2]

        df = _provider(client).fetch_news(symbols=["AAPL"], limit=10)
        self.assertEqual(len(df), 2)
        self.assertEqual(client.get_news.call_count, 2)

    def test_max_pages_bounds_requests(self):
        client = mock.Mock()
        client.get_news.return_value = _FakeNewsSet(
            [_FakeNews(1, datetime(2026, 1, 2, tzinfo=timezone.utc))], next_page_token="always"
        )
        df = _provider(client).fetch_news(symbols=["AAPL"], limit=10_000, max_pages=3)
        self.assertEqual(client.get_news.call_count, 3)
        self.assertLessEqual(len(df), 3)

    def test_request_failure_raises_not_empty(self):
        client = mock.Mock()
        client.get_news.side_effect = RuntimeError("502 bad gateway")
        with self.assertRaises(ConnectionError):
            _provider(client).fetch_news(symbols=["AAPL"])


class TestPointInTime(unittest.TestCase):
    def test_as_of_drops_future_rows_even_if_server_ignores_it(self):
        """The local cutoff must hold even when the server over-returns."""
        rows = [
            _FakeNews(1, datetime(2026, 1, 2, tzinfo=timezone.utc)),
            _FakeNews(2, datetime(2026, 1, 9, tzinfo=timezone.utc)),  # after cutoff
        ]
        client = mock.Mock()
        client.get_news.return_value = _FakeNewsSet(rows)

        df = _provider(client).fetch_news(as_of="2026-01-05")
        self.assertEqual(len(df), 1)
        self.assertEqual(df["id"].iloc[0], "1")

    def test_assert_point_in_time_raises_on_leak(self):
        df = pd.DataFrame(
            {"created_at": [pd.Timestamp("2026-01-09", tz="UTC")], "id": ["1"]}
        )
        with self.assertRaises(LookAheadError):
            assert_point_in_time(df, "2026-01-05")

    def test_assert_point_in_time_passes_on_clean_frame(self):
        df = pd.DataFrame(
            {"created_at": [pd.Timestamp("2026-01-02", tz="UTC")], "id": ["1"]}
        )
        assert_point_in_time(df, "2026-01-05")  # must not raise

    def test_empty_frame_is_safe(self):
        assert_point_in_time(pd.DataFrame(), "2026-01-05")

    def test_missing_created_at_column_raises(self):
        with self.assertRaises(ValueError):
            assert_point_in_time(pd.DataFrame({"id": ["1"]}), "2026-01-05")


class TestWindowValidation(unittest.TestCase):
    def test_start_after_as_of_raises(self):
        client = mock.Mock()
        with self.assertRaises(ValueError):
            _provider(client).fetch_news(start="2026-02-01", as_of="2026-01-01")

    def test_naive_timestamp_treated_as_utc(self):
        client = mock.Mock()
        client.get_news.return_value = _FakeNewsSet(
            [_FakeNews(1, datetime(2026, 1, 2, tzinfo=timezone.utc))]
        )
        # Deliberately naive: asserts _to_utc treats it as UTC.
        df = _provider(client).fetch_news(as_of=datetime(2026, 1, 5))  # noqa: DTZ001
        self.assertEqual(len(df), 1)

    def test_output_sorted_and_columns_stable(self):
        client = mock.Mock()
        client.get_news.return_value = _FakeNewsSet(
            [
                _FakeNews(2, datetime(2026, 1, 3, tzinfo=timezone.utc)),
                _FakeNews(1, datetime(2026, 1, 2, tzinfo=timezone.utc)),
            ]
        )
        df = _provider(client).fetch_news()
        self.assertEqual(df["id"].tolist(), ["1", "2"])
        for col in ("id", "created_at", "headline", "symbols"):
            self.assertIn(col, df.columns)


class TestSdkCompatibility(unittest.TestCase):
    """Guards the alpaca-py surface this provider depends on.

    requirements.txt pins alpaca-py==0.35.0, but 0.45.0 is what is installed in
    the dev environment, so a provider written against one can break on the
    other. Every field used here was verified present on BOTH versions
    (0.35.0 checked in an isolated venv). If an upgrade removes or renames one,
    this fails loudly instead of failing at runtime in a live fetch.
    """

    def test_news_request_exposes_every_field_we_use(self):
        from alpaca.data.requests import NewsRequest

        fields = set(NewsRequest.model_fields)
        required = {
            "start",
            "end",
            "sort",
            "symbols",
            "limit",
            "include_content",
            "exclude_contentless",
            "page_token",
        }
        self.assertEqual(required - fields, set(), f"missing on this alpaca-py: {required - fields}")

    def test_symbols_must_be_a_string_not_a_list(self):
        """The provider comma-joins a list because the SDK rejects a list.
        If a future version accepts a list, this test documents the change."""
        from alpaca.data.requests import NewsRequest
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            NewsRequest(symbols=["AAPL"], limit=10)

    def test_news_set_and_news_models_expose_expected_fields(self):
        from alpaca.data.models.news import News, NewsSet

        self.assertIn("data", NewsSet.model_fields)
        self.assertIn("next_page_token", NewsSet.model_fields)
        for f in ("id", "headline", "created_at", "symbols"):
            self.assertIn(f, News.model_fields)


if __name__ == "__main__":
    unittest.main()
