"""F11 (audit) — cache coverage validation, freshness, refusal-to-serve, and
parameterized SQL.

The cache must detect internal gaps (not just boundary dates), treat
delisted-likely as a warning rather than an implicit exemption from refresh
or completeness, expose freshness, and never build SQL by string
interpolation of ticker/date values.
"""
import logging
import os

import pandas as pd
import pytest

try:
    import duckdb  # type: ignore
except ModuleNotFoundError:
    duckdb = None  # type: ignore

from src.data.cache_engine import CacheEngine, DataCoverageError
from src.gs_compat.calendar import business_day_offset

pytestmark = pytest.mark.skipif(
    duckdb is None, reason="duckdb not installed — cache engine unavailable"
)


def _bh(n, start="2026-01-05"):
    return [business_day_offset(start, i) for i in range(n)]


def _ohlcv_frame(ticker, dates, base=100.0):
    return pd.DataFrame({
        "Ticker": [ticker] * len(dates),
        "Date": pd.to_datetime(dates),
        "Open": [base] * len(dates),
        "High": [base + 1] * len(dates),
        "Low": [base - 1] * len(dates),
        "Close": [base] * len(dates),
        "Volume": [1000] * len(dates),
    })


@pytest.fixture
def cache(tmp_path):
    engine = CacheEngine(db_path=str(tmp_path / "test_cache.duckdb"))
    yield engine
    engine.conn.close()


def test_internal_gap_detected_and_refused(cache):
    dates = _bh(10)
    cache.store_ohlcv(_ohlcv_frame("AAPL", dates))
    # Punch an internal hole (Wed of week 2) via parameterized delete
    gap_day = dates[6]
    cache.conn.execute("DELETE FROM ohlcv WHERE ticker = ? AND date = ?", ["AAPL", gap_day])

    report = cache.coverage_report(["AAPL"], str(dates[0]), str(dates[-1]))["AAPL"]
    assert report["complete"] is False
    assert report["status"] == "partial"
    gap_starts = [g[0] for g in report["internal_gaps"]]
    assert any(g[:10] == gap_day.isoformat() for g in gap_starts)

    # The old min/max-only check called this ticker fully cached
    missing = cache.determine_missing_ranges(["AAPL"], str(dates[0]), str(dates[-1]))
    assert "AAPL" in missing, "internal gap must trigger refresh"

    with pytest.raises(DataCoverageError):
        cache.ensure_complete(["AAPL"], str(dates[0]), str(dates[-1]))


def test_fully_covered_data_is_complete_and_not_refreshed(cache):
    dates = _bh(8)
    cache.store_ohlcv(_ohlcv_frame("MSFT", dates))
    report = cache.coverage_report(["MSFT"], str(dates[0]), str(dates[-1]))["MSFT"]
    assert report["complete"] is True
    assert cache.determine_missing_ranges(["MSFT"], str(dates[0]), str(dates[-1])) == {}
    cache.ensure_complete(["MSFT"], str(dates[0]), str(dates[-1]))


def _stale_series(cache, ticker, end=None):
    """Store ~40 business days of history ending >30 calendar days before end."""
    end = end or pd.Timestamp.today().date()
    start = business_day_offset(end, -80)
    dates = [business_day_offset(start, i) for i in range(40)]
    cache.store_ohlcv(_ohlcv_frame(ticker, dates))
    return str(start), str(end)


def test_stale_live_ticker_is_refreshed_and_incomplete_by_default(cache):
    # A live ticker whose provider failed for a month looks exactly like a
    # delisted one: history ends long before the requested end.
    start, end = _stale_series(cache, "LIVE")
    report = cache.coverage_report(["LIVE"], start, end)["LIVE"]
    assert report["delisted_likely"] is True  # informational warning only
    assert report["complete"] is False

    # Default: staleness is not proof of delisting -> refresh requested
    assert "LIVE" in cache.determine_missing_ranges(["LIVE"], start, end)
    # Default: the freshness gate still flags it as a problem
    assert "LIVE" in cache.incomplete_problems(["LIVE"], start, end)
    with pytest.raises(DataCoverageError):
        cache.ensure_complete(["LIVE"], start, end)


def test_delisted_exemption_is_explicit_opt_in(cache):
    start, end = _stale_series(cache, "DEAD")
    assert cache.determine_missing_ranges(["DEAD"], start, end) != {}

    # Only the explicit opt-in restores the old skip
    assert cache.determine_missing_ranges(
        ["DEAD"], start, end, allow_delisted_exemption=True
    ) == {}
    assert cache.incomplete_problems(
        ["DEAD"], start, end, allow_delisted_exemption=True
    ) == {}
    assert cache.ensure_complete(
        ["DEAD"], start, end, allow_delisted_exemption=True
    ) == {}


