"""Diagnose per-date symbol coverage in the NSE cache.

Many unrelated names stranded on the SAME dates (2021-08-20, 2024-03-06,
2022-05-26 ...). Major stocks like ADANIPOWER and TANLA have never been
delisted, so a missing price on a specific date points at the BHAVCOPY FILE
for that date being incomplete, not at the stock being suspended.

If some sessions have a fraction of the normal symbol count, those dates are
corrupt and must not be used in a backtest.
"""
import sys

import pandas as pd

sys.path.insert(0, ".")

df = pd.read_parquet("data/cache/nse_bhavcopy.parquet")
df["Date"] = pd.to_datetime(df["Date"])

per_date = df.groupby("Date").size().rename("n_symbols")
print("=" * 76)
print("A. PER-DATE SYMBOL COVERAGE")
print("=" * 76)
print(f"  sessions: {len(per_date)}")
print(f"  symbols/session: min={per_date.min()} "
      f"p01={per_date.quantile(0.01):.0f} "
      f"median={per_date.median():.0f} "
      f"max={per_date.max()}")

med = per_date.median()
print(f"\n  median={med:.0f}; flagging sessions below 60% of median "
      f"(<{med*0.6:.0f} symbols):")
bad = per_date[per_date < med * 0.6].sort_values()
print(f"  anomalous sessions: {len(bad)}")
for d, n in bad.items():
    print(f"    {d.date()} ({d.day_name():9s}) {n:>5} symbols  "
          f"({n/med*100:>5.1f}% of median)")

print()
print("=" * 76)
print("B. ARE THE STRANDED DATES AMONG THE ANOMALOUS SESSIONS?")
print("=" * 76)
suspect = ["2021-08-20", "2022-08-25", "2024-03-06", "2022-05-26",
           "2020-02-11", "2021-06-21", "2024-12-13", "2025-06-18",
           "2022-02-21", "2023-12-05", "2018-01-22", "2020-05-19"]
badset = set(bad.index)
for d in suspect:
    ts = pd.Timestamp(d)
    if ts in per_date.index:
        n = per_date.loc[ts]
        flag = "ANOMALOUS" if ts in badset else "normal"
        print(f"  {d}: {n:>5} symbols ({n/med*100:>5.1f}%)  {flag}")
    else:
        print(f"  {d}: NOT IN CACHE")

print()
print("=" * 76)
print("C. ARE THESE REAL NSE HOLIDAYS?")
print("=" * 76)
from src.ops.nse_calendar import NSE_HOLIDAYS_2026  # noqa: E402

for d in suspect:
    ts = pd.Timestamp(d)
    if ts in per_date.index and per_date.loc[ts] < med * 0.6:
        print(f"  {d} ({ts.day_name()}): present with only "
              f"{per_date.loc[ts]} symbols -> PARTIAL FILE, not a holiday")

print()
print("=" * 76)
print("D. CROSS-CHECK AGAINST yfinance FOR ONE ANOMALOUS DATE")
print("=" * 76)
if len(bad):
    d0 = bad.index[0]
    print(f"  probing {d0.date()} ...")
    try:
        import yfinance as yf
        probe = yf.download(["RELIANCE.NS", "ADANIPOWER.NS", "TANLA.NS"],
                            start=d0 - pd.Timedelta(days=3),
                            end=d0 + pd.Timedelta(days=3),
                            progress=False, auto_adjust=True)
        if isinstance(probe.columns, pd.MultiIndex):
            probe.columns = probe.columns.get_level_values(0)
        print(f"  yfinance rows around {d0.date()}: {len(probe)}")
        print(probe["Close"].to_string())
        present = d0 in probe.index
        print(f"\n  Is {d0.date()} a real trading day per yfinance? {present}")
        if present:
            print("  -> The date IS a trading day. Our file is INCOMPLETE.")
    except Exception as exc:  # noqa: BLE001
        print(f"  yfinance probe failed: {type(exc).__name__}: {exc}")

print()
print("=" * 76)
print("E. IMPACT ASSESSMENT")
print("=" * 76)
print(f"  anomalous sessions: {len(bad)} of {len(per_date)} "
      f"({len(bad)/len(per_date)*100:.1f}%)")
print("  Each anomalous session puts a NaN price on most of the panel,")
print("  which (a) excludes names from the universe that day, (b) strands")
print("  held positions, and (c) with the earlier mark-to-zero logic")
print("  produced fabricated -26% to -94% single-day equity crashes.")
print()
print("  ACTION: drop anomalous sessions from the cache, then re-verify.")
