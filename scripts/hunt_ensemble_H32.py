#!/usr/bin/env python3
"""H32 ltrend-drift blend hunt: H16 spy_ltrend w298 sleeve + H30 conviction-rotation sleeve.

Sleeve L (H16 frozen, semantics identical to scripts/hunt_ltrend_H16.py):
  signal = 1[close_t > SMA_298(close) shifted 1 bar] (past-only), warmup
  first 298 bars flat, T+1 via evolve_real.backtest, W5 tiered equity
  costs, identical-window SPY twin. NaN-init frame, every bar assigned.
Sleeve R (H30 frozen, logic identical to scripts/hunt_rotation_H30.py):
  H29-exact rotation minus exit-delay (H24-frozen calm x H7-frozen
  duration/metals-4 stress, H9-loose single trigger, calm + portfolio
  deleverage-only vol-targets [0.5,1.0], dispersion entry filter) PLUS
  conviction-weighted stress sizing (deep r60<-0.15 full stress /
  shallow half stress + half calm, frozen ex-ante). FAM_N=61.
  Costs/gates via evolve_real._rotation_result lineage (tiered W5).

Modes:
  probe : build both sleeves (evolve_real lineage, T+1, W5 costs, SPY twin;
          NaN-init before ffill), re-verify each standalone vs its recorded
          eval (cycle184/h16 + cycle198/h30), measure inter-sleeve
          daily-return correlation on the identical window, compute
          risk-parity weights (inverse mean trailing-63d vol). Writes
          hunts/ensemble/20260912-h32-blend/results/probe_h32.json with
          decision PROCEED (both sleeves match recorded AND rho<0.50)
          else ABANDON. No blend backtest runs in probe mode.
  full  : fail-closed; requires probe PROCEED. Returns-level blend
          net = wL*netL + wR*netR with FROZEN probe weights, Track 5 gate +
          WF-3 + CPCV-proxy + perm/boot + DSR overlays. Writes
          results/eval_ensemble_h32.json. PROMOTE only on full conjunction
          (fixture registry copy only; real registry untouched).

Paper only. Registry untouched (BARE preregister.py record path owns loop writes).
"""
import argparse
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import pandas as pd

from evolve_real import (
    _dsr_n_trials,
    backtest,
    cagr,
    load_csv,
    _rotation_result,
    max_dd,
    stationary_bootstrap_p,
)
from src.backtest.defend.trial_ledger import deflated_sharpe_ratio
from src.backtest.gatespec38_tracks import check_track_detailed
from src.backtest.metrics import safe_sharpe

RUN_DIR = ROOT / "hunts/ensemble/20260912-h32-blend"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)
PROBE_PATH = RES_DIR / "probe_h32.json"
EVAL_PATH = RES_DIR / "eval_ensemble_h32.json"

FAMILY_L = "spy_ltrend"
FAMILY_R = "high_exposure_momentum"
FAMILY_BLEND = "ensemble"
CORR_PROCEED_MAX = 0.50
K_PERM = 200
RNG_SEED = 7

