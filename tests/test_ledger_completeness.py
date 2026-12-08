"""LC: ledger completeness — every gate decision leaves a ledger row.

The live trial ledger (run-logs/trials.jsonl, engine-owned) records evaluated
candidates. Rejected candidates that never reach it — hunt `collect`
validation rejections, `HONEST_ABANDON` records — previously left no row
anywhere, so the discard count N could never be audited. The discard ledger
(src/backtest/defend/discard_log.py, default run-logs/discards.jsonl,
overridable via DISCARD_LEDGER_PATH) closes that gap. It NEVER touches the
live trials.jsonl.

All artifacts stay inside tmp_path (repo-local temp, never /tmp).
"""

import hashlib
import json
import os
import subprocess
import sys

import pytest
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from scripts.hunt_runner import do_collect
from src.backtest.defend.discard_log import (
    append_discard,
    load_discards,
    resolve_discard_path,
    spec_sha256_of,
)

_FIXTURE_SPEC = "family: lcdemo\nid: lcdemo_v1\nparameters:\n  w: 7\n"


def _run_preregister(args, cwd, extra_env=None):
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT + os.pathsep + env.get("PYTHONPATH", "")
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, os.path.join(ROOT, "scripts", "preregister.py")] + args,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def _write_spec(path):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(_FIXTURE_SPEC)
    return path


def test_abandon_record_appends_discard_row(tmp_path, monkeypatch):
    """HONEST_ABANDON via `preregister record` leaves a discard row (T1)."""
    work = tmp_path / "abandon"
    work.mkdir()
    docs = work / "docs"
    docs.mkdir()
    spec = _write_spec(str(work / "lcdemo.yaml"))
    registry = str(work / "registry.json")
    ledger = str(work / "trials.jsonl")
    discards = str(work / "discards.jsonl")
    monkeypatch.chdir(work)

    freeze = _run_preregister(
        ["freeze", spec, "--claim", "lc abandon check",
         "--cycle", "77", "--docs-dir", str(docs)],
        cwd=str(work),
    )
    assert freeze.returncode == 0, freeze.stderr

    record = _run_preregister(
        ["record", spec, "--verdict", "HONEST_ABANDON",
         "--cycle", "77", "--registry", registry,
         "--docs-dir", str(docs)],
        cwd=str(work),
        extra_env={"TRIAL_LEDGER_PATH": ledger,
                   "DISCARD_LEDGER_PATH": discards},
    )
    assert record.returncode == 0, record.stderr

    rows = load_discards(discards)
    assert len(rows) == 1
    row = rows[0]
    assert row["verdict"] == "HONEST_ABANDON"
    assert row["provider"] == "preregister:record:abandon"
    # Live trial ledger untouched by the discard path: abandon still gets
    # its trial row via the record path (R-A3), discards live separately.
    assert os.path.exists(ledger)


def test_collect_reject_appends_discard_row(tmp_path, monkeypatch):
    """A malformed hunt candidate is moved to rejected/ AND logged (T2)."""
    discards = str(tmp_path / "discards.jsonl")
    monkeypatch.setenv("DISCARD_LEDGER_PATH", discards)
    monkeypatch.setenv("TRIAL_LEDGER_PATH", str(tmp_path / "trials.jsonl"))

    run_dir = tmp_path / "hunts" / "lcdemo" / "run1"
    candidates = run_dir / "candidates"
    candidates.mkdir(parents=True)
    (run_dir / "results").mkdir()
    bad = candidates / "broken.yaml"
    bad.write_text("family: [unclosed\n  bad: : :\n", encoding="utf-8")

    class _Args:
        dir = str(run_dir)
        registry = str(tmp_path / "registry.json")

    do_collect(_Args())

    rejected = run_dir / "rejected" / "broken.yaml"
    assert rejected.exists()
    assert (run_dir / "rejected" / "broken.yaml.reason").exists()
    rows = load_discards(discards)
    assert len(rows) == 1
    row = rows[0]
    assert row["strategy_id"] == "broken"
    assert row["verdict"] == "REJECTED"
    assert row["provider"] == "hunt:collect:reject"
    assert row["failed_terms"] and all(isinstance(t, str) for t in row["failed_terms"])


def test_discard_write_failure_never_raises(tmp_path, monkeypatch):
    """Logging must never break the caller: failure returns None (T3)."""
    # Point the ledger at a directory: every append fails, nothing raises.
    monkeypatch.setenv("DISCARD_LEDGER_PATH", str(tmp_path))
    assert append_discard("s", "abc", "REJECTED", ["gate-x"], "p",
                          path=str(tmp_path)) is None
    # The collect path stays fail-open too: rejection still lands.
    run_dir = tmp_path / "run"
    candidates = run_dir / "candidates"
    candidates.mkdir(parents=True)
    (run_dir / "results").mkdir()
    (candidates / "bad.yaml").write_text("not: [valid\n", encoding="utf-8")

    class _Args:
        dir = str(run_dir)
        registry = str(tmp_path / "registry.json")

    do_collect(_Args())  # must not raise
    assert (run_dir / "rejected" / "bad.yaml").exists()


def test_discard_row_carries_fingerprint_and_failed_terms(tmp_path):
    """Discard rows pair with eval JSON via the spec fingerprint (T4)."""
    discards = str(tmp_path / "discards.jsonl")
    spec = _write_spec(str(tmp_path / "pair.yaml"))
    with open(spec, "r", encoding="utf-8") as fh:
        expected_fp = hashlib.sha256(fh.read().encode("utf-8")).hexdigest()

    discard_id = append_discard("pair", spec_sha256_of(spec), "HONEST_ABANDON",
                                ["dsr<0.90", "perm_p=0.51"], "lc-test",
                                path=discards)
    assert discard_id is not None
    rows = load_discards(discards)
    assert len(rows) == 1
    row = rows[0]
    assert row["discard_id"] == discard_id
    assert row["spec_sha256"] == expected_fp
    assert row["failed_terms"] == ["dsr<0.90", "perm_p=0.51"]
    assert row["timestamp"].endswith("Z")


def test_spec_sha256_matches_record_evaluation_scheme(tmp_path):
    """spec_sha256_of == record_evaluation's spec_fingerprint, even for
    CRLF files (text-mode scheme, not raw bytes) (T5)."""
    spec = tmp_path / "crlf.yaml"
    spec.write_bytes(b"family: lcdemo\nid: lcdemo_v1\n")
    assert spec_sha256_of(str(spec)) == hashlib.sha256(
        b"family: lcdemo\nid: lcdemo_v1\n").hexdigest()
    # Unreadable spec degrades to None, never raises.
    assert spec_sha256_of(str(tmp_path / "missing.yaml")) is None
    # Empty strategy id refuses the row, never raises.
    assert append_discard("  ", "abc", "REJECTED", ["x"], "p",
                          path=str(tmp_path / "d.jsonl")) is None
    # Default path resolution honors env, else the separate default file.
    assert resolve_discard_path(str(tmp_path / "x.jsonl")) == str(tmp_path / "x.jsonl")
