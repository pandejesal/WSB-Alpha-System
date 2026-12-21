"""Shared paper-trading analytics over the canonical ops artifact contract.

Both ``scripts/baseline_paper_track.py`` and ``scripts/build_paper_months.py``
used to re-implement month bucketing and monthly PnL with their own parsing of
``docs/data/ops/fills.json``. They now import these helpers (Phase 4 C5), so
there is exactly one interpretation of a fill document:

- the wrapper shape and per-fill schema come from ``src.ops.artifacts``
  (``extract_fills`` validates, ``is_confirmed_fill`` decides what counts);
- a broker-confirmed fill is FILLED/PARTIAL with a positive ``avg_px``
  (PARTIAL fills are real executed quantity and are now included, unlike the
  old ``status == "FILLED"`` checks in the scripts);
- PnL attributes each executed notional to its own month, so partial windows
  stay honest.
"""
from collections import defaultdict

from src.ops.artifacts import extract_fills, is_confirmed_fill


def month_key(ts) -> str | None:
    """'YYYY-MM' from a timestamp string, or None when unusable."""
    try:
        return ts[:7]
    except (TypeError, IndexError):
        return None


def monthly_pnl(fills_doc) -> dict[str, float]:
    """Monthly realized cash flow from confirmed fills.

    Sells add notional, buys subtract it, each in the month of the fill.
    Returns {} when there is no confirmed sell (nothing realized yet).
    """
    if not isinstance(fills_doc, dict):
        return {}
    try:
        fills = extract_fills(fills_doc)
    except ValueError:
        return {}

    monthly: dict[str, float] = defaultdict(float)
    has_any = False
    for fill in fills:
        if not is_confirmed_fill(fill):
            continue
        mk = month_key(fill.get("ts", ""))
        # month_key("") returns "" (ts[:7]); a fill without a timestamp must
        # not create a phantom "" month that counts toward the paper GO gate.
        if not mk:
            continue
        qty = float(fill.get("qty") or 0.0)
        px = float(fill.get("avg_px") or 0.0)
        if fill.get("side") == "sell":
            monthly[mk] += qty * px
            has_any = True
        elif fill.get("side") == "buy":
            monthly[mk] -= qty * px
    if not has_any:
        return {}
    return {k: round(v, 2) for k, v in sorted(monthly.items())}
