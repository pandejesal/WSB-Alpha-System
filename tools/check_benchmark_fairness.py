"""Check the excess-return benchmark for unfairness.

The strategy pays Indian costs; the equal-weight benchmark currently does not.
That is arguably correct (a passive index holder also pays costs, but far
less often) but it must be a deliberate, quantified choice, not an accident.
This measures the size of the effect.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from src.backtest.india_costs import IndianCostModel, Segment, Side  # noqa: E402
from src.backtest.metrics import safe_sharpe
from tools.run_india_hunt import _load_panels  # noqa: E402

print("loading panels...")
close, tv = _load_panels(adjust=True)

print()
print("=" * 76)
print("A. WHAT THE BENCHMARK COSTS IF IT REBALANCES")
print("=" * 76)
m = IndianCostModel("zerodha")
# A passive equal-weight book rebalanced annually vs monthly.
for label, rebal_per_year in (("annual", 1), ("quarterly", 4), ("monthly", 12)):
    # Assume full turnover of the book at each rebalance, split across N names.
    for n_names in (1, 3, 10, 50):
        ticket = 10_000 / n_names
        bps = m.round_trip_bps(ticket)
        annual_drag_bps = bps * rebal_per_year
        print(f"  {label:9s} rebalance, {n_names:>2} names @ Rs{ticket:>7,.0f}: "
              f"{bps:>6.1f} bps/trip -> {annual_drag_bps:>7.1f} bps/yr")
    print()

print("=" * 76)
print("B. HOW MUCH DOES THAT MATTER FOR A G6 EXCESS DECISION?")
print("=" * 76)
print("  G6 requires excess > 0 bps/yr net of strategy costs.")
print("  If the benchmark were also charged costs, the strategy's excess would")
print("  IMPROVE (the benchmark would look worse), so the current treatment is")
print("  CONSERVATIVE for the strategy, not favourable.")
print()
print("  Quantified: an annually-rebalanced 50-name passive book costs")
annual_50 = m.round_trip_bps(10_000 / 50) * 1
print(f"    {annual_50:.1f} bps/yr")
print(f"  A monthly-rebalanced 3-name book costs")
monthly_3 = m.round_trip_bps(10_000 / 3) * 12
print(f"    {monthly_3:.1f} bps/yr")
print()
print("  => The strategy pays ~{:.0f}x the benchmark's cost at these settings.".format(
    monthly_3 / max(annual_50, 1e-9)))
print("     Charging the benchmark nothing is the harsher test. Keep it.")

print()
print("=" * 76)
print("C. VERIFY THE BENCHMARK SERIES IS ACTUALLY COMPUTED AS EXPECTED")
print("=" * 76)
from src.backtest.india_hunt import HuntConfig, build_point_in_time_universe  # noqa: E402

cfg = HuntConfig(
    family="bench_check", signal_name="momentum",
    universe_size=200, liquidity_floor_rupees=10_000_000.0,
    liquidity_lookback_days=63, min_history_days=300,
)
uni = build_point_in_time_universe(close, tv, cfg)
bench = close.pct_change().where(uni).mean(axis=1)
print(f"  benchmark series length: {len(bench)}")
print(f"  non-null: {int(bench.notna().sum())}")
print(f"  mean daily: {bench.mean():.6f}")
print(f"  annualised: {bench.mean()*252*100:.2f}%")
print(f"  annualised vol: {bench.std()*np.sqrt(252)*100:.2f}%")
print(f"  annualised Sharpe (rf=0): "
      f"{safe_sharpe(bench, periods=252):.3f}")

# Compare against the actual Nifty 50 price index over the same window.
import yfinance as yf
nifty = yf.download("^NSEI", start="2015-01-01", end="2026-11-30",
                    progress=False, auto_adjust=True)
if isinstance(nifty.columns, pd.MultiIndex):
    nifty.columns = nifty.columns.get_level_values(0)
nifty_ret = nifty["Close"].pct_change().dropna()
common = bench.index.intersection(nifty_ret.index)
print()
print(f"  overlap with ^NSEI: {len(common)} sessions")
if len(common) > 500:
    b_al = bench.reindex(common)
    n_al = nifty_ret.reindex(common)
    corr = b_al.corr(n_al)
    print(f"  correlation with Nifty 50 daily returns: {corr:.3f}")
    print(f"  equal-weight universe annualised: {b_al.mean()*252*100:.2f}%")
    print(f"  Nifty 50 annualised:                {n_al.mean()*252*100:.2f}%")
    print(f"  difference: {(b_al.mean()-n_al.mean())*252*100:+.2f}%/yr")
    print()
    print("  NOTE: the equal-weight universe includes mid/small caps above the")
    print("  Rs1cr floor, so it is NOT the Nifty 50. A high correlation with a")
    print("  positive spread is expected and is a sanity check, not a target.")

print()
print("=" * 76)
print("D. DIVIDEND OMISSION: HOW BIG IS THE HANDICAP?")
print("=" * 76)
print("  The factor table covers split/bonus/consolidation only.")
print("  Indian large-cap dividend yield is roughly 1.2-1.5%/yr.")
print("  The strategy holds 1-3 names, so the realised dividend capture is")
print("  lumpy and name-dependent, but the benchmark is broad.")
print()
print("  Direction: BOTH strategy and benchmark are price-return, so the")
print("  omission cancels in the excess calculation to first order.")
print("  It does NOT cancel in absolute return, so any comparison against a")
print("  published total-return figure would be wrong by ~1.2-1.5%/yr.")
print("  This is why the spec benchmarks against a price index, not a TRI.")
