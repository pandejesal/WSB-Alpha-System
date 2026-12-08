"""Shared strict-field helpers (framework strict-2026-09-22).

Pure functions for honest strict-field emission on hunt eval metrics.
No I/O, no network, stdlib only. Never invents statistics: fields that
require saved returns (HAC ``oos_tstat``), gross-vs-net Sharpe
(``cost_haircut``), or signal-level CPCV reruns are reported missing
(fail-closed) instead of estimated.

Strict rules (2026-09-22):
* ``oos_tstat`` mandatory, finite, >= 3.0 (Harvey-Liu-Zhu).
* ``perm_n`` mandatory int >= 200.
* ``perm_method`` must not be iid/plain-shuffle; block / circular /
  stationary / bootstrap pass the method gate.
* ``cost_haircut`` mandatory finite in (0, 1].
* CPCV requires signal-level evidence with purge/embargo >= 5; the legacy
  returns-level proxy disclosure ("no embargo/purge") fails.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

__all__ = [
    "FRAMEWORK_VERSION",
    "TSTAT_HURDLE",
    "PERM_N_MIN",
    "CPCV_PURGE_MIN",
    "CPCV_EMBARGO_MIN",
    "check_tstat",
    "check_perm_n",
    "check_perm_method",
    "check_cost_haircut",
    "check_cpcv_signal",
    "strict_missing_fields",
    "enrich_metrics",
]

FRAMEWORK_VERSION = "strict-2026-09-22"
TSTAT_HURDLE = 3.0
PERM_N_MIN = 200
CPCV_PURGE_MIN = 5
CPCV_EMBARGO_MIN = 5

_IID_MARKS = ("iid", "iid_shuffle", "shuffle_without_block", "plain_shuffle")
_BLOCK_MARKS = ("block", "circular", "stationary", "bootstrap", "cpcv")


def check_tstat(value: Any) -> bool:
    """Mandatory HAC t-stat: finite and >= hurdle, else False."""
    try:
        if value is None:
            return False
        f = float(value)  # type: ignore[arg-type]
        return bool(math.isfinite(f) and f >= TSTAT_HURDLE)
    except Exception:  # noqa: BLE001 - non-numeric fails closed
        return False


def check_perm_n(value: Any) -> Tuple[bool, int]:
    """Mandatory permutation count. Returns (pass, int_value)."""
    try:
        if value is None:
            return False, 0
        n = int(value)  # type: ignore[arg-type]
        return bool(n >= PERM_N_MIN), n
    except Exception:  # noqa: BLE001 - non-numeric fails closed
        return False, 0


def check_perm_method(method: Any) -> Tuple[bool, Optional[bool]]:
    """Ban iid-shuffle nulls. Returns (pass, known_or_None).

    Unknown/empty method passes (legacy) with known=None but is flagged;
    explicit iid marks fail.
    """
    try:
        blob = str(method or "").lower()
    except Exception:  # noqa: BLE001 - unstringifiable fails closed
        return False, False
    if any(m in blob for m in _IID_MARKS):
        return False, True
    if not blob.strip():
        return True, None
    known = any(m in blob for m in _BLOCK_MARKS)
    return True, known


def check_cost_haircut(value: Any) -> Tuple[bool, float]:
    """Mandatory explicit net/gross haircut in (0, 1]. Returns (pass, value)."""
    try:
        if value is None:
            return False, float("nan")
        f = float(value)  # type: ignore[arg-type]
        if math.isfinite(f) and 0.0 < f <= 1.0:
            return True, f
        return False, f
    except Exception:  # noqa: BLE001 - non-numeric fails closed
        return False, float("nan")


def check_cpcv_signal(details: Any) -> Tuple[bool, Dict[str, Any]]:
    """Signal-level CPCV gate. Returns (pass, detail).

    Requires explicit signal-level flag with purge/embargo >= 5.
    Legacy returns-level proxy disclosing no purge/embargo fails.
    """
    try:
        d = details if isinstance(details, dict) else {}
        sig = d.get("cpcv_signal_level", d.get("cpcv_signal", None))
        purge = d.get("cpcv_purge", d.get("purge", d.get("wf_purge", None)))
        embargo = d.get("cpcv_embargo", d.get("embargo", d.get("wf_embargo", None)))
        paths = d.get("cpcv_proxy_paths", d.get("cpcv_paths", None))
        disclosure = str(d.get("cpcv_disclosure", "") or "").lower()
        if sig is True:
            try:
                pi = int(purge) if purge is not None else 0
                ei = int(embargo) if embargo is not None else 0
            except Exception:  # noqa: BLE001 - non-numeric fails
                pi, ei = 0, 0
            ok = pi >= CPCV_PURGE_MIN and ei >= CPCV_EMBARGO_MIN
            return ok, {"signal_level": True, "purge": pi, "embargo": ei}
        if isinstance(paths, list) and len(paths) >= 4:
            proxy = ("no embargo" in disclosure) or ("no purge" in disclosure) or ("returns-level proxy" in disclosure)
            if proxy:
                return False, {"signal_level": False, "reason": "returns-level proxy without purge/embargo"}
            try:
                pi = int(purge) if purge is not None else 0
                ei = int(embargo) if embargo is not None else 0
            except Exception:  # noqa: BLE001
                pi, ei = 0, 0
            ok = pi >= CPCV_PURGE_MIN and ei >= CPCV_EMBARGO_MIN
            return ok, {"signal_level": False, "purge": pi, "embargo": ei}
        return False, {"reason": "missing CPCV paths/signal flag"}
    except Exception:  # noqa: BLE001 - evaluation error fails closed
        return False, {"reason": "cpcv evaluation error"}


def strict_missing_fields(metrics: Dict[str, Any]) -> List[str]:
    """List strict-required fields absent from *metrics* (fail-closed set)."""
    missing: List[str] = []
    try:
        if not check_tstat(metrics.get("oos_tstat", None)):
            # Distinguish missing vs present-but-low: missing fails emission.
            if metrics.get("oos_tstat", None) is None:
                missing.append("oos_tstat (HAC)")
        ok_n, _ = check_perm_n(metrics.get("perm_n", None))
        if not ok_n and metrics.get("perm_n", None) is None:
            missing.append("perm_n (>=200)")
        ok_c, _ = check_cost_haircut(metrics.get("cost_haircut", None))
        if not ok_c and metrics.get("cost_haircut", None) is None:
            missing.append("cost_haircut (net/gross)")
        overlays = metrics.get("overlays", None)
        details = overlays if isinstance(overlays, dict) else metrics
        ok_v, _ = check_cpcv_signal(details)
        if not ok_v:
            missing.append("cpcv_signal_level+purge/embargo")
    except Exception:  # noqa: BLE001 - best-effort listing
        pass
    return missing


def enrich_metrics(
    metrics: Dict[str, Any],
    perm_n: Optional[int] = None,
    perm_method: Optional[str] = None,
) -> Dict[str, Any]:
    """Return an enriched *copy* of metrics with honest strict fields.

    Only emits what the caller lineage-supports (perm_n/method). Never
    invents ``oos_tstat``, ``cost_haircut``, or CPCV signal evidence;
    those remain missing (fail-closed) until hunt scripts persist them.
    Input dict is never mutated.
    """
    out = dict(metrics)
    if perm_n is not None:
        out["perm_n"] = perm_n
    if perm_method is not None:
        out["perm_method"] = perm_method
    out["strict_framework"] = FRAMEWORK_VERSION
    out["strict_missing"] = strict_missing_fields(out)
    return out
