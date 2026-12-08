"""NSE bhavcopy data provider (official exchange daily files).

Why bhavcopy and not yfinance or a broker API
---------------------------------------------
Verified 2026-12-06 against live NSE archives:

* **Survivorship-free by construction.** Each file lists what actually traded
  that day, so a name delisted in 2013 is correctly present in the 2012
  universe. A universe built from a current ticker list silently drops ~41%
  of 2015 NSE names (585 of 1,423).
* **Raw prices retained.** NSE bhavcopy is the only free source that ships an
  unadjusted series, so the adjustment layer is ours and is auditable. Kite
  Connect, by contrast, provides *no* unadjusted series and no corporate-action
  API, and excludes ordinary dividends under 2%.
* **Official and final**, free, and one file prices the whole exchange.

Two schemas, with an overlap
----------------------------
* **Modern UDiFF/CMTS** (verified available from 2024-07-04 onward):
  ``BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv.zip`` with columns
  ``TradDt, TckrSymb, SctySrs, ISIN, OpnPric, HghPric, LwPric, ClsPric,
  TtlTradgVol``.
* **Legacy** (verified 404 from 2024-07-08, available before):
  ``cmDDMMMYYYYbhav.csv.zip`` with ``SYMBOL, SERIES, OPEN, HIGH, LOW, CLOSE,
  TOTTRDQTY, TIMESTAMP, ISIN``. Month must be UPPERCASE 3-letter; wrong casing
  returns a polite 404.

An earlier research note claimed the cutover was 2024-07-08 with no overlap.
That is wrong: modern files exist for 2024-07-04 and 2024-07-05, so there is a
two-day overlap window. This module prefers modern and falls back to legacy.

Saturday sessions are real
--------------------------
NSE holds special trading sessions on some Saturdays. Verified live:
2020-11-14 (Muhurat session) has 1,878 rows in the official legacy bhavcopy, and
2025-02-01 (Union Budget Saturday) trades across all Nifty names. **Do not drop
weekend rows** -- that would silently delete real trading sessions. See
``tests/test_nse_bhavcopy_provider.py::TestSaturdaySessions``.

Known limitations (do not paper over these)
-------------------------------------------
* **Raw prices only.** Splits, bonuses and consolidations appear as price
  jumps. Callers MUST apply an adjustment layer (see
  ``src/data/india_corporate_actions.py``) before computing returns.
* **No dividends or rights in the free factor table.** The companion
  ``stocks.events`` table covers splits/bonus/consolidation only.
* **Close definition changed 2026-08-03** for F&O-eligible scrips: CLOSE_PRICE
  became the closing-auction equilibrium price (SEBI circular 16 Jan 2026;
  NSE/CMTR/75479). Non-F&O scrips keep the 30-minute VWAP. A return series
  spanning that date is not methodologically homogeneous for the most liquid
  names. ``CLOSE_METHODOLOGY_CHANGE`` records the date.
* **No index-level volume** is published by NSE.
* **NSE Terms of Use** clause 4/9 prohibits systematic automated collection and
  redistribution. Downloading the published report files is the defensible
  reading; hammering internal JSON endpoints is not. This module only fetches
  the published archive files.
* Exchange files contain occasional defects (flat bars, duplicate rows). This
  module dedupes on (symbol, date) and keeps raw rows rather than patching.
"""

from __future__ import annotations

import io
import logging
import zipfile
from dataclasses import dataclass

import pandas as pd
import requests

from .base import BaseDataProvider

logger = logging.getLogger(__name__)

__all__ = [
    "CLOSE_METHODOLOGY_CHANGE",
    "MODERN_CUTOVER",
    "NSEBhavcopyError",
    "NSEBhavcopyProvider",
    "is_modern_schema_date",
    "legacy_url",
    "modern_url",
]

MODERN_CUTOVER = pd.Timestamp("2024-07-04")
"""Earliest date the modern UDiFF file is verified available (not 2024-07-08)."""

CLOSE_METHODOLOGY_CHANGE = pd.Timestamp("2026-08-03")
"""CLOSE_PRICE for F&O-eligible scrips switched to closing-auction equilibrium."""

_MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN",
           "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
_HEADERS = {"User-Agent": _UA, "Accept": "*/*", "Referer": "https://www.nseindia.com/"}

