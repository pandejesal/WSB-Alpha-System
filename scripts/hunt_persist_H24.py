#!/usr/bin/env python3
"""H24 persistence hunt: H23 annual top-decile persistence PLUS deleverage-only vol-target.

H23 (cycle191, HONEST_ABANDON): sharpe 1.2567 highest-yet / excess +2726pp /
dsr 0.7468 but dd 0.5244 FAIL + perm 0.505 FAIL. H4 precedent proved
deleverage-only vol-targeting halves DD (0.79->0.39) without killing Sharpe.

H24 = H23 signal (12-1 formation 252/21, top-decile 4-of-31, annual year-end
reselection, T+1, SPY slot-fill, equal-weight 5 slots) TIMES deleverage-only
scale: clip(0.15 / trailing-63d unscaled-sleeve ann vol, 0.5, 1.0) — never
lever above 1.0, never flat (floor 0.5 keeps tmin guard). Past-only,
T+1-aligned, warmup scale=1.0. Dedup: H23 unscaled combo banned for reuse.

Lineage: evolve_real.load_csv/rotation_universe/_rotation_result (tiered W5
costs on SCALED notionals, T+1), check_track_detailed gate, WF 3-fold +
CPCV-proxy overlays (frozen params, returns-level, disclosed). Paper only.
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

RUN_DIR = ROOT / "hunts/persistence/20260912-h24-persist"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

FAMILY = "high_exposure_momentum"
FAM_N = 55  # momentum family continuation: H23=54 -> H24=55

P = {"lookback": 252, "skip": 21, "decile": 0.10, "top_n": 4, "slots": 5,
     "fill_asset": "SPY", "vol_target_ann": 0.15, "vol_lookback": 63,
     "scale_min": 0.5, "scale_max": 1.0}


def annual_decile_voltarget(prices: pd.DataFrame, lookback: int, skip: int,
                            top_n: int, slots: int, vol_target_ann: float,
                            vol_lookback: int, scale_min: float,
                            scale_max: float):
    """Annual top-decile rotation (SPY slot-fill) x deleverage-only vol-target.

    Past-only at every step:
      1. picks: at each year-end m, rank by 12-1 formation over past-only
         window [-(lookback+skip):-skip]; top_n + SPY-fill to `slots` slots.
      2. unscaled sleeve: NaN-init weights (NOT zeros: zero-init makes ffill
         a no-op and collapses to 1-day holding — H2 lesson), ffill daily.
         Sleeve returns from ffilled past-only weights are past-only.
      3. scale: clip(vol_target_ann / trailing-vol_lookback-d unscaled-sleeve
         ann vol, scale_min, scale_max); warmup (insufficient history) -> 1.0.
         Deleverage-only: scale_max=1.0 never levers; scale_min=0.5 never flat.
      4. execution: (w_uns_ffill * scale).shift(1) — T+1 alignment; both
         components known at execution time, no lookahead.
    SPY must be a column of `prices`.
    """
    rets = prices.pct_change()
    year_ends = rets.index.to_series().groupby(
        lambda d: d.year).max().tolist()
    # NaN-init (H2 lesson): ffill only propagates set values.
    w_uns = pd.DataFrame(np.nan, index=prices.index, columns=prices.columns)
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
        w_uns.loc[m, legs] = 1.0 / len(legs)
    w_uns_ffill = w_uns.ffill().fillna(0.0)
    # Past-only unscaled sleeve (weights at t from past year-ends only).
    sleeve_uns = (w_uns_ffill * rets.fillna(0.0)).sum(axis=1).fillna(0.0)
    # Trailing vol of unscaled sleeve -> deleverage-only scale.
    rvol = sleeve_uns.rolling(int(vol_lookback)).std() * np.sqrt(252)
    with np.errstate(divide="ignore", invalid="ignore"):
        scale_raw = (float(vol_target_ann) / rvol).clip(
            float(scale_min), float(scale_max))
    scale_raw = scale_raw.fillna(1.0)  # warmup: full weight (documented)
    # T+1 execution: weights AND scale shifted together (both known at exec).
    w = (w_uns_ffill.mul(scale_raw, axis=0)).shift(1).fillna(0.0)
    port = (w * rets.fillna(0.0)).sum(axis=1).fillna(0.0)
    # Scale statistics over invested bars (exec weights, post-shift).
    invested = (w.abs().sum(axis=1) > 1e-9)
    scale_exec = scale_raw.shift(1).fillna(1.0)
    sc_inv = scale_exec[invested]
    scale_stats = {
        "mean_scale": round(float(sc_inv.mean()) if len(sc_inv) else 1.0, 4),
        "min_scale": round(float(sc_inv.min()) if len(sc_inv) else 1.0, 4),
        "pct_bars_scaled": round(float((sc_inv < 1.0 - 1e-9).mean())
                                 if len(sc_inv) else 0.0, 4),
        "n_invested_bars": int(invested.sum()),
    }
    gross = w.abs().sum(axis=1)
    tmin_raw = float((gross > 1e-9).mean())
    print(f"signal sanity: tmin_raw={tmin_raw:.4f} annual_set={usable} "
          f"mean_scale={scale_stats['mean_scale']:.3f} "
          f"min_scale={scale_stats['min_scale']:.3f} "
          f"pct_scaled={scale_stats['pct_bars_scaled']:.3f}")
    assert tmin_raw >= 0.70, f"signal tmin sanity failed: {tmin_raw}"
    assert float(scale_raw.max()) <= 1.0 + 1e-9, "lever above 1.0 detected"
    assert float(scale_raw.min()) >= 0.5 - 1e-9, "scale below floor detected"
    return port, w, usable, year_ends, scale_stats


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

port, w, usable, year_ends, scale_stats = annual_decile_voltarget(
    prices, P["lookback"], P["skip"], P["top_n"], P["slots"],
    P["vol_target_ann"], P["vol_lookback"], P["scale_min"], P["scale_max"])
print(f"annual reselections usable={usable} of {len(year_ends)} year-ends")
res = _rotation_result(port, spy_close, w, prices.pct_change(), FAMILY)
net = res["net"]
print(f"H24 sharpe={res['sharpe']:.3f} dd={res['max_dd']:.4f} oos={res['oos']:.3f} "
      f"excess={res['excess']:+.3f}pp tmin={res['tmin']:.4f} trips={res['trips']} "
      f"dsr_lineage={res['dsr']:.4f} perm={res['perm_p']} boot={res['boot_p']} n={res['n_bars']}")

# Family-continuation DSR (momentum ... H23=54 -> H24=55).
try:
    dsr_fam = float(deflated_sharpe_ratio(len(net), float(res["sharpe"]) / np.sqrt(252.0), FAM_N))
except Exception:
    dsr_fam = 0.0
dsr_gate = min(float(res["dsr"]), dsr_fam)  # fail-closed: harsher of the two
print(f"dsr_fam(N=55)={dsr_fam:.4f} dsr_gate={dsr_gate:.4f}")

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
    "id": "persist_h24",
    "family": FAMILY,
    "params": P,
    "metrics": {"sharpe": res["sharpe"], "cagr": res["cagr"], "max_dd": res["max_dd"],
                "oos_sharpe": res["oos"], "excess": res["excess"], "tmin": res["tmin"],
                "dsr": dsr_gate, "dsr_fam_N55": round(dsr_fam, 4),
                "dsr_lineage": res["dsr"], "trips": res["trips"],
                "trades": res.get("trades"), "perm_p": res["perm_p"],
                "boot_p": res["boot_p"], "n_bars": res["n_bars"],
                "fam_trials": FAM_N,
                "annual_reselections_usable": usable,
                "scale_stats": scale_stats,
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
tmp = RES_DIR / "eval_persist_h24.json.tmp"
final = RES_DIR / "eval_persist_h24.json"
with open(tmp, "w") as f:
    json.dump(eval_data, f, indent=2)
os.replace(tmp, final)
print(f"Wrote {final} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}")
