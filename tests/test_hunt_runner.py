import json
import os
from unittest import mock

import pytest
import yaml

from scripts.hunt_runner import KNOWN_FAMILIES, do_collect, do_run, load_brief
from src.backtest.defend.discard_log import spec_sha256_of


class DummyArgs:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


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


@pytest.fixture(autouse=True)
def _isolate_hunt_ledgers(tmp_path, monkeypatch):
    """Keep hunt ledger writes out of the live run-logs/ files."""
    monkeypatch.setenv("TRIAL_LEDGER_PATH", str(tmp_path / "trials.jsonl"))
    monkeypatch.setenv("FAILURE_LEDGER_PATH", str(tmp_path / "failures.jsonl"))
    monkeypatch.setenv("DISCARD_LEDGER_PATH", str(tmp_path / "discards.jsonl"))


def _write_freeze(run_dir):
    """Create brief_spec.yaml + freeze.json binding its sha256."""
    run_dir.mkdir(parents=True, exist_ok=True)
    brief_spec = run_dir / "brief_spec.yaml"
    brief_spec.write_text("family: momentum\nuniverse: test_univ\n", encoding="utf-8")
    (run_dir / "freeze.json").write_text(
        json.dumps({
            "protocol_version": 2,
            "spec_hash": spec_sha256_of(str(brief_spec)),
            "hash_scheme": "sha256-text-utf8-universal-newlines",
            "frozen_at": "2025-01-01T00:00:00+00:00",
            "frozen_by": "test-session",
            "brief_path": "brief.yaml",
            "brief_spec_path": "brief_spec.yaml",
            "family": "momentum",
            "cycle_id": "momentum-test",
            "prereg_cycle": 20250101,
            "prereg_ref": None,
            "code_version": "test",
        }),
        encoding="utf-8",
    )


