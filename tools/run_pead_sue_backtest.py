"""Frozen cycle219 PEAD-SUE backtest + strict-2026-09-22 gates.

Implements docs/data/cycle219_prereg_pead_sue_wide_v1.md with the deviations
listed in DEVIATIONS (stamped into the eval JSON framework_version; see
hunts/pead_sue/20261211-h34-pead/DEVIATIONS.md):
primary cell hold=20d/top5, W5 tiered costs (src.backtest.costs), event-calendar
circular-shift permutation (K=200, seed 7), stationary bootstrap, DSR (N=4),
rolling WF + CPCV-lite, cost sensitivity 0.5x/2.0x, expanding quintile kill-check.
CPCV here restricts entries to test blocks (21-bar boundary purge) and is
documented as signal-level-lite in the eval JSON. Paper only; writes eval JSON,
never trades.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from src.backtest.costs import tiered_cost_bps
from src.backtest.metrics import safe_sharpe

PANEL_DIR = ROOT / "market_data_2019_2026" / "ohlcv"
PANEL_START, PANEL_END = "2019-01-02", "2026-08-07"
SEED = 7

# Known deviations from the frozen prereg, stamped into the eval JSON so the
# artifact never claims exact compliance.
DEVIATIONS = [
    "CPCV-lite: signal-level test-block interiors with 21-bar boundary purge, not full path-level CPCV",
    ("walk-forward is an inline rolling 63-bar fold loop after 252 train + 21 purge "
     "(no embargo, no per-window fit); the prereg's src/backtest/walk_forward_engine.py "
     "WalkForwardValidator is NOT wired"),
    "split handling is v1 discontinuity-drop, not the full point-in-time split-factor table",
    ("permutation offsets are drawn from arange(21, n_days-21) i.e. 21..1888 sessions, "
     "while the prereg text states [21, 1889]"),
]


def load_close(ticker: str) -> pd.Series | None:
    p = PANEL_DIR / f"{ticker}.csv"
    if not p.exists():
        return None
    df = pd.read_csv(p)
    date_col = "date" if "date" in df.columns else df.columns[0]
    close_col = next((c for c in df.columns if str(c).lower() == "close"), None)
    if close_col is None:
        return None
    s = df.set_index(pd.to_datetime(df[date_col]))[close_col].sort_index()
    return s.loc[PANEL_START:PANEL_END]


def build_matrices(tickers: list[str]):
    spy = load_close("SPY")
    if spy is None:
        raise ValueError("SPY panel file missing")
    dates = spy.index
    closes, kept, dropped = {}, [], []
    spy_cost = tiered_cost_bps(spy, "SPY") / 1e4
    for t in tickers:
        s = load_close(t)
        if s is None:
            dropped.append((t, "missing file"))
            continue
        s = s.reindex(dates)
        if s.isna().any():
            dropped.append((t, f"NaN bars={int(s.isna().sum())}"))
            continue
        closes[t] = s
        kept.append(t)
    close_m = pd.DataFrame(closes).reindex(dates)
    rets = close_m.pct_change().fillna(0.0)
    cost_m = pd.DataFrame({t: tiered_cost_bps(close_m[t], t) / 1e4 for t in close_m.columns})
    spy_rets = spy.pct_change().fillna(0.0)
    spy_net = spy_rets.copy()
    spy_net.iloc[0] -= float(spy_cost.iloc[0])
    spy_net.iloc[-1] -= float(spy_cost.iloc[-1])
    return dates, close_m, rets.to_numpy(), cost_m.to_numpy(), spy, spy_net, kept, dropped


def entry_index(dates: pd.DatetimeIndex, accepted: str) -> int:
    acc_date = pd.Timestamp(accepted).normalize()
    return int(dates.searchsorted(acc_date, side="right"))


def shifted_events(events: list[dict], offset: int, n_days: int) -> list[dict]:
    """Circularly shift the whole event calendar by one common offset.

    Every event keeps its ticker and SUE and moves ``offset`` trading sessions
    (wrapping), so per-event structure and relative spacing are preserved.
    This is the prereg ``block_circular_event_calendar_shift``; rolling the
    return vector is explicitly banned.
    """
    return [{**ev, "entry_idx": (int(ev["entry_idx"]) + offset) % n_days} for ev in events]


def permutation_pvalue(events: list[dict], build_cell, R: np.ndarray, C: np.ndarray,
                       observed_sharpe: float, n_days: int,
                       n_perm: int = 200, seed: int = SEED) -> tuple[float, np.ndarray]:
    """Event-calendar circular-shift permutation test (frozen seed/draw).

    ``build_cell`` receives a shifted calendar and must return weights using
    the FIXED return/cost/close matrices. Offsets are drawn uniformly without
    replacement from ``[21, n_days - 21)`` exactly as frozen.
    """
    rng = np.random.default_rng(seed)
    offsets = rng.choice(np.arange(21, n_days - 21), size=n_perm, replace=False)
    wins = 0
    for offset in offsets:
        weights = build_cell(shifted_events(events, int(offset), n_days))
        sharpe = float(safe_sharpe(pd.Series(net_returns(weights, R, C))))
        if sharpe >= observed_sharpe:
            wins += 1
    return wins / n_perm, offsets


def universe_sha256(panel_tickers: list[str]) -> str:
    """SHA-256 of the sorted eligible panel ticker list (canonical JSON array)."""
    return hashlib.sha256(json.dumps(sorted(panel_tickers)).encode("utf-8")).hexdigest()


def build_weights(n_days: int, n_assets: int, events_by_entry: dict[int, list[tuple[float, int]]],
                  hold: int, slots: int, price_ok: dict[int, bool],
                  entry_allowed=None) -> np.ndarray:
    """W[d, asset] = weight earning return on day d (entered close d-1 .. exit close)."""
    W = np.zeros((n_days, n_assets))
    weight = 1.0 / slots
    active: list[tuple[int, int]] = []  # (asset_col, exit_idx)
    for d in range(n_days):
        active = [(c, x) for c, x in active if x > d]
        if d not in events_by_entry:
            continue
        if entry_allowed is not None and not entry_allowed(d):
            continue
        held = {c for c, _ in active}
        ranked = sorted(events_by_entry[d], key=lambda z: (-z[0], z[1]))
        for _sue, col in ranked:
            if len(active) >= slots or col in held:
                continue
            exit_idx = d + hold
            if exit_idx >= n_days or not price_ok.get(d, False):
                continue
            W[d + 1: exit_idx + 1, col] = weight
            active.append((col, exit_idx))
            held.add(col)
    return W


def net_returns(W: np.ndarray, R: np.ndarray, C: np.ndarray, cost_mult: float = 1.0) -> np.ndarray:
    gross = (W * R).sum(axis=1)
    turnover = np.abs(np.diff(W, axis=0, prepend=np.zeros((1, W.shape[1]))))
    return gross - (turnover * C).sum(axis=1) * cost_mult


def hac_tstat(x: np.ndarray, lag: int = 21) -> float:
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 10:
        return 0.0
    mu = x.mean()
    e = x - mu
    var = float(e @ e) / n
    for k in range(1, lag + 1):
        w = 1.0 - k / (lag + 1)
        var += 2.0 * w * float(e[k:] @ e[:-k]) / n
    se = math_sqrt(var / n) if var > 0 else 0.0
    return float(mu / se) if se > 0 else 0.0


def math_sqrt(v: float) -> float:
    return float(np.sqrt(v)) if v > 0 else 0.0


def max_dd_positive(net: np.ndarray) -> float:
    eq = np.cumprod(1.0 + net)
    peak = np.maximum.accumulate(eq)
    return float(np.max((peak - eq) / np.maximum(peak, 1e-12))) if len(eq) else 0.0


def metrics_of(net: np.ndarray, spy_net: np.ndarray, trips: int) -> dict:
    n = len(net)
    cum = float(np.prod(1.0 + net) - 1.0)
    cum_spy = float(np.prod(1.0 + spy_net) - 1.0)
    oos = net[-573:] if n >= 573 else net
    return {
        "sharpe": float(safe_sharpe(pd.Series(net))),
        "cagr": float((1.0 + cum) ** (252 / n) - 1.0) if n and cum > -1 else 0.0,
        "max_dd": max_dd_positive(net),
        "oos": float(safe_sharpe(pd.Series(oos))),
        "oos_tstat": hac_tstat(oos, lag=21),
        "trips": int(trips),
        "excess": round((cum - cum_spy) * 100.0, 2),
        "cum_return": cum,
        "cum_spy": cum_spy,
    }


def count_entries(W: np.ndarray) -> int:
    prev = np.vstack([np.zeros((1, W.shape[1])), W[:-1]])
    starts = (W > 0) & (prev <= 0)
    return int(starts.sum())


def quintile_check(events: list[dict], close_m: pd.DataFrame, spy: pd.Series, dates) -> dict:
    rows = []
    spy_vals = spy.to_numpy()
    close_vals = {t: close_m[t].to_numpy() for t in close_m.columns}
    dated = sorted(events, key=lambda e: e["accepted"])
    for i, ev in enumerate(dated):
        if i < 40 or ev["entry_idx"] + 20 >= len(dates):
            continue
        priors = [e["sue"] for e in dated[:i] if e["sue"] is not None]
        if len(priors) < 40:
            continue
        rank = float(np.mean([p <= ev["sue"] for p in priors]))  # expanding percentile
        quintile = min(int(rank * 5), 4)
        a, b = ev["entry_idx"], ev["entry_idx"] + 20
        fwd = close_vals[ev["ticker"]][b] / close_vals[ev["ticker"]][a] - 1.0
        bench = spy_vals[b] / spy_vals[a] - 1.0
        rows.append((quintile, float(fwd - bench)))
    if len(rows) < 40:
        return {"pass": False, "reason": f"only {len(rows)} quintile-eligible events"}
    df = pd.DataFrame(rows, columns=["q", "excess"])
    means = df.groupby("q")["excess"].mean()
    spear = float(means.corr(pd.Series(means.index, dtype=float), method="spearman"))
    spread = float(means.get(4, 0.0) - means.get(0, 0.0))
    return {"pass": bool(spread > 0 and spear >= 0.8), "q5_q1": spread, "spearman": spear,
            "quintile_means": {str(k): float(v) for k, v in means.items()}, "n_events": len(rows)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--events", type=Path,
                    default=ROOT / "hunts" / "pead_sue" / "20261211-h34-pead" / "results" / "event_table.csv")
    ap.add_argument("--out", type=Path,
                    default=ROOT / "hunts" / "pead_sue" / "20261211-h34-pead" / "results" / "eval_pead_sue_h34.json")
    args = ap.parse_args()

    ev_df = pd.read_csv(args.events)
    ev_df = ev_df[ev_df["sue"].notna()].copy()
    tickers_panel = json.loads((ROOT / "config" / "universe.json").read_text(encoding="utf-8")).get("tickers", [])
    panel_tickers = sorted({str(t).upper() for t in tickers_panel} - {"QQQ", "GLD", "TLT", "AGG", "SPY"})
    dates, close_m, R, C, spy, spy_net_s, kept, dropped = build_matrices(panel_tickers)
    print(f"panel bars={len(dates)} kept={len(kept)} dropped={len(dropped)}", flush=True)
    col_of = {t: i for i, t in enumerate(close_m.columns)}
    spy_net = spy_net_s.to_numpy()

    ev_df["entry_idx"] = [entry_index(dates, a) for a in ev_df["accepted"]]
    ev_df = ev_df[ev_df["ticker"].isin(col_of) & (ev_df["entry_idx"] >= 0) & (ev_df["entry_idx"] < len(dates))]
    events = ev_df.to_dict("records")
    for ev in events:
        ev["entry_idx"] = int(ev["entry_idx"])
        ev["sue"] = float(ev["sue"])

    # (per-entry grouping is built inline in build_for_cell below)

    def build_for_cell(hold: int, slots: int, CloseM, entry_allowed=None, event_calendar=None):
        by: dict[int, list[tuple[float, int]]] = {}
        for ev in (events if event_calendar is None else event_calendar):
            ei = ev["entry_idx"]
            if ei + hold >= len(dates):
                continue
            by.setdefault(ei, []).append((ev["sue"], col_of[ev["ticker"]]))
        # price_ok keyed by entry session is wrong per-ticker; enforce inside loop instead:
        W = np.zeros((len(dates), CloseM.shape[1]))
        weight = 1.0 / slots
        active: list[tuple[int, int]] = []
        for d in range(len(dates)):
            active = [(c, x) for c, x in active if x > d]
            if d not in by or (entry_allowed is not None and not entry_allowed(d)):
                continue
            held = {c for c, _ in active}
            for _sue, col in sorted(by[d], key=lambda z: (-z[0], z[1])):
                if len(active) >= slots or col in held:
                    continue
                if CloseM[d, col] < 5.0:
                    continue
                exit_idx = d + hold
                if exit_idx >= len(dates):
                    continue
                W[d + 1: exit_idx + 1, col] = weight
                active.append((col, exit_idx))
                held.add(col)
        return W

    close_np = close_m.to_numpy()
    grid = {}
    for hold, slots in [(20, 5), (10, 5), (20, 10), (10, 10)]:
        W = build_for_cell(hold, slots, close_np)
        net = net_returns(W, R, C, 1.0)
        grid[f"hold{hold}_top{slots}"] = metrics_of(net, spy_net, count_entries(W))
    primary_net_W = build_for_cell(20, 5, close_np)
    primary_net = net_returns(primary_net_W, R, C, 1.0)
    trips = count_entries(primary_net_W)
    m = metrics_of(primary_net, spy_net, trips)
    print("primary:", m, flush=True)

    # DSR (N=4 frozen cells) + stationary bootstrap
    from src.backtest.defend.trial_ledger import (
        deflated_sharpe_ratio as _dsr,
    )
    dsr = float(_dsr(len(primary_net), m["sharpe"] / np.sqrt(252.0), 4))
    import evolve_real
    boot_p = float(evolve_real.stationary_bootstrap_p(np.asarray(primary_net, dtype=float)))

    # Permutation: circular shifts of the ENTIRE EVENT CALENDAR. Returns,
    # costs and closes stay fixed; each shifted calendar is rebuilt through
    # the same cell code path. Rolling the return vector is prereg-banned.
    perm_p, _perm_offsets = permutation_pvalue(
        events,
        lambda calendar: build_for_cell(20, 5, close_np, event_calendar=calendar),
        R, C, m["sharpe"], len(dates))
    print(f"perm_p={perm_p} boot_p={boot_p} dsr={dsr}", flush=True)

    # Walk-forward: rolling 63-bar folds after 252 train + 21 purge
    fold_sharpes = []
    start = 252 + 21
    while start + 63 <= len(dates):
        allowed = lambda d, s=start: s <= d < s + 63
        Wf = build_for_cell(20, 5, close_np, entry_allowed=allowed)
        fold_net = net_returns(Wf, R, C, 1.0)[start:start + 63]
        fold_sharpes.append(float(safe_sharpe(pd.Series(fold_net))))
        start += 63
    fold_sharpes_arr = np.array(fold_sharpes, dtype=float)
    wf_avg = float(fold_sharpes_arr.mean()) if len(fold_sharpes_arr) else 0.0
    wf_cons = float(fold_sharpes_arr.std(ddof=1) / abs(wf_avg)) if len(fold_sharpes_arr) > 1 and wf_avg != 0 else float("inf")
    wf_pos_frac = float(np.mean(fold_sharpes_arr > 0)) if len(fold_sharpes_arr) else 0.0
    wf_pass = bool(len(fold_sharpes_arr) >= 3 and wf_avg >= 0.40 and wf_cons < 1.50 and wf_pos_frac >= 0.6667)

    # CPCV-lite: 5 groups x choose-2 test blocks, entries in test interiors (21-bar boundary purge)
    blocks = np.array_split(np.arange(len(dates)), 5)
    block_id = np.empty(len(dates), dtype=int)
    for bi, b in enumerate(blocks):
        block_id[b] = bi

    def cpcv_allowed(test_blocks: set[int]):
        interior: set[int] = set()
        for bi in test_blocks:
            b = blocks[bi]
            if len(b) > 42:
                interior.update(int(x) for x in b[21:-21])
        return lambda d: d in interior

    cpcv_sharpes = []
    for combo in itertools.combinations(range(5), 2):
        Wc = build_for_cell(20, 5, close_np, entry_allowed=cpcv_allowed(set(combo)))
        net_c = net_returns(Wc, R, C, 1.0)
        mask = np.isin(block_id, list(combo))
        cpcv_sharpes.append(float(safe_sharpe(pd.Series(net_c[mask]))))
    cpcv_sharpes_arr = np.array(cpcv_sharpes, dtype=float)
    cpcv_pos = int((cpcv_sharpes_arr > 0).sum())
    cpcv_mean = float(cpcv_sharpes_arr.mean()) if len(cpcv_sharpes_arr) else 0.0
    cpcv_pass = bool(cpcv_pos >= 7 and cpcv_mean >= 0.30)

    quint = quintile_check(events, close_m, spy, dates)
    sens = {}
    for mult in (0.5, 2.0):
        sens[str(mult)] = metrics_of(net_returns(primary_net_W, R, C, mult), spy_net, trips)

    gates = {
        "G1_sharpe>=0.80": m["sharpe"] >= 0.80,
        "G2_maxDD<=0.35": m["max_dd"] <= 0.35,
        "G3_oos_tstat>=3.0": m["oos_tstat"] >= 3.0,
        "G4_perm_p<=0.05": perm_p <= 0.05,
        "G4_boot_p<=0.05": boot_p <= 0.05,
        "G5_WF": wf_pass,
        "G5_CPCV": cpcv_pass,
        "G6_excess>0": m["excess"] > 0,
        "G7_decay_adj>=0.50": (m["sharpe"] * 0.45) >= 0.50,
        "DSR>=0.90": dsr >= 0.90,
        "trips>=10": trips >= 10,
        "quintile_monotone": bool(quint.get("pass")),
        "cost2x_excess>0": sens["2.0"]["excess"] > 0,
    }
    verdict = "PASS" if all(gates.values()) else "HONEST_ABANDON"
    reasons = [k for k, v in gates.items() if not v]
    try:
        code_version = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                      text=True, timeout=30, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        code_version = "unknown"
    build_summary = {}
    bs_path = args.events.parent / "build_summary.json"
    if bs_path.exists():
        build_summary = json.loads(bs_path.read_text(encoding="utf-8"))

    out = {
        "id": "pead_sue_wide_v1",
        "family": "pead_sue_wide_v1",
        "cycle": 219,
        "paper_only": True,
        "metrics": {**m, "boot_p": boot_p, "perm_p": perm_p, "dsr": dsr, "dsr_N": 4,
                    "wf_status": "PASSED" if wf_pass else "FAILED", "wf_consistency": wf_cons},
        "wf": {"status": "PASSED" if wf_pass else "FAILED", "average_metric": wf_avg,
               "consistency_score": wf_cons, "windows_tested": len(fold_sharpes_arr),
               "positive_windows": int((fold_sharpes_arr > 0).sum()), "positive_frac": wf_pos_frac},
        "cpcv": {"positive_paths": cpcv_pos, "mean_test_sharpe": cpcv_mean, "paths": len(cpcv_sharpes_arr),
                 "note": "signal-level-lite: entries restricted to test-block interiors with 21-bar boundary purge; returns on test days only"},
        "quintile_check": quint,
        "cost_sensitivity": sens,
        "grid_cells": grid,
        "gates": gates,
        "verdict": verdict,
        "abandon_reasons": reasons,
        "panel": {"bars": len(dates), "kept_tickers": kept, "dropped": dropped},
        "event_table_sha256": build_summary.get("event_table_sha256"),
        "cik_map_sha256": build_summary.get("cik_map_sha256"),
        "universe_hash": universe_sha256(panel_tickers),
        "universe_hash_scheme": ("sha256(json.dumps(sorted(upper panel tickers))) over "
                                 "config/universe.json minus QQQ/GLD/TLT/AGG/SPY; build_summary.json "
                                 "predates this field, so it is stamped at eval time"),
        "code_version": code_version,
        "framework_version": "strict-2026-09-22 (custom runner, NOT exact compliance; deviations: "
                             + "; ".join(DEVIATIONS) + ")",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"VERDICT {verdict} reasons={reasons}")
    print(f"eval -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
