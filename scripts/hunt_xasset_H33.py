#!/usr/bin/env python3
"""H33 cross-asset risk-parity trend hunt (NEW family xasset_momentum, FAM_N=1).

Concept (a): 5 cross-asset ETFs [SPY, TLT, GLD, HYG, UUP] (all verified in
market_data_2019_2026/ohlcv/), each own-trend-filtered (month-end close >
trailing-200d SMA, past-only iloc[t-200:t], full windows required), passing
legs inverse-trailing-63d-vol weighted (iloc[t-63:t], full window, vol>0),
normalized, monthly month-end rebalance, T+1 execution, always-invested
(gross=1 every row; zero-pass fallback equal-weight all 5 — never fired in
probe 0/80; warmup SPY=1). Costs/gates via evolve_real._rotation_result
lineage (tiered W5). Paper only.
"""

import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import pandas as pd

from evolve_real import _rotation_result
from src.backtest.defend.trial_ledger import deflated_sharpe_ratio
from src.backtest.gatespec38_tracks import check_track_detailed
from src.backtest.metrics import safe_sharpe

RUN_DIR = ROOT / "hunts/xasset/20260912-h33-xasset"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

FAMILY = "xasset_momentum"  # NEW family -> FAM_N = 1 (first trial, honest low-N)
FAM_N = 1

LEGS = ["SPY", "TLT", "GLD", "HYG", "UUP"]
P = {"trend_sma": 200, "vol_lookback": 63}

# --- data (direct local-CSV reads like H28 sleeve pattern: load_csv enforces
# the W13 universe.json filter which excludes cross-asset ETFs; files verified
# present locally; dropna-aligned panel) ---

OHLCV = ROOT / "market_data_2019_2026/ohlcv"
uni = {}
for t in LEGS:
    try:
        d = pd.read_csv(OHLCV / f"{t}.csv", parse_dates=["date"]).set_index("date").sort_index()
        uni[t] = d["close"]
    except OSError as e:
        print(f"LEG MISSING — ABANDON LEG {t}: {e}")
        raise SystemExit(f"ABANDON: leg {t} missing from local OHLCV")
prices = pd.DataFrame(uni).dropna()
Dates = prices.index
n = len(prices)
spy_close = prices["SPY"]
assert isinstance(spy_close, pd.Series)  # fail-closed Series guard
print(f"panel {prices.shape} {Dates[0].date()}..{Dates[-1].date()}")
assert n == 1910, f"panel length drift: {n}"

rets = prices.pct_change()
SMA, VOL = int(P["trend_sma"]), int(P["vol_lookback"])

# --- monthly targets: NaN-init, full-row assignment (never zero-init) ---
month_ends = Dates.to_series().groupby(Dates.to_series().dt.to_period("M")).tail(1)
wvals = np.full((n, len(LEGS)), np.nan)
col = {a: j for j, a in enumerate(LEGS)}
n_rebal = n_fallback = n_warm = 0
pass_counts = {a: 0 for a in LEGS}
first_full = None
for me in month_ends:
    t = Dates.get_loc(me)
    if t < 252:
        continue
    if first_full is None:
        first_full = me
    sma = {a: prices[a].iloc[t - SMA:t].mean() for a in LEGS}
    vol = {a: rets[a].iloc[t - VOL:t].std() for a in LEGS}
    if any(pd.isna(sma[a]) or pd.isna(vol[a]) or vol[a] <= 0 for a in LEGS):
        # incomplete window -> exclude affected legs only
        avail = [a for a in LEGS
                 if pd.notna(sma[a]) and pd.notna(vol[a]) and vol[a] > 0]
    else:
        avail = list(LEGS)
    passing = [a for a in avail if prices[a].iloc[t] > sma[a]]
    if not passing:
        w = {a: 1.0 / len(LEGS) for a in LEGS}  # zero-pass fallback (probe: never fires)
        n_fallback += 1
    else:
        inv = {a: 1.0 / vol[a] for a in passing}
        tot = sum(inv.values())
        w = {a: (inv[a] / tot if a in passing else 0.0) for a in LEGS}
        for a in passing:
            pass_counts[a] += 1
    # stamp this month-end row; daily ffill handled below via reindex/ffill
    for a in LEGS:
        wvals[t, col[a]] = w[a]
    n_rebal += 1
print(f"rebalances={n_rebal} fallbacks={n_fallback} first_full={first_full.date()}")
print(f"pass_counts={pass_counts}")

W_tgt = pd.DataFrame(wvals, index=Dates, columns=LEGS)
W_ff = W_tgt.ffill()
# warmup (before first full-window rebalance): SPY=1 (never cash)
warm = W_ff["SPY"].isna()
for a in LEGS:
    W_ff.loc[warm, a] = 1.0 if a == "SPY" else 0.0
