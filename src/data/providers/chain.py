import logging
import re

import pandas as pd

from src.data.cache_engine import CacheEngine, DataCoverageError
from src.data.providers.alpaca_data_provider import AlpacaDataProvider
from src.data.providers.alpaca_news_provider import AlpacaNewsProvider
from src.data.providers.base import BaseDataProvider
from src.data.providers.binance_public_provider import BinancePublicProvider
from src.data.providers.tiingo_provider import TiingoProvider
from src.data.providers.yfinance_provider import YFinanceProvider

logger = logging.getLogger(__name__)

# Crypto-style pairs quoted in a fiat/stablecoin leg, e.g. BTC-USD, ETH-USDT.
# Slash pairs (BTC/USD) are also treated as crypto by _is_crypto_ticker.
_CRYPTO_PAIR_PATTERN = re.compile(r"^[A-Z0-9]{2,15}-(?:USD|USDT|USDC|BUSD)$")

class DataProviderChain(BaseDataProvider):
    """
    Implements a multi-provider fallback chain for OHLCV data.
    Routing is per asset class:
      - Equities/other: Alpaca -> Tiingo -> YFinance
      - Crypto:         Binance (public) -> YFinance
    Integrates with CacheEngine.

    News/sentiment comes from AlpacaNewsProvider (Benzinga) and is exposed via
    fetch_sentiment_feed / fetch_news, not via the OHLCV fallback chain.
    """
    def __init__(self, cache_engine: CacheEngine = None):
        self.cache = cache_engine or CacheEngine()

        # Initialize providers (lazy load logic where applicable is inside them)
        self.providers: list[BaseDataProvider] = [
            AlpacaDataProvider(),
            TiingoProvider(),
            BinancePublicProvider(),
            YFinanceProvider(cache_engine=self.cache) # YFinance still manages its own cache interactions optionally, but we will handle top-level caching
        ]

        # News is not an OHLCV fallback, so it is held separately rather than
        # added to the bar chain above.
        self.news_provider = AlpacaNewsProvider()

    @staticmethod
    def _is_crypto_ticker(ticker: str) -> bool:
        """Classify a ticker as crypto (BTC/USD, BTC-USD, ETH-USDT, ...) or equity/other."""
        normalized = ticker.strip().upper()
        if "/" in normalized:
            return True
        return bool(_CRYPTO_PAIR_PATTERN.match(normalized))

    def _provider_supports_ticker(self, provider: BaseDataProvider, ticker: str) -> bool:
        """Return True when ``provider`` is allowed to fetch ``ticker``.

        Crypto is routed to Binance first, then YFinance. Alpaca and Tiingo are
        never asked for crypto: Tiingo's daily endpoint is equity-oriented and
        Binance is the canonical free crypto source, so sending crypto pairs to
        them only produces failed requests. Equities never touch Binance
        because a stock symbol must not be sent to a crypto exchange.
        """
        if self._is_crypto_ticker(ticker):
            return isinstance(provider, (BinancePublicProvider, YFinanceProvider))
        return not isinstance(provider, BinancePublicProvider)

    def fetch_ohlcv(self, tickers: list[str], start_date: str, end_date: str, require_complete: bool = False) -> pd.DataFrame:
        """Multi-provider OHLCV fetch with cache-first fallback (audit F11).

        Cache membership is decided by REAL per-ticker coverage (boundaries +
        internal gaps, delisted handling) in CacheEngine.determine_missing_
        ranges — a stale-but-present ticker is no longer mistaken for a
        covered one.

        require_complete=True exposes the data-quality contract: after the
        fetch completes, any requested ticker that still lacks coverage
        raises DataCoverageError instead of silently returning partial data.
        Delisted-likely tickers are NOT exempt here: staleness is not proof
        of delisting, and silently accepting it was exactly how a live ticker
        with a month of provider failures slipped through. Callers that know
        their universe contains delisted symbols can ask the cache engine for
        the exemption explicitly. require_complete=False preserves
        best-effort behavior and logs the freshness of what was served.
        """
        missing_ranges = self.cache.determine_missing_ranges(tickers, start_date, end_date)
        tickers_to_fetch = list(missing_ranges.keys())

        # Freshness transparency: log what the cache claims to serve
        if cached_candidates := [t for t in tickers if t not in tickers_to_fetch]:
            report = self.cache.coverage_report(cached_candidates, start_date, end_date)
            for t, info in report.items():
                logger.info(
                    f"Cache serving {t} [{start_date}..{end_date}]: "
                    f"first={info['first_date']} last={info['last_date']} "
                    f"internal_gaps={len(info['internal_gaps'])} "
                    f"delisted_likely={info['delisted_likely']}"
                )

        all_data = []

        # Load available data from cache first
        cached_tickers = cached_candidates
        if cached_tickers:
            cached_df = self.cache.get_ohlcv(cached_tickers, start_date, end_date)
            rename_map = {c: c.capitalize() for c in cached_df.columns if c.lower() in ['open', 'high', 'low', 'close', 'volume', 'date', 'ticker']}
            cached_df.rename(columns=rename_map, inplace=True)
            all_data.append(cached_df)

        if not tickers_to_fetch:
            if not all_data:
                return pd.DataFrame()
            return pd.concat(all_data, ignore_index=True)

        # Fallback chain for missing data
        remaining_tickers = set(tickers_to_fetch)
        fetched_dfs = []

        for provider in self.providers:
            if not remaining_tickers:
                break

            current_batch = [t for t in remaining_tickers if self._provider_supports_ticker(provider, t)]
            if not current_batch:
                continue

            provider_name = provider.__class__.__name__
            logger.info(f"Attempting fetch with {provider_name} for {len(current_batch)} tickers.")

            try:
                df = provider.fetch_ohlcv(current_batch, start_date, end_date)
                if df is not None and not df.empty:
                    # Determine which tickers were successfully fetched
                    fetched_tickers = set(df['Ticker'].unique())
                    logger.info(f"{provider_name} successfully fetched {len(fetched_tickers)} tickers.")

                    fetched_dfs.append(df)

                    # Store successfully fetched data in cache (YFinance does it internally, but we can safely write through for others)
                    if not isinstance(provider, YFinanceProvider):
                        self.cache.store_ohlcv(df)

                    remaining_tickers -= fetched_tickers
                else:
                    logger.debug(f"{provider_name} returned empty DataFrame.")
            except Exception as e:  # noqa: BLE001 - Catching Exception to fail gracefully
                logger.warning(f"Provider {provider_name} failed: {e}")

        if fetched_dfs:
            combined_fetched = pd.concat(fetched_dfs, ignore_index=True)
            all_data.append(combined_fetched)

        if remaining_tickers:
            logger.warning(f"Failed to fetch data for {len(remaining_tickers)} tickers across all providers: {list(remaining_tickers)[:10]}")

        # F11: refuse to serve unverifiable/incomplete data when asked —
        # even when nothing at all could be loaded (the refusal then carries
        # the problem report instead of an empty, silent hand-back).
        if require_complete:
            # No implicit delisted exemption: a stale cache halt must not be
            # accepted as fresh. Opt in explicitly at a call site that knows
            # its universe contains delisted symbols.
            self.cache.ensure_complete(tickers, start_date, end_date)

        if not all_data:
            return pd.DataFrame()

        final_df = pd.concat(all_data, ignore_index=True)
        return final_df

    def coverage_report(self, tickers: list[str], start_date: str, end_date: str) -> dict:
        """Expose per-ticker cache coverage/freshness for the backtest layer."""
        return self.cache.coverage_report(tickers, start_date, end_date)

    def fetch_sentiment_feed(self, limit: int) -> pd.DataFrame:
        """Most recent news headlines from the Alpaca/Benzinga news provider.

        This previously raised NotImplementedError, so the chain advertised a
        sentiment path it could not serve and every caller had to reach for the
        news provider directly.

        Fail-closed: a missing-credential or fetch error propagates rather than
        returning an empty frame. An empty frame is indistinguishable from a
        genuinely quiet news day and would silently bias any sentiment feature
        toward zero.
        """
        return self.news_provider.fetch_sentiment_feed(limit)

    def fetch_news(
        self,
        symbols=None,
        start=None,
        as_of=None,
        limit: int = 1000,
        include_content: bool = False,
        max_pages: int = 20,
    ) -> pd.DataFrame:
        """Point-in-time news, delegating to AlpacaNewsProvider.

        Pass ``as_of`` equal to the signal date when backtesting; omitting it
        returns everything and reintroduces look-ahead.
        """
        return self.news_provider.fetch_news(
            symbols=symbols,
            start=start,
            as_of=as_of,
            limit=limit,
            include_content=include_content,
            max_pages=max_pages,
        )

_provider_instance = None

def get_provider() -> DataProviderChain:
    """Singleton accessor for the provider chain."""
    global _provider_instance
    if _provider_instance is None:
        _provider_instance = DataProviderChain()
    return _provider_instance
