import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from src.ops.gate_evaluator import GateEvaluator


def _trading_days(n: int) -> list[str]:
    """Returns the last n trading days (Mon-Fri) ending yesterday, oldest first."""
    days: list[str] = []
    d = datetime.now(timezone.utc) - timedelta(days=1)
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d.strftime("%Y-%m-%d"))
        d -= timedelta(days=1)
    return list(reversed(days))


def _heartbeat_artifact(days: list[str]) -> dict:
    history = []
    for day in days:
        history.append({
            "run_id": f"test-{day}",
            "ts": f"{day}T12:00:00Z",
            "status": "ok",
            "job": "test"
        })
    return {"history": history, "latest": history[-1] if history else None}


def _fills() -> list[dict]:
    # Canonical schema (audit F3): broker-confirmed fills only.
    fills = [{"client_order_id": f"c{i}", "sleeve_id": "us_momentum_top5", "status": "FILLED", "avg_px": 100.0} for i in range(15)]
    fills.extend([{"client_order_id": f"r{i}", "sleeve_id": "spy_rsi2", "status": "FILLED", "avg_px": 100.0} for i in range(15)])
    fills.extend([{"client_order_id": f"s{i}", "sleeve_id": "spy_sma200", "status": "FILLED", "avg_px": 100.0} for i in range(20)])
    return fills


def _confirmed_fills(sleeve_id: str, n: int) -> list[dict]:
    return [
        {"client_order_id": f"{sleeve_id}-{i}", "sleeve_id": sleeve_id, "status": "FILLED", "avg_px": 100.0}
        for i in range(n)
    ]


def _pass_data(**overrides) -> dict:
    data = {
        "fills": _fills(),
        "sharpe": {"ci_lower": 0.5},
        "permutation": {"p_value": 0.005},  # clears the G4 bar (p < 0.01)
        "heartbeats": _heartbeat_artifact(_trading_days(7)),
        "rehearsal": {"restored": True},
        "reconciliation": {"status": "clean"},
    }
    data.update(overrides)
    return data


def test_gate_evaluator_all_pass():
    results = GateEvaluator().evaluate_all(_pass_data())
    for gate in ("G1", "G2", "G3", "G4", "G5", "G6", "G7"):
        assert results[gate] is True


def test_gate_evaluator_g1_fails_under_50():
    data = _pass_data(fills=[{"client_order_id": f"c{i}", "sleeve_id": "us_momentum_top5", "status": "FILLED", "avg_px": 100.0} for i in range(10)])
    results = GateEvaluator().evaluate_all(data)
    assert results["G1"] is False


def test_gate_evaluator_g2_fails_sleeve_under_10():
    fills = _fills()
    fills = [f for f in fills if f["sleeve_id"] != "spy_rsi2"]
    fills.extend([{"client_order_id": f"r{i}", "sleeve_id": "spy_rsi2", "status": "FILLED", "avg_px": 100.0} for i in range(5)])
    data = _pass_data(fills=fills)
    results = GateEvaluator().evaluate_all(data)
    assert results["G2"] is False


def test_gate_evaluator_g2_fails_no_fills():
    data = _pass_data(fills=[])
    results = GateEvaluator().evaluate_all(data)
    assert results["G1"] is False
    assert results["G2"] is False


def test_g2_roster_sleeve_with_no_fills_fails():
    """Fail-open hole: fills covering only A must not pass while B is active."""
    ge = GateEvaluator()
    passed, counts = ge.evaluate_g2(_confirmed_fills("us_momentum_top5", 10), active_sleeves=["us_momentum_top5", "spy_rsi2"])
    assert passed is False
    assert counts == {"us_momentum_top5": 10}


def test_g2_roster_fully_covered_passes():
    ge = GateEvaluator()
    passed, counts = ge.evaluate_g2(_confirmed_fills("us_momentum_top5", 10), active_sleeves=["us_momentum_top5"])
    assert passed is True
    assert counts == {"us_momentum_top5": 10}


def test_g2_sma200_exempt_with_zero_fills():
    ge = GateEvaluator()
    passed, _ = ge.evaluate_g2(_confirmed_fills("us_momentum_top5", 10), active_sleeves=["us_momentum_top5", "spy_sma200"])
    assert passed is True


def test_g2_empty_fills_still_fails_even_with_exempt_roster():
    # "if not counts: passed = False" is kept: an exempt-only roster with no
    # fills at all is still not evidence the operational process works.
    ge = GateEvaluator()
    passed, counts = ge.evaluate_g2([], active_sleeves=["spy_sma200"])
    assert passed is False
    assert counts == {}


