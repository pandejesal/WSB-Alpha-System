"""Tests for the NSE calendar and the Indian paper broker.

No network access. Calendar tests use observed-session sets that mirror the
real Saturday sessions verified against NSE archives on 2026-12-06.
"""

from __future__ import annotations

from datetime import date

import pytest

from src.backtest.india_costs import IndianCostModel
from src.execution.india_paper_broker import (
    CircuitLimitError,
    FillStatus,
    IndianPaperBroker,
    NoPositionError,
)
from src.ops.nse_calendar import (
    KNOWN_SPECIAL_SESSIONS,
    NSE_HOLIDAYS_2026,
    NseCalendar,
    NseCalendarError,
    is_nse_trading_day,
)


# ---------------------------------------------------------------- calendar

class TestCalendarBasics:
    def test_weekday_is_trading_day(self):
        cal = NseCalendar()
        assert cal.is_trading_day(date(2026, 12, 4))   # Friday
        assert cal.is_trading_day(date(2026, 12, 3))   # Thursday

    def test_sunday_is_not_trading_day(self):
        assert not NseCalendar().is_trading_day(date(2026, 12, 6))

    def test_saturday_is_not_trading_day_by_default(self):
        assert not NseCalendar().is_trading_day(date(2026, 12, 5))

    def test_known_holiday_is_not_trading_day(self):
        assert not NseCalendar().is_trading_day(date(2026, 12, 25))  # Christmas
        assert not NseCalendar().is_trading_day(date(2026, 8, 15))   # Independence Day

    def test_holiday_on_weekend_still_not_trading(self):
        assert not NseCalendar().is_trading_day(date(2026, 2, 15))   # Sunday


class TestObservedSessionsWin:
    """An observed bhavcopy overrides every rule. This is the whole point."""

    def test_observed_saturday_is_a_trading_day(self):
        cal = NseCalendar(observed_sessions={date(2020, 11, 14)})
        assert cal.is_trading_day(date(2020, 11, 14))
        assert pd_weekday(date(2020, 11, 14)) == 5

    def test_observed_session_overrides_holiday_list(self):
        """If we have a file, that day traded, whatever the table says."""
        cal = NseCalendar(observed_sessions={date(2026, 12, 25)})
        assert cal.is_trading_day(date(2026, 12, 25))

    def test_muhurat_session_2020(self):
        cal = NseCalendar(observed_sessions={date(2020, 11, 14)})
        assert cal.is_observed(date(2020, 11, 14))
        assert cal.is_trading_day(date(2020, 11, 14))

    def test_budget_saturday_2025(self):
        cal = NseCalendar(observed_sessions={date(2025, 2, 1)})
        assert cal.is_trading_day(date(2025, 2, 1))
        assert pd_weekday(date(2025, 2, 1)) == 5

    def test_known_special_sessions_are_saturdays(self):
        for d in KNOWN_SPECIAL_SESSIONS:
            assert pd_weekday(d) == 5, f"{d} expected to be a Saturday"

    def test_weekend_sessions_reported(self):
        cal = NseCalendar(observed_sessions={
            date(2020, 11, 14), date(2025, 2, 1), date(2026, 12, 4),
        })
        wk = cal.weekend_sessions()
        assert wk == [date(2020, 11, 14), date(2025, 2, 1)]

    def test_from_bhavcopy_dates(self):
        cal = NseCalendar.from_bhavcopy_dates(["2020-11-14", "2025-02-01"])
        assert cal.is_trading_day(date(2020, 11, 14))
        assert cal.is_trading_day(date(2025, 2, 1))


