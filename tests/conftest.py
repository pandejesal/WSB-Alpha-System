"""Suite-wide test isolation.

Some production scripts call ``logging.disable(logging.CRITICAL)`` at import
time (e.g. scripts/improve_strategy_v2.py). Importing such a module anywhere
in the suite would otherwise silence logging for every test that runs after
it — which is exactly what made tests/test_trial_ledger.py's assertLogs
cases fail only in a full-suite run. Restore the global logging state after
each test so results are order-independent.
"""
import logging

import pytest


@pytest.fixture(autouse=True)
def _restore_logging_state():
    logging.disable(logging.NOTSET)
    yield
    logging.disable(logging.NOTSET)
