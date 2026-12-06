"""Tests for the Indian equity cost model.

Every expected rupee figure here was independently recomputed in
``tools/verify_indian_costs.py`` and cross-checked against NSE circulars and
broker pricing pages on 2026-12-06. They are literal expected values, not
re-derivations from the implementation, so a rate regression fails loudly.
"""

from __future__ import annotations

import pytest

from src.backtest.india_costs import (
    BROKERS,
    STT_REGIME_CHANGES,
    IndianCostModel,
    Segment,
    Side,
    default_model,
    india_delivery_cost_bps,
)


class TestStatutoryRates:
    """Rates are the whole point; assert them literally."""

    def test_delivery_stt_applies_to_both_legs(self):
        m = IndianCostModel("zerodha")
        buy = m.leg(100_000, Side.BUY, Segment.DELIVERY)
        sell = m.leg(100_000, Side.SELL, Segment.DELIVERY)
        assert buy.stt == pytest.approx(100.0)   # 0.1% of 100k
        assert sell.stt == pytest.approx(100.0)

    def test_intraday_stt_is_sell_side_only(self):
        m = IndianCostModel("zerodha")
        assert m.leg(100_000, Side.BUY, Segment.INTRADAY).stt == 0.0
        assert m.leg(100_000, Side.SELL, Segment.INTRADAY).stt == pytest.approx(25.0)

    def test_futures_and_options_stt_are_sell_side_only(self):
        m = IndianCostModel("zerodha")
        assert m.leg(100_000, Side.BUY, Segment.FUTURES).stt == 0.0
        assert m.leg(100_000, Side.SELL, Segment.FUTURES).stt == pytest.approx(50.0)
        assert m.leg(100_000, Side.BUY, Segment.OPTIONS).stt == 0.0
        assert m.leg(100_000, Side.SELL, Segment.OPTIONS).stt == pytest.approx(150.0)

    def test_stamp_duty_is_buy_side_only(self):
        m = IndianCostModel("zerodha")
        assert m.leg(100_000, Side.BUY, Segment.DELIVERY).stamp_duty == pytest.approx(15.0)
        assert m.leg(100_000, Side.SELL, Segment.DELIVERY).stamp_duty == 0.0

    def test_gst_excludes_stt_and_stamp_duty(self):
        """The most common error in Indian cost models: GST charged on STT.

        GST base is (brokerage + exchange + SEBI) only.
        """
        m = IndianCostModel("zerodha")
        leg = m.leg(100_000, Side.BUY, Segment.DELIVERY)
        expected_base = leg.brokerage + leg.exchange + leg.sebi
        assert leg.gst == pytest.approx(0.18 * expected_base)
        # Prove STT and stamp are NOT in the base.
        wrong = 0.18 * (expected_base + leg.stt + leg.stamp_duty)
        assert leg.gst != pytest.approx(wrong)
        assert abs(leg.gst - wrong) > 20.0

    def test_sebi_fee_is_ten_per_crore(self):
        m = IndianCostModel("zerodha")
        # 1 crore turnover -> Rs10.
        assert m.leg(10_000_000, Side.BUY, Segment.DELIVERY).sebi == pytest.approx(10.0)


class TestDpCharge:
    """The fixed DP fee is what breaks the flat-bps US model at small tickets."""

    def test_dp_charged_only_on_delivery_sell(self):
        m = IndianCostModel("zerodha")
        assert m.leg(10_000, Side.BUY, Segment.DELIVERY).dp_charge == 0.0
        assert m.leg(10_000, Side.SELL, Segment.DELIVERY).dp_charge == 15.34
        assert m.leg(10_000, Side.SELL, Segment.INTRADAY).dp_charge == 0.0
        assert m.leg(10_000, Side.SELL, Segment.FUTURES).dp_charge == 0.0
        assert m.leg(10_000, Side.SELL, Segment.OPTIONS).dp_charge == 0.0

    def test_dp_can_be_disabled(self):
        m = IndianCostModel("zerodha", include_dp=False)
        assert m.leg(10_000, Side.SELL, Segment.DELIVERY).dp_charge == 0.0

    def test_dp_dominates_small_tickets(self):
        """At Rs2,000 the DP fee is ~77.5% of total round-trip cost.

        This is the concrete reason a flat bps model is unusable for India.
        """
        m = IndianCostModel("zerodha")
        _buy, sell = m.round_trip(2_000)
        total = m.round_trip_rupees(2_000)
        assert sell.dp_charge / total == pytest.approx(0.775, abs=0.005)

    def test_dp_share_falls_as_ticket_grows(self):
        m = IndianCostModel("zerodha")
        shares = []
        for v in (2_000, 10_000, 100_000):
            _b, sell = m.round_trip(v)
            shares.append(sell.dp_charge / m.round_trip_rupees(v))
        assert shares[0] > shares[1] > shares[2]