class TestCalendarNavigation:
    def test_next_trading_day_skips_weekend(self):
        cal = NseCalendar()
        assert cal.next_trading_day(date(2026, 12, 4)) == date(2026, 12, 7)

    def test_next_trading_day_skips_holiday(self):
        # 2026-12-25 is a Friday holiday; next is Monday 2026-12-28.
        cal = NseCalendar()
        assert cal.next_trading_day(date(2026, 12, 24)) == date(2026, 12, 28)

    def test_next_trading_day_includes_observed_saturday(self):
        cal = NseCalendar(observed_sessions={date(2025, 2, 1)})
        # 2025-01-31 is Friday; next observed is the Budget Saturday.
        assert cal.next_trading_day(date(2025, 1, 31)) == date(2025, 2, 1)

    def test_prev_trading_day(self):
        cal = NseCalendar()
        assert cal.prev_trading_day(date(2026, 12, 7)) == date(2026, 12, 4)

    def test_nth_trading_day(self):
        cal = NseCalendar()
        assert cal.next_trading_day(date(2026, 12, 4), n=2) == date(2026, 12, 8)

    def test_n_zero_raises(self):
        with pytest.raises(ValueError, match="n must be >= 1"):
            NseCalendar().next_trading_day(date(2026, 12, 4), n=0)

    def test_range_reversed_returns_empty(self):
        assert NseCalendar().trading_days(date(2026, 12, 10), date(2026, 12, 1)) == []

    def test_trading_days_excludes_weekends(self):
        days = NseCalendar().trading_days(date(2026, 12, 1), date(2026, 12, 7))
        assert date(2026, 12, 5) not in days
        assert date(2026, 12, 6) not in days
        assert date(2026, 12, 4) in days

    def test_trading_days_includes_observed_saturday(self):
        cal = NseCalendar(observed_sessions={date(2025, 2, 1)})
        days = cal.trading_days(date(2025, 1, 30), date(2025, 2, 3))
        assert date(2025, 2, 1) in days

    def test_sessions_in_range_only_observed(self):
        cal = NseCalendar(observed_sessions={date(2026, 12, 4), date(2026, 12, 7)})
        got = cal.sessions_in_range(date(2026, 12, 1), date(2026, 12, 5))
        assert got == [date(2026, 12, 4)]

    def test_expected_but_missing(self):
        cal = NseCalendar(observed_sessions={date(2026, 12, 4)})
        missing = cal.expected_but_missing(date(2026, 12, 1), date(2026, 12, 7))
        # 12-01 Tue, 12-02 Wed, 12-03 Thu, 12-07 Mon are expected but absent.
        assert date(2026, 12, 4) not in missing
        assert date(2026, 12, 5) not in missing   # Saturday, not expected
        assert date(2026, 12, 3) in missing

    def test_summary(self):
        cal = NseCalendar(observed_sessions={date(2020, 11, 14), date(2026, 12, 4)})
        s = cal.summary()
        assert s["observed_sessions"] == 2
        assert s["weekend_sessions"] == 1
        assert s["earliest"] == "2020-11-14"
        assert s["latest"] == "2026-12-04"

    def test_module_helper(self):
        assert is_nse_trading_day(date(2026, 12, 4))
        assert not is_nse_trading_day(date(2026, 12, 6))


class TestCalendarVsNyse:
    """The vendored gs-quant calendar refuses anything but NYSE."""

    def test_gs_compat_raises_for_non_nyse(self):
        from src.gs_compat.calendar import is_business_day

        with pytest.raises(ValueError, match="not supported"):
            is_business_day(date(2026, 12, 4), calendar="NSE")

    def test_nse_calendar_handles_india(self):
        assert NseCalendar().is_trading_day(date(2026, 12, 4))


def pd_weekday(d: date) -> int:
    return d.weekday()


# ------------------------------------------------------------- paper broker

class TestBrokerConstruction:
    def test_default_cash(self):
        assert IndianPaperBroker().cash == pytest.approx(10_000.0)

    def test_zero_cash_raises(self):
        with pytest.raises(ValueError, match="must be positive"):
            IndianPaperBroker(initial_cash=0)

    def test_fractional_rejected(self):
        """Indian cash equity has no fractional shares."""
        with pytest.raises(ValueError, match="not available in Indian cash equity"):
            IndianPaperBroker(allow_fractional=True)


