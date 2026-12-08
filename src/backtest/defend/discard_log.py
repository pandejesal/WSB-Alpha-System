"""Failure Ledger ΓÇö honest-failure recording for hunt factory.

Every gate decision must be traceable to a complete ledger trail. The live
trial ledger (``run-logs/trials.jsonl``, owned by the hunt/evolve engine via
``src.backtest.defend.trial_ledger.TrialLedger``) records candidates that
were evaluated. Rejected candidates that never reach the trial ledger ΓÇö
hunt ``collect`` validation rejections, ``HONEST_ABANDON`` records ΓÇö left no
row anywhere, so the discard count N could never be audited.

This module records those rejected-candidate fingerprints (spec hash,
verdict, failed terms, timestamp) to a SEPARATE file ΓÇö default
``run-logs/failures.jsonl``, overridable via the ``FAILURE_LEDGER_PATH``
env var or an explicit ``path`` argument. It NEVER touches the live
``run-logs/trials.jsonl``.

Fail-open by contract: every public helper catches its own exceptions and
returns ``None`` on failure. Logging must never break the caller.

Discard ledger (hunt ``collect`` rejections, ``HONEST_ABANDON`` records):
same fail-open contract under ``DISCARD_LEDGER_PATH`` (default
``run-logs/discards.jsonl``) via ``append_discard`` / ``load_discards`` /
``resolve_discard_path``. It NEVER touches ``run-logs/trials.jsonl``.

Dependencies: stdlib only (hashlib, json, os, time). No third-party imports.
"""

from __future__ import annotations

import hashlib
import json
import os
import time

DEFAULT_FAILURE_PATH = "run-logs/failures.jsonl"
FAILURE_LEDGER_ENV = "FAILURE_LEDGER_PATH"

DEFAULT_DISCARD_PATH = "run-logs/discards.jsonl"
DISCARD_LEDGER_ENV = "DISCARD_LEDGER_PATH"


def _utcnow() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def resolve_failure_path(path: str | None = None) -> str:
    """Failure file in effect: explicit ``path`` > env > default."""
    if path:
        return path
    return os.environ.get(FAILURE_LEDGER_ENV, DEFAULT_FAILURE_PATH)


def spec_sha256_of(spec_path: str) -> str | None:
    """sha256 hex of the spec file under the same scheme as
    ``record_evaluation``'s ``spec_fingerprint`` (text-mode read with
    universal newlines, utf-8 encoded). Text mode matters: a CRLF file on
    disk must fingerprint identically to the eval JSON it pairs with.
    ``None`` when unreadable ΓÇö the caller still logs the row with an empty
    fingerprint rather than dropping the failure."""
    try:
        with open(spec_path, "r", encoding="utf-8") as fh:
            return hashlib.sha256(fh.read().encode("utf-8")).hexdigest()
    except Exception:  # noqa: BLE001 - fingerprint is best-effort
        return None


def append_failure(
    hunt_id: str,
    spec_sha256: str | None,
    status: str,
    failed_gates: list[dict] | str,
    failure_stage: str,
    failure_reason: str,
    lessons: str,
    would_retry: bool,
    what_changes: str,
    zombie_guard: bool = False,
    parent_hunt: str | None = None,
    path: str | None = None,
) -> str | None:
    """Append one failure row; return its ``failure_id`` (sha256 hex).

    ``failed_gates`` is a list of dicts with gate details:
    [{"gate": 7, "name": "Decay-Adjusted Sharpe", "actual": 0.42, "threshold": 0.50}, ...]
    or a single string wrapped. Never raises: any failure returns ``None``.
    """
    try:
        if not isinstance(hunt_id, str) or not hunt_id.strip():
            return None
        if isinstance(failed_gates, str):
            failed_gates = [{"gate": "unknown", "detail": failed_gates}]
        failed_gates = [dict(g) if isinstance(g, dict) else {"gate": "unknown", "detail": str(g)} for g in (failed_gates or [])]
        if not failed_gates:
            failed_gates = [{"gate": "unknown", "detail": "unspecified"}]
        
        row = {
            "failure_id": hashlib.sha256(
                f"{hunt_id}|{spec_sha256 or ''}|{status}|"
                f"{json.dumps(failed_gates, sort_keys=True)}|{_utcnow()}".encode("utf-8")
            ).hexdigest(),
            "timestamp": _utcnow(),
            "hunt_id": hunt_id,
            "spec_sha256": spec_sha256 or "",
            "status": str(status),  # FAILED_GATE | FAILED_REPLICATION | ABANDONED | SUPERSEDED
            "failed_gates": failed_gates,
            "failure_stage": str(failure_stage),  # freeze | run | collect | evaluate
            "failure_reason": str(failure_reason),  # mechanical | methodological
            "lessons": str(lessons),
            "would_retry": bool(would_retry),
            "what_changes": str(what_changes),
            "zombie_guard": bool(zombie_guard),
            "parent_hunt": parent_hunt or "",
        }
        failure_path = resolve_failure_path(path)
        parent = os.path.dirname(os.path.abspath(failure_path)) or os.curdir
        os.makedirs(parent, exist_ok=True)
        with open(failure_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, separators=(",", ":")) + "\n")
        return row["failure_id"]
    except Exception:  # noqa: BLE001 - failure logging is fail-open
        return None


