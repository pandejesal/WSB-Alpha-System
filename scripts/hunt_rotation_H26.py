#!/usr/bin/env python3
"""H26 confirmed-rotation hunt: H25-frozen legs (H24 vol-persistence CALM x
H7 duration/metals-4 STRESS) with a 2-day CONFIRMED H9-loose trigger.

CALM (frozen H24 params): 12-1 formation (252/21), top-decile 4-of-31, annual
  year-end reselection, SPY slot-fill to 5 equal-weight slots, deleverage-only
  vol-target clip(0.15 / trailing-63d unscaled-sleeve ann vol, 0.5, 1.0).
STRESS (frozen H7 leg): 4 lowest trailing-252d-beta among fixed sleeve
  [TLT, GLD, SLV, HYG, UUP], month-end selection, equal-weight.
TRIGGER (H9-loose + 2-DAY CONFIRMATION, past-only, T+1): raw =
  (SPY close < SMA200) OR (SPY trailing-60d return < -8%) computed shift1;
  confirmed(t) = raw(t) AND raw(t-1). Rotate legs ONLY after the trigger
  persists 2 consecutive daily closes (filters one-day whipsaws).
ALWAYS-INVESTED: calm scale floor 0.5, stress gross 1.0, warmup fallback
  SPY=1 (never cash — tmin guard).

Full-row target-weight assignment daily (H7 lineage fix: no ffill
contamination), single T+1 shift of the combined target. Costs/gates via
evolve_real._rotation_result lineage (tiered W5). Paper only.

Pre-freeze (2026-09-12): H25 raw trigger 18 entries (occ 0.1743);
  confirmed 15 entries (occ 0.1649), 3 one-day whipsaws removed;
  usable confirmed 15 >= 6. PROCEED.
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

RUN_DIR = ROOT / "hunts/rotation/20260912-h26-rotation"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

FAMILY = "high_exposure_momentum"  # primary Track 5 family
FAM_N = 57  # momentum continuation: H25=56 -> H26=57 (fail-closed min below)

P = {"calm_lookback": 252, "calm_skip": 21, "calm_decile": 0.10,
     "calm_top_n": 4, "calm_slots": 5, "fill_asset": "SPY",
     "vol_target_ann": 0.15, "vol_lookback": 63,
     "scale_min": 0.5, "scale_max": 1.0,
     "stress_sma_slow": 200, "stress_trigger_60d": -0.08,
     "stress_confirm_days": 2,
     "stress_beta_lookback": 252, "stress_k": 4}

SLEEVE = ["TLT", "GLD", "SLV", "HYG", "UUP"]

# --- data (load_csv lineage; panel dropna-aligned; sleeve reindexed) ---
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
# Filter to 2019-01-02..2026-08-07 (1910-bar lineage window) to match sleeve data
prices = prices[prices.index >= "2019-01-02"]
Dates = prices.index
n = len(prices)
spy_close = prices["SPY"]
assert isinstance(spy_close, pd.Series)  # fail-closed Series guard
print(f"panel {prices.shape} {Dates[0].date()}..{Dates[-1].date()}")
assert n == 1910, f"loop-window breach: {n} != 1910"

OHLCV = ROOT / "market_data_2019_2026/ohlcv"
sleeve_close = {}
for s in SLEEVE:
    d = pd.read_csv(OHLCV / f"{s}.csv", parse_dates=["date"]).set_index("date").sort_index()
    sleeve_close[s] = d["close"].reindex(Dates)
sleeve_nan = {s: int(sleeve_close[s].isna().sum()) for s in SLEEVE}
print(f"sleeve NaN on panel index: {sleeve_nan}")
assert all(v <= 1 for v in sleeve_nan.values()), "sleeve gap beyond pct_change warmup"

ALL = PANEL + ["SPY"] + SLEEVE
all_close = pd.DataFrame({**{t: prices[t] for t in PANEL + ["SPY"]}, **sleeve_close})
all_rets = all_close.pct_change()

# --- CALM leg: H24-frozen, UNSHIFTED scaled target weights ---
rets = prices.pct_change()
year_ends = rets.index.to_series().groupby(lambda d: d.year).max().tolist()
w_uns = pd.DataFrame(np.nan, index=Dates, columns=prices.columns)
usable = 0
for m in year_ends:
    hist = rets.loc[:m].iloc[-(P["calm_lookback"] + P["calm_skip"]):-P["calm_skip"]]
    if len(hist) < 20:
        continue
    form = (1.0 + hist.fillna(0.0)).prod() - 1.0
    form = form.drop(labels=["SPY"], errors="ignore")
    picks = list(form.sort_values(ascending=False).head(int(P["calm_top_n"])).index)
    usable += 1
    legs = (picks + ["SPY"] * max(0, int(P["calm_slots"]) - len(picks)))[: int(P["calm_slots"])]
    w_uns.loc[m, legs] = 1.0 / len(legs)
w_uns_ffill = w_uns.ffill().fillna(0.0)
sleeve_uns = (w_uns_ffill * rets.fillna(0.0)).sum(axis=1).fillna(0.0)
rvol = sleeve_uns.rolling(int(P["vol_lookback"])).std() * np.sqrt(252)
with np.errstate(divide="ignore", invalid="ignore"):
    scale_raw = (float(P["vol_target_ann"]) / rvol).clip(float(P["scale_min"]), float(P["scale_max"]))
scale_raw = scale_raw.fillna(1.0)  # warmup: full weight (H24 convention)
w_calm = w_uns_ffill.mul(scale_raw, axis=0)  # UNSHIFTED target; single shift later
assert float(scale_raw.max()) <= 1.0 + 1e-9 and float(scale_raw.min()) >= 0.5 - 1e-9
print(f"calm: annual_set={usable} mean_scale={float(scale_raw.mean()):.4f}")

# --- STRESS trigger: H9-loose raw + 2-DAY CONFIRMATION, past-only ---
c = spy_close
sma_s = c.rolling(int(P["stress_sma_slow"])).mean().shift(1)
r60 = c.pct_change(60).shift(1)
raw = pd.Series(np.nan, index=Dates)
valid = sma_s.notna() & r60.notna()
raw[valid] = ((c.shift(1) < sma_s) | (r60 < P["stress_trigger_60d"])).astype(float)[valid]
raw_ff = raw.ffill().fillna(0.0)  # H25-equivalent raw state (warmup -> calm)
# H26 confirmation: confirmed(t) = raw(t) AND raw(t-1); both past-only closes.
stress = ((raw_ff == 1.0) & (raw_ff.shift(1).fillna(0.0) == 1.0)).astype(float)
raw_entries = raw_ff[(raw_ff == 1.0) & (raw_ff.shift(1).fillna(0.0) == 0.0)]
entries = stress[(stress == 1.0) & (stress.shift(1).fillna(0.0) == 0.0)]
whipsaw_1d = len(raw_entries) - len(entries)
print(f"trigger H25-raw: occupancy={float(raw_ff.mean()):.4f} entries={len(raw_entries)}")
print(f"trigger H26-confirmed: occupancy={float(stress.mean()):.4f} entries={len(entries)} "
      f"whipsaw_1d_removed={whipsaw_1d}")

# --- STRESS basket: H7-frozen monthly trailing-beta selection ---
R = pd.DataFrame({s: sleeve_close[s].pct_change() for s in SLEEVE}, index=Dates)
spy_r = c.pct_change().fillna(0.0)
month_ends = Dates.to_series().groupby(Dates.to_series().dt.to_period("M")).tail(1)
look, K = int(P["stress_beta_lookback"]), int(P["stress_k"])
spy_r_arr = spy_r.values
selections = {}
for me in month_ends:
    t = Dates.get_loc(me)
    if t < look:
        continue
    win = R.iloc[t - look:t]
    if int(win.notna().sum().min()) < look:
        continue
    elig = win.columns.tolist()
    W_ = win[elig].fillna(0.0).values
    m = spy_r_arr[t - look:t]
    mc = m - m.mean()
    denom = float(mc @ mc)
    if denom <= 0:
        continue
    Wc = W_ - W_.mean(axis=0, keepdims=True)
    betas = (Wc * mc[:, None]).sum(axis=0) / denom
    selections[me] = [elig[i] for i in np.argsort(betas)[:K]]
print(f"stress baskets: {len(selections)}; first={sorted(selections)[0].date() if selections else None}")
usable_entries = entries[entries.index >= sorted(selections)[0]] if selections else entries[:0]
usable_raw = raw_entries[raw_entries.index >= sorted(selections)[0]] if selections else raw_entries[:0]
print(f"usable stress entries H26-confirmed: {len(usable_entries)} (H25-raw usable: {len(usable_raw)})")
assert len(usable_entries) >= 6, "stress-episode guard failed"

# --- COMBINED target: full-row assignment daily (H7 lineage fix) ---
col = {a: j for j, a in enumerate(ALL)}
wvals = np.full((n, len(ALL)), np.nan)
sel_dates = sorted(selections)
cur_basket = None
si = 0
stress_arr = stress.values
calm_v = w_calm.reindex(columns=prices.columns).fillna(0.0).values
pcol = {a: prices.columns.get_loc(a) for a in prices.columns}
n_calm_days = n_stress_days = n_warm_spy = 0
for i, dt in enumerate(Dates):
    while si < len(sel_dates) and sel_dates[si] <= dt:
        cur_basket = selections[sel_dates[si]]
        si += 1
    if stress_arr[i] >= 0.5 and cur_basket is not None:
        for a in ALL:
            wvals[i, col[a]] = (1.0 / K) if a in cur_basket else 0.0
        n_stress_days += 1
    elif calm_v[i].sum() > 1e-12:
        for a in ALL:
            wvals[i, col[a]] = float(calm_v[i, pcol[a]]) if a in pcol else 0.0
        n_calm_days += 1
    else:  # warmup: no calm set yet and/or no basket -> SPY=1 (never cash)
        for a in ALL:
            wvals[i, col[a]] = 1.0 if a == "SPY" else 0.0
        n_warm_spy += 1
W = pd.DataFrame(wvals, index=Dates, columns=ALL)
assert bool((~W.isna()).all(axis=None)), "unwritten weight row detected"
gross_pre = W.sum(axis=1)
# DISCLOSED QUIRK (H24-frozen): calm year-end assignment overwrites only the
# new legs, so ffilled prior-year picks persist -> calm gross ranges
# [scale_min, ~1.8] (overlapping annual sleeves, verified byte-exact in
# H25 precheck check-A). Always-invested means gross>0 every row, never cash.
assert bool((gross_pre > 1e-9).all()), \
    f"cash row detected: min gross={gross_pre.min()}"
print(f"gross range [{gross_pre.min():.3f}, {gross_pre.max():.3f}] (calm overlap quirk, H24-frozen)")
print(f"occupancy split TARGET calm={n_calm_days} stress={n_stress_days} warmup_spy={n_warm_spy} n={n}")

# --- T+1 execution + lineage gates ---
pos = W.shift(1).fillna(0.0)
port = (pos * all_rets.fillna(0.0)).sum(axis=1).fillna(0.0)
tmin_pre = float((pos.abs().sum(axis=1) > 1e-9).mean())
assert tmin_pre >= 0.70, f"tmin sanity failed: {tmin_pre}"
print(f"tmin sanity OK: {tmin_pre:.4f} (always-invested rotation)")
exec_stress = ((pos[SLEEVE].abs().sum(axis=1) > 1e-9)).mean()
print(f"occupancy split EXECUTED calm~{1.0 - exec_stress:.4f} stress~{exec_stress:.4f}")

res = _rotation_result(port, spy_close, pos, all_rets.fillna(0.0), FAMILY)
net = res["net"]
print(f"H26 sharpe={res['sharpe']:.3f} dd={res['max_dd']:.4f} oos={res['oos']:.3f} "
      f"excess={res['excess']:+.3f}pp tmin={res['tmin']:.4f} trips={res['trips']} "
      f"dsr_lineage={res['dsr']:.4f} perm={res['perm_p']} boot={res['boot_p']} n={res['n_bars']}")

try:
    dsr_fam = float(deflated_sharpe_ratio(len(net), float(res["sharpe"]) / np.sqrt(252.0), FAM_N))
except Exception:
    dsr_fam = 0.0
dsr_gate = min(float(res["dsr"]), dsr_fam)  # fail-closed: harsher of the two
print(f"dsr_fam(N=57)={dsr_fam:.4f} dsr_gate={dsr_gate:.4f}")

m = {"sharpe": res["sharpe"], "max_dd": res["max_dd"], "oos": res["oos"],
     "excess": res["excess"], "dsr": dsr_gate, "trips": res["trips"],
     "tmin": res["tmin"], "perm_p": res["perm_p"], "boot_p": res["boot_p"]}
det = check_track_detailed(m)
t5 = det.get("high_exposure_momentum", {})
t4 = det.get("tail_risk_sentinel", {})
print("T5:", t5.get("passed"), t5.get("terms"))
print("T4(watch):", t4.get("passed"), t4.get("terms"))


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
print(f"real turnover days={real_switches} confirmed_entries={len(entries)} usable={len(usable_entries)} "
      f"(H25 raw entries={len(raw_entries)} usable={len(usable_raw)})")

L1 = res["sharpe"] >= 0.50 and res["max_dd"] <= 0.35 and res["excess"] > 0
T5_pass = bool(t5.get("passed")) and res["perm_p"] <= 0.05 and res["boot_p"] <= 0.05
T4_pass = bool(t4.get("passed")) and res["perm_p"] <= 0.05 and res["boot_p"] <= 0.05
wf_ok = wf_mean >= 0.50
if T5_pass and wf_ok:
    verdict, tracks = "PROMOTE", ["high_exposure_momentum"]
else:
    verdict, tracks = "HONEST_ABANDON", []

eval_data = {
    "id": "rotation_h26",
    "family": FAMILY,
    "params": dict(P, defensive_sleeve=SLEEVE, fam_trials_N=FAM_N),
    "metrics": {"sharpe": res["sharpe"], "cagr": res["cagr"], "max_dd": res["max_dd"],
                "oos_sharpe": res["oos"], "excess": res["excess"], "tmin": res["tmin"],
                "dsr": dsr_gate, "dsr_fam_N57": round(dsr_fam, 4),
                "dsr_lineage": res["dsr"], "trips": res["trips"],
                "trades": res.get("trades"), "perm_p": res["perm_p"],
                "boot_p": res["boot_p"], "n_bars": res["n_bars"],
                "fam_trials": FAM_N,
                "annual_reselections_usable": usable,
                "stress_entries_total": len(entries),
                "stress_entries_usable": len(usable_entries),
                "stress_entries_raw_total": len(raw_entries),
                "stress_entries_raw_usable": len(usable_raw),
                "whipsaw_1d_removed": whipsaw_1d,
                "false_positive_estimate": {
                    "one_day_raw_episodes_removed": whipsaw_1d,
                    "raw_entries": len(raw_entries),
                    "confirmed_entries": len(entries),
                    "note": "false-positive proxy = isolated 1-day raw-trigger episodes filtered by 2-day confirmation; true outcome-false-positives unobservable pre-gate",
                },
                "rotation_count_vs_h25": {
                    "h25_raw_entries": len(raw_entries),
                    "h26_confirmed_entries": len(entries),
                    "delta": len(entries) - len(raw_entries),
                    "real_turnover_days_h26": real_switches,
                },
                "occupancy_target": {"calm": n_calm_days, "stress": n_stress_days,
                                     "warmup_spy": n_warm_spy, "n": n},
                "occupancy_executed": {"calm_frac": round(1.0 - float(exec_stress), 4),
                                       "stress_frac": round(float(exec_stress), 4)},
                "real_turnover_days": real_switches,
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
    "Track4_watch_pass": T4_pass,
    "verdict": verdict,
    "paper_only": True,
}
tmp = RES_DIR / "eval_rotation_h26.json.tmp"
final = RES_DIR / "eval_rotation_h26.json"
with open(tmp, "w") as f:
    json.dump(eval_data, f, indent=2)
os.replace(tmp, final)
print(f"Wrote {final} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}")
