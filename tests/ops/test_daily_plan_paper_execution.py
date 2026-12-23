"""Integration: a real daily check-mode plan must be executable by PaperExecutor.

Regression for the contract break where daily.py wrote momentum targets as
``{symbol, notional_pct, side, drift_ok}`` with no ``qty``, and the very next
paper run died on ``ValueError("Missing quantity for order ...")``.

The plan is produced by the real ``run_check_mode`` into a temp dir (only the
market-data download is faked), then fed to the real ``PaperExecutor`` with a
fake broker.
"""

import json
import math
import os

import pandas as pd
import pytest

from src.execution.paper_executor import PaperExecutor
from src.ops.daily import (
    MOMENTUM_UNIVERSE,
    TARGET_QTY_DECIMALS,
    build_target,
    run_check_mode,
)
from src.risk.position_sizing import ACCOUNT_BASE_CAPITAL, MAX_POSITION_SIZE_PCT

STRATEGY_FILES = [
    "flagship_portfolio_v1",
    "us_momentum_top5",
    "spy_sma200",
    "spy_rsi2",
    "btc_vol_target_sma100",
    "dual_momentum",
]

# Five names with clearly superior momentum so the sleeve's top-5 is known.
WINNERS = ["AAPL", "MSFT", "NVDA", "AMZN", "META"]

PLAN_PATH = "docs/data/ops/plan.json"


class FakeBroker:
    """Paper broker double that mirrors fills into positions (recon stays clean)."""

    is_paper = True

    def __init__(self, fill_price=100.0):
        self.orders = []
        self.positions = []
        self.fill_price = fill_price

    def get_positions(self):
        return self.positions

    def get_account_balance(self):
        return {"cash": 10000.0, "equity": 10000.0}

    def place_order(self, symbol, qty, side, order_type="market", stop_loss_price=None, client_order_id=None):
        self.orders.append({"symbol": symbol, "qty": qty, "side": side, "client_order_id": client_order_id})
        step = qty if str(side).lower() == "buy" else -qty
        position = next((p for p in self.positions if p["symbol"] == symbol), None)
        if position is None:
            self.positions.append({"symbol": symbol, "qty": step, "market_value": step * self.fill_price})
        else:
            position["qty"] += step
        return {
            "status": "success",
            "order_id": f"venue_{len(self.orders)}",
            "status_details": "FILLED",
            "fill_price": self.fill_price,
            "avg_price": self.fill_price,
            "fee": 0.0,
        }


def _close_frame(tickers, winners, periods=200):
    """yfinance-shaped MultiIndex Close frame, fresh up to today."""
    end = pd.Timestamp.now().normalize()
    index = pd.date_range(end=end, periods=periods, freq="B")
    frame = pd.DataFrame(
        index=index,
        columns=pd.MultiIndex.from_tuples([("Close", t) for t in tickers]),
        dtype=float,
    )
    for i, ticker in enumerate(tickers):
        if ticker in winners:
            growth = 1.005 + 0.0001 * winners.index(ticker)
        else:
            growth = 1.0002
        base = 100.0 + i
        frame[("Close", ticker)] = [base * (growth ** step) for step in range(periods)]
    return frame


def _prepare_workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    os.makedirs("strategies", exist_ok=True)
    for name in STRATEGY_FILES:
        with open(f"strategies/{name}.yaml", "w") as handle:
            handle.write(f"id: {name}\n")
    # Without an explicit state file the kill switch fails closed and the
    # executor would (correctly) skip every order.
    os.makedirs("config", exist_ok=True)
    with open("config/ops_state.yaml", "w") as handle:
        # Quoted: unquoted `off` is a YAML boolean and the kill switch fails closed.
        handle.write('state: "off"\n')


