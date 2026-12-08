#!/usr/bin/env python
"""Kill-criterion check for the residual_liquidity_reversal family.

This is NOT a backtest and NOT a gate evaluation. It is the cheap pre-flight
mechanism test that docs/HUNT_PROTOCOL.md requires before a hypothesis is worth
pre-registering. No strategy YAML is produced, no registry write, no trial-ledger
entry (the ledger counts executed backtests; a mechanism probe is explicitly
declared in the freeze-block as a pre-freeze diagnostic, not a trial).

Hypothesis under test (Nagel 2012; Cheng-Hameed-Subrahmanyam-Titman 2017):
    Short-horizon returns that are negative AFTER stripping market beta, and that
    are concentrated in names with high price impact per dollar traded, are
    compensated liquidity provision rather than information, and revert over the
    next H sessions.

KILL CRITERION (pre-committed, from the strategy design doc):
    If the beta-adjusted bottom-minus-top residual-decile forward-H-day spread
    is <= 19 bps (the round-trip cost at ~9.5 bps/side), the mechanism is
    untradeable at retail costs and the family is dead before any hunt cycle.

Run:
    PYTHONPATH=. python tools/check_resid_rev_mechanism.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OHLCV = ROOT / "market_data_2019_2026" / "ohlcv"

# --- Parameters. Mirrors the pre-registered design; NOT tuned. ---------------
RESID_WINDOW = 5        # W: sessions of residual summed into the signal
BETA_LOOKBACK = 252     # market-model window
BETA_MIN_OBS = 180      # minimum paired observations to trust a beta
ILLIQ_WINDOW = 20       # Amihud impact window
ILLIQ_QUANTILE = 0.60   # eligible iff ILLIQ >= this panel quantile
ADV20_FLOOR = 20e6      # $20M average daily dollar volume
HOLD_DAYS = 10          # H: forward horizon
DECILES = 10            # bottom vs top decile
ROUND_TRIP_BPS = 19.0   # kill threshold
MIN_BARS = 400          # skip thin names entirely


def load_panel() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return (close, volume, ret, dollar_volume) wide frames, date x ticker.

    The calendar is SPY's actual trading days, NOT the union of every file's
    dates. The union includes weekend/holiday rows where a name has no bar; a
    long run of those NaNs inside a 252-day rolling window makes min_periods
    unreachable, so every rolling statistic silently goes NaN for the rest of
    the series. That is what truncated the first run of this check at
    2020-12-29 while the data ran to 2026-08-07.
    """
    frames = {}
    for csv in sorted(OHLCV.glob("*.csv")):
        ticker = csv.stem
        try:
            df = pd.read_csv(csv)
        except Exception as exc:  # noqa: BLE001
            print(f"  skip {ticker}: {exc}")
            continue
        if len(df) < MIN_BARS or "close" not in df.columns:
            continue
        df["date"] = pd.to_datetime(df["date"])
        df = df.drop_duplicates("date").set_index("date").sort_index()
        frames[ticker] = df[["close", "volume"]]

    if not frames:
        raise SystemExit("No usable OHLCV files found.")
    if "SPY" not in frames:
        raise SystemExit("SPY.csv required as the market factor.")

    calendar = frames["SPY"].index
    close = pd.DataFrame({t: f["close"].reindex(calendar) for t, f in frames.items()})
    volume = pd.DataFrame({t: f["volume"].reindex(calendar) for t, f in frames.items()})

    # Log returns on close. A name with no bar on a given SPY trading day keeps a
    # NaN return and is excluded for that date rather than zero-filled
    # (fillna(0) would manufacture flat days - see the metrics.safe_sharpe finding).
    ret = np.log(close / close.shift(1))
    dvol = close * volume
    return close, volume, ret, dvol


