"""DH13F feature hunt: does 13F institutional accumulation predict forward returns?

Feature verification ONLY. No strategy, no registry writes, no network, no
modification of any existing repo file. Everything this script produces is
written next to it in hunts/institutional_flow/20261221-dh13f/.

Frozen method (decided before any IC was computed):

  Mapping      CUSIP -> ticker built ONLY from 13F rows whose own `ticker`
               field is non-empty (majority vote per CUSIP, ties broken by
               ticker ascending for determinism). The map is then used to
               back-fill rows with an empty ticker. Normalised tickers are
               intersected with the OHLCV panel symbol set. No issuer-name
               fuzzy matching is performed anywhere in this script.
  Options       Rows with put_call in {PUT, CALL} are excluded outright.
  Changes       Per fund: shares/value change vs that fund's most recent
               EARLIER filing that exists on disk. A fund-quarter with no
               earlier filing contributes NOTHING (we cannot distinguish
               "new position" from "missing history").
               new position (absent last filing)  -> +full shares / +full value
               exited position                   -> -full shares / -full value
  PIT rule      decision_date = first trading session (SPY calendar) on or
               after quarter_end + 45 calendar days. Asserted in code:
               decision_date >= quarter_end + 45d. Entry at the OPEN of the
               NEXT session after decision_date (T+1 discipline), exit at the
               CLOSE of the 63rd session after the entry session (21st for the
               robustness horizon).
  Outcome       excess return = stock simple return - SPY simple return over
               the identical window (same sessions).
  Inference     per-quarter Spearman rank IC -> mean IC, t-stat, exact
                binomial sign test, and an autocorrelation-preserving
                circular-shift null: outcome quarters are shifted relative to
                feature quarters (999 seeded offsets + all n distinct offsets
                exhaustively). Shifting the collapsed IC series against itself
                would be degenerate (mean is shift-invariant), so the shift is
                applied to the feature->return PAIRING instead. Quintile
                (top 20% - bottom 20%) spread per quarter with the same null.

Usage:
    C:/Users/DELL/anaconda3/python.exe build_features.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

# ---------------------------------------------------------------- constants
REPO = Path(__file__).resolve().parents[3]
MARKET = REPO / "market_data_2019_2026"
F13_DIR = MARKET / "institutions" / "13f"
OHLCV_DIR = MARKET / "ohlcv"
OUT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = OUT_DIR / "results"

SEED = 1313
N_SHIFTS = 999
PIT_LAG_DAYS = 45
FWD_SESSIONS = 63
ROBUST_SESSIONS = 21
MIN_STOCKS_PER_Q = 30
OPTION_VALUES = {"PUT", "CALL"}
# --- data-quality thresholds (chosen from data diagnostics, NOT from ICs) ---
# 13F `value` is reported inconsistently across filers/periods: some filings
# use whole USD, some use USD thousands. Per fund-quarter we take the median
# log10((value/shares)/quarter_end_close) over panel stocks; > UNIT_LOG_THRESHOLD
# means value/shares is ~1000x too big -> the filing reports whole dollars.
UNIT_LOG_THRESHOLD = -1.5
# The harvest kept only the first row per (CUSIP, issuer-name) in a filing, so
# filers that split a position across voting-authority rows contribute a
# partial share count. A (fund, stock, quarter) observation whose shares are
# outside [1/R, R] x median(PREVIOUS raw observations) is treated as
# unreliable and dropped from the aggregation (both as "current" and as
# "previous"). Causal on purpose: the next filing is published after the
# decision date, so it must not be read (PIT).
CONTINUITY_RATIO = 4.0
# Non-equity index instruments that survive the panel intersection
# (instruments.csv kind == INDEX); excluded from the stock cross-section.
ETF_EXCLUDE = {"SPY", "GLD", "SLV"}

FEATURES = [
    "net_dshares",      # sum over funds of signed share change (raw)
    "net_dvalue_k",     # sum over funds of signed value change, USD thousands
    "mean_flow_shares", # mean per-fund share flow in [-1, 1]
    "mean_flow_value",  # mean per-fund value flow in [-1, 1]
    "breadth_norm",     # (#funds increasing - #funds decreasing) / (#funds active)
    "n_funds",          # number of contributing funds holding the stock now
]
HORIZONS = {"63": "fwd_excess_63", "21": "fwd_excess_21"}


# ---------------------------------------------------------------- loading
def load_13f() -> pd.DataFrame:
    """Read every fund-quarter CSV (deterministic sorted order)."""
    frames = []
    for path in sorted(F13_DIR.glob("*.csv")):
        fund, quarter = path.stem.rsplit("_", 1)
        df = pd.read_csv(path)
        df["fund"] = fund
        df["quarter"] = quarter
        frames.append(df)
    raw = pd.concat(frames, ignore_index=True)
    for col in ("name_of_issuer", "cusip", "put_call", "ticker"):
        raw[col] = raw[col].fillna("").astype(str).str.strip()
    raw["cusip"] = raw["cusip"].str.upper()
    raw["put_call"] = raw["put_call"].str.upper()
    raw["ticker"] = raw["ticker"].str.upper()
    raw["shares"] = pd.to_numeric(raw["shares"], errors="coerce").fillna(0.0)
    raw["value"] = pd.to_numeric(raw["value_usd_thousands"], errors="coerce").fillna(0.0)
    return raw


def load_panel_symbols() -> set[str]:
    """Symbols with an OHLCV file (skip non-symbol helper files)."""
    skip = {"instruments", "missing"}
    return {p.stem.upper() for p in OHLCV_DIR.glob("*.csv") if p.stem.upper() not in skip}


def load_sessions() -> pd.DataFrame:
    """SPY session calendar: the trading-date spine for all PIT decisions."""
    spy = pd.read_csv(OHLCV_DIR / "SPY.csv", usecols=["date", "open", "close"])
    spy["date"] = pd.to_datetime(spy["date"])
    spy = spy.sort_values("date").reset_index(drop=True)
    if spy["date"].duplicated().any():
        raise AssertionError("SPY session calendar has duplicate dates")
    return spy


# ---------------------------------------------------------------- mapping
def build_cusip_map(equity: pd.DataFrame) -> tuple[pd.Series, dict]:
    """CUSIP -> ticker from rows whose OWN ticker field is non-empty only.

    Majority vote per CUSIP; ties broken by ticker ascending (deterministic).
    """
    with_ticker = equity[equity["ticker"] != ""]
    counts = (
        with_ticker.groupby(["cusip", "ticker"], as_index=False)
        .size()
        .rename(columns={"size": "n"})
    )
    counts = counts.sort_values(["cusip", "n", "ticker"], ascending=[True, False, True])
    cmap = counts.drop_duplicates("cusip").set_index("cusip")["ticker"]
    n_multi = int((counts.groupby("cusip").size() > 1).sum())
    meta = {
        "cusips_in_map": int(cmap.shape[0]),
        "cusips_with_conflicting_tickers": n_multi,
        "rows_with_own_ticker": int((equity["ticker"] != "").sum()),
    }
    return cmap, meta


# ------------------------------------------------------- data-quality fixes
def _quarter_end(quarter: str) -> pd.Timestamp:
    return pd.Period(quarter, freq="Q").end_time.normalize()


def load_close_series(stocks) -> dict[str, pd.Series]:
    """date -> close for each stock (sorted, duplicate-free)."""
    out: dict[str, pd.Series] = {}
    for stock in sorted(set(stocks)):
        path = OHLCV_DIR / f"{stock}.csv"
        if not path.exists():
            continue
        d = pd.read_csv(path, usecols=["date", "close"])
        d["date"] = pd.to_datetime(d["date"])
        d = d.sort_values("date")
        out[stock] = pd.Series(d["close"].to_numpy(), index=d["date"].to_numpy())
    return out


def _close_at(series: pd.Series, when: pd.Timestamp) -> float:
    pos = int(series.index.searchsorted(when, side="right")) - 1
    if pos < 0:
        return float("nan")
    return float(series.iloc[pos])


def normalize_value_units(kept: pd.DataFrame, closes: dict[str, pd.Series]) -> tuple[pd.DataFrame, dict]:
    """Rescale `value` to USD thousands for filers reporting whole dollars.

    Classification is per (fund, quarter): median log10((value/shares)/close)
    over the quarter's panel stocks with shares > 0. A positive-ish median
    (> UNIT_LOG_THRESHOLD, i.e. closer to 0 than to -3) means value/shares
    matches the real price only when value is read as whole dollars.
    """
    units: dict[tuple[str, str], str] = {}
    n_ratios: dict[tuple[str, str], int] = {}
    for (fund, quarter), g in kept.groupby(["fund", "quarter"], sort=True):
        qend = _quarter_end(quarter)
        ratios = []
        for stock, gp in g.groupby("stock", sort=True):
            cs = closes.get(stock)
            if cs is None:
                continue
            close = _close_at(cs, qend)
            if not np.isfinite(close) or close <= 0:
                continue
            sub = gp[gp["shares"] > 0]
            if sub.empty:
                continue
            ratios.append(float(np.log10((sub["value"] / sub["shares"]) / close).median()))
        n_ratios[(fund, quarter)] = len(ratios)
        if len(ratios) >= 5:
            med = float(np.median(ratios))
            units[(fund, quarter)] = "dollars" if med > UNIT_LOG_THRESHOLD else "thousands"
        else:
            units[(fund, quarter)] = "thousands"  # insufficient evidence: keep as harvested
    scale = {f"{f}|{q}": (0.001 if u == "dollars" else 1.0) for (f, q), u in units.items()}
    out = kept.copy()
    out["value"] = out["value"] * out["fund"].str.cat(out["quarter"], sep="|").map(scale)
    counts = pd.Series(list(units.values())).value_counts().to_dict()
    meta = {
        "value_unit_dollars_fund_quarters": int(counts.get("dollars", 0)),
        "value_unit_thousands_fund_quarters": int(counts.get("thousands", 0)),
        "value_unit_insufficient_evidence_fund_quarters": int(
            sum(1 for k, u in units.items() if u == "thousands" and n_ratios[k] < 5)
        ),
    }
    return out, meta


def flag_share_discontinuities(long: pd.DataFrame) -> tuple[set[tuple[str, str, str]], int, int]:
    """Flag (fund, stock, quarter) observations with implausible share jumps.

    The harvest kept only the first row per (CUSIP, issuer-name), so filers
    that split a position across voting-authority rows report a partial share
    count that jumps around quarter to quarter.

    CAUSAL (PIT) rule: observation i is compared against the median of its
    up-to-two PREVIOUS raw observations only (never the next one), and flagged
    when it lies outside [1/R, R] x that baseline. The first observation of a
    (fund, stock) series is never flagged. Using only past filings matters:
    the next quarter's filing is published after our decision date, so any
    filter that reads it would leak future information into quarter q.
    """
    flags: set[tuple[str, str, str]] = set()
    eligible = 0
    for (fund, stock), g in long.groupby(["fund", "stock"], sort=True):
        g = g.sort_values("quarter")
        shares = g["shares"].to_numpy(dtype=float)
        quarters = g["quarter"].to_numpy()
        for i in range(1, len(shares)):
            window = shares[max(0, i - 2) : i]
            med = float(np.median(window))
            if med <= 0:
                continue
            eligible += 1
            if shares[i] > CONTINUITY_RATIO * med or shares[i] < med / CONTINUITY_RATIO:
                flags.add((fund, stock, str(quarters[i])))
    return flags, eligible, len(long)


# ---------------------------------------------------------------- features
def build_features(
    raw: pd.DataFrame,
    panel: set[str],
    use_continuity_filter: bool = True,
    cmap: pd.Series | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Aggregate per (quarter, stock) flow features across funds.

    `cmap` optionally supplies a precomputed CUSIP->ticker map (used by the
    PIT test so a truncated rebuild reuses the same identifier plumbing).
    """
    n_rows_total = int(len(raw))
    n_option_rows = int(raw["put_call"].isin(OPTION_VALUES).sum())
    equity = raw[~raw["put_call"].isin(OPTION_VALUES)].copy()

    if cmap is None:
        cmap, map_meta = build_cusip_map(equity)
    else:
        map_meta = {
            "cusips_in_map": int(cmap.shape[0]),
            "rows_with_own_ticker": int((equity["ticker"] != "").sum()),
        }
    own = equity["ticker"] != ""
    backfilled = (~own) & equity["cusip"].isin(cmap.index)
    equity["stock"] = np.where(own, equity["ticker"], equity["cusip"].map(cmap))

    resolved = equity["stock"].fillna("") != ""
    mapped_to_panel = equity["stock"].isin(panel)
    is_etf = equity["stock"].isin(ETF_EXCLUDE)
    kept = equity[mapped_to_panel & ~is_etf].copy()

    # data-quality fix 1: mixed value units (whole USD vs USD thousands)
    closes = load_close_series(kept["stock"].unique())
    kept, unit_meta = normalize_value_units(kept, closes)

    meta = {
        "rows_total": n_rows_total,
        "rows_option_excluded": n_option_rows,
        "rows_non_option": n_rows_total - n_option_rows,
        "rows_own_ticker": int(own.sum()),
        "rows_backfilled_by_cusip_map": int(backfilled.sum()),
        "rows_ticker_unresolved_no_cusip_hit": int((~resolved).sum()),
        "rows_resolved_but_not_in_panel": int((resolved & ~mapped_to_panel).sum()),
        "rows_excluded_etf_index": int((mapped_to_panel & is_etf).sum()),
        "rows_kept": int(len(kept)),
        "distinct_stocks_kept": int(kept["stock"].nunique()),
        "distinct_funds": int(kept["fund"].nunique()),
        "distinct_quarters": int(kept["quarter"].nunique()),
        "etf_excluded_symbols": sorted(ETF_EXCLUDE & set(kept["stock"].unique())),
        **map_meta,
        **unit_meta,
    }

    # one row per (fund, quarter, stock); duplicate issuer-name spellings for
    # the same CUSIP inside a filing are summed (301 such rows exist).
    long = (
        kept.groupby(["fund", "quarter", "stock"], as_index=False)
        .agg(shares=("shares", "sum"), value=("value", "sum"))
    )

    # data-quality fix 2: drop share observations that jump discontinuously
    # (partial voting-authority rows kept by the harvest)
    flags: set[tuple[str, str, str]] = set()
    if use_continuity_filter:
        flags, n_eligible, n_obs = flag_share_discontinuities(long)
        meta["continuity_filter_enabled"] = True
        meta["continuity_eligible_observations"] = n_eligible
        meta["continuity_flagged_observations"] = len(flags)
        meta["continuity_flagged_pct"] = round(100.0 * len(flags) / max(n_obs, 1), 3)
    else:
        meta["continuity_filter_enabled"] = False

    parts = []
    n_fund_quarters_skipped_no_prev = 0
    n_dropped_by_filter = 0
    for fund, fdf in long.groupby("fund", sort=True):
        quarters = sorted(fdf["quarter"].unique())
        frames = {q: g.set_index("stock") for q, g in fdf.groupby("quarter", sort=True)}
        for i, q in enumerate(quarters):
            if i == 0:
                # No earlier filing on disk: cannot separate "new" from
                # "missing history". Contribute nothing (documented).
                n_fund_quarters_skipped_no_prev += 1
                continue
            prev_q = quarters[i - 1]
            cur = frames[q]
            pre = frames[prev_q]
            idx = cur.index.union(pre.index)
            if flags:
                bad = [
                    s
                    for s in idx
                    if (fund, s, q) in flags or (fund, s, prev_q) in flags
                ]
                if bad:
                    n_dropped_by_filter += len(bad)
                    idx = idx.difference(bad)
                    if len(idx) == 0:
                        continue
            s_cur = cur["shares"].reindex(idx).fillna(0.0)
            s_pre = pre["shares"].reindex(idx).fillna(0.0)
            v_cur = cur["value"].reindex(idx).fillna(0.0)
            v_pre = pre["value"].reindex(idx).fillna(0.0)
            dshares = s_cur - s_pre
            dvalue = v_cur - v_pre
            frac_ds = dshares / np.maximum(np.maximum(s_pre, s_cur), 1.0)
            frac_dv = dvalue / np.maximum(np.maximum(v_pre, v_cur), 1.0)
            parts.append(
                pd.DataFrame(
                    {
                        "quarter": q,
                        "stock": idx,
                        "dshares": dshares.values,
                        "dvalue": dvalue.values,
                        "frac_ds": frac_ds.values,
                        "frac_dv": frac_dv.values,
                        "has_cur": (s_cur > 0).values,
                        "inc": (dshares > 0).values,
                        "dec": (dshares < 0).values,
                        "active": (dshares != 0).values,
                    }
                )
            )
    changes = pd.concat(parts, ignore_index=True)

    feat = (
        changes.groupby(["quarter", "stock"], as_index=False)
        .agg(
            net_dshares=("dshares", "sum"),
            net_dvalue_k=("dvalue", "sum"),
            mean_flow_shares=("frac_ds", "mean"),
            mean_flow_value=("frac_dv", "mean"),
            n_inc=("inc", "sum"),
            n_dec=("dec", "sum"),
            n_active=("active", "sum"),
            n_funds=("has_cur", "sum"),
        )
    )
    feat["breadth_norm"] = np.where(
        feat["n_active"] > 0, (feat["n_inc"] - feat["n_dec"]) / feat["n_active"], 0.0
    )
    feat = feat.drop(columns=["n_inc", "n_dec", "n_active"])

    # Universe: stock must be held NOW by >=1 contributing fund (a fund with a
    # known previous filing), otherwise there is no observable accumulation.
    feat = feat[feat["n_funds"] > 0].reset_index(drop=True)

    meta["fund_quarters_skipped_no_prev_filing"] = n_fund_quarters_skipped_no_prev
    meta["fund_stock_pairs_dropped_by_continuity_filter"] = n_dropped_by_filter
    per_q = feat.groupby("quarter")["stock"].nunique()
    meta["stocks_per_quarter_min"] = int(per_q.min())
    meta["stocks_per_quarter_median"] = float(per_q.median())
    meta["stocks_per_quarter_max"] = int(per_q.max())
    meta["n_quarters_with_features"] = int(per_q.shape[0])
    meta["n_stock_quarter_rows"] = int(len(feat))
    return feat, meta