class TestVerifiedRoundTrips:
    """Literal rupee totals verified independently on 2026-12-06."""

    @pytest.mark.parametrize(
        "value,expected_rupees,expected_bps",
        [
            (2_000, 19.79, 98.9),
            (3_500, 23.13, 66.1),
            (5_000, 26.46, 52.9),
            (10_000, 37.59, 37.6),
            (100_000, 237.82, 23.8),
        ],
    )
    def test_zerodha_delivery_round_trip(self, value, expected_rupees, expected_bps):
        m = IndianCostModel("zerodha")
        assert m.round_trip_rupees(value) == pytest.approx(expected_rupees, abs=0.02)
        assert m.round_trip_bps(value) == pytest.approx(expected_bps, abs=0.15)

    def test_groww_costs_more_at_small_tickets(self):
        z = IndianCostModel("zerodha").round_trip_rupees(3_500)
        g = IndianCostModel("groww").round_trip_rupees(3_500)
        assert g > z
        # Groww min-Rs5 brokerage plus a higher DP fee.
        assert g == pytest.approx(43.19, abs=0.02)

    def test_asymptotic_cost_approaches_statutory_floor(self):
        """Large tickets converge to ~22.25 bps round trip (all statutory).

        NOTE: an earlier hand-computed figure of 24.11 bps used 0.0001 (1 bp)
        for the SEBI turnover fee instead of 10/1e7 (0.01 bp). The per-leg and
        round-trip rupee figures that were verified alongside it used the
        correct value, so only this summary line was wrong. 22.25 is correct.
        """
        m = IndianCostModel("zerodha")
        big = m.round_trip_bps(100_000_000)
        assert big == pytest.approx(22.25, abs=0.05)

    def test_statutory_floor_is_22bps(self):
        """Pure statutory, no brokerage and no DP: 22.25 bps round trip.

        Composition: STT 10+10 bps, stamp 1.5 bps (buy), exchange 0.307x2 bps,
        SEBI 0.01x2 bps, plus 18% GST on (exchange + SEBI) only.
        """
        m = IndianCostModel("zerodha", include_dp=False)
        buy = m.leg(100_000, Side.BUY, Segment.DELIVERY)
        sell = m.leg(100_000, Side.SELL, Segment.DELIVERY)
        # Zerodha has zero delivery brokerage, so this is statutory only.
        assert buy.brokerage == 0.0 and sell.brokerage == 0.0
        total_bps = (buy.total + sell.total) / 100_000 * 10_000
        assert total_bps == pytest.approx(22.25, abs=0.02)

    def test_sebi_fee_uses_ten_per_crore_not_one_bp(self):
        """Guards the 0.0001 vs 10/1e7 trap that produced a wrong 24.11 figure.

        0.0001 looks like "a tenth of a basis point" but is 1.0 bp -- 100x the
        true Rs10-per-crore rate. Asserting the real per-crore amount keeps a
        plausible-looking wrong constant from creeping back in.
        """
        m = IndianCostModel("zerodha")
        leg = m.leg(100_000, Side.BUY, Segment.DELIVERY)
        assert leg.sebi == pytest.approx(0.10)          # Rs10 per crore
        assert leg.sebi != pytest.approx(10.0)          # the 0.0001 error
        assert leg.sebi / 100_000 * 10_000 == pytest.approx(0.01, abs=1e-6)


