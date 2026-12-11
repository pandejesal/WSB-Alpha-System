"""Backfill missing gate-evidence fields in strategies/registry.json from eval JSONs.

Registry rows historically store only sharpe/max_dd/oos/perm_p/trips/excess,
so verdicts cannot be reproduced from stored data (no boot_p, dsr, oos_tstat,
wf_status). This script copies those RAW numeric fields out of each row's
eval_file into row metrics. It never overwrites an existing value and never
recomputes verdict/gates_passed/status.

Usage:
    python tools/backfill_registry_gates.py            # dry run (default)
    python tools/backfill_registry_gates.py --apply    # write (backup first)
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "strategies" / "registry.json"
BACKUP = ROOT / "strategies" / "registry.json.bak-20261211-pre-gates-backfill.json"

ALIASES: dict[str, list[str]] = {
    "boot_p": ["boot_p", "boot", "bootstrap_p", "boot_pvalue"],
    "dsr": ["dsr", "dsr_lineage"],
    "oos_tstat": ["oos_tstat", "hac_tstat", "tstat", "t_stat"],
    "wf_consistency": ["consistency_score", "wf_consistency", "consistency"],
}


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _find_numeric(node: Any, aliases: list[str]) -> float | int | None:
    """First numeric value for any alias key, alias priority over position."""
    for alias in aliases:
        hit = _search_key(node, alias)
        if hit is not None:
            return hit
    return None


def _search_key(node: Any, key: str) -> float | int | None:
    if isinstance(node, dict):
        if key in node and _is_number(node[key]):
            return node[key]
        for v in node.values():
            hit = _search_key(v, key)
            if hit is not None:
                return hit
    elif isinstance(node, list):
        for v in node:
            hit = _search_key(v, key)
            if hit is not None:
                return hit
    return None


def _boot_from_gates_table(ev: dict) -> float | None:
    table = ev.get("gates_table")
    if not isinstance(table, dict):
        return None
    for k, v in table.items():
        if "boot" in str(k).lower() and isinstance(v, str):
            m = re.match(r"\s*([0-9]*\.?[0-9]+)", v)
            if m:
                return float(m.group(1))
    return None


def _wf_status(ev: dict) -> str | None:
    wf = ev.get("wf")
    if isinstance(wf, dict) and isinstance(wf.get("status"), str):
        return wf["status"]
    overlays = ev.get("overlays")
    if isinstance(overlays, dict) and isinstance(overlays.get("wf_ok"), bool):
        return "PASSED" if overlays["wf_ok"] else "FAILED"
    metrics = ev.get("metrics")
    if isinstance(metrics, dict) and isinstance(metrics.get("wf_status"), str):
        return metrics["wf_status"]
    return None


def _framework(row: dict, ev: dict) -> str | None:
    for src in (row, ev):
        for key in ("framework_version", "framework"):
            v = src.get(key)
            if isinstance(v, str) and v:
                return v
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true",
                    help="write changes (backs up registry first); default is dry-run")
    args = ap.parse_args()

    if not REGISTRY.exists():
        print(f"registry absent: {REGISTRY}")
        return 1
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
    rows = reg.get("strategies")
    if not isinstance(rows, list):
        raise TypeError(f"registry has no strategies list: {REGISTRY}")

    filled: dict[str, int] = {k: 0 for k in [*ALIASES, "wf_status", "gate_framework"]}
    skipped: list[str] = []
    changed = 0

    for row in rows:
        if not isinstance(row, dict):
            continue
        eval_file = row.get("eval_file")
        if not isinstance(eval_file, str) or not eval_file:
            skipped.append(f"{row.get('id')}: no eval_file")
            continue
        ev_path = ROOT / eval_file
        if not ev_path.exists():
            skipped.append(f"{row.get('id')}: eval missing {eval_file}")
            continue
        try:
            ev = json.loads(ev_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            skipped.append(f"{row.get('id')}: eval unreadable ({type(exc).__name__})")
            continue
        if not isinstance(ev, dict):
            skipped.append(f"{row.get('id')}: eval not an object")
            continue

        metrics = row.setdefault("metrics", {})
        if not isinstance(metrics, dict):
            skipped.append(f"{row.get('id')}: metrics not an object")
            continue
        row_changed = False
        for field, aliases in ALIASES.items():
            if field in metrics:
                continue
            val = _find_numeric(ev, aliases)
            if val is None and field == "boot_p":
                val = _boot_from_gates_table(ev)
            if val is not None:
                metrics[field] = val
                filled[field] += 1
                row_changed = True
        if "wf_status" not in metrics:
            wf_status = _wf_status(ev)
            if wf_status is not None:
                metrics["wf_status"] = wf_status
                filled["wf_status"] += 1
                row_changed = True
        if "gate_framework" not in row:
            fw = _framework(row, ev)
            if fw is not None:
                row["gate_framework"] = fw
                filled["gate_framework"] += 1
                row_changed = True
        if row_changed:
            changed += 1

    print(f"rows={len(rows)} changed={changed}")
    print("filled:", filled)
    print(f"skipped={len(skipped)}")
    for s in skipped[:20]:
        print(f"  SKIP {s}")

    if not args.apply:
        print("DRY RUN (no writes). Rerun with --apply to backfill.")
        return 0

    if BACKUP.exists():
        print(f"backup already exists, refusing to overwrite: {BACKUP}")
        return 1
    shutil.copyfile(REGISTRY, BACKUP)
    print(f"backup: {BACKUP}")
    tmp = REGISTRY.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
    tmp.replace(REGISTRY)

    check = json.loads(REGISTRY.read_text(encoding="utf-8"))
    assert len(check.get("strategies", [])) == len(rows), "row count changed!"
    print(f"APPLIED: {REGISTRY} reloaded ok, rows={len(check['strategies'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
