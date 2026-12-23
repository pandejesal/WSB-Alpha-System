"""Unit contract for recompute_generation_counts (registry bookkeeping SoT).

Fixture-only: the live strategies/registry.json is engine-owned and is never
read or written here. Each test builds an in-memory registry dict.
"""
import pytest

from src.ops.strategy_registry import recompute_generation_counts


def _row(status=None, sid="s"):
    row = {"id": sid, "family": "momentum"}
    if status is not None:
        row["status"] = status
    return row


def test_recomputes_stale_counters_from_row_statuses():
    data = {
        "strategies": [
            _row("paper", "a"),
            _row("inactive", "b"),
            _row("retired", "c"),
            _row("ported", "d"),
        ],
        "generations": {
            "alive": 99,  # intentional drift: one append after a prune
            "retired": 0,
            "purged_stub": 7,
            "keep_top": 25,
            "last_prune": "2026-10-04T00:00:00+00:00",
        },
    }
    gens = recompute_generation_counts(data)
    assert gens["alive"] == 3
    assert gens["retired"] == 1
    assert gens["purged_stub"] == 0
    assert gens["alive"] + gens["retired"] + gens["purged_stub"] == len(data["strategies"])
    # Unrelated generations metadata survives the recount.
    assert gens["keep_top"] == 25
    assert gens["last_prune"] == "2026-10-04T00:00:00+00:00"


def test_creates_generations_when_missing():
    data = {"strategies": [_row("paper")]}
    gens = recompute_generation_counts(data)
    assert data["generations"] == {"alive": 1, "retired": 0, "purged_stub": 0}
    assert gens is data["generations"]


def test_missing_status_counts_as_alive_and_non_dict_row_tolerated():
    data = {"strategies": [_row(), "garbage", _row("retired")], "generations": {}}
    gens = recompute_generation_counts(data)
    assert gens["alive"] == 2
    assert gens["retired"] == 1
    assert gens["alive"] + gens["retired"] + gens["purged_stub"] == 3


def test_empty_registry():
    gens = recompute_generation_counts({"strategies": []})
    assert (gens["alive"], gens["retired"], gens["purged_stub"]) == (0, 0, 0)


def test_non_list_strategies_fails_closed_without_counter_mutation():
    data = {"strategies": {"id": "x"}, "generations": {"alive": 1}}
    with pytest.raises(TypeError, match="must be a list"):
        recompute_generation_counts(data)
    assert data["generations"] == {"alive": 1}


def test_legacy_list_form_rejected():
    with pytest.raises(TypeError, match="expects the registry object"):
        recompute_generation_counts([{"id": "x"}])
