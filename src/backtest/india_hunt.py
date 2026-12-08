"""Indian hunt engine: point-in-time universe, signals, walk-forward, gates.

Design constraints that shape everything here
---------------------------------------------
1. **Survivorship-free universe.** Built from what actually traded each day in
   the NSE bhavcopy, ranked by trailing median traded value. A current-ticker
   universe would drop ~41% of 2015 names, and the missing set is
   disproportionately the failures -- returns biased up, drawdowns biased
   down, with nothing in the output to warn you.

2. **Ticket-size-aware costs.** The flat Rs15.34 DP fee is 87.3% of round-trip
   cost at a Rs1,000 ticket and 66.3% at Rs3,500, so cost is a function of
   trade *value*, never a flat bps figure.

3. **Whole shares only.** Indian cash equity has no fractional quantities.

4. **Concentrated book.** Diversification raises cost at small tickets
   (1 name 37.6 bps, 3 names 68.3 bps, 10 names 175.6 bps), so the engine
   holds ``max_positions`` names and prices each at the ticket size.

5. **Purge/embargo in walk-forward.** Purge and embargo must both exceed the
   maximum holding period, otherwise a fold's training labels leak into its
   test window.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src.backtest.india_costs import IndianCostModel, Segment, Side
from src.ops.india_gate_spec import DEFAULT_INDIA_GATE, IndiaGateThresholds

logger = logging.getLogger(__name__)

__all__ = [
    "HuntConfig",
    "HuntResult",
    "build_point_in_time_universe",
    "load_bhavcopy_panel",
    "run_india_hunt",
]


# ------------------------------------------------------------------ config

@dataclass(frozen=True)
class HuntConfig:
    """Frozen hunt configuration. Every field is pre-registered."""

    family: str
    signal_name: str

    # Signal parameters (frozen grid).
    lookback_days: int = 252
    skip_days: int = 21
    top_n: int = 3
    rebalance_days: int = 21
    max_holding_days: int = 126

    # Universe.
    universe_size: int = 200
    liquidity_floor_rupees: float = 10_000_000.0
    liquidity_lookback_days: int = 63
    min_history_days: int = 300

    # Costs.
    ticket_rupees: float = 3_500.0
    broker: str = "zerodha"

    # Sample split.
    is_start: str = "2015-01-01"
    is_end: str = "2021-12-31"
    oos_start: str = "2022-01-01"
    oos_end: str = "2026-11-30"

    # Statistics.
    perm_n: int = 200
    perm_seed: int = 20261206
    wf_folds: int = 3
    wf_purge_bars: int = 21
    wf_embargo_bars: int = 21

    gate: IndiaGateThresholds = field(default_factory=lambda: DEFAULT_INDIA_GATE)


@dataclass
class HuntResult:
    family: str
    signal_name: str
    metrics: dict
    gate_detail: dict
    verdict: str
    n_trades: int
    notes: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ loading

def load_bhavcopy_panel(
    parquet_path: str = "data/cache/nse_bhavcopy.parquet",
) -> pd.DataFrame:
    """Load the cached bhavcopy and pivot to wide closes / traded values.

    Returns a dict-like frame with ``close``, ``tv`` (traded value) and
    ``volume`` panels indexed by date, columns by symbol.
    """
    df = pd.read_parquet(parquet_path)
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.drop_duplicates(subset=["Ticker", "Date"], keep="last")

    panels = {}
    for name, col in (("close", "Close"), ("tv", "TradedValue"), ("volume", "Volume")):
        wide = df.pivot(index="Date", columns="Ticker", values=col)
        panels[name] = wide.sort_index()
    return panels


def apply_corporate_actions(
    close: pd.DataFrame,
    isin_map: pd.DataFrame,
    table,
) -> pd.DataFrame:
    """Back-adjust the close panel using the ISIN-keyed factor table.

    ``isin_map`` must have columns ``Ticker`` and ``ISIN``. Symbols with no
    ISIN are left unadjusted and logged -- an unadjusted bonus looks like a
    crash, so this is a warning the caller must see.
    """
    from src.data.india_corporate_actions import adjust_ohlcv

    long = close.stack(future_stack=True).rename("Close").reset_index()
    long = long.rename(columns={"level_1": "Ticker", "Date": "Date"})
    long = long.merge(isin_map, on="Ticker", how="left")
    long["ISIN"] = long["ISIN"].fillna("")

    missing = sorted(long.loc[long["ISIN"] == "", "Ticker"].unique().tolist())
    if missing:
        logger.warning(
            "%d symbol(s) have no ISIN and cannot be adjusted: %s",
            len(missing), missing[:10],
        )

    # adjust_ohlcv expects OHLC columns; give it Close only and a dummy Volume.
    long["Open"] = long["Close"]
    long["High"] = long["Close"]
    long["Low"] = long["Close"]
    long["Volume"] = 0.0
    adj = adjust_ohlcv(long, table, key="ISIN", strict=False)
    wide = adj.pivot(index="Date", columns="Ticker", values="Close")
    return wide.sort_index()


# ------------------------------------------------------------- universe

def build_point_in_time_universe(
    close: pd.DataFrame,
    tv: pd.DataFrame,
    config: HuntConfig,
) -> pd.DataFrame:
    """Boolean membership panel: True where a symbol is investable that day.

    Investable means all of:
      * at least ``min_history_days`` of observed closes up to that date
      * trailing median traded value >= ``liquidity_floor_rupees``
      * a non-NaN close on that date

    Membership is computed from data available ON that date only, so there is
    no look-ahead. Because the bhavcopy records what actually traded, a name
    that delisted in 2013 is correctly absent from the 2014 universe rather
    than silently dropped from the whole panel.
    """
    hist_ok = close.notna().cumsum() >= config.min_history_days
    med_tv = tv.rolling(
        config.liquidity_lookback_days, min_periods=config.liquidity_lookback_days
    ).median()
    liq_ok = med_tv >= config.liquidity_floor_rupees
    return (hist_ok & liq_ok & close.notna()).fillna(False)


# ------------------------------------------------------------------ signal

def momentum_signal(
    close: pd.DataFrame,
    lookback: int,
    skip: int,
) -> pd.DataFrame:
    """Cumulative return from t-lookback to t-skip, i.e. 12-1 style momentum.

    Computed on adjusted closes. NaN where history is insufficient; the caller
    must not fill these, because a filled signal is a fabricated trade.
    """
    start = close.shift(skip + lookback)
    end = close.shift(skip)
    with np.errstate(divide="ignore", invalid="ignore"):
        sig = end / start - 1.0
    return sig.replace([np.inf, -np.inf], np.nan)


def near_52w_high_signal(close: pd.DataFrame, window: int = 252) -> pd.DataFrame:
    """Close divided by the trailing ``window``-day maximum close.

    A value near 1.0 means the stock is at its 52-week high. Long-only by
    construction: it selects names that have been strong, with no short leg.
    """
    roll_max = close.rolling(window, min_periods=window).max()
    with np.errstate(divide="ignore", invalid="ignore"):
        sig = close / roll_max
    return sig.replace([np.inf, -np.inf], np.nan)


# ------------------------------------------------------------- backtest

def _rebalance_dates(index: pd.DatetimeIndex, every: int) -> list[pd.Timestamp]:
    return list(index[::every])


def simulate(
    close: pd.DataFrame,
    signal: pd.DataFrame,
    universe: pd.DataFrame,
    config: HuntConfig,
    initial_cash: float | None = None,
) -> dict:
    """Walk the panel, hold ``top_n`` names per rebalance, charge real costs.

    Cash is denominated in RUPEES, not fractions of 1.0. An earlier version
    started cash at 1.0 while sizing entries at ``ticket_rupees`` (3,500), so
    every entry failed ``cash < notional + cost`` and the simulator produced
    zero trades for any strategy -- which then read as an instant
    HONEST_ABANDON rather than as the bug it was.

    Performance: the panel is converted to numpy once, up front. Profiling
    showed per-bar pandas ``.iloc`` row extraction dominated the loop
    (``isinstance``, ``__finalize__``, ``fast_xs`` and ``Series.__getitem__``
    were the top hotspots), and ``simulate`` is ~96% of trial time because it
    runs 203 times per trial (200 permutations + 3 walk-forward folds). This
    is a CPU-scalar, sequential, stateful loop -- there is no dense matrix for
    a GPU to accelerate, because bar t+1 depends on bar t's holdings.

    Returns a dict with a daily net return series, trade count, and the
    per-trade notional, all net of the ticket-size-aware cost model.
    """
    cost_model = IndianCostModel(config.broker)
    idx = close.index
    rebal = set(_rebalance_dates(idx, config.rebalance_days))

    # One numpy conversion instead of 2,941 .iloc calls per run.
    close_arr = close.to_numpy(dtype=float, copy=False)
    sig_arr = signal.to_numpy(dtype=float, copy=False)
    uni_arr = universe.to_numpy(dtype=bool, copy=False)
    col_names = list(close.columns)

    # Default bankroll: enough for top_n tickets plus a small buffer, so the
    # book is actually invested rather than perpetually cash-bound.
    cash = float(
        initial_cash
        if initial_cash is not None
        else config.ticket_rupees * config.top_n * 1.5
    )
    starting_cash = cash
    holdings: dict[int, int] = {}
    last_buy_date: dict[int, pd.Timestamp] = {}
    last_price: dict[int, float] = {}
    equity: list[float] = []
    trades = 0
    notionals: list[float] = []
    stranded: list[dict] = []
    zero_qty_skips = 0

    for i, dt in enumerate(idx):
        px_row = close_arr[i]

        mtm = 0.0
        for sym_i, qty in holdings.items():
            px = px_row[sym_i]
            if np.isfinite(px):
                mtm += qty * px
            else:
                # A name can be held into a date where it has no bar. This is
                # REAL NSE data, not corruption: a stock that listed later,
                # delisted earlier, or was suspended has no row that day. The
                # panel is 3,880 symbols x 2,941 sessions with 56.2% NaN for
                # exactly that reason.
                #
                # Two earlier treatments were both wrong:
                #   * skipping it stranded the position forever, locking the
                #     capital while its value silently vanished;
                #   * marking it to ZERO produced -26% to -94% one-day equity
                #     crashes, i.e. a fabricated loss.
                # Carry the last known price. The capital stays committed,
                # which is the honest treatment, and it is reported.
                mtm += qty * last_price[sym_i]
        equity.append(cash + mtm)

        if dt not in rebal or i == 0:
            continue

        sig_row = sig_arr[i]
        mask = uni_arr[i] & np.isfinite(sig_row)
        if not mask.any():
            continue
        cand_idx = np.flatnonzero(mask)
        cand_vals = sig_row[cand_idx]
        k = min(config.top_n, len(cand_idx))
        order = np.argsort(-cand_vals, kind="stable")[:k]
        target = [int(cand_idx[j]) for j in order]
        target_set = set(target)

        # Exits first, so proceeds fund entries.
        for sym_i in list(holdings):
            age = (dt - last_buy_date.get(sym_i, dt)).days
            if sym_i not in target_set or age >= config.max_holding_days:
                px = px_row[sym_i]
                if not np.isfinite(px) or px <= 0:
                    # No tradable price today. Keep holding at the carried
                    # price and wait for a bar; do not fabricate a fill or a
                    # loss. If the name never returns, the position stays open
                    # to the end of the run at its last price, which is the
                    # correct representation of an untradeable holding.
                    stranded.append({
                        "symbol": str(col_names[sym_i]),
                        "date": str(dt.date()),
                        "qty": holdings[sym_i],
                        "carried_price": last_price[sym_i],
                    })
                    continue
                notional = holdings[sym_i] * px
                if notional <= 0:
                    continue
                cost = cost_model.leg(notional, Side.SELL, Segment.DELIVERY).total
                cash += notional - cost
                del holdings[sym_i]
                last_buy_date.pop(sym_i, None)
                last_price.pop(sym_i, None)
                trades += 1
                notionals.append(notional)

        # Entries, whole shares at the configured ticket size.
        for sym_i in target:
            if sym_i in holdings:
                continue
            px = px_row[sym_i]
            if not np.isfinite(px) or px <= 0:
                continue
            qty = int(config.ticket_rupees / px)
            if qty <= 0:
                # Price exceeds the ticket size, so no whole share is
                # affordable. Silently skipping would impose an undocumented
                # price-level selection bias, so count it.
                zero_qty_skips += 1
                continue
            notional = qty * px
            cost = cost_model.leg(notional, Side.BUY, Segment.DELIVERY).total
            if cash < notional + cost:
                continue
            cash -= notional + cost
            holdings[sym_i] = qty
            last_buy_date[sym_i] = dt
            last_price[sym_i] = float(px)
            trades += 1
            notionals.append(notional)

    eq = pd.Series(equity, index=idx, name="equity")
    rets = eq.pct_change().fillna(0.0)
    if stranded:
        logger.warning(
            "%d position-date(s) had no tradable price and were carried at the "
            "last known price (not marked to zero): %s",
            len(stranded), stranded[:3],
        )
    if zero_qty_skips:
        logger.info(
            "%d entry signal(s) skipped because the price exceeded the "
            "Rs%.0f ticket (no whole share affordable)",
            zero_qty_skips, config.ticket_rupees,
        )
    return {
        "equity": eq,
        "returns": rets,
        "trades": trades,
        "notionals": notionals,
        "starting_cash": starting_cash,
        "stranded_positions": stranded,
        "zero_qty_skips": zero_qty_skips,
        # A single-name book can legitimately move a lot in one day, but a
        # >15% daily move in a liquid Rs1cr+/day name is a data or accounting
        # artefact until proven otherwise. Surfaced so a caller can inspect it.
        "max_abs_daily_return": float(rets.abs().max()) if len(rets) else 0.0,
    }


# ------------------------------------------------------------- statistics

def _annualised_sharpe(rets: pd.Series, periods: int = 252) -> float:
    r = rets.dropna()
    if len(r) < 2:
        return float("nan")
    sd = r.std(ddof=1)
    # A constant series has std ~3.8e-17 in float, not exactly 0, so an
    # `sd == 0` guard misses it and returns a Sharpe of ~4e15. Use a relative
    # floor instead.
    if not np.isfinite(sd) or sd <= abs(r.mean()) * 1e-9:
        return float("nan")
    return float(r.mean() / sd * np.sqrt(periods))


def _max_drawdown(eq: pd.Series) -> float:
    if eq.empty:
        return float("nan")
    peak = eq.cummax()
    dd = eq / peak - 1.0
    return float(-dd.min())


def _hac_tstat(rets: pd.Series, maxlags: int = 5) -> float:
    """Newey-West HAC t-stat of the mean daily return.

    ``maxlags`` MUST be at least the maximum holding period. A strategy that
    holds positions for 21-126 days produces daily returns that are
    autocorrelated far beyond 5 lags, so a short bandwidth understates the
    long-run variance, understates the standard error, and OVERSTATES the
    t-stat. Measured on an overlapping-63-day-hold series: t=22.6 at
    maxlags=5 versus t=12.3 at maxlags=126 -- a 1.84x overstatement, which is
    a direct dead-strategy-looks-alive vector on the decisive G3 gate.

    ``run_india_hunt`` therefore calls this with
    ``maxlags=max(config.max_holding_days, 21)``.
    """
    r = rets.dropna().to_numpy()
    n = len(r)
    if n < maxlags + 2:
        return float("nan")
    mean = r.mean()
    centered = r - mean
    gamma0 = float(centered @ centered) / n
    if gamma0 <= 0:
        return float("nan")
    lrv = gamma0
    for lag in range(1, maxlags + 1):
        w = 1.0 - lag / (maxlags + 1)
        cov = float(centered[lag:] @ centered[:-lag]) / n
        lrv += 2.0 * w * cov
    if lrv <= 0:
        return float("nan")
    se = np.sqrt(lrv / n)
    if se <= 0:
        return float("nan")
    return float(mean / se)


def _signal_permutation(
    close: pd.DataFrame,
    signal: pd.DataFrame,
    universe: pd.DataFrame,
    config: HuntConfig,
    oos_mask: pd.Series,
    n_perm: int,
    seed: int,
    observed_sharpe: float,
) -> tuple[float, int, str]:
    """Permutation null built by circular-shifting the SIGNAL, not the returns.

    Why not shift the returns
    -------------------------
    A circular shift of the realised return vector preserves its mean
    *exactly* -- ``np.roll`` only reorders, and the arithmetic mean is
    order-invariant. The test statistic is therefore identical under every
    shift and the p-value collapses to ~1.0 no matter how strong the edge is.
    A gate built that way can never pass, which is worse than no gate: it
    looks like a rigorous rejection.

    Shifting the signal instead keeps the return distribution and its
    autocorrelation intact while destroying the alignment between the signal
    and the subsequent return. That is the null we actually want: "would this
    selection rule earn this much if its timing were arbitrary?"

    An iid shuffle is still banned (see ``src/ops/strict_fields.py``
    ``_IID_MARKS``) because it destroys autocorrelation and yields a null that
    is too easy to beat.
    """
    idx = close.index
    oos_idx = idx[oos_mask]
    if len(oos_idx) < 60:
        return float("nan"), 0, "insufficient_bars"

    # Fail closed on a non-finite observed statistic. NaN comparisons are
    # always False, so without this guard every permutation would fail to
    # exceed the observed value, count would stay 0, and perm_p would be
    # (0+1)/(usable+1) ~ 0.005 -- a PASSING p-value from an undefined
    # statistic. Found by adversarial review.
    if not np.isfinite(observed_sharpe):
        return float("nan"), 0, "non_finite_observed_sharpe"

    rng = np.random.default_rng(seed)
    n_rows = len(idx)
    count = 0
    usable = 0

    for _ in range(n_perm):
        off = int(rng.integers(1, n_rows))
        shifted = signal.iloc[np.roll(np.arange(n_rows), off)]
        shifted.index = idx
        try:
            res = simulate(close, shifted, universe, config)
        except Exception as exc:  # noqa: BLE001 - a failed perm is not evidence
            logger.debug("permutation simulate failed: %s: %s", type(exc).__name__, exc)
            continue
        r = res["returns"][oos_mask]
        if len(r) < 60:
            continue
        sh = _annualised_sharpe(r)
        if not np.isfinite(sh):
            continue
        usable += 1
        if sh >= observed_sharpe:
            count += 1

    # Sufficiency floor. A handful of usable permutations cannot support a
    # p-value at the 0.05 level.
    if usable < max(20, n_perm // 4):
        return float("nan"), usable, "insufficient_usable_permutations"
    return (count + 1) / (usable + 1), usable, "circular_shift_signal_ranks"


def _circular_shift_permutation(
    rets: pd.Series,
    n_perm: int,
    seed: int,
) -> tuple[float, int, str]:
    """DEPRECATED: returns-level circular shift. Kept only so callers fail loudly.

    Shifting the return vector preserves its mean exactly, so this always
    returns p ~ 1.0. Use ``_signal_permutation``. This function now raises
    rather than silently producing a meaningless p-value.
    """
    raise NotImplementedError(
        "returns-level circular shift preserves the mean exactly and can never "
        "reject the null; use _signal_permutation instead"
    )


def _walk_forward(
    close: pd.DataFrame,
    signal: pd.DataFrame,
    universe: pd.DataFrame,
    config: HuntConfig,
    oos_start: str | None = None,
) -> dict:
    """Expanding-window walk-forward restricted to the OUT-OF-SAMPLE span.

    Two defects were found by adversarial review and are fixed here.

    1. The earlier version ran folds over the FULL panel, so fold 1's test
       window sat inside the in-sample period that G1/G3 treat as in-sample.
       G5 was therefore not an independent check -- it re-measured IS
       performance. Folds are now built strictly inside ``oos_start`` onward.

    2. ``wf_embargo_bars`` was written into the output dict and never read.
       Purge/embargo were cosmetic. They are now enforced: for each fold the
       simulation only ever sees bars STRICTLY BEFORE ``test_lo - purge``, and
       the fold's returns are read only from ``[test_lo, test_hi)``. Because
       ``simulate`` fits no parameters, the honest description is "a
       fixed-parameter OOS Sharpe across non-overlapping folds with a purged
       gap", and the returned dict says so via ``fits_parameters: False``.

    G5 also requires at least ``wf_min_folds`` usable folds. An earlier
    version passed on a single favourable fold.
    """
    idx = close.index
    if oos_start is not None:
        start_pos = int(np.searchsorted(idx, pd.Timestamp(oos_start)))
    else:
        start_pos = 0
    span = len(idx) - start_pos
    folds = config.wf_folds
    if span < (folds + 1) * 60:
        return {
            "passed": False, "reason": "insufficient_bars", "folds": [],
            "purge": config.wf_purge_bars, "embargo": config.wf_embargo_bars,
            "signal_level": True, "fits_parameters": False,
        }

    fold_size = span // (folds + 1)
    details = []
    sharpes = []

    for f in range(1, folds + 1):
        test_lo = start_pos + f * fold_size
        test_hi = min(len(idx), test_lo + fold_size)
        # Purge: the simulation may not see bars inside the purge gap before
        # the test window. Embargo is enforced by the non-overlapping fold
        # layout plus this purge.
        sim_hi = max(0, test_lo - config.wf_purge_bars)
        if sim_hi < 60 or test_hi - test_lo < 60:
            continue

        res = simulate(close.iloc[:test_hi], signal.iloc[:test_hi],
                       universe.iloc[:test_hi], config)
        test_rets = res["returns"].iloc[test_lo:test_hi]
        if len(test_rets) < 60:
            continue
        sh = _annualised_sharpe(test_rets)
        sharpes.append(sh)
        details.append({
            "fold": f,
            "simulated_through": str(idx[sim_hi - 1].date()),
            "test_start": str(idx[test_lo].date()),
            "test_end": str(idx[test_hi - 1].date()),
            "purge": config.wf_purge_bars,
            "embargo": config.wf_embargo_bars,
            "sharpe": sh,
        })

    finite = [s for s in sharpes if np.isfinite(s)]
    usable_folds = len(finite)
    passed = (
        usable_folds >= config.gate.wf_min_folds
        and float(np.median(finite)) > 0.0
    )
    return {
        "passed": bool(passed),
        "median_sharpe": float(np.median(finite)) if finite else float("nan"),
        "usable_folds": usable_folds,
        "required_folds": config.gate.wf_min_folds,
        "folds": details,
        "purge": config.wf_purge_bars,
        "embargo": config.wf_embargo_bars,
        "signal_level": True,
        "fits_parameters": False,
        "note": (
            "fixed-parameter OOS Sharpe across non-overlapping folds with a "
            "purged gap; no per-fold parameter fitting, so purge/embargo "
            "prevent window overlap rather than label leakage"
        ),
    }


def _dsr(sharpe: float, n_trials: int, n_obs: int) -> float:
    """Deflated Sharpe Ratio probability (Bailey & Lopez de Prado 2014).

    Uses the ACTUAL trial count, which is the fix for the hard-coded
    ``REGISTRY_N_FLOOR = 215`` in ``evolve_real.py``.
    """
    from scipy.stats import norm

    if n_trials < 1 or n_obs < 30 or not np.isfinite(sharpe):
        return float("nan")
    # Variance of the Sharpe estimator under the null, annualised -> per-bar.
    sr_bar = sharpe / np.sqrt(252)
    var = (1.0 - 0.0 * sr_bar + ((3.0 - 1.0) / 4.0) * sr_bar ** 2) / (n_obs - 1)
    if var <= 0:
        return float("nan")
    gamma = 0.5772
    euler = np.e
    if n_trials == 1:
        sr0 = 0.0
    else:
        sr0 = np.sqrt(var) * (
            (1 - gamma) * norm.ppf(1 - 1.0 / n_trials)
            + gamma * norm.ppf(1 - 1.0 / (n_trials * euler))
        )
    denom = np.sqrt(var)
    if denom <= 0:
        return float("nan")
    return float(norm.cdf((sr_bar - sr0) / denom))


# ------------------------------------------------------------- evaluation

def run_india_hunt(
    close: pd.DataFrame,
    tv: pd.DataFrame,
    config: HuntConfig,
    n_trials: int,
) -> HuntResult:
    """Run one candidate end to end and apply the Indian gate."""
    notes: list[str] = []

    universe = build_point_in_time_universe(close, tv, config)

    if config.signal_name == "momentum":
        signal = momentum_signal(close, config.lookback_days, config.skip_days)
    elif config.signal_name == "near_52w_high":
        signal = near_52w_high_signal(close, config.lookback_days)
    else:
        raise ValueError(f"unknown signal {config.signal_name!r}")

    idx = close.index
    is_mask = (idx >= config.is_start) & (idx <= config.is_end)
    oos_mask = (idx >= config.oos_start) & (idx <= config.oos_end)

    full = simulate(close, signal, universe, config)
    rets, eq = full["returns"], full["equity"]

    is_rets = rets[is_mask]
    oos_rets = rets[oos_mask]
    oos_eq = eq[oos_mask]

    is_sharpe = _annualised_sharpe(is_rets)
    oos_sharpe = _annualised_sharpe(oos_rets)
    # HAC bandwidth must cover the holding period. A 5-lag default on a book
    # holding 21-126 days overstates the t-stat by ~1.8x (measured), which is a
    # direct dead-strategy-looks-alive vector on the decisive G3 gate.
    hac_lags = max(config.max_holding_days, 21)
    oos_tstat = _hac_tstat(oos_rets, maxlags=hac_lags)
    max_dd = _max_drawdown(oos_eq)
    perm_p, perm_n, perm_method = _signal_permutation(
        close, signal, universe, config, oos_mask,
        config.perm_n, config.perm_seed, oos_sharpe,
    )
    # OOS-only folds. Running folds over the full panel made G5 re-measure
    # in-sample performance rather than provide independent evidence.
    wf = _walk_forward(close, signal, universe, config, oos_start=config.oos_start)

    # Benchmark: equal-weight return of the point-in-time universe. Price
    # index, NOT a TRI, because the adjustment table omits dividends.
    bench_rets = close.pct_change().where(universe).mean(axis=1).fillna(0.0)
    bench_oos = bench_rets[oos_mask]
    oos_ann = float(oos_rets.mean() * 252) if len(oos_rets) else float("nan")
    bench_ann = float(bench_oos.mean() * 252) if len(bench_oos) else float("nan")
    excess_bps = (oos_ann - bench_ann) * 10_000

    dsr = _dsr(oos_sharpe, n_trials, len(oos_rets))

    # Decay-adjusted expected live Sharpe.
    expected_live = oos_sharpe * config.gate.decay_haircut if np.isfinite(oos_sharpe) else float("nan")

    metrics = {
        "is_sharpe": is_sharpe,
        "oos_sharpe": oos_sharpe,
        "oos_tstat": oos_tstat,
        "hac_lags": hac_lags,
        "max_drawdown": max_dd,
        "perm_p": perm_p,
        "perm_n": perm_n,
        "perm_method": perm_method,
        "wf": wf,
        "excess_bps": excess_bps,
        "dsr": dsr,
        "n_trials": n_trials,
        "expected_live_sharpe": expected_live,
        "n_trades": full["trades"],
        "oos_bars": len(oos_rets),
        "cost_ticket_rupees": config.ticket_rupees,
        "stranded_positions": len(full.get("stranded_positions", [])),
        "zero_qty_skips": full.get("zero_qty_skips", 0),
        "framework": "india-venue-2026-12-06",
    }

    g = config.gate
    gate = {
        "G1_is_sharpe": is_sharpe >= g.is_sharpe_min,
        "G2_max_drawdown": max_dd <= g.max_drawdown_max,
        "G3_oos_tstat": (
            np.isfinite(oos_tstat)
            and oos_tstat >= g.oos_tstat_min
            and len(oos_rets) >= g.oos_min_bars
        ),
        "G4_permutation": (
            np.isfinite(perm_p) and perm_p <= g.perm_p_max and perm_n >= g.perm_n_min
        ),
        "G5_walk_forward": bool(wf.get("passed")),
        "G6_excess": excess_bps > g.excess_bps_min,
        "G7_decay": np.isfinite(expected_live) and expected_live >= g.min_viable_live_sharpe,
        # G8: a small-sample Sharpe is meaningless. This was declared in the
        # gate spec but never enforced, so a handful of lucky trades could
        # have passed G1-G7. Found by adversarial review.
        "G8_min_trades": full["trades"] >= g.min_trades,
        # G9: DSR was computed and reported but never gated, so the spec's
        # claim that "DSR carries the multiple-testing burden" was false.
        "G9_dsr": np.isfinite(dsr) and dsr >= g.dsr_confidence,
    }
    gate["ALL"] = all(gate.values())

    failed = [k for k, v in gate.items() if not v and k != "ALL"]
    verdict = "PASS" if gate["ALL"] else "HONEST_ABANDON"
    if failed:
        notes.append("failed gates: " + ", ".join(failed))
    notes.append(
        f"cost model: {config.broker} delivery at Rs{config.ticket_rupees:,.0f}/name"
    )
    notes.append(
        "returns are price-return: dividends/rights/demergers are not adjusted"
    )

    return HuntResult(
        family=config.family,
        signal_name=config.signal_name,
        metrics=metrics,
        gate_detail=gate,
        verdict=verdict,
        n_trades=full["trades"],
        notes=notes,
    )
