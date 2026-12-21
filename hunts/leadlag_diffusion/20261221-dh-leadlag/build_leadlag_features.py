#!/usr/bin/env python
"""Lead-lag diffusion data hunt (hunt id: 20261221-dh-leadlag).

HYPOTHESIS (falsifiable, frozen before results):
    A stock's forward 21-day excess return is positively predicted by its
    designated leader's past 5-day return, after neutralizing the follower's
    own 5-day momentum, cross-sectionally among liquid US equities.

FROZEN METHOD (do not tune after looking at results):
 1. Universe: tickers in config/universe.json (ETFs removed), present in the
    local OHLCV panel with >= 1000 bars on SPY's session calendar, then
    restricted to the complete-case panel from 2018-01-02 (needed so the
    circular-shift null has constant cross-section membership).
 2. Leader of stock s at date t: the other stock with the highest Pearson
    correlation of daily log returns over the trailing 252 sessions ending
    t-1. Recomputed on the first trading day of each month; ties break by
    alphabetical ticker. Data strictly before the rebalance date only.
 3. Signal: leader's 5-session log return ending t (leader_ret5), ranked
    WITHIN deciles of s's own 5-session log return (own_ret5), normalised to
    [0, 1]. This makes the signal orthogonal to self-momentum by construction.
 4. Outcome: s's log return from open(t+1) to close(t+h) minus SPY's same
    window (h = 21 headline; 5 and 10 for robustness).
 5. Statistics: daily Spearman IC of residual signal vs forward excess
    return; mean IC; plain t and Newey-West t (lag = h); circular-shift null
    on signal dates (999 shifts, shifts kept >= 2h away from zero), empirical
    two-sided p; decile top-minus-bottom spread of forward excess return.
 6. Look-ahead controls asserted in code and re-proven in test_pit_leadlag.py.

Run:  python build_leadlag_features.py
Writes (into this directory): leadlag_features.csv, ic_results.csv,
rebalance_log.csv, ic_by_year.csv, run_metadata.json
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
PANEL_DIR = ROOT / "market_data_2019_2026" / "ohlcv"
UNIVERSE_JSON = ROOT / "config" / "universe.json"
OUTDIR = Path(__file__).resolve().parent

SPY = "SPY"
# Index/fund symbols that appear in universe.json; excluded so followers and
# leaders are single-name equities only.
ETF_SYMBOLS = {"QQQ", "GLD", "TLT", "AGG", "DIA", "IWM", "EEM", "SLV", "HYG", "XLE", "XLF"}
MIN_BARS = 1000
PANEL_START = "2018-01-02"          # complete-case start (252 warmup before 2019)
CORR_WINDOW = 252
RET_WINDOW = 5
FWD_HORIZONS = (5, 10, 21)
N_DECILES = 10
N_SHIFTS = 999
SEED = 20261221
MIN_STOCKS_PER_DAY = 30
NW_LAG_MULT = 1


# --------------------------------------------------------------------------- #
# data loading
# --------------------------------------------------------------------------- #
def _load_field(sym: str, field: str) -> pd.Series:
    f = PANEL_DIR / f"{sym}.csv"
    d = pd.read_csv(f, usecols=["date", field], parse_dates=["date"])
    d = d.dropna().drop_duplicates("date").set_index("date")[field].astype(float)
    d = d[d > 0].sort_index()
    d.index.name = "date"
    return d


def load_prices() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Close/open frames for universe names + SPY, on SPY's session calendar."""
    cal = _load_field(SPY, "close").index
    tickers = json.loads(UNIVERSE_JSON.read_text())["tickers"]
    syms = sorted({SPY, *[t for t in tickers if t not in ETF_SYMBOLS]})
    closes, opens = {}, {}
    for s in syms:
        if not (PANEL_DIR / f"{s}.csv").exists():
            continue
        closes[s] = _load_field(s, "close").reindex(cal)
        opens[s] = _load_field(s, "open").reindex(cal)
    return pd.DataFrame(closes).sort_index(), pd.DataFrame(opens).sort_index()


