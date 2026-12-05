import logging
import random
import time
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

# Only these are worth retrying. Retrying a deterministic error (ValueError on a
# bad quantity, KeyError, TypeError, an auth rejection) cannot succeed - it just
# burns the full backoff budget before the fail-closed path runs, delaying the
# cancel-and-halt that actually protects the account.
#
# ConnectionError covers the broker read paths, which now raise it fail-closed
# (see alpaca_broker.get_account_balance / get_positions).
TRANSIENT_EXCEPTIONS: tuple[type[BaseException], ...] = (
    ConnectionError,
    TimeoutError,
    OSError,
)

# Import lazily so the concrete broker/HTTP exception types are only resolved
# when the libraries are actually installed, and never hard-fail this module.
def _transient_types() -> tuple[type[BaseException], ...]:
    """Exception types worth retrying, filtered to real exception classes.

    ``ccxt`` and ``requests`` are optional, and several tests in this repo
    install ``sys.modules['ccxt'] = MagicMock()`` to stub the heavy dependency.
    In that case ``ccxt.NetworkError`` is a MagicMock attribute, not a class, and
    using it in an ``except`` clause raises
    ``TypeError: catching classes that do not inherit from BaseException is not
    allowed`` - which would convert a recoverable broker error into a hard
    failure and skip the fail-closed path entirely.

    So every candidate is checked with ``issubclass(..., BaseException)`` before
    it is admitted, and a non-class is dropped with a warning.
    """
    candidates: list[Any] = list(TRANSIENT_EXCEPTIONS)

    try:
        import requests

        candidates.extend(
            [requests.exceptions.Timeout, requests.exceptions.ConnectionError]
        )
    except ImportError:  # optional dependency, absence is not an error
        pass
    except Exception as exc:  # noqa: BLE001 - a broken stub must not break retries
        logger.warning("Could not resolve requests transient types: %s", exc)

    try:
        import ccxt

        candidates.extend(
            [ccxt.NetworkError, ccxt.ExchangeNotAvailable, ccxt.RequestTimeout]
        )
    except ImportError:  # optional dependency, absence is not an error
        pass
    except Exception as exc:  # noqa: BLE001 - a broken stub must not break retries
        logger.warning("Could not resolve ccxt transient types: %s", exc)

    safe: list[type[BaseException]] = []
    for cand in candidates:
        if isinstance(cand, type) and issubclass(cand, BaseException):
            safe.append(cand)
        else:
            logger.warning(
                "Dropping %r from the retry set: not an exception class "
                "(likely a mocked dependency).",
                cand,
            )
    return tuple(safe)


class ExecutionWrapper:
    """
    Hardened orchestration wrapper for broker execution.
    Implements exponential backoff and Fails-Closed logic.
    """

    def __init__(self, broker: Any, max_retries: int = 3, base_timeout: float = 2.0):
        self.broker = broker
        self.max_retries = max_retries
        self.base_timeout = base_timeout
        self.halted_symbols = set()

    def _execute_with_retry(self, func: Callable, *args, **kwargs) -> Any:
        transient = _transient_types()
        retries = 0
        while True:
            try:
                return func(*args, **kwargs)
            except transient as e:
                retries += 1
                if retries > self.max_retries:
                    logger.error(f"Execution failed after {self.max_retries} retries: {e!s}")
                    raise

                # Exponential backoff with jitter
                sleep_time = (self.base_timeout * (2 ** (retries - 1))) + random.uniform(0, 1)
                logger.warning(f"Transient error ({e!s}). Retrying in {sleep_time:.2f}s...")
                time.sleep(sleep_time)
            except Exception as e:
                # Deterministic failure: retrying cannot help. Surface it
                # immediately so the caller's fail-closed path runs now rather
                # than after a pointless backoff budget.
                logger.error(f"Non-transient error, not retrying: {type(e).__name__}: {e!s}")
                raise

    def get_account_balance(self) -> dict:
        return self._execute_with_retry(self.broker.get_account_balance)

    def get_positions(self) -> list:
        return self._execute_with_retry(self.broker.get_positions)

    def cancel_order(self, symbol: str) -> bool:
        return self._execute_with_retry(self.broker.cancel_order, symbol)

    def place_order(self, symbol: str, qty: float, side: str, order_type: str = "market", stop_loss_price: float | None = None, client_order_id: str | None = None) -> dict:
        if symbol in self.halted_symbols:
            logger.error(f"Fails-Closed constraint: Cannot place order for halted symbol {symbol}.")
            return self._failed(symbol, "symbol_halted", "Symbol is on the fail-closed halt list.")

        try:
            # client_order_id is forwarded so backoff retries stay idempotent
            # at the broker (audit finding F4).
            return self._execute_with_retry(self.broker.place_order, symbol, qty, side, order_type, stop_loss_price, client_order_id)
        except Exception as e:  # noqa: BLE001 - Catching Exception to fail gracefully
            # FAILS CLOSED PROTOCOL
            logger.error(f"Fails-Closed triggered for {symbol}. Canceling open orders and blocking symbol.")
            try:
                self.broker.cancel_order(symbol)
            except Exception as cancel_err:  # noqa: BLE001 - Catching Exception to fail gracefully
                logger.warning(f"Failed to cancel order for {symbol} during halt: {cancel_err}")
            self.halted_symbols.add(symbol)
            return self._failed(symbol, "execution_failed", f"{type(e).__name__}: {e!s}")

    @staticmethod
    def _failed(symbol: str, reason: str, detail: str) -> dict:
        """Explicit failure envelope.

        This previously returned a bare ``{}``, which is indistinguishable from
        a broker reply that simply carried no fields. A caller doing
        ``result.get("order_id")`` would get ``None`` on both a success with an
        unexpected shape and a hard failure, and a caller doing
        ``if not result`` vs ``if "status" in result`` would disagree about
        whether the order was placed. The failure must be stated, not implied.
        """
        return {
            "status": "failed",
            "symbol": symbol,
            "reason": reason,
            "error": detail,
            "order_id": None,
        }
