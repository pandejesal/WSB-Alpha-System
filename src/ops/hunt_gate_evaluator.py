"""
Hunt Factory Edge Gate Evaluator

Evaluates the 7 gates for hunt factory strategy candidates:
G1: In-Sample Sharpe ≥ threshold
G2: Max Drawdown ≤ threshold
G3: Out-of-Sample Sharpe ≥ threshold (Newey-West HAC t-stat)
G4: Permutation Test p-value ≤ 0.05 (block-bootstrap, N≥200)
G5: Walk-Forward validation PASSED (combinatorial purged CV, purge/embargo)
G6: Excess vs Benchmark > 0 (net of costs)
G7: Decay-Adjusted Expected Live Sharpe ≥ minimum viable live Sharpe (NEW)

All gates are PURE functions of data dictionaries — no file I/O, no network.
"""

import json
import logging
import os
from typing import Any, Dict, Tuple, List, Optional
from dataclasses import dataclass

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Default gate thresholds (can be overridden per-family in freeze-block)
DEFAULT_THRESHOLDS = {
    "G1_sharpe_min": 0.5,
    "G2_max_dd": 0.35,
    "G3_oos_sharpe_min": 0.5,
    "G4_perm_p_max": 0.05,
    "G5_wf_min": True,  # boolean pass/fail
    "G6_excess_min": 0.0,
    "G7_decay_sharpe_min": 0.5,  # minimum viable live Sharpe
}

# Decay priors from literature (per-family overrides in freeze-block)
DECAY_PRIORS = {
    "published": 0.58,      # McLean & Pontiff 2016
    "unpublished": 0.32,    # Jensen, Kelly & Pedersen 2023
    "attention_voltarget": 0.45,  # family-specific
    "rotation": 0.50,
    "event_drift": 0.55,
    "tail_risk_sentinel": 0.60,
    "xasset_momentum": 0.65,
    "high_exposure_momentum": 0.55,
    "breadth_timing": 0.60,
    "persistence": 0.65,
    "ensemble": 0.55,
    "spy_ltrend": 0.60,
    "smooth_ensemble": 0.55,
    "ga_beater": 0.55,
    "ta_rules": 0.60,
    "xgboost_exits": 0.60,
    "sentiment_overlay": 0.65,
    "multi_factor": 0.60,
    "vol_regime": 0.55,
    "factor_rotation": 0.55,
    "smooth_trend": 0.60,
}


@dataclass
class GateResult:
    gate: str
    passed: bool
    value: float
    threshold: float
    details: Dict[str, Any]


