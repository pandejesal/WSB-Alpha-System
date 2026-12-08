"""DH1 breadth/divergence features from LOCAL OHLCV panel only (no network).

Family: cross-sectional breadth + SPY-vs-panel divergence.
Reads market_data_2019_2026/ohlcv/*.csv (close columns), writes dated CSV
hunts/data_hunt_20260911/breadth_features_YYYYMMDD.csv + prints coverage stats.

Permutation sanity: circular-shift p-value of IC(feature, SPY fwd-5d return).
"""
from __future__ import annotations

import glob
import os
import sys
from datetime import date

import numpy as np
import pandas as pd

PANEL = "market_data_2019_2026/ohlcv"
OUTDIR = "hunts/data_hunt_20260911"
N_SHIFTS = 999
SEED = 20260911


def load_panel() -> pd.DataFrame:
    files = sorted(glob.glob(os.path.join(PANEL, "*.csv")))
    closes = {}
    for f in files:
        sym = os.path.splitext(os.path.basename(f))[0]
        if sym.startswith("^"):
            continue  # keep VIX out of equity breadth; used separately if needed
        try:
            d = pd.read_csv(f, usecols=["date", "close"], parse_dates=["date"])
        except Exception:
            continue
        d = d.dropna().drop_duplicates("date").set_index("date")["close"]
        d = d[d > 0]
        if len(d) > 100:
            closes[sym] = d
    px = pd.DataFrame(closes).sort_index()
    # Equity-calendar guard: crypto files (BTC) trade weekends, which would
    # inject weekend rows into the union index and NaN-out every equity
    # Monday return via shift(1). Restrict to SPY trading sessions FIRST.
    if "SPY" in px.columns:
        cal = px.index[px["SPY"].notna()]
        px = px.loc[cal]
    return px


def build_features(px: pd.DataFrame) -> pd.DataFrame:
    ret = np.log(px / px.shift(1))
    n = px.notna().sum(axis=1)
    up = (ret > 0).sum(axis=1)
    down = (ret < 0).sum(axis=1)
    adv_dec_spread = (up - down) / n  # [-1, 1]
    sma50 = px.rolling(50).mean()
    pct_above_50d = (px > sma50).sum(axis=1) / px.notna().sum(axis=1)
    dispersion = ret.std(axis=1, ddof=0)  # cross-sectional vol
    med = ret.median(axis=1)
    spy_ret = ret["SPY"] if "SPY" in ret else ret.median(axis=1)
    spy_minus_median = spy_ret - med
    out = pd.DataFrame(
        {
            "adv_dec_spread": adv_dec_spread,
            "pct_above_50d": pct_above_50d,
            "dispersion": dispersion,
            "spy_minus_median": spy_minus_median,
            "n_stocks": n,
            "spy_ret_1d": spy_ret,
        }
    )
    spy_px = px["SPY"] if "SPY" in px else None
    if spy_px is not None:
        out["spy_fwd_5d"] = np.log(spy_px.shift(-5) / spy_px)
    return out


def _rank(a: np.ndarray) -> np.ndarray:
    # average-rank ties, no scipy needed
    order = np.argsort(a, kind="mergesort")
    ranks = np.empty(len(a))
    sv = a[order]
    i = 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and sv[j + 1] == sv[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0
        i = j + 1
    return ranks


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra, rb = _rank(a), _rank(b)
    ra -= ra.mean()
    rb -= rb.mean()
    denom = np.sqrt((ra ** 2).sum() * (rb ** 2).sum())
    if denom == 0:
        return float("nan")
    return float((ra * rb).sum() / denom)


def ic(x: pd.Series, y: pd.Series) -> float:
    df = pd.DataFrame({"x": x, "y": y}).dropna()
    if len(df) < 50:
        return float("nan")
    return _spearman(df["x"].to_numpy(), df["y"].to_numpy())


def circ_pvalue(x: pd.Series, y: pd.Series, seed: int = SEED) -> tuple[float, float]:
    obs = ic(x, y)
    if not np.isfinite(obs):
        return obs, float("nan")
    xa = x.to_numpy()
    ya = y.to_numpy()
    mask = np.isfinite(xa) & np.isfinite(ya)
    xa, ya = xa[mask], ya[mask]
    rng = np.random.default_rng(seed)
    shifts = rng.integers(1, len(xa), size=N_SHIFTS)
    cnt = 0
    for s in shifts:
        xs = np.roll(xa, int(s))
        c = _spearman(xs, ya)
        if abs(c) >= abs(obs):
            cnt += 1
    return obs, (cnt + 1) / (N_SHIFTS + 1)


def main() -> int:
    px = load_panel()
    print(f"panel: {px.shape[1]} symbols x {px.shape[0]} days "
          f"({px.index.min().date()} -> {px.index.max().date()})")
    feat = build_features(px)
    feat = feat.dropna(subset=["adv_dec_spread", "pct_above_50d", "dispersion",
                               "spy_minus_median"])
    stamp = date.today().strftime("%Y%m%d")
    os.makedirs(OUTDIR, exist_ok=True)
    csv_path = os.path.join(OUTDIR, f"breadth_features_{stamp}.csv")
    feat.to_csv(csv_path, index_label="date")
    print(f"wrote {csv_path}: rows={len(feat)} cols={len(feat.columns)}")
    print("NaN rates:")
    for c in feat.columns:
        print(f"  {c}: {feat[c].isna().mean():.4f}")
    print("coverage: n_stocks median/min:",
          f"{feat['n_stocks'].median():.0f}/{feat['n_stocks'].min():.0f}")
    print(f"IC vs spy_fwd_5d + circular-shift p ({N_SHIFTS} shifts):")
    for c in ["adv_dec_spread", "pct_above_50d", "dispersion", "spy_minus_median"]:
        obs, p = circ_pvalue(feat[c], feat["spy_fwd_5d"])
        print(f"  {c}: IC={obs:+.4f} p={p:.4f}")
    note = os.path.join(OUTDIR, f"breadth_evidence_{stamp}.md")
    with open(note, "w") as f:
        f.write(f"# DH1 breadth/divergence evidence ({stamp})\n\n")
        f.write(f"panel symbols: {px.shape[1]}, days: {px.shape[0]}\n\n")
        f.write(f"feature rows: {len(feat)}, cols: {len(feat.columns)}\n\n")
    print(f"wrote {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
