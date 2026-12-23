import os
import sys
import unittest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.execution.alpaca_broker import AlpacaBroker
from src.monitoring.telegram_bot import TelegramBot
from src.risk.circuit_breakers import CircuitBreaker, TradingHaltedException


class TestPhase5(unittest.TestCase):

    def test_alpaca_short_sell_integer_qty(self):
        # Fractional short selling is disallowed: place_order must truncate
        # fractional qty to int before submission (no notional API exists).
        broker = AlpacaBroker()
        captured = {}

        class _FakeOrder:
            id = "fake-order-1"
            status = "accepted"

        class _FakeClient:
            def submit_order(self, req):
                captured["req"] = req
                return _FakeOrder()

        broker.client = _FakeClient()
        res = broker.place_order(symbol="AAPL", qty=2.7, side="sell")
        self.assertEqual(res["status"], "success")
        self.assertEqual(int(captured["req"].qty), 2)

    def test_circuit_breaker_fails_closed(self):
        cb = CircuitBreaker(daily_limit=0.05, weekly_limit=0.10, total_limit=0.15)

        # Mock network error get_equity func
        def failing_equity_fetch():
            raise ConnectionError("Network unreachable")

        with self.assertRaises(TradingHaltedException):
            cb.check_circuit_breakers(failing_equity_fetch)

        # Mock invalid data fail closed
        def invalid_equity_fetch():
            return -50.0

        with self.assertRaises(TradingHaltedException):
            cb.check_circuit_breakers(invalid_equity_fetch)

        # Mock standard trip
        cb.initialize_state(1000.0)
        def dropping_equity():
            return 900.0 # 10% drop, trips daily (which is 5%)

        with self.assertRaises(TradingHaltedException) as context:
            cb.check_circuit_breakers(dropping_equity)
        self.assertIn("Daily Loss Limit", str(context.exception))

    def test_telegram_approval_workflow(self):
        bot = TelegramBot()
        test_file = "strategies/test_approved.json"
        bot.approved_file = test_file

        # Ensure clean state
        if os.path.exists(test_file):
            os.remove(test_file)

        self.assertFalse(bot.is_approved("STRAT_123"))

        bot.handle_command("/approve STRAT_123")
        self.assertTrue(bot.is_approved("STRAT_123"))

        bot.handle_command("/reject STRAT_123")
        self.assertFalse(bot.is_approved("STRAT_123"))

        if os.path.exists(test_file):
            os.remove(test_file)

if __name__ == '__main__':
    unittest.main()