class HuntGateEvaluator:
    """
    Evaluates the 7 hunt factory edge gates for strategy candidates.
    All methods are PURE functions of data dictionaries.
    """
    
    def __init__(self, thresholds: Dict[str, float] | None = None, decay_prior: float | None = None):
        self.thresholds = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
        self.decay_prior = decay_prior
    
    def evaluate_g1_sharpe(self, metrics: Dict[str, Any]) -> GateResult:
        """G1: In-Sample Sharpe ≥ threshold"""
        sharpe = metrics.get("sharpe", 0.0)
        threshold = self.thresholds.get("G1_sharpe_min", 0.5)
        return GateResult(
            gate="G1",
            passed=sharpe >= threshold,
            value=sharpe,
            threshold=threshold,
            details={"metric": "sharpe"}
        )
    
    def evaluate_g2_max_dd(self, metrics: Dict[str, Any]) -> GateResult:
        """G2: Max Drawdown ≤ threshold"""
        max_dd = metrics.get("max_dd", 1.0)
        threshold = self.thresholds.get("G2_max_dd", 0.35)
        return GateResult(
            gate="G2",
            passed=max_dd <= threshold,
            value=max_dd,
            threshold=threshold,
            details={"metric": "max_dd"}
        )
    
    def evaluate_g3_oos_sharpe(self, metrics: Dict[str, Any]) -> GateResult:
        """G3: Out-of-Sample Sharpe >= threshold AND mandatory Newey-West HAC t-stat.

        Strict (2026-09-22): oos_tstat is MANDATORY. Missing/non-finite t-stat
        fails closed (no fallback to Sharpe-only). Harvey-Liu-Zhu hurdle 3.0.
        """
        oos_sharpe = metrics.get("oos_sharpe", 0.0)
        threshold = self.thresholds.get("G3_oos_sharpe_min", 0.5)
        oos_tstat = metrics.get("oos_tstat", None)
        try:
            import math

            if oos_tstat is None:
                tstat_finite: bool = False
                tstat_val: float = float("nan")
            else:
                tstat_val = float(oos_tstat)  # type: ignore[arg-type]
                tstat_finite = bool(math.isfinite(tstat_val))
        except Exception:  # noqa: BLE001 - non-numeric t-stat fails closed
            tstat_finite = False
            tstat_val = float("nan")
        # Mandatory: missing t-stat fails even when Sharpe passes.
        tstat_pass = bool(tstat_finite and tstat_val >= 3.0)
        return GateResult(
            gate="G3",
            passed=(oos_sharpe >= threshold) and tstat_pass,
            value=oos_sharpe,
            threshold=threshold,
            details={"metric": "oos_sharpe", "oos_tstat": oos_tstat, "tstat_pass": tstat_pass, "strict": True}
        )
    
    def evaluate_g4_permutation(self, metrics: Dict[str, Any]) -> GateResult:
        """G4: Permutation p <= 0.05 with MANDATORY block null (N>=200, iid banned).

        Strict (2026-09-22): perm_n is MANDATORY (>=200, missing fails).
        Null method must be block-based (block_bootstrap, circular_shift,
        stationary_bootstrap); iid-shuffle / plain shuffle / permutation without
        blocking fails closed.
        """
        perm_p = metrics.get("perm_p", 1.0)
        threshold = self.thresholds.get("G4_perm_p_max", 0.05)
        perm_n = metrics.get("perm_n", None)
        try:
            perm_n_int = int(perm_n) if perm_n is not None else 0
        except Exception:  # noqa: BLE001 - non-numeric N fails closed
            perm_n_int = 0
        # Mandatory N>=200 (missing/0 fails).
        perm_n_pass = perm_n_int >= 200
        # Ban iid-shuffle nulls: inspect method fields (default unknown fails
        # only the method check when explicitly iid; missing method is allowed
        # for legacy evals but flagged).
        method_candidates = [
            str(metrics.get(k, "") or "")
            for k in ("perm_method", "permutation_method", "perm_details", "permutation_details")
        ]
        # Also look at nested permutation_details dict if present.
        try:
            det = metrics.get("permutation_details", None)
            if isinstance(det, dict):
                method_candidates.append(str(det.get("method", "") or ""))
            det2 = metrics.get("perm_details", None)
            if isinstance(det2, dict):
                method_candidates.append(str(det2.get("method", "") or ""))
        except Exception:  # noqa: BLE001 - best-effort only
            pass
        blob = " | ".join(method_candidates).lower()
        iid_banned = any(s in blob for s in ("iid", "iid_shuffle", "shuffle_without_block", "plain_shuffle"))
        # Explicit iid fails; block/circular/stationary passes method gate;
        # unknown method is allowed (legacy) but recorded.
        method_pass = not iid_banned
        method_known = any(
            s in blob for s in ("block", "circular", "stationary", "bootstrap", "cpcv")
        ) if blob.strip() else None
        return GateResult(
            gate="G4",
            passed=(perm_p <= threshold) and perm_n_pass and method_pass,
            value=perm_p,
            threshold=threshold,
            details={
                "metric": "perm_p",
                "perm_n": perm_n_int,
                "perm_n_pass": perm_n_pass,
                "method_blob": blob[:200],
                "method_pass": method_pass,
                "method_known": method_known,
                "strict": True,
            }
        )
    
    def evaluate_g5_walk_forward(self, metrics: Dict[str, Any], full_data: Dict[str, Any] | None = None) -> GateResult:
        """G5: Walk-Forward PASSED AND signal-level CPCV with purge/embargo.

        Strict (2026-09-22): WF alone is insufficient. Requires CPCV evidence
        at signal level (not returns-level proxy without purge/embargo).
        Returns-level proxy with 'no embargo/purge' disclosure fails closed.
        """
        # Check multiple possible locations for wf_passed
        wf_passed = metrics.get("wf_passed", None)
        if wf_passed is None:
            wf_passed = metrics.get("wf_ok", None)
        if wf_passed is None:
            # Check in overlays if present (could be at top level or in metrics)
            overlays = metrics.get("overlays", None)
            if overlays is None and full_data is not None:
                overlays = full_data.get("overlays", None)
            if isinstance(overlays, dict):
                wf_passed = overlays.get("wf_ok", None)

        threshold = self.thresholds.get("G5_wf_min", True)
        wf_details: Dict[str, Any] = {}
        try:
            cand = metrics.get("wf_details", None)
            if isinstance(cand, dict) and cand:
                wf_details = cand
            else:
                ov = metrics.get("overlays", None)
                if isinstance(ov, dict) and ov:
                    wf_details = ov
                elif full_data is not None:
                    ov2 = full_data.get("overlays", {})
                    if isinstance(ov2, dict):
                        wf_details = ov2
        except Exception:  # noqa: BLE001 - best-effort only
            wf_details = {}

        # Signal-level CPCV gate: require CPCV block evidence with purge/embargo.
        cpcv_pass = False
        cpcv_detail: Dict[str, Any] = {}
        try:
            # Accept explicit signal-level CPCV flags.
            sig = wf_details.get("cpcv_signal_level", wf_details.get("cpcv_signal", None))
            purge = wf_details.get("cpcv_purge", wf_details.get("purge", wf_details.get("wf_purge", None)))
            embargo = wf_details.get("cpcv_embargo", wf_details.get("embargo", wf_details.get("wf_embargo", None)))
            paths = wf_details.get("cpcv_proxy_paths", wf_details.get("cpcv_paths", None))
            disclosure = str(wf_details.get("cpcv_disclosure", "") or "")
            # Explicit signal-level with purge+embargo passes.
            if sig is True:
                try:
                    purge_i = int(purge) if purge is not None else 0
                    embargo_i = int(embargo) if embargo is not None else 0
                except Exception:  # noqa: BLE001 - non-numeric fails
                    purge_i, embargo_i = 0, 0
                cpcv_pass = purge_i >= 5 and embargo_i >= 5
                cpcv_detail = {"purge": purge_i, "embargo": embargo_i, "signal_level": True}
            elif isinstance(paths, list) and len(paths) >= 4:
                # Legacy returns-level proxy: fail when disclosure admits no
                # purge/embargo (the current hunt briefs' proxy).
                lowered = disclosure.lower()
                proxy_without_purge = ("no embargo" in lowered) or ("no purge" in lowered) or ("returns-level proxy" in lowered)
                if proxy_without_purge:
                    cpcv_pass = False
                    cpcv_detail = {"proxy": True, "signal_level": False, "reason": "returns-level proxy without purge/embargo"}
                else:
                    # Unknown proxy with purge/embargo numbers passes leniently.
                    try:
                        purge_i = int(purge) if purge is not None else 0
                        embargo_i = int(embargo) if embargo is not None else 0
                    except Exception:  # noqa: BLE001
                        purge_i, embargo_i = 0, 0
                    cpcv_pass = purge_i >= 5 and embargo_i >= 5
                    cpcv_detail = {"purge": purge_i, "embargo": embargo_i, "signal_level": False}
            else:
                cpcv_detail = {"reason": "missing CPCV paths/signal flag"}
        except Exception:  # noqa: BLE001 - CPCV check fails closed
            cpcv_pass = False
            cpcv_detail = {"reason": "cpcv evaluation error"}

        passed = (wf_passed == threshold) and cpcv_pass
        return GateResult(
            gate="G5",
            passed=passed,
            value=1.0 if passed else 0.0,
            threshold=1.0 if threshold else 0.0,
            details={"metric": "wf_passed+cpcv_signal", "wf_passed": wf_passed, "cpcv_pass": cpcv_pass, "cpcv": cpcv_detail, "strict": True}
        )
    
    def evaluate_g6_excess(self, metrics: Dict[str, Any]) -> GateResult:
        """G6: Excess vs Benchmark > 0 (net of costs)"""
        excess = metrics.get("excess", 0.0)
        threshold = self.thresholds.get("G6_excess_min", 0.0)
        return GateResult(
            gate="G6",
            passed=excess > threshold,
            value=excess,
            threshold=threshold,
            details={"metric": "excess"}
        )
    
    def evaluate_g7_decay_adjusted_sharpe(
        self, 
        metrics: Dict[str, Any], 
        family: str = "unknown",
        publication_status: str = "unpublished"
    ) -> GateResult:
        """
        G7: Decay-Adjusted Expected Live Sharpe ≥ minimum viable live Sharpe
        
        expected_live_sharpe = IS_sharpe × decay_haircut × cost_haircut
        
        decay_haircut = 1 - decay_rate
        decay_rate estimated from:
        - Exponential decay fit on rolling OOS alpha
        - Family-specific priors from literature
        - Publication status (published ~58%, unpublished ~32%)
        """
        is_sharpe = metrics.get("sharpe", 0.0)
        oos_sharpe = metrics.get("oos_sharpe", 0.0)
        # Strict (2026-09-22): cost_haircut is MANDATORY (explicit net/gross).
        # Missing / non-finite / out-of-range fails closed (no default 1.0).
        _ch_raw = metrics.get("cost_haircut", None)
        try:
            import math as _math

            if _ch_raw is None:
                cost_haircut: float = float("nan")
                cost_ok = False
            else:
                cost_haircut = float(_ch_raw)  # type: ignore[arg-type]
                cost_ok = bool(_math.isfinite(cost_haircut) and 0.0 < cost_haircut <= 1.0)
        except Exception:  # noqa: BLE001 - non-numeric fails closed
            cost_haircut = float("nan")
            cost_ok = False
        
        # Get decay prior for this family
        decay_prior = DECAY_PRIORS.get(family, self.decay_prior or DECAY_PRIORS.get(publication_status, 0.58))
        
        # If we have rolling OOS alpha series, fit exponential decay
        rolling_alpha = metrics.get("rolling_oos_alpha", None)
        decay_rate = decay_prior
        half_life = None
        
        if rolling_alpha is not None and len(rolling_alpha) > 20:
            decay_rate, half_life = self._fit_exponential_decay(rolling_alpha)
            # Use fitted decay if reasonable, else fall back to prior
            if decay_rate < 0 or decay_rate > 1:
                decay_rate = decay_prior
                half_life = None
        
        decay_haircut = 1.0 - decay_rate
        expected_live_sharpe = is_sharpe * decay_haircut * cost_haircut
        
        threshold = self.thresholds.get("G7_decay_sharpe_min", 0.5)
        
        # Also check structural break / decay onset
        structural_break = self._detect_structural_break(metrics.get("rolling_oos_alpha", []))
        
        # If we don't have rolling alpha, use a conservative estimate
        if rolling_alpha is None or len(rolling_alpha) <= 20:
            # Use prior decay rate but flag as estimated
            expected_live_sharpe = is_sharpe * (1.0 - decay_prior) * cost_haircut
        
        # cost_ok=False forces fail even when Sharpe math passes.
        try:
            _exp_ok = bool(expected_live_sharpe >= self.thresholds.get("G7_decay_sharpe_min", 0.5))
        except Exception:  # noqa: BLE001 - NaN comparison fails closed
            _exp_ok = False
        return GateResult(
            gate="G7",
            passed=bool(_exp_ok and not structural_break and cost_ok),
            value=float(expected_live_sharpe) if cost_ok else float("nan"),
            threshold=self.thresholds.get("G7_decay_sharpe_min", 0.5),
            details={
                "metric": "expected_live_sharpe",
                "is_sharpe": is_sharpe,
                "decay_rate": decay_rate,
                "decay_haircut": decay_haircut,
                "cost_haircut": cost_haircut,
                "cost_ok": cost_ok,
                "decay_prior": decay_prior,
                "half_life_months": half_life,
                "structural_break_detected": structural_break,
                "publication_status": publication_status,
                "estimated": rolling_alpha is None or len(rolling_alpha) <= 20,
                "strict": True,
            }
        )
    
    def _fit_exponential_decay(self, alpha_series: List[float]) -> Tuple[float, Optional[float]]:
        """
        Fit exponential decay α(t) = α₀·e^(−λt) on rolling OOS alpha.
        Returns (decay_rate λ, half_life in months).
        """
        if len(alpha_series) < 10:
            return 0.0, None
        
        # Use log-linear regression on positive alpha values
        y = np.array(alpha_series)
        # Only fit on positive values (decay of positive alpha)
        mask = y > 0
        if mask.sum() < 5:
            return 0.0, None
        
        t = np.arange(len(y))[mask]
        log_y = np.log(y[mask])
        
        # Linear regression: log(y) = log(α₀) - λ*t
        A = np.vstack([t, np.ones_like(t)]).T
        try:
            slope, intercept = np.linalg.lstsq(A, log_y, rcond=None)[0]
            decay_rate = -slope  # λ = -slope
            if decay_rate > 0:
                half_life = np.log(2) / decay_rate * 21  # convert to months (21 trading days)
            else:
                half_life = None
            return max(0.0, min(1.0, decay_rate)), half_life
        except Exception:
            return 0.0, None
    
    def _detect_structural_break(self, alpha_series: List[float]) -> bool:
        """
        Detect structural break in rolling alpha using Bai-Perron style test.
        Simplified: check for significant mean shift in recent window.
        """
        if len(alpha_series) < 30:
            return False
        
        # Split into two halves and test for mean difference
        mid = len(alpha_series) // 2
        first_half = alpha_series[:mid]
        second_half = alpha_series[mid:]
        
        mean1 = np.mean(first_half)
        mean2 = np.mean(second_half)
        std1 = np.std(first_half, ddof=1)
        std2 = np.std(second_half, ddof=1)
        n1 = len(first_half)
        n2 = len(second_half)
        
        # Welch's t-test
        if std1 == 0 and std2 == 0:
            return False
        
        se = np.sqrt(std1**2/n1 + std2**2/n2)
        if se == 0:
            return False
        
        t_stat = abs(mean1 - mean2) / se
        # Rough threshold: t > 2.5 indicates significant shift
        return t_stat > 2.5
    
    def evaluate_all(self, metrics: Dict[str, Any], family: str = "unknown", publication_status: str = "unpublished", full_data: Dict[str, Any] | None = None) -> Dict[str, GateResult]:
        """Evaluate all 7 gates"""
        results = {
            "G1": self.evaluate_g1_sharpe(metrics),
            "G2": self.evaluate_g2_max_dd(metrics),
            "G3": self.evaluate_g3_oos_sharpe(metrics),
            "G4": self.evaluate_g4_permutation(metrics),
            "G5": self.evaluate_g5_walk_forward(metrics, full_data),
            "G6": self.evaluate_g6_excess(metrics),
            "G7": self.evaluate_g7_decay_adjusted_sharpe(metrics, family, publication_status),
        }
        return results
    
    def all_passed(self, results: Dict[str, GateResult]) -> bool:
        return all(r.passed for r in results.values())
    
    def summary(self, results: Dict[str, GateResult]) -> Dict[str, Any]:
        return {
            "all_passed": self.all_passed(results),
            "gates": {k: {"passed": v.passed, "value": v.value, "threshold": v.threshold} for k, v in results.items()}
        }