def select_panel(
    close: pd.DataFrame, open_: pd.DataFrame, panel_start: str = PANEL_START
) -> tuple[list[str], list[str], list[str]]:
    """Return (analysis panel, >=1000-bar universe, all non-ETF universe names)."""
    cand = sorted(c for c in close.columns if c != SPY)
    n0 = [t for t in cand if close[t].notna().sum() >= MIN_BARS]
    span = close.index[close.index >= panel_start]
    n1 = [
        t
        for t in n0
        if close.loc[span, t].notna().all() and open_.loc[span, t].notna().all()
    ]
    return sorted(n1), sorted(n0), cand


# --------------------------------------------------------------------------- #
# leader assignment (monthly, strictly past data)
# --------------------------------------------------------------------------- #
def assign_leaders(
    ret: pd.DataFrame, panel_start: str = PANEL_START
) -> tuple[np.ndarray, np.ndarray, pd.DataFrame]:
    """Monthly leader map. leader_map[t, s] = index of s's leader on day t (-1 before first rebalance)."""
    cal = ret.index
    T, N = ret.shape
    pos0 = int(cal.searchsorted(pd.Timestamp(panel_start)))
    months = cal.to_period("M")
    starts = np.r_[0, np.where(months[1:] != months[:-1])[0] + 1]
    rebal = [int(p) for p in starts if p >= pos0 + CORR_WINDOW]

    leader_map = np.full((T, N), -1, dtype=np.int64)
    corr_map = np.full((T, N), np.nan, dtype=float)
    log = []
    for k, p in enumerate(rebal):
        window = ret.iloc[p - CORR_WINDOW : p]
        assert len(window) == CORR_WINDOW
        # --- point-in-time assertions ---
        assert window.index.max() < cal[p], "lookahead: corr window must end before rebalance"
        assert window.notna().all().all(), "corr window must be complete"
        c = window.corr().to_numpy().copy()
        np.fill_diagonal(c, -np.inf)
        c = np.nan_to_num(c, nan=-np.inf)
        leaders = c.argmax(axis=0)          # ties -> first (alphabetical) column
        best = c.max(axis=0)
        assert np.all(leaders != np.arange(N)), "self-leader is forbidden"
        end = rebal[k + 1] if k + 1 < len(rebal) else T
        leader_map[p:end] = leaders[None, :]
        corr_map[p:end] = best[None, :]
        log.append(
            {
                "rebalance_date": cal[p].date().isoformat(),
                "window_start": window.index.min().date().isoformat(),
                "window_end": window.index.max().date().isoformat(),
                "n_stocks": N,
                "mean_best_corr": float(np.nanmean(best)),
                "median_best_corr": float(np.nanmedian(best)),
                "n_unique_leaders": int(len(np.unique(leaders))),
            }
        )
    rebal_df = pd.DataFrame(log)
    # every mapped day must be >= its rebalance date
    first_rebal = rebal[0]
    assert np.all(leader_map[:first_rebal] == -1)
    return leader_map, corr_map, rebal_df


