#!/usr/bin/env python3
"""H22 drift-tilt blend hunt: H20 slow-drift sleeve + H11 inv-vol-tilt sleeve.

Sleeve D (H20 frozen, byte-identical to scripts/hunt_drift_H20.py):
  recomputed z>=+2.5 positive-only on lineage master-aligned closes,
  LONG only, N=21 hold, K=20 equal slots earliest-entry-first cap
  (ties: event_date, symbol; overflow SPY-filled), T+1, SPY-fill
  always-invested, per-leg W5 tiered costs (BTC tier for BTC/ETH legs).
Sleeve T (H11 frozen, byte-identical to scripts/hunt_momentum_H11.py):
  monthly inverse-63d-vol x clip(1+0.5*z(252-21 momentum), 0.25, 2.0),
  all 31 rotation_universe names always held.

Modes:
  probe : build both sleeves (evolve_real lineage, T+1, W5 costs, SPY twin;
          NaN-init before ffill), re-verify each standalone vs its recorded
          eval, measure inter-sleeve daily-return correlation on the identical
          window, compute risk-parity weights (inverse mean trailing-63d vol).
          Writes hunts/ensemble/20260912-h22-blend/results/probe_h22.json
          with decision PROCEED (both sleeves match recorded AND rho<0.50)
          else ABANDON. No blend backtest runs in probe mode.
  full  : fail-closed; requires probe PROCEED. Returns-level blend
          net = wD*netD + wT*netT with FROZEN probe weights, Track 5 gate +
          WF-3 + CPCV-proxy + perm/boot + DSR overlays. Writes
          results/eval_ensemble_h22.json. PROMOTE only on full conjunction
          (fixture registry copy only; real registry untouched).

Paper only. Registry untouched (BARE preregister.py record path owns loop writes).
"""
import argparse
import csv as _csv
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

RUN_DIR = ROOT / "hunts/ensemble/20260912-h22-blend"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)
PROBE_PATH = RES_DIR / "probe_h22.json"
EVAL_PATH = RES_DIR / "eval_ensemble_h22.json"

FAMILY_D = "event_drift"
FAMILY_T = "high_exposure_momentum"
FAMILY_BLEND = "ensemble"
CORR_PROCEED_MAX = 0.50
K_PERM = 200
RNG_SEED = 7

# ---- frozen sleeve params (brief.yaml) ----
N_HOLD = 21
K_SLOTS = 20
Z_MIN = 2.5
FAM_BTC = "btc_vol"  # tier SELECTOR ONLY for BTC/ETH drift legs
P_T = {"vol_lookback": 63, "mom_lookback": 252, "mom_skip": 21,
       "tilt_gain": 0.5, "tilt_clip": [0.25, 2.0]}

# Recorded evals (re-verification targets, step 1 of mandate)
REC_D = {"sharpe": 1.1431760829775863, "max_dd": 0.3247079538387845,
         "oos": 1.421414101333936, "excess": 156.38, "tmin": 1.0,
         "dsr": 0.5678, "trips": 448, "perm_p": 0.025, "boot_p": 0.0,
         "n_bars": 1910,
         "src": "hunts/event_drift/20260912-h20-drift/results/eval_event_drift_h20.json"}
REC_T = {"sharpe": 1.2455299755380929, "max_dd": 0.3097810370962797,
         "oos": 1.5030054969702753, "excess": 153.71, "tmin": 0.9885,
         "dsr": 0.7369, "trips": 12, "perm_p": 0.295, "boot_p": 0.0,
         "n_bars": 1910,
         "src": "hunts/high_exposure_momentum/20260911-h11-momentum/results/eval_high_exposure_momentum_h11.json"}


# ================= sleeve T (H11, byte-identical) =================
def sleeve_T_weights(prices: pd.DataFrame):
    vol_lb, mom_lb, skip = P_T["vol_lookback"], P_T["mom_lookback"], P_T["mom_skip"]
    gain, lo, hi = P_T["tilt_gain"], P_T["tilt_clip"][0], P_T["tilt_clip"][1]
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


# ================= sleeve D (H20, byte-identical) =================
_price_cache = {}


