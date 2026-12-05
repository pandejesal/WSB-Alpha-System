"""Indian corporate-action adjustment layer.

Why this module exists
----------------------
NSE bhavcopy is the only free source that ships an **unadjusted** price series.
That is an advantage (the adjustment is ours, so it is auditable) and a
liability (a naive return calculation records a 1:1 bonus as a -50% crash).

The free factor table used here is ``stocks.events/data/adjustments.csv``,
verified live on 2026-12-06: 3,058 events, 2,161 ISINs, ex-dates 1995-01-04 to
2026-12-23, all at ``confidence == 1.0``.

**Coverage, stated honestly:**

* ``split`` (1,360 events, subtype ``subdivision``) -- covered.
* ``bonus`` (1,668 events) -- covered.
* ``consolidation`` (30 events) -- covered.
* **Dividends -- NOT covered.**
* **Rights issues -- NOT covered.**
* **Demergers -- NOT covered** (Reliance/JIOFIN, ITC/ITCHOTELS need manual work).

A missing dividend factor means adjusted returns for dividend-heavy names are
**understated** relative to a total-return series. Do not compare an
adjusted-bhavcopy strategy against a Nifty *price* index and call it alpha; the
benchmark should be the TRI (see ``src/data/providers/nifty_index_provider.py``).

Factor semantics (verified against real data)
---------------------------------------------
``factor`` is a **multiplier applied to prices BEFORE the ex-date** so that the
pre-event price is expressed in post-event terms. Worked example from live NSE
data:

* RELIANCE 2024-10-25 raw close = 2655.70
* RELIANCE 2024-10-28 raw close = 1334.35  (1:1 bonus ex-date)
* Table factor for ex-date 2024-10-28 = 0.5
* 2655.70 * 0.5 = 1327.85, i.e. ~1334.35 after the day's real move.

So for a date ``d`` and events with ``ex_date > d``, the adjusted price is
``raw(d) * prod(factor for ex_date > d)``. A ``consolidation`` carries a factor
> 1 (reverse split), which the same product handles without special-casing.

ISIN is the key, not symbol
---------------------------
HDFCBANK appears under **two** ISINs: INE040A01026 (pre-merger, split events in
2011 and 2019) and INE040A01034 (post-merger, bonus 2025-08-26). Keying on
symbol alone would attach the 2025 bonus to the wrong ISIN's history or drop it
entirely. ``isin_after`` (808 rows) records face-value changes that mint a new
ISIN, so a lineage walk is required.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd
import requests

logger = logging.getLogger(__name__)

__all__ = [
    "ADJUSTMENTS_URL",
    "AdjustmentFactorTable",
    "CorporateActionCoverageError",
    "adjust_ohlcv",
]

ADJUSTMENTS_URL = "https://stocks.events/data/adjustments.csv"

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# Event types the factor table provides. Anything outside this set means the
# adjustment is incomplete and callers should be told, not silently trusted.
COVERED_TYPES = frozenset({"split", "bonus", "consolidation"})

# Explicitly NOT covered. Listed so a caller can assert on them.
UNCOVERED_TYPES = frozenset({"dividend", "rights", "demerger", "buyback"})


class CorporateActionCoverageError(RuntimeError):
    """Raised when a requested adjustment is outside the table's coverage."""


