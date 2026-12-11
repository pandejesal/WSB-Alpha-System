"""Single-source tiered transaction-cost model (W5/B4a).

Extracted verbatim from ``evolve_real._tiered_cost_bps`` (2026-12-11) so the
promotion path and research engines share one implementation. Semantics are
preserved exactly, including the fail-closed tier-aware fallback (never 0).

Commission note: the promotion path uses the B4a retail commission of
2.5 bps (``evolve_real.COST_COMMISSION_BPS``), while
``config/risk_config.py`` declares a canonical 1.0 bp commission. That
discrepancy is pre-existing and explicitly NOT reconciled here: this module
defaults to 2.5 bps to preserve every historical verdict byte-for-byte, and
callers may pass ``commission_bps`` explicitly.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

BTC_FAMILIES = ("btc_vol", "btc_donchian", "btc_regime")
EQUITY_FALLBACK_BPS = 7.5  # B4a retail: 5.0 slippage + 2.5 commission
BTC_FALLBACK_BPS = 17.5  # B4a retail: 15.0 slippage + 2.5 commission
DEFAULT_COMMISSION_BPS = 2.5


def fallback_cost_bps(family: str) -> float:
    """Tier-aware fail-closed fallback (B4a): BTC never falls back to equity bps."""
    return BTC_FALLBACK_BPS if family in BTC_FAMILIES else EQUITY_FALLBACK_BPS


def tiered_cost_bps(close: pd.Series, family: str, commission_bps: float = DEFAULT_COMMISSION_BPS) -> pd.Series:
    """W5 per-asset cost tier, B4a retail honesty (GATESPEC38_TRACKS.md S1).

    Equities: 5-7bps slippage + commission, vol-scaled => 7.5-9.5bps at 2.5bp.
    BTC families: 15-25bps slippage + commission, vol-scaled => 17.5-27.5bps.

    Formula: cost_bps = base_slippage + commission + vol_term
             vol_scalar = rolling_std(20) / median_60
             vol_term = (vol_scalar - 1).clip(0) * scale
               scale=2 for equities (cap 2), scale=10 for BTC (cap 10)
    Tier-aware fallback (7.5 equities / 17.5 BTC, never 0) when vol is
    missing/NaN or on any exception.
    """
    try:
        rets = close.pct_change()
        vol20 = rets.rolling(20).std()
        vol_med = vol20.rolling(60).median()
        vol_scalar = vol20 / vol_med.replace(0, np.nan)
        vol_scalar = vol_scalar.fillna(1.0).clip(lower=0.5, upper=3.0)
        is_btc = family in BTC_FAMILIES
        base = 15.0 if is_btc else 5.0
        scale = 10.0 if is_btc else 2.0
        cap = 10.0 if is_btc else 2.0
        vol_term = (vol_scalar - 1.0).clip(lower=0) * scale
        vol_term = vol_term.clip(upper=cap)
        cost = base + commission_bps + vol_term
        fb = fallback_cost_bps(family)
        cost = cost.fillna(fb).clip(lower=fb)
        return cost
    except Exception:  # noqa: BLE001 - fail-closed fallback is the contract
        try:
            return pd.Series(fallback_cost_bps(family), index=close.index)
        except Exception:  # noqa: BLE001
            fb = fallback_cost_bps(family)
            return pd.Series([fb] * len(close), index=close.index) if len(close) else pd.Series(dtype=float)
