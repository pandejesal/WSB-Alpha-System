"""Backfill missing gate-evidence fields in strategies/registry.json from eval JSONs.

Copies RAW fields (boot_p, dsr, oos_tstat, wf_status, wf_consistency) from each
row's eval_file into row metrics, and framework_version to the row top level.
Never overwrites an existing value, never recomputes verdicts.

Anti-poison rules (from registry audit 2026-12-11):
- Report-shaped evals (document root has walk_forward + permutation) store a
  root-level ``dsr`` that is actually walk_forward.sharpe_ratio. Document-root
  scalars of report-shaped files are rejected; only accepted metric containers
  (metrics/best_metrics/w11_metrics/fresh_run/checks/overlays/wf/walk_forward,
  or a dict carrying metric markers and not under a denied segment) contribute.
- Denied path segments (permutation/null/shuffles/...) are never descended.
- fresh_run subtrees: only the child matching the row id (or a sole child).
- Boolean WF proxies (overlays.wf_ok, best_gates.G5_walk_forward) are written
  as PASSED_PROXY / FAILED_PROXY, never plain PASSED/FAILED.

Usage:
    python tools/backfill_registry_gates.py            # dry run (default)
    python tools/backfill_registry_gates.py --apply    # write (lock+backup+verify)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "strategies" / "registry.json"
BACKUP_DIR = ROOT / "strategies" / "backups"
LOCK_PATH = ROOT / "strategies" / ".registry.lock"
TMP_PATH = ROOT / "strategies" / ".registry.json.tmp"

DENY_SEGMENTS = {"permutation", "permutations", "null", "nulls", "shuffles", "bootstrap_samples"}
CONTAINER_NAMES = {"metrics", "best_metrics", "w11_metrics", "fresh_run", "checks", "overlays", "walk_forward", "wf"}
METRIC_MARKERS = {"sharpe", "sharpe_ratio", "max_dd", "max_drawdown", "max_drawdown_pct", "oos", "oos_sharpe"}

ALIASES: dict[str, list[str]] = {
    "boot_p": ["boot_p", "bootstrap_p", "boot_pvalue", "boot_p_value", "bootstrap_p_value",
               "gate2_is_bootstrap_p", "gate2_is_stationary_bootstrap_p_le_0_05"],
    "dsr": ["dsr", "dsr_lineage", "deflated_sharpe", "deflated_sharpe_ratio"],
    "oos_tstat": ["oos_tstat", "oos_t_stat", "oos_tstatistic", "oos_hac_tstat", "hac_tstat", "tstat", "t_stat"],
    "wf_consistency": ["wf_consistency", "consistency_score"],
}
DSR_REGEX = re.compile(r"^dsr_(fam_N|N)?\d+$")
RANGES: dict[str, tuple[float, float]] = {
    "boot_p": (0.0, 1.0),
    "dsr": (0.0, 1.0),
    "oos_tstat": (-50.0, 50.0),
    "wf_consistency": (0.0, 1000.0),
}
ALLOWED_NEW_METRIC_KEYS = {"boot_p", "dsr", "oos_tstat", "wf_status", "wf_consistency"}


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _valid(field: str, v: Any) -> bool:
    if not _is_number(v):
        return False
    lo, hi = RANGES[field]
    return lo <= float(v) <= hi


def _container_priority(path: tuple) -> int:
    segs = {str(s) for s in path}
    if segs & {"metrics", "best_metrics", "w11_metrics"}:
        return 0
    if "fresh_run" in segs or "checks" in segs:
        return 1
    if "overlays" in segs or "wf" in segs or not path:
        return 2
    if "walk_forward" in segs:
        return 3
    return 4


def _accepted(path: tuple, node: dict, is_report_root: bool) -> bool:
    if any(str(s) in DENY_SEGMENTS for s in path):
        return False
    if is_report_root and not path:
        return False
    if path and str(path[-1]) in CONTAINER_NAMES:
        return True
    if any(str(s) in CONTAINER_NAMES for s in path):
        return True
    return bool(METRIC_MARKERS & set(node.keys()))


def _alias_rank(field: str, key: str) -> int | None:
    aliases = ALIASES[field]
    if key in aliases:
        return aliases.index(key)
    if field == "dsr" and DSR_REGEX.match(key):
        return len(aliases)
    return None


def _collect(ev: dict, row_id: str) -> dict[str, list[tuple]]:
    """field -> [(alias_rank, container_priority, path_len, order, value, path_str)]"""
    is_report_root = isinstance(ev, dict) and "walk_forward" in ev and "permutation" in ev
    found: dict[str, list[tuple]] = {f: [] for f in ALIASES}
    counter = [0]

    def walk(node: Any, path: tuple) -> None:
        if isinstance(node, dict):
            if any(str(s) in DENY_SEGMENTS for s in path):
                return
            # fresh_run ambiguity: only descend into the row-id child (or sole child)
            if path and str(path[-1]) == "fresh_run":
                if row_id in node:
                    node = {row_id: node[row_id]}
                elif len(node) != 1:
                    return
            if _accepted(path, node, is_report_root):
                prio = _container_priority(path)
                for key, val in node.items():
                    if not isinstance(key, str):
                        continue
                    value = val
                    if isinstance(value, dict) and _is_number(value.get("value")):
                        value = value["value"]
                    if not _is_number(value):
                        continue
                    for field in ALIASES:
                        rank = _alias_rank(field, key)
                        if rank is not None and _valid(field, value):
                            found[field].append(
                                (rank, prio, len(path), counter[0], float(value), "/".join(map(str, path + (key,)))))
                            counter[0] += 1
            for k, v in node.items():
                walk(v, path + (k,))
        elif isinstance(node, list):
            if any(str(s) in DENY_SEGMENTS for s in path):
                return
            for i, v in enumerate(node):
                walk(v, path + (i,))

    walk(ev, ())
    return found


def _gates_table_value(ev: dict, pattern: str) -> float | None:
    table = ev.get("gates_table")
    if not isinstance(table, dict):
        return None
    for k, v in table.items():
        if re.match(pattern, str(k)) and isinstance(v, str):
            m = re.match(r"\s*([0-9]*\.?[0-9]+)", v)
            if m:
                return float(m.group(1))
    return None


def _failed_gate_value(ev: dict, gate: str, name_pat: str | None = None) -> float | None:
    gates = ev.get("failed_gates")
    if not isinstance(gates, list):
        return None
    for g in gates:
        if not isinstance(g, dict) or str(g.get("gate")) != gate:
            continue
        if name_pat and not re.search(name_pat, str(g.get("name", "")), re.IGNORECASE):
            continue
        if _is_number(g.get("actual")):
            return float(g["actual"])
    return None


def _pick(field: str, candidates: list[tuple], ev: dict) -> tuple[float | None, str | None]:
    if candidates:
        best = min(candidates, key=lambda c: (c[0], c[1], c[2], c[3]))
        return best[4], best[5]
    if field == "boot_p":
        v = _gates_table_value(ev, r"^G5_boot(_|$)")
        return (v, "gates_table") if v is not None and _valid(field, v) else (None, None)
    if field == "dsr":
        v = _gates_table_value(ev, r"^(G5_dsr|dsr)$")
        if v is not None and _valid(field, v):
            return v, "gates_table"
        v = _failed_gate_value(ev, "G9")
        return (v, "failed_gates.G9") if v is not None and _valid(field, v) else (None, None)
    if field == "oos_tstat":
        v = _failed_gate_value(ev, "G3", r"t\.?stat")
        return (v, "failed_gates.G3") if v is not None and _valid(field, v) else (None, None)
    return None, None


def _wf_status(ev: dict, cands_wf: list[tuple]) -> str | None:
    metrics = ev.get("metrics") if isinstance(ev.get("metrics"), dict) else {}
    wf = ev.get("wf") if isinstance(ev.get("wf"), dict) else {}

    def norm(raw: Any) -> str | None:
        if not isinstance(raw, str) or not raw.strip():
            return None
        s = raw.strip().upper()
        if s.startswith("PASS"):
            return "PASSED"
        if s.startswith("FAIL"):
            return "FAILED"
        return s[:40]

    for raw in (metrics.get("wf_status"), wf.get("status")):
        got = norm(raw)
        if got:
            return got
    table = ev.get("gates_table")
    if isinstance(table, dict):
        for k, v in table.items():
            if str(k).upper() == "WF" and isinstance(v, str):
                got = norm(v)
                if got:
                    return got
    overlays = ev.get("overlays") if isinstance(ev.get("overlays"), dict) else {}
    if isinstance(overlays.get("wf_ok"), bool):
        return "PASSED_PROXY" if overlays["wf_ok"] else "FAILED_PROXY"
    best_gates = ev.get("best_gates") if isinstance(ev.get("best_gates"), dict) else {}
    if isinstance(best_gates.get("G5_walk_forward"), bool):
        return "PASSED_PROXY" if best_gates["G5_walk_forward"] else "FAILED_PROXY"
    return None


def _wf_consistency_string_fallback(ev: dict) -> float | None:
    texts: list[str] = []
    wf = ev.get("wf") if isinstance(ev.get("wf"), dict) else {}
    metrics = ev.get("metrics") if isinstance(ev.get("metrics"), dict) else {}
    for src in (wf.get("reason"), metrics.get("wf_reason")):
        if isinstance(src, str):
            texts.append(src)
    abandons = ev.get("abandon_reasons")
    if isinstance(abandons, list):
        texts.extend(s for s in abandons if isinstance(s, str))
    for t in texts:
        m = re.search(r"consistency\s+([0-9]+(?:\.[0-9]+)?)", t, re.IGNORECASE)
        if m:
            v = float(m.group(1))
            if _valid("wf_consistency", v):
                return v
    return None


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify(old_rows: list, new_rows: list) -> None:
    if len(old_rows) != len(new_rows):
        raise ValueError("row count changed")
    if [r.get("id") for r in old_rows] != [r.get("id") for r in new_rows]:
        raise ValueError("row order changed")
    for old, new in zip(old_rows, new_rows, strict=True):
        for k, v in old.items():
            if k == "metrics" and isinstance(v, dict):
                for mk, mv in v.items():
                    if (new.get("metrics") or {}).get(mk) != mv:
                        raise ValueError(f"pre-existing metric changed: {old.get('id')}.{mk}")
            elif new.get(k) != v:
                raise ValueError(f"pre-existing field changed: {old.get('id')}.{k}")
        extra_metrics = set((new.get("metrics") or {}).keys()) - set((old.get("metrics") or {}).keys())
        if not extra_metrics <= ALLOWED_NEW_METRIC_KEYS:
            raise ValueError(f"unexpected new metric keys: {old.get('id')} {extra_metrics}")
        extra_top = set(new.keys()) - set(old.keys())
        if not extra_top <= {"framework_version"}:
            raise ValueError(f"unexpected new top-level keys: {old.get('id')} {extra_top}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="write changes (lock+backup+verify); default dry-run")
    ap.add_argument("--only", default="", help="comma-separated row ids to limit to")
    ap.add_argument("--break-lock", action="store_true", help="remove a stale lock file before applying")
    args = ap.parse_args()

    if not REGISTRY.exists():
        print(f"registry absent: {REGISTRY}")
        return 1
    sha_before = _sha256(REGISTRY)
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
    rows = reg.get("strategies")
    if not isinstance(rows, list):
        raise TypeError(f"registry has no strategies list: {REGISTRY}")
    ids = [r.get("id") for r in rows if isinstance(r, dict)]
    if len(ids) != len(set(ids)):
        print("ABORT: duplicate row ids in registry")
        return 2
    only = {s for s in args.only.split(",") if s}

    filled: dict[str, int] = {f: 0 for f in [*ALIASES, "wf_status", "framework_version"]}
    anomalies: list[str] = []
    skipped: list[str] = []
    changed = 0

    for row in rows:
        if not isinstance(row, dict) or (only and row.get("id") not in only):
            continue
        eval_file = row.get("eval_file")
        if not isinstance(eval_file, str) or not eval_file:
            skipped.append(f"{row.get('id')}: no eval_file")
            continue
        ev_path = (ROOT / eval_file.replace("\\", "/")).resolve()
        try:
            ev_path.relative_to(ROOT.resolve())
        except ValueError:
            skipped.append(f"{row.get('id')}: eval path escapes repo root")
            continue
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

        # SUSPECT audit (no mutation): pre-existing dsr equals report-root artifact
        is_report = "walk_forward" in ev and "permutation" in ev
        cur_metrics = row.get("metrics") if isinstance(row.get("metrics"), dict) else {}
        root_dsr = ev.get("dsr")
        if is_report and _is_number(root_dsr) and _is_number(cur_metrics.get("dsr")) \
                and abs(float(cur_metrics["dsr"]) - float(root_dsr)) <= 1e-9:
            anomalies.append(f"SUSPECT_REPORT_ROOT_DSR {row.get('id')}: dsr={root_dsr}")

        metrics = row.setdefault("metrics", {})
        if not isinstance(metrics, dict):
            skipped.append(f"{row.get('id')}: metrics not an object")
            continue
        row_changed = False
        cands = _collect(ev, str(row.get("id")))
        for field in ALIASES:
            if field in metrics:
                continue
            val, _src = _pick(field, cands.get(field, []), ev)
            if val is None and field == "wf_consistency":
                val = _wf_consistency_string_fallback(ev)
            if val is not None:
                metrics[field] = val
                filled[field] += 1
                row_changed = True
        if "wf_status" not in metrics:
            wf_status = _wf_status(ev, cands.get("wf_consistency", []))
            if wf_status is not None:
                metrics["wf_status"] = wf_status
                filled["wf_status"] += 1
                row_changed = True
        if "framework_version" not in row:
            fw = ev.get("framework_version") or ev.get("framework")
            if isinstance(fw, str) and fw:
                row["framework_version"] = fw
                filled["framework_version"] += 1
                row_changed = True
        if row_changed:
            changed += 1

    print(f"rows={len(rows)} changed={changed}")
    print("filled:", filled)
    print(f"anomalies={len(anomalies)}")
    for a in anomalies[:20]:
        print(f"  ANOMALY {a}")
    print(f"skipped={len(skipped)}")
    for s in skipped[:20]:
        print(f"  SKIP {s}")

    if not args.apply:
        print("DRY RUN (no writes). Rerun with --apply to backfill.")
        return 0

    if LOCK_PATH.exists():
        if not args.break_lock:
            print(f"ABORT: lock exists: {LOCK_PATH} (use --break-lock only if stale)")
            return 2
        LOCK_PATH.unlink()
    fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    try:
        if _sha256(REGISTRY) != sha_before:
            print("ABORT: registry changed since read (concurrent writer)")
            return 2
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        backup = BACKUP_DIR / f"registry.{stamp}.json"
        if backup.exists():
            print(f"ABORT: backup already exists: {backup}")
            return 2
        shutil.copy2(REGISTRY, backup)
        (BACKUP_DIR / f"registry.{stamp}.json.sha256").write_text(sha_before + "\n", encoding="utf-8")
        print(f"backup: {backup}")
        with TMP_PATH.open("w", encoding="utf-8") as f:
            json.dump(reg, f, indent=1, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        TMP_PATH.replace(REGISTRY)
        new_rows = json.loads(REGISTRY.read_text(encoding="utf-8")).get("strategies", [])
        _verify(rows, new_rows)
        print(f"APPLIED: {REGISTRY} reloaded+verified ok, rows={len(new_rows)}")
        return 0
    finally:
        LOCK_PATH.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