@dataclass(frozen=True)
class AdjustmentFactorTable:
    """Immutable wrapper around the factor table.

    ``events`` columns used: ``isin``, ``ex_date``, ``type``, ``factor``,
    ``symbol``, ``confidence``.
    """

    events: pd.DataFrame

    # -- loading --------------------------------------------------------
    @classmethod
    def from_url(
        cls,
        url: str = ADJUSTMENTS_URL,
        timeout: float = 60.0,
        session: requests.Session | None = None,
    ) -> AdjustmentFactorTable:
        sess = session or requests.Session()
        resp = sess.get(url, headers={"User-Agent": _UA}, timeout=timeout)
        if resp.status_code != 200:
            raise RuntimeError(f"factor table fetch failed: HTTP {resp.status_code}")
        return cls.from_csv(io.BytesIO(resp.content))

    @classmethod
    def from_csv(cls, source) -> AdjustmentFactorTable:
        df = pd.read_csv(source)
        required = {"isin", "ex_date", "type", "factor"}
        missing = required - set(df.columns)
        if missing:
            raise ValueError(f"factor table missing columns {sorted(missing)}")

        df = df.copy()
        df["ex_date"] = pd.to_datetime(df["ex_date"], errors="coerce")
        df["factor"] = pd.to_numeric(df["factor"], errors="coerce")
        df["isin"] = df["isin"].astype(str).str.strip()

        bad = df["ex_date"].isna() | df["factor"].isna() | (df["factor"] <= 0)
        if bad.any():
            logger.warning("dropping %d factor rows with bad ex_date/factor", int(bad.sum()))
            df = df[~bad]

        # A factor of exactly 1.0 is a no-op; keeping it would cost work.
        df = df[df["factor"] != 1.0]
        return cls(events=df.sort_values(["isin", "ex_date"]).reset_index(drop=True))

    # -- queries --------------------------------------------------------
    def for_isin(self, isin: str) -> pd.DataFrame:
        sub = self.events[self.events["isin"] == str(isin).strip()]
        return sub.sort_values("ex_date").reset_index(drop=True)

    def for_symbol(self, symbol: str) -> pd.DataFrame:
        """All events for a symbol, across every ISIN in its lineage.

        Use this rather than ``for_isin`` when the caller only has a symbol and
        the name has changed ISIN (HDFCBANK, KOTAKBANK, BAJFINANCE).
        """
        if "symbol" not in self.events.columns:
            raise ValueError("factor table has no 'symbol' column")
        sub = self.events[
            self.events["symbol"].astype(str).str.upper() == str(symbol).strip().upper()
        ]
        return sub.sort_values("ex_date").reset_index(drop=True)

    def isins_for_symbol(self, symbol: str) -> list[str]:
        sub = self.for_symbol(symbol)
        return sorted(sub["isin"].unique().tolist())

    def coverage(self) -> dict[str, int]:
        return self.events["type"].value_counts().to_dict()

    def uncovered_types_present(self) -> set[str]:
        present = set(self.events["type"].astype(str).unique())
        return present - COVERED_TYPES

    # -- factor computation ---------------------------------------------
    def cumulative_factor(
        self,
        isin: str,
        dates: pd.Series | pd.DatetimeIndex,
    ) -> pd.Series:
        """Multiplier for each date: product of factors with ex_date > date.

        Vectorised per event. For each event we multiply all rows strictly
        before the ex-date, which is the definition of a back-adjustment.
        """
        d = pd.DatetimeIndex(pd.to_datetime(pd.Series(dates).values))
        mult = np.ones(len(d), dtype=float)

        for _, row in self.for_isin(isin).iterrows():
            ex = pd.Timestamp(row["ex_date"])
            # Strictly before the ex-date: on the ex-date itself the raw price
            # is already in post-event terms, so it must NOT be scaled.
            mult[d < ex] *= float(row["factor"])

        return pd.Series(mult, index=pd.Series(dates).index if hasattr(dates, "index") else d)

    def cumulative_factor_for_symbol(
        self,
        symbol: str,
        dates: pd.Series | pd.DatetimeIndex,
    ) -> pd.Series:
        """Same as ``cumulative_factor`` but across all ISINs in a lineage.

        This is the correct entry point when the caller keys on symbol,
        because it does not require the caller to know which ISIN was live on
        which date.
        """
        d = pd.DatetimeIndex(pd.to_datetime(pd.Series(dates).values))
        mult = np.ones(len(d), dtype=float)
        for _, row in self.for_symbol(symbol).iterrows():
            ex = pd.Timestamp(row["ex_date"])
            mult[d < ex] *= float(row["factor"])
        return pd.Series(mult, index=pd.Series(dates).index if hasattr(dates, "index") else d)


def adjust_ohlcv(
    df: pd.DataFrame,
    table: AdjustmentFactorTable,
    key: str = "ISIN",
    price_cols: tuple[str, ...] = ("Open", "High", "Low", "Close"),
    volume_col: str = "Volume",
    strict: bool = False,
) -> pd.DataFrame:
    """Back-adjust an OHLCV frame produced by ``NSEBhavcopyProvider``.

    Parameters
    ----------
    df:
        Long-format frame with ``Ticker``, ``Date``, price columns and
        optionally ``ISIN`` / ``Volume``.
    table:
        Loaded ``AdjustmentFactorTable``.
    key:
        ``'ISIN'`` (default, correct) or ``'Ticker'``. ISIN is preferred; a
        symbol-keyed lineage can be ambiguous for names that changed ISIN.
    strict:
        If True, raise ``CorporateActionCoverageError`` when a ticker has no
        ISIN to key on. If False (default), log a warning and leave those rows
        unadjusted -- but note that unadjusted rows will show a bonus as a
        crash, so the warning matters.

    Returns
    -------
    DataFrame with adjusted price columns and an added ``adj_factor`` column.
    Volume is divided by the same factor, which is the correct direction: a
    2-for-1 split doubles share count, so pre-split volume is multiplied by
    the factor's reciprocal.
    """
    if df.empty:
        return df.copy()
    if key not in df.columns:
        raise ValueError(f"frame has no {key!r} column to key adjustments on")

    out = df.copy()
    out["Date"] = pd.to_datetime(out["Date"], errors="coerce")
    out["adj_factor"] = 1.0

    if key == "ISIN":
        missing = out["ISIN"].astype(str).str.strip().isin(("", "nan", "None"))
        if missing.any():
            bad = sorted(out.loc[missing, "Ticker"].unique().tolist())
            msg = f"{len(bad)} ticker(s) lack ISIN and cannot be adjusted: {bad[:10]}"
            if strict:
                raise CorporateActionCoverageError(msg)
            logger.warning(msg)

        for isin, grp in out.groupby("ISIN", sort=False):
            if not str(isin).strip() or str(isin) in ("nan", "None"):
                continue
            if table.for_isin(str(isin)).empty:
                continue
            mult = table.cumulative_factor(str(isin), grp["Date"])
            out.loc[grp.index, "adj_factor"] = mult.to_numpy()
    else:
        for sym, grp in out.groupby("Ticker", sort=False):
            if table.for_symbol(str(sym)).empty:
                continue
            mult = table.cumulative_factor_for_symbol(str(sym), grp["Date"])
            out.loc[grp.index, "adj_factor"] = mult.to_numpy()

    factor = out["adj_factor"].to_numpy()
    for col in price_cols:
        if col in out.columns:
            out[col] = out[col].to_numpy() * factor
    if volume_col in out.columns:
        # Pre-split volume must be scaled UP by 1/factor to stay comparable.
        with np.errstate(divide="ignore", invalid="ignore"):
            scaled = out[volume_col].to_numpy() / factor
        out[volume_col] = np.where(np.isfinite(scaled), scaled, out[volume_col].to_numpy())

    return out