def test_delisted_like_ticker_is_warned_not_silently_accepted(cache, caplog):
    start, end = _stale_series(cache, "OLD")
    report = cache.coverage_report(["OLD"], start, end)["OLD"]
    assert report["delisted_likely"] is True
    assert report["complete"] is False

    with caplog.at_level(logging.WARNING, logger="src.data.cache_engine"):
        missing = cache.determine_missing_ranges(["OLD"], start, end)
    assert "OLD" in missing
    assert "delisted-likely" in caplog.text

    # The freshness gate must not silently accept it by default
    with pytest.raises(DataCoverageError):
        cache.ensure_complete(["OLD"], start, end)


def test_absent_ticker_requires_full_range_refresh(cache):
    missing = cache.determine_missing_ranges(["NEWCO"], "2026-01-05", "2026-01-15")
    assert missing == {"NEWCO": ("2026-01-05", "2026-01-15")}


def test_trailing_gap_marks_refresh(cache):
    dates = _bh(8)
    cache.store_ohlcv(_ohlcv_frame("NFLX", dates[:5]))
    missing = cache.determine_missing_ranges(["NFLX"], str(dates[0]), str(dates[-1]))
    assert "NFLX" in missing


def test_parameterized_sql_survives_hostile_ticker_names(cache):
    # The old f-string SQL would break/misbehave on quotes; parameterized
    # queries must handle them.
    for hostile in ["BRK'B", 'O"BRIEN', "A; DROP TABLE ohlcv"]:
        missing = cache.determine_missing_ranges([hostile], "2026-01-05", "2026-01-15")
        assert missing == {hostile: ("2026-01-05", "2026-01-15")}
        got = cache.get_ohlcv([hostile], "2026-01-05", "2026-01-15")
        assert got.empty
    # table still intact
    assert duckdb is not None
    n = cache.conn.execute("SELECT COUNT(*) FROM ohlcv").fetchall()[0][0]
    assert n == 0


def test_get_sentiment_limit_is_not_interpolated_unchecked(cache):
    cache.store_sentiment(pd.DataFrame({
        "post_id": ["p1"], "post_date": pd.to_datetime(["2026-01-02"]),
        "ticker": ["X"], "title": ["t"], "sentiment_score": [0.1],
        "content": ["c"], "score": [1.0],
    }))
    got = cache.get_sentiment(5)
    assert len(got) == 1
    with pytest.raises(Exception):
        cache.get_sentiment("5; DROP TABLE sentiment")


def _chain(tmp_cache):
    from src.data.providers.chain import DataProviderChain

    chain = DataProviderChain(cache_engine=_chain.cache)
    chain.providers = []  # offline: no provider refresh in this test
    return chain


_chain.cache = None


def test_chain_refuses_incomplete_when_required(tmp_path):
    engine = CacheEngine(db_path=str(tmp_path / "chain_cache.duckdb"))
    try:
        dates = _bh(10)
        engine.store_ohlcv(_ohlcv_frame("GOOD", dates))
        engine.store_ohlcv(_ohlcv_frame("GAPPED", dates))
        gap = dates[4]
        engine.conn.execute("DELETE FROM ohlcv WHERE ticker = ? AND date = ?", ["GAPPED", gap])

        from src.data.providers.chain import DataProviderChain
        chain = DataProviderChain(cache_engine=engine)
        chain.providers = []  # offline: no provider refresh in this test

        # GOOD serves fine with the strict flag
        df = chain.fetch_ohlcv(["GOOD"], str(dates[0]), str(dates[-1]), require_complete=True)
        assert not df.empty

        # GAPPED must be refused, not silently served
        with pytest.raises(DataCoverageError):
            chain.fetch_ohlcv(["GAPPED"], str(dates[0]), str(dates[-1]), require_complete=True)

        # Expose coverage/freshness for the backtest layer
        report = chain.coverage_report(["GOOD", "GAPPED"], str(dates[0]), str(dates[-1]))
        assert report["GOOD"]["complete"] is True
        assert report["GAPPED"]["complete"] is False
    finally:
        engine.conn.close()


def test_chain_require_complete_refuses_delisted_like_by_default(tmp_path):
    engine = CacheEngine(db_path=str(tmp_path / "chain_delisted.duckdb"))
    try:
        start, end = _stale_series(engine, "DEAD")

        from src.data.providers.chain import DataProviderChain
        chain = DataProviderChain(cache_engine=engine)
        chain.providers = []  # offline: no provider refresh in this test

        # A stale halt must not be treated as a fresh, complete series.
        with pytest.raises(DataCoverageError):
            chain.fetch_ohlcv(["DEAD"], start, end, require_complete=True)
    finally:
        engine.conn.close()
