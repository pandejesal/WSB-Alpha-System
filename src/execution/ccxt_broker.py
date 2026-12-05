import logging

from src.execution.base_broker import BaseBroker
from src.utils.config import config, get_secret_str

logger = logging.getLogger(__name__)

class ConfigurationError(Exception):
    pass

class CCXTBroker(BaseBroker):
    """
    Concrete implementation of BaseBroker using CCXT for Crypto execution.
    """

    def __init__(self, exchange_id: str = "binance"):
        self.logger = logging.getLogger(__name__)
        self.is_paper = not config.trading.live_trading_enabled
        self.exchange_id = exchange_id

        self.api_key = config.api_keys.binance_api_key
        self.secret_key = get_secret_str(config.api_keys.binance_secret_key)

        if not self.api_key or not self.secret_key:
            raise ConfigurationError("CCXTBroker requires valid exchange API credentials (e.g., BINANCE_API_KEY).")

        self.exchange = None
        self._initialize_client()

    def _initialize_client(self):
        try:
            import ccxt
            exchange_class = getattr(ccxt, self.exchange_id)
            self.exchange = exchange_class({
                'apiKey': self.api_key,
                'secret': self.secret_key,
                'enableRateLimit': True,
                'options': {
                    'defaultType': 'spot' # or 'future'
                }
            })
            if self.is_paper:
                self.exchange.set_sandbox_mode(True)
        except ImportError:
            raise ImportError("ccxt not installed. CCXTBroker requires ccxt to function.")
        except Exception as e:
            self.logger.error(f"Failed to initialize CCXT client: {e}")
            raise

    def get_account_balance(self) -> dict:
        if not self.exchange:
            raise ConnectionError("CCXT exchange not initialized.")

        balance = self.exchange.fetch_balance()
        # For simplicity, assuming USD/USDT is the base currency.
        # Fail closed: falling back to config.trading.initial_capital when the
        # USDT key is absent fabricated a synthetic balance, so a downstream
        # risk check could not distinguish "no money" from "could not read".
        total_equity = balance.get('total', {}).get('USDT')
        free_cash = balance.get('free', {}).get('USDT')
        if total_equity is None or free_cash is None:
            raise ConnectionError(
                "CCXT balance response is missing the USDT 'total'/'free' keys - "
                "refusing to substitute initial_capital. Raw keys: "
                f"total={list(balance.get('total', {}).keys())[:10]}"
            )

        return {
            'equity': float(total_equity),
            'cash': float(free_cash)
        }

    def get_positions(self) -> list[dict]:
        if not self.exchange:
            raise ConnectionError("CCXT exchange not initialized.")

        # CCXT positions API depends heavily on the exchange (spot vs futures).
        # For spot, it's just checking balances of non-USDT tokens.
        balance = self.exchange.fetch_balance()
        positions = []
        for asset, data in balance['total'].items():
            if asset != 'USDT' and data > 0:
                positions.append({
                    'symbol': f"{asset}/USDT",
                    'qty': float(data),
                    'market_value': 0.0, # Would require fetching ticker
                    'unrealized_pl': 0.0
                })
        return positions

    def place_order(self, symbol: str, qty: float | None, side: str, order_type: str = 'market', stop_loss_price: float | None = None, reduce_only: bool = False, client_order_id: str | None = None) -> dict:
        if not self.exchange:
            raise ConnectionError("CCXT exchange not initialized.")

        import ccxt
        ccxt_side = side.lower()

        params = {}
        if stop_loss_price is not None:
            params['stopPrice'] = stop_loss_price
        if reduce_only:
            params['reduceOnly'] = True
        # Broker-side idempotency key (audit finding F4) where the venue supports it.
        if client_order_id is not None:
            params['clientOrderId'] = client_order_id

        try:
            order = self.exchange.create_order(
                symbol=symbol,
                type=order_type,
                side=ccxt_side,
                amount=qty,
                params=params
            )
            return {"status": "success", "order_id": str(order['id']), "status_details": order['status']}
        except (ccxt.InsufficientFunds, ccxt.InvalidOrder, ccxt.NetworkError, ccxt.ExchangeError) as e:
            logger.error(f"CCXT Order Placement failed for {symbol}: {e}")
            return {"status": "failed", "error_message": str(e)}

    def cancel_order(self, symbol: str) -> bool:
        if not self.exchange:
            return True
        try:
            self.exchange.cancel_all_orders(symbol)
            return True
        except Exception:
            return False

    def get_capabilities(self) -> dict[str, bool]:
        """Capability flags derived from the CCXT exchange's `has` map (freqtrade-style)."""
        has = self.exchange.has if self.exchange is not None else {}
        return {
            'supports_market_orders': bool(has.get('market', True)),
            'supports_stop_limit': bool(has.get('stopLimit', False)),
            'supports_paper': bool(has.get('sandbox', True)),
        }