# ---------------------------------------------------------------- PIT forward
def attach_forward(feat: pd.DataFrame, sessions: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Attach decision dates (PIT) and forward excess returns."""
    s_dates = sessions["date"].values
    s_open = sessions["open"].values
    s_close = sessions["close"].values
    n_sess = len(sessions)

    # pre-load bars for every stock in the feature panel
    bars: dict[str, dict] = {}
    missing_files = []
    for stock in sorted(feat["stock"].unique()):
        path = OHLCV_DIR / f"{stock}.csv"
        if not path.exists():
            missing_files.append(stock)
            continue
        d = pd.read_csv(path, usecols=["date", "open", "close"])
        d["date"] = pd.to_datetime(d["date"])
        if d["date"].duplicated().any():
            raise AssertionError(f"{stock}: duplicate OHLCV dates")
        bars[stock] = {
            ts: (o, c) for ts, o, c in zip(d["date"].to_numpy(), d["open"], d["close"])
        }

    qinfo: dict[str, dict | None] = {}
    for q in sorted(feat["quarter"].unique()):
        qend = pd.Period(q, freq="Q").end_time.normalize()
        earliest = qend + pd.Timedelta(days=PIT_LAG_DAYS)
        pos = int(np.searchsorted(s_dates, np.datetime64(earliest)))
        if pos >= n_sess:
            qinfo[q] = None  # quarter too recent: decision date not reached yet
            continue
        decision = pd.Timestamp(s_dates[pos])
        if decision < earliest:  # hard PIT assertion
            raise AssertionError(f"{q}: decision_date {decision} < quarter_end+45d {earliest}")
        e = pos + 1
        if e >= n_sess:
            qinfo[q] = None
            continue
        qinfo[q] = {
            "decision": decision,
            "entry_idx": e,
            "exit63_idx": e + FWD_SESSIONS if e + FWD_SESSIONS < n_sess else None,
            "exit21_idx": e + ROBUST_SESSIONS if e + ROBUST_SESSIONS < n_sess else None,
            "spy_fwd63": (s_close[e + FWD_SESSIONS] / s_open[e] - 1.0)
            if e + FWD_SESSIONS < n_sess
            else np.nan,
            "spy_fwd21": (s_close[e + ROBUST_SESSIONS] / s_open[e] - 1.0)
            if e + ROBUST_SESSIONS < n_sess
            else np.nan,
            "entry_date": pd.Timestamp(s_dates[e]),
            "exit63_date": pd.Timestamp(s_dates[e + FWD_SESSIONS])
            if e + FWD_SESSIONS < n_sess
            else pd.NaT,
            "exit21_date": pd.Timestamp(s_dates[e + ROBUST_SESSIONS])
            if e + ROBUST_SESSIONS < n_sess
            else pd.NaT,
        }

    out_rows = []
    n_no_decision = 0
    n_missing_bar = {"63": 0, "21": 0}
    n_window_unavailable = {"63": 0, "21": 0}
    for row in feat.itertuples(index=False):
        info = qinfo.get(row.quarter)
        if info is None:
            n_no_decision += 1
            rec = {"stock": row.stock, "quarter": row.quarter, "decision_date": pd.NaT}
        else:
            rec = {
                "stock": row.stock,
                "quarter": row.quarter,
                "decision_date": info["decision"],
                "entry_date": info["entry_date"],
            }
        for col in FEATURES:
            rec[col] = getattr(row, col)

        bar = bars.get(row.stock)
        entry_px = None
        if info is not None and bar is not None:
            entry_px = bar.get(info["entry_date"])
        for h, ycol in (("63", "fwd_ret_63"), ("21", "fwd_ret_21")):
            ex_col = "fwd_excess_" + h
            if info is None:
                rec[ycol] = np.nan
                rec[ex_col] = np.nan
                continue
            xi = info[f"exit{h}_idx"]
            if xi is None:
                n_window_unavailable[h] += 1
                rec[ycol] = np.nan
                rec[ex_col] = np.nan
                continue
            exit_date = pd.Timestamp(s_dates[xi])
            rec[f"exit{h}_date"] = exit_date
            if bar is None or entry_px is None or exit_date not in bar:
                n_missing_bar[h] += 1
                rec[ycol] = np.nan
                rec[ex_col] = np.nan
                continue
            stock_ret = bar[exit_date][1] / entry_px[0] - 1.0
            spy_ret = info[f"spy_fwd{h}"]
            rec[ycol] = stock_ret
            rec[ex_col] = stock_ret - spy_ret
        out_rows.append(rec)

    out = pd.DataFrame(out_rows)
    # PIT hard assertions on the emitted frame
    ok = out["decision_date"].notna()
    qend = out.loc[ok, "quarter"].map(lambda q: pd.Period(q, freq="Q").end_time.normalize())
    if not (out.loc[ok, "decision_date"] >= qend + pd.Timedelta(days=PIT_LAG_DAYS)).all():
        raise AssertionError("PIT violation: decision_date < quarter_end + 45d")
    if not (out.loc[ok, "entry_date"] > out.loc[ok, "decision_date"]).all():
        raise AssertionError("PIT violation: entry not strictly after decision_date")

    meta = {
        "rows_without_decision_date": n_no_decision,
        "rows_missing_stock_bar": n_missing_bar,
        "rows_forward_window_unavailable": n_window_unavailable,
        "n_decision_dates": int(ok.sum()),
        "quarters_dropped_no_decision": sorted(
            [q for q, v in qinfo.items() if v is None]
        ),
    }
    return out, meta


# ---------------------------------------------------------------- inference
def _pair_matrices(panel: pd.DataFrame, feature: str, ycol: str) -> tuple[list, np.ndarray, np.ndarray]:
    """Cross-quarter matrices: rows = feature quarter i, cols = outcome quarter j.

    IC[i, j]       Spearman(feature at quarter i, outcome at quarter j)
    SP[i, j]       top-quintile minus bottom-quintile forward excess, features
                   ranked at quarter i, outcomes measured at quarter j

    The diagonal (i == j) is the point-in-time, correctly aligned statistic.
    Off-diagonals are the circular-shift null: shifting outcome quarters
    relative to feature quarters preserves each series' autocorrelation while
    breaking the feature->return pairing (DH1 precedent: autocorrelation-
    preserving circular shifts). Rolling the already-collapsed IC series
    against itself would be degenerate (the mean is shift-invariant).
    """
    qs = sorted(panel["quarter"].unique())
    F: dict[str, pd.Series] = {}
    R: dict[str, pd.Series] = {}
    for q in qs:
        g = panel[panel["quarter"] == q]
        f = g.dropna(subset=[feature]).set_index("stock")[feature]
        r = g.dropna(subset=[ycol]).set_index("stock")[ycol]
        if len(f) >= MIN_STOCKS_PER_Q and f.nunique() >= 2:
            F[q] = f
        if len(r) >= MIN_STOCKS_PER_Q:
            R[q] = r
    quarters = sorted(set(F) & set(R))
    n = len(quarters)
    ic = np.full((n, n), np.nan)
    sp = np.full((n, n), np.nan)
    for i, qi in enumerate(quarters):
        f = F[qi]
        for j, qj in enumerate(quarters):
            r = R[qj]
            idx = f.index.intersection(r.index)
            if len(idx) < MIN_STOCKS_PER_Q:
                continue
            a = f.reindex(idx).to_numpy(dtype=float)
            b = r.reindex(idx).to_numpy(dtype=float)
            ra = stats.rankdata(a)
            rb = stats.rankdata(b)
            if ra.std() > 0 and rb.std() > 0:
                ic[i, j] = float(np.corrcoef(ra, rb)[0, 1])
            k = len(idx) // 5
            if k >= 1:
                order = np.argsort(a, kind="mergesort")
                sp[i, j] = float(b[order[-k:]].mean() - b[order[:k]].mean())
    return quarters, ic, sp


def summarize_pairs(mat: np.ndarray, label: str) -> dict:
    """Diagonal statistic + circular-shift null over outcome-quarter offsets."""
    n = mat.shape[0]
    if n < 3:
        return {"label": label, "n_quarters": n, "note": "insufficient quarters"}
    shift_means = np.array(
        [np.nanmean([mat[i, (i + k) % n] for i in range(n)]) for k in range(n)]
    )
    if not np.isfinite(shift_means[0]):
        return {"label": label, "n_quarters": n, "note": "diagonal statistic undefined"}
    obs = float(shift_means[0])
    diag = np.diag(mat)
    t = float(obs / (np.nanstd(diag, ddof=1) / np.sqrt(n)))
    # exact p over ALL n circular offsets (k=0 is the identity), two-sided
    p_exact = float(np.sum(np.abs(shift_means) >= abs(obs) - 1e-15) / n)
    rng = np.random.default_rng(SEED)
    offsets = rng.integers(1, n, size=N_SHIFTS)  # nonzero offsets only
    null = shift_means[offsets]
    p_shift = float((1 + np.sum(np.abs(null) >= abs(obs) - 1e-15)) / (N_SHIFTS + 1))
    n_pos = int(np.sum(diag > 0))
    n_neg = int(np.sum(diag < 0))
    p_sign = float(stats.binomtest(n_pos, n_pos + n_neg, 0.5).pvalue)
    return {
        "label": label,
        "n_quarters": n,
        "mean": obs,
        "t_stat": t,
        "p_shift999": p_shift,
        "p_exact_circular": p_exact,
        "p_sign_binom": p_sign,
        "n_distinct_nonzero_shifts": n - 1,
        "min_attainable_p_exact": 1.0 / n,
        "shift_means": [float(v) for v in shift_means],
        "null_mean": float(null.mean()),
        "null_sd": float(null.std(ddof=1)),
        "null_p2_5": float(np.quantile(null, 0.025)),
        "null_p97_5": float(np.quantile(null, 0.975)),
        "quarter_diagonal": {str(q): float(v) for q, v in zip(
            [f"q{i}" for i in range(n)], diag)},
    }


def run_inference(panel: pd.DataFrame) -> dict:
    results = {"ic": {}, "quintile_spread": {}}
    for feature in FEATURES:
        results["ic"][feature] = {}
        results["quintile_spread"][feature] = {}
        for hname, ycol in HORIZONS.items():
            quarters, ic_mat, sp_mat = _pair_matrices(panel, feature, ycol)
            ic_diag = {quarters[i]: float(ic_mat[i, i]) for i in range(len(quarters))
                       if np.isfinite(ic_mat[i, i])}
            sp_diag = {quarters[i]: float(sp_mat[i, i]) for i in range(len(quarters))
                       if np.isfinite(sp_mat[i, i])}
            s_ic = summarize_pairs(ic_mat, f"IC {feature} vs {ycol}")
            s_sp = summarize_pairs(sp_mat, f"quintile spread {feature} vs {ycol}")
            s_ic["ic_series"] = ic_diag
            s_sp["spread_series"] = sp_diag
            results["ic"][feature][hname] = s_ic
            results["quintile_spread"][feature][hname] = s_sp
    return results


# ---------------------------------------------------------------- main
def build_all(use_continuity_filter: bool = True) -> tuple[pd.DataFrame, dict]:
    raw = load_13f()
    panel = load_panel_symbols()
    feat, feat_meta = build_features(raw, panel, use_continuity_filter=use_continuity_filter)
    sessions = load_sessions()
    out, fwd_meta = attach_forward(feat, sessions)
    meta = {**feat_meta, **{f"fwd_{k}": v for k, v in fwd_meta.items()}}
    return out, meta


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="DH13F feature builder")
    ap.add_argument("--no-continuity-filter", action="store_true",
                    help="keep share observations that jump discontinuously")
    ap.add_argument("--csv-name", default="institutional_features.csv")
    ap.add_argument("--json-name", default="ic_results.json")
    ap.add_argument("--inference-only", action="store_true",
                    help="reuse an existing features CSV (and its JSON meta) "
                         "instead of rebuilding features")
    args = ap.parse_args(argv)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = RESULTS_DIR / args.json_name
    if args.inference_only:
        csv_path = OUT_DIR / args.csv_name
        panel = pd.read_csv(csv_path)
        old = json.loads(json_path.read_text(encoding="utf-8")) if json_path.exists() else {}
        meta = old.get("meta", {})
        digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()
        continuity = old.get("continuity_filter", True)
    else:
        panel, meta = build_all(use_continuity_filter=not args.no_continuity_filter)
        csv_path = OUT_DIR / args.csv_name
        panel.to_csv(csv_path, index=False, date_format="%Y-%m-%d")
        digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()
        continuity = not args.no_continuity_filter

    results = run_inference(panel)
    results["meta"] = meta
    results["seed"] = SEED
    results["n_shifts"] = N_SHIFTS
    results["continuity_filter"] = continuity
    results["csv_sha256"] = digest
    json_path.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")

    print(f"wrote {csv_path} ({len(panel)} rows) sha256={digest[:16]}")
    print("\n=== coverage ===")
    for k, v in meta.items():
        print(f"  {k}: {v}")

    for hname, ycol in HORIZONS.items():
        print(f"\n=== Spearman IC vs {ycol} ({FWD_SESSIONS if hname=='63' else ROBUST_SESSIONS}d excess) ===")
        print(f"{'feature':<18}{'n_q':>4}{'meanIC':>9}{'t':>7}{'p999':>8}{'p_ex':>8}")
        for f in FEATURES:
            s = results["ic"][f][hname]
            if "mean" not in s:
                print(f"{f:<18}{s['n_quarters']:>4}  (insufficient)")
                continue
            print(
                f"{f:<18}{s['n_quarters']:>4}{s['mean']:>9.4f}{s['t_stat']:>7.2f}"
                f"{s['p_shift999']:>8.3f}{s['p_exact_circular']:>8.3f}"
            )
        print(f"--- quintile (top20-bottom20) mean excess, {ycol} ---")
        print(f"{'feature':<18}{'n_q':>4}{'spread':>9}{'t':>7}{'p999':>8}{'p_ex':>8}")
        for f in FEATURES:
            s = results["quintile_spread"][f][hname]
            if "mean" not in s:
                print(f"{f:<18}{s['n_quarters']:>4}  (insufficient)")
                continue
            print(
                f"{f:<18}{s['n_quarters']:>4}{s['mean']:>9.4f}{s['t_stat']:>7.2f}"
                f"{s['p_shift999']:>8.3f}{s['p_exact_circular']:>8.3f}"
            )


if __name__ == "__main__":
    main()