def rolling_residual_sum(ret: pd.DataFrame, market: pd.Series) -> pd.DataFrame:
    """Sum the last RESID_WINDOW market-model residuals per name per date.

    Beta is estimated on [t-BETA_LOOKBACK, t-1] and applied to the window ending
    at t, so no future information enters the residual at t.
    """
    out = pd.DataFrame(np.nan, index=ret.index, columns=ret.columns)

    m = market.reindex(ret.index)
    # Rolling OLS via covariance/variance of log returns. pandas rolling.cov and
    # rolling.var use the same window and the same NaN handling, so the ratio is
    # the windowed slope.
    for ticker in ret.columns:
        r = ret[ticker]
        cov = r.rolling(BETA_LOOKBACK, min_periods=BETA_MIN_OBS).cov(m)
        var = m.rolling(BETA_LOOKBACK, min_periods=BETA_MIN_OBS).var()
        beta = cov / var
        # alpha = mean(r) - beta * mean(m) over the same window
        alpha = (
            r.rolling(BETA_LOOKBACK, min_periods=BETA_MIN_OBS).mean()
            - beta * m.rolling(BETA_LOOKBACK, min_periods=BETA_MIN_OBS).mean()
        )
        resid = r - (alpha + beta * m)
        out[ticker] = resid.rolling(RESID_WINDOW, min_periods=RESID_WINDOW).sum()
    return out


