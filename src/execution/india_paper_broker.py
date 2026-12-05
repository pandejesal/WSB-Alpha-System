"""Indian paper-trading fill simulator.

Why this exists
---------------
There is **no Indian broker paper-trading API that produces realistic fills.**
Verified 2026-12-06 across Zerodha, Dhan, Upstox, Angel One, 5paisa, Fyers and
Kotak Neo:

* Zerodha Kite -- no sandbox at all (FAQ, 28 Apr 2026: "Does Zerodha offer a
  sandbox environment? No.").
* Dhan -- sandbox exists but fills **every** order at a static Rs100 and resets
  capital daily; Dhan's own support page says it "is not a paper-trading
  environment".
* Upstox -- sandbox validates payloads only, no market matching.
* Angel One, 5paisa, Fyers, Kotak Neo -- no usable sandbox.

Zerodha's own staff tell developers to "implement a paper trading or dummy
execution layer within your application". So this module is not a workaround;
it is the standard approach.

Additionally, since **1 April 2026** SEBI requires a whitelisted static IP plus
daily TOTP for every API order path. GitHub Actions runners use dynamic IPs and
an IP may change at most once per calendar week, so live Indian order
placement from CI is regulatory-impossible. Paper simulation is the only
viable mode for this repo's GitHub-Actions architecture.

Design constraints specific to India
------------------------------------
* **Whole shares only.** No fractional quantities anywhere in Indian cash
  equity. A fractional fill is not a conservative approximation, it is a fill
  that could never have happened.
* **Costs are rupee-denominated and ticket-size aware.** The flat Rs15.34 DP
  charge means a small order is dominated by a fixed fee. See
  ``src/backtest/india_costs.py``.
* **No shorting.** Indian cash equity shorting requires a margin/MTF facility.
* **Circuit limits.** A stock at its upper or lower circuit cannot trade
  beyond the band, so an order can fail to fill. ``CircuitLimitError`` models
  this rather than assuming every order fills.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from enum import Enum

import pandas as pd

from src.backtest.india_costs import IndianCostModel, Segment, Side

logger = logging.getLogger(__name__)

__all__ = [
    "CircuitLimitError",
    "FillStatus",
    "IndianPaperBroker",
    "IndianPaperFill",
    "InsufficientFundsError",
    "NoPositionError",
]


class FillStatus(str, Enum):
    FILLED = "FILLED"
    REJECTED_CIRCUIT = "REJECTED_CIRCUIT"
    REJECTED_FUNDS = "REJECTED_FUNDS"
    REJECTED_ZERO_QTY = "REJECTED_ZERO_QTY"


class CircuitLimitError(RuntimeError):
    """Order could not fill because the scrip was at a circuit band."""


class InsufficientFundsError(RuntimeError):
    """Order cost exceeded available cash."""


class NoPositionError(RuntimeError):
    """Sell attempted with no held position."""


@dataclass
class IndianPaperFill:
    """One simulated fill, with its full rupee cost decomposition."""

    symbol: str
    side: Side
    quantity: int
    price: float
    trade_date: date
    cost_rupees: float
    cost_bps: float
    status: FillStatus = FillStatus.FILLED
    note: str = ""

    @property
    def notional(self) -> float:
        return self.quantity * self.price

    @property
    def net_cash_impact(self) -> float:
        """Signed cash change: negative for a buy, positive for a sell."""
        if self.side is Side.BUY:
            return -(self.notional + self.cost_rupees)
        return self.notional - self.cost_rupees


@dataclass
class _Position:
    quantity: int = 0
    cost_basis: float = 0.0  # total rupees paid, including fees
    last_price: float = 0.0

    @property
    def market_value(self) -> float:
        return self.quantity * self.last_price

    @property
    def unrealised_pnl(self) -> float:
        return self.market_value - self.cost_basis


class IndianPaperBroker:
    """Simulated Indian cash-equity broker. No network, no real money.

    Parameters
    ----------
    initial_cash:
        Starting cash in rupees.
    cost_model:
        Cost model; defaults to Zerodha delivery with DP charges.
    allow_fractional:
        Must stay False. Present only so a caller can assert the guard exists
        and so a future change is deliberate rather than accidental.
    circuit_bands:
        Optional mapping ``symbol -> (lower, upper)`` for the trade date. If a
        symbol has a band and the fill price sits at or beyond it, the order is
        rejected rather than silently filled.
    """

    def __init__(
        self,
        initial_cash: float = 10_000.0,
        cost_model: IndianCostModel | None = None,
        allow_fractional: bool = False,
    ) -> None:
        if initial_cash <= 0:
            raise ValueError("initial_cash must be positive")
        if allow_fractional:
            # Indian cash equity has no fractional shares. Allowing it would
            # simulate fills that cannot happen and inflate a backtest.
            raise ValueError(
                "fractional quantities are not available in Indian cash equity; "
                "allow_fractional must stay False"
            )
        self.cash = float(initial_cash)
        self.initial_cash = float(initial_cash)
        self.cost_model = cost_model or IndianCostModel("zerodha")
        self.positions: dict[str, _Position] = {}
        self.fills: list[IndianPaperFill] = []
        self.circuit_bands: dict[str, tuple[float, float]] = {}

    # -- accounting -----------------------------------------------------
    @property
    def market_value(self) -> float:
        return sum(p.market_value for p in self.positions.values())

    @property
    def equity(self) -> float:
        return self.cash + self.market_value

    @property
    def total_costs_paid(self) -> float:
        return sum(f.cost_rupees for f in self.fills)

    @property
    def return_pct(self) -> float:
        return (self.equity / self.initial_cash - 1.0) * 100.0

    def mark_to_market(self, prices: dict[str, float]) -> None:
        """Update last prices. Symbols absent from ``prices`` are left alone."""
        for sym, px in prices.items():
            if px <= 0:
                raise ValueError(f"price for {sym} must be positive, got {px}")
            if sym in self.positions:
                self.positions[sym].last_price = float(px)

    # -- guards ---------------------------------------------------------
    def _check_circuit(self, symbol: str, price: float) -> None:
        band = self.circuit_bands.get(symbol)
        if band is None:
            return
        lo, hi = band
        if price <= lo or price >= hi:
            raise CircuitLimitError(
                f"{symbol} at {price:.2f} is at/beyond its circuit band "
                f"[{lo:.2f}, {hi:.2f}]; order cannot fill"
            )

    @staticmethod
    def _whole_shares(qty: float) -> int:
        """Truncate toward zero. Never round up -- that would fabricate capital."""
        return int(qty)

    # -- orders ---------------------------------------------------------
    def buy(
        self,
        symbol: str,
        quantity: float,
        price: float,
        trade_date,
        reject_on_circuit: bool = True,
    ) -> IndianPaperFill:
        """Simulate a delivery buy at ``price``.

        Rejects rather than silently zero-filling when the truncated quantity
        is zero: a zero-quantity "fill" is indistinguishable from a successful
        no-op and would hide a sizing bug.
        """
        qty = self._whole_shares(quantity)
        d = pd.Timestamp(trade_date).date()

        if qty <= 0:
            fill = IndianPaperFill(
                symbol, Side.BUY, 0, float(price), d, 0.0, 0.0,
                FillStatus.REJECTED_ZERO_QTY,
                f"quantity {quantity} truncated to 0 whole shares",
            )
            self.fills.append(fill)
            return fill

        if price <= 0:
            raise ValueError(f"price must be positive, got {price}")

        if reject_on_circuit:
            self._check_circuit(symbol, price)

        leg = self.cost_model.leg(qty * price, Side.BUY, Segment.DELIVERY)
        total_out = qty * price + leg.total

        if total_out > self.cash:
            fill = IndianPaperFill(
                symbol, Side.BUY, qty, float(price), d, 0.0, 0.0,
                FillStatus.REJECTED_FUNDS,
                f"needs Rs{total_out:.2f} but cash is Rs{self.cash:.2f}",
            )
            self.fills.append(fill)
            return fill

        self.cash -= total_out
        pos = self.positions.setdefault(symbol, _Position())
        pos.quantity += qty
        pos.cost_basis += total_out
        pos.last_price = float(price)

        fill = IndianPaperFill(
            symbol, Side.BUY, qty, float(price), d,
            leg.total, leg.total_bps, FillStatus.FILLED, "",
        )
        self.fills.append(fill)
        return fill

    def sell(
        self,
        symbol: str,
        quantity: float,
        price: float,
        trade_date,
        reject_on_circuit: bool = True,
    ) -> IndianPaperFill:
        """Simulate a delivery sell. Charges the DP fee, which is the point."""
        qty = self._whole_shares(quantity)
        d = pd.Timestamp(trade_date).date()
        pos = self.positions.get(symbol)

        if pos is None or pos.quantity <= 0:
            raise NoPositionError(f"cannot sell {symbol}: no position held")
        if qty <= 0:
            fill = IndianPaperFill(
                symbol, Side.SELL, 0, float(price), d, 0.0, 0.0,
                FillStatus.REJECTED_ZERO_QTY,
                f"quantity {quantity} truncated to 0 whole shares",
            )
            self.fills.append(fill)
            return fill
        if qty > pos.quantity:
            raise NoPositionError(
                f"cannot sell {qty} of {symbol}: only {pos.quantity} held"
            )
        if price <= 0:
            raise ValueError(f"price must be positive, got {price}")

        if reject_on_circuit:
            self._check_circuit(symbol, price)

        leg = self.cost_model.leg(qty * price, Side.SELL, Segment.DELIVERY)
        proceeds = qty * price - leg.total
        self.cash += proceeds

        # Release cost basis pro rata so realised P&L is meaningful.
        fraction = qty / pos.quantity
        pos.cost_basis *= (1.0 - fraction)
        pos.quantity -= qty
        pos.last_price = float(price)
        if pos.quantity == 0:
            del self.positions[symbol]

        fill = IndianPaperFill(
            symbol, Side.SELL, qty, float(price), d,
            leg.total, leg.total_bps, FillStatus.FILLED, "",
        )
        self.fills.append(fill)
        return fill

    # -- reporting ------------------------------------------------------
    def summary(self) -> dict:
        return {
            "initial_cash": self.initial_cash,
            "cash": round(self.cash, 2),
            "market_value": round(self.market_value, 2),
            "equity": round(self.equity, 2),
            "return_pct": round(self.return_pct, 4),
            "total_costs_paid": round(self.total_costs_paid, 2),
            "open_positions": {s: p.quantity for s, p in self.positions.items()},
            "fills": len(self.fills),
            "rejected_fills": sum(
                1 for f in self.fills if f.status is not FillStatus.FILLED
            ),
        }

    def trade_log(self) -> pd.DataFrame:
        if not self.fills:
            return pd.DataFrame()
        return pd.DataFrame([
            {
                "symbol": f.symbol,
                "side": f.side.value,
                "quantity": f.quantity,
                "price": f.price,
                "date": f.trade_date,
                "notional": f.notional,
                "cost_rupees": f.cost_rupees,
                "cost_bps": f.cost_bps,
                "status": f.status.value,
                "note": f.note,
            }
            for f in self.fills
        ])
