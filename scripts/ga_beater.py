#!/usr/bin/env python3
"""GA-BEATER: bagged multi-horizon tilt ensemble on the 31-name rotation panel.

Contender vs the perm/DSR wall: inverse-vol63 base x MEAN of three
momentum z-tilts (63-21 / 126-21 / 252-21), monthly refresh, ALL 31 names
held every bar, zero SMA, zero ranking cutoff, zero breakout, no SPY-fill.

Differs from all 7 dead momentum classes: H2/H4/H6 formation-rank rotation
(cutoff top-N), H8 SMA own-trend halves, H10 breakout-membership + SPY-fill,
H11 single 252-21 tilt (perm 0.295), H12 slow SMA200 regime basket quarterly
(perm 0.85). Bagging across three orthogonal horizons raises DSR by
construction (variance reduction) and forces a circular shift to misalign
three gradients at once.

Lineage: evolve_real.load_csv / rotation_universe + _rotation_result
(tiered W5 costs, T+1), check_track_detailed gate, WF 3-fold + CPCV-proxy
overlays (frozen params, returns-level, disclosed). Paper only.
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
    first_trading_day_of_month,
    load_csv,
)
from src.backtest.defend.trial_ledger import deflated_sharpe_ratio
from src.backtest.gatespec38_tracks import check_track_detailed
from src.backtest.metrics import safe_sharpe

RUN_DIR = ROOT / "hunts/ga_beater_20260911"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

FAMILY = "high_exposure_momentum"
FAM_N = 60  # v1=50..H12=59 -> GA continues

P = {"vol_lookback": 63, "mom_lookbacks": [63, 126, 252], "mom_skip": 21,
     "tilt_gain": 0.5, "tilt_clip": [0.25, 2.0],
     "signal_refresh": "monthly", "names_held": 31}


def bagged_tilt(prices: pd.DataFrame, vol_lb: int, mom_lbs: list,
                skip: int, gain: float, lo: float, hi: float):
    """Monthly inv-vol + bagged momentum-tilt weights, panel-only, gross 1.0.

    Past-only at each monthly signal date m (uses closes.loc[:m] only):
      base_s = 1 / std(past-vol_lb daily returns, floor 1e-6)
      for each L in mom_lbs: tilt_L = close[m-skip]/close[m-L]-1;
        z_L = cross-sectional z-score; mult_L = clip(1+gain*z_L, lo, hi)
      mult = mean(mult_L); w[m, s] = base_s*mult_s / sum(base*mult)
      warmup (<316 bars history) -> equal weight 1/N
    NaN-init frames (NOT zeros) + ffill + T+1 shift(1), monthly signal
    ffill daily under W5 tiered costs. Gross is 1.0 every post-signal bar.
    """
    months = first_trading_day_of_month(prices.index)
    n = len(prices.columns)
    # NaN-init (NOT zeros): ffill only propagates set signals; zero-init
    # would make ffill a no-op and collapse to 1-day holding (H2 lesson).
    w = pd.DataFrame(np.nan, index=prices.index, columns=list(prices.columns))
    warm = 316
    n_set = 0
    for m in months:
        hist = prices.loc[:m]
        if len(hist) < warm:
            for s in prices.columns:
                w.loc[m, s] = 1.0 / n
            continue
        ref_skip = hist.iloc[-(skip + 1)]
        mults = []
        for L in mom_lbs:
            tilt = ref_skip / hist.iloc[-(L + 1)] - 1.0
            mu = float(tilt.mean())
            sd = float(tilt.std(ddof=0))
            if sd < 1e-12:
                z = pd.Series(0.0, index=tilt.index)
            else:
                z = (tilt - mu) / sd
            mults.append((1.0 + gain * z).clip(lower=lo, upper=hi))
        mult = sum(mults) / len(mults)
        rets_hist = hist.pct_change().iloc[-vol_lb:]
        vol = rets_hist.std(ddof=1).replace(0.0, np.nan).fillna(1e-6)
        vol = vol.clip(lower=1e-6)
        base = 1.0 / vol
        raw = base * mult
        tot = float(raw.sum())
        if not np.isfinite(tot) or tot <= 0:
            for s in prices.columns:
                w.loc[m, s] = 1.0 / n
            continue
        row = raw / tot
        for s in prices.columns:
            w.loc[m, s] = float(row[s])
        n_set += 1
    w = w.ffill().fillna(0.0).shift(1).fillna(0.0)  # T+1 forward-filled
    rets = prices.pct_change().reindex(w.index).fillna(0.0)
    port = (w * rets).sum(axis=1).fillna(0.0)
    gross = w.abs().sum(axis=1)
    tmin_raw = float((gross > 1e-9).mean())
    invested = gross > 1e-9
    n_held_min = float((w[invested] > 1e-9).sum(axis=1).min()) if bool(invested.any()) else 0.0
    print(f"signal sanity: tmin_raw={tmin_raw:.4f} months_set={n_set} "
          f"mean_gross={float(gross.mean()):.3f} min_names_held={n_held_min:.0f}")
    assert tmin_raw >= 0.70, f"signal tmin sanity failed: {tmin_raw}"
    assert n_held_min >= 20, f"tilt must never hold fewer than 20 names: {n_held_min}"
    return port, w, rets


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


# --- data (evolve_real lineage: rotation_universe panel + SPY twin) ---
uni = json.loads((ROOT / "config/universe.json").read_text(encoding="utf-8"))
PANEL = [t for t in uni["rotation_universe"] if t not in ("SPY",)]
closes = {}
for t in PANEL:
    try:
        closes[t] = load_csv(t)["close"]
    except OSError as e:
        print(f"panel skip {t}: {e}")
prices = pd.DataFrame(closes).dropna()
spy_close = load_csv("SPY")["close"].reindex(prices.index).dropna()
assert isinstance(spy_close, pd.Series)  # fail-closed Series guard (LSP)
prices = prices.reindex(spy_close.index).dropna()
spy_close = spy_close.reindex(prices.index)
print(f"panel {prices.shape} bars={len(prices)} n_names={len(prices.columns)}")

port, w, rets = bagged_tilt(
    prices, P["vol_lookback"], P["mom_lookbacks"], P["mom_skip"],
    P["tilt_gain"], P["tilt_clip"][0], P["tilt_clip"][1])
res = _rotation_result(port, spy_close, w, rets, FAMILY)
net = res["net"]
print(f"GA sharpe={res['sharpe']:.3f} dd={res['max_dd']:.4f} oos={res['oos']:.3f} "
      f"excess={res['excess']:+.3f}pp tmin={res['tmin']:.4f} trips={res['trips']} "
      f"dsr_lineage={res['dsr']:.4f} perm={res['perm_p']} boot={res['boot_p']} n={res['n_bars']}")

# Family-continuation DSR (v1=50..H12=59 -> 60), same helper as H-series.
try:
    dsr_fam = float(deflated_sharpe_ratio(len(net), float(res["sharpe"]) / np.sqrt(252.0), FAM_N))
except Exception:
    dsr_fam = 0.0
dsr_gate = min(float(res["dsr"]), dsr_fam)  # fail-closed: harsher of the two
print(f"dsr_fam(N=60)={dsr_fam:.4f} dsr_gate={dsr_gate:.4f}")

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
    "id": "ga_bagged_tilt_ensemble",
    "family": FAMILY,
    "params": P,
    "metrics": {"sharpe": res["sharpe"], "cagr": res["cagr"], "max_dd": res["max_dd"],
                "oos_sharpe": res["oos"], "excess": res["excess"], "tmin": res["tmin"],
                "dsr": dsr_gate, "dsr_fam_N60": round(dsr_fam, 4),
                "dsr_lineage": res["dsr"], "trips": res["trips"],
                "trades": res.get("trades"), "perm_p": res["perm_p"],
                "boot_p": res["boot_p"], "n_bars": res["n_bars"],
                "fam_trials": FAM_N,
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
tmp = RES_DIR / "eval_ga_bagged_tilt_ensemble.json.tmp"
final = RES_DIR / "eval_ga_bagged_tilt_ensemble.json"
with open(tmp, "w") as f:
    json.dump(eval_data, f, indent=2)
os.replace(tmp, final)
print(f"Wrote {final} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}")
