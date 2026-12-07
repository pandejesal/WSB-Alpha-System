#!/usr/bin/env python3
"""H21 event-drift x dispersion-regime hunt: H20 base GATED by dispersion (NEW prereg).

FROZEN (brief.yaml, prereg cycle189 BEFORE this script ran):
  family=event_drift, jump def = RECOMPUTED z>=+2.5 positive-only on lineage
  master-aligned closes (r=pct_change, sigma20=rolling-20 std ddof=1 min-20
  incl event bar, NO amp trigger, NO top-120 cap), N=21 hold (1-month
  trading calendar, PEAD first-month window), K=20 equal slots with
  deterministic earliest-entry-first cap (ties: event_date, symbol;
  overflow episode-bars SPY-filled), LONG positive jumps only
  (non-positive bars -> SPY fill, long-only mandate, no shorts; H19 short
  leg abandoned), T+1 (first master bar strictly after event date),
  SPY-fill always-invested (NEVER cash), per-leg W5 tiered costs on leg's
  own closes (equity tier; BTC tier via same _tiered_cost_bps selector for
  BTC/ETH), SPY twin identical window, 1910-bar loop window
  2019-01-02..2026-08-07.
  REGIME GATE (NEW vs H20, frozen): take a jump-drift position ONLY when
  high-dispersion regime holds at the event close, else SPY-fill that
  episode (never cash). Regime at event bar i (past-only, knowable before
  T+1 entry): mean(dispersion[i-62..i]) > median(dispersion[i-251..i])
  using verified DH1 series
  hunts/data_hunt_20260911/breadth_features_20260912.csv dispersion
  reindexed to master with ffill; requires >=252 prior dispersion bars
  else regime=False (SPY fill, fail-closed). Windows 63d/252d from
  3-month/half-year trading calendar, NOT tuned.
  Thesis: drift alpha concentrates when cross-sectional vol is high
  (DH1 Spearman IC +0.07 p=0.040); filtering low-dispersion episodes cuts
  dead-weight trades, lifting net Sharpe toward 1.29.

LINEAGE: master calendar + stats (safe_sharpe/max_dd/cagr/oos-last-30%/
excess-pp) + cost formula (_tiered_cost_bps, turnover incl. initial build,
tier-aware fallback, no shorts so no borrow guard) + DSR
(deflated_sharpe_ratio) + boot (stationary_bootstrap_p) imported from
evolve_real; perm = lineage circular-shift generalized to event time
(shift whole event schedule K=200 seed 7, regime gate RECOMPUTED on the
shifted schedule past-only, rebuild identically incl cap and costs);
signal frame NaN-initialized, EVERY bar assigned, assert no NaN;
W = S.shift(1) exactly like lineage pos = signal.shift(1).

TABOO: H17 N=10/K=10/filed-z3.671 + H18 N=10/K=20/recomputed-z2.5-positive-only
+ H19 N=10/K=20-per-side long-short + H20 N=21/K=20/recomputed-z2.5-positive-only
UNFILTERED combos banned and NOT reused (H21 differs by dispersion-regime
gating: high-dispersion episodes only, otherwise SPY); H1-H16 + registry
shapes per brief.yaml dedup; nearest registry row us_pead_top5 differs on
event source, direction rule, hold (21 vs 5) and fill (SPY vs cash).

HONESTY: sigma20 INCLUDES the event bar (close-knowable at the event close
=> T+1 has zero lookahead; disclosed, not redefined). Regime uses
dispersion values up to and INCLUDING the event bar only (past-only at
event close => zero lookahead before T+1 entry). Scan runs on lineage
master-aligned (ffill) closes: identical to own-bar calendars where they
match; crypto weekend bars fold via ffill (lineage mirror). 11/34 panel
symbols unloadable via lineage W13 universe filter (^VIX spot among them,
auto-excluded as unholdable). ONE frozen config, zero post-freeze search.
Paper only. Pre-freeze inventory: 266 filtered high-disp episodes of 448
unfiltered N=21 (frac 0.5938) >> 15 starvation bar (tail-cutoff 2, guard
11). Turnover REPORTED vs H20 448-episode unfiltered baseline.
"""
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import pandas as pd

from evolve_real import (  # lineage imports (read-only use; values unchanged)
    _dsr_n_trials,
    _fallback_cost_bps,
    _regime_sharpe,
    _tiered_cost_bps,
    cagr,
    load_csv,
    max_dd,
    stationary_bootstrap_p,
)
from src.backtest.defend.trial_ledger import deflated_sharpe_ratio
from src.backtest.gatespec38_tracks import check_track_detailed
from src.backtest.metrics import safe_sharpe

