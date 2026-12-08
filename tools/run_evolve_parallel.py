"""Parallel batch evaluator for the evolve_real genetic loop.

Why this exists
---------------
``evolve_real.main()`` runs ONE trial per loop iteration: propose -> backtest
(incl. 200 circular-shift permutations + 200 stationary-bootstrap resamples)
-> gates -> ledger. On this machine that is the bottleneck for strategy
search: every trial is CPU-bound scalar work, and the loop is serial.

Trials are INDEPENDENT given (family, params), so they parallelise cleanly
across processes. Everything stateful stays serialised in the main process:

  * proposal generation (``breed_proposals`` advances a pointer FILE -- only
    the main process may call it)
  * trial counters (``TRIAL_COUNT`` / ``FAM_TRIALS``) and therefore DSR
  * TrialLedger + history JSONL appends
  * union-gate / walk-forward / CPCV evaluation
  * registry promotion (atomic tmp+replace under filelock)

Workers only evaluate: ``run_family(family, params, data)``. Their copies of
the trial counters are meaningless, so worker-computed ``dsr`` is DISCARDED
and recomputed in the main process in proposal order -- which reproduces the
sequential semantics exactly (counter incremented before the screen, then
``_dsr_n_trials``). Everything else in a worker result is counter-independent:
``stat_screens`` and ``_rotation_result`` both seed their RNGs with
``default_rng(7)``, and ``stationary_bootstrap_p`` defaults to seed 7, so
perm_p/boot_p are bit-identical serial vs parallel. Verified by
``tools/verify_evolve_parallel.py``.

Intentional differences from the sequential loop (documented, not hidden):
  * ``MLPBias.retrain()`` runs once per BATCH instead of per iteration. The
    model is deprecated and unused (G6 removed MLP steering); retrain only
    logs.
  * Under-represented-family quotas are evaluated against a PLANNED counter
    snapshot for the batch, not updated per trial.
  * The prune step runs once per batch if any iteration in it crosses a
    multiple of PRUNE_EVERY, instead of exactly on that iteration.
  * A finite run stops after --iterations trials instead of looping forever.

Usage:
  python tools/run_evolve_parallel.py --iterations 200 --workers 4
  python tools/run_evolve_parallel.py --iterations 8 --workers 2 --dry-run

--dry-run evaluates and gates in memory but writes NOTHING (no history,
ledger, registry, or promoted file) and never consumes bred proposals from
the pointer file -- it proposes randomly only. Use it for smoke tests.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import evolve_real as ev

UNDER_REP_FAMILIES = ["btc_vol", "us_momentum", "us_lowvol", "gap_mr",
                      "btc_regime", "spy_ltrend", "us_ltrend"]

_DATA = None


def _load_data() -> dict:
    """Same loader as evolve_real.main (lines 918-926), shared by main+workers."""
    import pandas as pd

    data = {"SPY": ev.load_csv("SPY")["close"],
            "BTC": ev.load_csv("BTC")["close"],
            "BTCF": ev.load_csv("BTC"),
            "SPYF": ev.load_csv("SPY")}
    uni = {}
    for t in ev.UNIVERSE:
        try:
            uni[t] = ev.load_csv(t)["close"]
        except OSError:
            continue
    data["UNI"] = pd.DataFrame(uni).dropna()
    return data


def _init_worker() -> None:
    global _DATA
    _DATA = _load_data()


def _eval_one(task):
    """Worker: evaluate one (family, params). Returns metrics, dsr discarded."""
    idx, family, params = task
    try:
        m = ev.run_family(family, params, _DATA)
        return idx, family, params, m, None
    except Exception as exc:  # noqa: BLE001 - surfaced to main, honest abandon
        return idx, family, params, None, f"{type(exc).__name__}: {exc}"


def _next_proposal(rng: random.Random, planned: dict, dry_run: bool):
    """One proposal, generated serially in the main process (pointer-safe)."""
    bred = None if dry_run else ev.breed_proposals()
    if bred is not None:
        family, params, src = bred["family"], bred["params"], "bred"
    else:
        under_rep = [f for f in UNDER_REP_FAMILIES if planned.get(f, 0) < 200]
        if under_rep and rng.random() < 0.20:
            family = rng.choice(under_rep)
        else:
            family = rng.choice(ev.FAMILIES)
        params = ev.random_params(family, rng)
        src = "random"
    planned[family] = planned.get(family, 0) + 1
    return family, params, src, bred


def _process_trial(it, family, params, src, bred, m, data, dry_run):
    """Serialise one evaluated trial: counters, DSR, ledger, gates, promotion.

    Mirrors evolve_real.main lines 982-1136, with DSR recomputed here (in
    proposal order) because worker counters are per-process meaningless.
    """
    # Sequential semantics: counters increment BEFORE the DSR screen, so the
    # current trial counts in its own DSR N.
    ev.TRIAL_COUNT[0] += 1
    ev.FAM_TRIALS[family] = ev.FAM_TRIALS.get(family, 0) + 1
    dsr_n = ev._dsr_n_trials(family)
    m["dsr"] = round(ev.recompute_dsr(int(m.get("n_bars", 1910)),
                                      float(m["sharpe"]), dsr_n), 4)

    rec = {"iter": it, "family": family, "params": params, "proposed_by": src,
           "sharpe": round(m["sharpe"], 3), "cagr": round(m["cagr"], 4),
           "max_dd": round(m["max_dd"], 4), "oos_sharpe": round(m["oos"], 3),
           "round_trips": m["trips"], "trades": m["trades"],
           "excess_spy": m.get("excess", 0.0),
           "tmin": m.get("tmin", 0.0),
           "dsr": m.get("dsr", 0.0), "perm_p": m.get("perm_p", 1.0),
           "boot_p": m.get("boot_p", 1.0)}
    rec["dsr_fam"] = m["dsr"]
    rec["dsr_n"] = dsr_n
    rec["fam_trials"] = ev.FAM_TRIALS.get(family, 1)

    if not dry_run:
        try:
            from src.backtest.defend.trial_ledger import TrialLedger
            TrialLedger(path=str(ROOT / "run-logs" / "trials.jsonl")).append_experiment(
                strategy_id=f"{family}_real_{it}",
                params=params if isinstance(params, dict) else {},
                data_range="2019-01-02/2026-08-07",
                metrics={"sharpe": m.get("sharpe", 0.0),
                         "oos_sharpe": m.get("oos", 0.0),
                         "max_dd": m.get("max_dd", 0.0),
                         "family": family,
                         "best_regime": max(
                             ((m.get("regime_coverage", {}) or {}).items()),
                             key=lambda kv: (kv[1] is not None, kv[1] or 0.0),
                             default=(None, None))[0]},
                provider="evolve_real",
            )
        except Exception as e:  # noqa: BLE001 best-effort ledger, mirrors evolve_real
            ev.log(f"ledger append skipped iter={it}: {e}")
        try:
            with open(ev.HIST, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
        except OSError as e:
            ev.log(f"history write failed (disk?): {e}")
            raise

    # --- main gate: union tracks + overlays + WF + CPCV (all fail-closed) ---
    try:
        tracks, gate_reason = ev.apply_union_gate(ev.check_track(m))
    except Exception as e:  # noqa: BLE001 fail-closed abandon, intentional
        ev.log(f"iter={it} {family} track check error (fail-closed abandon): {e}")
        tracks, gate_reason = [], "error"
    overlays = (m.get("perm_p", 1.0) <= ev.PERM_P_MAX
                and m.get("boot_p", 1.0) <= ev.BOOT_P_MAX)

    wf_pass, wf_reason = False, "skipped (track/overlay gate failed)"
    _wf_avg, _wf_windows = 0.0, 0
    _wf_net = None
    if bool(tracks) and overlays:
        try:
            _wf_net = m.get("net")
            if _wf_net is None:
                raise ValueError("missing per-bar net returns")
            _wf_df = ev.pd.DataFrame({"ret": ev.pd.Series(_wf_net).fillna(0.0)})
            _wf_res = ev.WalkForwardValidator().validate(
                _wf_df, lambda d: float(ev.safe_sharpe(d["ret"])))
            wf_pass = _wf_res.get("status") == "PASSED"
            wf_reason = _wf_res.get("reason", "ok")
            _wf_avg = float(_wf_res.get("average_metric", 0.0))
            _wf_windows = int(_wf_res.get("windows_tested", 0))
        except Exception as e:  # noqa: BLE001 fail-closed
            wf_pass, wf_reason = False, f"error: {e}"

    cpcv_pass, cpcv_reason = False, "skipped (earlier gate failed)"
    _cpcv_pos, _cpcv_mean = 0, 0.0
    if bool(tracks) and overlays and wf_pass:
        try:
            from src.backtest.validators.statistical import StatisticalValidator
            _rets = ev.pd.Series(_wf_net).fillna(0.0).to_numpy()
            _splits = StatisticalValidator.combinatorial_purged_cv(len(_rets))
            if not _splits:
                raise ValueError("no CPCV splits")
            _block = [_rets[ev.np.asarray(ti, dtype=int)] for _, ti in _splits]
            _sharpes = [float(ev.safe_sharpe(ev.pd.Series(b))) for b in _block]
            _cpcv_pos = sum(1 for s in _sharpes if s > 0)
            _cpcv_mean = float(sum(_sharpes) / len(_sharpes))
            cpcv_pass = _cpcv_pos >= 7 and _cpcv_mean >= 0.30
            cpcv_reason = f"{_cpcv_pos}/10 positive, mean {_cpcv_mean:.2f}"
        except Exception as e:  # noqa: BLE001 fail-closed
            cpcv_pass, cpcv_reason = False, f"error: {e}"

    rec["wf_reason"] = wf_reason
    rec["cpcv_reason"] = cpcv_reason
    rec["cpcv_pos"] = _cpcv_pos
    rec["cpcv_mean"] = round(_cpcv_mean, 4)
    ok = bool(tracks) and overlays and wf_pass and cpcv_pass
    verdict = f"PROMOTE:{'+'.join(tracks)}" if ok else "abandon"
    ev.log(f"iter={it} {family} {params} src={src} sharpe={m['sharpe']:.2f} "
           f"dd={m['max_dd']:.3f} oos={m['oos']:.2f} trips={m['trips']} "
           f"excess={m.get('excess', 0.0):.1f} dsr={m.get('dsr', 0.0):.3f} "
           f"tmin={m.get('tmin', 0.0):.2f} dsr_fam={rec['dsr_fam']:.3f} "
           f"pp={m.get('perm_p', 1.0):.3f} bp={m.get('boot_p', 1.0):.3f} gate={gate_reason} "
           f"wf={'PASS' if wf_pass else 'FAIL'} avg={_wf_avg:.2f} n={_wf_windows} "
           f"cpcv={'PASS' if cpcv_pass else 'FAIL'} "
           f"pos={_cpcv_pos}/10 mean={_cpcv_mean:.2f} {verdict}"
           + (" [dry-run]" if dry_run else ""))

    if ok and not dry_run:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        try:
            reg_now = json.loads(ev.REG.read_text(encoding="utf-8"))
            dup = any(s.get("family") == family and s.get("status") == "paper"
                      and (s.get("metrics", {}) or {}).get("params") == params
                      for s in reg_now.get("strategies", []))
        except Exception:  # noqa: BLE001 dup check is best-effort, mirrors evolve_real
            dup = False
        if dup:
            ev.log(f"iter={it} {family} duplicate of alive paper entry; skip promote")
            return verdict
        ev.append_registry({
            "id": f"{family}_real_{ts}", "family": family, "method": "evolve_real_parallel",
            "status": "paper", "gates_passed": f"GATESPEC38:{'+'.join(tracks)}",
            "evolved_from": bred["bred_from"] if bred and bred.get("bred_from") else family,
            "metrics": {**rec, "proposed_by": src,
                        "tracks_cleared": len(tracks),
                        "regime_coverage": rec.get("regime_coverage", {}),
                        "regime_warn": bool(rec.get("regime_warn", False)),
                        "best_regime": max(
                            (rec.get("regime_coverage", {}) or {}).items(),
                            key=lambda kv: (kv[1] is not None, kv[1] or 0.0),
                            default=(None, None))[0],
                        "bench_sharpe": round(float(ev.safe_sharpe(
                            data["SPY"].pct_change().fillna(0.0))), 3)}})
        try:
            with open(ev.PROM, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
        except OSError:
            pass
    return verdict


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--iterations", type=int, default=200)
    ap.add_argument("--workers", type=int, default=0,
                    help="0 = min(4, cpu_count)")
    ap.add_argument("--batch-size", type=int, default=0,
                    help="0 = workers*4")
    ap.add_argument("--dry-run", action="store_true",
                    help="evaluate + gate in memory; write nothing; random proposals only")
    args = ap.parse_args()

    workers = args.workers or min(4, os.cpu_count() or 1)
    batch_size = args.batch_size or workers * 4
    if workers < 1 or batch_size < 1:
        raise SystemExit("workers and batch-size must be >= 1")

    if not args.dry_run and not ev.single_instance():
        ev.log("another evolve loop holds the lock; exiting")
        return 0

    rng = random.Random()  # nosec B311: parameter search, not cryptography
    ev.log(f"=== evolve_parallel START workers={workers} batch={batch_size} "
           f"iterations={args.iterations} dry_run={args.dry_run} ===")
    data = _load_data()
    mlp = ev.MLPBias()

    start_iter, hist_trials = 0, 0
    try:
        with open(ev.HIST, encoding="utf-8") as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                    start_iter = max(start_iter, int(row.get("iter", 0)))
                    hist_trials += 1
                    fam = row.get("family")
                    if fam in ev.FAMILIES:
                        ev.FAM_TRIALS[fam] = ev.FAM_TRIALS.get(fam, 0) + 1
                except ValueError:
                    continue
    except OSError:
        pass
    ev.TRIAL_COUNT[0] = hist_trials

    it = start_iter
    done = 0
    t_start = time.time()
    with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker) as ex:
        while done < args.iterations:
            if not args.dry_run and not ev.guards_ok():
                ev.log(f"iter={it} guardrail active (kill-switch or low disk); stopping finite run")
                break
            if args.dry_run:
                # Dry-run evaluates in memory only: no ledger, history, registry,
                # or pointer writes, and no live path exists in run_family. The
                # kill-switch/disk guard exists to protect writes and live
                #-adjacent state, so bypassing it here cannot promote anything.
                # Logged loudly on every batch so it is never silent.
                ev.log("DRY-RUN: guardrail check bypassed (no writes will occur)")
            this_batch = min(batch_size, args.iterations - done)
            if any((it + k) % ev.PRUNE_EVERY == 0 for k in range(1, this_batch + 1)):
                try:
                    from scripts.evolve_generations import main as prune
                    prune()
                except Exception as e:  # noqa: BLE001 prune is best-effort, mirrors evolve_real
                    ev.log(f"prune step skipped: {e}")
            mlp.retrain()
            _ = mlp  # deprecated, intentionally unused for steering (G6)

            planned = dict(ev.FAM_TRIALS)
            tasks, meta = [], {}
            for _ in range(this_batch):
                it += 1
                family, params, src, bred = _next_proposal(rng, planned, args.dry_run)
                tasks.append((it, family, params))
                meta[it] = (src, bred)
            t0 = time.time()
            results = list(ex.map(_eval_one, tasks))
            ev.log(f"batch iters {tasks[0][0]}..{tasks[-1][0]} evaluated by "
                   f"{workers} workers in {time.time()-t0:.1f}s")

            for idx, family, params, m, err in results:
                done += 1
                if err is not None or m is None:
                    ev.log(f"iter={idx} {family} backtest error (honest abandon): {err}")
                    continue
                src, bred = meta[idx]
                try:
                    _process_trial(idx, family, params, src, bred, m, data, args.dry_run)
                except OSError as e:
                    ev.log(f"history write failed (disk?): {e} -- aborting finite run")
                    return 1
    ev.log(f"=== evolve_parallel DONE {done} trials in {(time.time()-t_start)/60:.1f} min ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
