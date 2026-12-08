"""Profile where one hunt trial's time goes, using a memory-light panel.

Memory note: the full 3,880-symbol x 2,941-session panel needs ~11.4M rows
after the stack() in apply_corporate_actions, which is ~2-3 GB with pandas
overhead. Running that alongside the live hunt exhausts RAM. That is itself
a finding: the 65-second panel load is repeated per process and dominates
any parallelisation plan.
"""
import cProfile
import io
import os
import pstats
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from src.backtest.india_hunt import (  # noqa: E402
    HuntConfig,
    build_point_in_time_universe,
    momentum_signal,
    simulate,
)
from src.backtest.india_hunt import load_bhavcopy_panel  # noqa: E402

print("loading RAW panel (no adjustment) to stay memory-light...")
t0 = time.time()
panels = load_bhavcopy_panel()
close, tv = panels["close"], panels["tv"]
print(f"  {time.time()-t0:.1f}s  close={close.shape}")

cfg = HuntConfig(
    family="prof", signal_name="momentum", lookback_days=126, skip_days=0,
    top_n=1, rebalance_days=21, max_holding_days=63, universe_size=200,
    liquidity_floor_rupees=10_000_000.0, liquidity_lookback_days=63,
    min_history_days=300, ticket_rupees=3500.0, broker="zerodha",
    is_start="2015-01-01", is_end="2021-12-31",
    oos_start="2022-01-01", oos_end="2026-11-30",
    perm_n=200, perm_seed=20261206, wf_folds=3,
    wf_purge_bars=21, wf_embargo_bars=21,
)

print()
print("=" * 76)
print("A. COST BREAKDOWN OF ONE TRIAL (perm_n=200 as frozen)")
print("=" * 76)
t = time.time()
uni = build_point_in_time_universe(close, tv, cfg)
u_t = time.time() - t
print(f"  universe build          {u_t:>7.2f}s")

t = time.time()
sig = momentum_signal(close, cfg.lookback_days, cfg.skip_days)
s_t = time.time() - t
print(f"  signal compute          {s_t:>7.2f}s")

t = time.time()
res = simulate(close, sig, uni, cfg)
sim_t = time.time() - t
print(f"  ONE simulate()          {sim_t:>7.2f}s   trades={res['trades']}")

n_sim = cfg.perm_n + cfg.wf_folds
print()
print(f"  simulate() runs {cfg.perm_n} (perm) + {cfg.wf_folds} (wf) = {n_sim} times")
print(f"  -> permutation  ~{sim_t*cfg.perm_n/60:>6.1f} min")
print(f"  -> walk-forward ~{sim_t*cfg.wf_folds/60:>6.1f} min")
print(f"  -> one trial    ~{(sim_t*n_sim + u_t + s_t)/60:>6.1f} min")
print(f"  -> 36 trials    ~{(sim_t*n_sim + u_t + s_t)*36/60:>6.1f} min")
print()
print(f"  simulate() is {sim_t*n_sim/(sim_t*n_sim+u_t+s_t)*100:.1f}% of trial time.")

print()
print("=" * 76)
print("B. PROFILE ONE simulate() -- TOP HOTSPOTS")
print("=" * 76)
pr = cProfile.Profile()
pr.enable()
simulate(close, sig, uni, cfg)
pr.disable()
s = io.StringIO()
pstats.Stats(pr, stream=s).sort_stats("tottime").print_stats(12)
for line in s.getvalue().splitlines()[:24]:
    print(line)

print()
print("=" * 76)
print("C. WOULD A GPU HELP?")
print("=" * 76)
print(f"  bars iterated: {len(close)}")
print("  Workload shape: a SEQUENTIAL Python for-loop over bars, with")
print("  state carried forward (cash, holdings, last_buy_date, last_price).")
print("  Bar t+1 depends on bar t. There is no independent matrix to")
print("  parallelise, and the per-bar work is scalar + branchy, not dense")
print("  linear algebra.")
print()
print("  A GPU needs: large dense tensors, independent elementwise or")
print("  matmul work, and a numeric kernel that already exists. None apply.")
print("  The cost model is pure Python scalar arithmetic on ~10 floats.")
print()
print(f"  CPU cores on this machine: {os.cpu_count()}")
print(f"  The 36 trials ARE independent, so PROCESS-level parallelism over")
print(f"  {os.cpu_count()} cores is the correct speedup and needs no GPU.")
print(f"  Ideal wall time: {(sim_t*n_sim+u_t+s_t)*36/60/os.cpu_count():.1f} min vs "
      f"{(sim_t*n_sim+u_t+s_t)*36/60:.1f} min serial.")

print()
print("=" * 76)
print("D. WHAT ACTUALLY DOMINATES, AND THE REAL FIX")
print("=" * 76)
print("  1. The 65s panel load + adjustment is repeated per process.")
print("     Fix: write the ADJUSTED panel to parquet once, load it read-only.")
print("  2. simulate() re-extracts pandas rows per bar (.iloc), which is")
print("     the dominant per-bar cost. Fix: convert to numpy arrays first.")
print("  3. The 200 permutations are the bulk of the work and are")
print("     embarrassingly parallel. Fix: multiprocessing over trials.")
print()
print("  None of these are GPU problems.")
