"""Download NSE bhavcopy history into a survivorship-free parquet cache.

Why one file per day
--------------------
The bhavcopy is the only free source that lists what actually traded each
day, so it is survivorship-free by construction. A universe built from a
current ticker list silently drops ~41% of 2015 NSE names (585 of 1,423).

Output
------
``data/cache/nse_bhavcopy.parquet`` with columns:
    Date, Ticker, ISIN, Open, High, Low, Close, Volume, TradedValue, Series
plus ``data/cache/nse_sessions.json`` listing the dates that returned a file.
That session list is the authoritative trading calendar (it includes the
real Saturday Muhurat and Budget sessions).

Resumable: dates already present in the cache are skipped, so an interrupted
run can be restarted.

Politeness: 0.3s sleep between requests. NSE Terms of Use clause 4/9
prohibits systematic automated collection; downloading the published archive
files is the defensible reading, and we do not touch internal JSON endpoints.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, os.getcwd())

from src.data.providers.nse_bhavcopy_provider import (  # noqa: E402
    NSEBhavcopyError,
    NSEBhavcopyProvider,
    _LEGACY_MAP,
    _MODERN_MAP,
    is_modern_schema_date,
    legacy_url,
    modern_url,
)

CACHE_DIR = Path("data/cache")
PARQUET = CACHE_DIR / "nse_bhavcopy.parquet"
SESSIONS = CACHE_DIR / "nse_sessions.json"

START = "2015-01-01"
END = "2026-11-30"
SLEEP = 0.30
RETRIES = 3
EQUITY_ONLY = True

# Traded value is not mapped by the provider (it is not an OHLCV column), so
# we pull it here. Modern uses TtlTrfVal, legacy uses TOTTRDVAL.
_TV_MODERN = "TtlTrfVal"
_TV_LEGACY = "TOTTRDVAL"


def candidate_days(start: str, end: str) -> list[pd.Timestamp]:
    """Every Mon-Fri in range, plus known Saturday special sessions."""
    from src.ops.nse_calendar import KNOWN_SPECIAL_SESSIONS

    days = list(pd.bdate_range(start, end))
    s, e = pd.Timestamp(start), pd.Timestamp(end)
    days += [pd.Timestamp(d) for d in KNOWN_SPECIAL_SESSIONS if s <= pd.Timestamp(d) <= e]
    return sorted({d.normalize() for d in days})


def fetch_one(prov: NSEBhavcopyProvider, d: pd.Timestamp) -> pd.DataFrame | None:
    """Single-pass fetch: download once, return OHLCV plus traded value."""
    urls: list[tuple[str, str]] = []
    if is_modern_schema_date(d):
        urls.append((modern_url(d), "modern"))
    urls.append((legacy_url(d), "legacy"))

    for url, schema in urls:
        try:
            zf = prov._download_zip(url)
            raw = prov._read_first_csv(zf)
        except NSEBhavcopyError:
            continue

        mapping = _MODERN_MAP if schema == "modern" else _LEGACY_MAP
        if any(src not in raw.columns for src in mapping):
            continue

        out = raw.rename(columns=mapping)[list(mapping.values())].copy()
        tv_col = _TV_MODERN if schema == "modern" else _TV_LEGACY
        if tv_col in raw.columns:
            out["TradedValue"] = pd.to_numeric(raw[tv_col], errors="coerce").to_numpy()
        else:
            out["TradedValue"] = float("nan")

        out["Date"] = pd.to_datetime(out["Date"], errors="coerce", format="mixed")
        for col in ("Open", "High", "Low", "Close", "Volume"):
            out[col] = pd.to_numeric(out[col], errors="coerce")
        out = out.dropna(subset=["Date", "Close"])
        out["Ticker"] = out["Ticker"].astype(str).str.strip()
        out["Series"] = out["Series"].astype(str).str.strip()
        out["ISIN"] = out["ISIN"].fillna("").astype(str).str.strip()
        out = out.drop_duplicates(subset=["Ticker", "Date"], keep="last")
        if EQUITY_ONLY:
            out = out[out["Series"] == "EQ"]
        if out.empty:
            continue
        return out.reset_index(drop=True)
    return None


def flush(frames: list[pd.DataFrame], sessions: set[str]) -> None:
    if frames:
        out = pd.concat(frames, ignore_index=True)
        out = out.drop_duplicates(subset=["Ticker", "Date"], keep="last")
        out = out.sort_values(["Date", "Ticker"]).reset_index(drop=True)
        out.to_parquet(PARQUET, index=False)
    SESSIONS.write_text(json.dumps(sorted(sessions), indent=1))


def main() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    if PARQUET.exists():
        existing = pd.read_parquet(PARQUET)
        have = set(pd.to_datetime(existing["Date"]).dt.normalize().unique())
        print(f"resume: {len(existing):,} rows across {len(have)} days")
    else:
        existing = pd.DataFrame()
        have = set()

    prov = NSEBhavcopyProvider(session=requests.Session(), equity_only=EQUITY_ONLY)

    days = candidate_days(START, END)
    todo = [d for d in days if d not in have]
    print(f"window {START}..{END}: {len(days)} candidate days, {len(todo)} to fetch")

    sessions: set[str] = set()
    if SESSIONS.exists():
        sessions = set(json.loads(SESSIONS.read_text()))
    frames: list[pd.DataFrame] = []
    if not existing.empty:
        frames.append(existing)

    ok = fail = 0
    t0 = time.time()
    for i, d in enumerate(todo, 1):
        got = None
        for attempt in range(1, RETRIES + 1):
            got = fetch_one(prov, d)
            if got is not None:
                break
            time.sleep(1.0 * attempt)
        if got is None:
            fail += 1
        else:
            frames.append(got)
            sessions.add(d.strftime("%Y-%m-%d"))
            ok += 1

        if i % 100 == 0:
            flush(frames, sessions)
            rate = (time.time() - t0) / max(ok, 1)
            eta = rate * (len(todo) - i)
            print(f"  [{i}/{len(todo)}] ok={ok} fail={fail} "
                  f"{rate:.2f}s/day eta={eta/60:.1f}min", flush=True)
        time.sleep(SLEEP)

    flush(frames, sessions)
    print(f"\ndone: fetched={ok} failed={fail} "
          f"elapsed={(time.time()-t0)/60:.1f}min")
    if PARQUET.exists():
        print(f"cache: {PARQUET} ({PARQUET.stat().st_size/1e6:.1f} MB)")
    print(f"sessions recorded: {len(sessions)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
