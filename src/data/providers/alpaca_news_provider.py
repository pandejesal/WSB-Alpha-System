"""Benzinga news via the Alpaca News API, as a point-in-time sentiment feed.

Why this exists
---------------
Three independent research sources (``geminiweb``, ``aistudio``, ``agycli``)
flagged timestamped news as the highest-value untapped input in this repo: it
is the only dataset here that is *not* price-derived, so it is the only
candidate for genuinely incremental information rather than a repackaging of
OHLCV. Alpaca's free tier exposes Benzinga headlines back to 2015-01 at
200 requests/minute, which is enough history for a daily-bar backtest.

Point-in-time discipline
------------------------
The whole value of a news feed is that the timestamp is trustworthy. Every row
this provider returns carries ``created_at`` as an explicit UTC timestamp, and
``fetch_news`` never returns a row later than the ``as_of`` cutoff it was given.
Callers must pass ``as_of`` equal to the signal date; passing a far-future
``as_of`` (or omitting it) returns everything and reintroduces look-ahead.
``assert_point_in_time`` is the guard for the backtest path.

Fail-closed on credentials
--------------------------
A missing API key raises rather than returning an empty frame. An empty frame
is indistinguishable from "no news was published", so a silent credential
failure would look like a quiet news day and quietly bias any sentiment signal
toward zero.
"""

from __future__ import annotations

import logging
from datetime import datetime

import pandas as pd

from src.data.providers.base import BaseDataProvider
from src.utils.config import config, get_secret_str

logger = logging.getLogger(__name__)

# Alpaca caps a single page at 50 items; paginate with page_token until the
# token is absent. This bounds a single fetch at max_pages so a caller can
# control cost.
_PAGE_LIMIT = 50
_DEFAULT_MAX_PAGES = 20


class AlpacaNewsProvider(BaseDataProvider):
    """Fetch Benzinga headlines from the Alpaca News API.

    Implements :class:`BaseDataProvider` with news as the sentiment feed.
    ``fetch_ohlcv`` is not applicable and raises.
    """

    def __init__(self, api_key: str | None = None, secret_key: str | None = None):
        self.api_key = api_key if api_key is not None else config.api_keys.alpaca_api_key
        self.secret_key = (
            secret_key if secret_key is not None else get_secret_str(config.api_keys.alpaca_secret_key)
        )
        self.client = None
        if self.api_key and self.secret_key:
            try:
                from alpaca.data.historical import NewsClient

                self.client = NewsClient(self.api_key, self.secret_key)
            except Exception as exc:  # noqa: BLE001 - surface as unavailable, not empty
                logger.error("Failed to initialize Alpaca NewsClient: %s", exc)
                self.client = None

    # -- BaseDataProvider contract ------------------------------------------

    def fetch_ohlcv(self, tickers: list[str], start_date: str, end_date: str) -> pd.DataFrame:
        raise NotImplementedError("AlpacaNewsProvider provides news, not OHLCV bars.")

    def fetch_sentiment_feed(self, limit: int) -> pd.DataFrame:
        """Most recent ``limit`` headlines, no symbol filter, no cutoff."""
        return self.fetch_news(symbols=None, as_of=None, limit=limit)

    # -- News ---------------------------------------------------------------

    def _require_client(self):
        if self.client is None:
            raise ConnectionError(
                "Alpaca NewsClient not initialized. Set ALPACA_API_KEY and "
                "ALPACA_SECRET_KEY; refusing to return an empty news frame, which "
                "is indistinguishable from a genuinely quiet news day."
            )
        return self.client

    def fetch_news(
        self,
        symbols: list[str] | str | None = None,
        start: datetime | str | None = None,
        as_of: datetime | str | None = None,
        limit: int = 1000,
        include_content: bool = False,
        max_pages: int = _DEFAULT_MAX_PAGES,
    ) -> pd.DataFrame:
        """Return headlines, optionally filtered by symbol and time.

        Parameters
        ----------
        symbols:
            Ticker(s) to filter on. ``None`` returns the whole market feed.
        start:
            Earliest ``created_at`` to include.
        as_of:
            **Point-in-time cutoff.** Rows created strictly after this instant
            are dropped. Pass the signal date here. ``None`` disables the
            filter, which is only appropriate for live/exploratory use.
        limit:
            Maximum total rows returned, capped at ``max_pages * _PAGE_LIMIT``.
        include_content:
            Request full article bodies. Off by default - the payloads are
            large and the headline plus summary carry most of the signal.
        max_pages:
            Hard bound on pagination, so a mis-specified window cannot
            silently issue thousands of requests.

        Returns
        -------
        DataFrame with columns
        ``[id, created_at, updated_at, headline, summary, source, url,
        author, symbols]``. Empty with the same columns if the API returns
        nothing within the window.
        """
        client = self._require_client()
        from alpaca.data.requests import NewsRequest

        # NewsRequest.symbols is Optional[str], NOT a list - alpaca-py rejects a
        # list with a pydantic ValidationError. Verified on both the pinned
        # 0.35.0 (requirements.txt) and the installed 0.45.0. Multiple tickers
        # must be passed as one comma-joined string.
        if symbols is None:
            symbols_param = None
        elif isinstance(symbols, str):
            symbols_param = symbols
        else:
            cleaned = [str(s).strip().upper() for s in symbols if str(s).strip()]
            symbols_param = ",".join(cleaned) if cleaned else None

        start_dt = _to_utc(start) if start is not None else None
        as_of_dt = _to_utc(as_of) if as_of is not None else None
        if start_dt is not None and as_of_dt is not None and start_dt > as_of_dt:
            raise ValueError(f"start ({start_dt}) is after as_of ({as_of_dt}); window is empty by construction")

        rows: list[dict] = []
        page_token: str | None = None
        pages = 0

        while pages < max_pages and len(rows) < limit:
            remaining = max(1, min(_PAGE_LIMIT, limit - len(rows)))
            req = NewsRequest(
                symbols=symbols_param,
                start=start_dt,
                end=as_of_dt,
                sort="desc",
                limit=remaining,
                include_content=include_content,
                exclude_contentless=True,
                page_token=page_token,
            )
            try:
                result = client.get_news(req)
            except Exception as exc:  # a read failure must not look like silence
                raise ConnectionError(f"Alpaca news request failed: {exc}") from exc

            batch = getattr(result, "data", None)
            if batch is None and isinstance(result, dict):
                batch = result.get("data", [])
            for item in batch or []:
                rows.append(_row_from_news(item))

            pages += 1
            page_token = getattr(result, "next_page_token", None)
            if page_token is None and isinstance(result, dict):
                page_token = result.get("next_page_token")
            if not page_token:
                break

        df = pd.DataFrame(rows, columns=_COLUMNS)
        if df.empty:
            return df

        df["created_at"] = pd.to_datetime(df["created_at"], utc=True, errors="coerce")
        df["updated_at"] = pd.to_datetime(df["updated_at"], utc=True, errors="coerce")

        # Belt-and-braces: the request already bounded `end`, but enforce the
        # cutoff locally so a server-side default can never leak future rows.
        if as_of_dt is not None:
            before = len(df)
            df = df[df["created_at"].notna() & (df["created_at"] <= as_of_dt)]
            dropped = before - len(df)
            if dropped:
                logger.warning(
                    "Dropped %d news rows created after the as_of cutoff %s "
                    "(server returned more than requested).",
                    dropped,
                    as_of_dt,
                )

        return df.sort_values("created_at").reset_index(drop=True)