def _assert_valid_target(target, expected_ref_date):
    assert isinstance(target, dict)
    assert isinstance(target.get("symbol"), str) and target["symbol"]
    assert target.get("side") in {"buy", "sell"}

    qty = target.get("qty")
    assert isinstance(qty, (int, float)) and not isinstance(qty, bool), "qty must be numeric"
    assert qty > 0, "a target must never be written with a non-positive qty"
    # Written at broker precision (floored), so it never implies extra notional.
    assert abs(qty - round(qty, TARGET_QTY_DECIMALS)) < 1e-12

    assert 0 < target["notional_pct"] <= MAX_POSITION_SIZE_PCT

    sizing = target.get("sizing")
    assert isinstance(sizing, dict), "every target must record how qty was derived"
    assert sizing["book"] == ACCOUNT_BASE_CAPITAL
    assert sizing["notional"] == pytest.approx(sizing["book"] * target["notional_pct"])
    assert sizing["ref_px"] > 0
    assert sizing["ref_date"] == expected_ref_date
    assert sizing["source"] == "yfinance-close"

    expected_qty = math.floor((sizing["notional"] / sizing["ref_px"]) * 10 ** TARGET_QTY_DECIMALS) / 10 ** TARGET_QTY_DECIMALS
    assert qty == pytest.approx(expected_qty, abs=1e-12)


def test_daily_plan_is_executable_by_paper_executor(tmp_path, monkeypatch):
    _prepare_workspace(tmp_path, monkeypatch)

    tickers = ["SPY", "QQQ", "AGG", "BTC-USD"] + MOMENTUM_UNIVERSE
    frame = _close_frame(tickers, WINNERS)
    monkeypatch.setattr("src.ops.daily.yf.download", lambda *args, **kwargs: frame)

    run_check_mode()

    with open(PLAN_PATH) as handle:
        plan = json.load(handle)

    assert plan["blocked"] == [], f"fresh data must not be blocked: {plan['blocked']}"
    assert plan["warnings"] == [], f"no target should have been skipped: {plan['warnings']}"

    sleeves = plan["sleeves"]
    assert len(sleeves) == 5
    momentum = next(s for s in sleeves if s["id"] == "us_momentum_top5")
    assert {t["symbol"] for t in momentum["targets"]} == set(WINNERS)

    expected_ref_date = pd.Timestamp.now().normalize().date().isoformat()
    all_targets = []
    for sleeve in sleeves:
        assert isinstance(sleeve["targets"], list)
        for target in sleeve["targets"]:
            _assert_valid_target(target, expected_ref_date)
            all_targets.append(target)
    assert len(all_targets) == 5

    # The real executor on the real plan: this used to raise
    # ValueError("Missing quantity for order ...").
    broker = FakeBroker()
    PaperExecutor(broker=broker).execute_plan()

    assert len(broker.orders) == len(all_targets)
    assert [o["symbol"] for o in broker.orders] == [t["symbol"] for t in all_targets]
    for order, target in zip(broker.orders, all_targets):
        assert order["qty"] == target["qty"]
        assert order["side"] == target["side"]

    with open("docs/data/ops/fills.json") as handle:
        fills = json.load(handle)
    assert len(fills["fills"]) == len(all_targets)


def test_build_target_is_fail_closed_without_a_usable_price():
    index = pd.date_range(end=pd.Timestamp.now().normalize(), periods=3)
    frame = pd.DataFrame(index=index)
    frame["OK"] = [10.0, 15.0, 20.0]
    frame["INF"] = [10.0, 11.0, float("inf")]
    frame["ZERO"] = [5.0, 5.0, 0.0]
    frame["EMPTY"] = [float("nan")] * 3

    assert build_target("MISSING", 0.2, "buy", frame) is None
    assert build_target("INF", 0.2, "buy", frame) is None
    assert build_target("ZERO", 0.2, "buy", frame) is None
    assert build_target("EMPTY", 0.2, "buy", frame) is None

    target = build_target("OK", 0.2, "buy", frame)
    assert target is not None
    assert target["qty"] == pytest.approx(1.0)  # $20 / $20
    assert target["sizing"]["ref_px"] == 20.0
    assert target["sizing"]["ref_date"] == index[-1].date().isoformat()

    # The existing position-size cap is enforced, not decorative.
    capped = build_target("OK", 0.9, "buy", frame)
    assert capped["notional_pct"] == MAX_POSITION_SIZE_PCT
    assert capped["sizing"]["notional"] == pytest.approx(ACCOUNT_BASE_CAPITAL * MAX_POSITION_SIZE_PCT)
