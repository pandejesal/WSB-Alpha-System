"""Unit tests for tools/build_pead_events.py - synthetic inputs, no network."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_pead_events as bpe


def _event(index: int, eps: float, period_end: pd.Timestamp, cik: int = 1) -> dict:
    return {
        "cik": cik,
        "ticker": "TEST",
        "form": "10-Q",
        "period_end": str(period_end.date()),
        "accepted": (pd.Timestamp("2015-05-01") + pd.Timedelta(days=index)).isoformat(),
        "accession": f"acc-{cik}-{index:04d}",
        "eps": float(eps),
        "kind": "10Q",
        "fy": str(period_end.year),
        "fp": f"Q{period_end.quarter}",
    }


def _events(eps_values: list[float], freq: str = "QE") -> list[dict]:
    dates = pd.date_range("2015-03-31", periods=len(eps_values), freq=freq)
    return [_event(i, v, d) for i, (v, d) in enumerate(zip(eps_values, dates))]


def _filing(adsh: str, cik: int, period: str, accepted: str, form: str, fy: str, fp: str) -> dict:
    return {
        "adsh": adsh, "cik": str(cik), "period": period, "accepted": accepted,
        "form": form, "fy": fy, "fp": fp,
    }


def _eps_row(adsh: str, ddate: str, qtrs: str, value: float) -> dict:
    return {"adsh": adsh, "ddate": ddate, "qtrs": qtrs, "uom": "USD", "value": value}


# --- H2a: exactly one diff slot per event, never the duplicated append -------

def test_nonpositive_prior_in_band_appends_one_diff_slot():
    # Event 4 pairs with event 0: |prev| = 1.0, |eps| = 1.4 -> inside band.
    _, counts = bpe.seasonal_sue(_events([-1.0, -0.9, -0.8, -0.7, -1.4]))
    assert counts["nonpositive_prior"] == 0
    assert counts["diff_slots"] == 1  # the old code appended this diff twice
    assert counts["diff_nan"] == 0


def test_sue_uses_one_slot_per_event():
    eps = [0.50, 0.60, 0.55, 0.70, 0.80, 1.00, 0.90, 1.10, 1.20, 1.40, 1.50]
    rows, counts = bpe.seasonal_sue(_events(eps))
    assert counts["diff_slots"] == len(eps) - 4
    diffs = [eps[i] - eps[i - 4] for i in range(4, len(eps))]
    # Event 10 sees exactly the six prior slots (events 4..9), not a duplicate.
    expected = diffs[6] / float(np.std(diffs[:6], ddof=1))
    assert rows[10]["sue"] == pytest.approx(expected)


# --- H2b: fail-closed guard for non-positive prior EPS ----------------------

@pytest.mark.parametrize("prior,current", [(-1.0, 4.0), (-1.0, -0.2), (0.0, 0.5)])
def test_guard_drops_nonpositive_prior_out_of_band(prior: float, current: float):
    _, counts = bpe.seasonal_sue(_events([prior, -0.9, -0.8, -0.7, current]))
    assert counts["nonpositive_prior"] == 1
    assert counts["diff_slots"] == 1
    assert counts["diff_nan"] == 1  # dropped event never feeds the SUE denominator


def test_positive_prior_discontinuity_still_dropped():
    _, counts = bpe.seasonal_sue(_events([1.0, 0.9, 0.8, 0.7, 10.0]))
    assert counts["discontinuity"] == 1
    assert counts["diff_nan"] == 1


def test_missing_year_ago_quarter_is_counted():
    # Monthly period ends: the 4-back event is not a year-ago quarter.
    _, counts = bpe.seasonal_sue(_events([-1.0, -0.9, -0.8, -0.7, -1.4], freq="ME"))
    assert counts["missing_quarters"] == 1
    assert counts["diff_slots"] == 1
    assert counts["diff_nan"] == 1
    assert counts["nonpositive_prior"] == 0


# --- H2c: Q4 derivation and declared split-adjustment status ----------------

def test_split_adjustment_status_is_declared():
    # The runner reads this constant for eval provenance; it is a prereg-visible
    # deviation marker, so pin it.
    assert bpe.SPLIT_ADJUSTMENT_STATUS == "unadjusted_raw_basis_v1"


def test_q4_is_annual_minus_first_filed_q1_q2_q3():
    cik = 7
    filings = {
        "k-2020": _filing("k-2020", cik, "2020-12-31", "2021-02-15T00:00:00", "10-K", "2020", "FY"),
    }
    eps_rows = [
        _eps_row("k-2020", "2020-12-31", "4", 4.00),
        _eps_row("k-2020", "2020-12-31", "1", 1.10),
    ]
    for adsh, period, accepted, fp, value in (
        ("q1-2020", "2020-03-31", "2020-05-01T00:00:00", "Q1", 0.50),
        ("q2-2020", "2020-06-30", "2020-08-01T00:00:00", "Q2", 0.60),
        ("q3-2020", "2020-09-30", "2020-11-01T00:00:00", "Q3", 0.70),
    ):
        filings[adsh] = _filing(adsh, cik, period, accepted, "10-Q", "2020", fp)
        eps_rows.append(_eps_row(adsh, period, "1", value))
    df = bpe.build_events(filings, eps_rows, {cik: "TEST"})
    q4 = df[df["kind"] == "Q4_from_10K"]
    assert len(q4) == 1
    assert q4.iloc[0]["eps"] == pytest.approx(4.00 - (0.50 + 0.60 + 0.70))


def test_q4_absent_when_a_component_quarter_is_missing():
    cik = 8
    filings = {
        "k-2020": _filing("k-2020", cik, "2020-12-31", "2021-02-15T00:00:00", "10-K", "2020", "FY"),
    }
    eps_rows = [_eps_row("k-2020", "2020-12-31", "4", 4.00)]
    for adsh, period, accepted, fp, value in (
        ("q1-2020", "2020-03-31", "2020-05-01T00:00:00", "Q1", 0.50),
        ("q2-2020", "2020-06-30", "2020-08-01T00:00:00", "Q2", 0.60),
        # Q3 deliberately missing.
    ):
        filings[adsh] = _filing(adsh, cik, period, accepted, "10-Q", "2020", fp)
        eps_rows.append(_eps_row(adsh, period, "1", value))
    df = bpe.build_events(filings, eps_rows, {cik: "TEST"})
    assert (df["kind"] == "Q4_from_10K").sum() == 0
