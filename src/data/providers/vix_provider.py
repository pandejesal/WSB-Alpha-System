"""VIX crash-input adapter (7.8 wiring).

Fail-closed data-only adapter that sources ``^VIX`` / ``^VIX9D`` / ``^VIX3M``
plus ``SPY`` and maps the VIX term structure onto the compute-only
``src.risk.crash_risk`` inputs.

Contract:
* ``VixProvider.fetch_crash_inputs`` never raises for data problems
  (network, missing files, bad CSV, non-finite values). It returns
  ``CrashInputs`` when at least a usable ``^VIX`` close exists, else ``None``.
* No trade-execution surface: stdlib + pandas + yfinance only (data fetch
  only; never places/transmits/cancels trades).
* Local CSV fallback: ``market_data_2019_2026/ohlcv/^VIX.csv`` (plus caller
  overrides) so crash wiring works offline / without a VIX feed.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Optional

import pandas as pd

logger = logging.getLogger(__name__)

VIX_TICKER = "^VIX"
VIX9D_TICKER = "^VIX9D"
VIX3M_TICKER = "^VIX3M"
SPY_TICKER = "SPY"

DEFAULT_LOCAL_CSV = "market_data_2019_2026/ohlcv/^VIX.csv"
DEFAULT_ALT_PATHS = [
    "data/vix_fallback.csv",
    "data/^VIX.csv",
    "market_data_2019_2026/ohlcv/SPY.csv",
]

__all__ = [
    "VIX_TICKER",
    "VIX9D_TICKER",
    "VIX3M_TICKER",
    "SPY_TICKER",
    "CrashInputs",
    "VixProvider",
]


@dataclass(frozen=True)
class CrashInputs:
    """Point-in-time VIX crash inputs (immutable)."""

    vix: Optional[float] = None
    vix9d: Optional[float] = None
    vix3m: Optional[float] = None
    spy_close: Optional[float] = None
    term_slope: Optional[float] = None
    as_of: Optional[str] = None
    source: str = "unknown"

    def __post_init__(self) -> None:
        # Auto-fill term_slope = vix3m - vix when both finite and not given.
        if self.term_slope is None and self.vix is not None and self.vix3m is not None:
            try:
                import math

                if math.isfinite(self.vix) and math.isfinite(self.vix3m):
                    object.__setattr__(self, "term_slope", float(self.vix3m - self.vix))
            except Exception:  # noqa: BLE001 - best-effort auto-fill only
                pass


def _finite_or_none(value: Any) -> Optional[float]:
    """Return float(value) when finite and >= 0, else None (fail-closed)."""
    try:
        import math

        f = float(value)
        if not math.isfinite(f):
            return None
        if f < 0:
            return None
        return f
    except Exception:  # noqa: BLE001 - any parse failure is a miss
        return None


def _extract_latest_close(df: Any, ticker: str) -> Optional[float]:
    """Extract latest Close for *ticker* from an OHLCV frame (or None)."""
    try:
        if df is None:
            return None
        import pandas as _pd

        if not isinstance(df, _pd.DataFrame) or df.empty:
            return None
        # Normalize columns case-insensitively.
        colmap = {str(c).lower(): c for c in df.columns}
        ticker_col = colmap.get("ticker", None)
        close_col = colmap.get("close", None)
        date_col = colmap.get("date", colmap.get("datetime", None))
        if close_col is None:
            return None
        sub = df
        if ticker_col is not None:
            try:
                mask = sub[ticker_col].astype(str) == ticker
                if mask.any():
                    sub = sub.loc[mask]
            except Exception:  # noqa: BLE001 - fall back to whole frame
                pass
        if date_col is not None:
            try:
                sub = sub.sort_values(by=date_col)
            except Exception:  # noqa: BLE001 - keep insertion order
                pass
        val = sub[close_col].iloc[-1]
        return _finite_or_none(val)
    except Exception:  # noqa: BLE001 - fail-closed
        return None


def _read_csv_close(path: str, as_of: Optional[str] = None) -> tuple[Optional[float], Optional[str]]:
    """Read latest Close from a local OHLCV CSV. Returns (close, iso_date)."""
    try:
        if not path or not os.path.exists(path):
            return None, None
        df = pd.read_csv(path)
        if df.empty:
            return None, None
        colmap = {str(c).lower(): c for c in df.columns}
        # Date column: prefer date/datetime, else first column.
        date_col = colmap.get("date", colmap.get("datetime", None))
        if date_col is None:
            date_col = list(df.columns)[0]
        close_col = colmap.get("close", colmap.get("adjclose", colmap.get("adj_close", None)))
        if close_col is None:
            # Fall back to first numeric column.
            numeric = df.select_dtypes(include="number")
            if numeric.empty:
                return None, None
            close_col = numeric.columns[-1]
        try:
            dates = pd.to_datetime(df[date_col], errors="coerce")
        except Exception:  # noqa: BLE001 - unparseable dates
            return _finite_or_none(df[close_col].iloc[-1]), None
        closes = pd.to_numeric(df[close_col], errors="coerce")
        frame = pd.DataFrame({"_d": dates, "_c": closes}).dropna(subset=["_c"])
        frame = frame.sort_values(by="_d")
        if as_of is not None:
            try:
                cutoff = pd.to_datetime(as_of, errors="coerce")
                if pd.notna(cutoff):
                    # Compare tz-naive.
                    try:
                        cutoff = cutoff.tz_localize(None)  # type: ignore[attr-defined]
                    except Exception:  # noqa: BLE001 - already naive
                        pass
                    dd = frame["_d"]
                    try:
                        dd = dd.dt.tz_localize(None)  # type: ignore[attr-defined]
                    except Exception:  # noqa: BLE001 - already naive
                        pass
                    filt = frame.loc[dd <= cutoff]
                    if not filt.empty:
                        frame = filt
            except Exception:  # noqa: BLE001 - ignore bad as_of, use latest
                pass
        if frame.empty:
            return None, None
        last = frame.iloc[-1]
        close = _finite_or_none(last["_c"])
        try:
            iso = pd.to_datetime(last["_d"]).strftime("%Y-%m-%d")
        except Exception:  # noqa: BLE001 - date stringify best-effort
            iso = None
        return close, iso
    except Exception:  # noqa: BLE001 - fail-closed
        logger.debug("CSV read failed for %s", path, exc_info=True)
        return None, None


class VixProvider:
    """Fetch VIX term-structure crash inputs (fail-closed, data-only)."""

    def __init__(
        self,
        data_provider: Any = None,
        local_csv_path: str = DEFAULT_LOCAL_CSV,
        alt_paths: Optional[list[str]] = None,
    ) -> None:
        self.data_provider = data_provider
        self.local_csv_path = local_csv_path
        self.alt_paths = list(alt_paths) if alt_paths is not None else list(DEFAULT_ALT_PATHS)

    def _candidate_csv_paths(self) -> list[str]:
        cands: list[str] = []
        for p in [self.local_csv_path, *self.alt_paths]:
            if p:
                cands.append(p)
                # Also try repo-root-anchored variant (provider file lives in
                # src/data/providers/, repo root is 3 levels up).
                try:
                    here = os.path.dirname(os.path.abspath(__file__))
                    root = os.path.abspath(os.path.join(here, "..", "..", ".."))
                    joined = os.path.join(root, p)
                    if joined not in cands:
                        cands.append(joined)
                except Exception:  # noqa: BLE001 - path anchoring best-effort
                    pass
        # Deduplicate preserving order.
        seen: set[str] = set()
        out: list[str] = []
        for c in cands:
            if c not in seen:
                seen.add(c)
                out.append(c)
        return out

    def _fetch_via_injected(self, as_of: Optional[str]) -> Optional[CrashInputs]:
        try:
            dp = self.data_provider
            if dp is None or not hasattr(dp, "fetch_ohlcv"):
                return None
            tickers = [VIX_TICKER, VIX9D_TICKER, VIX3M_TICKER, SPY_TICKER]
            # Window: last 10 calendar days ending at as_of (or today).
            try:
                if as_of is not None:
                    end = pd.to_datetime(as_of) + pd.Timedelta(days=1)
                    start = end - pd.Timedelta(days=10)
                    start_s = start.strftime("%Y-%m-%d")
                    end_s = end.strftime("%Y-%m-%d")
                else:
                    end = pd.Timestamp.today()
                    start = end - pd.Timedelta(days=10)
                    start_s = start.strftime("%Y-%m-%d")
                    end_s = end.strftime("%Y-%m-%d")
            except Exception:  # noqa: BLE001 - bad as_of falls back to latest
                end = pd.Timestamp.today()
                start = end - pd.Timedelta(days=10)
                start_s = start.strftime("%Y-%m-%d")
                end_s = end.strftime("%Y-%m-%d")
            df = dp.fetch_ohlcv(tickers, start_s, end_s)
            vix = _extract_latest_close(df, VIX_TICKER)
            if vix is None:
                return None
            vix9d = _extract_latest_close(df, VIX9D_TICKER)
            vix3m = _extract_latest_close(df, VIX3M_TICKER)
            spy = _extract_latest_close(df, SPY_TICKER)
            term = (vix3m - vix) if (vix3m is not None) else None
            return CrashInputs(
                vix=vix,
                vix9d=vix9d,
                vix3m=vix3m,
                spy_close=spy,
                term_slope=term,
                as_of=as_of,
                source="injected",
            )
        except Exception:  # noqa: BLE001 - fail-closed
            logger.debug("injected provider fetch failed", exc_info=True)
            return None

    def _fetch_via_yfinance(self, as_of: Optional[str]) -> Optional[CrashInputs]:
        try:
            import yfinance as yf  # lazy: keeps top-level surface stdlib+pandas

            tickers = [VIX_TICKER, VIX9D_TICKER, VIX3M_TICKER, SPY_TICKER]
            try:
                df = yf.download(
                    tickers,
                    period="10d",
                    auto_adjust=True,
                    progress=False,
                    threads=False,
                )
            except Exception:  # noqa: BLE001 - network/API failure is a miss
                logger.debug("yfinance download failed", exc_info=True)
                return None
            if df is None or getattr(df, "empty", True):
                return None
            # yfinance returns MultiIndex (field, ticker) or flat frame.
            try:
                import pandas as _pd

                closes = None
                if isinstance(df.columns, _pd.MultiIndex):
                    # Level 0 is field (Close/Adj Close/...), level 1 ticker.
                    l0 = [str(c).lower() for c in df.columns.get_level_values(0)]
                    field = None
                    for cand in ("close", "adj close", "adjclose"):
                        if cand in l0:
                            field = df.columns.get_level_values(0)[l0.index(cand)]
                            break
                    if field is None:
                        return None
                    closes = df[field]
                else:
                    colmap = {str(c).lower(): c for c in df.columns}
                    cc = colmap.get("close", colmap.get("adj close", None))
                    if cc is None:
                        return None
                    closes = df[[cc]]
                    closes.columns = [tickers[0]]
                def _last(t: str) -> Optional[float]:
                    try:
                        if t in closes.columns:
                            s = _pd.to_numeric(closes[t], errors="coerce").dropna()
                            if s.empty:
                                return None
                            return _finite_or_none(s.iloc[-1])
                        return None
                    except Exception:  # noqa: BLE001 - per-ticker miss
                        return None

                vix = _last(VIX_TICKER)
                if vix is None:
                    return None
                vix9d = _last(VIX9D_TICKER)
                vix3m = _last(VIX3M_TICKER)
                spy = _last(SPY_TICKER)
                term = (vix3m - vix) if (vix3m is not None) else None
                return CrashInputs(
                    vix=vix,
                    vix9d=vix9d,
                    vix3m=vix3m,
                    spy_close=spy,
                    term_slope=term,
                    as_of=as_of,
                    source="yfinance",
                )
            except Exception:  # noqa: BLE001 - parse failure is a miss
                logger.debug("yfinance parse failed", exc_info=True)
                return None
        except Exception:  # noqa: BLE001 - yfinance missing is a miss
            logger.debug("yfinance unavailable", exc_info=True)
            return None

    def _fetch_via_csv(self, as_of: Optional[str]) -> Optional[CrashInputs]:
        for path in self._candidate_csv_paths():
            try:
                vix, iso = _read_csv_close(path, as_of)
                if vix is None:
                    continue
                # Sibling legs in the same directory (best-effort; often absent).
                base_dir = os.path.dirname(path)
                def _sib(name: str) -> Optional[float]:
                    sib = os.path.join(base_dir, name) if base_dir else name
                    if not os.path.exists(sib):
                        return None
                    val, _ = _read_csv_close(sib, as_of)
                    return val

                vix9d = _sib("^VIX9D.csv")
                vix3m = _sib("^VIX3M.csv")
                spy = _sib("SPY.csv")
                term = (vix3m - vix) if (vix3m is not None) else None
                return CrashInputs(
                    vix=vix,
                    vix9d=vix9d,
                    vix3m=vix3m,
                    spy_close=spy,
                    term_slope=term,
                    as_of=iso or as_of,
                    source=f"local_csv:{os.path.basename(path)}",
                )
            except Exception:  # noqa: BLE001 - per-path miss
                continue
        return None

    def fetch_crash_inputs(self, as_of: Optional[str] = None) -> Optional[CrashInputs]:
        """Return latest VIX crash inputs, or ``None`` fail-closed.

        Never raises for data problems; unexpected programming errors are
        also swallowed to ``None`` with a debug log (crash wiring must never
        take down paper trading).
        """
        try:
            hit = self._fetch_via_injected(as_of)
            if hit is not None:
                return hit
            hit = self._fetch_via_yfinance(as_of)
            if hit is not None:
                return hit
            return self._fetch_via_csv(as_of)
        except Exception:  # noqa: BLE001 - fail-closed outer guard
            logger.debug("fetch_crash_inputs failed", exc_info=True)
            return None