def main() -> int:
    print("Loading panel...")
    close, _volume, ret, dvol = load_panel()
    if "SPY" not in ret.columns:
        raise SystemExit("SPY.csv required as the market factor.")

    market = ret["SPY"]
    # SPY is the factor, never a candidate.
    cands = [c for c in ret.columns if c != "SPY"]
    ret_c = ret[cands]
    dvol_c = dvol[cands]
    close_c = close[cands]

    print(f"  {len(cands)} candidate names, {len(ret)} dates")

    print("Computing Amihud ILLIQ and ADV20...")
    # Amihud (2002): mean |r| / dollar_volume over ILLIQ_WINDOW sessions.
    illiq = (
        ret_c.abs()
        .rolling(ILLIQ_WINDOW, min_periods=ILLIQ_WINDOW)
        .mean()
        / dvol_c.rolling(ILLIQ_WINDOW, min_periods=ILLIQ_WINDOW).mean()
    )
    adv20 = dvol_c.rolling(ILLIQ_WINDOW, min_periods=ILLIQ_WINDOW).mean()

    print("Computing beta-residual signals (252d rolling OLS per name)...")
    resid_sum = rolling_residual_sum(ret_c, market)

    # Forward HOLD_DAYS log return, measured close[t] -> close[t+HOLD_DAYS].
    # The signal at t uses data up to t, so a return starting at t+HOLD_DAYS is
    # not tradable; we instead pair the signal at t with the return from the NEXT
    # open-equivalent close, matching the repo's T+1 discipline.
    fwd = np.log(close_c.shift(-HOLD_DAYS) / close_c.shift(-1))

    print("Building daily decile spreads...")
    rows = []
    for dt in resid_sum.index:
        sig = resid_sum.loc[dt]
        il = illiq.loc[dt]
        ad = adv20.loc[dt]
        fw = fwd.loc[dt]

        mask = sig.notna() & il.notna() & ad.notna() & fw.notna()
        mask &= ad >= ADV20_FLOOR
        if mask.sum() < DECILES * 2:
            continue

        thr = il[mask].quantile(ILLIQ_QUANTILE)
        elig = mask & (il >= thr)
        if elig.sum() < DECILES * 2:
            continue

        s = sig[elig].dropna()
        if len(s) < DECILES * 2:
            continue

        ranked = s.sort_values()
        k = max(1, len(ranked) // DECILES)
        bottom = ranked.index[:k]            # most negative residual = losers
        top = ranked.index[-k:]              # most positive = winners

        rows.append({
            "date": dt,
            "n_elig": int(elig.sum()),
            "bottom": float(fw[bottom].mean()),
            "top": float(fw[top].mean()),
        })

    if not rows:
        raise SystemExit("No dates survived the eligibility filters.")

    res = pd.DataFrame(rows).set_index("date")
    spread = res["bottom"] - res["top"]     # reversal: losers should beat winners
    n = len(spread)
    mean = float(spread.mean())
    sd = float(spread.std(ddof=1))

    # Overlapping HOLD_DAYS-horizon returns sampled daily share ~HOLD_DAYS-1 of
    # their observations, so the naive t-stat is inflated by roughly sqrt(HOLD_DAYS)
    # and would overstate significance. Use the non-overlapping subsample (every
    # HOLD_DAYS-th date) for the reported t-stat, which is independent by
    # construction. The mean is unchanged; only the standard error is corrected.
    non_overlap = spread.iloc[::HOLD_DAYS]
    n_ind = len(non_overlap)
    sd_ind = float(non_overlap.std(ddof=1))
    tstat = mean / (sd_ind / np.sqrt(n_ind)) if sd_ind > 0 else float("nan")
    tstat_naive = mean / (sd / np.sqrt(n)) if sd > 0 else float("nan")

    bps = mean * 1e4
    cost = ROUND_TRIP_BPS / 1e4

    print()
    print("=" * 68)
    print("RESIDUAL REVERSAL MECHANISM CHECK")
    print("=" * 68)
    print(f"  cohort dates          : {n}  (independent subset: {n_ind})")
    print(f"  mean eligible names   : {res['n_elig'].mean():.1f}")
    print(f"  window                : {res.index.min().date()} -> {res.index.max().date()}")
    print(f"  spread (bottom-top)   : {bps:+.2f} bps per {HOLD_DAYS}d cohort")
    print(f"  std                   : {sd * 1e4:.2f} bps")
    print(f"  t-stat (non-overlap)  : {tstat:+.2f}   <-- use this")
    print(f"  t-stat (naive, overlapping): {tstat_naive:+.2f}   <-- inflated, shown for audit")
    print(f"  round-trip cost       : {ROUND_TRIP_BPS:.2f} bps")
    print(f"  spread minus cost     : {(mean - cost) * 1e4:+.2f} bps")
    print("=" * 68)

    # The cost test uses the point estimate. Significance is reported separately
    # so a borderline spread with a wide standard error is visible, not hidden.
    verdict = "SURVIVES" if (mean - cost) > 0 else "KILLED"
    print(f"  KILL CRITERION (point estimate vs cost): {verdict}")
    if verdict == "KILLED":
        print("  The mechanism does not clear transaction costs. Per the")
        print("  pre-committed kill criterion, do NOT pre-register this family.")
    elif tstat < 2.0:
        print("  Point estimate clears costs BUT the independent-sample t-stat is")
        print("  below 2.0. Treat as NOT significant: the spread is within noise of")
        print("  the cost hurdle, so a full hunt cycle is not yet justified.")
    else:
        print("  The mechanism clears costs AND is significant on the independent")
        print("  sample. Worth pre-registering and running the full gate stack")
        print("  (scripts/preregister.py freeze).")
    print("=" * 68)

    out = ROOT / "docs" / "data" / "resid_rev_mechanism_check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "note": "Pre-freeze mechanism diagnostic. Not a backtest, not a trial.",
        "params": {
            "resid_window": RESID_WINDOW, "beta_lookback": BETA_LOOKBACK,
            "beta_min_obs": BETA_MIN_OBS, "illiq_window": ILLIQ_WINDOW,
            "illiq_quantile": ILLIQ_QUANTILE, "adv20_floor": ADV20_FLOOR,
            "hold_days": HOLD_DAYS, "deciles": DECILES,
        },
        "n_dates": n,
        "n_independent": n_ind,
        "spread_bps": bps,
        "spread_tstat": tstat,
        "spread_tstat_naive_overlapping": tstat_naive,
        "round_trip_bps": ROUND_TRIP_BPS,
        "spread_minus_cost_bps": (mean - cost) * 1e4,
        "verdict": verdict,
        "significant_at_t2": bool(tstat >= 2.0),
    }, indent=2), encoding="utf-8")
    print(f"  wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
