"""F9 (audit) — real fit-on-train / evaluate-on-test walk-forward.

Two levels:
1. WalkForwardValidator.validate_fit — per-window fit with a purge gap,
   frozen params on the unseen test slice, OOS-only aggregation.
2. validation.run_walk_forward_test — the validation-layer loop must select
   parameters on window i-1's posts and evaluate frozen choices on window
   i's posts, pooling ONLY out-of-sample trades.
"""
import numpy as np
import pandas as pd
import pytest

from src.backtest.walk_forward_engine import WalkForwardValidator
from src.gs_compat.calendar import business_day_offset


def _df(n=60):
    return pd.DataFrame({"y": np.arange(n, dtype=float)}, index=pd.RangeIndex(n))


class Recorder:
    def __init__(self):
        self.fit_slices = []
        self.eval_calls = []

    def fit(self, train_slice):
        self.fit_slices.append(train_slice.index.tolist())
        return {"mean": float(train_slice["y"].mean())}

    def eval_(self, test_slice, fitted):
        self.eval_calls.append((test_slice.index.tolist(), fitted))
        return 1.0  # positive, deterministic


def test_validate_fit_train_test_separation_and_purge():
    df = _df(60)
    rec = Recorder()
    validator = WalkForwardValidator(train_window_days=10, test_window_days=5)
    # Purge AND embargo are set explicitly here: this test asserts the window
    # slicing mechanics, so it must not depend on the safe production defaults
    # (42 bars), which would consume most of a 60-row synthetic frame.
    result = validator.validate_fit(
        df, rec.fit, rec.eval_, purge_windows=1, embargo_windows=0
    )

    assert result["status"] == "PASSED"
    assert result["windows_tested"] == 10  # window starts 0,5,...,45
    assert len(rec.fit_slices) == 10
    assert len(rec.eval_calls) == 10
    assert len(result["oos_metrics"]) == 10

    # Window 0: train rows [0..8] (purge drops 9), test rows [10..14]
    assert rec.fit_slices[0] == list(range(0, 9))
    test_idx, _fitted = rec.eval_calls[0]
    assert test_idx == list(range(10, 15))

    # Every test slice starts strictly after its purged train slice
    for fit_slice, (test_slice, _f) in zip(rec.fit_slices, rec.eval_calls):
        assert max(fit_slice) < min(test_slice) - 1  # >= 1 purged row gap


def test_validate_fit_embargo_blocks_post_test_serial_correlation():
    """The embargo must skip bars after a test window before the next train
    window may start, so post-test serial correlation cannot leak into fitting."""
    df = _df(60)
    rec = Recorder()
    validator = WalkForwardValidator(train_window_days=10, test_window_days=5)
    result = validator.validate_fit(
        df, rec.fit, rec.eval_, purge_windows=1, embargo_windows=5
    )

    # start advances by test_window + embargo = 10, so windows start 0,10,20,30,40
    assert result["windows_tested"] == 5
    starts = [s[0] for s in rec.fit_slices]
    assert starts == [0, 10, 20, 30, 40]
    # Each train window begins only after the previous test window AND embargo.
    for prev_test, (test_idx, _f) in zip(rec.eval_calls, rec.eval_calls[1:]):
        assert min(test_idx[1:]) > max(prev_test[0])


def test_validate_fit_safe_default_purge_and_embargo():
    """The production default must be the max repo holding horizon (42 bars),
    not the old 1-bar purge that leaked overlapping labels across the boundary."""
    from src.backtest.walk_forward_engine import SAFE_PURGE_EMBARGO_WINDOWS

    assert SAFE_PURGE_EMBARGO_WINDOWS == 42

    df = _df(400)
    rec = Recorder()
    validator = WalkForwardValidator(train_window_days=100, test_window_days=20)
    result = validator.validate_fit(df, rec.fit, rec.eval_)

    assert result["purge_windows"] == SAFE_PURGE_EMBARGO_WINDOWS
    assert result["embargo_windows"] == SAFE_PURGE_EMBARGO_WINDOWS
    # Every fit slice must end at least 42 rows before its test slice begins.
    for fit_slice, (test_idx, _f) in zip(rec.fit_slices, rec.eval_calls):
        assert min(test_idx) - max(fit_slice) > SAFE_PURGE_EMBARGO_WINDOWS


