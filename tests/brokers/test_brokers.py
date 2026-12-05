import unittest

from src.execution.alpaca_broker import AlpacaBroker


class TestBrokers(unittest.TestCase):
    """Fail-closed contract for a broker with no usable credentials.

    This test previously asserted the OPPOSITE: it called get_account_balance()
    on a credential-less broker and required a dict containing 'equity'. That
    only passed because the method returned a synthetic
    {'equity': initial_capital, 'cash': initial_capital} when the TradingClient
    could not be built. A circuit breaker reading that fake $100 equity saw a
    valid account and would never trip, so the assertion was encoding the bug
    rather than the contract.

    The correct contract: an unreadable account must raise, so a caller cannot
    mistake "cannot read" for "account is flat / has $100".
    """

    def test_missing_credentials_fail_closed_on_balance(self):
        broker = AlpacaBroker()
        if broker.client is not None:
            self.skipTest("Alpaca credentials are present; fail-closed path not exercised")

        with self.assertRaises(ConnectionError):
            broker.get_account_balance()

    def test_missing_credentials_fail_closed_on_positions(self):
        broker = AlpacaBroker()
        if broker.client is not None:
            self.skipTest("Alpaca credentials are present; fail-closed path not exercised")

        # An empty list is indistinguishable from "no positions", so a
        # reconciliation step could conclude the book is clean when it simply
        # could not be read.
        with self.assertRaises(ConnectionError):
            broker.get_positions()

    def test_place_order_still_fails_closed(self):
        broker = AlpacaBroker()
        if broker.client is not None:
            self.skipTest("Alpaca credentials are present; fail-closed path not exercised")

        with self.assertRaises(ConnectionError):
            broker.place_order("AAPL", qty=1.0, side="buy", order_type="market")


if __name__ == "__main__":
    unittest.main()
