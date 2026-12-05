"""Tests for NSEBhavcopyProvider. All network access is mocked.

Fixtures mirror the real files verified against live NSE archives on
2026-12-06, including the actual column headers and a real RELIANCE row.
"""

from __future__ import annotations

import io
import unittest
import zipfile
from unittest import mock

import pandas as pd
import pytest

from src.data.providers.nse_bhavcopy_provider import (
    CLOSE_METHODOLOGY_CHANGE,
    MODERN_CUTOVER,
    NSEBhavcopyError,
    NSEBhavcopyProvider,
    is_modern_schema_date,
    legacy_url,
    modern_url,
)

# Real modern UDiFF header (33 columns), truncated to the ones we use plus
# neighbours so a rename regression is detectable.
MODERN_HEADER = (
    "TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,"
    "XpryDt,FininstrmActlXpryDt,StrkPric,OptnTp,FinInstrmNm,OpnPric,HghPric,"
    "LwPric,ClsPric,LastPric,PrvsClsgPric,UndrlygPric,SttlmPric,OpnIntrst,"
    "ChngInOpnIntrst,TtlTradgVol,TtlTrfVal,TtlNbOfTxsExctd,SsnId,NewBrdLotQty,"
    "Rmks,Rsvd1,Rsvd2,Rsvd3,Rsvd4"
)
# Real RELIANCE row from 2026-12-04 (close 1341.60, prev 1335.70).
MODERN_RELIANCE = (
    "2026-12-04,2026-12-04,CM,NSE,STK,19078,INE002A01018,RELIANCE,EQ,,,,,"
    "RELIANCE INDUSTRIES LTD.,1340.00,1352.30,1332.10,1341.60,1341.60,1335.70,"
    ",1341.60,,,16641669,22300000000.00,412345,F1,1,,,,,"
)
MODERN_TCS = (
    "2026-12-04,2026-12-04,CM,NSE,STK,19079,INE467B01029,TCS,EQ,,,,,"
    "TATA CONSULTANCY SERVICES LTD.,2500.00,2560.00,2490.00,2546.00,2546.00,"
    "2500.00,,2546.00,,,3788761,9600000000.00,180000,F1,1,,,,,"
)
# An SME (SM) row that must be excluded when equity_only=True.
MODERN_SME = (
    "2026-12-04,2026-12-04,CM,NSE,STK,99999,INE000X01011,SMEONLY,SM,,,,,"
    "SME ONLY LTD.,10.00,11.00,9.00,10.50,10.50,10.20,,10.50,,,1000,10500.00,"
    "10,F1,1,,,,,"
)

LEGACY_HEADER = "SYMBOL,SERIES,OPEN,HIGH,LOW,CLOSE,LAST,PREVCLOSE,TOTTRDQTY,TOTTRDVAL,TIMESTAMP,TOTALTRADES,ISIN,"
LEGACY_RELIANCE = (
    "RELIANCE,EQ,2600.00,2660.00,2590.00,2655.70,2655.70,2679.60,"
    "12000000,32000000000.00,25-OCT-2024,350000,INE002A01018,"
)


