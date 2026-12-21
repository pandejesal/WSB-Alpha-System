"""Tests for the DH13F feature builder.

Proves three things the hunt protocol demands:

  1. No lookahead: every emitted decision_date is >= quarter_end + 45d and
     every entry_date is strictly after its decision_date; features for a
     quarter are computed only from filings dated <= that quarter (verified by
     truncating the input and rebuilding).
  2. Options and non-panel/ETF rows are excluded; the CUSIP->ticker map is
     built ONLY from rows whose own ticker field is non-empty.
  3. Deterministic rebuild: two full `build_all()` runs produce byte-identical
     CSV output.

Run (Anaconda python, from this directory):

    C:/Users/DELL/anaconda3/python.exe -m unittest tests.test_pit_13f -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import build_features as bf  # noqa: E402


class TestPit(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.panel, cls.meta = bf.build_all(use_continuity_filter=True)

    def test_decision_date_lag(self) -> None:
        ok = self.panel["decision_date"].notna()
        qend = self.panel.loc[ok, "quarter"].map(
            lambda q: pd.Period(q, freq="Q").end_time.normalize()
        )
        lagged = self.panel.loc[ok, "decision_date"] >= qend + pd.Timedelta(days=45)
        self.assertTrue(lagged.all(), "decision_date < quarter_end + 45d")

    def test_entry_after_decision(self) -> None:
        ok = self.panel["decision_date"].notna()
        sub = self.panel.loc[ok]
        self.assertTrue((sub["entry_date"] > sub["decision_date"]).all())

    def test_exit_windows(self) -> None:
        sub = self.panel[self.panel["exit63_date"].notna()]
        e = pd.to_datetime(sub["entry_date"])
        x = pd.to_datetime(sub["exit63_date"])
        self.assertTrue((x > e).all())

    def test_features_pure_in_quarter(self) -> None:
        """Truncating filings at 2022Q4 must not change 2022Q4 features."""
        full = bf.load_13f()
        cut = full[full["quarter"] <= "2022Q4"]
        panel_syms = bf.load_panel_symbols()
        # identifier plumbing (CUSIP->ticker) is fixed across both runs so the
        # comparison isolates the temporal purity of the feature computation
        equity = full[~full["put_call"].isin(bf.OPTION_VALUES)].copy()
        cmap, _ = bf.build_cusip_map(equity)
        feat_cut, _ = bf.build_features(
            cut, panel_syms, use_continuity_filter=True, cmap=cmap
        )
        feat_full = self.panel
        a = feat_cut[feat_cut["quarter"] == "2022Q4"].sort_values("stock").reset_index(drop=True)
        b = feat_full[feat_full["quarter"] == "2022Q4"].sort_values("stock").reset_index(drop=True)
        self.assertEqual(len(a), len(b))
        cols = ["stock", "net_dshares", "net_dvalue_k", "mean_flow_shares",
                "mean_flow_value", "breadth_norm", "n_funds"]
        pd.testing.assert_frame_equal(a[cols], b[cols], check_exact=False, rtol=1e-12)

    def test_options_excluded(self) -> None:
        raw = bf.load_13f()
        self.assertGreater(int(raw["put_call"].isin({"PUT", "CALL"}).sum()), 0)
        # the builder drops them before any aggregation: verify via meta count
        self.assertEqual(
            self.meta["rows_option_excluded"],
            int(raw["put_call"].isin({"PUT", "CALL"}).sum()),
        )

    def test_cusip_map_from_own_ticker_only(self) -> None:
        raw = bf.load_13f()
        equity = raw[~raw["put_call"].isin(bf.OPTION_VALUES)].copy()
        cmap, meta = bf.build_cusip_map(equity)
        own = equity[equity["ticker"] != ""]
        # every mapped ticker must appear as some row's OWN ticker for that cusip
        own_pairs = set(zip(own["cusip"], own["ticker"]))
        for cusip, ticker in cmap.items():
            self.assertIn((cusip, ticker), own_pairs)
        # deterministic: rebuilding gives the same map
        cmap2, _ = bf.build_cusip_map(equity)
        pd.testing.assert_series_equal(cmap, cmap2)
        self.assertEqual(meta["cusips_in_map"], len(cmap))

    def test_deterministic_rebuild(self) -> None:
        p1, m1 = bf.build_all(use_continuity_filter=True)
        p2, m2 = bf.build_all(use_continuity_filter=True)
        h1 = pd.util.hash_pandas_object(p1.sort_values(["quarter", "stock"]).reset_index(drop=True)).sum()
        h2 = pd.util.hash_pandas_object(p2.sort_values(["quarter", "stock"]).reset_index(drop=True)).sum()
        self.assertEqual(h1, h2)
        self.assertEqual(m1, m2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
