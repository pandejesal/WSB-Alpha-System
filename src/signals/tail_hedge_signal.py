"""Tail-hedge sleeve signal adapter (B4c, P2 item S8).

Wraps compute-only ``src.risk.crash_risk.evaluate_crash_risk`` into a
LONG/FLAT sleeve signal for the tail_risk_sentinel hunt family.

Status: INACTIVE — registered for autonomous consumption but never traded
until the hunt clears gatespec38 Track 4 + prereg. See
hunts/tail_risk_sentinel/BRIEF.yaml.

Fail-closed: any invalid input yields FLAT with reason (never raises).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

SLEEVE_NAME = "tail_hedge"
SLEEVE_STATUS = "INACTIVE"  # never active until gates pass
HEDGE_SCORE_THRESHOLD = 60.0  # per BRIEF.yaml edge_gate_params


@dataclass(frozen=True)
class TailHedgeSignal:
    """Sleeve signal for the tail-hedge overlay."""

    sleeve: str
    signal: str  # LONG (hedge on) | FLAT (hedge off)
    score: float | None
    level: str
    reason: str
    status: str = SLEEVE_STATUS


def tail_hedge_signal_from_vix(
    crash_inputs: object = None,
    iv_skew: object = None,
    put_call_skew: object = None,
    term_slope: object = None,
    threshold: float = HEDGE_SCORE_THRESHOLD,
) -> TailHedgeSignal:
    """VIX-confirm overlay on the tail-hedge signal. Fail-closed.

    The VIX feed alone can never trigger the hedge: callers must still
    supply the full IV surface (``iv_skew`` + ``put_call_skew``). VIX
    acts only as a confirm/veto gate via its term structure:

    * ``crash_inputs`` missing/unusable (or no usable ``vix``) → FLAT.
    * VIX-only (skew inputs absent) → FLAT (full IV surface required).
    * Full surface scoring LONG **and** VIX backwardation
      (``term_slope`` < 0) → LONG (VIX confirms stress).
    * Full surface scoring LONG but no backwardation → FLAT (VIX veto).
    * Anything else → base signal (usually FLAT).

    ``crash_inputs`` is duck-typed (``vix`` / ``term_slope`` attributes)
    so this module stays stdlib-only and never imports the pandas-backed
    provider. Sleeve status stays INACTIVE until gates pass. Never raises.
    """
    try:
        vix = getattr(crash_inputs, "vix", None)
        vix_slope = getattr(crash_inputs, "term_slope", None)
        try:
            vix_f = float(vix) if vix is not None else None  # type: ignore[arg-type]
            if vix_f is not None and not (vix_f == vix_f and vix_f >= 0):
                vix_f = None
        except (TypeError, ValueError):
            vix_f = None
        try:
            slope_f = float(vix_slope) if vix_slope is not None else None  # type: ignore[arg-type]
            if slope_f is not None and not (slope_f == slope_f):
                slope_f = None
        except (TypeError, ValueError):
            slope_f = None
        if vix_f is None:
            return TailHedgeSignal(
                sleeve=SLEEVE_NAME, signal="FLAT", score=None,
                level="UNKNOWN", reason="vix-unavailable: no usable VIX close",
            )
        if iv_skew is None or put_call_skew is None:
            return TailHedgeSignal(
                sleeve=SLEEVE_NAME, signal="FLAT", score=None,
                level="UNKNOWN", reason="vix-only: full IV surface required (iv_skew + put_call_skew)",
            )
        eff_slope = term_slope if term_slope is not None else slope_f
        base = tail_hedge_signal(iv_skew, put_call_skew, eff_slope, threshold=threshold)
        if base.signal != "LONG":
            return base
        if slope_f is None or slope_f >= 0:
            return TailHedgeSignal(
                sleeve=SLEEVE_NAME, signal="FLAT", score=base.score,
                level=base.level, reason=f"vix-veto: no backwardation (term_slope {slope_f})",
            )
        return TailHedgeSignal(
            sleeve=SLEEVE_NAME, signal="LONG", score=base.score,
            level=base.level, reason=f"{base.reason} + vix-confirm (backwardation {slope_f:.2f})",
        )
    except Exception as exc:  # noqa: BLE001 — fail-closed by design
        logger.warning("tail_hedge_from_vix fail-closed: %s", exc)
        return TailHedgeSignal(
            sleeve=SLEEVE_NAME, signal="FLAT", score=None,
            level="UNKNOWN", reason=f"fail-closed: {exc}",
        )


def tail_hedge_signal(
    iv_skew: object = None,
    put_call_skew: object = None,
    term_slope: object = None,
    threshold: float = HEDGE_SCORE_THRESHOLD,
) -> TailHedgeSignal:
    """Map crash-risk score to a LONG/FLAT hedge signal. Fail-closed."""
    try:
        from src.risk.crash_risk import evaluate_crash_risk

        verdict = evaluate_crash_risk(
            iv_skew,
            put_call_skew,
            term_slope,
            gate_threshold=threshold,
        )
    except Exception as exc:  # noqa: BLE001 — fail-closed by design
        logger.warning("tail_hedge fail-closed: %s", exc)
        return TailHedgeSignal(
            sleeve=SLEEVE_NAME,
            signal="FLAT",
            score=None,
            level="UNKNOWN",
            reason=f"fail-closed: {exc}",
        )
    try:
        score = float(verdict.score) if verdict.score is not None else None
    except (TypeError, ValueError):
        return TailHedgeSignal(
            sleeve=SLEEVE_NAME,
            signal="FLAT",
            score=None,
            level=str(verdict.level),
            reason="fail-closed: non-numeric score",
        )
    if score is not None and score > threshold:
        return TailHedgeSignal(
            sleeve=SLEEVE_NAME,
            signal="LONG",
            score=score,
            level=str(verdict.level),
            reason=f"hedge on: score {score:.1f} > {threshold}",
        )
    return TailHedgeSignal(
        sleeve=SLEEVE_NAME,
        signal="FLAT",
        score=score,
        level=str(verdict.level),
        reason=f"hedge off: score {score} <= {threshold}" if score is not None else "hedge off: no score",
    )
