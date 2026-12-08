"""Positive-control harness: prove the gate chain CAN pass (PC session).

Context: 13 hunts + GA contender all HONEST_ABANDON (0 promos). The gates
have never passed anything, so they are unproven. This harness builds a
deterministic SYNTHETIC price panel with a KNOWN injected edge and runs the
repo's REAL gate chain on it:

    evolve_real.backtest  (T+1, tiered costs, DSR via cross-family N,
                           circular-shift perm_p, stationary-boot boot_p)
    + src.backtest.gatespec38_tracks.check_track_detailed
    + perm/boot overlays (PERM_P_MAX / BOOT_P_MAX from evolve_real)
    + src.backtest.walk_forward_engine.WalkForwardValidator

Positive control (mu>0): must CLEAR (>=1 track cleared).
Negative control (mu=0, same shape): must FAIL (0 tracks cleared).
Planted-IC assert: signal vs 5d-ahead returns corr is strong, and a
circularly-shifted signal has ~zero IC (edge is time-specific by
construction, so the perm test is meaningful).

If the positive control fails any gate, that gate is MISCALIBRATED: the
failure message reports exactly which gate + term + value (the gate itself
is never loosened here).

No-touch: pure in-memory Series; no registry/flag/threshold/cost/provider/
network writes; no temp files at all (repo-local or otherwise); bare
single test invocations.
"""

import numpy as np
import pandas as pd

from evolve_real import PERM_P_MAX, BOOT_P_MAX, backtest
from src.backtest.gatespec38_tracks import (
    apply_union_gate,
    check_track,
    check_track_detailed,
)
from src.backtest.metrics import safe_sharpe
from src.backtest.walk_forward_engine import WalkForwardValidator

N_BARS = 1910  # loop-window T so DSR calibration matches production
SEED = 42
BLOCK = 5  # signal held constant in 5-bar blocks (5d-ahead drift design)
MU_POS = 0.0009  # per-bar drift loading on the planted signal
SIGMA = 0.01  # per-bar noise; gross true Sharpe ~= 0.09*sqrt(252) ~= 1.43;
# net measured Sharpe ~= 1.73 (seed 42), DSR@N=215 ~= 0.975.
# NOTE (documented deviation from the "Sharpe ~= 1.0" example): DSR math at
# N=215/T=1910 requires Sharpe >= ~1.29 for the 0.80 track floor
# (deflated_sharpe_threshold(1910, 215, 0.80)), so a ~=1.0 synthetic could
# never clear honestly. MU_POS is the smallest drift that clears with
# margin; the gate itself is untouched.
FAMILY = "pc_positive_control"  # unknown family -> equity cost tier; in-mem only


def _build_panel(mu: float, seed: int = SEED):
    """Deterministic synthetic panel with known edge.

    ret[t] = mu * sig[t-1] + sigma * noise[t]; backtest() lags the signal
    T+1 (pos = signal.shift(1)), so pos[t]*ret[t] = mu + noise*sig: a pure
    timing edge of `mu` per bar. SPY twin is flat (zero returns), so any
    positive drift yields large absolute excess.
    """
    rng = np.random.default_rng(seed)
    nblocks = N_BARS // BLOCK + 1
    blk = np.repeat(rng.choice([-1.0, 1.0], size=nblocks), BLOCK)[:N_BARS]
    idx = pd.RangeIndex(N_BARS)
    signal = pd.Series(blk, index=idx)
    driver = np.concatenate([[0.0], blk[:-1]])  # sig[t-1] drives ret[t]
    noise = rng.standard_normal(N_BARS) * SIGMA
    rets = pd.Series(mu * driver + noise, index=idx)
    close = (1 + rets).cumprod() * 100.0
    spy_close = pd.Series(np.full(N_BARS, 100.0), index=idx)
    return signal, close, spy_close


def _planted_ic(signal: pd.Series, close: pd.Series, horizon: int = 5) -> float:
    """Pearson IC between signal[t] and horizon-ahead returns."""
    fwd = close.pct_change(horizon).shift(-horizon)
    frame = pd.DataFrame({"s": signal, "f": fwd}).dropna()
    return float(frame["s"].corr(frame["f"]))