def price_of(name):
    if name not in _price_cache:
        try:
            _price_cache[name] = load_csv(name)["close"]
        except OSError as e:
            print(f"  universe-guard skip {name}: {e}")
            _price_cache[name] = None
    return _price_cache[name]


def build_episodes(master, master_pos, m):
    with open(ROOT / "market_data_2019_2026/ohlcv/instruments.csv",
              newline="", encoding="utf-8") as f:
        panel = sorted(r["symbol"].strip() for r in _csv.DictReader(f))
    bridge = {"panel": len(panel), "universe_guard": 0,
              "raw_z25_pos": 0, "date_missing": 0, "tail_cutoff": 0,
              "episodes": 0}
    episodes = []
    for sym in panel:
        px = price_of(sym)
        if px is None:
            bridge["universe_guard"] += 1
            continue
        a = px.reindex(master, method="ffill")
        r = a.pct_change()
        sig = r.rolling(20, min_periods=20).std(ddof=1)
        z = r / sig
        cands = z[z >= Z_MIN].dropna()
        bridge["raw_z25_pos"] += len(cands)
        for d in cands.index:
            if d not in master_pos:
                bridge["date_missing"] += 1
                continue
            i = master_pos[d]
            entry = i + 1  # T+1
            if m - entry < N_HOLD:
                bridge["tail_cutoff"] += 1
                continue
            episodes.append({"symbol": sym, "event_date": str(d.date()),
                             "entry": entry, "exit_excl": entry + N_HOLD})
    episodes.sort(key=lambda e: (e["entry"], e["event_date"], e["symbol"]))
    bridge["episodes"] = len(episodes)
    return episodes, bridge


def run_drift_portfolio(episodes, master, spy_close, m, shift_bars=0):
    names = sorted({ep["symbol"] for ep in episodes} | {"SPY"})

    def mret(n):
        if n == "SPY":
            return spy_close.pct_change().fillna(0.0)
        return price_of(n).reindex(master, method="ffill").pct_change().fillna(0.0)

    rets = {n: mret(n) for n in names}
    _snan = np.full((m, len(names)), np.nan)
    _snan[:] = 0.0
    sacc = np.array(_snan, dtype=float, copy=True)
    if shift_bars:
        eps = [dict(ep, entry=(ep["entry"] + shift_bars) % m) for ep in episodes]
        for ep in eps:
            ep["exit_excl"] = ep["entry"] + N_HOLD
        eps = sorted(eps, key=lambda e: (e["entry"], e["event_date"], e["symbol"]))
    else:
        eps = episodes
    active_count = np.zeros(m, dtype=int)
    capped_bars = 0
    for ep in eps:
        lo, hi = ep["entry"], min(ep["exit_excl"], m)
        if lo >= m:
            continue
        loc = names.index(ep["symbol"])
        idx = np.arange(lo, hi)
        ok = idx[active_count[lo:hi] < K_SLOTS]
        if len(ok):
            sacc[ok, loc] += 1.0 / K_SLOTS
            active_count[ok] += 1
        capped_bars += (hi - lo) - len(ok)
    s = pd.DataFrame(sacc, index=master, columns=names)
    assert bool(np.isfinite(s.values).all()), "unwritten signal row detected"
    w = s.shift(1).fillna(0.0)  # T+1 exactly like lineage
    w["SPY"] = w["SPY"] + (1.0 - w.sum(axis=1))  # SPY-fill residual
    assert bool(((w.sum(axis=1) - 1.0).abs() < 1e-9).all()), "weights != 1"
    gross = sum(w[n] * rets[n] for n in names)
    cost_drag = pd.Series(0.0, index=master)
    turnover_bars = 0
    for n in names:
        ww = w[n]
        turnover = ww.diff().abs().fillna(ww.abs())  # incl. initial build
        if float(turnover.sum()) == 0.0:
            continue
        turnover_bars += int((turnover > 1e-12).sum())
        base_px = spy_close if n == "SPY" else price_of(n).reindex(master, method="ffill")
        fam = FAM_BTC if n in ("BTC", "ETH") else FAMILY_D
        cb = _tiered_cost_bps(base_px, fam)
        fb = _fallback_cost_bps(fam)
        cb = cb.reindex(master).fillna(fb).clip(lower=fb)
        cost_drag = cost_drag + turnover * (cb / 10000.0)
    net = gross - cost_drag
    tmin = float((w.abs().sum(axis=1) > 1e-9).mean())
    legs = s.drop(columns=["SPY"]).values.sum(axis=1) * K_SLOTS
    return {"net": net, "tmin": tmin, "capped_bars": capped_bars,
            "maxconc": int(active_count.max()),
            "mean_legs": float(legs.mean()),
            "mean_occ": float((legs / K_SLOTS).mean()),
            "turnover_bars": turnover_bars,
            "frac_bars_ge1": float((active_count >= 1).mean()),
            "frac_bars_ge3": float((active_count >= 3).mean())}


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