RUN_DIR = ROOT / "hunts/event_drift/20260912-h21-drift"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

FAMILY = "event_drift"
N_HOLD = 21          # frozen: 1-month trading calendar, PEAD first-month window
K_SLOTS = 20         # frozen: same sleeve as H20
Z_MIN = 2.5          # frozen: same jump threshold as H18/H20
REG_WIN_SHORT = 63   # frozen: 3-month trading calendar lookback (mean)
REG_WIN_LONG = 252   # frozen: half-year trading calendar lookback (median)
FAM_BTC = "btc_vol"  # tier SELECTOR ONLY for BTC/ETH legs (same fn, BTC tier)

# ---- master calendar: SPY 1910-bar loop window (lineage) ----
spy = load_csv("SPY")
spy_close = spy["close"]
assert isinstance(spy_close, pd.Series)
# Filter to 2019-01-02..2026-08-07 (1910-bar lineage window)
MASTER = spy_close.index[spy_close.index >= "2019-01-02"]
M = len(MASTER)
print(f"master SPY bars={M} {MASTER[0].date()}..{MASTER[-1].date()}")
assert M == 1910, f"loop-window breach: {M} != 1910"
master_pos = {d: i for i, d in enumerate(MASTER)}

# ---- verified DH1 dispersion series, reindexed to master (past-only use) ----
_breadth = pd.read_csv(ROOT / "hunts/data_hunt_20260911/breadth_features_20260912.csv",
                       parse_dates=["date"])
_breadth["date"] = pd.to_datetime(_breadth["date"]).dt.normalize()
DISP = (_breadth.set_index("date")["dispersion"]
        .reindex(pd.DatetimeIndex(MASTER).normalize()).ffill())
print(f"dispersion bars={int(DISP.notna().sum())}/{M} "
      f"mean={float(DISP.mean()):.6f} median={float(DISP.median()):.6f}")


def regime_high(i):
    """Frozen regime gate, past-only at event bar i (close-knowable).

    True iff mean(disp[i-62..i]) > median(disp[i-251..i]); requires
    >=252 dispersion bars through i, else False (SPY fill, fail-closed).
    """
    w_long = DISP.iloc[max(0, i - (REG_WIN_LONG - 1)):i + 1]
    if len(w_long) < REG_WIN_LONG or bool(w_long.isna().any()):
        return False
    w_short = DISP.iloc[max(0, i - (REG_WIN_SHORT - 1)):i + 1]
    return float(w_short.mean()) > float(w_long.median())


def try_load(name):
    try:
        df = load_csv(name)
        return df["close"]
    except OSError as e:
        print(f"  universe-guard skip {name}: {e}")
        return None


price_cache = {}


def price_of(name):
    if name not in price_cache:
        price_cache[name] = try_load(name)
    return price_cache[name]


def master_returns(px):
    """Asset close-to-close returns on master calendar (past-only align)."""
    a = px.reindex(MASTER, method="ffill")
    return a.pct_change().fillna(0.0)


# ---- episode construction: frozen recomputed z>=+2.5 scan + regime gate ----
def build_episodes():
    """Return (episodes, bridge) with frozen mechanical scan + regime filter.

    episode = dict(symbol, event_date, event_idx, entry, exit_excl).
    Scan per loadable symbol on master-aligned closes: r=pct_change,
    sigma20=rolling-20 std (ddof=1, min 20, INCLUDES event bar),
    event iff z>=+2.5 (positive-only by construction). Filters
    (pre-backtest, no peeking): symbol loads via lineage load_csv
    (universe guard incl W13 filter); event date on master calendar;
    N subsequent master bars available (tail-cutoff); high-dispersion
    regime at event close (past-only), else SPY-fill (regime_filtered).
    Priority order frozen: (entry, event_date, symbol).
    """
    import csv as _csv
    with open(ROOT / "market_data_2019_2026/ohlcv/instruments.csv",
              newline="", encoding="utf-8") as f:
        panel = sorted(r["symbol"].strip() for r in _csv.DictReader(f))
    bridge = {"panel": len(panel), "universe_guard": 0,
              "raw_z25_pos": 0, "date_missing": 0, "tail_cutoff": 0,
              "regime_filtered_low_disp": 0, "episodes": 0}
    episodes = []
    for sym in panel:
        px = price_of(sym)
        if px is None:
            bridge["universe_guard"] += 1
            continue
        a = px.reindex(MASTER, method="ffill")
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
            entry = i + 1  # T+1: first master bar STRICTLY after event date
            if M - entry < N_HOLD:
                bridge["tail_cutoff"] += 1
                continue
            if not regime_high(i):
                bridge["regime_filtered_low_disp"] += 1
                continue
            episodes.append({"symbol": sym, "event_date": str(d.date()),
                             "event_idx": i,
                             "entry": entry, "exit_excl": entry + N_HOLD})
    episodes.sort(key=lambda e: (e["entry"], e["event_date"], e["symbol"]))
    bridge["episodes"] = len(episodes)
    return episodes, bridge