class TestNiftyFutures:
    """Futures cost is low in bps but the margin is the real barrier."""

    def test_futures_round_trip_matches_verified_991(self):
        m = IndianCostModel("zerodha")
        notional = 65 * 25_698.90  # lot 65, Nifty 25,698.90 -> Rs16.70 lakh
        total = m.round_trip_rupees(notional, Segment.FUTURES)
        assert total == pytest.approx(991.91, abs=0.50)
        assert m.round_trip_bps(notional, Segment.FUTURES) == pytest.approx(5.94, abs=0.05)

    def test_futures_margin_is_far_beyond_a_small_account(self):
        notional = 65 * 25_698.90
        margin_10pct = notional * 0.10
        assert margin_10pct / 3_500 > 40  # ~48x a Rs3,500 bucket


class TestBrokerageSchedules:
    def test_zerodha_and_dhan_have_free_delivery(self):
        for name in ("zerodha", "dhan"):
            assert BROKERS[name].delivery_brokerage == (0.0, 0.0, 0.0)
            m = IndianCostModel(name)
            assert m.leg(50_000, Side.BUY, Segment.DELIVERY).brokerage == 0.0

    def test_groww_applies_rs5_minimum_floor(self):
        m = IndianCostModel("groww")
        # 0.1% of Rs2,000 = Rs2 -> raised to Rs5 floor.
        assert m.leg(2_000, Side.BUY, Segment.DELIVERY).brokerage == pytest.approx(5.0)
        # 0.1% of Rs50,000 = Rs50 -> capped at Rs20.
        assert m.leg(50_000, Side.BUY, Segment.DELIVERY).brokerage == pytest.approx(20.0)

    def test_upstox_charges_flat_rs20_on_delivery(self):
        m = IndianCostModel("upstox")
        assert m.leg(2_000, Side.BUY, Segment.DELIVERY).brokerage == pytest.approx(20.0)
        assert m.leg(500_000, Side.BUY, Segment.DELIVERY).brokerage == pytest.approx(20.0)

    def test_unknown_broker_fails_closed(self):
        with pytest.raises(ValueError, match="Unknown broker"):
            IndianCostModel("not-a-broker")


class TestStrEnumCoercion:
    """Audit F2/F3: str-Enum identity checks silently take the wrong branch.

    ``Segment``/``Side`` subclass ``str``, so ``"delivery" == Segment.DELIVERY``
    is True but ``"delivery" is Segment.DELIVERY`` is False. Before coercion a
    plain string mispriced three things at once: delivery on the intraday
    schedule, sell-side STT on a buy leg, and the DP fee dropped. Measured at a
    Rs1,000 delivery sell: Rs1.39 instead of Rs16.38 -- a 91.5% UNDERSTATEMENT,
    the direction that makes a dead strategy look profitable.
    """

    def test_string_side_matches_enum_side(self):
        m = IndianCostModel("zerodha")
        enum_leg = m.leg(1_000, Side.SELL, Segment.DELIVERY)
        str_leg = m.leg(1_000, "sell", "delivery")
        assert str_leg.total == pytest.approx(enum_leg.total)
        assert str_leg.dp_charge == pytest.approx(15.34)
        assert str_leg.stt == pytest.approx(1.0)

    def test_string_side_does_not_drop_dp_fee(self):
        m = IndianCostModel("zerodha")
        assert m.leg(1_000, "sell", "delivery").dp_charge == pytest.approx(15.34)
        assert m.leg(1_000, "buy", "delivery").dp_charge == 0.0

    def test_string_segment_uses_correct_schedule(self):
        m = IndianCostModel("zerodha")
        assert m.leg(100_000, "buy", "delivery").stt == pytest.approx(100.0)
        assert m.leg(100_000, "buy", "intraday").stt == 0.0
        assert m.leg(100_000, "sell", "intraday").stt == pytest.approx(25.0)

    def test_round_trip_bps_accepts_string_segment(self):
        m = IndianCostModel("zerodha")
        assert m.round_trip_bps(100_000, "delivery") == pytest.approx(
            m.round_trip_bps(100_000, Segment.DELIVERY)
        )

    def test_stt_rate_for_accepts_strings(self):
        """Audit F3: a string side used to skip the regime table entirely."""
        assert IndianCostModel.stt_rate_for(
            "2025-06-01", "futures", "sell"
        ) == pytest.approx(0.0002)
        assert IndianCostModel.stt_rate_for(
            "2020-01-01", "options", "sell"
        ) == pytest.approx(0.000625)


