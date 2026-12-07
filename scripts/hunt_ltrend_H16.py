#!/usr/bin/env python3
"""H16 ledger-top hunt: spy_ltrend window 298, reconstructed from scratch.

RECON (frozen in brief.yaml): family=spy_ltrend, window=298, signal =
1[close_t > SMA_298(close) evaluated at t-1] (SMA computed on closes then
shifted 1 bar — past-only, no lookahead), warmup first 298 bars flat
(SMA NaN -> 0.0), T+1 execution, W5 tiered equity costs, identical-window
SPY twin, 1910-bar loop window 2019-01-02..2026-08-07.

This signal is rebuilt here from the definition (evolve_real.py
sig_spy_sma lines 233-237 + spy_ltrend branch lines 570-572 were READ to
pin semantics, NOT copied: the loop below is original code). Execution,
costs, and statistics run through evolve_real.backtest lineage so the
numbers are directly comparable to the ledger rows (iters
21056/21349/29425/42075: sharpe 1.095-1.101, dd 0.186-0.188,
excess -90..-92pp, dsr 0.12-0.16, perm 0.05-0.055, tmin ~0.69).

TABOO (untried here, all prior H1-H15 combos excluded): no VIX grid, no
SMA ladder sweep (single frozen window 298, zero search), no cash
de-risk rule, no formation rotation, no own-trend, no breakout, no
inv-vol tilt, no dual-trend, no bagging, no breadth, no blends.

BUG AVOIDANCE: signal frame NaN-initialized; EVERY bar assigned
(warmup -> 0.0 flat; valid -> 0/1); assert no NaN before backtest.
tmin sanity printed (authoritative tmin comes from backtest lineage).

HONEST-N DSR: the window was selected as ledger-top from ~383
sharpe>=0.75 rows, so DSR at N=383 (selection set) and N=215 (registry
floor) is reported alongside lineage N; the gate uses the fail-closed
minimum. Paper only.
"""
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import pandas as pd

from evolve_real import backtest, load_csv
from src.backtest.defend.trial_ledger import deflated_sharpe_ratio
from src.backtest.gatespec38_tracks import check_track_detailed
from src.backtest.metrics import safe_sharpe

RUN_DIR = ROOT / "hunts/spy_ltrend/20260912-h16-ltrend"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

FAMILY = "spy_ltrend"
W = 298
P = {"window": W, "exec_delay": 1, "warmup_bars": W}

# ---- data (evolve_real lineage: 1910-bar loop window) ----
spy = load_csv("SPY")
close = spy["close"]
assert isinstance(close, pd.Series)  # fail-closed Series guard (LSP)
# Filter to 2019-01-02..2026-08-07 (1910-bar lineage window)
close = close[close.index >= "2019-01-02"]
n = len(close)
print(f"SPY bars={n} {close.index[0].date()}..{close.index[-1].date()}")
assert n == 1910, f"loop-window breach: {n} != 1910"

# ---- signal from scratch: 1[close > SMA_W shifted 1], NaN-init ----
sma = close.rolling(W).mean().shift(1)
assert isinstance(sma, pd.Series)  # fail-closed Series guard (LSP)
cvals = close.values
svals = sma.values
raw = np.full(n, np.nan)
n_warm = 0
for i in range(n):
    s = svals[i]
    if not np.isfinite(s):
        raw[i] = 0.0  # warmup: SMA undefined -> flat
        n_warm += 1
    else:
        raw[i] = 1.0 if cvals[i] > s else 0.0
assert bool(np.isfinite(raw).all()), "unwritten signal row detected"
sig = pd.Series(raw, index=close.index)
assert isinstance(sig, pd.Series)  # fail-closed Series guard (LSP)
tmin_raw = float((sig > 1e-9).mean())
print(f"signal sanity: window={W} warmup_flat_bars={n_warm} "
      f"nan_rate={float(sig.isna().mean()):.4f} tmin_raw={tmin_raw:.4f}")

# ---- lineage backtest: T+1, W5 tiered costs, SPY twin ----
res = backtest(sig, close, close, FAMILY)
net = res["net"]
print(f"H16 sharpe={res['sharpe']:.4f} dd={res['max_dd']:.4f} "
      f"oos={res['oos']:.4f} excess={res['excess']:+.2f}pp "
      f"tmin={res['tmin']:.4f} trips={res['trips']} "
      f"dsr_lineage={res['dsr']:.4f} perm={res['perm_p']} "
      f"boot={res['boot_p']} n={res['n_bars']}")


def dsr_at_N(sharpe_ann: float, T: int, N: int) -> float:
    try:
        return float(deflated_sharpe_ratio(T, float(sharpe_ann) / np.sqrt(252.0), N))
    except Exception:
        return 0.0