class TestBuy:
    def test_whole_share_truncation(self):
        b = IndianPaperBroker(initial_cash=100_000)
        f = b.buy("RELIANCE", 10.9, 1000.0, "2026-12-04")
        assert f.quantity == 10
        assert f.status is FillStatus.FILLED

    def test_fractional_quantity_truncates_down_not_up(self):
        b = IndianPaperBroker(initial_cash=100_000)
        f = b.buy("RELIANCE", 1.99, 1000.0, "2026-12-04")
        assert f.quantity == 1

    def test_sub_one_share_rejected_not_zero_filled(self):
        b = IndianPaperBroker(initial_cash=100_000)
        f = b.buy("RELIANCE", 0.4, 1000.0, "2026-12-04")
        assert f.quantity == 0
        assert f.status is FillStatus.REJECTED_ZERO_QTY
        assert b.cash == pytest.approx(100_000.0)

    def test_buy_deducts_notional_plus_cost(self):
        b = IndianPaperBroker(initial_cash=100_000)
        f = b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        assert b.cash == pytest.approx(100_000 - 10_000 - f.cost_rupees)

    def test_buy_cost_matches_model(self):
        b = IndianPaperBroker(initial_cash=100_000)
        f = b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        expected = IndianCostModel("zerodha").leg(10_000, __import__(
            "src.backtest.india_costs", fromlist=["Side"]).Side.BUY).total
        assert f.cost_rupees == pytest.approx(expected)

    def test_insufficient_funds_rejected(self):
        b = IndianPaperBroker(initial_cash=1_000)
        f = b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        assert f.status is FillStatus.REJECTED_FUNDS
        assert b.cash == pytest.approx(1_000.0)
        assert "RELIANCE" not in b.positions

    def test_negative_price_raises(self):
        b = IndianPaperBroker(initial_cash=100_000)
        with pytest.raises(ValueError, match="must be positive"):
            b.buy("RELIANCE", 10, -5.0, "2026-12-04")

    def test_position_created(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        assert b.positions["RELIANCE"].quantity == 10
        assert b.positions["RELIANCE"].last_price == pytest.approx(1000.0)


class TestSell:
    def test_sell_charges_dp_fee(self):
        """The DP fee on a delivery sell is the dominant small-ticket cost."""
        b = IndianPaperBroker(initial_cash=100_000)
        b.buy("RELIANCE", 3, 1000.0, "2026-12-04")
        f = b.sell("RELIANCE", 3, 1000.0, "2026-12-04")
        # Sell leg on Rs3,000 at Zerodha: STT 3.00 + exch 0.0921 + sebi 0.003
        # + GST ~0.017 + DP 15.34.
        assert f.cost_rupees > 18.0
        assert f.cost_rupees == pytest.approx(18.45, abs=0.05)

    def test_sell_without_position_raises(self):
        b = IndianPaperBroker(initial_cash=100_000)
        with pytest.raises(NoPositionError, match="no position held"):
            b.sell("RELIANCE", 1, 1000.0, "2026-12-04")

    def test_oversell_raises(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.buy("RELIANCE", 5, 1000.0, "2026-12-04")
        with pytest.raises(NoPositionError, match="only 5 held"):
            b.sell("RELIANCE", 10, 1000.0, "2026-12-04")

    def test_full_sell_closes_position(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.buy("RELIANCE", 5, 1000.0, "2026-12-04")
        b.sell("RELIANCE", 5, 1000.0, "2026-12-04")
        assert "RELIANCE" not in b.positions

    def test_partial_sell_keeps_remainder(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        b.sell("RELIANCE", 4, 1000.0, "2026-12-04")
        assert b.positions["RELIANCE"].quantity == 6

    def test_round_trip_costs_more_than_expected_from_flat_bps(self):
        """A Rs3,000 round trip costs 73.4 bps, not the ~19 bps a US model implies.

        Note the ticket size matters and is easy to get wrong: Rs3,000 is
        73.38 bps while Rs3,500 is 66.08 bps, because the flat Rs15.34 DP fee
        is amortised over a slightly larger notional. Asserting the Rs3,500
        figure against a Rs3,000 trade is the mistake this test guards.
        """
        b = IndianPaperBroker(initial_cash=100_000)
        b.buy("RELIANCE", 3, 1000.0, "2026-12-04")   # Rs3,000 notional
        b.sell("RELIANCE", 3, 1000.0, "2026-12-04")
        total = b.total_costs_paid
        bps = total / 3000.0 * 10_000
        assert bps > 60.0
        assert bps == pytest.approx(73.38, abs=0.05)
        # And the US flat-bps assumption (9.5 bps/side) is ~3.9x too low here.
        assert bps / 19.0 == pytest.approx(3.86, abs=0.05)

    def test_sell_leg_dominates_buy_leg(self):
        """The DP fee makes the sell leg ~5x the buy leg at small tickets."""
        m = IndianCostModel("zerodha")
        from src.backtest.india_costs import Segment as _Seg
        from src.backtest.india_costs import Side as _Side

        buy = m.leg(3_000, _Side.BUY, _Seg.DELIVERY)
        sell = m.leg(3_000, _Side.SELL, _Seg.DELIVERY)
        assert sell.total / buy.total == pytest.approx(5.18, abs=0.05)

    def test_flat_price_round_trip_loses_money(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.buy("RELIANCE", 3, 1000.0, "2026-12-04")
        b.sell("RELIANCE", 3, 1000.0, "2026-12-04")
        assert b.equity < 100_000
        assert b.return_pct < 0


class TestCircuitLimits:
    def test_at_upper_circuit_rejected(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.circuit_bands["SMALLCAP"] = (90.0, 110.0)
        with pytest.raises(CircuitLimitError, match="circuit band"):
            b.buy("SMALLCAP", 10, 110.0, "2026-12-04")

    def test_at_lower_circuit_rejected(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.circuit_bands["SMALLCAP"] = (90.0, 110.0)
        with pytest.raises(CircuitLimitError):
            b.buy("SMALLCAP", 10, 90.0, "2026-12-04")

    def test_inside_band_fills(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.circuit_bands["SMALLCAP"] = (90.0, 110.0)
        f = b.buy("SMALLCAP", 10, 100.0, "2026-12-04")
        assert f.status is FillStatus.FILLED

    def test_circuit_can_be_bypassed_explicitly(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.circuit_bands["SMALLCAP"] = (90.0, 110.0)
        f = b.buy("SMALLCAP", 10, 110.0, "2026-12-04", reject_on_circuit=False)
        assert f.status is FillStatus.FILLED

    def test_no_band_means_no_circuit_check(self):
        b = IndianPaperBroker(initial_cash=100_000)
        f = b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        assert f.status is FillStatus.FILLED


class TestAccounting:
    def test_mark_to_market(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        b.mark_to_market({"RELIANCE": 1200.0})
        assert b.positions["RELIANCE"].market_value == pytest.approx(12_000)

    def test_mark_to_market_bad_price_raises(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        with pytest.raises(ValueError, match="must be positive"):
            b.mark_to_market({"RELIANCE": 0.0})

    def test_equity_is_cash_plus_positions(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        assert b.equity == pytest.approx(b.cash + b.market_value)

    def test_summary_keys(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        s = b.summary()
        for k in ("initial_cash", "cash", "market_value", "equity",
                  "return_pct", "total_costs_paid", "open_positions",
                  "fills", "rejected_fills"):
            assert k in s

    def test_trade_log_empty(self):
        assert IndianPaperBroker().trade_log().empty

    def test_trade_log_rows(self):
        b = IndianPaperBroker(initial_cash=100_000)
        b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        log = b.trade_log()
        assert len(log) == 1
        assert log.iloc[0]["symbol"] == "RELIANCE"
        assert log.iloc[0]["side"] == "buy"

    def test_rejected_fills_counted(self):
        b = IndianPaperBroker(initial_cash=1_000)
        b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        assert b.summary()["rejected_fills"] == 1

    def test_net_cash_impact_signs(self):
        b = IndianPaperBroker(initial_cash=100_000)
        buy = b.buy("RELIANCE", 10, 1000.0, "2026-12-04")
        sell = b.sell("RELIANCE", 10, 1000.0, "2026-12-04")
        assert buy.net_cash_impact < 0
        assert sell.net_cash_impact > 0


class TestSmallAccountReality:
    """The Rs10,000 case the whole exercise is about."""

    def test_rs10000_can_buy_whole_shares_of_a_large_cap(self):
        b = IndianPaperBroker(initial_cash=10_000)
        f = b.buy("RELIANCE", 7, 1341.60, "2026-12-04")
        assert f.status is FillStatus.FILLED
        assert f.quantity == 7
        assert b.cash > 0

    def test_rs10000_cannot_afford_one_share_of_a_high_priced_name(self):
        b = IndianPaperBroker(initial_cash=10_000)
        f = b.buy("EXPENSIVE", 1, 25_000.0, "2026-12-04")
        assert f.status is FillStatus.REJECTED_FUNDS

    def test_max_whole_shares_helper(self):
        """How many whole shares Rs10,000 buys at a given price."""
        b = IndianPaperBroker(initial_cash=10_000)
        price = 1341.60
        # Leave room for the buy-leg cost.
        qty = int(10_000 / (price * 1.0015))
        f = b.buy("RELIANCE", qty, price, "2026-12-04")
        assert f.status is FillStatus.FILLED
        assert b.cash >= 0

    def test_full_round_trip_on_rs10000_loses_about_37bps(self):
        b = IndianPaperBroker(initial_cash=10_000)
        price = 100.0
        qty = 99
        b.buy("STOCK", qty, price, "2026-12-04")
        b.sell("STOCK", qty, price, "2026-12-04")
        loss_bps = (1 - b.equity / 10_000) * 10_000
        assert loss_bps > 30
        assert loss_bps < 45
