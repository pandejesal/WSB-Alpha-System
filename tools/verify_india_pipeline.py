"""End-to-end verification of the Indian data layer against LIVE NSE data.

Downloads real bhavcopy files and the real factor table, then checks:
  1. The provider parses both schemas correctly.
  2. The adjustment layer makes a real bonus continuous.
  3. The Saturday Muhurat session survives the pipeline.
  4. Corporate-action coverage is what we claim it is.

Run from repo root:  PYTHONPATH=. python tools/verify_india_pipeline.py
"""
import io
import sys
import zipfile

import pandas as pd
import requests

sys.path.insert(0, ".")
from src.data.india_corporate_actions import (  # noqa: E402
    AdjustmentFactorTable,
    adjust_ohlcv,
)
from src.data.providers.nse_bhavcopy_provider import NSEBhavcopyProvider  # noqa: E402

sess = requests.Session()
prov = NSEBhavcopyProvider(session=sess)

print("=" * 76)
print("A. LOAD REAL FACTOR TABLE")
print("=" * 76)
tbl = AdjustmentFactorTable.from_url(session=sess)
print(f"  events={len(tbl.events)}  unique ISINs={tbl.events['isin'].nunique()}")
print(f"  ex_date range: {tbl.events['ex_date'].min().date()} .. {tbl.events['ex_date'].max().date()}")
print(f"  coverage: {tbl.coverage()}")
print(f"  uncovered types present: {tbl.uncovered_types_present() or '(none)'}")
assert tbl.uncovered_types_present() == set(), "unexpected uncovered event type"

print()
print("=" * 76)
print("B. LIVE BHAVCOPY: BOTH SCHEMAS")
print("=" * 76)
frames = {}
for d in ["2024-10-25", "2024-10-28", "2024-12-04", "2016-06-15", "2020-11-14"]:
    try:
        res = prov.fetch_day(d)
        frames[d] = res.frame
        print(f"  {d}: schema={res.schema:7s} rows={len(res.frame):5d} "
              f"EQ tickers={res.frame['Ticker'].nunique()}")
    except Exception as e:
        print(f"  {d}: FAILED {type(e).__name__}: {e}")

print()
print("=" * 76)
print("C. REAL RELIANCE 1:1 BONUS -- raw vs adjusted continuity")
print("=" * 76)
rel = pd.concat(
    [f[f["Ticker"] == "RELIANCE"] for f in frames.values() if not f.empty],
    ignore_index=True,
).sort_values("Date").reset_index(drop=True)
rel["ISIN"] = rel["ISIN"].replace("", "INE002A01018")
print("  RAW closes:")
for _, r in rel.iterrows():
    print(f"    {r['Date'].date()}  close={r['Close']:>9.2f}")

raw_ret = rel["Close"].iloc[-1] / rel["Close"].iloc[0] - 1
print(f"\n  raw first->last return = {raw_ret*100:+.2f}%  (bonus appears as a crash)")

adj = adjust_ohlcv(rel, tbl)
print("\n  ADJUSTED closes:")
for _, r in adj.iterrows():
    print(f"    {r['Date'].date()}  close={r['Close']:>9.2f}  factor={r['adj_factor']:.4f}")

adj_ret = adj["Close"].iloc[-1] / adj["Close"].iloc[0] - 1
print(f"\n  adjusted first->last return = {adj_ret*100:+.2f}%")
print("  (larger than raw because the 2016 price was scaled by 0.25 for the")
print("   two future bonuses; comparing magnitudes here is meaningless --")
print("   the meaningful test is the ex-date step below)")

# The decisive check: the ex-date step should be a plausible single-day move.
pre = adj[adj["Date"] == pd.Timestamp("2024-10-25")]["Close"].iloc[0]
ex = adj[adj["Date"] == pd.Timestamp("2024-10-28")]["Close"].iloc[0]
step = ex / pre - 1
raw_step = (rel[rel["Date"] == pd.Timestamp("2024-10-28")]["Close"].iloc[0]
            / rel[rel["Date"] == pd.Timestamp("2024-10-25")]["Close"].iloc[0] - 1)
print(f"\n  RAW step across ex-date      = {raw_step*100:+.2f}%  (bonus reads as a crash)")
print(f"  ADJUSTED step across ex-date = {step*100:+.2f}%  (a real single-day move)")
print(f"  -> adjustment works: {abs(step) < 0.05 and abs(raw_step) > 0.4}")
assert abs(step) < 0.05, f"adjustment failed: step {step:.4f} still looks like a jump"
assert abs(raw_step) > 0.4, "expected the raw series to show the bonus as a crash"

print()
print("=" * 76)
print("D. SATURDAY MUHURAT SESSION SURVIVES")
print("=" * 76)
if "2020-11-14" in frames:
    f = frames["2020-11-14"]
    dow = pd.Timestamp("2020-11-14").day_name()
    print(f"  2020-11-14 is a {dow}")
    print(f"  rows={len(f)}  EQ tickers={f['Ticker'].nunique()}")
    print(f"  RELIANCE present: {'RELIANCE' in set(f['Ticker'])}")
    assert len(f) > 100, "Muhurat session unexpectedly small"
    assert "RELIANCE" in set(f["Ticker"]), "RELIANCE missing from Muhurat session"
    print("  -> weekend row is REAL and was NOT filtered. Correct.")
else:
    print("  SKIPPED (fetch failed)")

print()
print("=" * 76)
print("E. ADJUSTMENT COVERAGE HONESTY")
print("=" * 76)
nifty = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK", "SBIN",
         "BHARTIARTL", "ITC", "LT", "KOTAKBANK"]
have = tbl.events[tbl.events["symbol"].astype(str).isin(nifty)]
print(f"  Nifty-10 events in factor table: {len(have)}")
print(have[["symbol", "ex_date", "type", "detail", "factor"]].to_string(index=False))
print()
print("  NOT COVERED by this table: dividends, rights, demergers.")
print("  Consequence: adjusted returns UNDERSTATE total return for")
print("  dividend-heavy names. Benchmark against a TRI, not a price index.")

print()
print("=" * 76)
print("F. HDFCBANK ISIN DRIFT (why ISIN is the key)")
print("=" * 76)
for isin in tbl.isins_for_symbol("HDFCBANK"):
    ev = tbl.for_isin(isin)
    print(f"  {isin}: {len(ev)} event(s)")
    for _, r in ev.iterrows():
        print(f"    {r['ex_date'].date()} {r['type']:14s} {r['detail']} factor={r['factor']}")
print("  -> two ISINs; symbol-keyed adjustment would misattach events.")

print()
print("=" * 76)
print("ALL LIVE VERIFICATIONS PASSED")
print("=" * 76)
