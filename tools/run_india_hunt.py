"""Run the frozen Indian hunt grids and record honest verdicts.

Discipline enforced here
------------------------
* The spec must be frozen (``verify_prereg_freeze``) BEFORE any grid runs.
  The spec SHA-256 is the binding contract; a post-hoc edit invalidates the
  hunt.
* Every combination in the frozen grid is evaluated and logged as a trial.
  Dropping a combination after seeing its result would silently deflate the
  trial count that DSR depends on.
* The best combination is selected by OOS Sharpe, then deflated by DSR using
  the FULL enumerated trial count.
* Verdict is mechanical: all 7 gates or HONEST_ABANDON. No "close enough".
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
import time
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, ".")

from src.backtest.india_hunt import (  # noqa: E402
    HuntConfig,
    apply_corporate_actions,
    load_bhavcopy_panel,
    run_india_hunt,
)
from src.data.india_corporate_actions import AdjustmentFactorTable  # noqa: E402
from src.ops.preregistration import verify_prereg_freeze  # noqa: E402

TRIAL_LEDGER = Path("run-logs/india_trials.jsonl")
RESULTS_DIR = Path("docs/data")


def _load_panels(adjust: bool = True):
    """Load and corporate-action-adjust the bhavcopy panels."""
    panels = load_bhavcopy_panel()
    close, tv = panels["close"], panels["tv"]

    if not adjust:
        return close, tv

    raw = pd.read_parquet("data/cache/nse_bhavcopy.parquet")
    raw["Date"] = pd.to_datetime(raw["Date"])
    isin_map = (
        raw[["Ticker", "ISIN"]]
        .dropna()
        .drop_duplicates(subset=["Ticker"], keep="last")
    )
    table = AdjustmentFactorTable.from_url()
    print(f"  factor table: {len(table.events)} events, coverage {table.coverage()}")
    close = apply_corporate_actions(close, isin_map, table)
    return close, tv


def _grid_from_spec(spec: dict) -> list[dict]:
    grid = spec["parameter_grid"]
    keys = list(grid.keys())
    combos = []
    for values in itertools.product(*(grid[k] for k in keys)):
        combos.append(dict(zip(keys, values)))
    return combos


def run_family(spec_path: str, perm_n: int | None = None) -> dict:
    """Evaluate one frozen family across its full grid."""
    spec = yaml.safe_load(Path(spec_path).read_text(encoding="utf-8"))
    family = spec["family"]

    # Binding pre-registration check. Raises if the spec was edited after freeze.
    verify_prereg_freeze(spec_path, cycle=217, docs_dir="docs/data")
    print(f"pre-registration verified for {family}")

    signal_name = (
        "momentum" if "momentum" in family else "near_52w_high"
    )
    split = spec["sample_split_rule"]
    thresholds = spec["gate_thresholds"]

    print("loading panels...")
    close, tv = _load_panels(adjust=True)
    print(f"  close panel {close.shape}")

    combos = _grid_from_spec(spec)
    n_trials = len(combos)
    declared = int(spec.get("trial_count", n_trials))
    if declared != n_trials:
        print(f"  WARNING: spec declares trial_count={declared} but grid has "
              f"{n_trials}; using the enumerated count")
        n_trials = len(combos)
    print(f"  grid: {n_trials} combinations (DSR uses this count)")

    TRIAL_LEDGER.parent.mkdir(parents=True, exist_ok=True)
    results = []
    t0 = time.time()

    for i, params in enumerate(combos, 1):
        cfg = HuntConfig(
            family=family,
            signal_name=signal_name,
            lookback_days=int(params["lookback_days"]),
            skip_days=int(params["skip_days"]),
            top_n=int(params["top_n"]),
            rebalance_days=int(params["rebalance_days"]),
            max_holding_days=max(63, int(params["rebalance_days"]) * 3),
            universe_size=200,
            liquidity_floor_rupees=10_000_000.0,
            liquidity_lookback_days=63,
            min_history_days=300,
            ticket_rupees=3500.0,
            broker="zerodha",
            is_start=split["is_start"],
            is_end=split["is_end"],
            oos_start=split["oos_start"],
            oos_end=split["oos_end"],
            perm_n=perm_n if perm_n is not None else int(thresholds["G4_perm_n_min"]),
            perm_seed=int(spec.get("seed", 20261206)),
            wf_folds=int(thresholds["G5_wf_min_folds"]),
            wf_purge_bars=int(thresholds["G5_wf_purge_bars"]),
            wf_embargo_bars=int(thresholds["G5_wf_embargo_bars"]),
        )

        try:
            res = run_india_hunt(close, tv, cfg, n_trials=n_trials)
        except Exception as exc:  # noqa: BLE001 - a failed trial is not a pass
            print(f"  [{i}/{n_trials}] {params} FAILED: {type(exc).__name__}: {exc}")
            results.append({"params": params, "error": f"{type(exc).__name__}: {exc}"})
            continue

        m = res.metrics
        print(
            f"  [{i}/{n_trials}] lb={params['lookback_days']:>3} "
            f"skip={params['skip_days']:>2} n={params['top_n']} "
            f"reb={params['rebalance_days']:>2} | "
            f"oos_sr={m['oos_sharpe']:>6.3f} t={m['oos_tstat']:>6.3f} "
            f"perm_p={m['perm_p']:>6.4f} dd={m['max_drawdown']:>6.3f} "
            f"excess={m['excess_bps']:>8.1f}bps dsr={m['dsr']:>5.3f} "
            f"trades={m['n_trades']:>4} -> {res.verdict}"
        )

        rec = {
            "family": family,
            "params": params,
            "verdict": res.verdict,
            "metrics": {
                k: (v if not isinstance(v, float) or pd.notna(v) else None)
                for k, v in m.items() if k != "wf"
            },
            "wf": m.get("wf", {}),
            "gates": res.gate_detail,
            "notes": res.notes,
        }
        results.append(rec)

        with TRIAL_LEDGER.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "family": family,
                "params": params,
                "oos_sharpe": m["oos_sharpe"],
                "oos_tstat": m["oos_tstat"],
                "perm_p": m["perm_p"],
                "verdict": res.verdict,
            }) + "\n")

    elapsed = time.time() - t0
    print(f"\n  grid complete in {elapsed/60:.1f} min")

    # Select best by OOS Sharpe among trials with a usable result.
    usable = [r for r in results if "metrics" in r and r["metrics"].get("oos_sharpe") is not None]
    if not usable:
        print("  no usable trials")
        return {"family": family, "verdict": "HONEST_ABANDON", "reason": "no_usable_trials"}

    best = max(usable, key=lambda r: r["metrics"]["oos_sharpe"])
    best_sr = best["metrics"]["oos_sharpe"]
    best_ds = best["metrics"]["dsr"]
    print(f"  best params: {best['params']}")
    print(f"  best oos_sharpe={best_sr:.3f} dsr={best_ds:.3f} "
          f"t={best['metrics']['oos_tstat']:.3f} perm_p={best['metrics']['perm_p']:.4f}")
    print(f"  best gates: {best['gates']}")

    # Mechanical verdict: the BEST trial must pass all gates. A family passes
    # only if its selected parameter set passes; picking the best of many and
    # then ignoring the failures is exactly the overfitting this gate exists
    # to prevent.
    verdict = "PASS" if best["gates"].get("ALL") else "HONEST_ABANDON"
    failed = [k for k, v in best["gates"].items() if not v and k != "ALL"]

    summary = {
        "family": family,
        "spec_path": spec_path,
        "verdict": verdict,
        "failed_gates": failed,
        "n_trials": n_trials,
        "best_params": best["params"],
        "best_metrics": best["metrics"],
        "best_gates": best["gates"],
        "framework": "india-venue-2026-12-06",
        "data": "NSE bhavcopy 2015-01-01..2026-11-30, 2941 sessions, 3880 symbols",
        "elapsed_min": round(elapsed / 60, 1),
        "paper_only": True,
        "live_trading_enabled": False,
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"cycle217_india_eval_{family}.json"
    out.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(f"  wrote {out}")
    print(f"  VERDICT: {verdict}")
    if failed:
        print(f"  failed gates: {', '.join(failed)}")
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", required=True,
                    choices=["india_momentum_6_12m", "india_near_52w_high", "all"])
    ap.add_argument("--perm-n", type=int, default=None,
                    help="override permutation count (default: frozen threshold)")
    args = ap.parse_args()

    specs = {
        "india_momentum_6_12m": "strategies/india_momentum_h1.yaml",
        "india_near_52w_high": "strategies/india_52wh_h1.yaml",
    }
    todo = list(specs) if args.family == "all" else [args.family]

    summaries = []
    for fam in todo:
        print("=" * 78)
        print(f"FAMILY: {fam}")
        print("=" * 78)
        summaries.append(run_family(specs[fam], perm_n=args.perm_n))

    print()
    print("=" * 78)
    print("HUNT SUMMARY")
    print("=" * 78)
    for s in summaries:
        print(f"  {s['family']:26s} {s['verdict']:16s} "
              f"trials={s.get('n_trials')} failed={s.get('failed_gates')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