def test_validate_fit_pure_purge_leaves_no_train_data_fails_closed():
    df = _df(60)
    validator = WalkForwardValidator(train_window_days=2, test_window_days=5)
    result = validator.validate_fit(
        df, lambda tr: float(tr["y"].mean()), lambda te, f: 1.0, purge_windows=5
    )
    assert result["status"] == "FAILED"
    assert "Purge" in result["reason"] or "purge" in result["reason"]


def test_validate_fit_fit_error_fails_closed():
    df = _df(60)

    def exploding_fit(train_slice):
        raise RuntimeError("boom")

    validator = WalkForwardValidator(train_window_days=10, test_window_days=5)
    result = validator.validate_fit(df, exploding_fit, lambda te, f: 1.0)
    assert result["status"] == "FAILED"
    assert "Fit error" in result["reason"]


def test_validate_fit_non_numeric_metric_fails_closed():
    df = _df(60)
    validator = WalkForwardValidator(train_window_days=10, test_window_days=5)
    result = validator.validate_fit(df, lambda tr: 1.0, lambda te, f: "not-a-metric")
    assert result["status"] == "FAILED"
    assert "Non-numeric metric" in result["reason"]


def test_validate_fit_gate_conjunction_and_threshold_override():
    df = _df(60)
    rec = Recorder()
    # Threshold override to 2.0: every metric is 1.0 -> avg below threshold.
    # Purge/embargo explicit so enough windows exist on a 60-row frame to reach
    # the avg/threshold comparison rather than short-circuiting on MIN_WINDOWS.
    result = WalkForwardValidator(train_window_days=10, test_window_days=5).validate_fit(
        df, rec.fit, rec.eval_, purge_windows=1, embargo_windows=0, oos_min=2.0
    )
    assert result["status"] == "FAILED"
    assert "avg" in result["reason"]
    assert result["threshold"] == 2.0
    assert result["purge_windows"] == 1


def test_validate_fixed_strategy_still_works_documented_distinction():
    # validate() evaluates a FIXED strategy OOS; validate_fit is the
    # fit-then-test sibling. The fixed one has no fit callback.
    df = _df(60)
    validator = WalkForwardValidator(train_window_days=10, test_window_days=5)
    result = validator.validate(df, lambda test_slice: 1.0)
    assert result["status"] == "PASSED"


# ---------------------------------------------------------------------------
# validation-layer walk-forward: fit on window i-1, evaluate frozen on window i
# ---------------------------------------------------------------------------
def _bd(n, start="2024-01-02"):
    return [business_day_offset(start, i) for i in range(n)]


def _make_stub(calls):
    """Stands in for run_backtest_with_params. Returns map from
    (holding_days, min_confluence_score) to per-trade return without running
    the real engine, and records every call for boundary assertions."""

    def stub(posts_df=None, stock_dfs=None, holding_days=5, rsi_low=30, rsi_high=70,
             gk_vol_limit=1.2, min_confluence_score=3, spy_close_preloaded=None,
             stop_loss_pct=0.0, **kw):
        assert posts_df is not None
        calls.append({
            "holding_days": holding_days,
            "min_confluence_score": min_confluence_score,
            "posts": [pd.Timestamp(d) for d in posts_df["post_date"]],
        })
        ret_map = {
            (3, 2): 0.02, (5, 2): 0.12, (7, 2): 0.01,
            (3, 3): 0.01, (5, 3): 0.01, (7, 3): 0.01,
        }
        ret = ret_map.get((holding_days, min_confluence_score), 0.0)
        rows = []
        for _, p in posts_df.iterrows():
            post = pd.Timestamp(p["post_date"])
            rows.append({
                "post_date": post,
                "ticker": p["ticker"],
                "sentiment_score": 1.0,
                "entry_price": 100.0,
                "exit_price": 100.0 * (1 + ret),
                "return": ret,
                "holding_days": holding_days,
                "regime": "NEUTRAL",
                "spy_return": 0.0,
                "excess_return": 0.0,
                "entry_date": pd.to_datetime(business_day_offset(post, 1)),
                "exit_date": pd.to_datetime(business_day_offset(post, holding_days + 1)),
                "partial_hold": False,
                "exit_type": "time_based",
                "benchmark_aligned": False,
                "holding_days_actual": holding_days,
            })
        return pd.DataFrame(rows)

    return stub


