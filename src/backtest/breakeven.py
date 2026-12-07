"""Break-even-bps: the uniform per-trade cost at which a strategy's edge hits zero.

First-class informational metric (backlog item from the 2026-09-12
scraping-loop report: "break-even-bps gate"). Pure function, no I/O, no
network, no dependency on the cost engine.

Cost-flow reference (read-only, values NOT changed here):
- ``evolve_real.COST_COMMISSION_BPS = 2.5`` (B4a retail honesty).
- Tiered W5: equities 5-7bps slippage + commission vol-scaled
  (total ~7.5-9.5bps); BTC 15-25bps + commission (total ~17.5-27.5bps).
- Net math (untouched): ``net = gross - turnover * (cost_bps / 10000)``.

Analytical solution (linear total return): a uniform ``b`` bps-per-trade
cost zeroes total return when ``sum(gross) - (b / 10000) * sum(turnover)
== 0``, i.e. ``b = sum(gross) / sum(turnover) * 10000``.

The first argument is the per-bar return series NET OF ZERO COST (i.e.
gross/pre-cost returns: strategy returns before any cost deduction).
``turnover`` is the per-bar traded fraction of equity in the same units
the cost engine uses (``pos.diff().abs()`` / weight-change L1).

Guards (fail-closed, return None -- "no edge at any cost"):
- empty inputs, length mismatch raises (loud, caller bug);
- total turnover ~ 0 -> None (a buy-and-hold with no trades has no
  per-trade breakeven);
- total gross <= 0 -> None (a strategy that loses money before costs
  has no edge at any cost).

REPORT WIRING NOTE: there is currently NO clean informational hook in
the eval-record path -- ``backtest()``/``_rotation_result()`` keep the
per-bar "net" series in memory only ("never serialized -- rec keeps
scalars") and ``record_evaluation`` consumes summary JSONs, so no
(gross, turnover) series reaches any recorded eval. Use the opt-in
``attach_breakeven_info`` helper below at call sites that DO hold both
series. It is informational only: gates must never depend on it.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Sequence

import numpy as np

_BPS_PER_UNIT = 10000.0
_TURNOVER_EPS = 1e-12


def _as_vector(values: Any, name: str) -> np.ndarray:
    """Coerce an array-like (list/tuple/ndarray/pd.Series) to float64 1-D.

    NaN is treated as 0.0, matching repo convention (``fillna(0.0)`` in
    ``backtest``/``_rotation_result``). Raises ValueError on anything
    else unusable (wrong ndim, non-numeric, non-finite inf).
    """
    try:
        arr = np.asarray(values, dtype=float).reshape(-1)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"breakeven_bps: {name} is not numeric array-like") from exc
    if arr.size and not np.all(np.isfinite(np.nan_to_num(arr, nan=0.0))):
        raise ValueError(f"breakeven_bps: {name} contains non-finite (inf) values")
    return np.nan_to_num(arr, nan=0.0)


def breakeven_bps(gross_returns: Sequence[float], turnover: Sequence[float]) -> float | None:
    """Uniform bps-per-trade cost that zeroes total (linear) return.

    Returns ``sum(gross) / sum(turnover) * 10000``, or None when no
    break-even exists (zero turnover, or non-positive total gross).
    """
    gross = _as_vector(gross_returns, "gross_returns")
    turn = _as_vector(turnover, "turnover")
    if gross.size == 0 or turn.size == 0:
        return None
    if gross.size != turn.size:
        raise ValueError(
            "breakeven_bps: length mismatch "
            f"(gross={gross.size}, turnover={turn.size})"
        )
    total_turnover = float(turn.sum())
    if not np.isfinite(total_turnover) or total_turnover <= _TURNOVER_EPS:
        return None
    total_gross = float(gross.sum())
    if not np.isfinite(total_gross) or total_gross <= 0.0:
        return None
    return float(total_gross / total_turnover * _BPS_PER_UNIT)


def attach_breakeven_info(
    record: Mapping[str, Any],
    gross_returns: Sequence[float],
    turnover: Sequence[float],
) -> Dict[str, Any]:
    """Return a COPY of an eval record with informational ``breakeven_bps``.

    Opt-in hook for call sites holding both per-bar series. Never
    mutates the input, never raises, never affects gate decisions --
    gates must not read this key. On bad inputs the copy carries
    ``breakeven_bps=None`` (no edge computable).
    """
    out = dict(record)
    try:
        out["breakeven_bps"] = breakeven_bps(gross_returns, turnover)
    except ValueError:
        out["breakeven_bps"] = None
    return out
