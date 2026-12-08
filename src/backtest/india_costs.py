"""Indian equity transaction-cost model.

Why this exists
---------------
The US cost model (``config/risk_config.py``, ``evolve_real._tiered_cost_bps``)
uses a flat per-side basis-point charge. That is structurally wrong for India
in two ways that both bias a backtest toward accepting dead strategies:

1. **Statutory charges are ~2/3 government tax, not broker/impact.** Delivery
   STT is 0.1% on *both* legs, stamp duty 0.015% on the buy, plus exchange and
   SEBI turnover fees. Statutory floor is 22.25 bps round trip (24.58 bps if
   the SEBI fee is wrongly modelled as 0.0001 instead of 10/1e7 — a real trap,
   since 0.0001 reads as "a tenth of a basis point" but is 1 bp).
2. **A flat rupee DP fee dominates small tickets.** The depository charge on a
   delivery sell is a fixed ~Rs15-24 regardless of trade size. On a Rs2,000
   ticket it is 77.5% of total cost. A flat bps model is wrong by ~3x at
   Rs3,500 and wrong in the direction that flatters the strategy.

Every rate below was verified against NSE circulars and broker pricing pages
on 2026-12-06, and the arithmetic was independently recomputed in
``tools/verify_indian_costs.py``. Statutory lines are circular-backed and
stable; broker lines change without notice and are the caller's choice.

Design notes
------------
* ``cost_bps`` is ticket-size aware: it takes the trade *value*, not just the
  instrument, because the fixed DP component cannot be expressed in bps.
* GST is charged on (brokerage + exchange + SEBI) and **not** on STT or stamp
  duty. This is the single most common error in Indian cost models.
* STT rates for F&O changed twice recently (1 Oct 2024, 1 Apr 2026). A
  backtest window crossing those dates is regime-dependent; see
  ``STT_REGIME_CHANGES``.
* Rates are NOT date-varying in this model. A multi-year backtest that spans
  a rate change will use the current rate. This is a known, documented
  conservatism for delivery (unchanged since 2012) and an unmodelled
  inaccuracy for F&O. ``IndianCostModel.stt_rate_for`` exposes the regime table so
  a caller that cares can do better.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

__all__ = [
    "STT_REGIME_CHANGES",
    "BrokerSchedule",
    "CostBreakdown",
    "IndianCostModel",
    "Segment",
    "Side",
    "default_model",
    "india_delivery_cost_bps",
]


class Segment(str, Enum):
    """Trade segment. STT/exchange/stamp rates all differ by segment."""

    DELIVERY = "delivery"
    INTRADAY = "intraday"
    FUTURES = "futures"
    OPTIONS = "options"


class Side(str, Enum):
    BUY = "buy"
    SELL = "sell"


# --- Statutory rates (NSE, as of 2026-12-06) -------------------------------
# NSE circular NSE/FATAX/73524 (31 Mar 2026) for STT; NSE/FA/73061
# (27 Feb 2026) for exchange charges, effective 1 Mar 2026.

# STT: (buy_rate, sell_rate, base) where base is 'value' or 'premium'.
_STT: dict[Segment, tuple[float, float, str]] = {
    Segment.DELIVERY: (0.001, 0.001, "value"),      # 0.1% BOTH legs
    Segment.INTRADAY: (0.0, 0.00025, "value"),      # 0.025% sell only
    Segment.FUTURES: (0.0, 0.0005, "value"),        # 0.05% sell only (was 0.02%)
    Segment.OPTIONS: (0.0, 0.0015, "premium"),      # 0.15% sell only (was 0.10%)
}

# Exchange transaction charge per leg (NSE).
_EXCHANGE: dict[Segment, float] = {
    Segment.DELIVERY: 0.0000307,   # 0.00307% of turnover
    Segment.INTRADAY: 0.0000307,
    Segment.FUTURES: 0.0000183,    # 0.00183% of contract value
    Segment.OPTIONS: 0.0003553,    # 0.03553% of premium
}

# Stamp duty, BUY side only, uniform nationwide since 1 Jul 2020.
_STAMP: dict[Segment, float] = {
    Segment.DELIVERY: 0.00015,     # 0.015%
    Segment.INTRADAY: 0.00003,     # 0.003%
    Segment.FUTURES: 0.00002,      # 0.002%
    Segment.OPTIONS: 0.00003,      # 0.003% of premium
}

# SEBI turnover fee: Rs10 per crore, both legs, all segments.
_SEBI_FEE = 10.0 / 1e7

# GST rate on (brokerage + exchange + SEBI). NOT on STT or stamp duty.
_GST_RATE = 0.18

# STT regime changes. A backtest spanning these dates is regime-dependent for
# F&O. Delivery has been 0.1%/0.1% since 2012 and is unaffected.
#
# The FIRST entry is the pre-Oct-2024 baseline. Without it, a date before any
# change falls through to the current rate and a historical backtest silently
# overstates F&O costs -- verified as a real bug: stt_rate_for("2020-01-01",
# FUTURES, SELL) returned 0.0005 (today's rate) instead of 0.000125.
STT_REGIME_CHANGES: tuple[tuple[str, Segment, float], ...] = (
    # Baseline in force before 1 Oct 2024 (Budget Jul 2024 rates).
    ("1900-01-01", Segment.FUTURES, 0.000125),  # 0.0125%
    ("1900-01-01", Segment.OPTIONS, 0.000625),  # 0.0625%
    # 1 Oct 2024: Budget Jul 2024 took effect.
    ("2024-10-01", Segment.FUTURES, 0.0002),    # 0.0125% -> 0.02%
    ("2024-10-01", Segment.OPTIONS, 0.0010),    # 0.0625% -> 0.10%
    # 1 Apr 2026: Finance Act 2026.
    ("2026-04-01", Segment.FUTURES, 0.0005),    # 0.02% -> 0.05%
    ("2026-04-01", Segment.OPTIONS, 0.0015),    # 0.10% -> 0.15%
)


@dataclass(frozen=True)
class BrokerSchedule:
    """Broker-specific fees. Statutory charges are NOT here.

    ``delivery_brokerage`` is (rate, cap, floor): brokerage per order is
    ``min(rate * value, cap)`` then raised to ``floor`` if non-zero. Zerodha
    and Dhan are (0, 0, 0) i.e. free delivery.

    ``dp_charge`` is the depository fee on a delivery SELL, GST-inclusive.
    It is zero for intraday and F&O.

    DP CHARGE GRANULARITY, stated honestly: ``leg()`` is stateless and adds
    the fee on EVERY sell call. Zerodha and Upstox actually charge once per
    scrip per DAY regardless of how many times you sell it, so two same-day
    sells of one scrip are overcharged by one fee here. Dhan, Groww and Angel
    One charge per sell instruction, so for them the per-call model is exact.
    The bias direction is cost OVERSTATEMENT, which kills real edges rather
    than flattering dead ones. A caller that splits orders intraday should
    dedup on (scrip, date) itself.
    """

    name: str
    delivery_brokerage: tuple[float, float, float] = (0.0, 0.0, 0.0)
    intraday_brokerage: tuple[float, float, float] = (0.0003, 20.0, 0.0)
    fno_brokerage_per_order: float = 20.0
    dp_charge: float = 15.34


# Verified against broker pricing pages 2026-12-06.
BROKERS: dict[str, BrokerSchedule] = {
    "zerodha": BrokerSchedule("zerodha", (0.0, 0.0, 0.0), (0.0003, 20.0, 0.0), 20.0, 15.34),
    "dhan": BrokerSchedule("dhan", (0.0, 0.0, 0.0), (0.0003, 20.0, 0.0), 20.0, 14.75),
    # Groww / Angel One: 0.1% or Rs20, whichever lower, minimum Rs5.
    "groww": BrokerSchedule("groww", (0.001, 20.0, 5.0), (0.001, 20.0, 5.0), 20.0, 23.60),
    "angelone": BrokerSchedule("angelone", (0.001, 20.0, 5.0), (0.001, 20.0, 5.0), 20.0, 23.60),
    # Upstox: flat Rs20 on delivery, no percentage cap. Encoded with a floor of
    # Rs20 so it is exact for ANY positive value; the earlier (1.0, 20.0, 0.0)
    # form returned min(1.0*value, 20), which is Rs20 only for value >= 20 and
    # undercharges below that (Rs5 -> Rs5). Found by audit.
    "upstox": BrokerSchedule("upstox", (1.0, 20.0, 20.0), (0.001, 20.0, 0.0), 20.0, 23.60),
}


@dataclass(frozen=True)
class CostBreakdown:
    """Per-leg cost decomposition in rupees. ``total`` is the sum of parts."""

    segment: Segment
    side: Side
    value: float
    brokerage: float
    stt: float
    exchange: float
    sebi: float
    stamp_duty: float
    gst: float
    dp_charge: float

    @property
    def total(self) -> float:
        return (
            self.brokerage
            + self.stt
            + self.exchange
            + self.sebi
            + self.stamp_duty
            + self.gst
            + self.dp_charge
        )

    @property
    def total_bps(self) -> float:
        """Total cost in basis points of the leg's value.

        Raises ``ValueError`` if ``value`` is not positive. Returns NaN if
        ``value`` is NaN, which cannot happen through ``leg()`` because it
        rejects NaN up front.
        """
        if self.value <= 0:
            raise ValueError(f"value must be positive, got {self.value}")
        return self.total / self.value * 10_000.0

    @property
    def statutory_bps(self) -> float:
        """Statutory-only portion (no brokerage, no DP) in bps.

        GST here is recomputed on (exchange + SEBI) only. Reusing ``self.gst``
        would include the 18% charged on brokerage, which is not statutory and
        overstates the figure by up to +667% on a small Groww intraday ticket.
        """
        if self.value <= 0:
            raise ValueError(f"value must be positive, got {self.value}")
        stat = (
            self.stt
            + self.exchange
            + self.sebi
            + self.stamp_duty
            + _GST_RATE * (self.exchange + self.sebi)
        )
        return stat / self.value * 10_000.0


class IndianCostModel:
    """Ticket-size-aware Indian equity cost model.

    Unlike the US flat-bps model, cost here is a function of trade *value*
    because the fixed DP charge cannot be expressed as a percentage.
    """

    def __init__(self, broker: str = "zerodha", include_dp: bool = True) -> None:
        if broker not in BROKERS:
            raise ValueError(
                f"Unknown broker {broker!r}. Known: {sorted(BROKERS)}. "
                "Broker fees change without notice; verify before trusting a backtest."
            )
        self.schedule = BROKERS[broker]
        self.include_dp = include_dp

    # -- brokerage -------------------------------------------------------
    def _brokerage(self, segment: Segment, value: float) -> float:
        if segment in (Segment.FUTURES, Segment.OPTIONS):
            return self.schedule.fno_brokerage_per_order
        rate, cap, floor = (
            self.schedule.delivery_brokerage
            if segment is Segment.DELIVERY
            else self.schedule.intraday_brokerage
        )
        if rate == 0.0:
            return 0.0
        fee = min(rate * value, cap)
        return max(fee, floor) if floor > 0 else fee

    # -- single leg ------------------------------------------------------
    def leg(
        self,
        value: float,
        side: Side,
        segment: Segment = Segment.DELIVERY,
    ) -> CostBreakdown:
        """Cost of ONE leg (one order), in rupees.

        ``side`` and ``segment`` are coerced to their enum members first.
        ``Segment`` and ``Side`` subclass ``str``, so ``"delivery" ==
        Segment.DELIVERY`` is True but ``"delivery" is Segment.DELIVERY`` is
        False. Without coercion a plain string silently takes the wrong branch
        on three counts at once -- delivery priced on the intraday schedule,
        sell-side STT charged on a buy leg, and the DP fee dropped. Measured at
        a Rs1,000 delivery sell: Rs1.39 instead of Rs16.38, understating cost
        by 91.5%, which is exactly the direction that makes a dead strategy
        look profitable. Found by adversarial audit; no current call site
        passes strings, but a refactor away from doing so.

        Raises on non-positive, NaN or infinite value rather than returning a
        silent zero or a NaN: a zero-cost leg on a zero-value trade is
        indistinguishable from a free trade and would book phantom P&L, and a
        NaN cost poisons every downstream sum.
        """
        side = Side(side)
        segment = Segment(segment)

        if not (value > 0) or math.isinf(value):
            raise ValueError(f"trade value must be finite and positive, got {value}")

        brok = self._brokerage(segment, value)

        stt_buy, stt_sell, _base = _STT[segment]
        stt_rate = stt_buy if side is Side.BUY else stt_sell
        stt = value * stt_rate

        exch = value * _EXCHANGE[segment]
        sebi = value * _SEBI_FEE
        # Stamp duty is buyer-side only.
        stamp = value * _STAMP[segment] if side is Side.BUY else 0.0
        # GST on (brokerage + exchange + SEBI) ONLY -- never on STT or stamp.
        gst = _GST_RATE * (brok + exch + sebi)

        dp = 0.0
        if self.include_dp and segment is Segment.DELIVERY and side is Side.SELL:
            dp = self.schedule.dp_charge

        return CostBreakdown(
            segment=segment,
            side=side,
            value=value,
            brokerage=brok,
            stt=stt,
            exchange=exch,
            sebi=sebi,
            stamp_duty=stamp,
            gst=gst,
            dp_charge=dp,
        )

    # -- round trip ------------------------------------------------------
    def round_trip(
        self,
        value: float,
        segment: Segment = Segment.DELIVERY,
    ) -> tuple[CostBreakdown, CostBreakdown]:
        """Buy leg then sell leg at the same value (price unchanged)."""
        return (
            self.leg(value, Side.BUY, segment),
            self.leg(value, Side.SELL, segment),
        )

    def round_trip_bps(self, value: float, segment: Segment = Segment.DELIVERY) -> float:
        """Round-trip cost as bps of ONE leg's value (not of total turnover)."""
        buy, sell = self.round_trip(value, segment)
        return (buy.total + sell.total) / value * 10_000.0

    def round_trip_rupees(self, value: float, segment: Segment = Segment.DELIVERY) -> float:
        buy, sell = self.round_trip(value, segment)
        return buy.total + sell.total

    def break_even_move_bps(self, value: float, segment: Segment = Segment.DELIVERY) -> float:
        """Gross price move (bps) needed just to cover round-trip cost."""
        return self.round_trip_bps(value, segment)

    # -- regime awareness ------------------------------------------------
    @staticmethod
    def stt_rate_for(date: str, segment: Segment, side: Side) -> float:
        """STT rate in force on ``date`` (YYYY-MM-DD), accounting for regimes.

        The instance ``leg()`` uses the *current* rate. A backtest spanning a
        regime change should call this instead if it wants date accuracy.

        ``segment`` and ``side`` are coerced to enum members. Without that, a
        string side leaves ``rate`` at the current value and skips the regime
        table entirely -- ``stt_rate_for("2025-06-01", "futures", "sell")``
        returned 0.0005 instead of 0.0002, a 2.5x overstatement.
        """
        segment = Segment(segment)
        side = Side(side)
        stt_buy, stt_sell, _ = _STT[segment]
        rate = stt_buy if side is Side.BUY else stt_sell
        if segment in (Segment.FUTURES, Segment.OPTIONS) and side is Side.SELL:
            # Take the LATEST regime change that is already in force on `date`.
            # Sorting ascending and taking the last applicable entry is correct;
            # taking the first would return the oldest rate for every date.
            applicable = sorted(
                (d, r) for d, seg, r in STT_REGIME_CHANGES
                if seg is segment and d <= date
            )
            if applicable:
                rate = applicable[-1][1]
        return rate


def default_model() -> IndianCostModel:
    """Zerodha delivery model with DP charges included."""
    return IndianCostModel(broker="zerodha", include_dp=True)


def india_delivery_cost_bps(
    value: float,
    broker: str = "zerodha",
    include_dp: bool = True,
) -> float:
    """Convenience: round-trip delivery cost in bps of one leg's value.

    This is the drop-in replacement for the US flat-bps assumption. Note it is
    ticket-size dependent: Rs3,500 -> ~66bps, Rs100,000 -> ~24bps.
    """
    return IndianCostModel(broker=broker, include_dp=include_dp).round_trip_bps(value)