n_warm = int(warm.sum())
assert bool((~W_ff.isna()).all(axis=None)), "unwritten weight row detected"
gross = W_ff.sum(axis=1)
assert bool((gross > 1e-9).all()), f"cash row: min gross={gross.min()}"
assert bool(((gross - 1.0).abs() < 1e-9).all()), \
    f"gross != 1: range [{gross.min()}, {gross.max()}]"
print(f"gross range [{gross.min():.4f}, {gross.max():.4f}] warm_spy_rows={n_warm}")

# --- T+1 execution + lineage gates ---
pos = W_ff.shift(1).fillna(0.0)
port = (pos * rets.fillna(0.0)).sum(axis=1).fillna(0.0)
tmin_pre = float((pos.abs().sum(axis=1) > 1e-9).mean())
assert tmin_pre >= 0.70, f"tmin sanity failed: {tmin_pre}"
print(f"tmin sanity OK: {tmin_pre:.4f} (always-invested basket)")

res = _rotation_result(port, spy_close, pos, rets.fillna(0.0), FAMILY)
net = res["net"]
print(f"H33 sharpe={res['sharpe']:.3f} dd={res['max_dd']:.4f} oos={res['oos']:.3f} "
      f"excess={res['excess']:+.3f}pp tmin={res['tmin']:.4f} trips={res['trips']} "
      f"dsr_lineage={res['dsr']:.4f} perm={res['perm_p']} boot={res['boot_p']} n={res['n_bars']}")

try:
    dsr_fam = float(deflated_sharpe_ratio(len(net), float(res["sharpe"]) / np.sqrt(252.0), FAM_N))
except Exception:
    dsr_fam = 0.0
dsr_gate = min(float(res["dsr"]), dsr_fam)  # fail-closed: harsher of the two
print(f"dsr_fam(N=1)={dsr_fam:.4f} dsr_gate={dsr_gate:.4f}")

m = {"sharpe": res["sharpe"], "max_dd": res["max_dd"], "oos": res["oos"],
     "excess": res["excess"], "dsr": dsr_gate, "trips": res["trips"],
     "tmin": res["tmin"], "perm_p": res["perm_p"], "boot_p": res["boot_p"]}
det = check_track_detailed(m)
t5 = det.get("high_exposure_momentum", {})
print("T5:", t5.get("passed"), t5.get("terms"))


def wf_3fold(net_s):
    edges = [0, n // 3, 2 * n // 3, n]
    folds = []
    for i in range(3):
        seg = net_s.iloc[edges[i]:edges[i + 1]]
        folds.append(round(float(safe_sharpe(seg)) if len(seg) > 20 else 0.0, 4))
    return folds


def cpcv_proxy(net_s):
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

turn = pos.diff().abs().sum(axis=1)
real_switches = int((turn > 1e-9).sum())
print(f"real turnover days={real_switches} rebalances={n_rebal} fallbacks={n_fallback}")

L1 = res["sharpe"] >= 0.50 and res["max_dd"] <= 0.35 and res["excess"] > 0
T5_pass = bool(t5.get("passed")) and res["perm_p"] <= 0.05 and res["boot_p"] <= 0.05
wf_ok = wf_mean >= 0.50
if T5_pass and wf_ok:
    verdict, tracks = "PROMOTE", ["high_exposure_momentum"]
else:
    verdict, tracks = "HONEST_ABANDON", []

eval_data = {
    "id": "xasset_h33",
    "family": FAMILY,
    "params": dict(P, legs=LEGS, fam_trials_N=FAM_N,
                   rebalance="monthly_month_end", exec_delay=1,
                   zero_pass_fallback="equal_weight_all_5",
                   warmup_fallback="SPY_1"),
    "metrics": {"sharpe": res["sharpe"], "cagr": res["cagr"], "max_dd": res["max_dd"],
                "oos_sharpe": res["oos"], "excess": res["excess"], "tmin": res["tmin"],
                "dsr": dsr_gate, "dsr_fam_N1": round(dsr_fam, 4),
                "dsr_lineage": res["dsr"],
                "trips": res["trips"],
                "trades": res.get("trades"), "perm_p": res["perm_p"],
                "boot_p": res["boot_p"], "n_bars": res["n_bars"],
                "fam_trials": FAM_N,
                "rebalances": n_rebal, "zero_pass_fallbacks": n_fallback,
                "warmup_spy_rows": n_warm,
                "leg_pass_counts": pass_counts,
                "real_turnover_days": real_switches,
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
tmp = RES_DIR / "eval_xasset_h33.json.tmp"
final = RES_DIR / "eval_xasset_h33.json"
with open(tmp, "w") as f:
    json.dump(eval_data, f, indent=2)
os.replace(tmp, final)
print(f"Wrote {final} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}")
