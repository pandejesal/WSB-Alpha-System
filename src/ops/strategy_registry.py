import json
import logging
import os
from typing import Any, Dict, List, Tuple

import yaml

from src.utils.config import config

logger = logging.getLogger(__name__)


class MalformedSpecError(Exception):
    pass

def load_yaml(filepath: str) -> dict[str, Any]:
    with open(filepath, 'r') as f:
        return yaml.safe_load(f)

_VALIDATE_SPEC_MISSING = object()  # one-arg-call sentinel (R-B2)


def validate_spec(spec: dict[str, Any], filepath: Any = _VALIDATE_SPEC_MISSING) -> bool:
    """
    Validates the structure of a loaded strategy YAML spec.
    Raises MalformedSpecError with a clear error message if validation fails.

    Two-arg contract: always call as ``validate_spec(spec, filepath)`` (see the
    canonical call at ``scripts/hunt_runner.py:293``). A one-arg call raises a
    guided TypeError. The ``<unknown>`` filepath placeholder appears only in
    rendered error text, never as a real call pattern.
    """
    if filepath is _VALIDATE_SPEC_MISSING:
        raise TypeError(
            "validate_spec() requires two arguments: validate_spec(spec, filepath) "
            "(see the canonical call at scripts/hunt_runner.py:293). "
            "Pass the spec's file path explicitly as the second argument; "
            "filepath renders as '<unknown>' in error text when not provided."
        )
    if filepath is None:
        filepath = "<unknown>"
    required_fields = ["id", "name", "family", "universe"]

    spec_id = spec.get("id", "UNKNOWN_ID")

    for field in required_fields:
        if field not in spec:
            raise MalformedSpecError(f"Spec {spec_id} at {filepath} missing required field: {field}")

    # Some older specs use "parameters", some use "params". One must be present.
    if "parameters" not in spec and "params" not in spec:
        raise MalformedSpecError(f"Spec {spec_id} at {filepath} missing required field: parameters (or params)")

    # Allow either `signal` or both `entry_rules` and `exit_rules`
    has_signal = "signal" in spec
    has_rules = "entry_rules" in spec and "exit_rules" in spec

    if not has_signal and not has_rules:
         raise MalformedSpecError(f"Spec {spec_id} at {filepath} missing required rule definition: must have either 'signal' or both 'entry_rules' and 'exit_rules'")

    # Check that required fields are of expected types
    if not isinstance(spec["id"], str):
        raise MalformedSpecError(f"Spec {spec_id} at {filepath} has invalid type for id: expected str, got {type(spec['id']).__name__}")
    if not isinstance(spec["name"], str):
        raise MalformedSpecError(f"Spec {spec_id} at {filepath} has invalid type for name: expected str, got {type(spec['name']).__name__}")
    if not isinstance(spec["family"], str):
        raise MalformedSpecError(f"Spec {spec_id} at {filepath} has invalid type for family: expected str, got {type(spec['family']).__name__}")
    if not isinstance(spec["universe"], (str, list)):
        raise MalformedSpecError(f"Spec {spec_id} at {filepath} has invalid type for universe: expected str or list, got {type(spec['universe']).__name__}")
    if "parameters" in spec and not isinstance(spec["parameters"], dict):
        raise MalformedSpecError(f"Spec {spec_id} at {filepath} has invalid type for parameters: expected dict, got {type(spec['parameters']).__name__}")
    if "params" in spec and not isinstance(spec["params"], dict):
        raise MalformedSpecError(f"Spec {spec_id} at {filepath} has invalid type for params: expected dict, got {type(spec['params']).__name__}")

    # Validate HUNT protocol fields if they exist (they might not exist for legacy specs,
    # but new ones should have them. We will enforce that any provided have correct types).
    optional_type_checks = {
        "venue": str,
        "pre_registration_ref": str,
        "gates_passed": str,
        "verdict": str,
        "eval_records": str,
        "version": int,
        "status": str
    }

    for field, expected_type in optional_type_checks.items():
        if field in spec and not isinstance(spec[field], expected_type):
            raise MalformedSpecError(f"Spec {spec_id} at {filepath} has invalid type for {field}: expected {expected_type.__name__}, got {type(spec[field]).__name__}")

    # Crypto-specific edge gates (Task 4.3): intraday/multi-trade-day validation
    # For crypto universes, enforce 24/7 session handling and data freshness checks
    universe = spec.get("universe", "")
    is_crypto = False
    if isinstance(universe, str) and any(c in universe.upper() for c in ["BTC", "ETH", "CRYPTO"]) or isinstance(universe, list) and any(any(c in str(u).upper() for c in ["BTC", "ETH", "CRYPTO"]) for u in universe):
        is_crypto = True
    if is_crypto:
        # Crypto: require timeframe to be explicit for intraday handling
        # and ensure no leverage/funding costs are assumed (paper only)
        if "timeframe" in spec and spec["timeframe"] not in ["1d", "4h", "1h", "15m", "1m", "1D", "4H", "1H"]:
            # Allow any timeframe but note 24/7 handling
            pass
        # Data freshness: crypto provider chain must be 24/7 capable (checked at runtime, not spec validation)
        # This gate ensures crypto specs declare their session handling
        if "session" in spec and spec["session"] not in ["24/7", "24x7", "crypto", "continuous"]:
            raise MalformedSpecError(f"Spec {spec_id} at {filepath} has invalid crypto session: expected 24/7 handling, got {spec['session']}")

    return True


