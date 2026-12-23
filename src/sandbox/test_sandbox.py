import subprocess

import pytest

from src.sandbox.sandbox_env import (
    DEFAULT_TIMEOUT_SECONDS,
    TIMEOUT_ENV_VAR,
    PythonSandbox,
    SandboxError,
)


def test_sandbox_safe():
    sb = PythonSandbox()
    code = "import pandas as pd\nx = len([1, 2, 3])"
    success, msg = sb.execute(code)
    print(f"Safe code execution: success={success}, msg={msg}")
    assert success is True, msg

def test_sandbox_unsafe_builtin():
    sb = PythonSandbox()
    # This attempts to bypass AST `import` check but uses builtin __import__
    code = "__import__('os').system('echo hi')"
    try:
        sb.execute(code)
        assert False, "Should have thrown SandboxError"
    except SandboxError as e:
        print(f"Unsafe code correctly blocked by AST: {e}")

def test_default_timeout(monkeypatch):
    monkeypatch.delenv(TIMEOUT_ENV_VAR, raising=False)
    assert PythonSandbox().timeout == DEFAULT_TIMEOUT_SECONDS

def test_timeout_env_override(monkeypatch):
    monkeypatch.setenv(TIMEOUT_ENV_VAR, "120")
    assert PythonSandbox().timeout == 120

@pytest.mark.parametrize("garbage", ["", "abc", "0", "-5", "nan", "inf", "-inf", "1e999"])
def test_timeout_env_garbage_falls_back_to_default(monkeypatch, garbage):
    monkeypatch.setenv(TIMEOUT_ENV_VAR, garbage)
    assert PythonSandbox().timeout == DEFAULT_TIMEOUT_SECONDS

def test_explicit_timeout_wins_over_env(monkeypatch):
    monkeypatch.setenv(TIMEOUT_ENV_VAR, "120")
    assert PythonSandbox(timeout=5).timeout == 5

@pytest.mark.parametrize("bad", [0, -1, "abc", float("nan"), float("inf")])
def test_invalid_explicit_timeout_rejected(bad):
    with pytest.raises(ValueError):
        PythonSandbox(timeout=bad)

def test_timeout_is_enforced():
    # The sandbox must give up on non-terminating code instead of hanging.
    sb = PythonSandbox(timeout=0.5)
    success, _ = sb.execute("while True:\n    pass")
    assert success is False

def test_timeout_reported_in_message(monkeypatch):
    sb = PythonSandbox(timeout=0.5)

    def fake_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="runner", timeout=kwargs.get("timeout"))

    monkeypatch.setattr("src.sandbox.sandbox_env.subprocess.run", fake_run)
    success, msg = sb.execute("x = 1")
    assert success is False
    assert "timed out" in msg

if __name__ == "__main__":
    test_sandbox_safe()
    test_sandbox_unsafe_builtin()
