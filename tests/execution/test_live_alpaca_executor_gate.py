"""Call-site tests: live_alpaca_executor resolves LIVE_TRADING_ENABLED at call time.

The executor must hand the call-time accessor value to the dual gate so a flag
loaded after import (.env, process manager) is observed instead of the
import-time snapshot. No network and no broker calls: the gate is captured and
returns denied, which aborts main() before any request is made.
"""

import importlib

import pytest

import src.utils.config as app_config


@pytest.fixture
def alpaca_executor(monkeypatch):
    """Import the executor with dummy credentials (it refuses to import without)."""
    monkeypatch.setattr(app_config.config.api_keys, "alpaca_api_key", "test_key")
    monkeypatch.setattr(app_config.config.api_keys, "alpaca_secret_key", "test_secret")
    module = importlib.import_module("src.execution.live_alpaca_executor")
    return importlib.reload(module)


@pytest.mark.parametrize(
    "snapshot,env_value,expected",
    [
        # Stale snapshot False, flag set after import -> gate must see True.
        (False, "1", True),
        # Stale snapshot True, flag unset after import -> fail closed to False.
        (True, None, False),
    ],
)
def test_main_gate_observes_flag_at_call_time(
    alpaca_executor, monkeypatch, snapshot, env_value, expected
):
    seen = []

    def capture_gate(live_enabled, filepath="config/ops_state.yaml"):
        seen.append(live_enabled)
        return False, "captured for test"

    monkeypatch.setattr("src.ops.killswitch.dual_gate_allows_trading", capture_gate)
    monkeypatch.setattr(alpaca_executor.risk_config, "LIVE_TRADING_ENABLED", snapshot)
    if env_value is None:
        monkeypatch.delenv("LIVE_TRADING_ENABLED", raising=False)
    else:
        monkeypatch.setenv("LIVE_TRADING_ENABLED", env_value)

    alpaca_executor.main()

    assert seen == [expected]