def load_metrics_from_eval(eval_path: str) -> Dict[str, Any]:
    """Load metrics from evaluation JSON file"""
    with open(eval_path, 'r') as f:
        data = json.load(f)
    # Metrics are nested under "metrics" key in eval JSON
    if isinstance(data, dict) and "metrics" in data:
        return data["metrics"]
    return data


def evaluate_candidate(eval_path: str, family: str = "unknown", publication_status: str = "unpublished", thresholds: Dict[str, float] | None = None) -> Dict[str, Any]:
    """Convenience function to evaluate a candidate from its eval JSON"""
    with open(eval_path, 'r') as f:
        full_data = json.load(f)
    metrics = load_metrics_from_eval(eval_path)
    evaluator = HuntGateEvaluator(thresholds=thresholds)
    results = evaluator.evaluate_all(metrics, family, publication_status, full_data=full_data)
    return {
        "family": family,
        "publication_status": publication_status,
        "results": evaluator.summary(results),
        "details": {k: v.details for k, v in results.items()}
    }


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python hunt_gate_evaluator.py <eval_json_path> [family] [publication_status]")
        sys.exit(1)
    
    eval_path = sys.argv[1]
    family = sys.argv[2] if len(sys.argv) > 2 else "unknown"
    pub_status = sys.argv[3] if len(sys.argv) > 3 else "unpublished"
    
    result = evaluate_candidate(eval_path, family, pub_status)
    print(json.dumps(result, indent=2, default=str))