dsr_n1 = dsr_at_N(res["sharpe"], len(net), 1)
dsr_n215 = dsr_at_N(res["sharpe"], len(net), 215)
dsr_n383 = dsr_at_N(res["sharpe"], len(net), 383)
dsr_gate = min(float(res["dsr"]), dsr_n383)  # fail-closed: harsher of lineage/selection
print(f"dsr_N1={dsr_n1:.4f} dsr_N215={dsr_n215:.4f} dsr_N383={dsr_n383:.4f} "
      f"dsr_gate={dsr_gate:.4f}")


def wf_3fold(net_: pd.Series):
    """3 contiguous OOS folds on frozen params (no refit)."""
    m = len(net_)
    edges = [0, m // 3, 2 * m // 3, m]
    folds = []
    for i in range(3):
        seg = net_.iloc[edges[i]:edges[i + 1]]
        folds.append(round(float(safe_sharpe(seg)) if len(seg) > 20 else 0.0, 4))
    return folds


def cpcv_proxy(net_: pd.Series):
    """CPCV-proxy: 4 blocks, all C(4,2)=6 two-block test paths. DISCLOSED
    LIMITS: returns-level (no refit), no embargo/purge between blocks."""
    m = len(net_)
    edges = [0, m // 4, m // 2, 3 * m // 4, m]
    blocks = [net_.iloc[edges[i]:edges[i + 1]] for i in range(4)]
    paths = []
    for i in range(4):
        for j in range(i + 1, 4):
            test = pd.concat([blocks[i], blocks[j]]).sort_index()
            paths.append(round(float(safe_sharpe(test)) if len(test) > 20 else 0.0, 4))
    return paths


m = {"sharpe": res["sharpe"], "max_dd": res["max_dd"], "oos": res["oos"],
     "excess": res["excess"], "dsr": dsr_gate, "trips": res["trips"],
     "tmin": res["tmin"], "perm_p": res["perm_p"], "boot_p": res["boot_p"]}
det = check_track_detailed(m)
t5 = det.get("high_exposure_momentum", {})
t4 = det.get("tail_risk_sentinel", {})
print("T5:", t5.get("passed"), t5.get("terms"))
print("T4-watch:", t4.get("passed"), t4.get("terms"))

wf = wf_3fold(net)
cpcv = cpcv_proxy(net)
wf_mean = round(float(np.mean(wf)), 4)
print("WF folds OOS:", wf, "mean:", wf_mean)
print("CPCV paths:", cpcv, "mean:", round(float(np.mean(cpcv)), 4),
      "min:", min(cpcv), "frac>0:", round(float(np.mean([x > 0 for x in cpcv])), 4))

L1 = res["sharpe"] >= 0.50 and res["max_dd"] <= 0.35 and res["excess"] > 0
T5_pass = bool(t5.get("passed")) and res["perm_p"] <= 0.05 and res["boot_p"] <= 0.05
wf_ok = wf_mean >= 0.50
if T5_pass and wf_ok:
    verdict, tracks = "PROMOTE", ["high_exposure_momentum"]
else:
    verdict, tracks = "HONEST_ABANDON", []

eval_data = {
    "id": "spy_ltrend_h16",
    "family": FAMILY,
    "params": P,
    "metrics": {"sharpe": res["sharpe"], "cagr": res["cagr"], "max_dd": res["max_dd"],
                "oos_sharpe": res["oos"], "excess": res["excess"], "tmin": res["tmin"],
                "dsr": dsr_gate, "dsr_N1": round(dsr_n1, 4),
                "dsr_N215": round(dsr_n215, 4), "dsr_N383": round(dsr_n383, 4),
                "dsr_lineage": res["dsr"], "trips": res["trips"],
                "trades": res.get("trades"), "perm_p": res["perm_p"],
                "boot_p": res["boot_p"], "n_bars": res["n_bars"],
                "fam_trials": "honest_selection_N383_and_lineage",
                "regime_coverage": res.get("regime_coverage"),
                "regime_warn": res.get("regime_warn")},
    "tracks_cleared": tracks,
    "tracks": {"high_exposure_momentum": t5, "tail_risk_sentinel_watch": t4},
    "overlays": {"wf_3fold_oos": wf, "wf_mean_oos": wf_mean, "wf_ok": wf_ok,
                 "cpcv_proxy_paths": cpcv, "cpcv_mean": round(float(np.mean(cpcv)), 4),
                 "cpcv_min": min(cpcv),
                 "cpcv_frac_pos": round(float(np.mean([x > 0 for x in cpcv])), 4),
                 "cpcv_disclosure": "returns-level proxy, 4 blocks/6 paths, no embargo/purge"},
    "L1_pass": L1,
    "L2_Track5_pass": bool(t5.get("passed")),
    "verdict": verdict,
    "paper_only": True,
}
tmp = RES_DIR / "eval_spy_ltrend_h16.json.tmp"
final = RES_DIR / "eval_spy_ltrend_h16.json"
with open(tmp, "w") as f:
    json.dump(eval_data, f, indent=2)
os.replace(tmp, final)
print(f"Wrote {final} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}")
