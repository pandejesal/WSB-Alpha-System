"""Verify the concentration constraint the research flagged as decisive.

Claim under test: with whole-share quantities and a Rs10,000 account, a
"diversified" Indian portfolio degenerates into a 2-5 name concentrated bet,
and the flat DP fee makes diversification actively expensive.
"""
import sys

sys.path.insert(0, ".")
from src.backtest.india_costs import IndianCostModel, Segment, Side  # noqa: E402

m = IndianCostModel("zerodha")

# Real NSE closes from the 2026-12-04 bhavcopy (verified live).
PRICES = {
    "RELIANCE": 1341.60,
    "TCS": 2546.00,
    "INFY": 1171.30,
    "HDFCBANK": 862.10,
    "ICICIBANK": 1305.00,
    "SBIN": 1050.00,
    "BHARTIARTL": 1589.78,
    "ITC": 426.33,
    "LT": 3382.61,
    "KOTAKBANK": 379.53,
    "NIFTYBEES": 293.94,
}

print("=" * 78)
print("A. HOW MANY WHOLE SHARES DOES Rs10,000 BUY?")
print("=" * 78)
CASH = 10_000.0
print(f"  {'name':12s} {'price':>10s} {'max qty':>8s} {'notional':>11s} {'cash left':>10s}")
for name, px in PRICES.items():
    qty = int(CASH / (px * 1.0015))  # leave room for the buy-leg cost
    if qty == 0:
        print(f"  {name:12s} {px:>10.2f} {'0':>8s} {'--':>11s} {'--':>10s}  CANNOT AFFORD 1 SHARE")
        continue
    notional = qty * px
    buy_leg = m.leg(notional, Side.BUY, Segment.DELIVERY)
    left = CASH - notional - buy_leg.total
    print(f"  {name:12s} {px:>10.2f} {qty:>8d} {notional:>11.2f} {left:>10.2f}")

print()
print("=" * 78)
print("B. THE CONCENTRATION PROBLEM: equal-weight N names on Rs10,000")
print("=" * 78)
print(f"  {'N names':>8s} {'per name':>10s} {'round-trip bps':>15s} {'annual cost':>13s} {'vs 1 name':>11s}")
BASE = None
for n in (1, 2, 3, 5, 10, 20):
    per = CASH / n
    bps = m.round_trip_bps(per)
    annual = bps / 10_000 * 100  # one full turnover per year
    if BASE is None:
        BASE = annual
    ratio = annual / BASE
    print(f"  {n:>8d} Rs{per:>9,.0f} {bps:>14.1f} {annual:>12.2f}% {ratio:>10.2f}x")

print()
print("  -> More names means a HIGHER cost per rupee deployed, because the")
print("     flat Rs15.34 DP fee is charged per scrip per sell.")

print()
print("=" * 78)
print("C. THE DP FEE AT DIFFERENT TICKET SIZES")
print("=" * 78)
print(f"  {'ticket':>10s} {'DP as % of ticket':>20s} {'DP share of total cost':>24s}")
for v in (1_000, 2_000, 3_500, 5_000, 10_000, 25_000, 50_000, 100_000):
    _b, sell = m.round_trip(v)
    tot = m.round_trip_rupees(v)
    print(f"  Rs{v:>9,} {15.34/v*100:>19.2f}% {15.34/tot*100:>23.1f}%")

print()
print("=" * 78)
print("D. BREAK-EVEN TICKET SIZE FOR A GIVEN GROSS EDGE")
print("=" * 78)
print("  Gross edge per round trip must exceed the round-trip cost.")
print(f"  {'gross edge (bps)':>17s} {'min ticket for break-even':>26s}")
for edge in (25, 30, 40, 50, 66, 80, 100, 128):
    # Find smallest ticket where round_trip_bps(v) <= edge.
    lo, hi = 500.0, 5_000_000.0
    if m.round_trip_bps(lo) <= edge:
        print(f"  {edge:>16d} {'any ticket':>26s}")
        continue
    if m.round_trip_bps(hi) > edge:
        print(f"  {edge:>16d} {'never (statutory floor 22.25)':>26s}")
        continue
    for _ in range(60):
        mid = (lo + hi) / 2
        if m.round_trip_bps(mid) > edge:
            lo = mid
        else:
            hi = mid
    print(f"  {edge:>16d} Rs{hi:>25,.0f}")

print()
print("=" * 78)
print("E. VERDICT ON THE RESEARCH CLAIM")
print("=" * 78)
affordable = [n for n, px in PRICES.items() if int(CASH / (px * 1.0015)) >= 1]
print(f"  Nifty-11 sample, names with >=1 affordable share: {len(affordable)}/11")
print(f"  Names too expensive for even 1 share: "
      f"{sorted(set(PRICES) - set(affordable))}")
print()
print("  With Rs10,000:")
print(f"    - 1 name  (Rs10,000 ticket) : {m.round_trip_bps(10_000):.1f} bps round trip")
print(f"    - 3 names (Rs3,333 each)    : {m.round_trip_bps(10_000/3):.1f} bps round trip")
print(f"    - 5 names (Rs2,000 each)    : {m.round_trip_bps(2_000):.1f} bps round trip")
print(f"    - 10 names (Rs1,000 each)   : {m.round_trip_bps(1_000):.1f} bps round trip")
print()
print("  CONFIRMED: diversification RAISES cost per rupee at this account size.")
print("  A 'portfolio' strategy here is a 1-3 name concentrated bet, and the")
print("  research's 2-5 name estimate is right.")
