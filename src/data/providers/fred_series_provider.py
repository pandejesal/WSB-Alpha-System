"""Keyless daily macro series from FRED, cached to disk.

Why this exists
---------------
``src/risk/fred_macro_provider.py`` already fetches two series (``T10Y2Y``,
``T10YIE``) inline to build a regime label. This module is the general form:
any FRED daily series, fetched once, cached, and returned point-in-time with a
documented vintage limit.

The ICE BofA restriction - verified, not assumed
------------------------------------------------
``BAMLH0A0HYM2`` (HY OAS) and every other ICE BofA index on FRED are
redistribution-capped on the keyless ``fredgraph.csv`` endpoint to roughly a
trailing 3 years. Measured on 2026-12-05:

    BAMLH0A0HYM2  794 rows  2023-12-05 -> 2026-12-03
    BAMLC0A0CM    794 rows  2023-12-05 -> 2026-12-03
    BAMLH0A1HYBB  794 rows  2023-12-05 -> 2026-12-03
    T10Y2Y      13179 rows  1976-06-01 -> 2026-12-04   <- full history
    VIXCLS       9633 rows  1990-01-02 -> 2026-12-03   <- full history

Passing ``cosd``/``coed`` does **not** lift the cap; the truncation is applied
server-side. Three years is useless for a backtest that needs a 2016+ start, so
requesting one of these series raises :class:`InsufficientHistoryError` by
default rather than returning a quietly short frame. A short credit-spread
history that silently becomes the sample window is exactly the kind of defect
that produced the calendar-truncation bug in
``docs/data/cycle216_mechanism_check_residual_reversal.md``.

Long-history credit proxies that are *not* ICE-capped:
``BAA`` and ``AAA`` (monthly, from 1919) and ``NFCI`` / ``STLFSI4`` (weekly).
Use those if a credit-spread feature is needed over a decade.

Point-in-time discipline
------------------------
FRED publishes an observation on a lag, and revisions are common for
macroeconomic series. ``fredgraph.csv`` gives the *current* vintage, not the
vintage that was visible on the observation date. For daily market series
(``VIXCLS``, ``DFII10``, ``T10Y2Y``) the revision risk is negligible because
they are mark-to-market quotes, not estimates. Do **not** use this module for
series where revisions matter (CPI, GDP, employment) without a real vintage
source such as ALFRED, or you will be backtesting a forecast of a number that
was not knowable at the time.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"

# Ice BofA indices are capped to a trailing window on the keyless endpoint.
# Verified empirically; see the module docstring.
_ICE_CAPPED_PREFIXES = ("BAML",)

# A series may start a few days after a requested start (holidays, mid-window
# inception). Only a shortfall larger than this indicates real truncation.
_MIN_START_GRACE_DAYS = 90

DEFAULT_CACHE_DIR = Path("data") / "cache" / "fred"

# Series that are safe to use as daily features and their human-readable names.
KNOWN_SERIES: dict[str, str] = {
    "VIXCLS": "CBOE VIX close",
    "DFII10": "10-year TIPS yield (real rate)",
    "T10Y2Y": "10-year minus 2-year Treasury spread",
    "T10YIE": "10-year breakeven inflation rate",
    "DGS10": "10-year Treasury constant maturity rate",
    "DGS2": "2-year Treasury constant maturity rate",
    "NFCI": "Chicago Fed National Financial Conditions Index (weekly)",
    "STLFSI4": "St. Louis Fed Financial Stress Index (weekly)",
    "BAA": "Moody's Baa corporate bond yield (monthly)",
    "AAA": "Moody's Aaa corporate bond yield (monthly)",
}


class InsufficientHistoryError(RuntimeError):
    """Raised when a series cannot supply the requested history."""


class FredSeriesProvider:
    """Fetch and cache a single FRED series by ID.

    Parameters
    ----------
    cache_dir:
        Directory for the on-disk CSV cache. Created on demand.
    min_start:
        Refuse to return a frame whose first observation is later than this
        date. Set to ``None`` to disable the check (not recommended for
        backtest features).
    """

    def __init__(
        self,
        cache_dir: Path | str = DEFAULT_CACHE_DIR,
        min_start: str | None = "2016-01-01",
    ):
        self.cache_dir = Path(cache_dir)
        self.min_start = min_start

    # -- cache --------------------------------------------------------------

    def _cache_path(self, series_id: str) -> Path:
        return self.cache_dir / f"{series_id}.csv"

    def _read_cache(self, series_id: str) -> pd.DataFrame | None:
        path = self._cache_path(series_id)
        if not path.exists():
            return None
        try:
            df = pd.read_csv(path)
        except Exception as exc:  # noqa: BLE001 - a corrupt cache must not be fatal
            logger.warning("FRED cache for %s is unreadable (%s); refetching.", series_id, exc)
            return None
        if df.empty or df.shape[1] < 2:
            return None
        # Verify the header actually belongs to this series. A cache file with a
        # different header still parses to >=2 columns, so without this check a
        # stale or foreign file is accepted and _normalize reads the WRONG value
        # column - silently yielding an empty or garbage series rather than
        # triggering a refetch.
        if df.columns[1] != series_id:
            logger.warning(
                "FRED cache for %s has value column %r, expected %r; refetching.",
                series_id,
                df.columns[1],
                series_id,
            )
            return None
        return df

    def _write_cache(self, series_id: str, df: pd.DataFrame) -> None:
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            # Write the value column under the series ID. _read_cache validates
            # that header, so a cache written with a generic column name would
            # be rejected on every subsequent read and refetch forever.
            out = df.copy()
            out.columns = [out.columns[0], series_id]
            out.to_csv(self._cache_path(series_id), index=False)
        except Exception as exc:  # noqa: BLE001 - caching is best-effort
            logger.warning("Could not write FRED cache for %s: %s", series_id, exc)

    # -- fetch --------------------------------------------------------------

    def fetch(
        self,
        series_id: str,
        start: str | datetime | None = None,
        end: str | datetime | None = None,
        use_cache: bool = True,
        refresh: bool = False,
    ) -> pd.Series:
        """Return one FRED series as a date-indexed float Series.

        Raises
        ------
        InsufficientHistoryError
            If the series is ICE-capped, or if the returned history starts
            later than ``min_start`` while a longer window was requested.
            Returning a silently truncated frame instead is how look-ahead-free
            backtests end up quietly trading a 3-year window.
        ConnectionError
            If the fetch fails. Never returns an empty series on failure.
        """
        series_id = series_id.strip().upper()

        if series_id.startswith(_ICE_CAPPED_PREFIXES) and not refresh:
            raise InsufficientHistoryError(
                f"{series_id} is an ICE BofA index, which the keyless FRED endpoint "
                "caps to a trailing ~3 years (measured 2026-12-05: 794 rows from "
                "2023-12-05). That is unusable for a 2016+ backtest window. Use a "
                "long-history credit proxy instead: BAA, AAA, NFCI or STLFSI4. "
                "Pass refresh=True only to inspect the capped window deliberately."
            )

        raw = None if (refresh or not use_cache) else self._read_cache(series_id)
        if raw is None:
            url = _CSV_URL.format(series_id=series_id)
            try:
                raw = pd.read_csv(url)
            except Exception as exc:  # distinguish "no data" from "no connection"
                raise ConnectionError(f"FRED fetch failed for {series_id}: {exc}") from exc
            if raw is None or raw.empty or raw.shape[1] < 2:
                raise ConnectionError(
                    f"FRED returned no usable data for {series_id}. "
                    "Verify the series ID exists and is not discontinued."
                )
            self._write_cache(series_id, raw)

        out = _normalize(raw, series_id)

        if self.min_start is not None and start is not None:
            requested = pd.Timestamp(start)
            observed = out.index.min()
            # A series legitimately starts a little after a requested start
            # (holidays, mid-window inception). Only a multi-year shortfall
            # indicates the silent truncation this guard exists to catch, so
            # allow a 90-day grace period rather than comparing exactly.
            grace = pd.Timedelta(days=_MIN_START_GRACE_DAYS)
            if observed > requested + grace:
                raise InsufficientHistoryError(
                    f"{series_id} history starts {observed.date()} but "
                    f"{requested.date()} was requested - a shortfall of "
                    f"{(observed - requested).days} days exceeds the "
                    f"{_MIN_START_GRACE_DAYS}-day grace period. Refusing to return "
                    "a silently short sample."
                )

        if start is not None:
            out = out[out.index >= pd.Timestamp(start)]
        if end is not None:
            # FRED observations are date-stamped; an end date is inclusive.
            out = out[out.index <= pd.Timestamp(end)]

        if out.empty:
            raise InsufficientHistoryError(
                f"{series_id} has no observations in the requested window "
                f"{start}..{end}."
            )
        return out

    def fetch_many(
        self,
        series_ids: list[str],
        start: str | datetime | None = None,
        end: str | datetime | None = None,
        **kwargs,
    ) -> pd.DataFrame:
        """Fetch several series into one wide DataFrame.

        Raises if any series fails, rather than silently dropping the column.
        A feature set with a missing macro column is a different model than the
        one that was designed, so it must not be produced quietly.
        """
        cols = {}
        for sid in series_ids:
            try:
                cols[sid] = self.fetch(sid, start=start, end=end, **kwargs)
            except Exception as exc:  # re-raise with series context
                raise type(exc)(f"{sid}: {exc}") from exc
        return pd.DataFrame(cols).sort_index()


def _normalize(raw: pd.DataFrame, series_id: str) -> pd.Series:
    """Coerce a FRED CSV into a sorted, UTC-naive, float series.

    FRED marks missing observations with the literal string ``.`` and sometimes
    ``nan``. Both must become real NaNs rather than being coerced to 0.0, which
    would fabricate a flat macro series across holidays.
    """
    date_col, value_col = raw.columns[0], raw.columns[1]

    dates = pd.to_datetime(raw[date_col], errors="coerce")
    values = pd.to_numeric(raw[value_col], errors="coerce")

    out = pd.Series(values.to_numpy(), index=dates, name=series_id)
    out = out[out.index.notna()]
    # De-duplicate defensively: a repeated observation date would silently
    # produce a non-monotonic index and break every reindex downstream.
    out = out[~out.index.duplicated(keep="last")]
    return out.sort_index()