# Modern UDiFF -> canonical OHLCV column names.
_MODERN_MAP = {
    "TckrSymb": "Ticker",
    "TradDt": "Date",
    "OpnPric": "Open",
    "HghPric": "High",
    "LwPric": "Low",
    "ClsPric": "Close",
    "TtlTradgVol": "Volume",
    "ISIN": "ISIN",
    "SctySrs": "Series",
}

# Legacy -> canonical.
_LEGACY_MAP = {
    "SYMBOL": "Ticker",
    "TIMESTAMP": "Date",
    "OPEN": "Open",
    "HIGH": "High",
    "LOW": "Low",
    "CLOSE": "Close",
    "TOTTRDQTY": "Volume",
    "ISIN": "ISIN",
    "SERIES": "Series",
}

# Series that represent ordinary listed equity. Everything else (SM, BE, BZ,
# ST, GS, GB, N0 ...) is a distinct instrument class with different liquidity
# and settlement, and must not be silently mixed into an equity panel.
EQUITY_SERIES = frozenset({"EQ"})


class NSEBhavcopyError(RuntimeError):
    """Raised when a bhavcopy cannot be fetched or parsed."""


def is_modern_schema_date(d) -> bool:
    """True if ``d`` should be fetched from the modern UDiFF archive."""
    return pd.Timestamp(d) >= MODERN_CUTOVER


def modern_url(d) -> str:
    ts = pd.Timestamp(d)
    return (
        "https://nsearchives.nseindia.com/content/cm/"
        f"BhavCopy_NSE_CM_0_0_0_{ts.strftime('%Y%m%d')}_F_0000.csv.zip"
    )


def legacy_url(d) -> str:
    ts = pd.Timestamp(d)
    if not 1 <= ts.month <= 12:
        raise ValueError(f"bad month for {ts}")
    mon = _MONTHS[ts.month - 1]
    return (
        "https://archives.nseindia.com/content/historical/EQUITIES/"
        f"{ts.year}/{mon}/cm{ts.strftime('%d')}{mon}{ts.year}bhav.csv.zip"
    )


@dataclass(frozen=True)
class _FetchResult:
    frame: pd.DataFrame
    url: str
    schema: str