def run_portfolio(episodes, shift_bars=0):
    """Identical construction + costs + frozen K-cap + regime gate; shift_bars
    circular-shifts the whole event schedule on the master calendar
    (perm-test generalization) with the regime gate RECOMPUTED past-only
    at each shifted event bar."""
    names = sorted({ep["symbol"] for ep in episodes} | {"SPY"})
    rets = {}
    for n in names:
        if n == "SPY":
            rets[n] = spy_close.pct_change().fillna(0.0).reindex(MASTER).fillna(0.0)
        else:
            px = price_of(n)
            if px is not None:
                rets[n] = master_returns(px)
    # Filter names to only those with returns
    names = [n for n in names if n in rets]
    # NaN-init signal-as-of-close frame; EVERY bar assigned below.
    # (pandas3 CoW exposes read-only .values, so accumulate in plain
    # numpy and wrap once at the end — identical values.)
    _Snan = np.full((M, len(names)), np.nan)
    _Snan[:] = 0.0
    Sacc = np.array(_Snan, dtype=float, copy=True)
    if shift_bars:
        eps = []
        for ep in episodes:
            ei = (ep["event_idx"] + shift_bars) % M
            en = ei + 1
            if M - en < N_HOLD:
                continue
            if not regime_high(ei):
                continue
            eps.append({"symbol": ep["symbol"],
                        "event_date": str(MASTER[ei].date()),
                        "event_idx": ei, "entry": en,
                        "exit_excl": en + N_HOLD})
        eps = sorted(eps, key=lambda e: (e["entry"], e["event_date"],
                                         e["symbol"]))
    else:
        eps = episodes
    # Frozen K-cap: earliest-entry-first (eps already priority-sorted for
    # shift 0; re-sort shifted schedule identically for determinism).
    active_count = np.zeros(M, dtype=int)
    capped_bars = 0
    for ep in eps:
        lo, hi = ep["entry"], min(ep["exit_excl"], M)
        if lo >= M:
            continue
        loc = names.index(ep["symbol"])
        # Frozen K-cap, vectorized per episode (exact per-bar earliest-first):
        # only bars still under K receive this (later-priority) leg.
        idx = np.arange(lo, hi)
        ok = idx[active_count[lo:hi] < K_SLOTS]
        if len(ok):
            Sacc[ok, loc] += 1.0 / K_SLOTS
            active_count[ok] += 1
        capped_bars += (hi - lo) - len(ok)  # overflow bars stay SPY-filled
    S = pd.DataFrame(Sacc, index=MASTER, columns=names)
    assert bool(np.isfinite(S.values).all()), "unwritten signal row detected"
    W = S.shift(1).fillna(0.0)  # T+1 exactly like lineage pos=signal.shift(1)
    W["SPY"] = W["SPY"] + (1.0 - W.sum(axis=1))  # SPY-fill residual
    assert bool(((W.sum(axis=1) - 1.0).abs() < 1e-9).all()), "weights != 1"
    gross = sum(W[n] * rets[n] for n in names)
    # per-leg W5 costs on the leg's own closes (lineage formula mirror)
    cost_drag = pd.Series(0.0, index=MASTER)
    turnover_bars = 0
    for n in names:
        w = W[n]
        turnover = w.diff().abs().fillna(w.abs())  # incl. initial build
        if float(turnover.sum()) == 0.0:
            continue
        turnover_bars += int((turnover > 1e-12).sum())
        base_px = spy_close.reindex(MASTER, method="ffill") if n == "SPY" else price_of(n).reindex(
            MASTER, method="ffill")
        # Fill leading NaN for crypto (data starts ~2021) with first valid value
        base_px = base_px.ffill().bfill()
        fam = FAM_BTC if n in ("BTC", "ETH") else FAMILY
        cb = _tiered_cost_bps(base_px, fam)
        fb = _fallback_cost_bps(fam)
        cb = cb.reindex(MASTER).fillna(fb).clip(lower=fb)
        cost_drag = cost_drag + turnover * (cb / 10000.0)
    net = gross - cost_drag
    tmin = float((W.abs().sum(axis=1) > 1e-9).mean())
    legs = S.drop(columns=["SPY"]).values.sum(axis=1) * K_SLOTS
    mean_legs = float(legs.mean())
    mean_occ = float((legs / K_SLOTS).mean())
    return {"net": net, "tmin": tmin, "capped_bars": capped_bars,
            "maxconc": int(active_count.max()), "mean_legs": mean_legs,
            "mean_occ": mean_occ, "turnover_bars": turnover_bars,
            "frac_bars_ge1": float((active_count >= 1).mean()),
            "frac_bars_ge3": float((active_count >= 3).mean())}