def load_failures(path: str | None = None) -> list[dict]:
    """Read every failure row back ([] when the file does not exist).

    Corrupt lines are skipped. Never raises.
    """
    try:
        failure_path = resolve_failure_path(path)
        if not os.path.exists(failure_path):
            return []
        rows: list[dict] = []
        with open(failure_path, "r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    row = json.loads(stripped)
                except (ValueError, TypeError):
                    continue
                if isinstance(row, dict):
                    rows.append(row)
        return rows
    except Exception:  # noqa: BLE001 - reads are best-effort
        return []


def get_failure_lessons(family: str | None = None, path: str | None = None) -> list[str]:
    """Extract lessons from failure ledger for a family (or all).
    
    Returns list of lesson strings for feeding into future briefs' dedup section.
    """
    failures = load_failures(path)
    lessons = []
    for f in failures:
        if family and f.get("hunt_id", "").startswith(family):
            lessons.append(f.get("lessons", ""))
        elif not family:
            lessons.append(f.get("lessons", ""))
    return [l for l in lessons if l]


def check_zombie_guard(hunt_id: str, path: str | None = None) -> bool:
    """Check if same hypothesis retried >2x without structural change.

    Returns True if zombie guard should trigger (block retry).
    """
    failures = load_failures(path)
    same_hypothesis = [f for f in failures if f.get("hunt_id") == hunt_id]
    return len(same_hypothesis) > 2


def resolve_discard_path(path: str | None = None) -> str:
    """Discard file in effect: explicit ``path`` > env > default."""
    if path:
        return path
    return os.environ.get(DISCARD_LEDGER_ENV, DEFAULT_DISCARD_PATH)


def append_discard(
    strategy_id: str,
    spec_sha256: str | None,
    verdict: str,
    failed_terms: list[str] | str,
    provider: str,
    path: str | None = None,
) -> str | None:
    """Append one discard row; return its ``discard_id`` (sha256 hex).

    ``failed_terms`` is a list of short human-readable strings
    (e.g. ``["dsr<0.90", "perm_p=0.51"]``); a single string is wrapped.
    Blank ``strategy_id`` refuses the row (``None``). Never raises: any
    write failure returns ``None`` so logging never breaks the caller.
    """
    try:
        if not isinstance(strategy_id, str) or not strategy_id.strip():
            return None
        if isinstance(failed_terms, str):
            failed_terms = [failed_terms]
        terms = [t if isinstance(t, str) else str(t) for t in (failed_terms or [])]
        timestamp = _utcnow()
        row = {
            "discard_id": hashlib.sha256(
                f"{strategy_id}|{spec_sha256 or ''}|{verdict}|"
                f"{json.dumps(terms, sort_keys=True)}|{timestamp}".encode("utf-8")
            ).hexdigest(),
            "timestamp": timestamp,
            "strategy_id": strategy_id,
            "spec_sha256": spec_sha256 or "",
            "verdict": str(verdict),
            "provider": str(provider),
            "failed_terms": terms,
        }
        discard_path = resolve_discard_path(path)
        parent = os.path.dirname(os.path.abspath(discard_path)) or os.curdir
        os.makedirs(parent, exist_ok=True)
        with open(discard_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, separators=(",", ":")) + "\n")
        return row["discard_id"]
    except Exception:  # noqa: BLE001 - discard logging is fail-open
        return None


def load_discards(path: str | None = None) -> list[dict]:
    """Read every discard row back ([] when the file does not exist).

    Corrupt lines are skipped. Never raises.
    """
    try:
        discard_path = resolve_discard_path(path)
        if not os.path.exists(discard_path):
            return []
        rows: list[dict] = []
        with open(discard_path, "r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    row = json.loads(stripped)
                except (ValueError, TypeError):
                    continue
                if isinstance(row, dict):
                    rows.append(row)
        return rows
    except Exception:  # noqa: BLE001 - reads are best-effort
        return []