_COLUMNS = [
    "id",
    "created_at",
    "updated_at",
    "headline",
    "summary",
    "source",
    "url",
    "author",
    "symbols",
]


def _row_from_news(item) -> dict:
    """Flatten an alpaca-py ``News`` model (or raw dict) into a plain row."""
    if isinstance(item, dict):
        def get(key, default=None):
            return item.get(key, default)
    else:
        def get(key, default=None):
            return getattr(item, key, default)

    return {
        "id": str(get("id", "") or ""),
        "created_at": get("created_at"),
        "updated_at": get("updated_at"),
        "headline": str(get("headline", "") or ""),
        "summary": str(get("summary", "") or ""),
        "source": str(get("source", "") or ""),
        "url": str(get("url", "") or ""),
        "author": str(get("author", "") or ""),
        "symbols": list(get("symbols", []) or []),
    }


def _to_utc(value: datetime | str) -> datetime:
    """Coerce a datetime or ISO string to a timezone-aware UTC datetime."""
    if isinstance(value, (str, datetime)):
        ts = pd.Timestamp(value)
    else:
        ts = pd.Timestamp(value)

    if ts.tzinfo is None:
        # A naive datetime is ambiguous; assume UTC and say so in the log
        # rather than silently shifting by the host's local offset.
        logger.debug("Naive timestamp %s interpreted as UTC.", ts)
        ts = ts.tz_localize("UTC")
    else:
        ts = ts.tz_convert("UTC")
    return ts.to_pydatetime()


def assert_point_in_time(df: pd.DataFrame, as_of: datetime | str) -> None:
    """Raise if ``df`` contains any row created after ``as_of``.

    Call this before a news-derived feature is joined onto a backtest panel.
    A silent look-ahead here is invisible in the equity curve and would
    invalidate every downstream gate result.
    """
    if df is None or df.empty:
        return
    if "created_at" not in df.columns:
        raise ValueError("news frame has no created_at column; cannot verify point-in-time safety")

    cutoff = _to_utc(as_of)
    created = pd.to_datetime(df["created_at"], utc=True, errors="coerce")
    offending = df[created.notna() & (created > cutoff)]
    if not offending.empty:
        raise LookAheadError(
            f"{len(offending)} news rows are timestamped after the as_of cutoff "
            f"{cutoff}. Latest offending timestamp: {created.max()}."
        )


class LookAheadError(RuntimeError):
    """Raised when a point-in-time invariant is violated."""
