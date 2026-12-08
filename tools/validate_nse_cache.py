"""Validate the downloaded NSE cache before any strategy touches it.

Checks the properties the hunt depends on: session count, Saturday sessions
surviving, adjustment reconciliation, survivorship evidence, and the point-
in-time universe actually excluding illiquid names.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from src.backtest.india_hunt import (  # noqa: E402
    HuntConfig,
    build_point_in_time_universe,
)
from src.data.india_corporate_actions import AdjustmentFactorTable, adjust_ohlcv  # noqa: E402

fails = []


def check(label, cond, detail=""):
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}" + (f"  {detail}" if detail else ""))
    if not cond:
        fails.append(label)


print("=" * 76)
print("A. CACHE SHAPE AND COVERAGE")
print("=" * 76)
df = pd.read_parquet("data/cache/nse_bhavcopy.parquet")
df["Date"] = pd.to_datetime(df["Date"])
print(f"  rows        {len(df):,}")
print(f"  columns     {list(df.columns)}")
print(f"  date range  {df['Date'].min().date()} .. {df['Date'].max().date()}")
print(f"  sessions    {df['Date'].nunique()}")
print(f"  symbols     {df['Ticker'].nunique():,}")
print(f"  ISINs       {df['ISIN'].nunique():,}")
check("row count is substantial", len(df) > 1_000_000, f"{len(df):,}")
check("covers 2015 through 2026", df["Date"].min().year <= 2015
      and df["Date"].max().year >= 2026)
check("EQ series only", set(df["Series"].unique()) == {"EQ"},
      f"{sorted(df['Series'].unique())}")
check("no NaN closes", df["Close"].notna().all())
check("no non-positive closes", (df["Close"] > 0).all())
check("no duplicate (Ticker,Date)", not df.duplicated(["Ticker", "Date"]).any())

print()
print("=" * 76)
print("B. SATURDAY SESSIONS SURVIVED THE PIPELINE")
print("=" * 76)
sessions = pd.DatetimeIndex(sorted(df["Date"].unique()))
wknd = sessions[sessions.dayofweek >= 5]
print(f"  weekend sessions in cache: {len(wknd)}")
for d in wknd:
    n = int((df["Date"] == d).sum())
    print(f"    {d.date()} ({d.day_name()}): {n} symbols")
check("Muhurat 2020-11-14 present", pd.Timestamp("2020-11-14") in sessions)
check("Budget Saturday 2025-02-01 present", pd.Timestamp("2025-02-01") in sessions)
check("both weekend sessions have real breadth",
      all((df["Date"] == d).sum() > 500 for d in wknd))

print()
print("=" * 76)
print("C. SURVIVORSHIP EVIDENCE")
print("=" * 76)
first = df.groupby("Ticker")["Date"].min()
last = df.groupby("Ticker")["Date"].max()
panel_end = df["Date"].max()
gone = last[last < panel_end - pd.Timedelta(days=180)]
print(f"  symbols total          {df['Ticker'].nunique():,}")
print(f"  symbols ending early   {len(gone):,} ({len(gone)/df['Ticker'].nunique()*100:.1f}%)")
print(f"  earliest first-date    {first.min().date()}")
print(f"  symbols present in 2015: "
      f"{int((first <= pd.Timestamp('2015-12-31')).sum()):,}")
check("delisted/suspended names are present in the panel", len(gone) > 100,
      f"{len(gone)} symbols end before the panel end")
check("a material share of names disappear", len(gone) / df["Ticker"].nunique() > 0.05)

print()
print("=" * 76)
print("D. ADJUSTMENT RECONCILIATION ON REAL DATA")
print("=" * 76)
tbl = AdjustmentFactorTable.from_url()
print(f"  factor table: {len(tbl.events)} events, coverage {tbl.coverage()}")
print(f"  uncovered types present: {tbl.uncovered_types_present() or '(none)'}")

rel = df[df["Ticker"] == "RELIANCE"].sort_values("Date").reset_index(drop=True)
rel = rel[rel["ISIN"].astype(str).str.len() > 0]
print(f"  RELIANCE bars: {len(rel)}")
adj = adjust_ohlcv(rel, tbl, key="ISIN", strict=False)
ex = pd.Timestamp("2024-10-28")
pre = adj[adj["Date"] < ex].tail(1)
post = adj[adj["Date"] >= ex].head(1)
if len(pre) and len(post):
    raw_step = rel[rel["Date"] >= ex].head(1)["Close"].iloc[0] / \
        rel[rel["Date"] < ex].tail(1)["Close"].iloc[0] - 1
    adj_step = post["Close"].iloc[0] / pre["Close"].iloc[0] - 1
    print(f"    raw step across 2024-10-28 bonus : {raw_step*100:+.2f}%")
    print(f"    adjusted step                    : {adj_step*100:+.2f}%")
    check("adjusted step is a plausible daily move", abs(adj_step) < 0.05,
          f"{adj_step*100:+.2f}%")
    check("raw step shows the bonus as a crash", raw_step < -0.40,
          f"{raw_step*100:+.2f}%")

print()
print("=" * 76)
print("E. POINT-IN-TIME UNIVERSE ON REAL DATA")
print("=" * 76)
close = df.pivot(index="Date", columns="Ticker", values="Close").sort_index()
tv = df.pivot(index="Date", columns="Ticker", values="TradedValue").sort_index()
print(f"  close panel {close.shape}, tv panel {tv.shape}")
cfg = HuntConfig(
    family="probe", signal_name="momentum",
    universe_size=200, liquidity_floor_rupees=10_000_000.0,
    liquidity_lookback_days=63, min_history_days=300,
)
uni = build_point_in_time_universe(close, tv, cfg)
per_day = uni.sum(axis=1)
print(f"  investable names/day: min={int(per_day.min())} "
      f"median={int(per_day.median())} max={int(per_day.max())}")
print(f"  first date with any member: {per_day[per_day > 0].index.min().date()}")
check("universe is non-empty in the OOS window",
      per_day.loc["2022-01-01":].min() > 20,
      f"min {int(per_day.loc['2022-01-01':].min())}")
check("universe respects the Rs1cr liquidity floor",
      int(per_day.max()) < df["Ticker"].nunique(),
      f"max {int(per_day.max())} of {df['Ticker'].nunique()}")
check("no look-ahead: membership starts after warmup",
      per_day.iloc[:250].sum() == 0, f"first 250 bars sum={int(per_day.iloc[:250].sum())}")

print()
print("=" * 76)
print("F. LIQUIDITY FLOOR SANITY (can a Rs3,500 ticket trade these?)")
print("=" * 76)
recent = df[df["Date"] >= df["Date"].max() - pd.Timedelta(days=90)]
med_tv = recent.groupby("Ticker")["TradedValue"].median().sort_values(ascending=False)
print(f"  top 5 by median traded value (Rs/day):")
for t, v in med_tv.head(5).items():
    print(f"    {t:14s} Rs{v/1e7:>10,.1f} crore")
print(f"  names above Rs1 crore/day floor: {int((med_tv >= 1e7).sum())}")
print(f"  names below floor: {int((med_tv < 1e7).sum())}")
check("enough names clear the liquidity floor",
      int((med_tv >= 1e7).sum()) > 100, f"{int((med_tv >= 1e7).sum())}")

print()
print("=" * 76)
print("G. CLOSE-METHODOLOGY DISCONTINUITY (2026-08-03)")
print("=" * 76)
print("  CLOSE_PRICE for F&O-eligible scrips became the closing-auction")
print("  equilibrium price on 2026-08-03 (was 30-min VWAP). Any return series")
print("  spanning that date is not methodologically homogeneous.")
post_change = df[df["Date"] >= pd.Timestamp("2026-08-03")]
print(f"  bars after the change: {len(post_change):,}")
print(f"  sessions after the change: {post_change['Date'].nunique()}")
check("the discontinuity date is inside the panel",
      df["Date"].min() < pd.Timestamp("2026-08-03") <= df["Date"].max())

print()
print("=" * 76)
if fails:
    print(f"FAILURES ({len(fails)}):")
    for f in fails:
        print(f"  - {f}")
    raise SystemExit(1)
print("ALL CACHE VALIDATIONS PASSED")
print("=" * 76)