class TestNonFiniteValue:
    """Audit F4: the `value <= 0` guard let NaN and inf through.

    ``leg(nan)`` returned a NaN cost that poisoned every downstream sum:
    IndianPaperBroker.buy with a NaN price reported FillStatus.FILLED,
    cost_rupees=nan, cash=nan, and rejected_fills=0.
    """

    @pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
    def test_non_finite_value_raises(self, bad):
        m = IndianCostModel("zerodha")
        with pytest.raises(ValueError, match="finite and positive"):
            m.leg(bad, Side.BUY)

    def test_zero_and_negative_still_raise(self):
        m = IndianCostModel("zerodha")
        with pytest.raises(ValueError, match="finite and positive"):
            m.leg(0, Side.BUY)
        with pytest.raises(ValueError, match="finite and positive"):
            m.leg(-100, Side.BUY)

    def test_broker_rejects_nan_price(self):
        from src.execution.india_paper_broker import IndianPaperBroker

        b = IndianPaperBroker(initial_cash=100_000)
        with pytest.raises(ValueError):
            b.buy("FAKE", 10, float("nan"), "2026-12-04")


class TestStatutoryBpsExcludesBrokerageGst:
    """Audit F5: statutory_bps reused self.gst, which includes brokerage GST."""

    def test_statutory_bps_excludes_brokerage_gst(self):
        m = IndianCostModel("groww")
        leg = m.leg(2_000, Side.BUY, Segment.INTRADAY)
        # Groww intraday Rs2,000: brokerage is non-zero, so full GST exceeds
        # the statutory-only GST.
        stat_gst = 0.18 * (leg.exchange + leg.sebi)
        expected = (
            leg.stt + leg.exchange + leg.sebi + leg.stamp_duty + stat_gst
        ) / leg.value * 10_000
        assert leg.statutory_bps == pytest.approx(expected)
        assert leg.statutory_bps < leg.total_bps

    def test_statutory_bps_equals_total_for_zero_brokerage(self):
        """Zerodha delivery has zero brokerage, so the two must coincide
        apart from the DP fee."""
        m = IndianCostModel("zerodha")
        leg = m.leg(100_000, Side.BUY, Segment.DELIVERY)
        assert leg.brokerage == 0.0
        assert leg.statutory_bps == pytest.approx(leg.total_bps)


class TestUpstoxFlatFee:
    """Audit F6: (1.0, 20.0, 0.0) returned min(value, 20), not a flat Rs20."""

    @pytest.mark.parametrize("value", [1.0, 5.0, 10.0, 19.99, 20.0, 100.0, 500_000.0])
    def test_flat_rs20_for_any_positive_value(self, value):
        m = IndianCostModel("upstox")
        assert m.leg(value, Side.BUY, Segment.DELIVERY).brokerage == pytest.approx(20.0)


class TestFailClosed:
    def test_zero_value_raises(self):
        """A zero-cost leg on a zero trade would book phantom P&L."""
        m = IndianCostModel("zerodha")
        with pytest.raises(ValueError, match="finite and positive"):
            m.leg(0, Side.BUY)

    def test_negative_value_raises(self):
        m = IndianCostModel("zerodha")
        with pytest.raises(ValueError, match="finite and positive"):
            m.leg(-100, Side.BUY)

    def test_bps_on_zero_value_raises(self):
        from src.backtest.india_costs import CostBreakdown

        b = CostBreakdown(
            Segment.DELIVERY, Side.BUY, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
        )
        with pytest.raises(ValueError):
            _ = b.total_bps