def test_g2_backward_compatible_without_roster():
    ge = GateEvaluator()
    passed, _ = ge.evaluate_g2(_confirmed_fills("us_momentum_top5", 10))
    assert passed is True
    passed, counts = ge.evaluate_g2([])
    assert passed is False
    assert counts == {}


def test_gate_evaluator_g2_uses_roster_from_data():
    data = _pass_data(active_sleeves=["us_momentum_top5", "spy_rsi2", "spy_sma200", "us_pead_top5"])
    results = GateEvaluator().evaluate_all(data)
    assert results["G2"] is False


def test_gate_evaluator_g2_roster_covered_by_fills_passes():
    data = _pass_data(active_sleeves=["us_momentum_top5", "spy_rsi2", "spy_sma200"])
    results = GateEvaluator().evaluate_all(data)
    assert results["G2"] is True


def test_gate_evaluator_g3_fails_negative_ci():
    data = _pass_data(sharpe={"ci_lower": -0.1})
    results = GateEvaluator().evaluate_all(data)
    assert results["G3"] is False


def test_gate_evaluator_g4_fails_overfit():
    # Exactly at the README bar (p = 0.01) -> not below it -> fail.
    data = _pass_data(permutation={"p_value": 0.01})
    results = GateEvaluator().evaluate_all(data)
    assert results["G4"] is False


def test_gate_evaluator_g4_fails_null_like_p():
    # A null-like p-value (0.5) is NOT promotion evidence: the corrected
    # permutation p must be BELOW 0.01 to pass (audit F12 direction fix).
    data = _pass_data(permutation={"p_value": 0.5})
    results = GateEvaluator().evaluate_all(data)
    assert results["G4"] is False


def test_gate_evaluator_g4_fails_missing_p_fail_closed():
    data = _pass_data(permutation={})
    results = GateEvaluator().evaluate_all(data)
    assert results["G4"] is False


def test_gate_evaluator_g4_fails_non_numeric_and_nan():
    ge = GateEvaluator()
    assert ge.evaluate_g4({"p_value": "not-a-number"}) is False
    assert ge.evaluate_g4({"p_value": float("nan")}) is False


def test_gate_evaluator_g4_passes_below_readme_bar():
    ge = GateEvaluator()
    assert ge.evaluate_g4({"p_value": 0.0}) is True
    assert ge.evaluate_g4({"p_value": 0.0099}) is True


def test_gate_evaluator_g5_fails_short_history():
    data = _pass_data(heartbeats=_heartbeat_artifact(_trading_days(3)))
    results = GateEvaluator().evaluate_all(data)
    assert results["G5"] is False


def test_gate_evaluator_g5_fails_gap_in_history():
    days = _trading_days(8)
    days = days[:3] + days[4:]  # drop one day mid-sequence -> two segments of 3 and 4
    data = _pass_data(heartbeats=_heartbeat_artifact(days))
    results = GateEvaluator().evaluate_all(data)
    assert results["G5"] is False


def test_gate_evaluator_g5_passes_weekend_gap():
    # Mon-Fri + following Mon = 7 trading days with a legitimate weekend gap
    days = _trading_days(7)
    # Ensure the sequence bridges a weekend: take a Thu..Fri of week 1 and Mon..Thu of week 2
    seq = []
    d = datetime.now(timezone.utc) - timedelta(days=1)
    while len(seq) < 14:
        if d.weekday() < 5:
            seq.append(d.strftime("%Y-%m-%d"))
        d -= timedelta(days=1)
    seq = list(reversed(seq))
    # find Fri->Mon bridge
    bridge = None
    for i in range(len(seq) - 1):
        if datetime.strptime(seq[i], "%Y-%m-%d").weekday() == 4 and \
           datetime.strptime(seq[i + 1], "%Y-%m-%d").weekday() == 0:
            bridge = i
            break
    assert bridge is not None, "no Fri->Mon bridge in generated window"

    # Safely get exactly 7 trading days across the weekend
    # If bridge is 2 (e.g. Wed, Thu, Fri -> Mon...), bridge - 2 = 0
    # To get 7 days we need indices bridge-2, bridge-1, bridge, bridge+1, bridge+2, bridge+3, bridge+4
    # If bridge is near the start, pad from earlier in seq or shift window right.
    # To be safe and always get 7 items, just take a 7 day slice that contains the bridge:
    start_idx = max(0, bridge - 2)
    week = seq[start_idx:start_idx + 7]
    assert len(week) == 7, f"expected 7-day window, got {len(week)}"
    data = _pass_data(heartbeats=_heartbeat_artifact(week))
    results = GateEvaluator().evaluate_all(data)
    assert results["G5"] is True