def build_sleeves():
    # --- sleeve D data (H20 lineage: SPY master + 34-symbol panel) ---
    spy = load_csv("SPY")
    spy_close_d = spy["close"]
    master = spy_close_d.index
    m = len(master)
    print(f"sleeveD master SPY bars={m} {master[0].date()}..{master[-1].date()}", flush=True)
    assert m == 1910, f"loop-window breach: {m} != 1910"
    master_pos = {d: i for i, d in enumerate(master)}
    episodes, bridge = build_episodes(master, master_pos, m)
    print(f"sleeveD bridge: {bridge}", flush=True)
    base = run_drift_portfolio(episodes, master, spy_close_d, m)
    netd = base["net"]
    print(f"sleeveD episodes={len(episodes)} max_concurrent={base['maxconc']} "
          f"tmin_raw={base['tmin']:.4f} mean_legs={base['mean_legs']:.2f} "
          f"turnover_bars={base['turnover_bars']}", flush=True)
    assert bool(np.isfinite(netd.values).all()), "NaN in sleeveD net"
    assert abs(base["tmin"] - 1.0) < 1e-9, "sleeveD always-invested breach"
    eqd = (1 + netd).cumprod()
    n = len(netd)
    split = int(n * 0.7)
    sharpe_d = float(safe_sharpe(netd))
    dd_d = float(max_dd(eqd))
    oos_d = float(safe_sharpe(netd.iloc[split:])) if n - split > 20 else 0.0
    spy_ret_d = spy_close_d.pct_change().fillna(0.0)
    excess_d = float((1 + netd).prod() - (1 + spy_ret_d).prod()) * 100
    trips_d = len(episodes)
    n_lin_d = _dsr_n_trials(FAMILY_D)
    dsr_gate_d = min(dsr_at_n(sharpe_d, n, n_lin_d), dsr_at_n(sharpe_d, n, 383))
    print(f"sleeveD sharpe={sharpe_d:.4f} dd={dd_d:.4f} oos={oos_d:.4f} "
          f"excess={excess_d:+.2f}pp tmin={base['tmin']:.4f} trips={trips_d} "
          f"dsr_gate={dsr_gate_d:.4f} (linN={int(n_lin_d)}) n={n}", flush=True)
    rng = np.random.default_rng(RNG_SEED)
    wins = 0
    for _ in range(K_PERM):
        shift = int(rng.integers(1, m))
        net_s = run_drift_portfolio(episodes, master, spy_close_d, m, shift_bars=shift)["net"]
        if float(safe_sharpe(net_s)) >= sharpe_d:
            wins += 1
    perm_d = wins / K_PERM
    boot_d = float(stationary_bootstrap_p(np.asarray(netd.fillna(0.0).values, dtype=float)))
    print(f"sleeveD perm_p={perm_d:.4f} boot_p={boot_d:.4f}", flush=True)
    resD = {"sharpe": sharpe_d, "cagr": cagr(eqd), "max_dd": dd_d, "oos": oos_d,
            "excess": round(excess_d, 2), "tmin": round(base["tmin"], 4),
            "dsr": round(dsr_gate_d, 4), "trips": trips_d,
            "perm_p": round(perm_d, 4), "boot_p": round(boot_d, 4),
            "n_bars": n, "net": netd, "episodes": len(episodes)}

    # --- sleeve T data (H11 lineage: rotation_universe panel + SPY twin) ---
    uni = json.loads((ROOT / "config/universe.json").read_text(encoding="utf-8"))
    panel = [t for t in uni["rotation_universe"] if t not in ("SPY",)]
    closes = {}
    for t in panel:
        try:
            closes[t] = load_csv(t)["close"]
        except OSError as e:
            print(f"panel skip {t}: {e}")
    prices = pd.DataFrame(closes).dropna()
    spy_close_t = load_csv("SPY")["close"].reindex(prices.index).dropna()
    prices = prices.reindex(spy_close_t.index).dropna()
    print(f"sleeveT panel {prices.shape} bars={len(prices)} n_names={len(prices.columns)}", flush=True)
    rets_t = prices.pct_change()
    wT = sleeve_T_weights(prices)
    grossT = wT.abs().sum(axis=1)
    tminT_raw = float((grossT > 1e-9).mean())
    print(f"sleeveT sanity: tmin_raw={tminT_raw:.4f} gross_mean={float(grossT.mean()):.4f}", flush=True)
    assert tminT_raw >= 0.70, f"sleeve T tmin sanity failed: {tminT_raw}"
    portT_pre = (wT.fillna(0.0) * rets_t).sum(axis=1).fillna(0.0)
    resT_raw = _rotation_result(portT_pre, spy_close_t, wT.fillna(0.0), rets_t, FAMILY_T)
    print(f"sleeveT sharpe={resT_raw['sharpe']:.4f} dd={resT_raw['max_dd']:.4f} oos={resT_raw['oos']:.4f} "
          f"excess={resT_raw['excess']:+.2f}pp tmin={resT_raw['tmin']:.4f} trips={resT_raw['trips']} "
          f"dsr_lineage={resT_raw['dsr']:.4f} perm={resT_raw['perm_p']} boot={resT_raw['boot_p']} n={resT_raw['n_bars']}", flush=True)
    try:
        dsr_fam58 = float(deflated_sharpe_ratio(len(resT_raw["net"]),
                                                float(resT_raw["sharpe"]) / np.sqrt(252.0), 58))
    except Exception:
        dsr_fam58 = 0.0
    dsr_gate_t = min(float(resT_raw["dsr"]), dsr_fam58)
    resT = dict(resT_raw)
    resT["dsr"] = round(dsr_gate_t, 4)
    resT["oos_sharpe"] = resT_raw["oos"]
    return resD, resT, wT, spy_close_t, bridge


