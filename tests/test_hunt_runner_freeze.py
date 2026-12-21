"""Freeze-block binding for hunt_runner: `run` writes it, `collect` enforces it.

Covers HUNT_PROTOCOL §2 (freeze-block schema) and §8.6 (spec hash binding):
a post-freeze brief edit, a missing/malformed freeze block, a missing
prereg/eval artifact or an eval without gate evidence must reject the
candidate instead of passing silently.

All artifacts stay in tmp_path; the live registry and the run-logs/ ledgers
are never touched.
"""

import json
import os
from unittest import mock

import pytest
import yaml

from scripts.hunt_runner import do_collect, do_run
from src.backtest.defend.discard_log import load_discards, spec_sha256_of

BRIEF = {
    "family": "momentum",
    "universe": "test_universe",
    "hypothesis": "test hypothesis",
    "acceptance": "test acceptance",
    "lookback_constraints": "test lookback",
    "edge_gate_params": {},
}

# Minimum gate evidence collect requires (G1/G2/G3/G4/G6) plus the
# cost_haircut Gate 7 needs to pass.
VALID_GATE_METRICS = {
    "sharpe": 1.0,
    "max_dd": 0.2,
    "oos_sharpe": 1.0,
    "perm_p": 0.01,
    "excess": 0.05,
    "cost_haircut": 1.0,
}


class DummyArgs:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


@pytest.fixture(autouse=True)
def _isolate_hunt_ledgers(tmp_path, monkeypatch):
    """Keep hunt ledger writes out of the live run-logs/ files."""
    monkeypatch.setenv("TRIAL_LEDGER_PATH", str(tmp_path / "trials.jsonl"))
    monkeypatch.setenv("FAILURE_LEDGER_PATH", str(tmp_path / "failures.jsonl"))
    monkeypatch.setenv("DISCARD_LEDGER_PATH", str(tmp_path / "discards.jsonl"))


def _write_brief(tmp_path, name="brief.yaml", overrides=None):
    brief = dict(BRIEF)
    if overrides:
        brief.update(overrides)
    path = tmp_path / name
    path.write_text(yaml.safe_dump(brief), encoding="utf-8")
    return path


def _run_hunt(tmp_path, brief_path=None, out_name="run", force_reuse=False):
    """Run a real `hunt_runner run` (real prereg freeze); registry read mocked."""
    brief_path = brief_path or _write_brief(tmp_path)
    out_dir = tmp_path / out_name
    with mock.patch(
        "scripts.hunt_runner.strategy_registry.load_registry", return_value=([], {})
    ):
        do_run(DummyArgs(brief=str(brief_path), out=str(out_dir), force_reuse=force_reuse))
    return out_dir


def _read_freeze(run_dir):
    return json.loads((run_dir / "freeze.json").read_text(encoding="utf-8"))


def _write_candidate(run_dir, name="cand.yaml", eval_ref="eval.json"):
    prereg = run_dir / "prereg.md"
    prereg.write_text("# prereg\n", encoding="utf-8")
    path = run_dir / "candidates" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump({
            "id": "test_id",
            "name": "test_name",
            "family": "momentum",
            "universe": "test_univ",
            "parameters": {},
            "signal": {"entry": "e", "exit": "x"},
            "pre_registration_ref": str(prereg),
            "eval_records": eval_ref,
        }),
        encoding="utf-8",
    )
    return path


def _write_eval(path, metrics=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"metrics": dict(VALID_GATE_METRICS if metrics is None else metrics)}),
        encoding="utf-8",
    )


def _collect(run_dir, capsys):
    do_collect(DummyArgs(dir=str(run_dir), registry=str(run_dir.parent / "registry.json")))
    return capsys.readouterr().out


# ---------------------------------------------------------------------------
# `run` writes the freeze block
# ---------------------------------------------------------------------------

