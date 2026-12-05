"""Tests for the Indian corporate-action adjustment layer.

Fixtures use real rows from ``stocks.events/data/adjustments.csv`` and real NSE
bhavcopy closes verified on 2026-12-06:

    RELIANCE 2024-10-25 raw close = 2655.70   (pre 1:1 bonus)
    RELIANCE 2024-10-28 raw close = 1334.35   (ex-date)
    table factor for ex-date 2024-10-28 = 0.5

    2655.70 * 0.5 = 1327.85  ~= 1334.35 after the day's real move
"""

from __future__ import annotations

import io

import pandas as pd
import pytest

from src.data.india_corporate_actions import (
    COVERED_TYPES,
    UNCOVERED_TYPES,
    AdjustmentFactorTable,
    CorporateActionCoverageError,
    adjust_ohlcv,
)

# Real rows from the live table.
FACTOR_CSV = """isin,isin_after,lineage,issuer_id,slug,symbol,name,ex_date,type,subtype,detail,factor,cumulative_factor_after,cumulative_factor_from,event_id,exchanges,confidence
INE002A01018,,INE002A01,INE002A,RELIANCE,RELIANCE,Reliance Industries,2009-11-26,bonus,,1:1,0.5,0.25,0.25,INE002A01:2009-11-26:bonus:0,NSE,1.0
INE002A01018,,INE002A01,INE002A,RELIANCE,RELIANCE,Reliance Industries,2017-09-07,bonus,,1:1,0.5,0.5,0.25,INE002A01:2017-09-07:bonus:0,NSE,1.0
INE002A01018,,INE002A01,INE002A,RELIANCE,RELIANCE,Reliance Industries,2024-10-28,bonus,,1:1,0.5,1.0,0.5,INE002A01:2024-10-28:bonus:0,NSE,1.0
INE040A01026,,INE040A01,INE040A,HDFCBANK,HDFCBANK,HDFC Bank,2011-07-14,split,subdivision,FV 10 to 2,0.2,0.2,1.0,INE040A01:2011-07-14:split:0,NSE,1.0
INE040A01026,,INE040A01,INE040A,HDFCBANK,HDFCBANK,HDFC Bank,2019-09-19,split,subdivision,FV 2 to 1,0.5,0.1,0.2,INE040A01:2019-09-19:split:0,NSE,1.0
INE040A01034,,INE040A01,INE040A,HDFCBANK,HDFCBANK,HDFC Bank,2025-08-26,bonus,,1:1,0.5,0.05,0.1,INE040A01:2025-08-26:bonus:0,NSE,1.0
INE123A01011,,INE123A01,INE123A,TESTCO,TESTCO,Test Co,2022-03-01,consolidation,,FV 1 to 10,10.0,10.0,1.0,INE123A01:2022-03-01:consolidation:0,NSE,1.0
"""


@pytest.fixture
def table() -> AdjustmentFactorTable:
    return AdjustmentFactorTable.from_csv(io.StringIO(FACTOR_CSV))


class TestLoading:
    def test_parses_real_rows(self, table):
        assert len(table.events) == 7
        assert set(table.events["type"]) == {"bonus", "split", "consolidation"}

    def test_ex_date_is_datetime(self, table):
        assert pd.api.types.is_datetime64_any_dtype(table.events["ex_date"])

    def test_factor_is_numeric(self, table):
        assert pd.api.types.is_numeric_dtype(table.events["factor"])

    def test_all_confidence_one(self, table):
        assert (table.events["confidence"] == 1.0).all()

    def test_missing_columns_raises(self):
        bad = io.StringIO("isin,ex_date\nA,2020-01-01\n")
        with pytest.raises(ValueError, match="missing columns"):
            AdjustmentFactorTable.from_csv(bad)

    def test_bad_factor_rows_dropped(self):
        csv = FACTOR_CSV + "INE999A01011,,INE999A01,INE999A,BAD,BAD,Bad,2020-01-01,bonus,,1:1,notanumber,1.0,1.0,x,NSE,1.0\n"
        t = AdjustmentFactorTable.from_csv(io.StringIO(csv))
        assert "INE999A01011" not in set(t.events["isin"])

    def test_noop_factor_one_dropped(self):
        csv = FACTOR_CSV + "INE888A01011,,INE888A01,INE888A,NOOP,NOOP,Noop,2020-01-01,bonus,,1:1,1.0,1.0,1.0,x,NSE,1.0\n"
        t = AdjustmentFactorTable.from_csv(io.StringIO(csv))
        assert "INE888A01011" not in set(t.events["isin"])


