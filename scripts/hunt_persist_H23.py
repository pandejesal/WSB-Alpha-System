#!/usr/bin/env python3
"""H23 persistence hunt: 12-1 formation, top-decile, ANNUAL reselection, SPY slot-fill.

Untested axis: multi-year persistence — 12-month formation + annual reselection
(slowest possible turnover; multi-year states may survive circular shift where
monthly timing died). Dedup vs H2/H4/H6 (faster formation rotations): H23 uses
12x slower cadence than H2/H4 monthly (4x slower than H6 quarterly), decile
breadth (4-of-31 ~= 13%), SPY slot-fill, no vol overlay.

Lineage: evolve_real.load_csv/rotation_universe/_rotation_result (tiered W5
costs, T+1), check_track_detailed gate, WF 3-fold + CPCV-proxy overlays
(frozen params, returns-level, disclosed). Paper only.
"""
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import pandas as pd

from evolve_real import (
    _rotation_result,
    load_csv,
)
from src.backtest.defend.trial_ledger import deflated_sharpe_ratio
from src.backtest.gatespec38_tracks import check_track_detailed
from src.backtest.metrics import safe_sharpe

RUN_DIR = ROOT / "hunts/persistence/20260912-h23-persist"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

FAMILY = "high_exposure_momentum"
FAM_N = 54  # momentum family continuation: v1=50, v2=51, v3=52, H2=53 -> H23=54

P = {"lookback": 252, "skip": 21, "decile": 0.10, "top_n": 4, "slots": 5,
     "fill_asset": "SPY"}


def annual_decile_rotation(prices: pd.DataFrame, lookback: int, skip: int,
                           top_n: int, slots: int):
    """Annual top-decile rotation with SPY slot-fill + ffill holding.

    At each year-end (last trading day, past-only 12-1 formation), rank names,
    take top decile (top_n), fill up to `slots` equal-weight slots with SPY
    (tmin guard, always invested). NaN-init weights (NOT zeros: zero-init
    makes ffill a no-op and collapses to 1-day holding), forward-fill daily,
    T+1 via shift(1). SPY must be a column of `prices`.
    """
    rets = prices.pct_change()
    year_ends = rets.index.to_series().groupby(
        lambda d: d.year).max().tolist()
    # NaN-init (H2 lesson): ffill only propagates set values.
    w = pd.DataFrame(np.nan, index=prices.index, columns=prices.columns)
    usable = 0
    for m in year_ends:
        hist = rets.loc[:m].iloc[-(lookback + skip):-skip]
        if len(hist) < 20:
            continue
        form = (1.0 + hist.fillna(0.0)).prod() - 1.0
        form = form.drop(labels=["SPY"], errors="ignore")
        score = form.sort_values(ascending=False)
        picks = list(score.head(int(top_n)).index)
        usable += 1
        legs = picks + ["SPY"] * max(0, int(slots) - len(picks))
        legs = legs[: int(slots)]
        w.loc[m, legs] = 1.0 / len(legs)
    w = w.ffill().fillna(0.0).shift(1).fillna(0.0)  # T+1 forward-filled holding
    port = (w * rets.fillna(0.0)).sum(axis=1).fillna(0.0)
    return port, w, usable, year_ends