# --------------------------------------------------------------------------- #
# features
# --------------------------------------------------------------------------- #
def build_features(
    close: pd.DataFrame, open_: pd.DataFrame, tickers: list[str]
) -> dict:
    cal = close.index
    spy_close, spy_open = close[SPY], open_[SPY]
    px, op = close[tickers], open_[tickers]
    T, N = px.shape

    ret = np.log(px / px.shift(1))
    leader_map, corr_map, rebal_log = assign_leaders(ret)
    has_leader = leader_map >= 0

    lr5 = np.log(px / px.shift(RET_WINDOW)).to_numpy()  # 5-session log return ending t
    rows = np.arange(T)[:, None]
    safe = np.where(has_leader, leader_map, 0)
    leader_ret5 = np.where(has_leader, lr5[rows, safe], np.nan)

    # residual signal: rank leader_ret5 within deciles of own_ret5
    resid = np.full((T, N), np.nan)
    own_dec = np.full((T, N), -1, dtype=np.int64)
    for i in np.where(has_leader.any(axis=1))[0]:
        own, lead = lr5[i], leader_ret5[i]
        m = np.isfinite(own) & np.isfinite(lead)
        if m.sum() < MIN_STOCKS_PER_DAY:
            continue
        r = pd.Series(own[m]).rank(method="first").to_numpy()
        dec = np.minimum((N_DECILES * (r - 1) / m.sum()).astype(int), N_DECILES - 1)
        idx = np.where(m)[0]
        vals = lead[m]
        out = np.empty(len(idx))
        for d in range(N_DECILES):
            k = np.where(dec == d)[0]
            if len(k) == 0:
                continue
            if len(k) == 1:
                out[k] = 0.5
            else:
                out[k] = (pd.Series(vals[k]).rank().to_numpy() - 1) / (len(k) - 1)
        own_dec[i, idx] = dec
        resid[i, idx] = out

    fwd = {}
    for h in FWD_HORIZONS:
        entry = op.shift(-1)                      # open t+1
        exit_ = px.shift(-h)                      # close t+h
        spy_lr = np.log(spy_close.shift(-h) / spy_open.shift(-1))
        fwd[h] = np.log(exit_ / entry).sub(spy_lr, axis=0)

    idx = pd.MultiIndex.from_product([cal, tickers], names=["date", "ticker"])
    data = {
        "leader": np.array(tickers)[np.clip(leader_map, 0, None).ravel()],
        "leader_corr": corr_map.ravel(),
        "leader_ret5": leader_ret5.ravel(),
        "own_ret5": lr5.ravel(),
        "own_mom_decile": own_dec.ravel(),
        "resid_signal": resid.ravel(),
    }
    for h in FWD_HORIZONS:
        data[f"fwd_excess_{h}d"] = fwd[h].to_numpy().ravel()
    feats = pd.DataFrame(data, index=idx).reset_index()[has_leader.ravel()]
    feats = feats.reset_index(drop=True)
    return {
        "features": feats,
        "rebalance_log": rebal_log,
        "leader_map": leader_map,
        "corr_map": corr_map,
        "resid": resid,
        "own_ret5": lr5,
        "leader_ret5": leader_ret5,
        "fwd": fwd,
        "calendar": cal,
        "tickers": tickers,
    }


# --------------------------------------------------------------------------- #
# statistics
# --------------------------------------------------------------------------- #
def _rank_rows(a: np.ndarray) -> np.ndarray:
    return pd.DataFrame(a).rank(axis=1).to_numpy()


