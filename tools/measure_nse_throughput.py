"""Measure NSE bhavcopy download throughput to size the backtest window.

The survivorship-free universe requires one file per trading day. This
measures how fast we can fetch politely and projects the total.
"""
import time

import requests

from src.data.providers.nse_bhavcopy_provider import NSEBhavcopyProvider

prov = NSEBhavcopyProvider(session=requests.Session())

DAYS = [
    "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05", "2024-01-08",
    "2024-01-09", "2024-01-10", "2024-01-11", "2024-01-12", "2024-01-15",
    "2024-01-16", "2024-01-17", "2024-01-18", "2024-01-19", "2024-01-22",
]

print("=== throughput test: 15 trading days ===")
ok = 0
fail = 0
t0 = time.time()
for d in DAYS:
    try:
        res = prov.fetch_day(d)
        ok += 1
        print(f"  {d}: {res.schema:7s} {len(res.frame):5d} rows")
    except Exception as e:
        fail += 1
        print(f"  {d}: FAIL {type(e).__name__}")
elapsed = time.time() - t0

print()
print(f"  fetched {ok}/{len(DAYS)} in {elapsed:.1f}s")
print(f"  mean {elapsed/max(ok,1):.2f}s per successful day")
print(f"  failures: {fail}")

per_day = elapsed / max(ok, 1)
for years in (3, 5, 8, 10):
    days = years * 249
    secs = days * per_day
    print(f"  {years:2d}y backtest = {days:5d} files = {secs/60:6.1f} min ({secs/3600:.2f} h)")

print()
print("=== politeness check: does NSE tolerate back-to-back? ===")
print("  No errors above means the current rate is acceptable.")
print("  Adding a small sleep is still wise for a long run.")