class NSEBhavcopyProvider(BaseDataProvider):
    """Fetch NSE daily bhavcopy files and normalise them to OHLCV.

    Parameters
    ----------
    session:
        Optional ``requests.Session``. Tests inject a fake; production shares
        one so connection pooling works.
    equity_only:
        Keep only ``Series == 'EQ'``. Default True. Mixing SME (SM), trade-to-
        trade (BE/BZ) and government securities (GS/GB) into an equity panel
        would corrupt both liquidity ranking and return statistics.
    timeout:
        Per-request timeout in seconds.
    """

    def __init__(
        self,
        session: requests.Session | None = None,
        equity_only: bool = True,
        timeout: float = 40.0,
    ) -> None:
        self.session = session or requests.Session()
        self.equity_only = equity_only
        self.timeout = timeout

    # -- HTTP -----------------------------------------------------------
    def _download_zip(self, url: str) -> zipfile.ZipFile:
        try:
            resp = self.session.get(url, headers=_HEADERS, timeout=self.timeout)
        except requests.RequestException as exc:
            raise NSEBhavcopyError(f"request failed for {url}: {exc}") from exc

        # Both exchanges can return 200 with an empty body on holidays, so
        # status alone is not a sufficient check. The threshold only needs to
        # catch a genuinely empty body -- a small-but-valid zip must pass, and
        # the BadZipFile guard below is what actually rejects an HTML error
        # page. (An earlier 1000-byte floor rejected legitimate small files.)
        if resp.status_code != 200:
            raise NSEBhavcopyError(f"{url} -> HTTP {resp.status_code}")
        if len(resp.content) < 100:
            raise NSEBhavcopyError(
                f"{url} -> {len(resp.content)} bytes; likely a holiday/empty body"
            )
        try:
            return zipfile.ZipFile(io.BytesIO(resp.content))
        except zipfile.BadZipFile as exc:
            raise NSEBhavcopyError(f"{url} is not a zip: {exc}") from exc

    @staticmethod
    def _read_first_csv(zf: zipfile.ZipFile) -> pd.DataFrame:
        names = zf.namelist()
        if not names:
            raise NSEBhavcopyError("zip archive is empty")
        raw = zf.read(names[0]).decode("utf-8", errors="replace")
        return pd.read_csv(io.StringIO(raw))

    # -- normalisation --------------------------------------------------
    @staticmethod
    def _normalise(df: pd.DataFrame, schema: str) -> pd.DataFrame:
        mapping = _MODERN_MAP if schema == "modern" else _LEGACY_MAP
        missing = [src for src in mapping if src not in df.columns]
        if missing:
            raise NSEBhavcopyError(
                f"{schema} bhavcopy missing expected columns {missing}; "
                f"got {list(df.columns)[:20]}"
            )
        out = df.rename(columns=mapping)[list(mapping.values())].copy()

        # Legacy TIMESTAMP is 'DD-MMM-YYYY'; modern TradDt is ISO.
        out["Date"] = pd.to_datetime(out["Date"], errors="coerce", format="mixed")
        for col in ("Open", "High", "Low", "Close", "Volume"):
            out[col] = pd.to_numeric(out[col], errors="coerce")

        # Drop rows we cannot place on a timeline or price. A NaN close would
        # otherwise propagate into returns as a silent gap.
        out = out.dropna(subset=["Date", "Close"])
        out["Ticker"] = out["Ticker"].astype(str).str.strip()
        out["Series"] = out["Series"].astype(str).str.strip()
        out["ISIN"] = out["ISIN"].fillna("").astype(str).str.strip()

        # Exchange files occasionally carry duplicate/corrected rows. Dedupe
        # on (symbol, date), keeping the last, rather than patching values.
        out = out.drop_duplicates(subset=["Ticker", "Date"], keep="last")
        return out.sort_values(["Ticker", "Date"]).reset_index(drop=True)

    # -- public ---------------------------------------------------------
    def fetch_day(self, date) -> _FetchResult:
        """Fetch and normalise one trading day's bhavcopy.

        Tries the modern archive first for dates at/after ``MODERN_CUTOVER``
        (there is a verified 2024-07-04..07-05 overlap), then the legacy
        archive. Raises ``NSEBhavcopyError`` if neither yields a file, which
        is the normal outcome for weekends and holidays.
        """
        d = pd.Timestamp(date).normalize()
        attempts: list[tuple[str, str]] = []
        if is_modern_schema_date(d):
            attempts.append((modern_url(d), "modern"))
        attempts.append((legacy_url(d), "legacy"))

        errors = []
        for url, schema in attempts:
            try:
                zf = self._download_zip(url)
                raw = self._read_first_csv(zf)
                frame = self._normalise(raw, schema)
                if self.equity_only:
                    frame = frame[frame["Series"].isin(EQUITY_SERIES)]
                if frame.empty:
                    errors.append(f"{schema}: parsed but no EQ rows")
                    continue
                return _FetchResult(frame=frame.reset_index(drop=True), url=url, schema=schema)
            except NSEBhavcopyError as exc:
                errors.append(f"{schema}: {exc}")

        raise NSEBhavcopyError(
            f"no bhavcopy for {d.date()} (weekend/holiday?): " + "; ".join(errors)
        )

    def fetch_ohlcv(
        self,
        tickers: list[str],
        start_date: str,
        end_date: str,
    ) -> pd.DataFrame:
        """Fetch OHLCV for ``tickers`` over a date range.

        One HTTP request per trading day, so a long range is many requests.
        This is deliberately NOT cached here -- ``CacheEngine`` owns caching in
        the chain. Callers doing multi-year backtests should cache aggressively
        and be polite to the exchange.
        """
        want = {t.strip().upper() for t in tickers}
        if not want:
            return pd.DataFrame()

        days = pd.bdate_range(start_date, end_date)
        frames = []
        failures = 0
        for d in days:
            try:
                res = self.fetch_day(d)
            except NSEBhavcopyError:
                failures += 1
                continue
            sel = res.frame[res.frame["Ticker"].str.upper().isin(want)]
            if not sel.empty:
                frames.append(sel)

        if not frames:
            logger.warning(
                "No NSE rows for %d ticker(s) over %s..%s (%d non-trading days)",
                len(want), start_date, end_date, failures,
            )
            return pd.DataFrame()

        out = pd.concat(frames, ignore_index=True)
        return out.sort_values(["Ticker", "Date"]).reset_index(drop=True)

    def fetch_sentiment_feed(self, limit: int) -> pd.DataFrame:
        raise NotImplementedError(
            "NSE bhavcopy carries no sentiment. Use AlpacaNewsProvider for news."
        )