def _row_pearson(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    Ar, Br = _rank_rows(A), _rank_rows(B)
    Az = Ar - Ar.mean(axis=1, keepdims=True)
    Bz = Br - Br.mean(axis=1, keepdims=True)
    return (Az * Bz).sum(axis=1) / np.sqrt((Az**2).sum(axis=1) * (Bz**2).sum(axis=1))


def _unit_rows(A: np.ndarray) -> np.ndarray:
    Ar = _rank_rows(A)
    Z = Ar - Ar.mean(axis=1, keepdims=True)
    return Z / np.sqrt((Z**2).sum(axis=1, keepdims=True))


def nw_t(x: np.ndarray, lag: int) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 10:
        return float("nan")
    m = x.mean()
    e = x - m
    var = (e * e).sum() / n
    for l in range(1, lag + 1):
        w = 1.0 - l / (lag + 1)
        var += 2.0 * w * (e[l:] * e[:-l]).sum() / n
    if var <= 0:
        return float("nan")
    return float(m / np.sqrt(var / n))


def circular_null(
    Zs: np.ndarray, Zf: np.ndarray, n_shifts: int, min_shift: int, seed: int
) -> np.ndarray:
    Te = Zs.shape[0]
    rng = np.random.default_rng(seed)
    shifts = rng.integers(min_shift, Te - min_shift, size=n_shifts)
    return np.array(
        [(np.roll(Zs, int(k), axis=0) * Zf).sum() / Te for k in shifts]
    )


def decile_spread(S: np.ndarray, F: np.ndarray, n_dec: int = N_DECILES) -> np.ndarray:
    ranks = _rank_rows(S)
    n = S.shape[1]
    q = np.minimum(((ranks - 1) * n_dec / n).astype(int), n_dec - 1)
    return np.array(
        [F[i, q[i] == n_dec - 1].mean() - F[i, q[i] == 0].mean() for i in range(len(F))]
    )


def evaluate(out: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    cal = out["calendar"]
    resid = out["resid"]
    rows, year_rows = [], []
    for h in FWD_HORIZONS:
        F = out["fwd"][h].to_numpy()
        valid = np.isfinite(F).all(axis=1) & np.isfinite(resid).all(axis=1)
        days = np.where(valid)[0]
        S, Fv = resid[days], F[days]
        ic = _row_pearson(S, Fv)

        Zs, Zf = _unit_rows(S), _unit_rows(Fv)
        null = circular_null(Zs, Zf, N_SHIFTS, 2 * h, SEED + h)
        obs = float(ic.mean())
        p = float((1 + (np.abs(null) >= abs(obs)).sum()) / (N_SHIFTS + 1))

        # context: raw leader and own momentum ICs on the same days
        lead_ic = _row_pearson(out["leader_ret5"][days], Fv)
        own_ic = _row_pearson(out["own_ret5"][days], Fv)
        spread = decile_spread(S, Fv)

        rows.append(
            {
                "horizon_d": h,
                "n_days": len(days),
                "eval_start": cal[days[0]].date().isoformat(),
                "eval_end": cal[days[-1]].date().isoformat(),
                "mean_ic_resid": obs,
                "t_plain_resid": obs / (ic.std(ddof=1) / np.sqrt(len(ic))),
                "t_nw_resid": nw_t(ic, NW_LAG_MULT * h),
                "p_circ_resid": p,
                "null_mean": float(null.mean()),
                "null_sd": float(null.std(ddof=1)),
                "hit_rate_ic_gt0": float((ic > 0).mean()),
                "mean_ic_leader_raw": float(lead_ic.mean()),
                "t_nw_leader_raw": nw_t(lead_ic, NW_LAG_MULT * h),
                "mean_ic_own_raw": float(own_ic.mean()),
                "t_nw_own_raw": nw_t(own_ic, NW_LAG_MULT * h),
                "top_minus_bottom": float(spread.mean()),
                "spread_t_nw": nw_t(spread, NW_LAG_MULT * h),
            }
        )
        yrs = pd.Series(ic).groupby(pd.Index(cal[days]).year)
        for y, g in yrs:
            year_rows.append(
                {"horizon_d": h, "year": int(y), "n_days": len(g), "mean_ic": float(g.mean())}
            )
    return pd.DataFrame(rows), pd.DataFrame(year_rows)


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main() -> int:
    close, open_ = load_prices()
    panel, n0, cand = select_panel(close, open_)
    dropped = sorted(set(n0) - set(panel))
    print(f"calendar {close.index.min().date()} .. {close.index.max().date()}")
    print(f"universe.json non-ETF names on disk: {len(cand)}")
    print(f">= {MIN_BARS} bars: {len(n0)} | complete-case panel: {len(panel)} (dropped {dropped})")

    out = build_features(close, open_, panel)
    feats = out["features"]
    feats.to_csv(OUTDIR / "leadlag_features.csv", index=False, float_format="%.6f")
    out["rebalance_log"].to_csv(OUTDIR / "rebalance_log.csv", index=False, float_format="%.6f")
    ic, ic_year = evaluate(out)
    ic.to_csv(OUTDIR / "ic_results.csv", index=False, float_format="%.6f")
    ic_year.to_csv(OUTDIR / "ic_by_year.csv", index=False, float_format="%.6f")

    meta = {
        "hunt_id": "20261221-dh-leadlag",
        "seed": SEED,
        "calendar_start": close.index.min().date().isoformat(),
        "calendar_end": close.index.max().date().isoformat(),
        "universe_json_tickers": int(len(json.loads(UNIVERSE_JSON.read_text())["tickers"])),
        "non_etf_on_disk": len(cand),
        "min_bars_universe": len(n0),
        "analysis_panel": len(panel),
        "complete_case_dropped": dropped,
        "panel_start_required": PANEL_START,
        "corr_window": CORR_WINDOW,
        "ret_window": RET_WINDOW,
        "forward_horizons": list(FWD_HORIZONS),
        "n_shifts": N_SHIFTS,
        "n_rebalances": int(len(out["rebalance_log"])),
        "first_rebalance": out["rebalance_log"]["rebalance_date"].iloc[0],
        "features_rows": int(len(feats)),
        "features_sha256": hashlib.sha256(
            (OUTDIR / "leadlag_features.csv").read_bytes()
        ).hexdigest(),
    }
    (OUTDIR / "run_metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))
    print(ic.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
