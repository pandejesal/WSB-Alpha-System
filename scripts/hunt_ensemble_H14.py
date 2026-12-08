#!/usr/bin/env python3
"""H14 ensemble hunt: frozen 50/50 weights-level blend of H6 + H11 sleeves.

Sleeve A (H6, cycle21, byte-identical params): 189d formation, 21d skip,
top-28 equal-weight, QUARTERLY reselection, deleverage-only 12%-ann
vol-target scale [0.7, 1.0]. Sleeve B (H11, cycle27, byte-identical
params): monthly inverse-63d-vol x clip(1+0.5*z(252-21 momentum),
0.25, 2.0), all 31 always held.

Blend (FROZEN pre-backtest, equal-risk prior — both sleeves run gross
~= 1.0 equity-beta; any post-hoc weight tuning voids the cycle37 prereg):
  w_blend = 0.5 * w_A + 0.5 * w_B   (executed-weights level, post-T+1-shift)

Lineage: evolve_real.load_csv/rotation_universe + _rotation_result
(tiered W5 costs on blended turnover => turnover netting, T+1),
check_track_detailed Track 5 gate, WF 3-fold + CPCV-proxy overlays
(frozen params, returns-level, disclosed). Paper only. Registry untouched
(PROMOTE writes a fixture copy in results/ only).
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
from src.backtest.gatespec38_tracks import check_track_detailed
from src.backtest.metrics import safe_sharpe

RUN_DIR = ROOT / "hunts/ensemble/20260912-h14-ensemble"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

FAMILY = "high_exposure_momentum"  # Track 5 target; equities cost tier (tier identical for all non-BTC families)
W_A = 0.5  # FROZEN pre-backtest (cycle37 prereg); tuning voids prereg
W_B = 0.5

P_A = {"lookback": 189, "skip": 21, "top_n": 28, "vol_target_ann": 0.12,
       "scale_min": 0.7, "scale_max": 1.0}
P_B = {"vol_lookback": 63, "mom_lookback": 252, "mom_skip": 21,
       "tilt_gain": 0.5, "tilt_clip": [0.25, 2.0]}


def first_trading_day_of_quarter(idx):
    months = first_trading_day_of_month(idx)
    return months[months.month.isin([1, 4, 7, 10])]


def sleeve_A_weights(prices: pd.DataFrame):
    """H6 builder, byte-identical logic (NaN-init + ffill + T+1 shift)."""
    lookback, skip, top_n = P_A["lookback"], P_A["skip"], P_A["top_n"]
    vol_target_ann, scale_min, scale_max = (P_A["vol_target_ann"],
                                            P_A["scale_min"], P_A["scale_max"])
    rets = prices.pct_change()
    quarters = first_trading_day_of_quarter(prices.index)
    w = pd.DataFrame(np.nan, index=prices.index, columns=prices.columns)
    unsc = pd.DataFrame(np.nan, index=prices.index, columns=prices.columns)
    for q in quarters:
        hist = rets.loc[:q].iloc[-(lookback + skip):-skip] if skip else rets.loc[:q].iloc[-lookback:]
        if len(hist) < 20:
            continue
        score = hist.mean().sort_values(ascending=False)
        picks = list(score.head(int(top_n)).index)
        wgt = {s: 1.0 / len(picks) for s in picks}
        for s, v in wgt.items():
            unsc.loc[q, s] = v
        up = unsc.ffill()
        sleeve = (up * rets).sum(axis=1).loc[:q].fillna(0.0)
        if len(sleeve) >= 60:
            trail = sleeve.iloc[-60:]
            rvol = float(trail.std() * np.sqrt(252)) if float(trail.std()) > 0 else np.nan
            scale = float(np.clip(vol_target_ann / rvol, scale_min, scale_max)) if rvol and rvol > 0 else 1.0
        else:
            scale = 1.0
        for s, v in wgt.items():
            w.loc[q, s] = v * scale
    return w.ffill().fillna(0.0).shift(1).fillna(0.0)


def sleeve_B_weights(prices: pd.DataFrame):
    """H11 builder, byte-identical logic (NaN-init + ffill + T+1 shift)."""
    vol_lb, mom_lb, skip = P_B["vol_lookback"], P_B["mom_lookback"], P_B["mom_skip"]
    gain, lo, hi = P_B["tilt_gain"], P_B["tilt_clip"][0], P_B["tilt_clip"][1]
    months = first_trading_day_of_month(prices.index)
    n = len(prices.columns)
    w = pd.DataFrame(np.nan, index=prices.index, columns=list(prices.columns))
    warm = 316
    for m in months:
        hist = prices.loc[:m]
        if len(hist) < warm:
            for s in prices.columns:
                w.loc[m, s] = 1.0 / n
            continue
        ref_skip = hist.iloc[-(skip + 1)]
        ref_mom = hist.iloc[-(mom_lb + 1)]
        tilt = ref_skip / ref_mom - 1.0
        rets_hist = hist.pct_change().iloc[-vol_lb:]
        vol = rets_hist.std(ddof=1).replace(0.0, np.nan).fillna(1e-6)
        vol = vol.clip(lower=1e-6)
        base = 1.0 / vol
        mu = float(tilt.mean())
        sd = float(tilt.std(ddof=0))
        z = pd.Series(0.0, index=tilt.index) if sd < 1e-12 else (tilt - mu) / sd
        mult = (1.0 + gain * z).clip(lower=lo, upper=hi)
        raw = base * mult
        tot = float(raw.sum())
        if not np.isfinite(tot) or tot <= 0:
            for s in prices.columns:
                w.loc[m, s] = 1.0 / n
            continue
        row = raw / tot
        for s in prices.columns:
            w.loc[m, s] = float(row[s])
    return w.ffill().fillna(0.0).shift(1).fillna(0.0)


def wf_3fold(net: pd.Series):
    n = len(net)
    edges = [0, n // 3, 2 * n // 3, n]
    return [round(float(safe_sharpe(net.iloc[edges[i]:edges[i + 1]])) if len(net.iloc[edges[i]:edges[i + 1]]) > 20 else 0.0, 4)
            for i in range(3)]


def cpcv_proxy(net: pd.Series):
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
assert isinstance(spy_close, pd.Series)
prices = prices.reindex(spy_close.index).dropna()
print(f"panel {prices.shape} bars={len(prices)} n_names={len(prices.columns)}")
rets = prices.pct_change()

wA = sleeve_A_weights(prices)
wB = sleeve_B_weights(prices)
# Frozen blend at executed-weights level (both sleeves already T+1 shifted).
w = (W_A * wA + W_B * wB).fillna(0.0)
gross = w.abs().sum(axis=1)
tmin_raw = float((gross > 1e-9).mean())
print(f"signal sanity: tmin_raw={tmin_raw:.4f} blend_gross_mean={float(gross.mean()):.4f} "
      f"gross_min_postwarm={float(gross.iloc[316:].min()):.4f}")
assert tmin_raw >= 0.70, f"signal tmin sanity failed: {tmin_raw}"

port_pre = (w * rets).sum(axis=1).fillna(0.0)
portA_pre = (wA.fillna(0.0) * rets).sum(axis=1).fillna(0.0)
portB_pre = (wB.fillna(0.0) * rets).sum(axis=1).fillna(0.0)

resA = _rotation_result(portA_pre, spy_close, wA.fillna(0.0), rets, FAMILY)
resB = _rotation_result(portB_pre, spy_close, wB.fillna(0.0), rets, FAMILY)
res = _rotation_result(port_pre, spy_close, w, rets, FAMILY)
net = res["net"]
netA, netB = resA["net"], resB["net"]
print(f"sleeveA sharpe={resA['sharpe']:.3f} dd={resA['max_dd']:.4f} excess={resA['excess']:+.2f}pp")
print(f"sleeveB sharpe={resB['sharpe']:.3f} dd={resB['max_dd']:.4f} excess={resB['excess']:+.2f}pp")
print(f"H14 sharpe={res['sharpe']:.3f} dd={res['max_dd']:.4f} oos={res['oos']:.3f} "
      f"excess={res['excess']:+.3f}pp tmin={res['tmin']:.4f} trips={res['trips']} "
      f"dsr_lineage={res['dsr']:.4f} perm={res['perm_p']} boot={res['boot_p']} n={res['n_bars']}")

rho_all = float(netA.corr(netB))
covid = (netA.loc["2020-02-20":"2020-04-30"], netB.loc["2020-02-20":"2020-04-30"])
bear = (netA.loc["2022-01-01":"2022-12-31"], netB.loc["2022-01-01":"2022-12-31"])
rho_covid = float(covid[0].corr(covid[1])) if len(covid[0]) > 10 else float("nan")
rho_bear = float(bear[0].corr(bear[1])) if len(bear[0]) > 10 else float("nan")
print(f"inter-sleeve rho: all={rho_all:.4f} covid={rho_covid:.4f} bear2022={rho_bear:.4f}")

m = {"sharpe": res["sharpe"], "max_dd": res["max_dd"], "oos": res["oos"],
     "excess": res["excess"], "dsr": float(res["dsr"]), "trips": res["trips"],
     "tmin": res["tmin"], "perm_p": res["perm_p"], "boot_p": res["boot_p"]}
det = check_track_detailed(m)
t5 = det.get("high_exposure_momentum", {})
t4 = det.get("tail_risk_sentinel", {})
print("T5:", t5.get("passed"), t5.get("terms"))
print("T4(watch):", t4.get("passed"), t4.get("terms"))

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
    "id": "ensemble_h14",
    "family": "ensemble",
    "params": {"sleeve_A": "H6_frozen_189_21_28_quarterly_voltarget12",
               "sleeve_B": "H11_frozen_vol63_mom252-21_gain0.5_monthly_all31",
               "weight_A": W_A, "weight_B": W_B, "blend_level": "weights"},
    "metrics": {"sharpe": res["sharpe"], "cagr": res["cagr"], "max_dd": res["max_dd"],
                "oos_sharpe": res["oos"], "excess": res["excess"], "tmin": res["tmin"],
                "dsr": float(res["dsr"]), "dsr_lineage": res["dsr"],
                "trips": res["trips"], "trades": res.get("trades"),
                "perm_p": res["perm_p"], "boot_p": res["boot_p"],
                "n_bars": res["n_bars"],
                "sleeve_A": {"sharpe": resA["sharpe"], "max_dd": resA["max_dd"],
                             "excess": resA["excess"], "dsr": resA["dsr"],
                             "perm_p": resA["perm_p"]},
                "sleeve_B": {"sharpe": resB["sharpe"], "max_dd": resB["max_dd"],
                             "excess": resB["excess"], "dsr": resB["dsr"],
                             "perm_p": resB["perm_p"]},
                "inter_sleeve_rho_all": round(rho_all, 4),
                "inter_sleeve_rho_covid": round(rho_covid, 4),
                "inter_sleeve_rho_bear2022": round(rho_bear, 4),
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
    "prereg_ref": "docs/data/cycle37_prereg_ensemble.md",
    "verdict": verdict,
    "paper_only": True,
}
tmp = RES_DIR / "eval_ensemble_h14.json.tmp"
final = RES_DIR / "eval_ensemble_h14.json"
with open(tmp, "w") as f:
    json.dump(eval_data, f, indent=2)
os.replace(tmp, final)
print(f"Wrote {final} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}")

if verdict == "PROMOTE":
    reg = json.loads((ROOT / "strategies/registry.json").read_text(encoding="utf-8"))
    entry = {"id": "ensemble_h14", "family": "ensemble", "status": "paper",
             "spec": "hunts/ensemble/20260912-h14-ensemble/candidates/ensemble_h14.yaml",
             "metrics": eval_data["metrics"], "tracks_cleared": tracks}
    fix = dict(reg) if isinstance(reg, dict) else {"strategies": reg}
    fix.setdefault("strategies", []).append(entry)
    ftmp = RES_DIR / "registry_fixture_ensemble_h14.json.tmp"
    ffinal = RES_DIR / "registry_fixture_ensemble_h14.json"
    with open(ftmp, "w") as f:
        json.dump(fix, f, indent=2)
    os.replace(ftmp, ffinal)
    print(f"Fixture registry copy written (real registry untouched): {ffinal}")
