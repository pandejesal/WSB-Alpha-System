#!/usr/bin/env python3
"""H13 breadth-timing hunt: TWO-SIGNAL combo (c), NEW family breadth_timing.

Untried vs TABOO: signal is trailing-252d quantile ranks of DH1 breadth
features (pct_above_50d contrarian fade x dispersion regime gate) driving
graduated SPY-only levels {1.00, 0.85, 0.70} with cash remainder, T+1.
Contains NONE of: VIX input / ATR stop / vol cap (H1 grid); SMA(50,100,200)
ladder levels (H3); defensive-8 lowest-beta sleeve (H5); duration/metals-4
sleeve (H9); cross-sectional formation-rank rotation (H2/H4/H6/registry);
per-name SMA own-trend (H8); 252d-high breakout proximity (H10); inv-vol
tilt (H11); slow dual-trend SMA200 regime (H12); stress-trigger INTO-legs
(H5/H7/H9); ensembles (GA). Single frozen combo, NO sweep.

Lineage: evolve_real.load_csv (SPY) + _rotation_result (tiered W5 costs,
T+1, circular-shift perm K=200, stationary bootstrap, DSR via
_dsr_n_trials), check_track_detailed gate (Track 1 core_timing_overlay),
WF 3-fold + CPCV-proxy overlays (frozen params, returns-level, disclosed).
Paper only.

BUG AVOIDANCE: weight frame NaN-initialized; EVERY row assigned complete
(warmup -> SPY 1.00; valid -> one graduated level); assert no NaN before
use. tmin sanity-check post-build (must be 1.00 by construction).
"""
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import pandas as pd

from evolve_real import _rotation_result, load_csv
from src.backtest.gatespec38_tracks import check_track_detailed
from src.backtest.metrics import safe_sharpe

RUN_DIR = ROOT / "hunts/breadth_timing/20260911-h13-breadth"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

FAMILY = "breadth_timing"

P = {"breadth_lookback": 252, "crowded_hi": 0.80, "thin_lo": 0.20,
     "dispersion_gate": 0.50, "spy_hi": 1.00, "spy_mid": 0.85,
     "spy_lo": 0.70, "exec_delay": 1}

# ---- DH1 breadth features (local CSV only, no network) ----
feat = pd.read_csv(ROOT / "hunts/data_hunt_20260911/breadth_features_20260912.csv",
                   parse_dates=["date"]).set_index("date").sort_index()
print(f"breadth rows={len(feat)} {feat.index[0].date()}..{feat.index[-1].date()} "
      f"nan_rate={float(feat[['pct_above_50d', 'dispersion']].isna().mean().max()):.4f}")

# ---- SPY closes on the identical window (evolve_real lineage) ----
spy_close_full = load_csv("SPY")["close"]
assert isinstance(spy_close_full, pd.Series)  # fail-closed Series guard (LSP)
spy_close = spy_close_full.reindex(feat.index).dropna()
assert isinstance(spy_close, pd.Series)  # fail-closed Series guard (LSP)
feat = feat.reindex(spy_close.index)
assert len(feat) > 1300, f"window too short: {len(feat)}"
n = len(feat)
print(f"window bars={n} {feat.index[0].date()}..{feat.index[-1].date()}")

# ---- past-only trailing-252d quantile ranks at close t (trade at t+1) ----
LB = int(P["breadth_lookback"])


def trailing_quantile(s: pd.Series, lb: int) -> pd.Series:
    return s.rolling(lb, min_periods=lb).apply(
        lambda x: float((x[:-1] <= x[-1]).mean()), raw=True)


b_q = trailing_quantile(feat["pct_above_50d"], LB)
d_q = trailing_quantile(feat["dispersion"], LB)

# ---- target weights: FULL-ROW assignment, NaN-init, no ffill needed ----
wvals = np.full(n, np.nan)
bqv = b_q.values
dqv = d_q.values
n_on = n_mid = n_lo = n_calm = n_warm = 0
for i in range(n):
    if np.isnan(bqv[i]) or np.isnan(dqv[i]):
        wvals[i] = P["spy_hi"]  # warmup -> 100% SPY (always-invested)
        n_warm += 1
    elif dqv[i] < P["dispersion_gate"]:
        wvals[i] = P["spy_hi"]  # dispersion OFF -> 100% SPY
        n_calm += 1
    elif bqv[i] >= P["crowded_hi"]:
        wvals[i] = P["spy_lo"]  # crowded breadth -> fade to 0.70
        n_lo += 1
    elif bqv[i] <= P["thin_lo"]:
        wvals[i] = P["spy_hi"]  # thin breadth -> full 1.00
        n_on += 1
    else:
        wvals[i] = P["spy_mid"]  # middle -> 0.85
        n_mid += 1
assert bool(np.isfinite(wvals).all()), "unwritten weight row detected"
assert bool((pd.Series(wvals, index=feat.index) >= 0.70 - 1e-12).all()), \
    "SPY weight below 0.70 detected"
W = pd.DataFrame({"SPY": wvals}, index=feat.index)

