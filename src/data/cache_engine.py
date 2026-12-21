import logging
import os
from datetime import date, datetime, timedelta

try:
    import duckdb  # type: ignore

    _DUCKDB_AVAILABLE = True
except ModuleNotFoundError:
    duckdb = None  # type: ignore
    _DUCKDB_AVAILABLE = False

import pandas as pd

from src.gs_compat import calendar as bc

logger = logging.getLogger(__name__)


class DataCoverageError(ValueError):
    """Raised when requested data coverage is incomplete/missing."""


class CacheEngine:
    def __init__(self, db_path: str = "data/cache/market_data.duckdb"):
        if not _DUCKDB_AVAILABLE or duckdb is None:
            raise ImportError("duckdb not installed — install 'duckdb' to use CacheEngine")
        self.db_path = db_path
        if os.path.dirname(self.db_path):
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self.conn = duckdb.connect(self.db_path)  # type: ignore
        self._initialize_tables()

    def _initialize_tables(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS ohlcv (
                ticker VARCHAR,
                date TIMESTAMP,
                open DOUBLE,
                high DOUBLE,
                low DOUBLE,
                close DOUBLE,
                volume BIGINT,
                UNIQUE(ticker, date)
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS sentiment (
                post_id VARCHAR PRIMARY KEY,
                post_date TIMESTAMP,
                ticker VARCHAR,
                title VARCHAR,
                sentiment_score DOUBLE,
                content VARCHAR,
                score DOUBLE
            )
        """)

    def get_ohlcv(self, tickers: list[str], start_date: str, end_date: str) -> pd.DataFrame:
        """Fetch cached OHLCV data (parameterized; audit F11)."""
        if not tickers:
            return pd.DataFrame()

        query = """
            SELECT * FROM ohlcv
            WHERE ticker IN ({placeholders})
            AND date >= ? AND date <= ?
        """.format(placeholders=",".join(["?"] * len(tickers)))
        try:
            return self.conn.execute(query, [*tickers, start_date, end_date]).df()
        except Exception as e:
            logger.error(f"Failed to fetch OHLCV from cache: {e}")
            return pd.DataFrame()

    def store_ohlcv(self, df: pd.DataFrame):
        """Store OHLCV data to cache."""
        if df.empty:
            return

        # Ensure column names match schema
        # Expected: Ticker, Date, Open, High, Low, Close, Volume
        df_to_store = df.copy()
        df_to_store.columns = [c.lower() for c in df_to_store.columns]

        required_cols = ['ticker', 'date', 'open', 'high', 'low', 'close', 'volume']
        if not all(col in df_to_store.columns for col in required_cols):
            logger.warning("Dataframe missing required columns for OHLCV cache.")
            return

        df_to_store = df_to_store[required_cols]

        try:
            self.conn.register('temp_df', df_to_store)
            self.conn.execute("""
                INSERT INTO ohlcv
                SELECT * FROM temp_df
                ON CONFLICT (ticker, date) DO UPDATE SET
                    open = excluded.open,
                    high = excluded.high,
                    low = excluded.low,
                    close = excluded.close,
                    volume = excluded.volume
            """)
        except Exception as e:
            logger.error(f"Failed to store OHLCV to cache: {e}")

    def clear_expired_cache(self, ttl_days: int = 30):
        """Maintenance utility to clear old cache."""
        cutoff_date = (datetime.now() - timedelta(days=ttl_days)).strftime('%Y-%m-%d')
        try:
            self.conn.execute("DELETE FROM ohlcv WHERE date < ?", [cutoff_date])
            logger.info(f"Cleared OHLCV cache older than {ttl_days} days.")
        except Exception as e:
            logger.error(f"Failed to clear expired cache: {e}")


    def get_sentiment(self, limit: int) -> pd.DataFrame:
        # int() BEFORE the try: a hostile limit fails loudly instead of
        # silently becoming an empty read (audit F11 SQL parameterization).
        limit = int(limit)
        try:
            return self.conn.execute(
                "SELECT * FROM sentiment ORDER BY post_date DESC LIMIT ?",
                [limit],
            ).df()
        except Exception:
            return pd.DataFrame()

    def store_sentiment(self, df: pd.DataFrame):
        if df.empty:
            return
        try:
            self.conn.register('temp_sent', df)
            self.conn.execute("""
                INSERT INTO sentiment
                SELECT * FROM temp_sent
                ON CONFLICT (post_id) DO NOTHING
            """)
        except Exception as e:
            logger.error(f"Failed to store sentiment to cache: {e}")

    # ------------------------------------------------------------------
    # Coverage / freshness (audit F11)
    # ------------------------------------------------------------------
    def _effective_end_date(self, end_date) -> date:
        """Cap the requested end at today: business days after today are not
        expected to exist yet (they are not cache gaps)."""
        requested = pd.to_datetime(end_date).date()
        return min(requested, date.today())

    def coverage_report(self, tickers: list[str], start_date: str, end_date: str) -> dict:
        """Per-ticker data coverage over the requested range (audit F11).

        For each ticker returns:
          status        : absent | partial | covered
          first_date    / last_date : cached min/max (None when absent)
          internal_gaps : list[(gap_start, gap_end)] INSIDE the cached span
          trailing_days : business days missing after last cached date
          delisted_likely : INFORMATIONAL warning flag: cached data ends
                            >= 30 calendar days before the requested end.
                            Staleness is not proof of delisting, so this flag
                            alone never exempts a ticker from refresh or from
                            completeness checks (see allow_delisted_exemption)
          complete      : True only when boundaries align and no gaps exist
          freshest_date : alias of last_date — the exposed freshness field
        """
        report = {}
        if not tickers:
            return report

        start_dt = pd.to_datetime(start_date).date()
        end_eff = self._effective_end_date(end_date)

        for ticker in tickers:
            try:
                res = self.conn.execute(
                    """
                    SELECT MIN(date) AS min_dt, MAX(date) AS max_dt, COUNT(*) AS n_rows
                    FROM ohlcv WHERE ticker = ?
                    """,
                    [ticker],
                ).df()
            except Exception as e:
                logger.error(f"Coverage probe failed for {ticker}: {e}")
                report[ticker] = {
                    "status": "absent", "first_date": None, "last_date": None,
                    "internal_gaps": [], "trailing_days": 0,
                    "delisted_likely": False, "complete": False, "freshest_date": None,
                }
                continue

            if res.empty or pd.isna(res.iloc[0]['min_dt']):
                report[ticker] = {
                    "status": "absent", "first_date": None, "last_date": None,
                    "internal_gaps": [], "trailing_days": 0,
                    "delisted_likely": False, "complete": False, "freshest_date": None,
                }
                continue

            min_dt = pd.to_datetime(res.iloc[0]['min_dt']).date()
            max_dt = pd.to_datetime(res.iloc[0]['max_dt']).date()

            # Expected business days in the requested window (capped at today)
            expected = []
            if start_dt <= end_eff:
                expected = bc.date_range(start_dt, end_eff)
            expected_set = {d if isinstance(d, date) else d.date() for d in expected}

            try:
                cached_rows = self.conn.execute(
                    "SELECT DISTINCT date FROM ohlcv WHERE ticker = ? AND date BETWEEN ? AND ?",
                    [ticker, str(start_dt), str(end_eff)],
                ).df()
                cached_set = {
                    pd.Timestamp(d).date() for d in cached_rows["date"]
                }
            except Exception:
                cached_set = set()

            # Internal gaps inside the cached span; trailing days beyond it
            span_start = max(start_dt, min_dt)
            span_end = min(end_eff, max_dt)
            internal_gaps = []
            for d in expected_set:
                if span_start <= d <= span_end and d not in cached_set:
                    internal_gaps.append(d)
            internal_gaps.sort()
            # consolidate contiguous gap days into (start, end) spans
            gap_spans = []
            for d in internal_gaps:
                if gap_spans and (d - gap_spans[-1][1]).days == 1:
                    gap_spans[-1][1] = d
                else:
                    gap_spans.append([d, d])
            internal_gaps = [(s, e) for s, e in gap_spans]

            trailing_days = sum(1 for d in expected_set if d > max_dt)
            delisted_likely = bool(
                trailing_days > 0
                and (end_eff - max_dt).days > 30
            )

            complete = bool(
                min_dt <= start_dt
                and not internal_gaps
                and trailing_days == 0
            )
            # NOTE: delisted_likely is a warning, not proof. The ticker is NOT
            # "complete" and is NOT exempt from refresh or refusal unless a
            # caller explicitly opts in with allow_delisted_exemption=True.

            report[ticker] = {
                "status": "covered" if complete else "partial",
                "first_date": min_dt.isoformat(),
                "last_date": max_dt.isoformat(),
                "internal_gaps": [(s.isoformat(), e.isoformat()) for s, e in internal_gaps],
                "trailing_days": int(trailing_days),
                "delisted_likely": delisted_likely,
                "complete": complete,
                "freshest_date": max_dt.isoformat(),
            }
        return report

    def incomplete_problems(
        self,
        tickers: list[str],
        start_date: str,
        end_date: str,
        allow_delisted_exemption: bool = False,
    ) -> dict:
        """Subset of coverage_report entries that are NOT complete.

        ``delisted_likely`` is only a warning: a live ticker whose provider
        failed for a month looks exactly like a delisted one, so it is NOT
        exempt by default. Pass allow_delisted_exemption=True only when the
        caller already knows its universe contains delisted instruments.
        """
        report = self.coverage_report(tickers, start_date, end_date)
        problems = {}
        for ticker, info in report.items():
            if info["complete"]:
                continue
            if allow_delisted_exemption and info["delisted_likely"]:
                continue
            problems[ticker] = info
        return problems

    def ensure_complete(
        self,
        tickers: list[str],
        start_date: str,
        end_date: str,
        allow_delisted_exemption: bool = False,
    ) -> dict:
        """Refuse incomplete inputs: raise DataCoverageError when any
        requested ticker lacks the requested coverage. Delisted-likely
        tickers are included unless allow_delisted_exemption=True is passed
        explicitly. Returns an empty dict when complete."""
        problems = self.incomplete_problems(
            tickers,
            start_date,
            end_date,
            allow_delisted_exemption=allow_delisted_exemption,
        )
        if problems:
            details = "; ".join(
                f"{t}: {info['status']}, gaps={info['internal_gaps']}, "
                f"first={info['first_date']}, last={info['last_date']}"
                for t, info in problems.items()
            )
            raise DataCoverageError(
                f"Cache coverage incomplete for {len(problems)}/{len(tickers)} tickers over "
                f"[{start_date}, {end_date}] — refusing to serve: {details}"
            )
        return {}

    def determine_missing_ranges(
        self,
        tickers: list[str],
        start_date: str,
        end_date: str,
        allow_delisted_exemption: bool = False,
    ) -> dict:
        """Missing-range determination on REAL per-ticker coverage (audit F11).

        The old implementation checked only min/max cached dates, could not
        see internal gaps, and treated "delisted" the same as "covered" for
        some tickers while marking others stale-but-covered. This version:

        - marks a ticker missing (needs refresh) when absent, when the
          cached span starts after the requested start (leading gap), when
          there are INTERNAL gaps inside the cached span, or when the cached
          span ends before the requested end (trailing gap, capped at today),
        - refreshes delisted-likely tickers by default: a stale cache halt is
          not proof of delisting (a live ticker whose provider failed for a
          month looks identical). Only an explicit
          allow_delisted_exemption=True skips them, for callers that already
          know the symbol is delisted; their cached history stays readable
          downstream either way,
        - never equates "not selected for refresh" with "data proven
          complete": callers needing that guarantee must use
          ensure_complete()/incomplete_problems().
        """
        missing_ranges = {}
        if not tickers:
            return missing_ranges

        start_dt = pd.to_datetime(start_date).date()
        end_eff = self._effective_end_date(end_date)
        report = self.coverage_report(tickers, start_date, end_date)

        for ticker, info in report.items():
            if info["status"] == "absent":
                missing_ranges[ticker] = (start_date, end_date)
                continue

            first = pd.to_datetime(info["first_date"]).date()
            last = pd.to_datetime(info["last_date"]).date()

            if info["delisted_likely"]:
                if allow_delisted_exemption:
                    # Explicit opt-in: caller knows the symbol is delisted
                    logger.info(
                        f"{ticker}: delisted-likely (last cached {last}, requested end {end_eff}) — "
                        "exemption opted in; no refresh, relying on cached history."
                    )
                    continue
                logger.warning(
                    f"{ticker}: delisted-likely (last cached {last}, requested end {end_eff}) "
                    "but staleness is not proof of delisting; refreshing. Pass "
                    "allow_delisted_exemption=True to skip known-delisted symbols."
                )

            if first > start_dt or info["internal_gaps"] or last < end_eff:
                # Refresh the whole requested range for any boundary or
                # internal inconsistency — simple and gap-safe.
                missing_ranges[ticker] = (start_date, end_date)

        return missing_ranges
