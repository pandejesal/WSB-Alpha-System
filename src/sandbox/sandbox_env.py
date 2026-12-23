import ast
import json
import math
import os
import subprocess
import sys
import tempfile

# Default wall-clock budget for sandboxed execution. A cold `import pandas`
# measures ~16s on Windows/Anaconda, so the former 10s default was too tight.
DEFAULT_TIMEOUT_SECONDS = 60.0
TIMEOUT_ENV_VAR = "SANDBOX_TIMEOUT_SECONDS"
TIMEOUT_BUFFER_SECONDS = 2.0


def _parse_timeout(raw: str) -> float | None:
    """Return a positive finite timeout in seconds, or None if unusable."""
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    return value


def resolve_timeout_seconds() -> float:
    """Resolve the sandbox timeout from SANDBOX_TIMEOUT_SECONDS, fail-closed.

    A missing or malformed override (non-numeric, NaN, inf, zero or negative)
    falls back to DEFAULT_TIMEOUT_SECONDS: the timeout is a safety boundary, so
    garbage must never disable it or shrink it unexpectedly.
    """
    raw = os.environ.get(TIMEOUT_ENV_VAR)
    if raw is None:
        return DEFAULT_TIMEOUT_SECONDS
    parsed = _parse_timeout(raw.strip())
    return DEFAULT_TIMEOUT_SECONDS if parsed is None else parsed


class SandboxError(Exception):
    pass

class ASTValidator(ast.NodeVisitor):
    def __init__(self, allowed_modules: list):
        self.allowed_modules = set(allowed_modules)
        self.violations = []

    def visit_Import(self, node: ast.Import):
        for alias in node.names:
            base_module = alias.name.split('.')[0]
            if base_module not in self.allowed_modules:
                self.violations.append(f"Disallowed import: {alias.name}")
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom):
        if node.module:
            base_module = node.module.split('.')[0]
            if base_module not in self.allowed_modules:
                self.violations.append(f"Disallowed import: {node.module}")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id == '__import__':
            self.violations.append("Direct call to __import__ is not allowed.")
        self.generic_visit(node)

class PythonSandbox:
    def __init__(self, timeout: float | None = None, max_memory_mb: int = 512):
        if timeout is None:
            self.timeout = resolve_timeout_seconds()
        else:
            parsed = _parse_timeout(str(timeout))
            if parsed is None:
                raise ValueError(
                    f"timeout must be a positive finite number, got {timeout!r}"
                )
            self.timeout = parsed
        self.max_memory_mb = max_memory_mb
        self.allowed_modules = ['math', 'datetime', 'typing', 'pandas', 'numpy', 'scipy', 'statsmodels', 'json']

    def validate_ast(self, code: str) -> bool:
        try:
            tree = ast.parse(code)
            validator = ASTValidator(self.allowed_modules)
            validator.visit(tree)
            if validator.violations:
                raise SandboxError(f"AST Validation failed: {', '.join(validator.violations)}")
            return True
        except SyntaxError as e:
            raise SandboxError(f"Syntax Error in generated code: {e}")

    def _get_runner_script(self, code_path: str, result_path: str) -> str:
        # We run the code in a subprocess. We apply resource limits if on Unix.
        # RLIMIT_CPU takes whole seconds, so round the (possibly fractional)
        # wall-clock budget up and never pass 0, which would mean "no CPU time".
        cpu_limit_seconds = max(1, math.ceil(self.timeout))
        script = f"""
import sys
import json
import platform

def apply_limits():
    if platform.system() == 'Linux' or platform.system() == 'Darwin':
        try:
            import resource
            # Limit memory (bytes)
            mem_limit = {self.max_memory_mb} * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (mem_limit, mem_limit))
            # Limit CPU time (seconds)
            resource.setrlimit(resource.RLIMIT_CPU, ({cpu_limit_seconds}, {cpu_limit_seconds}))
        except ValueError:
            pass

apply_limits()

try:
    # Execute the generated code
    # The AST validator is the primary gatekeeper for dangerous imports.
    # We remove explicitly dangerous builtins like eval and exec,
    # but retain __import__ so valid AST imports can succeed, and retain core types (len, int, list).
    safe_builtins = __builtins__.copy() if isinstance(__builtins__, dict) else __builtins__.__dict__.copy()
    dangerous_builtins = ['eval', 'exec', 'compile', 'open', 'input']
    for b in dangerous_builtins:
        safe_builtins.pop(b, None)

    namespace = {{"__builtins__": safe_builtins}}
    with open({code_path!r}, 'r') as f:
        exec(f.read(), namespace)

    # We expect the strategy to define a 'run_strategy' function or similar.
    # For sandboxing pure validation, just executing it without error is a start.
    result = {{"status": "success"}}
except Exception as e:
    result = {{"status": "error", "message": str(e)}}

with open({result_path!r}, 'w') as f:
    json.dump(result, f)
"""
        return script

    def execute(self, code: str) -> tuple[bool, str]:
        self.validate_ast(code)

        with tempfile.TemporaryDirectory() as temp_dir:
            code_path = os.path.join(temp_dir, 'strategy.py')
            runner_path = os.path.join(temp_dir, 'runner.py')
            result_path = os.path.join(temp_dir, 'result.json')

            with open(code_path, 'w') as f:
                f.write(code)

            with open(runner_path, 'w') as f:
                f.write(self._get_runner_script(code_path, result_path))

            try:
                subprocess.run(  # noqa: PLW1510 - Implicit check=False is acceptable
                    [sys.executable, runner_path],
                    capture_output=True,
                    text=True,
                    timeout=self.timeout + TIMEOUT_BUFFER_SECONDS  # Buffer for OS
                )

                if os.path.exists(result_path):
                    with open(result_path, 'r') as f:
                        res = json.load(f)
                    if res.get('status') == 'success':
                        return True, "Execution successful"
                    else:
                        return False, res.get('message', 'Unknown error')
                return False, "Result file not generated."

            except subprocess.TimeoutExpired:
                return False, f"Execution timed out after {self.timeout:g} seconds."
            except Exception as e:  # noqa: BLE001 - Catching Exception to fail gracefully
                return False, f"Sandbox error: {e!s}"
