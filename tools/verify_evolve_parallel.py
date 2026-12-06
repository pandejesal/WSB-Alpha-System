"""Prove the parallel evolve evaluator is behaviour-identical to sequential.

Parallelising a search loop is only safe if workers return the same numbers
the sequential loop would. This compares, for fixed proposals across five
families (including the rotation path, which has its own permutation code):

  sequential: ev.run_family(family, params, data) in-process
  parallel:   rep._eval_one via a 2-worker ProcessPool with rep._init_worker

Compared exactly (1e-9): sharpe, cagr, max_dd, oos, trips, trades, excess,
tmin, perm_p, boot_p, regime_coverage, and the full net return series.

Excluded by design: ``dsr``. Worker trial counters are per-process and start
at zero, so worker dsr uses only the registry floor. The parallel runner
discards it and recomputes DSR in the main process in proposal order, which
reproduces sequential semantics. That recompute is exercised separately in
the dry-run smoke test (tools/run_evolve_parallel.py --dry-run).

Why identical results are expected: stat_screens and _rotation_result seed
their RNGs with default_rng(7), and stationary_bootstrap_p defaults to
seed=7, so perm_p/boot_p do not depend on process or call order.
"""
import sys
import time
from multiprocessing import get_context
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_evolve_parallel as rep

import evolve_real as ev

PROPOSALS = [
    ("spy_sma", {"window": 200}),
    ("spy_rsi2", {"entry": 10, "exit_hi": 70, "max_hold": 5}),
    ("btc_vol", {"target": 0.30, "vol_window": 30, "gate": 100}),
    ("gap_mr", {"gap_z_window": 30, "entry_z": 2.0, "exit_mid_frac": 0.5,
               "max_hold_days": 3, "vol_filter_pct": 1.0}),
    ("us_momentum", {"lookback": 126, "skip": 21, "top_n": 5}),
]

COMPARE_KEYS = ["sharpe", "cagr", "max_dd", "oos", "trips", "trades",
                "excess", "tmin", "perm_p", "boot_p"]


def main() -> int:
    print("loading data (sequential reference)...")
    data = rep._load_data()

    print()
    print("=" * 76)
    print("A. SEQUENTIAL reference values")
    print("=" * 76)
    seq = {}
    t0 = time.time()
    for family, params in PROPOSALS:
        m = ev.run_family(family, params, data)
        seq[family] = m
        print(f"  {family:12s} sharpe={m['sharpe']:>8.4f} oos={m['oos']:>8.4f} "
              f"perm_p={m['perm_p']:.4f} boot_p={m['boot_p']:.4f} dsr={m.get('dsr')}")
    seq_elapsed = time.time() - t0
    print(f"  sequential total: {seq_elapsed:.1f}s")

    print()
    print("=" * 76)
    print("B. PARALLEL evaluation (2 workers, spawn)")
    print("=" * 76)
    tasks = [(i + 1, fam, params) for i, (fam, params) in enumerate(PROPOSALS)]
    ctx = get_context("spawn")
    t0 = time.time()
    with ctx.Pool(processes=2, initializer=rep._init_worker) as pool:
        par_results = pool.map(rep._eval_one, tasks)
    par_elapsed = time.time() - t0
    print(f"  parallel total (incl. worker startup + data load): {par_elapsed:.1f}s")

    print()
    print("=" * 76)
    print("C. VALUE-BY-VALUE COMPARISON")
    print("=" * 76)
    fails = 0
    for idx, family, params, m_par, err in par_results:
        if err is not None:
            print(f"  [{family}] WORKER ERROR: {err}")
            fails += 1
            continue
        m_seq = seq[family]
        bad = []
        for k in COMPARE_KEYS:
            a, b = float(m_seq[k]), float(m_par[k])
            if not np.isclose(a, b, rtol=1e-9, atol=1e-12):
                bad.append(f"{k}: seq={a!r} par={b!r}")
        if m_seq.get("regime_coverage") != m_par.get("regime_coverage"):
            bad.append(f"regime_coverage differs: "
                       f"{m_seq.get('regime_coverage')} vs {m_par.get('regime_coverage')}")
        net_a = np.asarray(m_seq["net"].fillna(0.0).values, dtype=float)
        net_b = np.asarray(m_par["net"].fillna(0.0).values, dtype=float)
        net_diff = float(np.max(np.abs(net_a - net_b))) if len(net_a) == len(net_b) else float("inf")
        if net_diff > 1e-12:
            bad.append(f"net series max diff {net_diff:.3e}")
        status = "IDENTICAL" if not bad else "DIFFERS"
        print(f"  [{family:12s}] {status:9s} net_max_diff={net_diff:.3e} "
              f"dsr_seq={m_seq.get('dsr')} dsr_par={m_par.get('dsr')} (excluded by design)")
        for b in bad:
            print(f"      ! {b}")
            fails += 1

    print()
    print("=" * 76)
    print("D. DETERMINISM ACROSS PARALLEL RUNS")
    print("=" * 76)
    with ctx.Pool(processes=2, initializer=rep._init_worker) as pool:
        again = pool.map(rep._eval_one, tasks)
    same = all(a[3]["sharpe"] == b[3]["sharpe"] and a[3]["perm_p"] == b[3]["perm_p"]
               for a, b in zip(par_results, again))
    print(f"  second parallel run identical: {same}")
    if not same:
        fails += 1

    print()
    print("=" * 76)
    if fails:
        print(f"FAILURES: {fails}")
        return 1
    print("ALL PARALLEL EQUIVALENCE CHECKS PASSED")
    print(f"  sequential {seq_elapsed:.1f}s vs parallel {par_elapsed:.1f}s "
          f"(startup-dominated at this size; benefit grows with trial count)")
    print("=" * 76)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