def test_gate_evaluator_g6_fails_not_restored():
    data = _pass_data(rehearsal={"restored": False})
    results = GateEvaluator().evaluate_all(data)
    assert results["G6"] is False


def test_gate_evaluator_g7_fails_unresolved():
    data = _pass_data(reconciliation={"status": "unresolved"})
    results = GateEvaluator().evaluate_all(data)
    assert results["G7"] is False


@pytest.fixture
def mock_data_dir(tmp_path):
    data_dir = tmp_path / "docs" / "data"
    ops_dir = data_dir / "ops"
    paper_dir = data_dir / "paper"

    os.makedirs(ops_dir)
    os.makedirs(paper_dir)

    with open(ops_dir / "fills.json", "w") as f:
        json.dump(_fills(), f)
    with open(ops_dir / "plan.json", "w") as f:
        json.dump({"run_id": "test", "sleeves": [
            {"id": "us_momentum_top5"}, {"id": "spy_rsi2"}, {"id": "spy_sma200"},
        ]}, f)
    with open(paper_dir / "sharpe.json", "w") as f:
        json.dump({"ci_lower": 0.5}, f)
    with open(data_dir / "permutation_study.json", "w") as f:
        json.dump({"p_value": 0.005}, f)
    with open(ops_dir / "heartbeat.json", "w") as f:
        json.dump(_heartbeat_artifact(_trading_days(7)), f)
    with open(ops_dir / "kill_switch_rehearsal.json", "w") as f:
        json.dump({"restored": True}, f)
    with open(ops_dir / "reconciliation.json", "w") as f:
        json.dump({"status": "clean"}, f)

    return str(data_dir)


def test_gate_evaluator_load_artifacts_and_evaluate(mock_data_dir):
    # Isolate from the repo's real registry: the roster comes from the fixture plan.json.
    ge = GateEvaluator(data_dir=mock_data_dir, registry_path=os.path.join(mock_data_dir, "no_registry.json"))
    data = ge.load_artifacts()
    assert data["active_sleeves"] == ["us_momentum_top5", "spy_rsi2", "spy_sma200"]
    results = ge.evaluate_all(data)
    for gate in ("G1", "G2", "G3", "G4", "G5", "G6", "G7"):
        assert results[gate] is True


def test_gate_evaluator_load_artifacts_roster_from_registry(tmp_path):
    data_dir = tmp_path / "docs" / "data"
    ops_dir = data_dir / "ops"
    os.makedirs(ops_dir)
    registry_path = tmp_path / "registry.json"
    with open(registry_path, "w") as f:
        json.dump({"strategies": [
            {"id": "us_momentum_top5", "status": "ported"},
            {"id": "spy_rsi2", "status": "inactive"},
            {"id": "legacy_sleeve", "status": "retired"},
        ]}, f)
    with open(ops_dir / "fills.json", "w") as f:
        json.dump({"run_id": "test", "fills": _confirmed_fills("us_momentum_top5", 10)}, f)

    ge = GateEvaluator(data_dir=str(data_dir), registry_path=str(registry_path))
    data = ge.load_artifacts()
    assert data["active_sleeves"] == ["us_momentum_top5"]
    passed, counts = ge.evaluate_g2(data["fills"], data["active_sleeves"])
    assert passed is True
    assert counts == {"us_momentum_top5": 10}


def test_gate_evaluator_load_artifacts_no_roster_is_none(tmp_path):
    ge = GateEvaluator(data_dir=str(tmp_path / "data"), registry_path=str(tmp_path / "none.json"))
    assert ge.load_artifacts()["active_sleeves"] is None


def test_gate_evaluator_pure_no_io(tmp_path):
    """evaluate_all must work with data dicts only - no filesystem access needed."""
    ge = GateEvaluator(data_dir=str(tmp_path / "nonexistent"))
    results = ge.evaluate_all(_pass_data())
    assert results["G5"] is True
    assert results["G1"] is True


def test_gate_halt_asymmetry_g4_failure_does_not_halt(tmp_path):
    """Audit F12: G4-G7 failures block PROMOTION but must not auto-halt a
    functioning live/paper process (only G1-G3 measure operational
    integrity). enforce_halt must leave the kill switch untouched when
    every operational gate passes."""
    from unittest.mock import MagicMock, patch

    from src.ops import gate_evaluator as ge_module

    data = _pass_data(permutation={"p_value": 0.5})  # only G4 fails
    results = GateEvaluator().evaluate_all(data)
    assert results["G4"] is False
    assert results["G1"] and results["G2"] and results["G3"]

    with patch.object(ge_module, "KillSwitch") as mock_ks:
        mock_ks.return_value = MagicMock()
        GateEvaluator().enforce_halt(results)
        mock_ks.return_value.set_state.assert_not_called()