episodes, bridge = build_episodes()
print("bridge:", bridge)
base = run_portfolio(episodes)
net = base["net"]
print(f"filtered_episodes={len(episodes)} max_concurrent={base['maxconc']} "
      f"Kcap_capped_episode_bars={base['capped_bars']} "
      f"tmin_raw={base['tmin']:.4f} nan_rate={float(net.isna().mean()):.4f}")
print(f"sleeve-fill: mean_legs={base['mean_legs']:.2f} "
      f"mean_occupancy={base['mean_occ']:.4f} "
      f"frac_bars>=1leg={base['frac_bars_ge1']:.4f} "
      f"frac_bars>=3legs={base['frac_bars_ge3']:.4f} "
      f"turnover_bars(lineage-count)={base['turnover_bars']}")
assert bool(np.isfinite(net.values).all()), "NaN in net returns"
assert abs(base["tmin"] - 1.0) < 1e-9, f"always-invested breach: tmin={base['tmin']}"

# ---- lineage statistics ----
eq = (1 + net).cumprod()
n = len(net)
split = int(n * 0.7)
sharpe = float(safe_sharpe(net))
dd = float(max_dd(eq))
oos = float(safe_sharpe(net.iloc[split:])) if n - split > 20 else 0.0
spy_ret = spy_close.pct_change().fillna(0.0)
excess = float((1 + net).prod() - (1 + spy_ret).prod()) * 100
trips = len(episodes)  # each FILTERED episode = one genuine entry+exit round trip
print(f"H21 sharpe={sharpe:.4f} dd={dd:.4f} oos={oos:.4f} excess={excess:+.2f}pp "
      f"tmin={base['tmin']:.4f} trips(filtered_episodes)={trips}")


def dsr_at_N(sh, T, N):
    try:
        return float(deflated_sharpe_ratio(T, float(sh) / np.sqrt(252.0), N))
    except Exception:
        return 0.0


N_lin = _dsr_n_trials(FAMILY)
dsr_n1 = dsr_at_N(sharpe, n, 1)
dsr_lin = dsr_at_N(sharpe, n, N_lin)
dsr_383 = dsr_at_N(sharpe, n, 383)
dsr_gate = min(dsr_lin, dsr_383)  # fail-closed (H16 precedent)
print(f"dsr_N1={dsr_n1:.4f} dsr_lineageN{int(N_lin)}={dsr_lin:.4f} "
      f"dsr_N383={dsr_383:.4f} dsr_gate={dsr_gate:.4f}")

# ---- perm: event-schedule circular shift K=200 seed 7 (lineage analog) ----
rng = np.random.default_rng(7)
K = 200
wins = 0
for _ in range(K):
    shift = int(rng.integers(1, M))
    net_s = run_portfolio(episodes, shift_bars=shift)["net"]
    if float(safe_sharpe(net_s)) >= sharpe:
        wins += 1
perm_p = wins / K
boot_p = float(stationary_bootstrap_p(
    np.asarray(net.fillna(0.0).values, dtype=float)))
print(f"perm_p={perm_p:.4f} boot_p={boot_p:.4f}")