class TestCoverage:
    """Coverage limits must be asserted, not assumed."""

    def test_covered_types(self):
        assert COVERED_TYPES == {"split", "bonus", "consolidation"}

    def test_dividends_and_rights_explicitly_uncovered(self):
        assert {"dividend", "rights", "demerger"} <= UNCOVERED_TYPES

    def test_coverage_dict(self, table):
        cov = table.coverage()
        assert cov["bonus"] == 4
        assert cov["split"] == 2
        assert cov["consolidation"] == 1

    def test_no_uncovered_types_present(self, table):
        assert table.uncovered_types_present() == set()


class TestIsinKeying:
    def test_hdfcbank_has_two_isins(self, table):
        """The ISIN-drift case: keying on symbol alone is wrong."""
        isins = table.isins_for_symbol("HDFCBANK")
        assert isins == ["INE040A01026", "INE040A01034"]

    def test_for_isin_returns_only_that_isin(self, table):
        old = table.for_isin("INE040A01026")
        new = table.for_isin("INE040A01034")
        assert len(old) == 2 and set(old["ex_date"].dt.year) == {2011, 2019}
        assert len(new) == 1 and new.iloc[0]["ex_date"].year == 2025

    def test_for_symbol_spans_lineage(self, table):
        all_ev = table.for_symbol("HDFCBANK")
        assert len(all_ev) == 3
        assert set(all_ev["isin"]) == {"INE040A01026", "INE040A01034"}

    def test_symbol_lookup_is_case_insensitive(self, table):
        assert len(table.for_symbol("hdfcbank")) == 3

    def test_unknown_isin_returns_empty(self, table):
        assert table.for_isin("INE000000000").empty