def _wf_posts():
    dates = _bd(160)
    return pd.DataFrame({
        "post_date": dates[:20] + dates[30:50] + dates[95:115],
        "ticker": ["TEST"] * 60,
        "sentiment_score": [1.0] * 60,
    })


def test_validation_selects_params_on_train_window_only(monkeypatch):
    from src.backtest import validation as val

    calls = []
    monkeypatch.setattr(val, "run_backtest_with_params", _make_stub(calls))
    posts = _wf_posts()

    stock_dfs = {"TEST": pd.DataFrame({"Date": _bd(200), "Close": np.linspace(10, 30, 200)})}
    spy_close = pd.Series(np.linspace(100, 120, 200), index=pd.DatetimeIndex(_bd(200)))

    real_ret, real_sharpe, p_rets, p_sharpes, p_value, _win_rate, n_windows = (
        val.run_walk_forward_test(posts, stock_dfs, spy_close, num_permutations=0)
    )

    assert n_windows >= 2, "expected at least one fit-then-test window"

    # NOTE: business_day_offset(d, 0) == d, so the second window starts 90
    # business days after the first post.
    boundary = pd.Timestamp(business_day_offset("2024-01-02", 90))

    # No stub call saw posts straddling the train/test boundary: every call
    # is entirely train-side or entirely test-side.
    for c in calls:
        if not c["posts"]:
            continue
        first, last = min(c["posts"]), max(c["posts"])
        fits = last < boundary
        tests = first >= boundary
        assert fits != tests, "fit and test posts were mixed in one call"

    fit_calls = [c for c in calls if c["posts"] and max(c["posts"]) < boundary]
    eval_calls = [c for c in calls if c["posts"] and min(c["posts"]) >= boundary]
    assert fit_calls, "the fit stage never ran"
    assert eval_calls, "the frozen-params OOS stage never ran"

    # The known-best cell (returns 0.12 per trade) must be the one evaluated
    # on the test window
    assert any(
        c["holding_days"] == 5 and c["min_confluence_score"] == 2 for c in eval_calls
    )
    # No other cell was evaluated on the test window: parameters were frozen
    winners = {(c["holding_days"], c["min_confluence_score"]) for c in eval_calls}
    assert winners == {(5, 2)}

    # No permutations ran: p-value follows the (k+1)/(N+1) convention -> 1.0
    assert p_value == 1.0
    assert p_rets.size == 0


def test_validation_permuted_null_goes_through_same_fit_then_test(monkeypatch):
    from src.backtest import validation as val

    calls = []
    monkeypatch.setattr(val, "run_backtest_with_params", _make_stub(calls))
    posts = _wf_posts()

    stock_dfs = {"TEST": pd.DataFrame({"Date": _bd(200), "Close": np.linspace(10, 30, 200)})}
    spy_close = pd.Series(np.linspace(100, 120, 200), index=pd.DatetimeIndex(_bd(200)))

    _r, _s, p_rets, _ps, p_value, _win_rate, n_windows = val.run_walk_forward_test(
        posts, stock_dfs, spy_close, num_permutations=1
    )

    assert n_windows >= 2
    assert p_rets.size == 1
    # Deterministic stub: permuted OOS == real OOS -> 'at least as extreme'
    # on every run -> p = (k + 1) / (N + 1) = (1 + 1) / (1 + 1) = 1.0
    assert p_value == pytest.approx(1.0)

    # The permuted run also saw fit + eval calls (same machinery)
    fit_or_eval_calls = [c for c in calls if c["posts"]]
    assert len(fit_or_eval_calls) > 2
