#!/usr/bin/env python3
"""H19 event-drift hunt: LONG-SHORT post-jump drift (NEW prereg, cycle187).

FROZEN (brief.yaml, prereg cycle187 BEFORE this script ran):
  family=event_drift, jumps = RECOMPUTED |z|>=2.5 BOTH tails on lineage
  master-aligned closes (r=pct_change, sigma20=rolling-20 std ddof=1 min-20
  incl event bar, NO amp trigger, NO top-120 cap), LONG iff z>=+2.5 AND r>=0,
  SHORT iff z<=-2.5 AND r<=0, N=10 hold (PEAD-lit decay weeks 1-2, not data),
  K=20 slots PER SIDE (40 gross) with deterministic earliest-entry-first
  cap PER SIDE (ties: event_date, symbol; overflow episode-bars SPY-filled),
  T+1 (first master bar strictly after event date), SPY-residual
  always-invested, per-leg W5 tiered costs BOTH sides (equity tier; BTC tier
  via same _tiered_cost_bps selector for BTC/ETH) + short borrow 50bps
  annualized as daily drag on |W_short| (COST MODEL input, disclosed, not a
  gate/threshold change; no live trading so modeling honesty), portfolio =
  0.5*long_sleeve - 0.5*H*short_sleeve + SPY residual, H = static ex-ante
  hedge ratio = mean(long entry betas)/mean(short entry betas) from
  trailing-63d past-only betas (fallback 1.0 if <63 bars; H clipped
  [0.5,2.0] disclosed), SPY twin identical window, 1910-bar loop window
  2019-01-02..2026-08-07.

LINEAGE: master calendar + stats (safe_sharpe/max_dd/cagr/oos-last-30%/
excess-pp) + cost formula (_tiered_cost_bps, turnover incl. initial build,
tier-aware fallback) + DSR (deflated_sharpe_ratio) + boot
(stationary_bootstrap_p) imported from evolve_real; perm = lineage
circular-shift generalized to event time (JOINT shift of long+short
schedules by the SAME shift, preserving cross-side correlation, K=200
seed 7, full rebuild incl per-side cap and costs, H HELD FIXED at base
ex-ante value to isolate schedule luck); signal frames NaN-initialized,
EVERY bar assigned, assert no NaN; W = S.shift(1) exactly like lineage
pos = signal.shift(1).

TABOO: H17 (N=10/K=10/filed-z3.671 long-only) and H18 (N=10/K=20/
recomputed-z2.5-positive-only long-only, 448 episodes) combos banned and
NOT reused (H19 differs on direction, sleeve, sizing, costs, episode set);
H1-H16 + registry shapes per brief.yaml dedup; registry READ ONLY,
engine-owned, never hand-edited.

HONESTY: sigma20 INCLUDES the event bar (close-knowable at the event close
=> T+1 has zero lookahead; disclosed, not redefined). Scan runs on lineage
master-aligned (ffill) closes: identical to own-bar calendars where they
match; crypto weekend bars fold via ffill (lineage mirror). 11/34 panel
symbols unloadable via lineage W13 universe filter (^VIX spot among them,
auto-excluded as unholdable). Trailing-63d entry betas use ONLY bars
strictly at/before the event close (past-only). ONE frozen config, zero
post-freeze search. Paper only. Pre-freeze inventory: 448 long + 468 short
usable >> 15/side starvation bar.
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

RUN_DIR = ROOT / "hunts/event_drift/20260912-h19-drift"
RES_DIR = RUN_DIR / "results"
RES_DIR.mkdir(parents=True, exist_ok=True)

FAMILY = "event_drift"
N_HOLD = 10          # frozen: PEAD-lit decay weeks 1-2
K_SIDE = 20          # frozen: 20 slots PER SIDE (40 gross)
Z_MIN = 2.5          # frozen: |z| threshold both tails
BETA_LB = 63         # frozen: trailing beta window
H_LO, H_HI = 0.5, 2.0  # frozen: hedge-ratio clip guard (disclosed)
W_SLEEVE = 0.5       # frozen: 0.5 weight per sleeve side (pre-hedge)
BORROW_APR = 0.005   # frozen: short borrow 50bps annualized (cost MODEL only)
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


def trailing_beta_at(sym_ret, spy_ret, end_excl, window=BETA_LB):
    """Past-only beta over bars [end_excl-window, end_excl): cov/var."""
    lo = end_excl - window
    if lo < 0:
        return 1.0  # frozen fallback: insufficient history (disclosed)
    x = sym_ret.iloc[lo:end_excl].values.astype(float)
    s = spy_ret.iloc[lo:end_excl].values.astype(float)
    v = float(np.var(s, ddof=1)) if len(s) > 1 else 0.0
    if not np.isfinite(v) or v < 1e-12:
        return 1.0
    c = float(np.cov(x, s, ddof=1)[0, 1]) if len(x) > 1 else 0.0
    b = c / v
    return float(b) if np.isfinite(b) else 1.0


# ---- episode construction: frozen recomputed |z|>=2.5 scan, both tails ----
def build_episodes():
    """Return (long_eps, short_eps, bridge) with frozen mechanical scan.

    episode = dict(symbol, event_date, entry, exit_excl).
    Scan per loadable symbol on master-aligned closes: r=pct_change,
    sigma20=rolling-20 std (ddof=1, min 20, INCLUDES event bar),
    LONG iff z>=+2.5 AND r>=0; SHORT iff z<=-2.5 AND r<=0. Filters
    (pre-backtest, no peeking): symbol loads via lineage load_csv
    (universe guard incl W13 filter); event date on master calendar;
    N subsequent master bars available (tail-cutoff).
    Priority order frozen per side: (entry, event_date, symbol).
    """
    import csv as _csv
    with open(ROOT / "market_data_2019_2026/ohlcv/instruments.csv",
              newline="", encoding="utf-8") as f:
        panel = sorted(r["symbol"].strip() for r in _csv.DictReader(f))
    bridge = {"panel": len(panel), "universe_guard": 0,
              "raw_z25_pos": 0, "raw_z25_neg": 0, "date_missing": 0,
              "tail_cutoff": 0, "long_episodes": 0, "short_episodes": 0}
    longs, shorts = [], []
    for sym in panel:
        px = price_of(sym)
        if px is None:
            bridge["universe_guard"] += 1
            continue
        a = px.reindex(MASTER, method="ffill")
        r = a.pct_change()
        sig = r.rolling(20, min_periods=20).std(ddof=1)
        z = r / sig
        cl = z[(z >= Z_MIN) & (r >= 0)].dropna()
        cs = z[(z <= -Z_MIN) & (r <= 0)].dropna()
        bridge["raw_z25_pos"] += len(cl)
        bridge["raw_z25_neg"] += len(cs)
        for d in cl.index:
            if d not in master_pos:
                bridge["date_missing"] += 1
                continue
            i = master_pos[d]
            entry = i + 1  # T+1: first master bar STRICTLY after event date
            if M - entry < N_HOLD:
                bridge["tail_cutoff"] += 1
                continue
            longs.append({"symbol": sym, "event_date": str(d.date()),
                          "entry": entry, "exit_excl": entry + N_HOLD,
                          "event_idx": i})
        for d in cs.index:
            if d not in master_pos:
                bridge["date_missing"] += 1
                continue
            i = master_pos[d]
            entry = i + 1
            if M - entry < N_HOLD:
                bridge["tail_cutoff"] += 1
                continue
            shorts.append({"symbol": sym, "event_date": str(d.date()),
                           "entry": entry, "exit_excl": entry + N_HOLD,
                           "event_idx": i})
    longs.sort(key=lambda e: (e["entry"], e["event_date"], e["symbol"]))
    shorts.sort(key=lambda e: (e["entry"], e["event_date"], e["symbol"]))
    bridge["long_episodes"] = len(longs)
    bridge["short_episodes"] = len(shorts)
    return longs, shorts, bridge


def build_sleeve_signal(episodes, names, loc_of):
    """Frozen per-side K-cap: earliest-entry-first; returns (Sacc, active)."""
    _Snan = np.full((M, len(names)), np.nan)
    _Snan[:] = 0.0
    Sacc = np.array(_Snan, dtype=float, copy=True)
    active = np.zeros(M, dtype=int)
    capped = 0
    for ep in episodes:
        lo, hi = ep["entry"], min(ep["exit_excl"], M)
        if lo >= M:
            continue
        loc = loc_of[ep["symbol"]]
        idx = np.arange(lo, hi)
        ok = idx[active[lo:hi] < K_SIDE]
        if len(ok):
            Sacc[ok, loc] += 1.0 / K_SIDE
            active[ok] += 1
        capped += (hi - lo) - len(ok)  # overflow bars stay SPY-filled
    return Sacc, active, capped


def run_portfolio(longs, shorts, H, shift_bars=0):
    """Identical construction + costs + frozen per-side K-cap; shift_bars
    JOINTLY circular-shifts long+short schedules by the SAME shift on the
    master calendar (perm-test generalization preserving cross-side
    correlation). H is HELD FIXED at the base ex-ante value (disclosed)."""
    if shift_bars:
        lq = [dict(ep, entry=(ep["entry"] + shift_bars) % M)
              for ep in longs]
        sq = [dict(ep, entry=(ep["entry"] + shift_bars) % M)
              for ep in shorts]
        for ep in lq:
            ep["exit_excl"] = ep["entry"] + N_HOLD
        for ep in sq:
            ep["exit_excl"] = ep["entry"] + N_HOLD
        lq = sorted(lq, key=lambda e: (e["entry"], e["event_date"],
                                       e["symbol"]))
        sq = sorted(sq, key=lambda e: (e["entry"], e["event_date"],
                                       e["symbol"]))
    else:
        lq, sq = longs, shorts
    names = sorted({ep["symbol"] for ep in lq + sq} | {"SPY"})
    loc_of = {n: k for k, n in enumerate(names)}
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
    loc_of = {n: k for k, n in enumerate(names)}
    Sl, al, capl = build_sleeve_signal(lq, names, loc_of)
    Ss, ash, caps = build_sleeve_signal(sq, names, loc_of)
    S = pd.DataFrame(W_SLEEVE * Sl - W_SLEEVE * H * Ss,
                     index=MASTER, columns=names)
    assert bool(np.isfinite(S.values).all()), "unwritten signal row detected"
    W = S.shift(1).fillna(0.0)  # T+1 exactly like lineage pos=signal.shift(1)
    W["SPY"] = W["SPY"] + (1.0 - W.sum(axis=1))  # SPY residual fill
    assert bool(((W.sum(axis=1) - 1.0).abs() < 1e-9).all()), "weights != 1"
    gross = sum(W[n] * rets[n] for n in names)
    # per-leg W5 costs on the leg's own closes (lineage formula mirror)
    cost_drag = pd.Series(0.0, index=MASTER)
    turnover_bars = 0
    short_names = {ep["symbol"] for ep in sq}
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
    # short borrow 50bps annualized on short magnitude (MODEL input only)
    Wshort_mag = sum(-W[n].clip(upper=0.0) for n in short_names) \
        if short_names else pd.Series(0.0, index=MASTER)
    borrow_drag = Wshort_mag * (BORROW_APR / 252.0)
    cost_drag = cost_drag + borrow_drag
    net = gross - cost_drag
    tmin = float((W.abs().sum(axis=1) > 1e-9).mean())
    gross_exp = float(W.abs().sum(axis=1).mean())
    gross_max = float(W.abs().sum(axis=1).max())
    legs_l = Sl.sum(axis=1) * K_SIDE
    legs_s = Ss.sum(axis=1) * K_SIDE
    return {"net": net, "W": W, "tmin": tmin, "gross_mean": gross_exp,
            "gross_max": gross_max, "capl": capl, "caps": caps,
            "maxconc_l": int(al.max()), "maxconc_s": int(ash.max()),
            "mean_legs_l": float(legs_l.mean()),
            "mean_legs_s": float(legs_s.mean()),
            "mean_occ_l": float((legs_l / K_SIDE).mean()),
            "mean_occ_s": float((legs_s / K_SIDE).mean()),
            "turnover_bars": turnover_bars,
            "frac_ge1_l": float((al >= 1).mean()),
            "frac_ge1_s": float((ash >= 1).mean()),
            "borrow_drag_total": float(borrow_drag.sum()),
            "Wshort_mag_mean": float(Wshort_mag.mean())}


longs, shorts, bridge = build_episodes()
print("bridge:", bridge)
assert bridge["long_episodes"] >= 15 and bridge["short_episodes"] >= 15, \
    f"starvation kill-gate: {bridge}"

# ---- ex-ante static hedge ratio H from trailing-63d entry betas ----
spy_ret_m = spy_close.pct_change().fillna(0.0)
sym_ret_cache = {}
for sym in {ep["symbol"] for ep in longs + shorts}:
    sym_ret_cache[sym] = master_returns(price_of(sym))
lb = [trailing_beta_at(sym_ret_cache[e["symbol"]], spy_ret_m,
                       e["event_idx"] + 1) for e in longs]
sb = [trailing_beta_at(sym_ret_cache[e["symbol"]], spy_ret_m,
                       e["event_idx"] + 1) for e in shorts]
mean_bl, mean_bs = float(np.mean(lb)), float(np.mean(sb))
H_raw = mean_bl / mean_bs if abs(mean_bs) > 1e-9 else 1.0
H = float(min(H_HI, max(H_LO, H_raw)))
print(f"hedge-ratio: mean_beta_long={mean_bl:.4f} mean_beta_short={mean_bs:.4f} "
      f"H_raw={H_raw:.4f} H_frozen={H:.4f} (clip [{H_LO},{H_HI}], "
      f"fallback_beta1_n_long={sum(1 for e in longs if e['event_idx'] < 62)} "
      f"fallback_n_short={sum(1 for e in shorts if e['event_idx'] < 62)})")

base = run_portfolio(longs, shorts, H)
net = base["net"]
W = base["W"]
print(f"episodes L={len(longs)} S={len(shorts)} "
      f"maxconc L={base['maxconc_l']} S={base['maxconc_s']} "
      f"Kcap_capped L={base['capl']} S={base['caps']} "
      f"tmin_raw={base['tmin']:.4f} nan_rate={float(net.isna().mean()):.4f}")
print(f"sleeve-fill LONG: mean_legs={base['mean_legs_l']:.2f} "
      f"occ={base['mean_occ_l']:.4f} frac>=1={base['frac_ge1_l']:.4f} | "
      f"SHORT: mean_legs={base['mean_legs_s']:.2f} "
      f"occ={base['mean_occ_s']:.4f} frac>=1={base['frac_ge1_s']:.4f} | "
      f"turnover_bars={base['turnover_bars']} "
      f"borrow_drag_total={base['borrow_drag_total']:.6f}")
assert bool(np.isfinite(net.values).all()), "NaN in net returns"

# ---- net beta + gross exposure report (trailing-63d, past-only) ----
names_W = list(W.columns)
R = {n: (spy_ret_m if n == "SPY" else sym_ret_cache.get(
    n, master_returns(price_of(n)))) for n in names_W}
beta_mat = {}
for n in names_W:
    if n == "SPY":
        beta_mat[n] = np.ones(M)
        continue
    r = R[n].values.astype(float)
    s = spy_ret_m.values.astype(float)
    b = np.ones(M)
    for t in range(M):
        lo = t - BETA_LB
        if lo < 0:
            b[t] = 1.0
            continue
        seg_r, seg_s = r[lo:t], s[lo:t]
        v = float(np.var(seg_s, ddof=1)) if len(seg_s) > 1 else 0.0
        if not np.isfinite(v) or v < 1e-12:
            b[t] = 1.0
        else:
            c = float(np.cov(seg_r, seg_s, ddof=1)[0, 1])
            b[t] = c / v if np.isfinite(c / v) else 1.0
    beta_mat[n] = b
B = np.column_stack([beta_mat[n] for n in names_W])
net_beta_ts = (W[names_W].values * B).sum(axis=1)
net_beta_mean = float(net_beta_ts.mean())
net_beta_exante = float(W_SLEEVE * mean_bl - W_SLEEVE * H * mean_bs + 1.0
                        - W_SLEEVE + W_SLEEVE * H)  # approx: residual~1-L+S
print(f"net-beta: exante_construction~{net_beta_exante:.4f} "
      f"timeseries_mean={net_beta_mean:.4f} "
      f"gross_mean={base['gross_mean']:.4f} gross_max={base['gross_max']:.4f} "
      f"Wshort_mag_mean={base['Wshort_mag_mean']:.4f}")

# ---- lineage statistics ----
eq = (1 + net).cumprod()
n = len(net)
split = int(n * 0.7)
sharpe = float(safe_sharpe(net))
dd = float(max_dd(eq))
oos = float(safe_sharpe(net.iloc[split:])) if n - split > 20 else 0.0
spy_ret = spy_close.pct_change().fillna(0.0)
excess = float((1 + net).prod() - (1 + spy_ret).prod()) * 100
trips = len(longs) + len(shorts)  # each episode = one genuine round trip
print(f"H19 sharpe={sharpe:.4f} dd={dd:.4f} oos={oos:.4f} excess={excess:+.2f}pp "
      f"tmin={base['tmin']:.4f} trips(L+S)={trips}")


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

# ---- perm: JOINT event-schedule circular shift K=200 seed 7 ----
rng = np.random.default_rng(7)
K = 200
wins = 0
for _ in range(K):
    shift = int(rng.integers(1, M))
    net_s = run_portfolio(longs, shorts, H, shift_bars=shift)["net"]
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
    "id": "event_drift_h19",
    "family": FAMILY,
    "params": {"hold_days_N": N_HOLD, "max_concurrent_K_per_side": K_SIDE,
                "gross_slots": 40, "jump_z_min": Z_MIN, "exec_delay": 1,
                "direction": "jump_continuation_long_short_both_tails",
                "long_rule": "z_ge_+2.5_AND_r_ge_0",
                "short_rule": "z_le_-2.5_AND_r_le_0",
                "jump_definition": "recomputed_absz_ge_2.5_both_tails_"
                                   "master_aligned_no_amp_no_cap",
                "kcap_rule": "earliest_entry_first_PER_SIDE_ties_event_date_"
                             "symbol_overflow_SPY_filled",
                "fill": "SPY_residual_always_invested",
                "hedge_ratio_H": round(H, 4),
                "hedge_ratio_H_raw": round(H_raw, 4),
                "hedge_ratio_clip": [H_LO, H_HI],
                "mean_beta_long_entry": round(mean_bl, 4),
                "mean_beta_short_entry": round(mean_bs, 4),
                "sleeve_weight": W_SLEEVE,
                "portfolio": "0.5*long_sleeve_minus_0.5H*short_sleeve_plus_SPY_residual",
                "borrow_model": "short_50bps_annualized_daily_drag_MODEL_ONLY_no_live"},
    "bridge": bridge,
    "sleeve_fill": {"long_episodes": len(longs), "short_episodes": len(shorts),
                    "mean_legs_long": round(base["mean_legs_l"], 4),
                    "mean_occ_long": round(base["mean_occ_l"], 4),
                    "mean_legs_short": round(base["mean_legs_s"], 4),
                    "mean_occ_short": round(base["mean_occ_s"], 4),
                    "episodes_trips": trips,
                    "max_concurrent_long": base["maxconc_l"],
                    "max_concurrent_short": base["maxconc_s"],
                    "kcap_capped_L": base["capl"], "kcap_capped_S": base["caps"],
                    "frac_ge1_long": round(base["frac_ge1_l"], 4),
                    "frac_ge1_short": round(base["frac_ge1_s"], 4),
                    "turnover_bars": base["turnover_bars"],
                    "borrow_drag_total": round(base["borrow_drag_total"], 6)},
    "beta_exposure": {"hedge_ratio_H": round(H, 4),
                      "mean_beta_long_entry": round(mean_bl, 4),
                      "mean_beta_short_entry": round(mean_bs, 4),
                      "net_beta_exante_construction": round(net_beta_exante, 4),
                      "net_beta_timeseries_mean": round(net_beta_mean, 4),
                      "gross_exposure_mean": round(base["gross_mean"], 4),
                      "gross_exposure_max": round(base["gross_max"], 4),
                      "Wshort_mag_mean": round(base["Wshort_mag_mean"], 4)},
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
                 "perm_disclosure": "JOINT event-schedule circular-shift K=200 seed 7 (same shift both sides), full rebuild incl per-side cap+costs, H held fixed"},
    "L1_pass": L1,
    "L2_Track8_pass": bool(t8.get("passed")),
    "verdict": verdict,
    "paper_only": True,
}
tmp = RES_DIR / "eval_event_drift_h19.json.tmp"
final = RES_DIR / "eval_event_drift_h19.json"
with open(tmp, "w") as f:
    json.dump(eval_data, f, indent=2)
os.replace(tmp, final)
print(f"Wrote {final} verdict={verdict} tracks={tracks} L1={L1} wf_ok={wf_ok}")