# tmin sanity BEFORE trusting gates (must be 1.00 by construction)
tmin_pre = float(((W.shift(1).fillna(0.0)).sum(axis=1) > 1e-9).mean())
assert 0 <= tmin_pre <= 1, f"tmin out of range: {tmin_pre}"
assert tmin_pre >= 0.70, f"signal broken: tmin={tmin_pre} < 0.70"
n_switch = int((W["SPY"].diff().abs() > 1e-9).sum())
print(f"tmin sanity OK: {tmin_pre} warm={n_warm} calm100={n_calm} "
      f"hi100={n_on} mid85={n_mid} lo70={n_lo} level_switches={n_switch}")

# ---- gross (pre-cost) port returns; costs deducted inside lineage ----
spy_r = spy_close.pct_change().fillna(0.0)
Rall = pd.DataFrame({"SPY": spy_r}, index=feat.index)
pos = W.shift(1).fillna(0.0)  # T+1 execution
gross_ret = (pos * Rall).sum(axis=1)

res = _rotation_result(gross_ret, spy_close, pos, Rall, FAMILY)
net = res["net"]
print(f"H13 sharpe={res['sharpe']:.3f} dd={res['max_dd']:.4f} oos={res['oos']:.3f} "
      f"excess={res['excess']:+.3f}pp tmin={res['tmin']:.4f} trips={res['trips']} "
      f"dsr={res['dsr']:.4f} perm={res['perm_p']} boot={res['boot_p']} n={res['n_bars']}")

m = {"sharpe": res["sharpe"], "max_dd": res["max_dd"], "oos": res["oos"],
     "excess": res["excess"], "dsr": res["dsr"], "trips": res["trips"],
     "tmin": res["tmin"], "perm_p": res["perm_p"], "boot_p": res["boot_p"]}
det = check_track_detailed(m)
t1 = det.get("core_timing_overlay", {})
print("T1:", t1.get("passed"), t1.get("terms"))


def wf_3fold(net_s: pd.Series):
    edges = [0, n // 3, 2 * n // 3, n]
    folds = []
    for i in range(3):
        seg = net_s.iloc[edges[i]:edges[i + 1]]
        folds.append(round(float(safe_sharpe(seg)) if len(seg) > 20 else 0.0, 4))
    return folds


def cpcv_proxy(net_s: pd.Series):
    edges = [0, n // 4, n // 2, 3 * n // 4, n]
    blocks = [net_s.iloc[edges[i]:edges[i + 1]] for i in range(4)]
    paths = []
    for i in range(4):
        for j in range(i + 1, 4):
            test = pd.concat([blocks[i], blocks[j]]).sort_index()
            paths.append(round(float(safe_sharpe(test)) if len(test) > 20 else 0.0, 4))
    return paths


wf = wf_3fold(net)
cpcv = cpcv_proxy(net)
wf_mean = round(float(np.mean(wf)), 4)
print("WF folds OOS:", wf, "mean:", wf_mean)
print("CPCV paths:", cpcv, "mean:", round(float(np.mean(cpcv)), 4),
      "min:", min(cpcv), "frac>0:", round(float(np.mean([x > 0 for x in cpcv])), 4))

L1 = res["sharpe"] >= 0.50 and res["max_dd"] <= 0.35 and res["excess"] > 0
T1_pass = bool(t1.get("passed")) and res["perm_p"] <= 0.05 and res["boot_p"] <= 0.05
wf_ok = wf_mean >= 0.40
if T1_pass and wf_ok:
    verdict, tracks = "PROMOTE", ["core_timing_overlay"]
else:
    verdict, tracks = "HONEST_ABANDON", []

eval_data = {
    "id": "breadth_timing_h13",
    "family": FAMILY,
    "params": dict(P, signal_choice="(c) two-signal combo",
                   spy_levels=[1.0, 0.85, 0.70]),
    "metrics": {"sharpe": res["sharpe"], "cagr": res["cagr"], "max_dd": res["max_dd"],
                "oos_sharpe": res["oos"], "excess": res["excess"], "tmin": res["tmin"],
                "dsr": res["dsr"], "trips": res["trips"],
                "trades": res.get("trades"), "perm_p": res["perm_p"],
                "boot_p": res["boot_p"], "n_bars": res["n_bars"],
                "regime_coverage": res.get("regime_coverage"),
                "regime_warn": res.get("regime_warn")},
    "tracks_cleared": tracks,
    "tracks": {"core_timing_overlay": t1},
    "overlays": {"wf_3fold_oos": wf, "wf_mean_oos": wf_mean, "wf_ok": wf_ok,
                 "cpcv_proxy_paths": cpcv, "cpcv_mean": round(float(np.mean(cpcv)), 4),
                 "cpcv_min": min(cpcv),
                 "cpcv_frac_pos": round(float(np.mean([x > 0 for x in cpcv])), 4),
                 "cpcv_disclosure": "returns-level proxy, 4 blocks/6 paths, no embargo/purge",
                 "level_switches": n_switch,
                 "occupancy": {"warm_spy100": n_warm, "dispersion_off_spy100": n_calm,
                               "thin_spy100": n_on, "mid_spy85": n_mid, "crowded_spy70": n_lo}},
    "L1_pass": L1,
    "L2_Track1_pass": bool(t1.get("passed")),
    "verdict": verdict,
    "paper_only": True,
}
tmp = RES_DIR / "eval_breadth_timing_h13.json.tmp"
final = RES_DIR / "eval_breadth_timing_h13.json"
with open(tmp, "w") as f:
    json.dump(eval_data, f, indent=2)
os.replace(tmp, final)
print(f"Wrote {final} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}")
