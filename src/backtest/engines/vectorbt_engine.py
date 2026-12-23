# CH-14 candidate: duplicate backtest engine — candidate for consolidation into src/backtest/engines/canonical.py (no merge in this phase; canonical is engines/canonical.py)
import pandas as pd

try:
    import vectorbt as vbt  # type: ignore

    _VBT_AVAILABLE = True
except (ImportError, ValueError) as _e:
    # ValueError covers plotly scattermapbox template issue with plotly>=6
    vbt = None  # type: ignore
    _VBT_AVAILABLE = False
    _VBT_IMPORT_ERROR = str(_e)

from ..engine_base import BaseBacktestEngine


class VectorBTEngine(BaseBacktestEngine):
    def run_sim(self, strategy_spec: dict, historical_data: pd.DataFrame) -> pd.DataFrame:
        if not _VBT_AVAILABLE or vbt is None:
            raise ImportError(f"vectorbt not available: {_VBT_IMPORT_ERROR if '_VBT_IMPORT_ERROR' in globals() else 'not installed'} — install vectorbt and compatible plotly<6")
        if historical_data.empty:
            return pd.DataFrame()

        df = historical_data.copy()

        # Example: VectorBT needs datetime index
        if 'Date' in df.columns:
            df['Date'] = pd.to_datetime(df['Date'])
            df.set_index('Date', inplace=True)

        close = df['Close']

        # We need to simulate the signal generation.
        # For demonstration of T+1 rule, let's say the signal is randomly generated on day T
        # and executed on T+1.

        # Example basic strategy logic using vectorbt: Fast MA crossing Slow MA
        fast_window = strategy_spec.get('fast_window', 10)
        slow_window = strategy_spec.get('slow_window', 20)

        fast_ma = vbt.MA.run(close, window=fast_window)
        slow_ma = vbt.MA.run(close, window=slow_window)

        # Signal generated on day T
        # NOTE: vbt 1.1.0 MA.ma_crossed_above returns all-False for this
        # index in every input form (verified 2026-12-11); compute the
        # crosses directly on the .ma series instead.
        entries = (fast_ma.ma > slow_ma.ma) & (fast_ma.ma.shift(1) <= slow_ma.ma.shift(1))
        exits = (fast_ma.ma < slow_ma.ma) & (fast_ma.ma.shift(1) >= slow_ma.ma.shift(1))
        entries = entries.fillna(False)
        exits = exits.fillna(False)

# 3b. Add volume-weighted slippage and ADV filter
        if 'Volume' in df.columns:
            avg_volume = df['Volume'].rolling(20).mean()
            avg_dollar_volume = avg_volume * df['Close']
            min_adv_threshold = 1_000_000
            illiquid_mask = avg_dollar_volume < min_adv_threshold
            entries = entries & ~illiquid_mask
            exits = exits & ~illiquid_mask

        # T+1 Execution Rule Implementation in VectorBT:
        entries_t1 = entries.shift(1).fillna(False)
        exits_t1 = exits.shift(1).fillna(False)

        portfolio = vbt.Portfolio.from_signals(
            close,
            entries=entries_t1,
            exits=exits_t1,
            freq='1D',
            init_cash=100.0,
            fees=strategy_spec.get('fees', 0.001),
            slippage=strategy_spec.get('slippage', 0.001)
        )

        trades_df = portfolio.trades.records_readable
        return trades_df