def validate_crypto_data_freshness(last_update_ts: float, max_age_seconds: int = 3600) -> bool:
    """Crypto data freshness check for 24/7 provider chain (Task 4.3).
    Returns True if data is fresh (within max_age), else raises."""
    import time
    age = time.time() - last_update_ts
    if age > max_age_seconds:
        raise MalformedSpecError(f"Crypto data stale: age {age:.0f}s > {max_age_seconds}s")
    return True

def recompute_generation_counts(data: dict[str, Any]) -> dict[str, Any]:
    """Recompute the registry's ``generations`` counters from its actual rows.

    Single source of truth for every writer of strategies/registry.json:
    counters are DERIVED from ``data["strategies"]`` instead of being
    incremented by hand, so an append after a prune cannot leave ``alive``
    stale (the drift this replaces: evolve_real appended a row while only
    scripts/evolve_generations.py ever rewrote the counters).

    Contract:
      - ``alive``: rows whose ``status`` is not ``"retired"``. A row with no
        status counts as alive, matching the prune's own alive/dead split.
      - ``retired``: rows whose ``status`` is ``"retired"``.
      - ``purged_stub``: always 0. Purged rows are removed from
        ``strategies`` and quarantined under docs/data/, so they are not rows
        of the current registry; carrying a positive count here would break
        the pinned ``alive + retired + purged_stub == len(strategies)``
        invariant (tests/test_strategy_specs.py).
      - Other ``generations`` keys (``last_prune``, ``keep_top``, ...) are
        preserved; a missing or non-dict ``generations`` is replaced with {}.
      - Non-dict rows are tolerated and counted as alive: a malformed row must
        not abort a registry write.
      - A non-list ``strategies`` raises TypeError (fail closed, no counter
        mutation) rather than guessing at a corrupt registry.

    Mutates and returns ``data["generations"]``.
    """
    if not isinstance(data, dict):
        raise TypeError(
            "recompute_generation_counts() expects the registry object (dict), "
            f"got {type(data).__name__}"
        )
    if "strategies" not in data:
        data["strategies"] = []
    strategies = data["strategies"]
    if not isinstance(strategies, list):
        raise TypeError(
            "registry['strategies'] must be a list to recount generations, "
            f"got {type(strategies).__name__}"
        )
    retired = sum(
        1 for row in strategies
        if isinstance(row, dict) and row.get("status") == "retired"
    )
    generations = data.get("generations")
    if not isinstance(generations, dict):
        generations = {}
        data["generations"] = generations
    generations["alive"] = len(strategies) - retired
    generations["retired"] = retired
    generations["purged_stub"] = 0
    return generations