class TestSttRegimes:
    def test_regime_table_covers_both_2024_and_2026_changes(self):
        dates = {d for d, _seg, _r in STT_REGIME_CHANGES}
        assert "2024-10-01" in dates
        assert "2026-04-01" in dates

    def test_historical_futures_stt_is_lower_before_2026(self):
        pre = IndianCostModel.stt_rate_for("2025-06-01", Segment.FUTURES, Side.SELL)
        post = IndianCostModel.stt_rate_for("2026-06-01", Segment.FUTURES, Side.SELL)
        assert pre == pytest.approx(0.0002)
        assert post == pytest.approx(0.0005)

    def test_historical_options_stt_is_lower_before_2026(self):
        pre = IndianCostModel.stt_rate_for("2025-06-01", Segment.OPTIONS, Side.SELL)
        post = IndianCostModel.stt_rate_for("2026-06-01", Segment.OPTIONS, Side.SELL)
        assert pre == pytest.approx(0.0010)
        assert post == pytest.approx(0.0015)

    def test_delivery_stt_unchanged_across_regimes(self):
        for date in ("2020-01-01", "2025-06-01", "2026-06-01"):
            assert IndianCostModel.stt_rate_for(
                date, Segment.DELIVERY, Side.SELL
            ) == pytest.approx(0.001)

    def test_pre_2024_date_uses_the_historical_baseline(self):
        """Regression: a date before ANY regime change must not get today's rate.

        Before the baseline row was added, stt_rate_for("2020-01-01", FUTURES,
        SELL) fell through to the current 0.0005, overstating historical F&O
        costs by 4x.
        """
        assert IndianCostModel.stt_rate_for(
            "2020-01-01", Segment.FUTURES, Side.SELL
        ) == pytest.approx(0.000125)
        assert IndianCostModel.stt_rate_for(
            "2020-01-01", Segment.OPTIONS, Side.SELL
        ) == pytest.approx(0.000625)
        assert IndianCostModel.stt_rate_for(
            "2024-09-30", Segment.FUTURES, Side.SELL
        ) == pytest.approx(0.000125)

    def test_each_regime_boundary_is_exact(self):
        """The rate must change on the boundary date, not a day either side."""
        cases = [
            ("2024-09-30", Segment.FUTURES, 0.000125),
            ("2024-10-01", Segment.FUTURES, 0.0002),
            ("2026-03-31", Segment.FUTURES, 0.0002),
            ("2026-04-01", Segment.FUTURES, 0.0005),
            ("2024-09-30", Segment.OPTIONS, 0.000625),
            ("2024-10-01", Segment.OPTIONS, 0.0010),
            ("2026-03-31", Segment.OPTIONS, 0.0010),
            ("2026-04-01", Segment.OPTIONS, 0.0015),
        ]
        for date, seg, expected in cases:
            got = IndianCostModel.stt_rate_for(date, seg, Side.SELL)
            assert got == pytest.approx(expected), f"{date} {seg.value}: {got} != {expected}"

    def test_buy_side_is_always_zero_for_fno(self):
        for date in ("2020-01-01", "2025-06-01", "2026-06-01"):
            assert IndianCostModel.stt_rate_for(
                date, Segment.FUTURES, Side.BUY) == 0.0
            assert IndianCostModel.stt_rate_for(
                date, Segment.OPTIONS, Side.BUY) == 0.0


class TestConvenienceApi:
    def test_india_delivery_cost_bps_matches_model(self):
        assert india_delivery_cost_bps(3_500) == pytest.approx(66.1, abs=0.15)
        assert india_delivery_cost_bps(100_000) == pytest.approx(23.8, abs=0.15)

    def test_cost_is_ticket_size_dependent(self):
        """The key structural difference from the US flat-bps model."""
        small = india_delivery_cost_bps(2_000)
        large = india_delivery_cost_bps(100_000)
        assert small > large * 3

    def test_break_even_move_equals_round_trip_bps(self):
        m = default_model()
        assert m.break_even_move_bps(5_000) == pytest.approx(m.round_trip_bps(5_000))


class TestComparisonToUsModel:
    """The US model would understate Indian costs at small tickets."""

    def test_us_flat_model_understates_small_ticket_cost(self):
        us_flat_bps_round_trip = 9.5 * 2
        india_bps = india_delivery_cost_bps(3_500)
        assert india_bps > us_flat_bps_round_trip * 3

    def test_indian_cost_converges_near_us_assumption_for_large_tickets(self):
        us_flat_bps_round_trip = 9.5 * 2
        india_bps = india_delivery_cost_bps(10_000_000)
        # Within a factor of 2 for very large tickets, but still above.
        assert india_bps > us_flat_bps_round_trip
        assert india_bps < us_flat_bps_round_trip * 2