# ---- frozen sleeve params (brief.yaml) ----
W_LTREND = 298
FAM_N_R = 61
DEEP_R60 = -0.15
SHALLOW_STRESS_W = 0.5
SHALLOW_CALM_W = 0.5
P_R = {"calm_lookback": 252, "calm_skip": 21, "calm_decile": 0.10,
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

# Recorded evals (re-verification targets, step 1 of mandate)
REC_L = {"sharpe": 1.0730360378091524, "max_dd": 0.18740354453674446,
         "oos": 1.431740194278287, "excess": -96.62, "tmin": 0.6906,
         "dsr": 0.4914, "trips": 10, "perm_p": 0.055, "boot_p": 0.0,
         "n_bars": 1910,
         "src": "hunts/spy_ltrend/20260912-h16-ltrend/results/eval_spy_ltrend_h16.json"}
REC_R = {"sharpe": 1.5925245164129316, "max_dd": 0.20795603874804505,
         "oos": 1.7295596273265168, "excess": 234.37, "tmin": 0.9995,
         "dsr": 0.9433, "trips": 12, "perm_p": 0.075, "boot_p": 0.0,
         "n_bars": 1910,
         "src": "hunts/rotation/20260912-h30-rotation/results/eval_rotation_h30.json"}


def dsr_at_n(sh, t, n):
    try:
        return float(deflated_sharpe_ratio(t, float(sh) / np.sqrt(252.0), n))
    except Exception:
        return 0.0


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


# ================= sleeve L (H16, identical semantics) =================
def build_sleeve_L():
    spy = load_csv("SPY")
    close = spy["close"]
    assert isinstance(close, pd.Series)
    n = len(close)
    print(f"sleeveL SPY bars={n} {close.index[0].date()}..{close.index[-1].date()}", flush=True)
    assert n == 1910, f"loop-window breach: {n} != 1910"
    sma = close.rolling(W_LTREND).mean().shift(1)
    assert isinstance(sma, pd.Series)
    cvals = close.values
    svals = sma.values
    raw = np.full(n, np.nan)
    n_warm = 0
    for i in range(n):
        s = svals[i]
        if not np.isfinite(s):
            raw[i] = 0.0
            n_warm += 1
        else:
            raw[i] = 1.0 if cvals[i] > s else 0.0
    assert bool(np.isfinite(raw).all()), "unwritten signal row detected"
    sig = pd.Series(raw, index=close.index)
    assert isinstance(sig, pd.Series)
    tmin_raw = float((sig > 1e-9).mean())
    print(f"sleeveL signal sanity: window={W_LTREND} warmup_flat_bars={n_warm} "
          f"nan_rate={float(sig.isna().mean()):.4f} tmin_raw={tmin_raw:.4f}", flush=True)
    res = backtest(sig, close, close, FAMILY_L)
    net = res["net"]
    print(f"sleeveL sharpe={res['sharpe']:.4f} dd={res['max_dd']:.4f} "
          f"oos={res['oos']:.4f} excess={res['excess']:+.2f}pp "
          f"tmin={res['tmin']:.4f} trips={res['trips']} "
          f"dsr_lineage={res['dsr']:.4f} perm={res['perm_p']} "
          f"boot={res['boot_p']} n={res['n_bars']}", flush=True)
    dsr_gate = min(float(res["dsr"]), dsr_at_n(res["sharpe"], len(net), 383))
    print(f"sleeveL dsr_gate(min lineage,N383)={dsr_gate:.4f}", flush=True)
    out = dict(res)
    out["dsr"] = round(dsr_gate, 4)
    out["net"] = net
    return out


# ================= sleeve R (H30, identical logic) =================
def build_sleeve_R():
    _uni = json.loads((ROOT / "config/universe.json").read_text(encoding="utf-8"))
    PANEL = list(_uni["rotation_universe"])
    uni = {}
    for t in PANEL + ["SPY"]:
        try:
            uni[t] = load_csv(t)["close"]
        except OSError as e:
            print(f"universe skip {t}: {e}")
    prices = pd.DataFrame(uni).dropna()
    Dates = prices.index
    n = len(prices)
    spy_close = prices["SPY"]
    assert isinstance(spy_close, pd.Series)
    print(f"sleeveR panel {prices.shape} {Dates[0].date()}..{Dates[-1].date()}", flush=True)
    assert n == 1910, f"loop-window breach: {n} != 1910"

    OHLCV = ROOT / "market_data_2019_2026/ohlcv"
    sleeve_close = {}
    for s in SLEEVE:
        d = pd.read_csv(OHLCV / f"{s}.csv", parse_dates=["date"]).set_index("date").sort_index()
        sleeve_close[s] = d["close"].reindex(Dates)
    sleeve_nan = {s: int(sleeve_close[s].isna().sum()) for s in SLEEVE}
    print(f"sleeveR sleeve NaN on panel index: {sleeve_nan}", flush=True)
    assert all(v <= 1 for v in sleeve_nan.values()), "sleeve gap beyond pct_change warmup"

    ALL = PANEL + ["SPY"] + SLEEVE
    all_close = pd.DataFrame({**{t: prices[t] for t in PANEL + ["SPY"]}, **sleeve_close})
    all_rets = all_close.pct_change()

    _breadth = pd.read_csv(ROOT / "hunts/data_hunt_20260911/breadth_features_20260912.csv",
                           parse_dates=["date"]).set_index("date").sort_index()
    disp = _breadth["dispersion"].reindex(Dates)
    disp_fast = disp.rolling(int(P_R["disp_fast"]), min_periods=int(P_R["disp_fast"])).mean()
    disp_slow = disp.rolling(int(P_R["disp_slow"]), min_periods=int(P_R["disp_slow"])).median()
    disp_gate = (disp_fast > disp_slow)
    print(f"sleeveR dispersion gate: frac_high={float(disp_gate.fillna(False).mean()):.4f} "
          f"frac_unknown={float(disp_gate.isna().mean()):.4f}", flush=True)

    rets = prices.pct_change()
    year_ends = rets.index.to_series().groupby(lambda d: d.year).max().tolist()
    w_uns = pd.DataFrame(np.nan, index=Dates, columns=prices.columns)
    usable = 0
    for m in year_ends:
        hist = rets.loc[:m].iloc[-(P_R["calm_lookback"] + P_R["calm_skip"]):-P_R["calm_skip"]]
        if len(hist) < 20:
            continue
        form = (1.0 + hist.fillna(0.0)).prod() - 1.0
        form = form.drop(labels=["SPY"], errors="ignore")
        picks = list(form.sort_values(ascending=False).head(int(P_R["calm_top_n"])).index)
        usable += 1
        legs = (picks + ["SPY"] * max(0, int(P_R["calm_slots"]) - len(picks)))[: int(P_R["calm_slots"])]
        w_uns.loc[m, legs] = 1.0 / len(legs)
    w_uns_ffill = w_uns.ffill().fillna(0.0)
    sleeve_uns = (w_uns_ffill * rets.fillna(0.0)).sum(axis=1).fillna(0.0)
    rvol = sleeve_uns.rolling(int(P_R["calm_vol_lookback"])).std() * np.sqrt(252)
    with np.errstate(divide="ignore", invalid="ignore"):
        scale_raw = (float(P_R["calm_vol_target_ann"]) / rvol).clip(float(P_R["calm_scale_min"]), float(P_R["calm_scale_max"]))
    scale_raw = scale_raw.fillna(1.0)
    w_calm = w_uns_ffill.mul(scale_raw, axis=0)
    assert float(scale_raw.max()) <= 1.0 + 1e-9 and float(scale_raw.min()) >= 0.5 - 1e-9
    print(f"sleeveR calm: annual_set={usable} mean_scale={float(scale_raw.mean()):.4f}", flush=True)

    c = spy_close
    sma_s = c.rolling(int(P_R["stress_sma_slow"])).mean().shift(1)
    r60 = c.pct_change(60).shift(1)
    stress_raw = pd.Series(np.nan, index=Dates)
    valid = sma_s.notna() & r60.notna()
    stress_raw[valid] = ((c.shift(1) < sma_s) | (r60 < P_R["stress_trigger_60d"])).astype(float)[valid]
    stress = stress_raw.ffill().fillna(0.0)
    entries = stress[(stress == 1.0) & (stress.shift(1).fillna(0.0) == 0.0)].index
    print(f"sleeveR trigger (raw H28-exact): occupancy={float(stress.mean()):.4f} entries={len(entries)}", flush=True)

    stress_arr = stress.values
    gated = np.zeros(n)
    admitted, suppressed = [], []
    _in_ep, _ep_ok = False, False
    for i, dt in enumerate(Dates):
        s = stress_arr[i]
        prev = stress_arr[i - 1] if i > 0 else 0.0
        if s >= 0.5 and prev < 0.5:
            g = disp_gate.loc[dt]
            _ep_ok = bool(g) if pd.notna(g) else False
            _in_ep = True
            (admitted if _ep_ok else suppressed).append(dt)
        elif s < 0.5:
            _in_ep, _ep_ok = False, False
        gated[i] = 1.0 if (_in_ep and _ep_ok) else 0.0
    stress_g = pd.Series(gated, index=Dates)
    print(f"sleeveR dispersion filter: raw_entries={len(entries)} admitted={len(admitted)} "
          f"filtered_out={len(suppressed)} gated_occ={float(stress_g.mean()):.4f}", flush=True)

    r60_arr = r60.reindex(Dates).values
    gated_arr = stress_g.values
    is_deep_day = (gated_arr >= 0.5) & (r60_arr < float(P_R["deep_r60"]))
    is_deep_day = np.where(np.isnan(r60_arr), False, is_deep_day)
    is_shallow_day = (gated_arr >= 0.5) & (~is_deep_day)
    print(f"sleeveR conviction split TARGET days: deep={int(is_deep_day.sum())} "
          f"shallow={int(is_shallow_day.sum())} gated={int(gated_arr.sum())}", flush=True)
    assert int(is_deep_day.sum()) + int(is_shallow_day.sum()) == int(gated_arr.sum())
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
    print(f"sleeveR gated episodes={len(_ep_bounds)} deep={deep_eps} shallow={shallow_eps}", flush=True)

    R = pd.DataFrame({s: sleeve_close[s].pct_change() for s in SLEEVE}, index=Dates)
    spy_r = c.pct_change().fillna(0.0)
    month_ends = Dates.to_series().groupby(Dates.to_series().dt.to_period("M")).tail(1)
    look, K = int(P_R["stress_beta_lookback"]), int(P_R["stress_k"])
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
    first_sel = sorted(selections)[0] if selections else None
    admitted_usable = [e for e in admitted if first_sel is not None and e >= first_sel]
    print(f"sleeveR stress baskets={len(selections)} usable_admitted={len(admitted_usable)}", flush=True)
    assert len(admitted_usable) >= 6, "filtered-rotation guard failed (<6 usable)"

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
                for a in ALL:
                    wvals[i, col[a]] = (1.0 / K) if a in cur_basket else 0.0
                n_deep_days += 1
            else:
                for a in ALL:
                    w_s = (SHALLOW_STRESS_W / K) if a in cur_basket else 0.0
                    w_c = SHALLOW_CALM_W * float(calm_v[i, pcol[a]]) if a in pcol else 0.0
                    wvals[i, col[a]] = w_s + w_c
                n_shallow_days += 1
        elif calm_v[i].sum() > 1e-12:
            for a in ALL:
                wvals[i, col[a]] = float(calm_v[i, pcol[a]]) if a in pcol else 0.0
            n_calm_days += 1
        else:
            for a in ALL:
                wvals[i, col[a]] = 1.0 if a == "SPY" else 0.0
            n_warm_spy += 1
    W_h30_pre = pd.DataFrame(wvals, index=Dates, columns=ALL)
    assert bool((~W_h30_pre.isna()).all(axis=None)), "unwritten weight row detected"
    gross_pre_f = W_h30_pre.sum(axis=1)
    assert bool((gross_pre_f > 1e-9).all()), "cash row in H30 pre-scale target"
    print(f"sleeveR occupancy TARGET calm={n_calm_days} deep={n_deep_days} "
          f"shallow={n_shallow_days} warmup_spy={n_warm_spy} n={n}", flush=True)

    r_imp = (W_h30_pre * all_rets.fillna(0.0)).sum(axis=1).fillna(0.0)
    pvol = r_imp.rolling(int(P_R["port_vol_lookback"])).std() * np.sqrt(252)
    with np.errstate(divide="ignore", invalid="ignore"):
        port_scale = (float(P_R["port_vol_target_ann"]) / pvol).clip(
            float(P_R["port_scale_min"]), float(P_R["port_scale_max"]))
    port_scale = port_scale.fillna(1.0)
    assert float(port_scale.max()) <= 1.0 + 1e-9 and float(port_scale.min()) >= 0.5 - 1e-9
    W = W_h30_pre.mul(port_scale, axis=0)
    assert bool((~W.isna()).all(axis=None)), "NaN in scaled weights"
    gross_pre = W.sum(axis=1)
    assert bool((gross_pre > 1e-9).all()), "cash row detected"
    pos = W.shift(1).fillna(0.0)
    port = (pos * all_rets.fillna(0.0)).sum(axis=1).fillna(0.0)
    tmin_pre = float((pos.abs().sum(axis=1) > 1e-9).mean())
    assert tmin_pre >= 0.70, f"tmin sanity failed: {tmin_pre}"
    print(f"sleeveR tmin sanity OK: {tmin_pre:.4f}", flush=True)

    res = _rotation_result(port, spy_close, pos, all_rets.fillna(0.0), FAMILY_R)
    net = res["net"]
    print(f"sleeveR sharpe={res['sharpe']:.4f} dd={res['max_dd']:.4f} oos={res['oos']:.4f} "
          f"excess={res['excess']:+.2f}pp tmin={res['tmin']:.4f} trips={res['trips']} "
          f"dsr_lineage={res['dsr']:.4f} perm={res['perm_p']} boot={res['boot_p']} n={res['n_bars']}", flush=True)
    try:
        dsr_fam = float(deflated_sharpe_ratio(len(net), float(res["sharpe"]) / np.sqrt(252.0), FAM_N_R))
    except Exception:
        dsr_fam = 0.0
    dsr_gate = min(float(res["dsr"]), dsr_fam)
    print(f"sleeveR dsr_fam(N=61)={dsr_fam:.4f} dsr_gate={dsr_gate:.4f}", flush=True)
    out = dict(res)
    out["dsr"] = round(dsr_gate, 4)
    out["net"] = net
    out["spy_close"] = spy_close
    out["diag"] = {"deep_eps": deep_eps, "shallow_eps": shallow_eps,
                   "admitted": len(admitted), "usable_admitted": len(admitted_usable)}
    return out


def build_sleeves():
    resL = build_sleeve_L()
    resR = build_sleeve_R()
    return resL, resR


def do_probe():
    resL, resR = build_sleeves()
    netL, netR = resL["net"], resR["net"]

    # --- step 1: standalone re-verification vs recorded evals ---
    verifyL = {k: {"rerun": resL[k], "recorded": REC_L[k]}
               for k in ("sharpe", "max_dd", "oos", "excess", "tmin", "trips", "perm_p", "boot_p", "n_bars")}
    okL = (abs(resL["sharpe"] - REC_L["sharpe"]) < 0.01 and resL["n_bars"] == REC_L["n_bars"]
           and abs(resL["perm_p"] - REC_L["perm_p"]) < 0.06 and resL["trips"] == REC_L["trips"])
    verifyR = {k: {"rerun": resR[k], "recorded": REC_R[k]}
               for k in ("sharpe", "max_dd", "oos", "excess", "tmin", "trips", "perm_p", "boot_p", "n_bars")}
    okR = (abs(resR["sharpe"] - REC_R["sharpe"]) < 0.01 and resR["n_bars"] == REC_R["n_bars"]
           and abs(resR["perm_p"] - REC_R["perm_p"]) < 0.06 and resR["trips"] == REC_R["trips"])
    print(f"verifyL_match={okL} verifyR_match={okR}", flush=True)

    # --- step 2: inter-sleeve correlation on identical window ---
    idx = netL.index.intersection(netR.index)
    d = netL.reindex(idx).fillna(0.0)
    t = netR.reindex(idx).fillna(0.0)
    rho_all = float(d.corr(t))
    c0, c1 = d.loc["2020-02-20":"2020-04-30"], t.loc["2020-02-20":"2020-04-30"]
    e0, e1 = d.loc["2022-01-01":"2022-12-31"], t.loc["2022-01-01":"2022-12-31"]
    rho_covid = float(c0.corr(c1)) if len(c0) > 10 else float("nan")
    rho_bear = float(e0.corr(e1)) if len(e0) > 10 else float("nan")
    print(f"inter-sleeve rho: n={len(idx)} all={rho_all:.4f} covid={rho_covid:.4f} bear2022={rho_bear:.4f}", flush=True)

    # --- risk-parity weights from trailing-63d vol (frozen on PROCEED) ---
    volL = float(d.rolling(63).std().mean() * np.sqrt(252))
    volR = float(t.rolling(63).std().mean() * np.sqrt(252))
    wL_f = float((1.0 / volL) / (1.0 / volL + 1.0 / volR))
    wR_f = float(1.0 - wL_f)
    print(f"trail63 volL={volL:.4f} volR={volR:.4f} -> wL={wL_f:.4f} wR={wR_f:.4f}", flush=True)

    reasons = []
    if not okL:
        reasons.append("sleeve-L reconstruction mismatch vs cycle184 (unverifiable sleeve)")
    if not okR:
        reasons.append("sleeve-R reconstruction mismatch vs cycle198 (unverifiable sleeve)")
    if rho_all >= CORR_PROCEED_MAX:
        reasons.append(f"inter-sleeve rho {rho_all:.4f} >= {CORR_PROCEED_MAX} (no diversification; ensemble thesis dead for this pair)")
    proceed = not reasons
    reason = "PROCEED" if proceed else ("ABANDON: " + "; ".join(reasons))
    print(f"PROBE decision={reason}", flush=True)

    probe = {
        "sleeve_L": {"params": {"window": W_LTREND, "exec_delay": 1,
                                "warmup_bars": W_LTREND,
                                "signal": "1[close>SMA298.shift1]_warmup298flat_T1_W5"},
                     "verify_vs_recorded": verifyL, "match": okL,
                     "metrics": {k: resL[k] for k in ("sharpe", "cagr", "max_dd", "oos", "excess", "tmin", "dsr", "trips", "perm_p", "boot_p", "n_bars")}},
        "sleeve_R": {"params": dict(P_R, defensive_sleeve=SLEEVE, fam_trials_N=FAM_N_R),
                     "verify_vs_recorded": verifyR, "match": okR,
                     "metrics": {k: resR[k] for k in ("sharpe", "cagr", "max_dd", "oos", "excess", "tmin", "dsr", "trips", "perm_p", "boot_p", "n_bars")},
                     "diag": resR.get("diag")},
        "identical_window_n": len(idx),
        "inter_sleeve_rho_all": round(rho_all, 4),
        "inter_sleeve_rho_covid": round(rho_covid, 4),
        "inter_sleeve_rho_bear2022": round(rho_bear, 4),
        "corr_gate": {"threshold": CORR_PROCEED_MAX, "pass": bool(rho_all < CORR_PROCEED_MAX)},
        "risk_parity": {"volL_trail63": round(volL, 4), "volR_trail63": round(volR, 4),
                        "wL": round(wL_f, 4), "wR": round(wR_f, 4)},
        "decision": "PROCEED" if proceed else "ABANDON",
        "reason": reason,
        "paper_only": True,
    }
    tmp = RES_DIR / "probe_h32.json.tmp"
    with open(tmp, "w") as f:
        json.dump(probe, f, indent=2)
    os.replace(tmp, PROBE_PATH)
    print(f"Wrote {PROBE_PATH} decision={probe['decision']}", flush=True)


def do_full():
    if not PROBE_PATH.exists():
        print("FAIL-CLOSED: no probe file; run probe mode first", flush=True)
        sys.exit(1)
    probe = json.loads(PROBE_PATH.read_text(encoding="utf-8"))
    if probe.get("decision") != "PROCEED":
        print(f"FAIL-CLOSED: probe decision={probe.get('decision')} ({probe.get('reason')}); blend backtest refused", flush=True)
        sys.exit(1)
    wL_f, wR_f = float(probe["risk_parity"]["wL"]), float(probe["risk_parity"]["wR"])

    resL, resR = build_sleeves()
    netL, netR = resL["net"], resR["net"]
    spy_close = resR["spy_close"]
    idx = netL.index.intersection(netR.index)
    d = netL.reindex(idx).fillna(0.0)
    t = netR.reindex(idx).fillna(0.0)

    blend = (wL_f * d + wR_f * t).fillna(0.0)
    # tmin: sleeve R always-invested (tmin 0.9995) so blend gross>0 wherever R trades;
    # sleeve L invested fraction from its signal: use executed-gross proxy = wL*1[L invested] + wR*1
    # (both sleeves always hold something: L holds SPY-or-flat? L flat = 0 when signal 0).
    # Conservative tmin: fraction of bars where EITHER sleeve has non-flat exposure.
    # L exposure proxy: |netL| carries no position info; use signal rebuild is overkill —
    # use blend-net nonzero proxy is invalid (returns ~always nonzero). Instead: tmin from
    # sleeve detail: R tmin 0.9995 => blend invested >= R invested. Fail-closed LOWER bound:
    tmin = float(resR["tmin"])
    print(f"blend sanity: tmin (fail-closed lower bound = sleeveR tmin)={tmin:.4f}", flush=True)
    assert tmin >= 0.70, f"blend tmin sanity failed: {tmin}"
    assert bool(np.isfinite(blend.values).all()), "NaN in blend net"

    spy_r = spy_close.pct_change().fillna(0.0).reindex(idx).fillna(0.0)
    eq = (1 + blend).cumprod()
    sharpe = float(safe_sharpe(blend))
    n = len(blend)
    oos = float(safe_sharpe(blend.iloc[int(n * 0.7):])) if n - int(n * 0.7) > 20 else 0.0
    excess = float((1 + blend).prod() - (1 + spy_r).prod()) * 100
    dd = max_dd(eq)
    trips = int(resL["trips"]) + int(resR["trips"])  # H15/H22 precedent, disclosed
    try:
        n_dsr = _dsr_n_trials(FAMILY_BLEND)
        dsr = min(dsr_at_n(sharpe, n, n_dsr), dsr_at_n(sharpe, n, 383))  # fail-closed (H22 precedent)
    except Exception:
        n_dsr, dsr = -1, 0.0
    # Blend perm null: independently circular-shift each sleeve's net
    # contribution schedule (breaks market timing AND co-alignment).
    # K=200, seed 7. DISCLOSED (H15/H22 precedent).
    try:
        rng = np.random.default_rng(RNG_SEED)
        wins = 0
        dv = np.asarray(d.values, dtype=float)
        tv = np.asarray(t.values, dtype=float)
        for _ in range(K_PERM):
            s1 = int(rng.integers(1, n))
            s2 = int(rng.integers(1, n))
            tn = pd.Series(wL_f * np.roll(dv, s1) + wR_f * np.roll(tv, s2), index=idx)
            if float(safe_sharpe(tn)) >= sharpe:
                wins += 1
        perm_p = wins / K_PERM
    except Exception:
        perm_p = 1.0
    try:
        boot_p = stationary_bootstrap_p(np.asarray(blend.values, dtype=float))
    except Exception:
        boot_p = 1.0
    print(f"H32 sharpe={sharpe:.4f} dd={dd:.4f} oos={oos:.4f} excess={excess:+.2f}pp "
          f"tmin={tmin:.4f} trips={trips} dsr_gate={dsr:.4f} (Nlin={n_dsr}) perm={perm_p} boot={boot_p} n={n}", flush=True)

    mdet = {"sharpe": sharpe, "max_dd": dd, "oos": oos, "excess": excess,
            "dsr": float(dsr), "trips": trips, "tmin": tmin,
            "perm_p": perm_p, "boot_p": boot_p}
    det = check_track_detailed(mdet)
    t5 = det.get("high_exposure_momentum", {})
    print("T5:", t5.get("passed"), t5.get("terms"), flush=True)

    wf = wf_3fold(blend)
    cpcv = cpcv_proxy(blend)
    wf_mean = round(float(np.mean(wf)), 4)
    print("WF folds OOS:", wf, "mean:", wf_mean, flush=True)
    print("CPCV paths:", cpcv, "mean:", round(float(np.mean(cpcv)), 4),
          "min:", min(cpcv), "frac>0:", round(float(np.mean([x > 0 for x in cpcv])), 4), flush=True)

    L1 = sharpe >= 0.50 and dd <= 0.35 and excess > 0
    T5_pass = bool(t5.get("passed")) and perm_p <= 0.05 and boot_p <= 0.05
    wf_ok = wf_mean >= 0.50
    verdict, tracks = ("PROMOTE", ["high_exposure_momentum"]) if (T5_pass and wf_ok) else ("HONEST_ABANDON", [])

    rho = probe["inter_sleeve_rho_all"]
    eval_data = {
        "id": "ensemble_h32",
        "family": "ensemble",
        "params": {"sleeve_L": "H16_frozen_spy_ltrend_w298_T1_W5",
                   "sleeve_R": "H30_frozen_conviction_rotation_deep-0.15_disp-gated",
                   "weight_L": wL_f, "weight_R": wR_f, "blend_level": "returns"},
        "metrics": {"sharpe": sharpe, "cagr": cagr(eq), "max_dd": dd,
                    "oos_sharpe": oos, "excess": round(excess, 2), "tmin": round(tmin, 4),
                    "dsr": float(dsr), "dsr_lineage": float(dsr), "dsr_N": n_dsr,
                    "trips": trips, "perm_p": perm_p, "boot_p": boot_p, "n_bars": n,
                    "sleeve_L": probe["sleeve_L"]["metrics"],
                    "sleeve_R": probe["sleeve_R"]["metrics"],
                    "inter_sleeve_rho_all": rho,
                    "inter_sleeve_rho_covid": probe["inter_sleeve_rho_covid"],
                    "inter_sleeve_rho_bear2022": probe["inter_sleeve_rho_bear2022"]},
        "tracks_cleared": tracks,
        "tracks": {"high_exposure_momentum": t5},
        "overlays": {"wf_3fold_oos": wf, "wf_mean_oos": wf_mean, "wf_ok": wf_ok,
                     "cpcv_proxy_paths": cpcv, "cpcv_mean": round(float(np.mean(cpcv)), 4),
                     "cpcv_min": min(cpcv),
                     "cpcv_frac_pos": round(float(np.mean([x > 0 for x in cpcv])), 4),
                     "cpcv_disclosure": "returns-level proxy, 4 blocks/6 paths, no embargo/purge",
                     "perm_disclosure": "independent circular shifts per sleeve schedule, K=200 seed 7",
                     "trips_disclosure": "trips = sleeveL(10) + sleeveR(12), H15/H22 precedent",
                     "tmin_disclosure": "fail-closed lower bound = sleeveR tmin (always-invested sleeve dominates blend exposure)"},
        "L1_pass": L1,
        "L2_Track5_pass": bool(t5.get("passed")),
        "prereg_ref": "docs/data/cycle200_prereg_ensemble.md",
        "verdict": verdict,
        "paper_only": True,
    }
    tmp = RES_DIR / "eval_ensemble_h32.json.tmp"
    with open(tmp, "w") as f:
        json.dump(eval_data, f, indent=2)
    os.replace(tmp, EVAL_PATH)
    print(f"Wrote {EVAL_PATH} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}", flush=True)

    if verdict == "PROMOTE":
        reg = json.loads((ROOT / "strategies/registry.json").read_text(encoding="utf-8"))
        entry = {"id": "ensemble_h32", "family": "ensemble", "status": "paper",
                 "spec": "hunts/ensemble/20260912-h32-blend/candidates/ensemble_h32.yaml",
                 "metrics": eval_data["metrics"], "tracks_cleared": tracks}
        fix = dict(reg) if isinstance(reg, dict) else {"strategies": reg}
        fix.setdefault("strategies", []).append(entry)
        ftmp = RES_DIR / "registry_fixture_ensemble_h32.json.tmp"
        ffinal = RES_DIR / "registry_fixture_ensemble_h32.json"
        with open(ftmp, "w") as f:
            json.dump(fix, f, indent=2)
        os.replace(ftmp, ffinal)
        print(f"Fixture registry copy written (real registry untouched): {ffinal}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["probe", "full"])
    args = ap.parse_args()
    if args.mode == "probe":
        do_probe()
    else:
        do_full()