def do_probe():
    resD, resT, wT, spy_close_t, bridge = build_sleeves()
    netD, netT = resD["net"], resT["net"]

    # --- step 1: standalone re-verification vs recorded evals ---
    verifyD = {k: {"rerun": resD[k], "recorded": REC_D[k]}
               for k in ("sharpe", "max_dd", "oos", "excess", "tmin", "trips", "perm_p", "boot_p", "n_bars")}
    okD = (abs(resD["sharpe"] - REC_D["sharpe"]) < 0.01 and resD["n_bars"] == REC_D["n_bars"]
           and abs(resD["perm_p"] - REC_D["perm_p"]) < 0.06 and resD["trips"] == REC_D["trips"])
    verifyT = {k: {"rerun": resT[k], "recorded": REC_T[k]}
               for k in ("sharpe", "max_dd", "oos", "excess", "tmin", "trips", "perm_p", "boot_p", "n_bars")}
    okT = (abs(resT["sharpe"] - REC_T["sharpe"]) < 0.01 and resT["n_bars"] == REC_T["n_bars"]
           and abs(resT["perm_p"] - REC_T["perm_p"]) < 0.06 and resT["trips"] == REC_T["trips"])
    print(f"verifyD_match={okD} verifyT_match={okT}", flush=True)

    # --- step 2: inter-sleeve correlation on identical window ---
    idx = netD.index.intersection(netT.index)
    d = netD.reindex(idx).fillna(0.0)
    t = netT.reindex(idx).fillna(0.0)
    rho_all = float(d.corr(t))
    c0, c1 = d.loc["2020-02-20":"2020-04-30"], t.loc["2020-02-20":"2020-04-30"]
    e0, e1 = d.loc["2022-01-01":"2022-12-31"], t.loc["2022-01-01":"2022-12-31"]
    rho_covid = float(c0.corr(c1)) if len(c0) > 10 else float("nan")
    rho_bear = float(e0.corr(e1)) if len(e0) > 10 else float("nan")
    print(f"inter-sleeve rho: n={len(idx)} all={rho_all:.4f} covid={rho_covid:.4f} bear2022={rho_bear:.4f}", flush=True)

    # --- risk-parity weights from trailing-63d vol (frozen on PROCEED) ---
    volD = float(d.rolling(63).std().mean() * np.sqrt(252))
    volT = float(t.rolling(63).std().mean() * np.sqrt(252))
    wD_f = float((1.0 / volD) / (1.0 / volD + 1.0 / volT))
    wT_f = float(1.0 - wD_f)
    print(f"trail63 volD={volD:.4f} volT={volT:.4f} -> wD={wD_f:.4f} wT={wT_f:.4f}", flush=True)

    reasons = []
    if not okD:
        reasons.append("sleeve-D reconstruction mismatch vs cycle188 (unverifiable sleeve)")
    if not okT:
        reasons.append("sleeve-T reconstruction mismatch vs cycle27 (unverifiable sleeve)")
    if rho_all >= CORR_PROCEED_MAX:
        reasons.append(f"inter-sleeve rho {rho_all:.4f} >= {CORR_PROCEED_MAX} (no diversification; ensemble thesis dead for this pair)")
    proceed = not reasons
    reason = "PROCEED" if proceed else ("ABANDON: " + "; ".join(reasons))
    print(f"PROBE decision={reason}", flush=True)

    probe = {
        "sleeve_D": {"params": {"hold_days_N": N_HOLD, "max_concurrent_K": K_SLOTS,
                                "jump_z_min": Z_MIN, "exec_delay": 1,
                                "direction": "jump_continuation_long_positive_only",
                                "fill": "SPY_always_invested"},
                     "verify_vs_recorded": verifyD, "match": okD,
                     "metrics": {k: resD[k] for k in ("sharpe", "cagr", "max_dd", "oos", "excess", "tmin", "dsr", "trips", "perm_p", "boot_p", "n_bars")}},
        "sleeve_T": {"params": P_T, "verify_vs_recorded": verifyT, "match": okT,
                     "metrics": {k: resT[k] for k in ("sharpe", "cagr", "max_dd", "oos", "excess", "tmin", "dsr", "trips", "perm_p", "boot_p", "n_bars")}},
        "identical_window_n": len(idx),
        "inter_sleeve_rho_all": round(rho_all, 4),
        "inter_sleeve_rho_covid": round(rho_covid, 4),
        "inter_sleeve_rho_bear2022": round(rho_bear, 4),
        "corr_gate": {"threshold": CORR_PROCEED_MAX, "pass": bool(rho_all < CORR_PROCEED_MAX)},
        "risk_parity": {"volD_trail63": round(volD, 4), "volT_trail63": round(volT, 4),
                        "wD": round(wD_f, 4), "wT": round(wT_f, 4)},
        "decision": "PROCEED" if proceed else "ABANDON",
        "reason": reason,
        "paper_only": True,
    }
    tmp = RES_DIR / "probe_h22.json.tmp"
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
    wD_f, wT_f = float(probe["risk_parity"]["wD"]), float(probe["risk_parity"]["wT"])

    resD, resT, wT, spy_close_t, bridge = build_sleeves()
    netD, netT = resD["net"], resT["net"]
    idx = netD.index.intersection(netT.index)
    d = netD.reindex(idx).fillna(0.0)
    t = netT.reindex(idx).fillna(0.0)
    grossT = wT.abs().sum(axis=1).reindex(idx).fillna(0.0)

    blend = (wD_f * d + wT_f * t).fillna(0.0)
    gross = (wD_f * 1.0 + wT_f * grossT).fillna(0.0)  # sleeve D always-invested tmin 1.0
    tmin = float((gross > 1e-9).mean())
    print(f"blend sanity: tmin={tmin:.4f} gross_mean={float(gross.mean()):.4f}", flush=True)
    assert tmin >= 0.70, f"blend tmin sanity failed: {tmin}"

    spy_r = spy_close_t.pct_change().fillna(0.0).reindex(idx).fillna(0.0)
    eq = (1 + blend).cumprod()
    sharpe = float(safe_sharpe(blend))
    n = len(blend)
    oos = float(safe_sharpe(blend.iloc[int(n * 0.7):])) if n - int(n * 0.7) > 20 else 0.0
    excess = float((1 + blend).prod() - (1 + spy_r).prod()) * 100
    dd = max_dd(eq)
    trips = int(resT["trips"]) + int(resD["trips"])  # H15 precedent, disclosed
    try:
        n_dsr = _dsr_n_trials(FAMILY_BLEND)
        dsr = min(dsr_at_n(sharpe, n, n_dsr), dsr_at_n(sharpe, n, 383))  # fail-closed (H16/H20 precedent)
    except Exception:
        n_dsr, dsr = -1, 0.0
    # Blend perm null: independently circular-shift each sleeve's net
    # contribution schedule (breaks market timing AND co-alignment).
    # K=200, seed 7. DISCLOSED (H15 precedent).
    try:
        rng = np.random.default_rng(RNG_SEED)
        wins = 0
        dv = np.asarray(d.values, dtype=float)
        tv = np.asarray(t.values, dtype=float)
        for _ in range(K_PERM):
            s1 = int(rng.integers(1, n))
            s2 = int(rng.integers(1, n))
            tn = pd.Series(wD_f * np.roll(dv, s1) + wT_f * np.roll(tv, s2), index=idx)
            if float(safe_sharpe(tn)) >= sharpe:
                wins += 1
        perm_p = wins / K_PERM
    except Exception:
        perm_p = 1.0
    try:
        boot_p = stationary_bootstrap_p(np.asarray(blend.values, dtype=float))
    except Exception:
        boot_p = 1.0
    print(f"H22 sharpe={sharpe:.4f} dd={dd:.4f} oos={oos:.4f} excess={excess:+.2f}pp "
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
        "id": "ensemble_h22",
        "family": "ensemble",
        "params": {"sleeve_D": "H20_frozen_z2.5-positive-only_N21_K20_T1_SPYfill_W5",
                   "sleeve_T": "H11_frozen_vol63_mom252-21_gain0.5_monthly_all31",
                   "weight_D": wD_f, "weight_T": wT_f, "blend_level": "returns"},
        "metrics": {"sharpe": sharpe, "cagr": cagr(eq), "max_dd": dd,
                    "oos_sharpe": oos, "excess": round(excess, 2), "tmin": round(tmin, 4),
                    "dsr": float(dsr), "dsr_lineage": float(dsr), "dsr_N": n_dsr,
                    "trips": trips, "perm_p": perm_p, "boot_p": boot_p, "n_bars": n,
                    "sleeve_D": probe["sleeve_D"]["metrics"],
                    "sleeve_T": probe["sleeve_T"]["metrics"],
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
                     "trips_disclosure": "trips = sleeveT(12) + sleeveD-episodes(448), H15 precedent"},
        "L1_pass": L1,
        "L2_Track5_pass": bool(t5.get("passed")),
        "prereg_ref": "docs/data/cycle190_prereg_ensemble.md",
        "verdict": verdict,
        "paper_only": True,
    }
    tmp = RES_DIR / "eval_ensemble_h22.json.tmp"
    with open(tmp, "w") as f:
        json.dump(eval_data, f, indent=2)
    os.replace(tmp, EVAL_PATH)
    print(f"Wrote {EVAL_PATH} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}", flush=True)

    if verdict == "PROMOTE":
        reg = json.loads((ROOT / "strategies/registry.json").read_text(encoding="utf-8"))
        entry = {"id": "ensemble_h22", "family": "ensemble", "status": "paper",
                 "spec": "hunts/ensemble/20260912-h22-blend/candidates/ensemble_h22.yaml",
                 "metrics": eval_data["metrics"], "tracks_cleared": tracks}
        fix = dict(reg) if isinstance(reg, dict) else {"strategies": reg}
        fix.setdefault("strategies", []).append(entry)
        ftmp = RES_DIR / "registry_fixture_ensemble_h22.json.tmp"
        ffinal = RES_DIR / "registry_fixture_ensemble_h22.json"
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
