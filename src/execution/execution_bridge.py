from typing import Any

from src.execution.base_broker import BaseBroker as Broker
from src.risk.circuit_breakers import CircuitBreaker
from src.risk.position_sizer import PositionSizer


class ExecutionBridge:
    def __init__(self, broker: Broker, position_sizer: PositionSizer, circuit_breaker: CircuitBreaker):
        self.broker = broker
        self.sizer = position_sizer
        self.circuit_breaker = circuit_breaker
        self.daily_starting_equity = None
        self.peak_equity = None

    def execute_signal(self, ticker: str, signal: int, entry_price: float, atr: float, strategy_confidence: float = 100.0, regime: str = "normal") -> dict[str, Any]:
        if signal == 0:
            return {"status": "skipped", "reason": "Flat"}
        balance = self.broker.get_account_balance()
        current_equity = balance['equity'] if isinstance(balance, dict) else float(balance)
        if not self.daily_starting_equity:
            self.daily_starting_equity = current_equity
        if not self.peak_equity or current_equity > self.peak_equity:
            self.peak_equity = current_equity


        try:
            if not self.circuit_breaker.starting_equity_daily and self.daily_starting_equity:
                self.circuit_breaker.starting_equity_daily = self.daily_starting_equity
            self.circuit_breaker.check_circuit_breakers(lambda: current_equity)
        except Exception as e:  # noqa: BLE001 - Catching Exception to fail gracefully
            return {"status": "rejected", "reason": str(e)}


        # PositionSizer exposes size_position(...) -> PositionResult(size=...).
        # The previous call to a non-existent calculate_size() raised AttributeError
        # on every signal, so this path could never place an order.
        sizing = self.sizer.size_position(
            trade_stats=None,
            price=entry_price,
            regime=regime,
            account_value=current_equity,
        )
        quantity = int(getattr(sizing, "size", 0) or 0)
        if quantity <= 0:
            return {"status": "rejected", "reason": "Zero quantity"}

        side = "buy" if signal == 1 else "sell"
        order_res = self.broker.place_order(ticker, qty=quantity, side=side, order_type="market")
        return {"status": "executed", "broker_response": order_res, "quantity": quantity,
                "sizing_method": getattr(sizing, "method", "unknown")}