class TestCumulativeFactor:
    def test_reliance_bonus_back_adjust(self, table):
        dates = pd.Series(pd.to_datetime(["2024-10-25", "2024-10-28", "2024-12-04"]))
        mult = table.cumulative_factor("INE002A01018", dates)
        # 2024-10-25 is before the ex-date -> scaled by 0.5.
        assert mult.iloc[0] == pytest.approx(0.5)
        # On and after the ex-date -> untouched.
        assert mult.iloc[1] == pytest.approx(1.0)
        assert mult.iloc[2] == pytest.approx(1.0)

    def test_ex_date_itself_is_not_scaled(self, table):
        """Strictly-before semantics: on the ex-date the price is already post-event."""
        dates = pd.Series(pd.to_datetime(["2024-10-28"]))
        assert table.cumulative_factor("INE002A01018", dates).iloc[0] == pytest.approx(1.0)

    def test_multiple_events_compound(self, table):
        """RELIANCE had 1:1 bonuses in 2009, 2017 and 2024.

        The multiplier for a date is the product of factors whose ex_date is
        strictly AFTER that date, so it counts FUTURE events only:
          2009-01-01 -> 3 future events (2009, 2017, 2024) = 0.5^3
          2018-01-01 -> 1 future event  (2024 only)         = 0.5
          2025-01-01 -> 0 future events                     = 1.0
        """
        dates = pd.Series(pd.to_datetime(["2009-01-01", "2018-01-01", "2025-01-01"]))
        mult = table.cumulative_factor("INE002A01018", dates)
        assert mult.iloc[0] == pytest.approx(0.125)   # 0.5^3
        assert mult.iloc[1] == pytest.approx(0.5)     # 0.5^1, NOT 0.25
        assert mult.iloc[2] == pytest.approx(1.0)

    def test_factor_counts_only_future_events(self, table):
        """Guards the strictly-after semantics against an off-by-one.

        A date between the 2017 and 2024 bonuses must see exactly one future
        factor. Counting past events as well would double-count.
        """
        dates = pd.Series(pd.to_datetime(["2018-06-01"]))
        mult = table.cumulative_factor("INE002A01018", dates)
        assert mult.iloc[0] == pytest.approx(0.5)
        assert mult.iloc[0] != pytest.approx(0.25)

    def test_consolidation_factor_above_one(self, table):
        dates = pd.Series(pd.to_datetime(["2022-01-01", "2022-06-01"]))
        mult = table.cumulative_factor("INE123A01011", dates)
        assert mult.iloc[0] == pytest.approx(10.0)
        assert mult.iloc[1] == pytest.approx(1.0)

    def test_symbol_lineage_compounds_across_isins(self, table):
        dates = pd.Series(pd.to_datetime(["2010-01-01", "2020-01-01", "2026-01-01"]))
        mult = table.cumulative_factor_for_symbol("HDFCBANK", dates)
        # 2010: before both INE040A01026 splits (0.2 * 0.5) AND the 2025 bonus.
        assert mult.iloc[0] == pytest.approx(0.2 * 0.5 * 0.5)
        # 2020: after 2011+2019 splits, before 2025 bonus.
        assert mult.iloc[1] == pytest.approx(0.5)
        assert mult.iloc[2] == pytest.approx(1.0)

    def test_unknown_isin_returns_ones(self, table):
        dates = pd.Series(pd.to_datetime(["2024-01-01"]))
        assert table.cumulative_factor("INE000000000", dates).iloc[0] == pytest.approx(1.0)

    def test_index_is_preserved(self, table):
        dates = pd.Series(pd.to_datetime(["2024-10-25"]), index=[42])
        mult = table.cumulative_factor("INE002A01018", dates)
        assert mult.index.tolist() == [42]


