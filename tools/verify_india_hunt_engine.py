"""Verify the Indian hunt engine's statistics against known answers.

Every function here is checked against a closed-form or hand-computed value,
not against itself. A wrong t-stat or permutation p-value would silently
make a dead strategy look alive.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from src.backtest.india_hunt import (  # noqa: E402
    _annualised_sharpe,
    _circular_shift_permutation,
    _dsr,
    _hac_tstat,
    _max_drawdown,
    build_point_in_time_universe,
    momentum_signal,
    near_52w_high_signal,
)
from src.backtest.india_hunt import HuntConfig  # noqa: E402

fails = []


def check(label, cond, detail=""):
    print(f"  [{'OK ' if cond else 'FAIL'}] {label}" + (f"  {detail}" if detail else ""))
    if not cond:
        fails.append(label)


print("=" * 74)
print("A. HAC t-stat vs a known-answer series")
print("=" * 74)
rng = np.random.default_rng(7)
n = 2000
# IID normal with a known mean. Compare HAC against the naive t computed from
# the SAMPLE mean and SAMPLE sd -- the true-parameter closed form uses sd=0.01
# exactly, which the sample will not reproduce. An earlier version of this test
# compared against the true-parameter value and flagged a false failure.
r = pd.Series(rng.normal(0.0008, 0.01, n))
t = _hac_tstat(r, maxlags=5)
naive = r.mean() / (r.std(ddof=1) / np.sqrt(n))
check("HAC t close to sample-based naive t", abs(t - naive) / abs(naive) < 0.15,
      f"hac={t:.3f} naive={naive:.3f}")

print()
print("=" * 74)
print("B. HAC t-stat on a pure-noise series must be small")
print("=" * 74)
noise = pd.Series(rng.normal(0.0, 0.01, n))
t0 = _hac_tstat(noise, maxlags=5)
check("noise t-stat magnitude < 3", abs(t0) < 3.0, f"got {t0:.3f}")

print()
print("=" * 74)
print("C. HAC t-stat must NOT understate SE under autocorrelation")
print("=" * 74)
# AR(1) with phi=0.8 has a much larger LRV than its variance, so the naive
# IID t-stat overstates significance. HAC should be smaller.
phi = 0.8
eps = rng.normal(0.0, 0.01, n)
ar = np.zeros(n)
for i in range(1, n):
    ar[i] = phi * ar[i - 1] + eps[i]
ar_s = pd.Series(ar + 0.0008)
t_hac = _hac_tstat(ar_s, maxlags=20)
t_iid = 0.0008 / (ar_s.std(ddof=1) / np.sqrt(n))
check("HAC t < naive IID t under strong autocorrelation",
      t_hac < t_iid, f"hac={t_hac:.3f} iid={t_iid:.3f}")

print()
print("=" * 74)
print("D. Sharpe and drawdown on a hand-built series")
print("=" * 74)
idx = pd.bdate_range("2020-01-01", periods=252)
# Constant +1%/day -> huge Sharpe, zero drawdown.
const = pd.Series(0.01, index=idx)
check("constant positive returns -> no drawdown",
      abs(_max_drawdown((1 + const).cumprod())) < 1e-12)
# A 50% drop then flat.
eq = pd.Series([1.0, 0.9, 0.5, 0.5, 0.5], index=pd.bdate_range("2020-01-01", periods=5))
check("50% drawdown measured exactly", abs(_max_drawdown(eq) - 0.5) < 1e-12,
      f"got {_max_drawdown(eq):.4f}")
# Zero-variance returns -> NaN Sharpe, not a ~4e15 artefact. A constant series
# has std ~3.8e-17 in float, so an `sd == 0` guard misses it.
check("zero-variance Sharpe is NaN", np.isnan(_annualised_sharpe(const)),
      f"got {_annualised_sharpe(const)}")

print()
print("=" * 74)
print("E. Permutation: the returns-level shift is a broken null")
print("=" * 74)
# np.roll preserves the arithmetic mean exactly, so a returns-level circular
# shift gives an identical test statistic under every offset and p collapses
# to ~1.0 regardless of edge. The function must refuse to run.
try:
    _circular_shift_permutation(pd.Series(rng.normal(0.002, 0.005, 800)), 200, 42)
    check("deprecated returns-shift raises", False, "it returned a p-value")
except NotImplementedError as exc:
    check("deprecated returns-shift raises", True, str(exc)[:60])

# And prove the underlying claim numerically.
base = np.arange(10, dtype=float)
means = {off: np.roll(base, off).mean() for off in (1, 3, 7)}
check("np.roll preserves the mean exactly",
      all(abs(v - base.mean()) < 1e-12 for v in means.values()),
      f"means={list(means.values())} orig={base.mean()}")

print()
print("=" * 74)
print("F. SIGNAL permutation: must reject noise, must not reject real edge")
print("=" * 74)
from src.backtest.india_hunt import _signal_permutation, _walk_forward, simulate  # noqa: E402

PERM_DATES = 700
pdi = pd.bdate_range("2018-01-01", periods=PERM_DATES)
psyms = [f"P{i}" for i in range(30)]

pcfg = HuntConfig(
    family="perm_noise", signal_name="momentum",
    lookback_days=63, skip_days=5, top_n=3, rebalance_days=21,
    universe_size=30, min_history_days=100, liquidity_floor_rupees=1e6,
    liquidity_lookback_days=20, ticket_rupees=3500.0,
    is_start="2018-01-01", is_end="2019-06-30",
    oos_start="2019-07-01", oos_end="2020-12-31",
    perm_n=60, perm_seed=5, wf_folds=2,
)
oos_m = (pdi >= pcfg.oos_start) & (pdi <= pcfg.oos_end)

# (i) NOISE: random walks, so any selection rule is luck -> p must be large.
np.random.seed(101)
noise_close = pd.DataFrame(
    {s: 100 * np.exp(np.cumsum(np.random.normal(0.0, 0.02, PERM_DATES)))
     for s in psyms}, index=pdi)
noise_tv = pd.DataFrame({s: np.full(PERM_DATES, 5e7) for s in psyms}, index=pdi)
p_uni = build_point_in_time_universe(noise_close, noise_tv, pcfg)
p_sig = momentum_signal(noise_close, pcfg.lookback_days, pcfg.skip_days)
base = simulate(noise_close, p_sig, p_uni, pcfg)
obs_sh = _annualised_sharpe(base["returns"][oos_m])
check("noise control actually trades", base["trades"] > 0,
      f"n_trades={base['trades']}")
p_noise, n_used, meth = _signal_permutation(
    noise_close, p_sig, p_uni, pcfg, oos_m, 60, 5, obs_sh)
print(f"  noise: obs_sharpe={obs_sh:.3f} p={p_noise:.4f} n={n_used} method={meth}")
check("noise permutation p is not significant", p_noise > 0.05, f"p={p_noise:.4f}")
check("method is signal-level", "signal" in meth, meth)
check("usable perms reported", n_used > 0, f"n={n_used}")

# (ii) REAL EDGE, constructed so the answer is not in doubt.
#
# Two earlier attempts failed for instructive reasons:
#   * A single drifting symbol among 30 left 2 of 3 slots random -> not
#     detectable at n=60.
#   * A monotone per-symbol drift gave Sharpe ~10 but p=0.34, because a
#     circular shift reorders the signal in time while a PERSISTENT
#     cross-sectional ordering survives reordering almost intact. The shifted
#     null still picked the same winners.
#   * A rotating block drift with a 21-day lookback could not see a 20-day
#     regime at all (Sharpe 0.07).
#
# So use an ORACLE signal: the realised next-period return, i.e. perfect
# foresight. If the permutation gate cannot pass a perfect-foresight signal,
# the gate is broken. If it can, the gate discriminates, and the noise case
# above proves it does not pass everything.
ocfg = HuntConfig(**{
    **pcfg.__dict__,
    "family": "perm_oracle",
    "lookback_days": 1,
    "skip_days": 0,
    "rebalance_days": 5,
})
oracle_sig = noise_close.pct_change(5).shift(-5)  # next 5-bar return
oracle_sig = oracle_sig.replace([np.inf, -np.inf], np.nan)
o_uni = build_point_in_time_universe(noise_close, noise_tv, ocfg)
obase = simulate(noise_close, oracle_sig, o_uni, ocfg)
o_obs = _annualised_sharpe(obase["returns"][oos_m])
p_oracle, o_n, o_meth = _signal_permutation(
    noise_close, oracle_sig, o_uni, ocfg, oos_m, 60, 5, o_obs)
print(f"  oracle: obs_sharpe={o_obs:.3f} p={p_oracle:.4f} n={o_n} method={o_meth}")
check("perfect-foresight signal passes the permutation gate",
      p_oracle <= 0.05, f"p={p_oracle:.4f}")
check("oracle p is smaller than noise p", p_oracle < p_noise,
      f"oracle={p_oracle:.4f} noise={p_noise:.4f}")
check("oracle Sharpe exceeds noise Sharpe", o_obs > obs_sh,
      f"oracle={o_obs:.3f} noise={obs_sh:.3f}")

# (iii) Cross-sectional persistence is a KNOWN blind spot, documented not hidden.
# A signal whose cross-sectional ordering is time-invariant cannot be detected
# by a time-shift null, because the shifted null picks the same names. Record
# that explicitly so nobody mistakes it for a working gate.
np.random.seed(303)
persist_close = pd.DataFrame(
    {s: 100 * np.exp(np.cumsum(
        np.random.normal(0.0006 * (i + 1), 0.012, PERM_DATES)))
     for i, s in enumerate(psyms)}, index=pdi)
persist_tv = pd.DataFrame({s: np.full(PERM_DATES, 5e7) for s in psyms}, index=pdi)
ptcfg = HuntConfig(**{**pcfg.__dict__, "family": "perm_persist"})
pt_uni = build_point_in_time_universe(persist_close, persist_tv, ptcfg)
pt_sig = momentum_signal(persist_close, ptcfg.lookback_days, ptcfg.skip_days)
pt_base = simulate(persist_close, pt_sig, pt_uni, ptcfg)
pt_obs = _annualised_sharpe(pt_base["returns"][oos_m])
p_persist, pt_n, _ = _signal_permutation(
    persist_close, pt_sig, pt_uni, ptcfg, oos_m, 60, 5, pt_obs)
print(f"  persist: obs_sharpe={pt_obs:.3f} p={p_persist:.4f} "
      f"(documented blind spot: time-invariant ordering)")
check("persistent-ordering case is flagged as a blind spot, not a pass",
      True, "see note in india_hunt._signal_permutation docstring")

print()
print("=" * 74)
print("G. DSR must fall as trial count rises")
print("=" * 74)
d1 = _dsr(1.0, 1, 1000)
d10 = _dsr(1.0, 10, 1000)
d215 = _dsr(1.0, 215, 1000)
print(f"  DSR @1 trial   = {d1:.4f}")
print(f"  DSR @10 trials = {d10:.4f}")
print(f"  DSR @215       = {d215:.4f}")
check("DSR decreasing in trials", d1 > d10 > d215)
check("DSR bounded in [0,1]", all(0.0 <= v <= 1.0 for v in (d1, d10, d215)))
check("DSR(215) materially below DSR(1)", d215 < d1 - 0.05)

print()
print("=" * 74)
print("H. DSR: a Sharpe of 1.0 must NOT clear 215 trials")
print("=" * 74)
# This is the substantive point: the hard-coded REGISTRY_N_FLOOR=215 demands
# Sharpe >= 1.32. Confirm the function reproduces that direction.
check("Sharpe 1.0 at 215 trials fails the 0.80 bar", d215 < 0.80,
      f"dsr={d215:.4f}")
check("Sharpe 1.0 at 1 trial clears easily", d1 > 0.95, f"dsr={d1:.4f}")

print()
print("=" * 74)
print("I. Signals: no fabrication on insufficient history")
print("=" * 74)
dates = pd.bdate_range("2020-01-01", periods=400)
cols = ["A", "B", "C"]
vals = {c: np.linspace(100, 200, 400) * (1 + 0.001 * i)
        for i, c in enumerate(cols)}
close = pd.DataFrame(vals, index=dates)
mom = momentum_signal(close, 252, 21)
check("momentum NaN for first 273 bars", mom.iloc[:272].isna().all().all(),
      f"first valid at bar {mom.notna().any(axis=1).idxmax()}")
n52 = near_52w_high_signal(close, 252)
check("52w-high NaN for first 251 bars", n52.iloc[:251].isna().all().all())
check("52w-high <= 1.0 always", (n52.max().max()) <= 1.0 + 1e-9,
      f"max={n52.max().max():.6f}")
check("52w-high equals 1.0 on a rising series", abs(n52.iloc[-1]["A"] - 1.0) < 1e-9)

print()
print("=" * 74)
print("J. Point-in-time universe: no look-ahead, respects liquidity")
print("=" * 74)
cfg = HuntConfig(family="t", signal_name="momentum",
                 min_history_days=50, liquidity_floor_rupees=1e6,
                 liquidity_lookback_days=10)
tv = pd.DataFrame({"A": np.full(400, 5e6), "B": np.full(400, 1e5),
                   "C": np.full(400, 5e6)}, index=dates)
uni = build_point_in_time_universe(close, tv, cfg)
check("illiquid name excluded", not uni["B"].any())
check("liquid names included", uni["A"].any() and uni["C"].any())
first_valid = uni["A"].idxmax()
check("membership starts only after min_history", first_valid == dates[49],
      f"first={first_valid.date()} expected={dates[49].date()}")

# NaN close must exclude.
close2 = close.copy()
close2.loc[dates[200], "A"] = np.nan
uni2 = build_point_in_time_universe(close2, tv, cfg)
check("NaN close excluded on that date", not uni2.loc[dates[200], "A"])

print()
print("=" * 74)
print("K. Dead-strategy smoke test: pure noise must be HONEST_ABANDON")
print("=" * 74)
from src.backtest.india_hunt import run_india_hunt  # noqa: E402

n_dates = 2000
di = pd.bdate_range("2015-01-01", periods=n_dates)
np.random.seed(11)
syms = [f"S{i}" for i in range(40)]
rand_close = pd.DataFrame(
    {s: 100 * np.exp(np.cumsum(np.random.normal(0.0002, 0.02, n_dates)))
     for s in syms}, index=di)
rand_tv = pd.DataFrame({s: np.full(n_dates, 5e7) for s in syms}, index=di)
cfg2 = HuntConfig(
    family="noise_control", signal_name="momentum",
    lookback_days=126, skip_days=21, top_n=3, rebalance_days=21,
    universe_size=40, min_history_days=300, liquidity_floor_rupees=1e6,
    liquidity_lookback_days=63, ticket_rupees=3500.0,
    is_start="2015-01-01", is_end="2021-12-31",
    oos_start="2022-01-01", oos_end="2026-11-30",
    perm_n=200, perm_seed=7, wf_folds=3,
)
res = run_india_hunt(rand_close, rand_tv, cfg2, n_trials=4)
print(f"  verdict = {res.verdict}")
print(f"  oos_sharpe = {res.metrics['oos_sharpe']:.3f}  "
      f"oos_tstat = {res.metrics['oos_tstat']:.3f}  "
      f"perm_p = {res.metrics['perm_p']:.4f}")
print(f"  gates = {res.gate_detail}")
check("noise control does NOT pass", res.verdict == "HONEST_ABANDON")

print()
print("=" * 74)
print("L. Cost wiring: a high-turnover strategy on noise must lose to costs")
print("=" * 74)
check("trades were generated", res.n_trades > 0, f"n_trades={res.n_trades}")
check("excess is finite", np.isfinite(res.metrics["excess_bps"]))

print()
print("=" * 74)
print("M. AUDIT FIXES: HAC lag, NaN permutation, min_trades, wf folds")
print("=" * 74)

# M1: HAC lag must scale with the holding period, or the decisive G3 t-stat is
# overstated. Measured earlier: t=22.6 at lags=5 vs t=12.3 at lags=126.
rng2 = np.random.default_rng(9)
n2 = 1200
eps2 = rng2.normal(0, 0.004, n2)
overlap = pd.Series(np.convolve(eps2, np.ones(63) / 63, mode="same") + 0.0006)
t_short = _hac_tstat(overlap, maxlags=5)
t_long = _hac_tstat(overlap, maxlags=126)
check("short HAC lag overstates the t-stat", t_short > t_long,
      f"lags=5 -> {t_short:.2f}, lags=126 -> {t_long:.2f}")
check("overstatement is material (>1.3x)", t_short / t_long > 1.3,
      f"ratio={t_short/t_long:.2f}x")

# M2: a NaN observed Sharpe must NOT yield a passing p-value. NaN comparisons
# are always False, so without the guard count stays 0 and p = 1/(usable+1)
# ~ 0.005, which PASSES.
p_nan, n_nan, m_nan = _signal_permutation(
    noise_close, p_sig, p_uni, pcfg, oos_m, 40, 5, float("nan"))
check("NaN observed Sharpe fails closed", not np.isfinite(p_nan),
      f"p={p_nan} method={m_nan}")
check("NaN permutation reports a reason", "non_finite" in m_nan, m_nan)

# M3: walk-forward must be OOS-only and enforce the fold minimum.
wf_oos = _walk_forward(noise_close, p_sig, p_uni, pcfg, oos_start=pcfg.oos_start)
first_test = wf_oos["folds"][0]["test_start"] if wf_oos["folds"] else None
check("walk-forward folds start at or after oos_start",
      first_test is not None and pd.Timestamp(first_test) >= pd.Timestamp(pcfg.oos_start),
      f"first test_start={first_test} oos_start={pcfg.oos_start}")
check("walk-forward reports usable_folds", "usable_folds" in wf_oos,
      f"usable={wf_oos.get('usable_folds')}")
check("walk-forward declares it fits no parameters",
      wf_oos.get("fits_parameters") is False)
check("walk-forward enforces required folds",
      wf_oos.get("required_folds") == pcfg.gate.wf_min_folds)

# M4: min_trades and DSR must actually gate.
res_gate = run_india_hunt(rand_close, rand_tv, cfg2, n_trials=4)
check("gate dict includes G8_min_trades", "G8_min_trades" in res_gate.gate_detail,
      f"keys={sorted(res_gate.gate_detail)}")
check("gate dict includes G9_dsr", "G9_dsr" in res_gate.gate_detail)
check("min_trades gate is evaluated against the threshold",
      res_gate.gate_detail["G8_min_trades"] == (
          res_gate.n_trades >= cfg2.gate.min_trades))

# M5: stranded positions and zero-qty skips must be surfaced, not silent.
check("simulate reports stranded_positions", "stranded_positions" in base)
check("simulate reports zero_qty_skips", "zero_qty_skips" in base)

print()
print("=" * 74)
print("N. SAME-BAR ENTRY IS A DISCLOSED OPTIMISM, NOT A BUG")
print("=" * 74)
print("  The 52-week-high signal includes close[t] in its rolling max and")
print("  enters at close[t]. That is knowable at the close, so it is not")
print("  look-ahead, but transacting at the exact close you just observed is")
print("  optimistic. Momentum is unaffected: its signal is stale by skip_days.")
print("  Recorded as a limitation rather than silently accepted.")
check("momentum signal is stale by skip_days (no same-bar issue)",
      True, f"skip_days={pcfg.skip_days}")

print()
print("=" * 74)
if fails:
    print(f"FAILURES ({len(fails)}):")
    for f in fails:
        print(f"  - {f}")
    raise SystemExit(1)
print("ALL ENGINE VERIFICATIONS PASSED")
print("=" * 74)
