"""F10 (audit) — permutation null semantics + corrected empirical p-value.

The default null must actually destroy serial correlation (independent
permutation of intra-bar geometry and of inter-bar gaps), the p-value must
be (k+1)/(N+1) so a finite sample never reports exactly zero, and the seed
must make runs reproducible.
"""
import numpy as np
import pandas as pd
import pytest

from src.backtest.permutation_tester import PermutationValidator


def _trending_df(n=120, seed=7):
    """AR(1) log-return series (strong serial correlation) -> OHLC prices."""
    rng = np.random.default_rng(seed)
    phi = 0.7
    eps = rng.normal(0.0002, 0.01, n)
    log_rets = np.zeros(n)
    for t in range(1, n):
        log_rets[t] = phi * log_rets[t - 1] + eps[t]
    close = 100 * np.exp(np.cumsum(log_rets))
    open_ = np.roll(close, 1)
    open_[0] = close[0]
    return pd.DataFrame({
        "Open": open_,
        "High": np.maximum(open_, close) * 1.002,
        "Low": np.minimum(open_, close) * 0.998,
        "Close": close,
    })


def _lag1_autocorr(x: np.ndarray) -> float:
    x = np.asarray(x, dtype=float)
    x = x - x.mean()
    denom = np.sum(x * x)
    if denom <= 0:
        return 0.0
    return float(np.sum(x[:-1] * x[1:]) / denom)


def test_default_null_mode_destroys_serial_correlation():
    df = _trending_df()
    raw_close_rets = np.diff(np.log(df["Close"].values))
    raw_rho = abs(_lag1_autocorr(raw_close_rets))
    assert raw_rho > 0.5, f"fixture must be strongly autocorrelated, got {raw_rho:.3f}"

    validator = PermutationValidator(num_permutations=30, seed=42, null_mode="shuffle")
    assert validator.null_mode == "shuffle"

    paths = validator._generate_synthetic_paths(df, 30)
    syn_rhos = []
    for p in range(paths.shape[0]):
        syn_close_rets = np.diff(np.log(paths[p, :, 3]))
        syn_rhos.append(abs(_lag1_autocorr(syn_close_rets)))
    mean_syn_rho = float(np.mean(syn_rhos))

    # Shuffled null destroys the AR(1) memory: synthetic lag-1 autocorr
    # must be far below the raw series.
    assert mean_syn_rho < 0.25, f"shuffle null kept serial structure: {mean_syn_rho:.3f}"
    assert mean_syn_rho < raw_rho


def test_circular_null_mode_still_available_as_ablation():
    df = _trending_df(n=20)
    validator = PermutationValidator(num_permutations=2, null_mode="circular", seed=42)
    paths = validator._generate_synthetic_paths(df, 2)
    assert paths.shape == (2, 20, 4)
    assert np.all(np.isfinite(paths))
    assert np.all(paths > 0)


def test_corrected_p_value_formula_never_zero():
    """When NO permutation is at least as extreme as the real run, the
    corrected formula gives p = 1/(N+1) — never 0."""
    df = _trending_df(n=40)

    def controlled_strategy(data: pd.DataFrame) -> float:
        if data is df or data.equals(df):
            return 1.5  # strong real "edge"
        return 0.5      # every synthetic path is far below the real result

    validator = PermutationValidator(num_permutations=7, seed=42, p_value_threshold=0.3)
    result = validator.validate(controlled_strategy, df)
    assert result["p_value"] == pytest.approx(1 / (7 + 1))
    assert result["status"] == "PASSED"


def test_p_value_upper_bound_is_one():
    """A strategy never better than the null: every permutation 'at least as
    extreme' -> p = (N+1)/(N+1) = 1."""
    df = _trending_df(n=40)

    def constant_strategy(data: pd.DataFrame) -> float:
        return 1.5  # identical for real and all permutations

    validator = PermutationValidator(num_permutations=5, seed=1)
    result = validator.validate(constant_strategy, df)
    assert result["p_value"] == pytest.approx(1.0)
    assert result["status"] == "FAILED"


def test_failing_edge_on_original_data_short_circuits():
    df = _trending_df(n=30)

    def below_zero_edge(data: pd.DataFrame) -> float:
        return 0.8

    validator = PermutationValidator(num_permutations=5, seed=3)
    result = validator.validate(below_zero_edge, df)
    assert result["status"] == "FAILED"
    assert result["p_value"] == 1.0


def test_synthetic_data_known_outcome_seeded_reproducible():
    """Deterministic known outcomes for the corrected p-value machinery:
    the p equals (k+1)/(N+1) for the independently recomputed k, p is
    never exactly zero, and identical seeds reproduce identical runs."""
    df = _trending_df(n=90)

    def momentum_pf(data: pd.DataFrame) -> float:
        rets = data["Close"].pct_change().dropna()
        if len(rets) < 2:
            return float("nan")
        pos = np.sign(rets.values[:-1])
        trade_rets = rets.values[1:] * pos  # persistence: repeat the last sign
        gains = trade_rets[trade_rets > 0].sum()
        losses = abs(trade_rets[trade_rets < 0].sum())
        if gains + losses == 0:
            return float("nan")
        return float(gains / losses) if losses > 0 else 3.0

    validator = PermutationValidator(num_permutations=20, seed=99)
    result = validator.validate(momentum_pf, df)

    # Recompute k independently from the same deterministic synthetic paths
    paths = validator._generate_synthetic_paths(df, 20)
    real_pf = momentum_pf(df)
    k = sum(
        1
        for i in range(paths.shape[0])
        if momentum_pf(
            pd.DataFrame({
                "Open": paths[i, :, 0], "High": paths[i, :, 1],
                "Low": paths[i, :, 2], "Close": paths[i, :, 3],
            })
        ) >= real_pf
    )
    assert result["p_value"] == pytest.approx((k + 1) / (20 + 1))
    assert result["p_value"] > 0  # a finite sample never reports exactly zero

    # Same seed -> byte-identical rerun
    v2 = PermutationValidator(num_permutations=20, seed=99).validate(momentum_pf, df)
    assert v2["p_value"] == result["p_value"]
    assert v2["mean_permuted_pf"] == pytest.approx(result["mean_permuted_pf"])
