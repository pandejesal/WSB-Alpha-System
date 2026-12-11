import unittest

from src.execution.alpaca_broker import AlpacaBroker
from src.execution.execution_bridge import ExecutionBridge
from src.risk.circuit_breakers import CircuitBreaker
from src.risk.position_sizer import PositionSizer


class _FakeBroker:
    """In-memory broker: records orders instead of hitting Alpaca."""

    def __init__(self, equity: float = 100000.0):
        self._equity = equity
        self.orders = []

    def get_account_balance(self):
        return {'equity': self._equity, 'cash': self._equity}

    def place_order(self, ticker, qty=None, side=None, order_type="market", **kwargs):
        self.orders.append({"ticker": ticker, "qty": qty, "side": side})
        return {"status": "success", "order_id": "fake-1"}


class TestExecutionBridge(unittest.TestCase):
    def test_bridge_execution_flow(self):
        broker = _FakeBroker()
        bridge = ExecutionBridge(broker, PositionSizer(), CircuitBreaker())
        res = bridge.execute_signal("AAPL", signal=1, entry_price=150.0, atr=5.0)
        self.assertEqual(res["status"], "executed")
        self.assertEqual(len(broker.orders), 1)
        self.assertEqual(broker.orders[0]["ticker"], "AAPL")
        self.assertEqual(broker.orders[0]["side"], "buy")
        self.assertGreater(broker.orders[0]["qty"], 0)

    def test_bridge_circuit_breaker_halt(self):
        broker = AlpacaBroker()
        broker.get_account_balance = lambda: {'equity': 100.0, 'cash': 100.0}
        bridge = ExecutionBridge(broker, PositionSizer(), CircuitBreaker(daily_limit=0.0001))
        bridge.daily_starting_equity = 200.0
        bridge.peak_equity = 200.0
        res = bridge.execute_signal("AAPL", signal=1, entry_price=150.0, atr=5.0)
        self.assertEqual(res["status"], "rejected")
