"""Runtime-resolution tests for the LIVE_TRADING_ENABLED accessor.

The accessor (``position_sizing.live_trading_enabled``) must resolve the gate
at call time so a value loaded after import (``load_dotenv()``, process
manager, tests) is observed. The module constant stays as an import-time
snapshot for backward compatibility.

Fail-closed contract: absent/blank/garbage => False; strict token match only.
No broker calls, no real trading.
"""

import os

import pytest
import yaml
from dotenv import load_dotenv

from src.ops.killswitch import dual_gate_allows_trading
from src.risk import position_sizing


def _write_kill_state(tmp_path, state: str) -> str:
    path = tmp_path / "ops_state.yaml"
    with open(path, "w", encoding="utf-8") as handle:
        yaml.dump({"state": state}, handle)
    return str(path)


def test_accessor_sees_flag_set_after_import(monkeypatch):
    monkeypatch.delenv("LIVE_TRADING_ENABLED", raising=False)
    assert position_sizing.live_trading_enabled() is False
    monkeypatch.setenv("LIVE_TRADING_ENABLED", "1")
    assert position_sizing.live_trading_enabled() is True


def test_constant_stays_an_import_time_snapshot(monkeypatch):
    before = position_sizing.LIVE_TRADING_ENABLED
    monkeypatch.setenv("LIVE_TRADING_ENABLED", "1")
    assert position_sizing.LIVE_TRADING_ENABLED is before
    assert position_sizing.live_trading_enabled() is True


@pytest.mark.parametrize("value", ["1", "true", "yes", "TRUE", "Yes"])
def test_accessor_accepts_exact_tokens(monkeypatch, value):
    monkeypatch.setenv("LIVE_TRADING_ENABLED", value)
    assert position_sizing.live_trading_enabled() is True


@pytest.mark.parametrize(
    "value", ["", "0", "garbage", "TRUE ", " on", "enabled", "2", "1 ", "yes\n"]
)
def test_accessor_garbage_fails_closed(monkeypatch, value):
    monkeypatch.setenv("LIVE_TRADING_ENABLED", value)
    assert position_sizing.live_trading_enabled() is False


def test_accessor_absent_fails_closed(monkeypatch):
    monkeypatch.delenv("LIVE_TRADING_ENABLED", raising=False)
    assert position_sizing.live_trading_enabled() is False


def test_dotenv_only_flag_is_observed_after_load_dotenv(tmp_path, monkeypatch):
    """A .env-only LIVE_TRADING_ENABLED=true is seen once dotenv loads it."""
    monkeypatch.delenv("LIVE_TRADING_ENABLED", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("LIVE_TRADING_ENABLED=true\n", encoding="utf-8")

    # Before loading, the accessor is fail-closed.
    assert position_sizing.live_trading_enabled() is False

    try:
        load_dotenv(dotenv_path=env_file)
        assert position_sizing.live_trading_enabled() is True
    finally:
        os.environ.pop("LIVE_TRADING_ENABLED", None)


def test_dual_gate_blocks_when_killswitch_on(tmp_path, monkeypatch):
    """Kill switch halt wins even when the live flag resolves true."""
    monkeypatch.setenv("LIVE_TRADING_ENABLED", "1")
    state_file = _write_kill_state(tmp_path, "halt_new_orders")

    allowed, reason = dual_gate_allows_trading(
        position_sizing.live_trading_enabled(), filepath=state_file
    )

    assert allowed is False
    assert reason


def test_dual_gate_allows_only_when_killswitch_off_and_flag_true(tmp_path, monkeypatch):
    monkeypatch.setenv("LIVE_TRADING_ENABLED", "1")
    state_file = _write_kill_state(tmp_path, "off")

    allowed, reason = dual_gate_allows_trading(
        position_sizing.live_trading_enabled(), filepath=state_file
    )

    assert allowed is True
    assert reason == ""