def _run_gate_chain(mu: float, seed: int = SEED) -> dict:
    """Run the REAL gate chain on a synthetic panel; return full audit."""
    signal, close, spy_close = _build_panel(mu, seed)
    res = backtest(signal, close, spy_close, family=FAMILY)
    metrics = {
        "sharpe": res["sharpe"],
        "max_dd": res["max_dd"],
        "oos": res["oos"],
        "excess": res["excess"],
        "dsr": res["dsr"],
        "trips": res["trips"],
        "tmin": res["tmin"],
        "perm_p": res["perm_p"],
        "boot_p": res["boot_p"],
    }
    detailed = check_track_detailed(metrics)
    raw_passing = [name for name, audit in detailed.items() if audit["passed"]]
    overlays_ok = (res["perm_p"] <= PERM_P_MAX) and (res["boot_p"] <= BOOT_P_MAX)
    gated, gate_reason = apply_union_gate(raw_passing)
    # REAL walk-forward gate: rolling OOS Sharpe windows over net returns.
    net_df = pd.DataFrame({"net": np.asarray(res["net"], dtype=float)})
    wf = WalkForwardValidator(train_window_days=252, test_window_days=126).validate(
        net_df, lambda test_df: float(safe_sharpe(test_df["net"]))
    )
    wf_ok = wf.get("status") == "PASSED"
    if overlays_ok and wf_ok:
        tracks_cleared = raw_passing
    else:
        tracks_cleared = []
    failing_terms = {}
    if not raw_passing:
        for name, audit in detailed.items():
            bad = {term: metrics[term.rsplit("_", 1)[0]]
                   for term, passed in audit["terms"].items() if not passed}
            # map threshold-term names back to metric keys for the report
            failing_terms[name] = {
                term: metrics[
                    {"sharpe_min": "sharpe", "max_dd_max": "max_dd",
                     "oos_min": "oos", "excess_min": "excess",
                     "dsr_min": "dsr", "trips_min": "trips",
                     "tmin_min": "tmin"}.get(term, term)
                ]
                for term in bad
            }
    return {
        "metrics": metrics,
        "raw_passing": raw_passing,
        "gated": gated,
        "gate_reason": gate_reason,
        "overlays_ok": overlays_ok,
        "wf": wf,
        "wf_ok": wf_ok,
        "tracks_cleared": tracks_cleared,
        "failing_terms": failing_terms,
        "signal": signal,
        "close": close,
    }


def _miscalibration_report(out: dict) -> str:
    m = out["metrics"]
    lines = [
        "MISCALIBRATED GATE REPORT (positive control failed):",
        f"metrics sharpe={m['sharpe']:.4f} max_dd={m['max_dd']:.4f} "
        f"oos={m['oos']:.4f} excess={m['excess']:.2f}pp dsr={m['dsr']:.4f} "
        f"trips={m['trips']} tmin={m['tmin']:.4f} "
        f"perm_p={m['perm_p']:.4f} boot_p={m['boot_p']:.4f}",
        f"raw_passing={out['raw_passing']} union_gate={out['gate_reason']}",
        f"overlays_ok={out['overlays_ok']} "
        f"(perm_p<={PERM_P_MAX}, boot_p<={BOOT_P_MAX})",
        f"wf_ok={out['wf_ok']} wf={out['wf']}",
    ]
    for track, terms in out["failing_terms"].items():
        lines.append(f"  {track}: failing term values {terms}")
    return "\n".join(lines)


def test_planted_ic_time_specific():
    """Planted edge exists and is time-specific (shift destroys it)."""
    signal, close, _ = _build_panel(MU_POS)
    ic = _planted_ic(signal, close, horizon=5)
    n = N_BARS - 5
    t_stat = ic * np.sqrt((n - 2) / max(1e-12, 1 - ic**2))
    assert ic > 0.08, f"planted 5d IC too weak: {ic:.4f}"
    assert t_stat > 4.0, f"planted IC not significant: t={t_stat:.2f}"
    shifted = signal.shift(500).fillna(0.0)
    ic_shift = _planted_ic(shifted, close, horizon=5)
    assert abs(ic_shift) < 0.08, (
        f"edge is NOT time-specific, shifted IC={ic_shift:.4f}"
    )


def test_positive_control_clears_gate_chain():
    """Known-edge synthetic MUST clear >=1 track through the full chain."""
    out = _run_gate_chain(MU_POS)
    assert out["tracks_cleared"], _miscalibration_report(out)
    assert out["overlays_ok"], _miscalibration_report(out)
    assert out["wf_ok"], _miscalibration_report(out)
    # sanity: the cleared set agrees with the raw evaluator
    assert set(out["tracks_cleared"]) == set(
        check_track(out["metrics"])
    ), "tracks_cleared diverges from check_track"


def test_negative_control_fails_gate_chain():
    """Pure-noise synthetic (same shape, zero drift) MUST clear 0 tracks."""
    out = _run_gate_chain(0.0)
    signal, close, _ = _build_panel(0.0)
    ic = _planted_ic(signal, close, horizon=5)
    assert abs(ic) < 0.08, f"noise panel shows spurious IC={ic:.4f}"
    assert out["tracks_cleared"] == [], (
        f"noise panel cleared {out['tracks_cleared']}; "
        f"metrics={out['metrics']} wf={out['wf']}"
    )
