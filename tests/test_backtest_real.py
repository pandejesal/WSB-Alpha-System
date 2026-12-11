import unittest

import numpy as np
import pandas as pd


def _confluence_fixture(post_date, volume=2_000_000):
    """Posts + single-ticker frame whose decision-bar indicators fire long confluence.

    Open rises 100,101,... by business day from 2023-01-02 (index 5 = Mon
    2023-01-09, Open 105), so entry/exit prices identify the exact bars used.
    """
    dates = pd.date_range('2023-01-01', periods=30, freq='B')
    open_ = 100.0 + np.arange(len(dates)).astype(float)
    close = open_ + 1
    stock_dfs = {
        'AAPL': pd.DataFrame({
            'Date': dates,
            'Open': open_,
            'Close': close,
            'High': close + 2,
            'Low': open_,
            'Volume': volume,
            'RSI_14': 50.0,
            'HA_Open': open_,
            'HA_Close': close + 1,
            'EMA_20': open_,
            'MACD_Hist': 0.5,
            'BB_Lower': close - 2,
            'BB_Upper': close + 3,
            'GK_Vol': 0.5,
            'ATR_14': 1.0,
        })
    }
    posts = pd.DataFrame([{'post_date': pd.to_datetime(post_date), 'ticker': 'AAPL', 'sentiment_score': 1}])
    spy_close = pd.Series(100.0, index=dates)
    return posts, stock_dfs, spy_close, dates


class TestRealBacktest(unittest.TestCase):
    def test_run_backtest_returns_dataframe(self):
        from src.backtest.run_historic_backtest import run_backtest
        # run_backtest now requires explicit preloaded inputs (honest anti-lookahead
        # guard): posts, per-ticker OHLCV frames, and the SPY close series.
        posts = pd.DataFrame([{'post_date': pd.to_datetime('2023-01-04'), 'ticker': 'AAPL', 'sentiment_score': 1}])

        dates = pd.date_range('2023-01-01', periods=30, freq='B')  # Business days
        n = len(dates)
        close = 100.0 + np.arange(n).astype(float)  # monotonically rising
        stock_dfs = {
            'AAPL': pd.DataFrame({
                'Date': dates,
                'Open': close,
                'Close': close + 1,
                'High': close + 2,
                'Low': close,
                'Volume': 2_000_000,
                # Decision-bar indicators such that the confluence check fires
                'RSI_14': 50.0,
                'HA_Open': close,
                'HA_Close': close + 1,
                'EMA_20': close,
                'MACD_Hist': 0.5,
                'BB_Lower': close - 2,
                'BB_Upper': close + 3,
                'GK_Vol': 0.5,
                'ATR_14': 1.0,
            })
        }
        spy_close = pd.Series(100.0, index=dates)

        res = run_backtest(posts, stock_dfs, spy_close)
        self.assertIsInstance(res, pd.DataFrame)
        # The honest wrapper requires all three inputs; passing them must not raise.
        self.assertGreater(len(res), 0, "Expected at least one executed trade")
        cols = res.columns.tolist()
        expected = ['post_date', 'ticker', 'sentiment_score', 'entry_price', 'exit_price', 'return', 'holding_days', 'regime', 'spy_return', 'excess_return']
        for c in expected:
            self.assertIn(c, cols)

    def test_run_backtest_t1_execution(self):
        from src.backtest.run_historic_backtest import run_backtest
        posts, stock_dfs, spy_close, _dates = _confluence_fixture('2023-01-06')  # Friday

        res = run_backtest(posts, stock_dfs, spy_close)
        self.assertGreaterEqual(len(res), 1, "confluence fixture must produce a trade")
        row = res.iloc[0]
        # T+1: post Fri 2023-01-06 executes next business day, Mon 2023-01-09.
        self.assertEqual(pd.Timestamp(row["entry_date"]), pd.Timestamp("2023-01-09"))
        # Entry at that bar's Open (105) + ATR slippage: ATR_14=1.0 -> raw 0.05,
        # floored at 0.1% of price (0.105) -> 105.105.
        self.assertAlmostEqual(float(row["entry_price"]), 105.105, places=6)

    def test_slippage_reduces_returns(self):
        from src.backtest.run_historic_backtest import run_backtest
        posts, stock_dfs, spy_close, _dates = _confluence_fixture('2023-01-06')

        res = run_backtest(posts, stock_dfs, spy_close)
        self.assertGreaterEqual(len(res), 1, "confluence fixture must produce a trade")
        row = res.iloc[0]
        # Long pays ABOVE entry-bar open (105 + 0.105 slip) and sells BELOW
        # exit-bar close: exit = entry+5 bars = Mon 2023-01-16, Close 111,
        # exit slip floored at 0.111 -> 110.889.
        self.assertAlmostEqual(float(row["entry_price"]), 105.105, places=6)
        self.assertEqual(pd.Timestamp(row["exit_date"]), pd.Timestamp("2023-01-16"))
        self.assertAlmostEqual(float(row["exit_price"]), 110.889, places=6)

    def test_illiquid_stocks_filtered(self):
        # ADV > $1M filter lives in the VectorBT engine (20d avg dollar
        # volume mask on entries/exits), not in run_historic_backtest.
        # Portfolio accounting (from_signals) is stubbed: under test here is
        # the engine's own MA/ADV-mask/T+1 logic, not vectorbt's numba sim.
        from types import SimpleNamespace
        from unittest.mock import patch

        import src.backtest.engines.vectorbt_engine as vbt_engine_mod
        from src.backtest.engines.vectorbt_engine import _VBT_AVAILABLE, VectorBTEngine

        if not _VBT_AVAILABLE:
            self.skipTest("vectorbt not available in this environment")
        dates = pd.date_range('2023-01-02', periods=45, freq='B')
        close = np.concatenate([np.full(30, 100.0), 100.0 + np.arange(1, 16) * 2.0])

        def _fake_from_signals(close_arg, entries=None, exits=None, **kwargs):
            records = (
                pd.DataFrame({"x": [1]})
                if entries is not None and bool(entries.any())
                else pd.DataFrame()
            )
            return SimpleNamespace(trades=SimpleNamespace(records_readable=records))

        def _run(volume):
            df = pd.DataFrame({
                'Date': dates, 'Open': close, 'High': close,
                'Low': close, 'Close': close, 'Volume': volume,
            })
            with patch.object(
                vbt_engine_mod.vbt.Portfolio, "from_signals",
                staticmethod(_fake_from_signals),
            ):
                return VectorBTEngine().run_sim({}, df)

        illiquid = _run(100)        # ADV ~ $10k, far below $1M threshold
        liquid = _run(1_000_000)    # ADV ~ $100M+
        self.assertEqual(len(illiquid), 0)
        self.assertGreater(len(liquid), 0)

if __name__ == '__main__':
    unittest.main()
