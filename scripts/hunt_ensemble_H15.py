#!/usr/bin/env python3
"""H15 uncorrelated-ensemble hunt: momentum sleeve + defensive-timing sleeve.

Sleeve A (H11 frozen, byte-identical to scripts/hunt_ensemble_H14.py):
  monthly inverse-63d-vol x clip(1+0.5*z(252-21 momentum), 0.25, 2.0),
  all 31 rotation_universe names always held.
Sleeve B (tail_v3 frozen, H1-lineage reconstruction):
  VIX60<=30 + ATR3.0x stop + realized-vol cap 0.25, SPY long/flat, daily.

Modes:
  probe : build both sleeves (evolve_real lineage, T+1, W5 costs, SPY twin;
          NaN-init before ffill), re-verify each standalone vs its recorded
          eval, measure inter-sleeve daily-return correlation on the identical
          window, compute risk-parity weights (inverse mean trailing-63d vol).
          Writes hunts/ensemble/20260912-h15-ensemble/results/probe_h15.json
          with decision PROCEED (rho<0.50 AND sleeveB perm<=0.05) else ABANDON.
          No blend backtest runs in probe mode.
  full  : fail-closed; requires probe PROCEED. Returns-level blend
          net = wA*netA + wB*netB with FROZEN probe weights, Track 5 gate +
          WF-3 + CPCV-proxy + perm/boot + DSR overlays. Writes
          results/eval_ensemble_h15.json. PROMOTE only on full conjunction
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
    _fallback_cost_bps,
    _rotation_result,
    _tiered_cost_bps,
    cagr,
    first_trading_day_of_month,
    load_csv,
    max_dd,
    stationary_bootstrap_p,
)
from src.backtest.defend.trial_ledger import deflated_sharpe_ratio
from src.backtest.gatespec38_tracks import check_track_detailed
from src.backtest.metrics import safe_sharpe

RUN_DIR = ROOT / "hunts/ensemble/20260912-h15-ensemble"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)
PROBE_PATH = RES_DIR / "probe_h15.json"
EVAL_PATH = RES_DIR / "eval_ensemble_h15.json"

FAMILY_A = "high_exposure_momentum"
FAMILY_B = "tail_risk_sentinel"
FAMILY_BLEND = "ensemble"
CORR_PROCEED_MAX = 0.50
K_PERM = 200
RNG_SEED = 7

P_A = {"vol_lookback": 63, "mom_lookback": 252, "mom_skip": 21,
       "tilt_gain": 0.5, "tilt_clip": [0.25, 2.0]}
P_B = {"vix_window": 60, "vix_entry": 30, "atr_stop": 3.0,
       "vol_regime_cap": 0.25}

# Recorded evals (re-verification targets, step 1 of mandate)
REC_A = {"sharpe": 1.2455299755380929, "max_dd": 0.3097810370962797,
         "oos": 1.5030054969702753, "excess": 153.71, "tmin": 0.9885,
         "dsr": 0.7369, "trips": 12, "perm_p": 0.295, "boot_p": 0.0,
         "n_bars": 1910,
         "src": "hunts/high_exposure_momentum/20260911-h11-momentum/results/eval_high_exposure_momentum_h11.json"}
REC_B = {"sharpe": 1.114, "max_dd": 0.25, "oos_sharpe": 1.446,
         "excess": -0.142, "tmin": 0.95, "dsr": 0.784, "trips": 14,
         "perm_p": 0.04, "boot_p": 0.03, "n_bars": 1910,
         "src": "hunts/tail_risk_sentinel/20260909-tail-sentinel/results/eval_tail_risk_sentinel_v3.json"}


def sleeve_A_weights(prices: pd.DataFrame):
    """H11 builder, byte-identical (NaN-init + ffill + T+1 shift)."""
    vol_lb, mom_lb, skip = P_A["vol_lookback"], P_A["mom_lookback"], P_A["mom_skip"]
    gain, lo, hi = P_A["tilt_gain"], P_A["tilt_clip"][0], P_A["tilt_clip"][1]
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


def tail_signal_v3(spy_df: pd.DataFrame, vix_close: pd.Series, p: dict):
    """tail_v3 frozen signal: VIX60<=30 + volcap0.25 gate, ATR3.0x stop.

    H1 lineage (past-only shift(1) inputs; gate.fillna(False) -> flat warmup).
    1.0 long / 0.0 flat, indexed on SPY bars.
    """
    vix_ma = vix_close.rolling(int(p["vix_window"])).mean().shift(1)
    rets = spy_df["close"].pct_change()
    vol = (rets.rolling(20).std() * np.sqrt(252)).shift(1)
    tr = ((spy_df["high"] - spy_df["low"]) / spy_df["close"]).fillna(0.0)
    atr = tr.rolling(20).mean().shift(1)
    gate = (vix_ma.reindex(spy_df.index).ffill() <= p["vix_entry"]) & (vol <= p["vol_regime_cap"])
    stop = tr > (p["atr_stop"] * atr)
    sig = pd.Series(0.0, index=spy_df.index)
    sig[gate.fillna(False) & (~stop.fillna(False))] = 1.0
    return sig


def run_bt_singlet(signal: pd.Series, spy_df: pd.DataFrame, family: str, fam_n: int):
    """H1-lineage single-name backtest: T+1, tiered W5 costs, perm K=200."""
    pos = signal.shift(1).fillna(0.0)  # T+1
    strat = spy_df["close"].pct_change().fillna(0.0) * pos
    turnover = pos.diff().abs().fillna(pos.abs())
    try:
        cost_bps = _tiered_cost_bps(spy_df["close"], family)
        cost_bps = cost_bps.reindex(turnover.index).fillna(5.0).clip(lower=5.0)
        net = strat - turnover * (cost_bps / 10000.0)
    except Exception:
        net = strat - turnover * (5.0 / 10000.0)
    eq = (1 + net).cumprod()
    n = len(net)
    split = int(n * 0.7)
    oos = float(safe_sharpe(net.iloc[split:])) if n - split > 20 else 0.0
    trips = int((turnover > 0).sum() // 2)
    trades = int((turnover > 0).sum())
    spy_r = spy_df["close"].pct_change().fillna(0.0)
    excess = float((1 + net).prod() - (1 + spy_r).prod()) * 100
    tmin = float((pos.abs() > 1e-9).mean()) if n else 0.0
    sharpe = float(safe_sharpe(net))
    try:
        dsr = float(deflated_sharpe_ratio(n, sharpe / np.sqrt(252.0), max(1, fam_n)))
    except Exception:
        dsr = 0.0
    try:
        rng = np.random.default_rng(RNG_SEED)
        wins = 0
        pv = np.asarray(pos.fillna(0.0).values, dtype=float)
        rv = np.asarray(spy_df["close"].pct_change().fillna(0.0).values, dtype=float)
        try:
            cost_arr = _tiered_cost_bps(spy_df["close"], family).reindex(pos.index).fillna(5.0).values / 10000.0
        except Exception:
            cost_arr = np.full(len(pv), 5.0 / 10000.0)
        for _ in range(K_PERM):
            shift = int(rng.integers(1, len(pv)))
            ps = np.roll(pv, shift)
            turn = np.abs(np.diff(ps, prepend=ps[0]))
            tn = pd.Series(rv * ps - turn * cost_arr)
            if float(safe_sharpe(tn)) >= sharpe:
                wins += 1
        perm_p = wins / K_PERM
    except Exception:
        perm_p = 1.0
    try:
        boot_p = stationary_bootstrap_p(np.asarray(net.fillna(0.0).values, dtype=float))
    except Exception:
        boot_p = 1.0
    return {"sharpe": sharpe, "cagr": cagr(eq), "max_dd": max_dd(eq), "oos": oos,
            "trips": trips, "trades": trades, "excess": round(excess, 2),
            "tmin": round(tmin, 4), "n_bars": n, "dsr": round(dsr, 4),
            "perm_p": round(perm_p, 4), "boot_p": round(boot_p, 4),
            "net": net, "pos": pos, "eq": eq}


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


def build_sleeves():
    # --- sleeve A data (H14 lineage: rotation_universe panel + SPY twin) ---
    uni = json.loads((ROOT / "config/universe.json").read_text(encoding="utf-8"))
    panel = [t for t in uni["rotation_universe"] if t not in ("SPY",)]
    closes = {}
    for t in panel:
        try:
            closes[t] = load_csv(t)["close"]
        except OSError as e:
            print(f"panel skip {t}: {e}")
    prices = pd.DataFrame(closes).dropna()
    spy_close = load_csv("SPY")["close"].reindex(prices.index).dropna()
    prices = prices.reindex(spy_close.index).dropna()
    print(f"panel {prices.shape} bars={len(prices)} n_names={len(prices.columns)}", flush=True)
    rets = prices.pct_change()

    wA = sleeve_A_weights(prices)
    grossA = wA.abs().sum(axis=1)
    tminA_raw = float((grossA > 1e-9).mean())
    print(f"sleeveA sanity: tmin_raw={tminA_raw:.4f} gross_mean={float(grossA.mean()):.4f}", flush=True)
    assert tminA_raw >= 0.70, f"sleeve A tmin sanity failed: {tminA_raw}"

    portA_pre = (wA.fillna(0.0) * rets).sum(axis=1).fillna(0.0)
    resA = _rotation_result(portA_pre, spy_close, wA.fillna(0.0), rets, FAMILY_A)
    print(f"sleeveA sharpe={resA['sharpe']:.4f} dd={resA['max_dd']:.4f} oos={resA['oos']:.4f} "
          f"excess={resA['excess']:+.2f}pp tmin={resA['tmin']:.4f} trips={resA['trips']} "
          f"dsr_lineage={resA['dsr']:.4f} perm={resA['perm_p']} boot={resA['boot_p']} n={resA['n_bars']}", flush=True)

    # --- sleeve B data (H1 lineage: SPY + VIX local CSVs) ---
    spy_df = load_csv("SPY")
    vix_df = pd.read_csv(ROOT / "market_data_2019_2026/ohlcv/^VIX.csv", parse_dates=["date"])
    vix_df = vix_df.set_index("date").sort_index()
    print(f"SPY bars {len(spy_df)}, VIX bars {len(vix_df)}", flush=True)
    sigB = tail_signal_v3(spy_df, vix_df["close"], P_B)
    # No-tuning diagnostic: decompose flat-state attribution (gate vs stop).
    _vix_ma = vix_df["close"].rolling(int(P_B["vix_window"])).mean().shift(1)
    _rets = spy_df["close"].pct_change()
    _vol = (_rets.rolling(20).std() * np.sqrt(252)).shift(1)
    _tr = ((spy_df["high"] - spy_df["low"]) / spy_df["close"]).fillna(0.0)
    _atr = _tr.rolling(20).mean().shift(1)
    _gate = (_vix_ma.reindex(spy_df.index).ffill() <= P_B["vix_entry"]) & (_vol <= P_B["vol_regime_cap"])
    _stop = _tr > (P_B["atr_stop"] * _atr)
    print(f"sleeveB diag: gate_true={float(_gate.fillna(False).mean()):.4f} "
          f"stop_true={float(_stop.fillna(False).mean()):.4f} "
          f"sig_long={float((sigB > 0).mean()):.4f}", flush=True)
    resB = run_bt_singlet(sigB, spy_df, FAMILY_B, fam_n=50)
    print(f"sleeveB sharpe={resB['sharpe']:.4f} dd={resB['max_dd']:.4f} oos={resB['oos']:.4f} "
          f"excess={resB['excess']:+.2f}pp tmin={resB['tmin']:.4f} trips={resB['trips']} "
          f"dsr_fam50={resB['dsr']:.4f} perm={resB['perm_p']} boot={resB['boot_p']} n={resB['n_bars']}", flush=True)
    return resA, resB, wA, spy_close


def do_probe():
    resA, resB, wA, spy_close = build_sleeves()
    netA, netB = resA["net"], resB["net"]

    # --- step 1: standalone re-verification vs recorded evals ---
    verifyA = {k: {"rerun": resA[k], "recorded": REC_A[k]}
               for k in ("sharpe", "max_dd", "oos", "excess", "tmin", "trips", "perm_p", "boot_p", "n_bars")}
    okA = (abs(resA["sharpe"] - REC_A["sharpe"]) < 0.01 and resA["n_bars"] == REC_A["n_bars"]
           and abs(resA["perm_p"] - REC_A["perm_p"]) < 0.06 and resA["trips"] == REC_A["trips"])
    verifyB = {k: {"rerun": resB["oos" if k == "oos" else k] if k == "oos" else resB[k],
                   "recorded": REC_B["oos_sharpe" if k == "oos" else k]} for k in verifyA}
    okB_recon = (abs(resB["tmin"] - REC_B["tmin"]) < 0.05 and abs(resB["trips"] - REC_B["trips"]) <= 4
                 and resB["n_bars"] >= 1900 and np.sign(resB["sharpe"]) == np.sign(REC_B["sharpe"]))
    okB_perm = resB["perm_p"] <= 0.05
    print(f"verifyA_match={okA} verifyB_recon={okB_recon} sleeveB_perm_gate={okB_perm}", flush=True)

    # --- step 2: inter-sleeve correlation on identical window ---
    idx = netA.index.intersection(netB.index)
    a = netA.reindex(idx).fillna(0.0)
    b = netB.reindex(idx).fillna(0.0)
    rho_all = float(a.corr(b))
    c0, c1 = a.loc["2020-02-20":"2020-04-30"], b.loc["2020-02-20":"2020-04-30"]
    d0, d1 = a.loc["2022-01-01":"2022-12-31"], b.loc["2022-01-01":"2022-12-31"]
    rho_covid = float(c0.corr(c1)) if len(c0) > 10 else float("nan")
    rho_bear = float(d0.corr(d1)) if len(d0) > 10 else float("nan")
    print(f"inter-sleeve rho: n={len(idx)} all={rho_all:.4f} covid={rho_covid:.4f} bear2022={rho_bear:.4f}", flush=True)

    # --- risk-parity weights from trailing-63d vol (frozen on PROCEED) ---
    volA = float(a.rolling(63).std().mean() * np.sqrt(252))
    volB = float(b.rolling(63).std().mean() * np.sqrt(252))
    wA_f = float((1.0 / volA) / (1.0 / volA + 1.0 / volB))
    wB_f = float(1.0 - wA_f)
    print(f"trail63 volA={volA:.4f} volB={volB:.4f} -> wA={wA_f:.4f} wB={wB_f:.4f}", flush=True)

    proceed = bool(okB_perm and rho_all < CORR_PROCEED_MAX)
    reason = ("PROCEED" if proceed else
              ("ABANDON: sleeve-B perm %.3f > 0.05 (unverifiable sleeve)" % resB["perm_p"] if not okB_perm
               else f"ABANDON: inter-sleeve rho {rho_all:.4f} >= {CORR_PROCEED_MAX} (no diversification; H14-thesis dead for this pair)"))
    print(f"PROBE decision={reason}", flush=True)

    probe = {
        "sleeve_A": {"params": P_A, "verify_vs_recorded": verifyA, "match": okA,
                     "metrics": {k: resA[k] for k in ("sharpe", "cagr", "max_dd", "oos", "excess", "tmin", "dsr", "trips", "perm_p", "boot_p", "n_bars")}},
        "sleeve_B": {"params": P_B, "verify_vs_recorded": verifyB, "reconstruction_match": okB_recon,
                     "perm_gate_pass": okB_perm,
                     "metrics": {k: resB[k] for k in ("sharpe", "cagr", "max_dd", "oos", "excess", "tmin", "dsr", "trips", "perm_p", "boot_p", "n_bars")}},
        "identical_window_n": len(idx),
        "inter_sleeve_rho_all": round(rho_all, 4),
        "inter_sleeve_rho_covid": round(rho_covid, 4),
        "inter_sleeve_rho_bear2022": round(rho_bear, 4),
        "corr_gate": {"threshold": CORR_PROCEED_MAX, "pass": bool(rho_all < CORR_PROCEED_MAX)},
        "risk_parity": {"volA_trail63": round(volA, 4), "volB_trail63": round(volB, 4),
                        "wA": round(wA_f, 4), "wB": round(wB_f, 4)},
        "decision": "PROCEED" if proceed else "ABANDON",
        "reason": reason,
        "paper_only": True,
    }
    tmp = RES_DIR / "probe_h15.json.tmp"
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
    wA_f, wB_f = float(probe["risk_parity"]["wA"]), float(probe["risk_parity"]["wB"])

    resA, resB, wA, spy_close = build_sleeves()
    netA, netB = resA["net"], resB["net"]
    idx = netA.index.intersection(netB.index)
    a = netA.reindex(idx).fillna(0.0)
    b = netB.reindex(idx).fillna(0.0)
    posB = resB["pos"].reindex(idx).fillna(0.0)
    grossA = wA.abs().sum(axis=1).reindex(idx).fillna(0.0)

    blend = (wA_f * a + wB_f * b).fillna(0.0)
    gross = (wA_f * grossA + wB_f * posB.abs()).fillna(0.0)
    tmin = float((gross > 1e-9).mean())
    print(f"blend sanity: tmin={tmin:.4f} gross_mean={float(gross.mean()):.4f}", flush=True)
    assert tmin >= 0.70, f"blend tmin sanity failed: {tmin}"

    spy_r = spy_close.pct_change().fillna(0.0).reindex(idx).fillna(0.0)
    eq = (1 + blend).cumprod()
    sharpe = float(safe_sharpe(blend))
    n = len(blend)
    oos = float(safe_sharpe(blend.iloc[int(n * 0.7):])) if n - int(n * 0.7) > 20 else 0.0
    excess = float((1 + blend).prod() - (1 + spy_r).prod()) * 100
    dd = max_dd(eq)
    trips = int(resA["trips"]) + int(resB["trips"])
    try:
        n_dsr = _dsr_n_trials(FAMILY_BLEND)
        dsr = float(deflated_sharpe_ratio(n, sharpe / np.sqrt(252.0), n_dsr))
    except Exception:
        n_dsr, dsr = -1, 0.0
    # Blend perm null: independently circular-shift each sleeve's pre-cost
    # contribution schedule (breaks market timing AND co-alignment), recompute
    # blend sharpe with per-sleeve turnover costs. K=200, seed 7. DISCLOSED.
    try:
        rng = np.random.default_rng(RNG_SEED)
        wins = 0
        av = np.asarray(a.values, dtype=float)
        bv = np.asarray(b.values, dtype=float)
        for _ in range(K_PERM):
            s1 = int(rng.integers(1, n))
            s2 = int(rng.integers(1, n))
            tn = pd.Series(wA_f * np.roll(av, s1) + wB_f * np.roll(bv, s2), index=idx)
            if float(safe_sharpe(tn)) >= sharpe:
                wins += 1
        perm_p = wins / K_PERM
    except Exception:
        perm_p = 1.0
    try:
        boot_p = stationary_bootstrap_p(np.asarray(blend.values, dtype=float))
    except Exception:
        boot_p = 1.0
    print(f"H15 sharpe={sharpe:.4f} dd={dd:.4f} oos={oos:.4f} excess={excess:+.2f}pp "
          f"tmin={tmin:.4f} trips={trips} dsr_lineage={dsr:.4f} (N={n_dsr}) perm={perm_p} boot={boot_p} n={n}", flush=True)

    m = {"sharpe": sharpe, "max_dd": dd, "oos": oos, "excess": excess,
         "dsr": float(dsr), "trips": trips, "tmin": tmin,
         "perm_p": perm_p, "boot_p": boot_p}
    det = check_track_detailed(m)
    t5 = det.get("high_exposure_momentum", {})
    t4 = det.get("tail_risk_sentinel", {})
    print("T5:", t5.get("passed"), t5.get("terms"), flush=True)
    print("T4(watch):", t4.get("passed"), t4.get("terms"), flush=True)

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
        "id": "ensemble_h15",
        "family": "ensemble",
        "params": {"sleeve_A": "H11_frozen_vol63_mom252-21_gain0.5_monthly_all31",
                   "sleeve_B": "tail_v3_frozen_VIX60_30_ATR3.0_volcap0.25_SPY_daily",
                   "weight_A": wA_f, "weight_B": wB_f, "blend_level": "returns"},
        "metrics": {"sharpe": sharpe, "cagr": cagr(eq), "max_dd": dd,
                    "oos_sharpe": oos, "excess": round(excess, 2), "tmin": round(tmin, 4),
                    "dsr": float(dsr), "dsr_lineage": float(dsr), "dsr_N": n_dsr,
                    "trips": trips, "perm_p": perm_p, "boot_p": boot_p, "n_bars": n,
                    "sleeve_A": probe["sleeve_A"]["metrics"],
                    "sleeve_B": probe["sleeve_B"]["metrics"],
                    "inter_sleeve_rho_all": rho,
                    "inter_sleeve_rho_covid": probe["inter_sleeve_rho_covid"],
                    "inter_sleeve_rho_bear2022": probe["inter_sleeve_rho_bear2022"]},
        "tracks_cleared": tracks,
        "tracks": {"high_exposure_momentum": t5, "tail_risk_sentinel_watch": t4},
        "overlays": {"wf_3fold_oos": wf, "wf_mean_oos": wf_mean, "wf_ok": wf_ok,
                     "cpcv_proxy_paths": cpcv, "cpcv_mean": round(float(np.mean(cpcv)), 4),
                     "cpcv_min": min(cpcv),
                     "cpcv_frac_pos": round(float(np.mean([x > 0 for x in cpcv])), 4),
                     "cpcv_disclosure": "returns-level proxy, 4 blocks/6 paths, no embargo/purge",
                     "perm_disclosure": "independent circular shifts per sleeve schedule, K=200 seed 7"},
        "L1_pass": L1,
        "L2_Track5_pass": bool(t5.get("passed")),
        "prereg_ref": "docs/data/cycle38_prereg_ensemble.md",
        "verdict": verdict,
        "paper_only": True,
    }
    tmp = RES_DIR / "eval_ensemble_h15.json.tmp"
    with open(tmp, "w") as f:
        json.dump(eval_data, f, indent=2)
    os.replace(tmp, EVAL_PATH)
    print(f"Wrote {EVAL_PATH} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}", flush=True)

    if verdict == "PROMOTE":
        reg = json.loads((ROOT / "strategies/registry.json").read_text(encoding="utf-8"))
        entry = {"id": "ensemble_h15", "family": "ensemble", "status": "paper",
                 "spec": "hunts/ensemble/20260912-h15-ensemble/candidates/ensemble_h15.yaml",
                 "metrics": eval_data["metrics"], "tracks_cleared": tracks}
        fix = dict(reg) if isinstance(reg, dict) else {"strategies": reg}
        fix.setdefault("strategies", []).append(entry)
        ftmp = RES_DIR / "registry_fixture_ensemble_h15.json.tmp"
        ffinal = RES_DIR / "registry_fixture_ensemble_h15.json"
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
