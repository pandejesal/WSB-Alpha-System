"""Tests for ExecutionWrapper retry classification and failure envelope.

All sleeps are patched out so the suite does not spend seconds in backoff.
"""

from __future__ import annotations

import unittest
from unittest import mock

from src.execution.execution_wrapper import ExecutionWrapper


class _Broker:
    """Broker whose place_order raises whatever exception it is configured with."""

    def __init__(self, exc=None, result=None):
        self.exc = exc
        self.result = result if result is not None else {"status": "success", "order_id": "oid-1"}
        self.calls = 0
        self.cancelled = []

    def place_order(self, symbol, qty, side, order_type, stop_loss_price, client_order_id):
        self.calls += 1
        if self.exc is not None:
            raise self.exc
        return self.result

    def cancel_order(self, symbol):
        self.cancelled.append(symbol)
        return True


class TestRetryClassification(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch("src.execution.execution_wrapper.time.sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def test_transient_error_is_retried(self):
        broker = _Broker(exc=ConnectionError("connection reset"))
        w = ExecutionWrapper(broker, max_retries=3, base_timeout=0.0)
        res = w.place_order("AAPL", 1.0, "buy")
        # 1 initial attempt + 3 retries = 4 calls before the fail-closed path.
        self.assertEqual(broker.calls, 4)
        self.assertEqual(res["status"], "failed")

    def test_non_transient_error_is_not_retried(self):
        """A deterministic error cannot succeed on retry; retrying only delays
        the fail-closed cancel-and-halt that actually protects the account."""
        broker = _Broker(exc=ValueError("qty must be positive"))
        w = ExecutionWrapper(broker, max_retries=3, base_timeout=0.0)
        res = w.place_order("AAPL", -1.0, "buy")
        self.assertEqual(broker.calls, 1, "must not retry a deterministic error")
        self.assertEqual(res["status"], "failed")
        self.assertIn("ValueError", res["error"])

    def test_keyerror_and_typeerror_not_retried(self):
        for exc in (KeyError("price"), TypeError("bad arg")):
            broker = _Broker(exc=exc)
            w = ExecutionWrapper(broker, max_retries=3, base_timeout=0.0)
            w.place_order("AAPL", 1.0, "buy")
            self.assertEqual(broker.calls, 1, f"{type(exc).__name__} must not retry")

    def test_timeout_is_retried(self):
        broker = _Broker(exc=TimeoutError("read timed out"))
        w = ExecutionWrapper(broker, max_retries=2, base_timeout=0.0)
        w.place_order("AAPL", 1.0, "buy")
        self.assertEqual(broker.calls, 3)

    def test_success_returns_broker_payload_unchanged(self):
        broker = _Broker(result={"status": "success", "order_id": "oid-9"})
        w = ExecutionWrapper(broker, max_retries=3, base_timeout=0.0)
        res = w.place_order("AAPL", 1.0, "buy")
        self.assertEqual(res, {"status": "success", "order_id": "oid-9"})
        self.assertEqual(broker.calls, 1)


class TestFailureEnvelope(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch("src.execution.execution_wrapper.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_halted_symbol_returns_explicit_failure(self):
        w = ExecutionWrapper(_Broker(), max_retries=1, base_timeout=0.0)
        w.halted_symbols.add("AAPL")
        res = w.place_order("AAPL", 1.0, "buy")
        # Previously returned a bare {}, indistinguishable from a broker reply
        # that simply carried no fields.
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["reason"], "symbol_halted")
        self.assertIsNone(res["order_id"])

    def test_failed_order_marks_status_failed_and_halts_symbol(self):
        broker = _Broker(exc=ValueError("boom"))
        w = ExecutionWrapper(broker, max_retries=1, base_timeout=0.0)
        res = w.place_order("AAPL", 1.0, "buy")
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["reason"], "execution_failed")
        self.assertEqual(res["symbol"], "AAPL")
        self.assertIn("AAPL", w.halted_symbols)
        self.assertEqual(broker.cancelled, ["AAPL"])

    def test_cancel_failure_still_returns_failure_envelope(self):
        class _BadCancel(_Broker):
            def cancel_order(self, symbol):
                raise RuntimeError("cannot cancel")

        w = ExecutionWrapper(_BadCancel(exc=ValueError("boom")), max_retries=1, base_timeout=0.0)
        res = w.place_order("AAPL", 1.0, "buy")
        self.assertEqual(res["status"], "failed")
        self.assertIn("AAPL", w.halted_symbols)

    def test_failure_is_truthy_so_naive_truthiness_checks_break_loudly(self):
        """A dict-shaped failure must carry an explicit status. Callers that
        used `if not result` were silently treating a failure as 'no order',
        which is why the envelope is a dict rather than None."""
        w = ExecutionWrapper(_Broker(exc=ValueError("boom")), max_retries=1, base_timeout=0.0)
        res = w.place_order("AAPL", 1.0, "buy")
        self.assertIn("status", res)
        self.assertNotEqual(res.get("status"), "success")


class TestMockedDependencySafety(unittest.TestCase):
    """Regression: several tests in this repo install
    ``sys.modules['ccxt'] = MagicMock()``. That makes ``ccxt.NetworkError`` a
    MagicMock attribute rather than a class, and putting it in an ``except``
    clause raises "catching classes that do not inherit from BaseException is
    not allowed" - turning a recoverable broker error into a hard failure and
    skipping the fail-closed path."""

    def setUp(self):
        patcher = mock.patch("src.execution.execution_wrapper.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_transient_types_survive_a_mocked_ccxt(self):
        from src.execution.execution_wrapper import _transient_types

        fake = mock.MagicMock()
        with mock.patch.dict("sys.modules", {"ccxt": fake}):
            types = _transient_types()

        self.assertTrue(types, "must never return an empty retry set")
        for t in types:
            self.assertIsInstance(t, type)
            self.assertTrue(issubclass(t, BaseException), f"{t!r} is not an exception class")

    def test_retries_still_work_with_a_mocked_ccxt(self):
        broker = _Broker(exc=TimeoutError("read timed out"))
        w = ExecutionWrapper(broker, max_retries=2, base_timeout=0.0)
        with mock.patch.dict("sys.modules", {"ccxt": mock.MagicMock()}):
            res = w.place_order("AAPL", 1.0, "buy")
        self.assertEqual(broker.calls, 3, "TimeoutError must still retry")
        self.assertEqual(res["status"], "failed")

    def test_non_transient_still_not_retried_with_a_mocked_ccxt(self):
        broker = _Broker(exc=ValueError("bad qty"))
        w = ExecutionWrapper(broker, max_retries=3, base_timeout=0.0)
        with mock.patch.dict("sys.modules", {"ccxt": mock.MagicMock()}):
            res = w.place_order("AAPL", 1.0, "buy")
        self.assertEqual(broker.calls, 1)
        self.assertIn("ValueError", res["error"])


if __name__ == "__main__":
    unittest.main()