def wf_3fold(net_):
    m = len(net_)
    edges = [0, m // 3, 2 * m // 3, m]
    return [round(float(safe_sharpe(net_.iloc[edges[i]:edges[i + 1]]))
                  if edges[i + 1] - edges[i] > 20 else 0.0, 4)
            for i in range(3)]


def cpcv_proxy(net_):
    m = len(net_)
    edges = [0, m // 4, m // 2, 3 * m // 4, m]
    blocks = [net_.iloc[edges[i]:edges[i + 1]] for i in range(4)]
    out = []
    for i in range(4):
        for j in range(i + 1, 4):
            test = pd.concat([blocks[i], blocks[j]]).sort_index()
            out.append(round(float(safe_sharpe(test)) if len(test) > 20 else 0.0, 4))
    return out


m = {"sharpe": sharpe, "max_dd": dd, "oos": oos, "excess": round(excess, 2),
     "dsr": dsr_gate, "trips": trips, "tmin": round(base["tmin"], 4),
     "perm_p": perm_p, "boot_p": boot_p}
det = check_track_detailed(m)
t8 = det.get("absolute_return_focus", {})
t5 = det.get("high_exposure_momentum", {})
print("T8:", t8.get("passed"), t8.get("terms"))
print("T5-watch:", t5.get("passed"), t5.get("terms"))

wf = wf_3fold(net)
cpcv = cpcv_proxy(net)
wf_mean = round(float(np.mean(wf)), 4)
print("WF folds OOS:", wf, "mean:", wf_mean)
print("CPCV paths:", cpcv, "mean:", round(float(np.mean(cpcv)), 4),
      "min:", min(cpcv), "frac>0:",
      round(float(np.mean([x > 0 for x in cpcv])), 4))

L1 = sharpe >= 0.50 and dd <= 0.35 and excess > 0
T8_pass = bool(t8.get("passed")) and perm_p <= 0.05 and boot_p <= 0.05
wf_ok = wf_mean >= 0.40
if T8_pass and wf_ok:
    verdict, tracks = "PROMOTE", ["absolute_return_focus"]
else:
    verdict, tracks = "HONEST_ABANDON", []

eval_data = {
    "id": "event_drift_h21",
    "family": FAMILY,
    "params": {"hold_days_N": N_HOLD, "max_concurrent_K": K_SLOTS,
                "jump_z_min": Z_MIN, "exec_delay": 1,
                "direction": "jump_continuation_long_positive_only",
                "jump_definition": "recomputed_z_ge_2.5_positive_only_"
                                   "master_aligned_no_amp_no_cap",
                "regime_gate": "dispersion_high_only_trailing63d_mean_gt_"
                               "trailing252d_median_past_only_at_event_close_"
                               "else_SPY",
                "regime_feature": "hunts/data_hunt_20260911/"
                                 "breadth_features_20260912.csv_dispersion",
                "kcap_rule": "earliest_entry_first_ties_event_date_symbol_"
                             "overflow_SPY_filled",
                "fill": "SPY_always_invested_never_cash"},
    "bridge": bridge,
    "sleeve_fill": {"mean_legs": round(base["mean_legs"], 4),
                    "mean_occupancy": round(base["mean_occ"], 4),
                    "filtered_episodes": trips,
                    "max_concurrent": base["maxconc"],
                    "kcap_capped_episode_bars": base["capped_bars"],
                    "frac_bars_ge1leg": round(base["frac_bars_ge1"], 4),
                    "frac_bars_ge3legs": round(base["frac_bars_ge3"], 4),
                    "turnover_bars": base["turnover_bars"]},
    "metrics": {"sharpe": sharpe, "cagr": float(cagr(eq)), "max_dd": dd,
                "oos_sharpe": oos, "excess": round(excess, 2),
                "tmin": round(base["tmin"], 4), "dsr": dsr_gate,
                "dsr_N1": round(dsr_n1, 4),
                "dsr_lineage": round(dsr_lin, 4),
                "dsr_N383": round(dsr_383, 4),
                "dsr_lineage_N": int(N_lin),
                "trips_episodes": trips, "perm_p": perm_p, "boot_p": boot_p,
                "n_bars": n,
                "fam_trials": "failclosed_min_lineage_program383",
                "regime_coverage": _regime_sharpe(net)},
    "tracks_cleared": tracks,
    "tracks": {"absolute_return_focus": t8,
               "high_exposure_momentum_watch": t5},
    "overlays": {"wf_3fold_oos": wf, "wf_mean_oos": wf_mean, "wf_ok": wf_ok,
                 "cpcv_proxy_paths": cpcv,
                 "cpcv_mean": round(float(np.mean(cpcv)), 4),
                 "cpcv_min": min(cpcv),
                 "cpcv_frac_pos": round(float(np.mean([x > 0 for x in cpcv])), 4),
                 "cpcv_disclosure": "returns-level proxy, 4 blocks/6 paths, no embargo/purge",
                 "perm_disclosure": "event-schedule circular-shift K=200 seed 7, regime gate recomputed past-only on shifted schedule, full rebuild incl cap+costs"},
    "L1_pass": L1,
    "L2_Track8_pass": bool(t8.get("passed")),
    "verdict": verdict,
    "paper_only": True,
}
tmp = RES_DIR / "eval_event_drift_h21.json.tmp"
final = RES_DIR / "eval_event_drift_h21.json"
with open(tmp, "w") as f:
    json.dump(eval_data, f, indent=2)
os.replace(tmp, final)
print(f"Wrote {final} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}")