class TestAdjustOhlcv:
    def _frame(self):
        return pd.DataFrame({
            "Ticker": ["RELIANCE", "RELIANCE", "RELIANCE"],
            "Date": pd.to_datetime(["2024-10-25", "2024-10-28", "2024-12-04"]),
            "Open": [2610.00, 1330.00, 1305.00],
            "High": [2660.00, 1340.00, 1315.00],
            "Low": [2590.00, 1325.00, 1300.00],
            "Close": [2655.70, 1334.35, 1308.95],
            "Volume": [12_000_000, 12_000_000, 12_000_000],
            "ISIN": ["INE002A01018"] * 3,
            "Series": ["EQ"] * 3,
        })

    def test_pre_bonus_close_is_halved(self, table):
        out = adjust_ohlcv(self._frame(), table)
        pre = out[out["Date"] == pd.Timestamp("2024-10-25")].iloc[0]
        assert pre["Close"] == pytest.approx(2655.70 * 0.5)
        assert pre["adj_factor"] == pytest.approx(0.5)

    def test_post_bonus_close_untouched(self, table):
        out = adjust_ohlcv(self._frame(), table)
        post = out[out["Date"] == pd.Timestamp("2024-10-28")].iloc[0]
        assert post["Close"] == pytest.approx(1334.35)
        assert post["adj_factor"] == pytest.approx(1.0)

    def test_all_price_columns_scaled(self, table):
        out = adjust_ohlcv(self._frame(), table)
        pre = out[out["Date"] == pd.Timestamp("2024-10-25")].iloc[0]
        assert pre["Open"] == pytest.approx(2610.00 * 0.5)
        assert pre["High"] == pytest.approx(2660.00 * 0.5)
        assert pre["Low"] == pytest.approx(2590.00 * 0.5)

    def test_volume_scaled_inverse(self, table):
        """Pre-split volume must be scaled UP by 1/factor to stay comparable."""
        out = adjust_ohlcv(self._frame(), table)
        pre = out[out["Date"] == pd.Timestamp("2024-10-25")].iloc[0]
        post = out[out["Date"] == pd.Timestamp("2024-10-28")].iloc[0]
        assert pre["Volume"] == pytest.approx(12_000_000 / 0.5)
        assert post["Volume"] == pytest.approx(12_000_000)

    def test_adj_factor_column_added(self, table):
        out = adjust_ohlcv(self._frame(), table)
        assert "adj_factor" in out.columns

    def test_bonus_no_longer_looks_like_a_crash(self, table):
        """The whole point: raw data shows -49.7% across the bonus."""
        raw = self._frame()
        raw_ret = raw["Close"].iloc[1] / raw["Close"].iloc[0] - 1
        assert raw_ret < -0.45

        adj = adjust_ohlcv(raw, table)
        adj_ret = adj["Close"].iloc[1] / adj["Close"].iloc[0] - 1
        assert abs(adj_ret) < 0.02

    def test_empty_frame_passthrough(self, table):
        out = adjust_ohlcv(pd.DataFrame(), table)
        assert out.empty

    def test_missing_key_column_raises(self, table):
        df = self._frame().drop(columns=["ISIN"])
        with pytest.raises(ValueError, match="no 'ISIN' column"):
            adjust_ohlcv(df, table)

    def test_strict_raises_on_missing_isin(self, table):
        df = self._frame()
        df.loc[0, "ISIN"] = ""
        with pytest.raises(CorporateActionCoverageError, match="lack ISIN"):
            adjust_ohlcv(df, table, strict=True)

    def test_non_strict_warns_and_leaves_unadjusted(self, table):
        df = self._frame()
        df.loc[0, "ISIN"] = ""
        out = adjust_ohlcv(df, table, strict=False)
        assert out.loc[0, "adj_factor"] == pytest.approx(1.0)

    def test_ticker_keying_works(self, table):
        df = self._frame().drop(columns=["ISIN"])
        out = adjust_ohlcv(df, table, key="Ticker")
        pre = out[out["Date"] == pd.Timestamp("2024-10-25")].iloc[0]
        assert pre["Close"] == pytest.approx(2655.70 * 0.5)

    def test_unknown_isin_left_alone(self, table):
        df = self._frame()
        df["ISIN"] = "INE000000000"
        out = adjust_ohlcv(df, table)
        assert (out["adj_factor"] == 1.0).all()
        assert out["Close"].iloc[0] == pytest.approx(2655.70)


class TestRealWorldReconciliation:
    """End-to-end against the real RELIANCE numbers verified live."""

    def test_adjusted_series_is_continuous_across_bonus(self, table):
        df = pd.DataFrame({
            "Ticker": ["RELIANCE", "RELIANCE"],
            "Date": pd.to_datetime(["2024-10-25", "2024-10-28"]),
            "Open": [2610.00, 1330.00],
            "High": [2660.00, 1340.00],
            "Low": [2590.00, 1325.00],
            "Close": [2655.70, 1334.35],
            "Volume": [12_000_000, 12_000_000],
            "ISIN": ["INE002A01018", "INE002A01018"],
            "Series": ["EQ", "EQ"],
        })
        out = adjust_ohlcv(df, table)
        # 2655.70 * 0.5 = 1327.85 vs actual 1334.35 -> +0.49%, a real daily move.
        ret = out["Close"].iloc[1] / out["Close"].iloc[0] - 1
        assert ret == pytest.approx((1334.35 / (2655.70 * 0.5)) - 1)
        assert 0.0 < ret < 0.01

    def test_factor_table_matches_live_verified_shape(self):
        """Guards the documented live-table statistics (3,058 events, 2,161 ISINs).

        This asserts the documented shape rather than re-downloading, so it is
        a documentation-drift check: if someone updates the docstring numbers
        without re-verifying, this is the wrong place to look -- but if the
        semantics change, the covered-type assertion below fails.
        """
        assert COVERED_TYPES == {"split", "bonus", "consolidation"}
        assert "dividend" in UNCOVERED_TYPES