def _write_eval(path, metrics=None):
    """Write an eval JSON carrying the minimum gate evidence."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"metrics": dict(VALID_GATE_METRICS if metrics is None else metrics)}),
        encoding="utf-8",
    )

def test_load_brief_success(tmp_path):
    brief_path = tmp_path / "valid_brief.yaml"
    with open(brief_path, "w") as f:
        yaml.safe_dump({
            "family": KNOWN_FAMILIES[0],
            "universe": "test_universe",
            "hypothesis": "test_hypothesis",
            "acceptance": "test_acceptance",
            "lookback_constraints": "test_lookback",
            "edge_gate_params": {}
        }, f)

    brief = load_brief(str(brief_path))
    assert brief["family"] == KNOWN_FAMILIES[0]

def test_load_brief_missing_fields(tmp_path):
    brief_path = tmp_path / "missing_brief.yaml"
    with open(brief_path, "w") as f:
        yaml.safe_dump({
            "family": KNOWN_FAMILIES[0],
            "universe": "test_universe"
            # Missing hypothesis, etc
        }, f)

    with pytest.raises(ValueError, match="missing required fields"):
        load_brief(str(brief_path))

def test_load_brief_unknown_family(tmp_path, capsys):
    brief_path = tmp_path / "unknown_brief.yaml"
    with open(brief_path, "w") as f:
        yaml.safe_dump({
            "family": "unknown_magic_family",
            "universe": "test_universe",
            "hypothesis": "test_hypothesis",
            "acceptance": "test_acceptance",
            "lookback_constraints": "test_lookback",
            "edge_gate_params": {}
        }, f)

    brief = load_brief(str(brief_path))
    assert brief["family"] == "unknown_magic_family"

    captured = capsys.readouterr()
    assert "WARNING: Unknown family 'unknown_magic_family'" in captured.out

def test_load_brief_invalid_family_name(tmp_path):
    brief_path = tmp_path / "invalid_brief.yaml"
    with open(brief_path, "w") as f:
        yaml.safe_dump({
            "family": "Invalid Family Name!",
            "universe": "test_universe",
            "hypothesis": "test_hypothesis",
            "acceptance": "test_acceptance",
            "lookback_constraints": "test_lookback",
            "edge_gate_params": {}
        }, f)

    with pytest.raises(ValueError, match="Invalid family name"):
        load_brief(str(brief_path))

def test_load_brief_empty_file(tmp_path):
    brief_path = tmp_path / "empty_brief.yaml"
    with open(brief_path, "w") as f:
        f.write("")

    with pytest.raises(ValueError, match="is not a valid YAML mapping"):
        load_brief(str(brief_path))

@mock.patch("scripts.hunt_runner.datetime")
@mock.patch("scripts.hunt_runner.preregistration.freeze_preregistration")
@mock.patch("scripts.hunt_runner.strategy_registry.load_registry")
def test_do_run(mock_load_registry, mock_freeze, mock_datetime, tmp_path):
    from datetime import datetime, timezone
    mock_now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    mock_datetime.now.return_value = mock_now
    mock_datetime.side_effect = lambda *args, **kw: datetime(*args, **kw)  # noqa: DTZ001

    mock_load_registry.return_value = ([], {})
    mock_freeze.return_value = "dummy_path"

    brief_path = tmp_path / "brief.yaml"
    with open(brief_path, "w") as f:
        yaml.safe_dump({
            "family": KNOWN_FAMILIES[0],
            "universe": "test",
            "hypothesis": "test",
            "acceptance": "test",
            "lookback_constraints": "test",
            "edge_gate_params": {}
        }, f)

    out_dir = tmp_path / "out"
    args = DummyArgs(brief=str(brief_path), out=str(out_dir), force_reuse=False)

    do_run(args)

    assert os.path.exists(out_dir)
    assert os.path.exists(out_dir / "candidates")
    assert os.path.exists(out_dir / "results")
    assert os.path.exists(out_dir / "brief.yaml")
    assert os.path.exists(out_dir / "session_log.yaml")
    assert os.path.exists(out_dir / "registry_snapshot.json")

    mock_freeze.assert_called_once()

    # check if session log got updated
    with open(out_dir / "session_log.yaml") as f:
        log_data = yaml.safe_load(f)
        assert "prereg_frozen_at" in log_data
        assert "prereg_cycle_id" in log_data

    # Freeze block binds the frozen brief spec bytes.
    with open(out_dir / "freeze.json") as f:
        freeze = json.load(f)
    assert freeze["spec_hash"] == spec_sha256_of(str(out_dir / "brief_spec.yaml"))
    assert freeze["family"] == KNOWN_FAMILIES[0]
    assert freeze["brief_spec_path"] == "brief_spec.yaml"
    assert freeze["frozen_at"] == "2025-01-01T12:00:00+00:00"

@mock.patch("scripts.hunt_runner.datetime")
@mock.patch("scripts.hunt_runner.preregistration.freeze_preregistration")
@mock.patch("scripts.hunt_runner.strategy_registry.load_registry")
def test_do_run_freeze_fails_aborts(mock_load_registry, mock_freeze, mock_datetime, tmp_path, capsys):
    from datetime import datetime, timezone
    mock_now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    mock_datetime.now.return_value = mock_now
    mock_datetime.side_effect = lambda *args, **kw: datetime(*args, **kw)  # noqa: DTZ001

    mock_load_registry.return_value = ([], {})
    mock_freeze.side_effect = Exception("Mocked freeze failure")

    brief_path = tmp_path / "brief.yaml"
    with open(brief_path, "w") as f:
        yaml.safe_dump({
            "family": KNOWN_FAMILIES[0],
            "universe": "test",
            "hypothesis": "test",
            "acceptance": "test",
            "lookback_constraints": "test",
            "edge_gate_params": {}
        }, f)

    out_dir = tmp_path / "out"
    args = DummyArgs(brief=str(brief_path), out=str(out_dir), force_reuse=False)

    with pytest.raises(SystemExit) as e:
        do_run(args)

    assert e.value.code == 2

    # Verify session log DOES exist as a stub, since it's written before freeze in v2
    log_path = out_dir / "session_log.yaml"
    assert os.path.exists(log_path)
    with open(log_path) as f:
        log_data = yaml.safe_load(f)
        assert log_data["status"] == "initialized"
        assert "prereg_frozen_at" not in log_data

    captured = capsys.readouterr()
    assert "Error freezing preregistration: Mocked freeze failure" in captured.out

    # No freeze block may exist for a run that never froze its prereg.
    assert not (out_dir / "freeze.json").exists()

def test_do_collect(tmp_path, capsys):
    target_dir = tmp_path / "run_dir"
    candidates_dir = target_dir / "candidates"
    rejected_dir = target_dir / "rejected"
    os.makedirs(candidates_dir)

    # Valid spec (registry-complete: freeze binding, prereg ref + eval records)
    _write_freeze(target_dir)
    prereg_path = target_dir / "prereg.md"
    prereg_path.write_text("# prereg\n")
    results_dir = target_dir / "results"
    os.makedirs(results_dir, exist_ok=True)
    _write_eval(results_dir / "eval.json")
    valid_spec_path = candidates_dir / "valid.yaml"
    with open(valid_spec_path, "w") as f:
        yaml.safe_dump({
            "id": "test_id",
            "name": "test_name",
            "family": "momentum",
            "universe": "test_univ",
            "parameters": {},
            "signal": {"entry": "e", "exit": "x"},
            "pre_registration_ref": str(prereg_path),
            "eval_records": "eval.json",
        }, f)

    # Invalid spec
    invalid_spec_path = candidates_dir / "invalid.yaml"
    with open(invalid_spec_path, "w") as f:
        yaml.safe_dump({
            "id": "test_id"
            # Missing name, family, etc
        }, f)

    args = DummyArgs(dir=str(target_dir), registry="dummy_registry.json")

    do_collect(args)

    captured = capsys.readouterr()

    assert "[OK] Valid Spec: valid.yaml" in captured.out
    assert "Ready for registry merging" in captured.out
    assert "[REJECTED] invalid.yaml" in captured.out

    # invalid.yaml should be moved
    assert not os.path.exists(invalid_spec_path)
    assert os.path.exists(rejected_dir / "invalid.yaml")
    assert os.path.exists(rejected_dir / "invalid.yaml.reason")

def test_do_collect_yaml_error(tmp_path, capsys):
    target_dir = tmp_path / "run_dir"
    candidates_dir = target_dir / "candidates"
    rejected_dir = target_dir / "rejected"
    os.makedirs(candidates_dir)

    # Invalid YAML syntax
    invalid_yaml_path = candidates_dir / "invalid_yaml.yaml"
    with open(invalid_yaml_path, "w") as f:
        f.write("family: [unclosed")

    args = DummyArgs(dir=str(target_dir), registry="dummy_registry.json")

    do_collect(args)

    captured = capsys.readouterr()

    assert "[REJECTED] invalid_yaml.yaml" in captured.out

    # file should be moved to rejected/
    assert not os.path.exists(invalid_yaml_path)
    assert os.path.exists(rejected_dir / "invalid_yaml.yaml")
    assert os.path.exists(rejected_dir / "invalid_yaml.yaml.reason")


def test_do_collect_non_mapping(tmp_path, capsys):
    target_dir = tmp_path / "run_dir"
    candidates_dir = target_dir / "candidates"
    rejected_dir = target_dir / "rejected"
    os.makedirs(candidates_dir)

    # Empty file
    empty_path = candidates_dir / "empty.yaml"
    with open(empty_path, "w") as f:
        f.write("")

    # Scalar file
    scalar_path = candidates_dir / "scalar.yaml"
    with open(scalar_path, "w") as f:
        f.write("just a string")

    # Valid file to ensure loop continues (registry-complete refs created)
    _write_freeze(target_dir)
    prereg_path = target_dir / "prereg.md"
    prereg_path.write_text("# prereg\n")
    results_dir = target_dir / "results"
    os.makedirs(results_dir, exist_ok=True)
    _write_eval(results_dir / "eval.json")
    valid_path = candidates_dir / "valid.yaml"
    with open(valid_path, "w") as f:
        yaml.safe_dump({
            "id": "test_id",
            "name": "test_name",
            "family": "momentum",
            "universe": "test_univ",
            "parameters": {},
            "signal": {"entry": "e", "exit": "x"},
            "pre_registration_ref": str(prereg_path),
            "eval_records": "eval.json",
        }, f)

    args = DummyArgs(dir=str(target_dir), registry="dummy_registry.json")

    do_collect(args)

    captured = capsys.readouterr()

    # The loop should process the valid file successfully
    assert "[OK] Valid Spec: valid.yaml" in captured.out

    # Both invalid files should be rejected
    assert "[REJECTED] empty.yaml" in captured.out
    assert "[REJECTED] scalar.yaml" in captured.out

    # Valid file remains
    assert os.path.exists(valid_path)

    # Invalid files are moved
    assert not os.path.exists(empty_path)
    assert not os.path.exists(scalar_path)

    assert os.path.exists(rejected_dir / "empty.yaml")
    assert os.path.exists(rejected_dir / "empty.yaml.reason")
    with open(rejected_dir / "empty.yaml.reason") as f:
        assert "is not a YAML mapping" in f.read()

    assert os.path.exists(rejected_dir / "scalar.yaml")
    assert os.path.exists(rejected_dir / "scalar.yaml.reason")
    with open(rejected_dir / "scalar.yaml.reason") as f:
        assert "is not a YAML mapping" in f.read()
