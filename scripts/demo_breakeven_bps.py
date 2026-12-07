#!/usr/bin/env python3
"""BE-IMPL demo: break-even-bps for recorded hunt evals (READ-ONLY).

Rebuilds per-bar (gross, turnover) series deterministically from local
CSVs using evolve_real shared lineage, verifies the rebuild reproduces
the recorded eval metrics, then reports breakeven_bps (informational).

Writes NOTHING: no eval files, no registry, no temps. Prints only.

- H11: weight builder replicated read-only from
  scripts/hunt_momentum_H11.py::invvol_momentum_tilt (engine untouched).
- H13: signal replicated read-only from scripts/hunt_breadth_H13.py
  (local breadth CSV + SPY; engine untouched).

A third candidate (smooth_trend SMA300 L1only) was ATTEMPTED and DROPPED:
its recorded net metrics match neither the current B4a tiered regime
(2.5bp commission) nor flat-5bps nor 1bp-commission variants, while its
position schedule (trips=10, tmin=0.6895) rebuilds exactly -- i.e. the
eval was recorded under an intermediate pre-commit cost regime lost to
history, so full net-metric verification is impossible. Only
fully-verified evals are reported below.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

import evolve_real as ev
from src.backtest.breakeven import breakeven_bps

TOL = 1e-6


def check(name, got, want, tol=TOL):
    ok = abs(float(got) - float(want)) <= tol
    print(f"  verify {name}: got={got} want={want} {'OK' if ok else 'MISMATCH'}")
    return ok


def demo_h11():
    print("== H11 (high_exposure_momentum_h11) ==")
    rec = json.load(open(ROOT / "hunts/high_exposure_momentum/20260911-h11-momentum/results/eval_high_exposure_momentum_h11.json"))
    m = rec["metrics"]
    P = rec["params"]
    uni = json.loads((ROOT / "config/universe.json").read_text(encoding="utf-8"))
    panel = [t for t in uni["rotation_universe"] if t != "SPY"]
    closes = {}
    for t in panel:
        try:
            closes[t] = ev.load_csv(t)["close"]
        except OSError:
            pass
    prices = pd.DataFrame(closes).dropna()
    spy_close = ev.load_csv("SPY")["close"].reindex(prices.index).dropna()
    prices = prices.reindex(spy_close.index).dropna()
    spy_close = spy_close.reindex(prices.index)
    # replicated read-only from hunt_momentum_H11.py::invvol_momentum_tilt
    months = ev.first_trading_day_of_month(prices.index)
    n = len(prices.columns)
    w = pd.DataFrame(np.nan, index=prices.index, columns=list(prices.columns))
    warm = 316
    for mm in months:
        hist = prices.loc[:mm]
        if len(hist) < warm:
            for s in prices.columns:
                w.loc[mm, s] = 1.0 / n
            continue
        ref_skip = hist.iloc[-(P["mom_skip"] + 1)]
        ref_mom = hist.iloc[-(P["mom_lookback"] + 1)]
        tilt = ref_skip / ref_mom - 1.0
        rets_hist = hist.pct_change().iloc[-int(P["vol_lookback"]):]
        vol = rets_hist.std(ddof=1).replace(0.0, np.nan).fillna(1e-6).clip(lower=1e-6)
        base = 1.0 / vol
        mu = float(tilt.mean())
        sd = float(tilt.std(ddof=0))
        z = pd.Series(0.0, index=tilt.index) if sd < 1e-12 else (tilt - mu) / sd
        mult = (1.0 + float(P["tilt_gain"]) * z).clip(lower=P["tilt_clip"][0], upper=P["tilt_clip"][1])
        raw = base * mult
        tot = float(raw.sum())
        if not np.isfinite(tot) or tot <= 0:
            for s in prices.columns:
                w.loc[mm, s] = 1.0 / n
            continue
        row = raw / tot
        for s in prices.columns:
            w.loc[mm, s] = float(row[s])
    w = w.ffill().fillna(0.0).shift(1).fillna(0.0)
    rets = prices.pct_change().reindex(w.index).fillna(0.0)
    port = (w * rets).sum(axis=1).fillna(0.0)  # gross (pre-cost)
    res = ev._rotation_result(port, spy_close, w, rets, "high_exposure_momentum")
    ok = all([
        check("sharpe", res["sharpe"], m["sharpe"]),
        check("cagr", res["cagr"], m["cagr"]),
        check("max_dd", res["max_dd"], m["max_dd"]),
        check("tmin", res["tmin"], m["tmin"]),
        check("excess", res["excess"], m["excess"], tol=0.01),
    ])
    wa = w.reindex(port.index).fillna(0.0)
    turnover = wa.diff().abs().sum(axis=1)
    if len(turnover):
        turnover.iloc[0] = wa.iloc[0].abs().sum()
    be = breakeven_bps(port, turnover)
    print(f"  breakeven_bps={be} verified={ok}")
    return ("high_exposure_momentum_h11", be, ok)


def demo_h13():
    print("== H13 (breadth_timing_h13) ==")
    rec = json.load(open(ROOT / "hunts/breadth_timing/20260911-h13-breadth/results/eval_breadth_timing_h13.json"))
    m = rec["metrics"]
    P = {"breadth_lookback": 252, "crowded_hi": 0.80, "thin_lo": 0.20,
         "dispersion_gate": 0.50, "spy_hi": 1.00, "spy_mid": 0.85, "spy_lo": 0.70}
    feat = pd.read_csv(ROOT / "hunts/data_hunt_20260911/breadth_features_20260912.csv",
                       parse_dates=["date"]).set_index("date").sort_index()
    spy_close = ev.load_csv("SPY")["close"].reindex(feat.index).dropna()
    feat = feat.reindex(spy_close.index)
    n = len(feat)
    lb = int(P["breadth_lookback"])

    def trailing_quantile(s, lbi):
        return s.rolling(lbi, min_periods=lbi).apply(
            lambda x: float((x[:-1] <= x[-1]).mean()), raw=True)

    b_q = trailing_quantile(feat["pct_above_50d"], lb)
    d_q = trailing_quantile(feat["dispersion"], lb)
    wvals = np.full(n, np.nan)
    for i in range(n):
        if np.isnan(b_q.values[i]) or np.isnan(d_q.values[i]):
            wvals[i] = P["spy_hi"]
        elif d_q.values[i] < P["dispersion_gate"]:
            wvals[i] = P["spy_hi"]
        elif b_q.values[i] >= P["crowded_hi"]:
            wvals[i] = P["spy_lo"]
        elif b_q.values[i] <= P["thin_lo"]:
            wvals[i] = P["spy_hi"]
        else:
            wvals[i] = P["spy_mid"]
    W = pd.DataFrame({"SPY": wvals}, index=feat.index)
    spy_r = spy_close.pct_change().fillna(0.0)
    Rall = pd.DataFrame({"SPY": spy_r}, index=feat.index)
    pos = W.shift(1).fillna(0.0)
    gross_ret = (pos * Rall).sum(axis=1)
    res = ev._rotation_result(gross_ret, spy_close, pos, Rall, "breadth_timing")
    ok = all([
        check("sharpe", res["sharpe"], m["sharpe"]),
        check("cagr", res["cagr"], m["cagr"]),
        check("max_dd", res["max_dd"], m["max_dd"]),
        check("tmin", res["tmin"], m["tmin"]),
        check("excess", res["excess"], m["excess"], tol=0.01),
    ])
    pa = pos.reindex(gross_ret.index).fillna(0.0)
    turnover = pa.diff().abs().sum(axis=1)
    if len(turnover):
        turnover.iloc[0] = pa.iloc[0].abs().sum()
    be = breakeven_bps(gross_ret, turnover)
    print(f"  breakeven_bps={be} verified={ok}")
    return ("breadth_timing_h13", be, ok)


if __name__ == "__main__":
    rows = [demo_h11(), demo_h13()]
    print("\n-- summary (informational only; gates unchanged) --")
    for eval_id, be, ok in rows:
        print(f"{eval_id}: breakeven_bps={be} rebuild_verified={ok}")
    if not all(ok for _, _, ok in rows):
        raise SystemExit("rebuild verification failed -- breakevens not trustworthy")