def wf_3fold(net: pd.Series):
    """3 contiguous OOS folds on frozen params (no refit)."""
    n = len(net)
    edges = [0, n // 3, 2 * n // 3, n]
    folds = []
    for i in range(3):
        seg = net.iloc[edges[i]:edges[i + 1]]
        folds.append(round(float(safe_sharpe(seg)) if len(seg) > 20 else 0.0, 4))
    return folds


def cpcv_proxy(net: pd.Series):
    """CPCV-proxy: 4 blocks, all C(4,2)=6 two-block test paths. DISCLOSED
    LIMITS: returns-level (no refit), no embargo/purge between blocks."""
    n = len(net)
    edges = [0, n // 4, n // 2, 3 * n // 4, n]
    blocks = [net.iloc[edges[i]:edges[i + 1]] for i in range(4)]
    paths = []
    for i in range(4):
        for j in range(i + 1, 4):
            test = pd.concat([blocks[i], blocks[j]]).sort_index()
            paths.append(round(float(safe_sharpe(test)) if len(test) > 20 else 0.0, 4))
    return paths


# --- data (evolve_real lineage: rotation_universe panel + SPY fill leg) ---
import json as _json

_uni = _json.loads((ROOT / "config/universe.json").read_text(encoding="utf-8"))
PANEL = list(_uni["rotation_universe"])
uni = {}
for t in PANEL + ["SPY"]:
    try:
        uni[t] = load_csv(t)["close"]
    except OSError as e:
        print(f"universe skip {t}: {e}")
prices = pd.DataFrame(uni).dropna()
spy_close = prices["SPY"]
assert isinstance(spy_close, pd.Series)  # fail-closed Series guard
print(f"panel {prices.shape} bars={len(prices)} names={len(PANEL)}+SPY")

port, w, usable, year_ends = annual_decile_rotation(
    prices, P["lookback"], P["skip"], P["top_n"], P["slots"])
print(f"annual reselections usable={usable} of {len(year_ends)} year-ends")
res = _rotation_result(port, spy_close, w, prices.pct_change(), FAMILY)
net = res["net"]
print(f"H23 sharpe={res['sharpe']:.3f} dd={res['max_dd']:.4f} oos={res['oos']:.3f} "
      f"excess={res['excess']:+.3f}pp tmin={res['tmin']:.4f} trips={res['trips']} "
      f"dsr_lineage={res['dsr']:.4f} perm={res['perm_p']} boot={res['boot_p']} n={res['n_bars']}")

# Family-continuation DSR (momentum 50,51,52,53 -> 54), same helper as H2.
try:
    dsr_fam = float(deflated_sharpe_ratio(len(net), float(res["sharpe"]) / np.sqrt(252.0), FAM_N))
except Exception:
    dsr_fam = 0.0
dsr_gate = min(float(res["dsr"]), dsr_fam)  # fail-closed: harsher of the two
print(f"dsr_fam(N=54)={dsr_fam:.4f} dsr_gate={dsr_gate:.4f}")

m = {"sharpe": res["sharpe"], "max_dd": res["max_dd"], "oos": res["oos"],
     "excess": res["excess"], "dsr": dsr_gate, "trips": res["trips"],
     "tmin": res["tmin"], "perm_p": res["perm_p"], "boot_p": res["boot_p"]}
det = check_track_detailed(m)
t5 = det.get("high_exposure_momentum", {})
print("T5:", t5.get("passed"), t5.get("terms"))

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
    "id": "persist_h23",
    "family": FAMILY,
    "params": P,
    "metrics": {"sharpe": res["sharpe"], "cagr": res["cagr"], "max_dd": res["max_dd"],
                "oos_sharpe": res["oos"], "excess": res["excess"], "tmin": res["tmin"],
                "dsr": dsr_gate, "dsr_fam_N54": round(dsr_fam, 4),
                "dsr_lineage": res["dsr"], "trips": res["trips"],
                "trades": res.get("trades"), "perm_p": res["perm_p"],
                "boot_p": res["boot_p"], "n_bars": res["n_bars"],
                "fam_trials": FAM_N,
                "annual_reselections_usable": usable,
                "regime_coverage": res.get("regime_coverage"),
                "regime_warn": res.get("regime_warn")},
    "tracks_cleared": tracks,
    "tracks": {"high_exposure_momentum": t5},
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
tmp = RES_DIR / "eval_persist_h23.json.tmp"
final = RES_DIR / "eval_persist_h23.json"
with open(tmp, "w") as f:
    json.dump(eval_data, f, indent=2)
os.replace(tmp, final)
print(f"Wrote {final} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}")