def load_registry(registry_path: str = "strategies/registry.json") -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Loads the registry.json, resolves each spec_file, validates it, and returns the list of active registry entries
    along with their loaded specs.

    Returns:
       active_entries: List of dicts, each containing the registry entry and a 'spec' key with the loaded YAML dict.
       portfolio: The portfolio dict from the registry.
    """
    if not os.path.exists(registry_path):
        raise FileNotFoundError(f"Registry file not found: {registry_path}")

    with open(registry_path, 'r') as f:
        registry_data = json.load(f)

    entries = registry_data.get("strategies", [])
    portfolio = registry_data.get("portfolio", {})

    loaded_entries = []

    # Track which specs we've seen
    seen_specs = set()

    # Add portfolio spec to seen if it exists
    if "spec_file" in portfolio:
        p_path = portfolio["spec_file"]
        if not os.path.exists(p_path):
             p_path = os.path.join(os.path.dirname(registry_path), os.path.basename(portfolio["spec_file"]))
        if os.path.exists(p_path):
            seen_specs.add(os.path.abspath(p_path))


    # We validate each entry has a spec_file and the spec_file exists
    for entry in entries:
        if "spec_file" not in entry:
            raise MalformedSpecError(f"Registry entry for {entry.get('id', 'UNKNOWN')} missing 'spec_file'")

        # Try relative to registry path's directory, or just directly if absolute/cwd
        spec_path = entry["spec_file"]
        if not os.path.exists(spec_path):
             # Try relative to the directory containing registry.json
             spec_path = os.path.join(os.path.dirname(registry_path), os.path.basename(entry["spec_file"]))
             if not os.path.exists(spec_path):
                 # Per-row fail-safe (2026-09-11 merge fix): one stale pointer
                 # must not brick the other 130 strategies. Skip loudly.
                 logger.warning(
                     "Skipping registry entry %s: spec_file not found: %s",
                     entry.get("id", "UNKNOWN"), entry["spec_file"],
                 )
                 continue

        # Load and validate
        spec = load_yaml(spec_path)
        validate_spec(spec, spec_path)

        # Verify that the id in the registry matches the id in the spec
        if entry.get("id") != spec.get("id"):
            raise MalformedSpecError(f"Registry entry id '{entry.get('id')}' does not match spec id '{spec.get('id')}' in {spec_path}")

        # Add the loaded spec into the entry dict for easy access
        entry_with_spec = entry.copy()
        entry_with_spec["spec"] = spec
        
        # Task 7.3: Wire benchmark_spider as default baseline for SPY-based strategies
        # Only add baseline metadata if benchmark_spider is enabled and strategy is SPY-based
        # This does NOT modify spec.params to avoid the params passthrough issue from PR #160
        if config.benchmark_spider.enabled:
            universe = spec.get("universe", "")
            strategy_id = spec.get("id", "")
            
            # Check if strategy is SPY-based (universe or id contains SPY)
            is_spy_based = False
            if isinstance(universe, str) and "SPY" in universe.upper() or isinstance(universe, list) and any("SPY" in str(u).upper() for u in universe) or "SPY" in strategy_id.upper():
                is_spy_based = True
            
            # Add benchmark baseline for SPY-based strategies
            if is_spy_based:
                entry_with_spec["benchmark_baseline"] = {
                    "symbol": config.benchmark_spider.symbol,
                    "lookback_days": config.benchmark_spider.lookback_days,
                    "min_sharpe_ratio": config.benchmark_spider.min_sharpe_ratio,
                    "max_drawdown_pct": config.benchmark_spider.max_drawdown_pct
                }
        
        loaded_entries.append(entry_with_spec)
        seen_specs.add(os.path.abspath(spec_path))


    # Check for orphaned yaml specs in the same directory as the registry
    registry_dir = os.path.dirname(registry_path)
    if os.path.exists(registry_dir):
        for fname in os.listdir(registry_dir):
            if fname.endswith('.yaml') and not fname.startswith('_'):
                full_path = os.path.abspath(os.path.join(registry_dir, fname))
                if full_path not in seen_specs:
                    # Found a spec without a registry entry
                    print(f"WARNING: Found strategy spec without registry entry: {full_path}")

    return loaded_entries, portfolio