def _zip_bytes(csv_text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data.csv", csv_text)
    return buf.getvalue()


class _FakeResponse:
    def __init__(self, status_code: int, content: bytes):
        self.status_code = status_code
        self.content = content


class _FakeSession:
    """Serves canned responses by URL substring."""

    def __init__(self, mapping: dict[str, _FakeResponse]):
        self.mapping = mapping
        self.calls: list[str] = []

    def get(self, url, headers=None, timeout=None):
        self.calls.append(url)
        for frag, resp in self.mapping.items():
            if frag in url:
                return resp
        return _FakeResponse(404, b"<html>not found</html>")


class TestUrls:
    def test_modern_url_format(self):
        assert modern_url("2026-12-04") == (
            "https://nsearchives.nseindia.com/content/cm/"
            "BhavCopy_NSE_CM_0_0_0_20261204_F_0000.csv.zip"
        )

    def test_legacy_url_uses_uppercase_month(self):
        u = legacy_url("2024-10-25")
        assert "cm25OCT2024bhav.csv.zip" in u
        assert "/2024/OCT/" in u

    def test_legacy_url_month_is_uppercase_for_all_months(self):
        for m in range(1, 13):
            u = legacy_url(f"2023-{m:02d}-15")
            assert "cm15" in u
            month_part = u.split("/")[6]
            assert month_part == month_part.upper()

    def test_cutover_is_2024_07_04_not_07_08(self):
        """An earlier research note said 2024-07-08 with no overlap.

        Live probing showed modern files for 2024-07-04 and 2024-07-05, so the
        true earliest modern date is 07-04 and there IS an overlap window.
        """
        assert MODERN_CUTOVER == pd.Timestamp("2024-07-04")
        assert is_modern_schema_date("2024-07-04")
        assert not is_modern_schema_date("2024-07-03")

    def test_close_methodology_change_recorded(self):
        assert CLOSE_METHODOLOGY_CHANGE == pd.Timestamp("2026-08-03")


class TestModernParse:
    def _provider(self, rows, equity_only=True):
        csv = MODERN_HEADER + "\n" + "\n".join(rows) + "\n"
        sess = _FakeSession({"BhavCopy_NSE_CM": _FakeResponse(200, _zip_bytes(csv))})
        return NSEBhavcopyProvider(session=sess, equity_only=equity_only), sess

    def test_parses_real_reliance_row(self):
        p, _ = self._provider([MODERN_RELIANCE])
        res = p.fetch_day("2026-12-04")
        assert res.schema == "modern"
        row = res.frame.iloc[0]
        assert row["Ticker"] == "RELIANCE"
        assert row["Close"] == pytest.approx(1341.60)
        assert row["ISIN"] == "INE002A01018"
        assert row["Date"] == pd.Timestamp("2026-12-04")

    def test_column_rename_to_canonical(self):
        p, _ = self._provider([MODERN_RELIANCE])
        cols = set(p.fetch_day("2026-12-04").frame.columns)
        assert {"Ticker", "Date", "Open", "High", "Low", "Close", "Volume"} <= cols

    def test_equity_only_excludes_sme_series(self):
        p, _ = self._provider([MODERN_RELIANCE, MODERN_TCS, MODERN_SME])
        tickers = set(p.fetch_day("2026-12-04").frame["Ticker"])
        assert tickers == {"RELIANCE", "TCS"}
        assert "SMEONLY" not in tickers

    def test_equity_only_false_keeps_sme(self):
        p, _ = self._provider([MODERN_RELIANCE, MODERN_SME], equity_only=False)
        tickers = set(p.fetch_day("2026-12-04").frame["Ticker"])
        assert "SMEONLY" in tickers

    def test_volume_is_numeric(self):
        p, _ = self._provider([MODERN_RELIANCE])
        v = p.fetch_day("2026-12-04").frame.iloc[0]["Volume"]
        assert v == 16641669
        assert pd.notna(v)


class TestLegacyParse:
    def test_parses_legacy_dd_mmm_yyyy_date(self):
        csv = LEGACY_HEADER + "\n" + LEGACY_RELIANCE + "\n"
        sess = _FakeSession({
            "BhavCopy_NSE_CM": _FakeResponse(404, b"x" * 2000),
            "cm25OCT2024bhav": _FakeResponse(200, _zip_bytes(csv)),
        })
        p = NSEBhavcopyProvider(session=sess)
        res = p.fetch_day("2024-10-25")
        assert res.schema == "legacy"
        row = res.frame.iloc[0]
        assert row["Ticker"] == "RELIANCE"
        assert row["Close"] == pytest.approx(2655.70)
        assert row["Date"] == pd.Timestamp("2024-10-25")
        assert row["ISIN"] == "INE002A01018"

    def test_falls_back_to_legacy_when_modern_404s(self):
        csv = LEGACY_HEADER + "\n" + LEGACY_RELIANCE + "\n"
        sess = _FakeSession({
            "BhavCopy_NSE_CM": _FakeResponse(404, b"x" * 2000),
            "cm25OCT2024bhav": _FakeResponse(200, _zip_bytes(csv)),
        })
        p = NSEBhavcopyProvider(session=sess)
        assert p.fetch_day("2024-10-25").schema == "legacy"


class TestFailClosed:
    def test_all_404_raises(self):
        sess = _FakeSession({})
        p = NSEBhavcopyProvider(session=sess)
        with pytest.raises(NSEBhavcopyError, match="no bhavcopy"):
            p.fetch_day("2026-12-05")

    def test_200_with_empty_body_raises(self):
        """Both exchanges return 200 + empty body on holidays."""
        sess = _FakeSession({"BhavCopy_NSE_CM": _FakeResponse(200, b"")})
        p = NSEBhavcopyProvider(session=sess)
        with pytest.raises(NSEBhavcopyError, match="likely a holiday"):
            p.fetch_day("2026-12-05")

    def test_non_zip_body_raises(self):
        sess = _FakeSession({"BhavCopy_NSE_CM": _FakeResponse(200, b"x" * 5000)})
        p = NSEBhavcopyProvider(session=sess)
        with pytest.raises(NSEBhavcopyError, match="not a zip"):
            p.fetch_day("2026-12-04")

    def test_missing_expected_columns_raises(self):
        bad = "Foo,Bar,Baz\n1,2,3\n"
        sess = _FakeSession({"BhavCopy_NSE_CM": _FakeResponse(200, _zip_bytes(bad))})
        p = NSEBhavcopyProvider(session=sess)
        with pytest.raises(NSEBhavcopyError, match="missing expected columns"):
            p.fetch_day("2026-12-04")

    def test_request_exception_wrapped(self):
        class Boom:
            def get(self, url, headers=None, timeout=None):
                import requests
                raise requests.ConnectionError("dead")

        p = NSEBhavcopyProvider(session=Boom())
        with pytest.raises(NSEBhavcopyError, match="request failed"):
            p.fetch_day("2026-12-04")

    def test_nan_close_rows_dropped(self):
        bad = MODERN_RELIANCE.replace(",1341.60,1341.60,", ",,,", 1)
        csv = MODERN_HEADER + "\n" + bad + "\n" + MODERN_TCS + "\n"
        sess = _FakeSession({"BhavCopy_NSE_CM": _FakeResponse(200, _zip_bytes(csv))})
        p = NSEBhavcopyProvider(session=sess)
        frame = p.fetch_day("2026-12-04").frame
        assert frame["Close"].notna().all()
        assert set(frame["Ticker"]) == {"TCS"}


class TestDedupe:
    def test_duplicate_symbol_date_keeps_last(self):
        dup = MODERN_RELIANCE.replace(",1341.60,1341.60,", ",9999.00,9999.00,", 1)
        csv = MODERN_HEADER + "\n" + MODERN_RELIANCE + "\n" + dup + "\n"
        sess = _FakeSession({"BhavCopy_NSE_CM": _FakeResponse(200, _zip_bytes(csv))})
        p = NSEBhavcopyProvider(session=sess)
        frame = p.fetch_day("2026-12-04").frame
        assert len(frame) == 1
        assert frame.iloc[0]["Close"] == pytest.approx(9999.00)


class TestSaturdaySessions:
    """Weekend rows are REAL sessions and must not be filtered out.

    Verified live: 2020-11-14 (Muhurat) has 1,878 rows in the official legacy
    bhavcopy; 2025-02-01 (Union Budget Saturday) trades across Nifty names.
    A weekend filter would silently delete trading days.
    """

    def test_provider_does_not_filter_weekend_dates(self):
        sat = "2020-11-14"
        assert pd.Timestamp(sat).dayofweek == 5
        csv = LEGACY_HEADER + "\n" + LEGACY_RELIANCE.replace(
            "25-OCT-2024", "14-NOV-2020"
        ) + "\n"
        sess = _FakeSession({"cm14NOV2020bhav": _FakeResponse(200, _zip_bytes(csv))})
        p = NSEBhavcopyProvider(session=sess)
        res = p.fetch_day(sat)
        assert len(res.frame) == 1
        assert res.frame.iloc[0]["Date"] == pd.Timestamp(sat)

    def test_budget_saturday_2025_02_01(self):
        assert pd.Timestamp("2025-02-01").dayofweek == 5

    def test_no_weekend_filter_in_source(self):
        """Guard against a future 'tidy-up' adding one."""
        import inspect

        src = inspect.getsource(NSEBhavcopyProvider)
        assert "dayofweek" not in src
        assert "weekday" not in src


class TestFetchOhlcv:
    def test_filters_to_requested_tickers(self):
        csv = MODERN_HEADER + "\n" + MODERN_RELIANCE + "\n" + MODERN_TCS + "\n"
        sess = _FakeSession({"BhavCopy_NSE_CM": _FakeResponse(200, _zip_bytes(csv))})
        p = NSEBhavcopyProvider(session=sess)
        out = p.fetch_ohlcv(["RELIANCE"], "2026-12-04", "2026-12-04")
        assert set(out["Ticker"]) == {"RELIANCE"}

    def test_empty_ticker_list_returns_empty(self):
        p = NSEBhavcopyProvider(session=_FakeSession({}))
        assert p.fetch_ohlcv([], "2026-12-04", "2026-12-04").empty

    def test_all_days_failing_returns_empty_not_error(self):
        p = NSEBhavcopyProvider(session=_FakeSession({}))
        out = p.fetch_ohlcv(["RELIANCE"], "2026-12-05", "2026-12-06")
        assert out.empty

    def test_ticker_match_is_case_insensitive(self):
        csv = MODERN_HEADER + "\n" + MODERN_RELIANCE + "\n"
        sess = _FakeSession({"BhavCopy_NSE_CM": _FakeResponse(200, _zip_bytes(csv))})
        p = NSEBhavcopyProvider(session=sess)
        out = p.fetch_ohlcv(["reliance"], "2026-12-04", "2026-12-04")
        assert set(out["Ticker"]) == {"RELIANCE"}

    def test_sentiment_feed_not_implemented(self):
        p = NSEBhavcopyProvider(session=_FakeSession({}))
        with pytest.raises(NotImplementedError):
            p.fetch_sentiment_feed(10)


class TestNoCacheHere:
    """The provider must not cache; CacheEngine owns that in the chain."""

    def test_no_cache_attribute(self):
        p = NSEBhavcopyProvider(session=_FakeSession({}))
        assert not hasattr(p, "cache")


if __name__ == "__main__":
    unittest.main()
