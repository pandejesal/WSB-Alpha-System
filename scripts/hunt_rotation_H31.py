#!/usr/bin/env python3
"""H31 stacked-filter rotation hunt: H30-EXACT stacked logic re-freeze
(H24-frozen vol-persistence CALM leg x H7-frozen duration/metals-4 STRESS
leg, SINGLE H9-loose trigger, calm + portfolio deleverage-only vol-targets
[0.5,1.0], H28-frozen dispersion ENTRY filter trailing-63d mean >
trailing-252d median, H30-frozen conviction-weighted stress sizing) with
FAM_N 61->62. DISCLOSURE: H30 already combined both mechanisms; H31 stacks
nothing new -- frozen re-freeze on a fresh prereg cycle (no retuning).
FAM_N = 62 (H30=61 -> H31=62, fail-closed min below).

H31 FROZEN (H30-exact, only delta vs H30 is FAM_N 61->62):
  CONVICTION SIZING (frozen ex-ante, sizing overlay only): on dispersion-gated
    stress days, split by trigger STRENGTH using the SAME past-only shift1
    trailing-60d SPY return as the trigger:
      DEEP crisis  (r60_shift1 < -0.15): full stress weight (1/K per basket).
      SHALLOW stress (gated but r60_shift1 >= -0.15): half stress (0.5/K per
        basket name) + half calm leg (0.5 x calm scaled weights).
    Calm leg takes the remainder. Entries/exits/occupancy identical to H28
    gating; NO exit-delay (H29 falsified overstaying: mean hold 111d).
  DISPERSION ENTRY FILTER (H28-frozen): calm->stress fires ONLY when
    trailing-63d mean dispersion > trailing-252d median at trigger close.
FAM_N = 62 (H30=61 -> H31=62, fail-closed min below).
ALWAYS-INVESTED: gross>0 every row asserted; warmup fallback SPY=1.
Full-row target-weight assignment daily, single T+1 shift of the scaled
combined target. Costs/gates via evolve_real._rotation_result lineage
(tiered W5). Paper only.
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

RUN_DIR = ROOT / "hunts/rotation/20260912-h31-rotation"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

FAMILY = "high_exposure_momentum"  # primary Track 5 family
FAM_N = 62  # momentum continuation: H30=61 -> H31=62 (fail-closed min below)
DEEP_R60 = -0.15  # H31 FROZEN (H30-exact): deep-crisis threshold on r60_shift1
SHALLOW_STRESS_W = 0.5  # H31 FROZEN (H30-exact): shallow stress sleeve weight
SHALLOW_CALM_W = 0.5  # H31 FROZEN (H30-exact): shallow calm-leg weight

P = {"calm_lookback": 252, "calm_skip": 21, "calm_decile": 0.10,
     "calm_top_n": 4, "calm_slots": 5, "fill_asset": "SPY",
     "calm_vol_target_ann": 0.15, "calm_vol_lookback": 63,
     "calm_scale_min": 0.5, "calm_scale_max": 1.0,
     "port_vol_target_ann": 0.15, "port_vol_lookback": 63,
     "port_scale_min": 0.5, "port_scale_max": 1.0,
     "stress_sma_slow": 200, "stress_trigger_60d": -0.08,
     "stress_beta_lookback": 252, "stress_k": 4,
     "disp_fast": 63, "disp_slow": 252,
     "deep_r60": DEEP_R60, "shallow_stress_w": SHALLOW_STRESS_W,
     "shallow_calm_w": SHALLOW_CALM_W}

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

# --- dispersion series (DH1 verified artifact, reindexed onto panel) ---
_breadth = pd.read_csv(ROOT / "hunts/data_hunt_20260911/breadth_features_20260912.csv",
                       parse_dates=["date"]).set_index("date").sort_index()
disp = _breadth["dispersion"].reindex(Dates)
print(f"dispersion NaN on panel index: {int(disp.isna().sum())} "
      f"first_valid={disp.first_valid_index().date()}")
disp_fast = disp.rolling(int(P["disp_fast"]), min_periods=int(P["disp_fast"])).mean()
disp_slow = disp.rolling(int(P["disp_slow"]), min_periods=int(P["disp_slow"])).median()
disp_gate = (disp_fast > disp_slow)  # NaN where windows incomplete -> suppress
print(f"dispersion gate: frac_high={float(disp_gate.fillna(False).mean()):.4f} "
      f"frac_unknown={float(disp_gate.isna().mean()):.4f}")

# --- CALM leg: H24-frozen, UNSHIFTED scaled target weights (H28-exact) ---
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
rvol = sleeve_uns.rolling(int(P["calm_vol_lookback"])).std() * np.sqrt(252)
with np.errstate(divide="ignore", invalid="ignore"):
    scale_raw = (float(P["calm_vol_target_ann"]) / rvol).clip(float(P["calm_scale_min"]), float(P["calm_scale_max"]))
scale_raw = scale_raw.fillna(1.0)  # warmup: full weight (H24 convention)
w_calm = w_uns_ffill.mul(scale_raw, axis=0)  # UNSHIFTED target; single shift later
assert float(scale_raw.max()) <= 1.0 + 1e-9 and float(scale_raw.min()) >= 0.5 - 1e-9
print(f"calm: annual_set={usable} mean_scale={float(scale_raw.mean()):.4f} "
      f"min={float(scale_raw.min()):.4f} max={float(scale_raw.max()):.4f}")

# --- STRESS trigger: H9-loose single trigger, past-only shift1 (H28-exact) ---
c = spy_close
sma_s = c.rolling(int(P["stress_sma_slow"])).mean().shift(1)
r60 = c.pct_change(60).shift(1)  # past-only; ALSO the deep/shallow splitter
stress_raw = pd.Series(np.nan, index=Dates)
valid = sma_s.notna() & r60.notna()
stress_raw[valid] = ((c.shift(1) < sma_s) | (r60 < P["stress_trigger_60d"])).astype(float)[valid]
stress = stress_raw.ffill().fillna(0.0)  # warmup -> calm
entries = stress[(stress == 1.0) & (stress.shift(1).fillna(0.0) == 0.0)].index
print(f"trigger (raw H28-exact): occupancy={float(stress.mean()):.4f} entries={len(entries)}")

# --- H28 FROZEN: dispersion-gated stress episodes (entries-only filter) ---
stress_arr = stress.values
gated = np.zeros(n)
admitted, suppressed = [], []
_in_ep, _ep_ok = False, False
for i, dt in enumerate(Dates):
    s = stress_arr[i]
    prev = stress_arr[i - 1] if i > 0 else 0.0
    if s >= 0.5 and prev < 0.5:  # raw entry at trigger close dt
        g = disp_gate.loc[dt]  # past-only windows ending at dt; NaN if incomplete
        _ep_ok = bool(g) if pd.notna(g) else False  # fail-closed suppress
        _in_ep = True
        (admitted if _ep_ok else suppressed).append(dt)
    elif s < 0.5:
        _in_ep, _ep_ok = False, False
    gated[i] = 1.0 if (_in_ep and _ep_ok) else 0.0
stress_g = pd.Series(gated, index=Dates)
print(f"dispersion filter: raw_entries={len(entries)} admitted={len(admitted)} "
      f"filtered_out={len(suppressed)}")
for dt in suppressed:
    print(f"  filtered-out {dt.date()} fast={disp_fast.loc[dt]:.5f} slow_med={disp_slow.loc[dt]:.5f}")
print(f"gated occupancy={float(stress_g.mean()):.4f}")

# --- H31 FROZEN (H30-exact): deep/shallow conviction split (past-only r60_shift1, frozen -0.15) ---
# Sizing overlay only: entries/exits/occupancy identical to H28 gating.
r60_arr = r60.reindex(Dates).values
gated_arr = stress_g.values
is_deep_day = (gated_arr >= 0.5) & (r60_arr < float(P["deep_r60"]))
is_shallow_day = (gated_arr >= 0.5) & ~(r60_arr < float(P["deep_r60"]))
# NaN r60 can only occur pre-warmup where gated==0 (trigger invalid there); guard:
is_deep_day = np.where(np.isnan(r60_arr), False, is_deep_day)
is_shallow_day = (gated_arr >= 0.5) & (~is_deep_day)
print(f"conviction split TARGET days: deep={int(is_deep_day.sum())} "
      f"shallow={int(is_shallow_day.sum())} gated={int(gated_arr.sum())}")
assert int(is_deep_day.sum()) + int(is_shallow_day.sum()) == int(gated_arr.sum()), \
    "deep+shallow must partition gated stress days"
# merged gated-episode classification: episode is deep if ANY day deep else shallow
_ep_bounds, _cur_start = [], None
for i in range(n):
    if gated_arr[i] >= 0.5 and _cur_start is None:
        _cur_start = i
    elif gated_arr[i] < 0.5 and _cur_start is not None:
        _ep_bounds.append((_cur_start, i - 1))
        _cur_start = None
if _cur_start is not None:
    _ep_bounds.append((_cur_start, n - 1))
deep_eps = sum(1 for (a, b) in _ep_bounds if is_deep_day[a:b + 1].any())
shallow_eps = len(_ep_bounds) - deep_eps
print(f"gated episodes={len(_ep_bounds)} deep_episodes={deep_eps} "
      f"shallow_episodes={shallow_eps} bounds={[(Dates[a].date().isoformat(), Dates[b].date().isoformat()) for (a, b) in _ep_bounds]}")

# --- STRESS basket: H7-frozen monthly trailing-beta selection (H28-exact) ---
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
first_sel = sorted(selections)[0] if selections else None
admitted_usable = [e for e in admitted if first_sel is not None and e >= first_sel]
print(f"usable admitted rotations: {len(admitted_usable)}")
assert len(admitted_usable) >= 6, "filtered-rotation guard failed (<6 usable)"

# --- COMBINED H31 target: full-row assignment daily (H30 lineage + conviction) ---
col = {a: j for j, a in enumerate(ALL)}
wvals = np.full((n, len(ALL)), np.nan)
sel_dates = sorted(selections)
cur_basket = None
si = 0
calm_v = w_calm.reindex(columns=prices.columns).fillna(0.0).values
pcol = {a: prices.columns.get_loc(a) for a in prices.columns}
n_calm_days = n_deep_days = n_shallow_days = n_warm_spy = 0
for i, dt in enumerate(Dates):
    while si < len(sel_dates) and sel_dates[si] <= dt:
        cur_basket = selections[sel_dates[si]]
        si += 1
    if gated_arr[i] >= 0.5 and cur_basket is not None:
        if is_deep_day[i]:
            # DEEP: full stress weight (H28-exact stress row)
            for a in ALL:
                wvals[i, col[a]] = (1.0 / K) if a in cur_basket else 0.0
            n_deep_days += 1
        else:
            # SHALLOW: half stress + half calm (calm takes remainder)
            for a in ALL:
                w_s = (SHALLOW_STRESS_W / K) if a in cur_basket else 0.0
                w_c = SHALLOW_CALM_W * float(calm_v[i, pcol[a]]) if a in pcol else 0.0
                wvals[i, col[a]] = w_s + w_c
            n_shallow_days += 1
    elif calm_v[i].sum() > 1e-12:
        for a in ALL:
            wvals[i, col[a]] = float(calm_v[i, pcol[a]]) if a in pcol else 0.0
        n_calm_days += 1
    else:  # warmup: no calm set yet and/or no basket -> SPY=1 (never cash)
        for a in ALL:
            wvals[i, col[a]] = 1.0 if a == "SPY" else 0.0
        n_warm_spy += 1
W_h31_pre = pd.DataFrame(wvals, index=Dates, columns=ALL)
assert bool((~W_h31_pre.isna()).all(axis=None)), "unwritten weight row detected"
gross_pre_f = W_h31_pre.sum(axis=1)
assert bool((gross_pre_f > 1e-9).all()), \
    f"cash row detected in H31 pre-scale target: min gross={gross_pre_f.min()}"
print(f"H31 pre-scale gross range [{gross_pre_f.min():.3f}, {gross_pre_f.max():.3f}]")
print(f"occupancy split TARGET calm={n_calm_days} deep={n_deep_days} "
      f"shallow={n_shallow_days} warmup_spy={n_warm_spy} n={n}")

# --- H30-EXACT portfolio-level deleverage-only vol-target (on H31 target) ---
# Past-only: trailing-63d vol of the H31-target-implied (unshifted, pre-cost)
# return series. Warmup fillna 1.0 (full weight, H24 convention).
r_imp = (W_h31_pre * all_rets.fillna(0.0)).sum(axis=1).fillna(0.0)
pvol = r_imp.rolling(int(P["port_vol_lookback"])).std() * np.sqrt(252)
with np.errstate(divide="ignore", invalid="ignore"):
    port_scale = (float(P["port_vol_target_ann"]) / pvol).clip(
        float(P["port_scale_min"]), float(P["port_scale_max"]))
port_scale = port_scale.fillna(1.0)
assert float(port_scale.max()) <= 1.0 + 1e-9 and float(port_scale.min()) >= 0.5 - 1e-9
print(f"port_scale: mean={float(port_scale.mean()):.4f} min={float(port_scale.min()):.4f} "
      f"max={float(port_scale.max()):.4f} frac_at_floor={float((port_scale <= 0.5 + 1e-9).mean()):.4f} "
      f"frac_at_cap={float((port_scale >= 1.0 - 1e-9).mean()):.4f}")
W = W_h31_pre.mul(port_scale, axis=0)
assert bool((~W.isna()).all(axis=None)), "NaN in scaled weights"
gross_pre = W.sum(axis=1)
assert bool((gross_pre > 1e-9).all()), \
    f"cash row detected: min gross={gross_pre.min()}"
print(f"scaled gross range [{gross_pre.min():.3f}, {gross_pre.max():.3f}] "
      f"(always-invested)")

# --- calm/deep/shallow split of the PORTFOLIO scale (executed-regime diagnostics) ---
is_stress = (gated_arr >= 0.5)
print(f"port_scale calm-days mean={float(port_scale[~is_stress].mean()):.4f} "
      f"deep-days mean={float(port_scale[is_deep_day].mean()) if is_deep_day.any() else float('nan'):.4f} "
      f"shallow-days mean={float(port_scale[is_shallow_day].mean()) if is_shallow_day.any() else float('nan'):.4f}")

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
print(f"H31 sharpe={res['sharpe']:.3f} dd={res['max_dd']:.4f} oos={res['oos']:.3f} "
      f"excess={res['excess']:+.3f}pp tmin={res['tmin']:.4f} trips={res['trips']} "
      f"dsr_lineage={res['dsr']:.4f} perm={res['perm_p']} boot={res['boot_p']} n={res['n_bars']}")
print(f"DEEP-vs-SHALLOW: gated_episodes={len(_ep_bounds)} deep_episodes={deep_eps} "
      f"shallow_episodes={shallow_eps} deep_days={int(is_deep_day.sum())} "
      f"shallow_days={int(is_shallow_day.sum())} perm={res['perm_p']}")

try:
    dsr_fam = float(deflated_sharpe_ratio(len(net), float(res["sharpe"]) / np.sqrt(252.0), FAM_N))
except Exception:
    dsr_fam = 0.0
dsr_gate = min(float(res["dsr"]), dsr_fam)  # fail-closed: harsher of the two
print(f"dsr_fam(N=62)={dsr_fam:.4f} dsr_gate={dsr_gate:.4f}")
print(f"dsr-delta-vs-H29: {dsr_gate - 0.9057:+.4f} (H29 dsr_gate 0.9057)")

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
print(f"real turnover days={real_switches} raw_entries={len(entries)} "
      f"admitted={len(admitted)} usable_admitted={len(admitted_usable)}")

L1 = res["sharpe"] >= 0.50 and res["max_dd"] <= 0.35 and res["excess"] > 0
T5_pass = bool(t5.get("passed")) and res["perm_p"] <= 0.05 and res["boot_p"] <= 0.05
T4_pass = bool(t4.get("passed")) and res["perm_p"] <= 0.05 and res["boot_p"] <= 0.05
wf_ok = wf_mean >= 0.50
if T5_pass and wf_ok:
    verdict, tracks = "PROMOTE", ["high_exposure_momentum"]
else:
    verdict, tracks = "HONEST_ABANDON", []

eval_data = {
    "id": "rotation_h31",
    "family": FAMILY,
    "params": dict(P, defensive_sleeve=SLEEVE, fam_trials_N=FAM_N,
                   h30_exact=True, exit_delay_trading_days=0,
                   dispersion_entry_filter="trailing-63d mean > trailing-252d median at trigger close, entries-only",
                   conviction_sizing="deep r60<-0.15 full stress 1/K; shallow half stress 0.5/K + half calm 0.5x, frozen ex-ante",
                   portfolio_overlay="deleverage-only 15% [0.5,1.0] trailing-63d"),
    "metrics": {"sharpe": res["sharpe"], "cagr": res["cagr"], "max_dd": res["max_dd"],
                "oos_sharpe": res["oos"], "excess": res["excess"], "tmin": res["tmin"],
                "dsr": dsr_gate, "dsr_fam_N62": round(dsr_fam, 4),
                "dsr_lineage": res["dsr"], "dsr_delta_vs_h29": round(dsr_gate - 0.9057, 4),
                "trips": res["trips"],
                "trades": res.get("trades"), "perm_p": res["perm_p"],
                "boot_p": res["boot_p"], "n_bars": res["n_bars"],
                "fam_trials": FAM_N,
                "annual_reselections_usable": usable,
                "raw_stress_entries": len(entries),
                "rotations_admitted": len(admitted),
                "rotations_filtered_out": len(suppressed),
                "rotations_filtered_out_dates": [d.strftime("%Y-%m-%d") for d in suppressed],
                "rotations_admitted_usable": len(admitted_usable),
                "deep_stress_episodes": deep_eps,
                "shallow_stress_episodes": shallow_eps,
                "gated_stress_episodes": len(_ep_bounds),
                "deep_stress_days": int(is_deep_day.sum()),
                "shallow_stress_days": int(is_shallow_day.sum()),
                "gated_episode_bounds": [(a.strftime("%Y-%m-%d") if hasattr(a, "strftime") else str(a),
                                          b.strftime("%Y-%m-%d") if hasattr(b, "strftime") else str(b))
                                         for (a, b) in [(Dates[x], Dates[y]) for (x, y) in _ep_bounds]],
                "deep_crisis_r60": float(P["deep_r60"]),
                "gated_occupancy": round(float(stress_g.mean()), 4),
                "occupancy_target": {"calm": n_calm_days, "deep": n_deep_days,
                                     "shallow": n_shallow_days,
                                     "warmup_spy": n_warm_spy, "n": n},
                "occupancy_executed": {"calm_frac": round(1.0 - float(exec_stress), 4),
                                       "stress_frac": round(float(exec_stress), 4)},
                "scale_stats": {
                    "calm_scale_mean": round(float(scale_raw.mean()), 4),
                    "calm_scale_min": round(float(scale_raw.min()), 4),
                    "calm_scale_max": round(float(scale_raw.max()), 4),
                    "port_scale_mean": round(float(port_scale.mean()), 4),
                    "port_scale_min": round(float(port_scale.min()), 4),
                    "port_scale_max": round(float(port_scale.max()), 4),
                    "port_scale_frac_at_floor": round(float((port_scale <= 0.5 + 1e-9).mean()), 4),
                    "port_scale_frac_at_cap": round(float((port_scale >= 1.0 - 1e-9).mean()), 4),
                    "port_scale_calm_mean": round(float(port_scale[~is_stress].mean()), 4),
                    "port_scale_deep_mean": round(float(port_scale[is_deep_day].mean()), 4) if is_deep_day.any() else None,
                    "port_scale_shallow_mean": round(float(port_scale[is_shallow_day].mean()), 4) if is_shallow_day.any() else None,
                    "scaled_gross_min": round(float(gross_pre.min()), 4),
                    "scaled_gross_max": round(float(gross_pre.max()), 4)},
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
tmp = RES_DIR / "eval_rotation_h31.json.tmp"
final = RES_DIR / "eval_rotation_h31.json"
with open(tmp, "w") as f:
    json.dump(eval_data, f, indent=2)
os.replace(tmp, final)
print(f"Wrote {final} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}")