def test_run_writes_freeze_block(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENCODE_SESSION_ID", "test-session-123")
    out_dir = _run_hunt(tmp_path)

    freeze = _read_freeze(out_dir)
    assert freeze["spec_hash"] == spec_sha256_of(str(out_dir / "brief_spec.yaml"))
    assert len(freeze["spec_hash"]) == 64
    assert set(freeze["spec_hash"]) <= set("0123456789abcdef")
    assert freeze["frozen_by"] == "test-session-123"
    assert freeze["brief_path"] == "brief.yaml"
    assert freeze["brief_spec_path"] == "brief_spec.yaml"
    assert freeze["family"] == "momentum"
    assert freeze["cycle_id"].startswith("momentum-")
    assert isinstance(freeze["prereg_cycle"], int)
    assert freeze["frozen_at"].endswith("+00:00")
    assert freeze["code_version"]
    # The prereg doc really was frozen and is referenced.
    assert freeze["prereg_ref"] is not None
    assert (out_dir / freeze["prereg_ref"]).exists()


def test_frozen_by_falls_back_to_runner(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENCODE_SESSION_ID", raising=False)
    out_dir = _run_hunt(tmp_path)
    assert _read_freeze(out_dir)["frozen_by"] == "hunt_runner"


def test_spec_hash_is_stable_across_runs(tmp_path):
    brief = _write_brief(tmp_path)
    first = _run_hunt(tmp_path, brief_path=brief, out_name="run-a")
    second = _run_hunt(tmp_path, brief_path=brief, out_name="run-b")
    assert _read_freeze(first)["spec_hash"] == _read_freeze(second)["spec_hash"]


@mock.patch(
    "scripts.hunt_runner.preregistration.freeze_preregistration",
    return_value="prereg.md",
)
@mock.patch("scripts.hunt_runner.strategy_registry.load_registry", return_value=([], {}))
def test_run_refuses_to_rebind_changed_brief(mock_registry, mock_freeze, tmp_path):
    out_dir = tmp_path / "run"
    do_run(DummyArgs(brief=str(_write_brief(tmp_path)), out=str(out_dir), force_reuse=False))
    frozen = _read_freeze(out_dir)

    changed = _write_brief(tmp_path, name="brief2.yaml", overrides={"hypothesis": "changed"})
    with pytest.raises(SystemExit) as exc:
        do_run(DummyArgs(brief=str(changed), out=str(out_dir), force_reuse=False))

    assert exc.value.code == 2
    # The original binding is never silently replaced.
    assert _read_freeze(out_dir) == frozen


# ---------------------------------------------------------------------------
# `collect` enforces the freeze block and eval artifacts
# ---------------------------------------------------------------------------

def test_collect_accepts_intact_frozen_candidate(tmp_path, capsys):
    out_dir = _run_hunt(tmp_path)
    _write_candidate(out_dir)
    _write_eval(out_dir / "results" / "eval.json")

    out = _collect(out_dir, capsys)

    assert "[OK] Valid Spec: cand.yaml" in out
    assert "Ready for registry merging" in out
    assert (out_dir / "candidates" / "cand.yaml").exists()


def test_collect_rejects_tampered_brief_spec(tmp_path, capsys):
    out_dir = _run_hunt(tmp_path)
    brief_spec = out_dir / "brief_spec.yaml"
    brief_spec.write_text(
        brief_spec.read_text(encoding="utf-8") + "\n# post-freeze edit\n",
        encoding="utf-8",
    )
    _write_candidate(out_dir)
    _write_eval(out_dir / "results" / "eval.json")

    out = _collect(out_dir, capsys)

    assert "[REJECTED] cand.yaml" in out
    assert not (out_dir / "candidates" / "cand.yaml").exists()
    reason = (out_dir / "rejected" / "cand.yaml.reason").read_text(encoding="utf-8")
    assert "hash mismatch" in reason
    assert _read_freeze(out_dir)["spec_hash"] in reason


def test_collect_rejects_missing_freeze_block(tmp_path, capsys):
    run_dir = tmp_path / "run"
    (run_dir / "results").mkdir(parents=True)
    _write_candidate(run_dir)
    _write_eval(run_dir / "results" / "eval.json")

    out = _collect(run_dir, capsys)

    assert "[REJECTED] cand.yaml" in out
    reason = (run_dir / "rejected" / "cand.yaml.reason").read_text(encoding="utf-8")
    assert "freeze block not found" in reason


def test_collect_rejects_malformed_freeze_block(tmp_path, capsys):
    run_dir = tmp_path / "run"
    (run_dir / "results").mkdir(parents=True)
    (run_dir / "freeze.json").write_text("{not json", encoding="utf-8")
    _write_candidate(run_dir)
    _write_eval(run_dir / "results" / "eval.json")

    out = _collect(run_dir, capsys)

    assert "[REJECTED] cand.yaml" in out
    reason = (run_dir / "rejected" / "cand.yaml.reason").read_text(encoding="utf-8")
    assert "malformed" in reason


def test_collect_rejects_freeze_without_spec_hash(tmp_path, capsys):
    run_dir = tmp_path / "run"
    (run_dir / "results").mkdir(parents=True)
    (run_dir / "freeze.json").write_text(json.dumps({"frozen_by": "x"}), encoding="utf-8")
    _write_candidate(run_dir)
    _write_eval(run_dir / "results" / "eval.json")

    _collect(run_dir, capsys)

    reason = (run_dir / "rejected" / "cand.yaml.reason").read_text(encoding="utf-8")
    assert "invalid spec_hash" in reason


def test_collect_rejects_missing_eval_file(tmp_path, capsys):
    out_dir = _run_hunt(tmp_path)
    _write_candidate(out_dir)  # eval_records points at eval.json, never written

    out = _collect(out_dir, capsys)

    assert "[REJECTED] cand.yaml" in out
    reason = (out_dir / "rejected" / "cand.yaml.reason").read_text(encoding="utf-8")
    assert "Eval records not found" in reason


def test_collect_rejects_eval_without_gate_evidence(tmp_path, capsys):
    out_dir = _run_hunt(tmp_path)
    _write_candidate(out_dir)
    _write_eval(out_dir / "results" / "eval.json", metrics={"sharpe": 1.0})

    out = _collect(out_dir, capsys)

    assert "[REJECTED] cand.yaml" in out
    reason = (out_dir / "rejected" / "cand.yaml.reason").read_text(encoding="utf-8")
    assert "lack gate evidence keys" in reason
    assert "max_dd" in reason


def test_collect_rejects_missing_prereg_doc(tmp_path, capsys):
    out_dir = _run_hunt(tmp_path)
    cand_path = _write_candidate(out_dir)
    spec = yaml.safe_load(cand_path.read_text(encoding="utf-8"))
    spec["pre_registration_ref"] = str(tmp_path / "missing_prereg.md")
    cand_path.write_text(yaml.safe_dump(spec), encoding="utf-8")
    _write_eval(out_dir / "results" / "eval.json")

    out = _collect(out_dir, capsys)

    assert "[REJECTED] cand.yaml" in out
    reason = (out_dir / "rejected" / "cand.yaml.reason").read_text(encoding="utf-8")
    assert "Pre-registration doc not found" in reason


def test_collect_survives_unusable_spec_path(tmp_path, capsys):
    """A candidate-controlled bad path is rejected, never crashes collect."""
    out_dir = _run_hunt(tmp_path)
    cand_path = _write_candidate(out_dir)
    spec = yaml.safe_load(cand_path.read_text(encoding="utf-8"))
    spec["pre_registration_ref"] = "bad\x00path.md"  # os.path.exists raises ValueError
    cand_path.write_text(yaml.safe_dump(spec), encoding="utf-8")
    _write_eval(out_dir / "results" / "eval.json")

    out = _collect(out_dir, capsys)

    assert "[REJECTED] cand.yaml" in out
    assert not (out_dir / "candidates" / "cand.yaml").exists()


def test_collect_rejects_only_the_bad_candidate(tmp_path, capsys):
    out_dir = _run_hunt(tmp_path)
    _write_candidate(out_dir, name="bad.yaml", eval_ref="bad.json")
    _write_candidate(out_dir, name="good.yaml", eval_ref="good.json")
    _write_eval(out_dir / "results" / "bad.json", metrics={"sharpe": 1.0})
    _write_eval(out_dir / "results" / "good.json")

    out = _collect(out_dir, capsys)

    assert "[REJECTED] bad.yaml" in out
    assert "[OK] Valid Spec: good.yaml" in out
    assert not (out_dir / "candidates" / "bad.yaml").exists()
    assert (out_dir / "candidates" / "good.yaml").exists()
    # The rejection was ledgered to the isolated (tmp) discard ledger.
    rows = load_discards(os.environ["DISCARD_LEDGER_PATH"])
    assert len(rows) == 1
    assert rows[0]["strategy_id"] == "bad"
