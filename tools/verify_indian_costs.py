"""Independent verification of the Indian cost model.

Recomputes every figure from the raw statutory rates (NOT by calling the
model's own arithmetic) and compares against IndianCostModel. Also runs
mutation checks to prove the test suite catches rate regressions.
"""
import sys

sys.path.insert(0, ".")
from src.backtest.india_costs import IndianCostModel, Segment, Side  # noqa: E402

print("=" * 74)
print("A. INDEPENDENT RECOMPUTE vs MODEL (statutory rates typed by hand)")
print("=" * 74)

# Hand-typed rates, deliberately NOT imported from the model.
STT_BUY = 0.001
STT_SELL = 0.001
EXCH = 0.0000307
SEBI = 10.0 / 1e7
STAMP = 0.00015
GST = 0.18
DP = 15.34


def hand_roundtrip(v):
    brok = 0.0
    stt = v * (STT_BUY + STT_SELL)
    exch = v * 2 * EXCH
    sebi = v * 2 * SEBI
    stamp = v * STAMP
    gst = GST * (brok + exch + sebi)
    return brok + stt + exch + sebi + stamp + gst + DP


m = IndianCostModel("zerodha")
print(f"  {'ticket':>10s} {'hand Rs':>10s} {'model Rs':>10s} {'delta':>9s} "
      f"{'hand bps':>9s} {'model bps':>9s}")
ok = True
for v in (2_000, 3_500, 5_000, 10_000, 100_000, 1_000_000):
    h = hand_roundtrip(v)
    mo = m.round_trip_rupees(v)
    hb, mb = h / v * 10_000, m.round_trip_bps(v)
    d = abs(h - mo)
    flag = "OK" if d < 0.01 else "MISMATCH"
    if d >= 0.01:
        ok = False
    print(f"  Rs{v:>9,} {h:>10.2f} {mo:>10.2f} {d:>9.4f} {hb:>9.2f} {mb:>9.2f}  {flag}")
print(f"\n  -> model matches hand recompute: {ok}")

print()
print("=" * 74)
print("B. COMPONENT AUDIT: is GST really excluding STT/stamp?")
print("=" * 74)
leg = m.leg(100_000, Side.BUY, Segment.DELIVERY)
print(f"  brokerage  Rs{leg.brokerage:>8.2f}")
print(f"  stt        Rs{leg.stt:>8.2f}")
print(f"  exchange   Rs{leg.exchange:>8.2f}")
print(f"  sebi       Rs{leg.sebi:>8.4f}")
print(f"  stamp      Rs{leg.stamp_duty:>8.2f}")
print(f"  gst        Rs{leg.gst:>8.4f}")
gst_base = leg.brokerage + leg.exchange + leg.sebi
print(f"\n  GST base (brok+exch+sebi) = Rs{gst_base:.4f}")
print(f"  18% of base               = Rs{0.18 * gst_base:.4f}  (model: Rs{leg.gst:.4f})")
wrong = 0.18 * (gst_base + leg.stt + leg.stamp_duty)
print(f"  18% INCLUDING stt+stamp   = Rs{wrong:.4f}  <- the common error")
print(f"  model correctly EXCLUDES stt/stamp: {abs(leg.gst - 0.18 * gst_base) < 1e-9}")

print()
print("=" * 74)
print("C. WHY A FLAT-BPS US MODEL FAILS FOR INDIA")
print("=" * 74)
us = 9.5 * 2
print(f"  US flat model round trip = {us:.1f} bps (assumes no fixed fee)")
print(f"  {'ticket':>10s} {'India bps':>10s} {'understated by':>16s}")
for v in (2_000, 3_500, 5_000, 10_000, 50_000, 100_000, 1_000_000):
    ib = m.round_trip_bps(v)
    print(f"  Rs{v:>9,} {ib:>10.1f} {ib / us:>15.2f}x")

print()
print("=" * 74)
print("D. BREAK-EVEN MOVE (gross return needed to cover cost)")
print("=" * 74)
for v in (2_000, 3_500, 10_000):
    print(f"  Rs{v:>7,}: price must move {m.break_even_move_bps(v):.1f} bps "
          f"({m.break_even_move_bps(v)/100:.2f}%) to break even")

print()
print("=" * 74)
print("E. MUTATION TESTS: does the suite catch a wrong rate?")
print("=" * 74)
import subprocess  # noqa: E402

MUTATIONS = [
    ("SEBI fee 10/1e7 -> 0.0001 (the 1bp trap)",
     "_SEBI_FEE = 10.0 / 1e7", "_SEBI_FEE = 0.0001"),
    ("GST base wrongly includes STT",
     "gst = _GST_RATE * (brok + exch + sebi)",
     "gst = _GST_RATE * (brok + exch + sebi + stt)"),
    ("DP charge removed from delivery sell",
     "dp = self.schedule.dp_charge", "dp = 0.0"),
    ("Delivery STT sell leg zeroed (buy-only bug)",
     'Segment.DELIVERY: (0.001, 0.001, "value"),',
     'Segment.DELIVERY: (0.001, 0.0, "value"),'),
    ("stt_rate_for picks earliest not latest regime",
     "rate = applicable[-1][1]", "rate = applicable[0][1]"),
    ("Stamp duty charged on BOTH sides",
     "stamp = value * _STAMP[segment] if side is Side.BUY else 0.0",
     "stamp = value * _STAMP[segment]"),
]

src_path = "src/backtest/india_costs.py"
orig = open(src_path, encoding="utf-8").read()
results = []
for label, old, new in MUTATIONS:
    if old not in orig:
        results.append((label, "PATTERN-NOT-FOUND", ""))
        continue
    open(src_path, "w", encoding="utf-8").write(orig.replace(old, new, 1))
    try:
        p = subprocess.run(
            [sys.executable, "-m", "pytest", "tests/test_india_costs.py",
             "-q", "--no-header", "-p", "no:randomly"],
            capture_output=True, text=True, timeout=180,
            env={**__import__("os").environ, "PYTHONPATH": "."},
        )
        tail = [ln for ln in p.stdout.splitlines() if "passed" in ln or "failed" in ln]
        verdict = "CAUGHT" if p.returncode != 0 else "ESCAPED"
        results.append((label, verdict, tail[-1] if tail else ""))
    finally:
        open(src_path, "w", encoding="utf-8").write(orig)

for label, verdict, detail in results:
    print(f"  [{verdict:>17s}] {label}")
    if detail:
        print(f"                        {detail}")

print()
print("=" * 74)
print("F. FINAL STATE")
print("=" * 74)
p = subprocess.run(
    [sys.executable, "-m", "pytest", "tests/test_india_costs.py",
     "-q", "--no-header", "-p", "no:randomly"],
    capture_output=True, text=True, timeout=180,
    env={**__import__("os").environ, "PYTHONPATH": "."},
)
print("  " + "\n  ".join(p.stdout.strip().splitlines()[-3:]))
