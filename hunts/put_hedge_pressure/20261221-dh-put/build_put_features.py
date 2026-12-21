"""build_put_features.py -- DH put-hedge-pressure features (LOCAL ONLY, no network).

Reads market_data_2019_2026/institutions/13f/*.csv + ohlcv/*.csv and writes
put_features.csv next to this script.  Feature verification only: no strategy,
no registry writes, no src/ edits, nothing outside this hunt directory.

The method is FROZEN in FROZEN_METHOD.md (rev 2 written before any IC or
return statistic was computed).  Summary:

  * CUSIP -> ticker by majority vote over 13F rows that carry a non-empty
    ticker (ties: ticker ascending).  Intersect with the OHLCV panel.
  * Single-stock rows only: drop instruments.csv kind == INDEX tickers,
    ETF/index issuer names (word-boundary regex), and warrant / preferred /
    unit / right share-class tickers.
  * 13F value units are normalised per fund-quarter to USD thousands
    (filers switched from thousands to whole dollars around 2022Q4).
  * Per stock-quarter: put_value = sum of PUT rows, long_value = sum of
    non-put rows, signal = put_value / (put_value + long_value), requiring
    put_value > 0 and long_value > 0.
  * Point in time: decision_date = first session on/after quarter_end + 45
    calendar days (asserted).  Enter the next session's OPEN (fallback close),
    exit the close 63 (and 21) sessions later.  Outcome = stock simple return
    minus SPY simple return over the identical window.
  * Inference: per-quarter Spearman IC (>= 30 stocks), mean IC, t-stat, and an
    autocorrelation-preserving circular-shift null applied to the
    feature-quarter -> outcome-quarter PAIRING (999 seeded offsets + all n
    exact offsets).  Same null for the top-minus-bottom tercile spread.

Run:  C:\\Users\\DELL\\anaconda3\\python.exe build_put_features.py
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import timedelta

import numpy as np
import pandas as pd
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
F13_DIR = os.path.join(REPO, "market_data_2019_2026", "institutions", "13f")
OHLCV_DIR = os.path.join(REPO, "market_data_2019_2026", "ohlcv")
INSTRUMENTS = os.path.join(OHLCV_DIR, "instruments.csv")
OUT_CSV = os.path.join(HERE, "put_features.csv")
OUT_JSON = os.path.join(HERE, "put_results.json")

SEED = 20261221
N_SHIFTS = 999
LAG_DAYS = 45
HOLD_LONG = 63
HOLD_SHORT = 21
MIN_STOCKS_PER_Q = 30
BENCH = "SPY"

# --- frozen filters -------------------------------------------------------
# Warrant / preferred / unit / right share-class suffixes on the ticker.
BAD_SUFFIX = re.compile(r"-(P|W|U|WS|WT|R|UW|CL|WD|PR|CV|PA)([A-Z0-9]{0,3})$")
# Known ETF / index / fund issuer names.  WORD-BOUNDARY match on the issuer
# name: substring matching wrongly drops NETFLIX ("nETF lix") etc.
ETF_NAME_RE = re.compile(
    r"\b(?:ETF|ETFS|TRUST|SPDR|ISHARES|VANGUARD|FUND|FDS|INDEX|ETN|"
    r"SHARES|TREASURY|NOTES?|DEPOSITARY|TRANCHE|SELECT SECTOR|"
    r"EXCHANGE TRADED|INVESCO (?:QQQ|EXCHANGE|SERIES|INDEX))\b"
)
# value/shares vs quarter-end close: log10 ratio above this => whole dollars
UNIT_LOG_THRESHOLD = -1.5
MIN_UNIT_OBS = 5

FEATURES = ["signal", "put_value", "n_funds_with_puts"]
HORIZONS = {"63": "fwd_excess_63", "21": "fwd_excess_21"}


# ------------------------------------------------------------------ helpers
def quarter_end(q: str) -> pd.Timestamp:
    """'2019Q1' -> 2019-03-31 (filename quarter label = period end)."""
    year = int(q[:4])
    qn = int(q[-1])
    if qn not in (1, 2, 3, 4):
        raise ValueError(f"bad quarter label {q!r}")
    month = qn * 3
    start = pd.Timestamp(year=year, month=month, day=1)
    return start + pd.offsets.MonthEnd(0)


def is_bad_ticker(t: str) -> bool:
    return bool(t) and bool(BAD_SUFFIX.search(t))


def load_panel() -> tuple[pd.DatetimeIndex, dict[str, pd.Series],
                         dict[str, pd.Series], set[str]]:
    """SPY-session calendar, per-symbol close/open (NaN on missing), symbols."""
    closes: dict[str, pd.Series] = {}
    opens: dict[str, pd.Series] = {}
    for path in sorted(glob.glob(os.path.join(OHLCV_DIR, "*.csv"))):
        base = os.path.basename(path)
        if base in ("instruments.csv", "missing.csv"):
            continue
        sym = os.path.splitext(base)[0].upper()
        d = pd.read_csv(path, usecols=["date", "open", "close"], parse_dates=["date"])
        d = d.dropna(subset=["date"]).drop_duplicates("date").set_index("date").sort_index()
        d = d[d["close"] > 0]
        if len(d) < 100:
            continue
        closes[sym] = d["close"].astype(float)
        opens[sym] = d["open"].astype(float)
    cal = closes[BENCH].index
    for sym in closes:
        closes[sym] = closes[sym].reindex(cal)
        opens[sym] = opens[sym].reindex(cal)
    return cal, closes, opens, set(closes)


def load_index_symbols() -> set[str]:
    ins = pd.read_csv(INSTRUMENTS, dtype=str)
    return set(ins.loc[ins["kind"] == "INDEX", "symbol"].str.upper())


def build_cusip_map() -> tuple[dict[str, str], dict]:
    """CUSIP -> ticker, majority vote over rows with a non-empty ticker."""
    votes: dict[str, Counter] = defaultdict(Counter)
    for path in sorted(glob.glob(os.path.join(F13_DIR, "*.csv"))):
        d = pd.read_csv(path, dtype=str, keep_default_na=False,
                        usecols=["cusip", "ticker"])
        tk = d["ticker"].str.strip().str.upper()
        cs = d["cusip"].str.strip().str.upper()
        for c, t in zip(cs[tk != ""], tk[tk != ""]):
            votes[c][t] += 1
    cmap = {c: sorted(v.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
            for c, v in votes.items()}
    n_conflict = sum(1 for v in votes.values() if len(v) > 1)
    meta = {"cusips_with_ticker": len(cmap), "cusips_conflicting": n_conflict}
    return cmap, meta


def classify_units(path: str, cmap: dict[str, str],
                   qe_price: dict[str, float]) -> str | None:
    """'dollars' if value/shares ~= price (whole USD), 'thousands' if ~= price/1000."""
    d = pd.read_csv(path, dtype=str, keep_default_na=False,
                    usecols=["cusip", "value_usd_thousands", "shares"])
    v = pd.to_numeric(d["value_usd_thousands"], errors="coerce")
    s = pd.to_numeric(d["shares"], errors="coerce")
    t = d["cusip"].str.strip().str.upper().map(cmap)
    in_panel = t.isin(qe_price)
    logs = []
    for tt, vv, ss in zip(t[in_panel], v[in_panel], s[in_panel]):
        if not np.isfinite(vv) or not np.isfinite(ss) or ss <= 0 or vv <= 0:
            continue
        px = qe_price[tt]
        if np.isfinite(px) and px > 0:
            logs.append(np.log10((vv / ss) / px))
    if len(logs) < MIN_UNIT_OBS:
        return None
    return "dollars" if np.median(logs) > UNIT_LOG_THRESHOLD else "thousands"


def scan_13f(cmap: dict[str, str], index_syms: set[str], panel: set[str],
             close: dict[str, pd.Series]) -> tuple[pd.DataFrame, dict]:
    """Filtered single-stock rows with values normalised to USD thousands."""
    stats_ = Counter()
    put_by_year: Counter = Counter()
    files_by_year: Counter = Counter()
    rows: list[pd.DataFrame] = []
    paths = sorted(glob.glob(os.path.join(F13_DIR, "*.csv")))
    # quarter-end price per ticker (last close on/before quarter end), computed
    # once per quarter for unit classification
    qe_prices: dict[str, dict[str, float]] = {}
    for path in paths:
        _, q = os.path.basename(path)[:-4].rsplit("_", 1)
        if q in qe_prices:
            continue
        qe = quarter_end(q)
        px: dict[str, float] = {}
        for sym, ser in close.items():
            ser = ser[ser.index <= qe].dropna()
            if not ser.empty:
                px[sym] = float(ser.iloc[-1])
        qe_prices[q] = px
    # pass 1: unit classification per fund-quarter (deterministic file order)
    unit: dict[tuple[str, str], str | None] = {}
    for path in paths:
        fund, q = os.path.basename(path)[:-4].rsplit("_", 1)
        unit[(fund, q)] = classify_units(path, cmap, qe_prices[q])
    by_q: dict[str, Counter] = defaultdict(Counter)
    for (fund, q), u in unit.items():
        if u is not None:
            by_q[q][u] += 1
    fallback = {q: (c.most_common(1)[0][0] if c else "thousands") for q, c in by_q.items()}
    # pass 2: filter + normalise + collect
    for path in paths:
        fund, q = os.path.basename(path)[:-4].rsplit("_", 1)
        files_by_year[q[:4]] += 1
        d = pd.read_csv(path, dtype=str, keep_default_na=False)
        stats_["rows_all"] += len(d)
        d["value"] = pd.to_numeric(d["value_usd_thousands"], errors="coerce").fillna(0.0)
        d["tkr"] = d["cusip"].str.strip().str.upper().map(cmap)
        d["put_call"] = d["put_call"].str.strip().str.upper()
        d["name_up"] = d["name_of_issuer"].str.upper().str.strip()
        mapped = d["tkr"].notna()
        stats_["rows_mapped"] += int(mapped.sum())
        in_panel = mapped & d["tkr"].isin(panel)
        stats_["rows_in_panel"] += int(in_panel.sum())
        etf_name = d["name_up"].str.contains(ETF_NAME_RE, regex=True)
        is_index = d["tkr"].isin(index_syms)
        bad_tkr = d["tkr"].map(lambda t: is_bad_ticker(t) if isinstance(t, str) else False)
        keep = in_panel & ~etf_name & ~is_index & ~bad_tkr
        stats_["rows_kept"] += int(keep.sum())
        stats_["rows_dropped_etf_name"] += int((in_panel & etf_name).sum())
        stats_["rows_dropped_index"] += int((in_panel & is_index).sum())
        stats_["rows_dropped_bad_ticker"] += int((in_panel & bad_tkr).sum())
        u = unit[(fund, q)] or fallback.get(q, "thousands")
        scale = 0.001 if u == "dollars" else 1.0
        stats_[f"files_unit_{u}"] += 1
        sub = d.loc[keep, ["tkr", "value", "put_call"]].copy()
        sub["value"] = sub["value"] * scale
        sub["fund"] = fund
        sub["quarter"] = q
        sub["is_put"] = sub["put_call"] == "PUT"
        put_by_year[q[:4]] += int(sub["is_put"].sum())
        rows.append(sub)
    out = pd.concat(rows, ignore_index=True)
    meta = {
        "files": len(paths),
        "funds": out["fund"].nunique(),
        "quarters": out["quarter"].nunique(),
        "quarter_min": out["quarter"].min(),
        "quarter_max": out["quarter"].max(),
        "rows_all": int(stats_["rows_all"]),
        "rows_mapped_to_ticker": int(stats_["rows_mapped"]),
        "rows_mapped_in_panel": int(stats_["rows_in_panel"]),
        "rows_kept": int(stats_["rows_kept"]),
        "rows_dropped_etf_name": int(stats_["rows_dropped_etf_name"]),
        "rows_dropped_index_ticker": int(stats_["rows_dropped_index"]),
        "rows_dropped_bad_ticker": int(stats_["rows_dropped_bad_ticker"]),
        "put_rows_kept": int(out["is_put"].sum()),
        "put_rows_by_year": dict(sorted(put_by_year.items())),
        "files_by_year": dict(sorted(files_by_year.items())),
        "files_unit_dollars": int(stats_["files_unit_dollars"]),
        "files_unit_thousands": int(stats_["files_unit_thousands"]),
    }
    return out, meta


def aggregate(raw: pd.DataFrame) -> pd.DataFrame:
    """One row per (ticker, quarter) with the frozen put-pressure features."""
    work = raw.assign(
        put_val=raw["value"].where(raw["is_put"], 0.0),
        long_val=raw["value"].where(~raw["is_put"], 0.0),
        put_fund=raw["fund"].where(raw["is_put"]),
        put_row=raw["is_put"].astype(int),
        long_row=(~raw["is_put"]).astype(int),
    )
    agg = work.groupby(["tkr", "quarter"], sort=True).agg(
        put_value=("put_val", "sum"),
        long_value=("long_val", "sum"),
        n_funds_with_puts=("put_fund", "nunique"),
        n_funds_total=("fund", "nunique"),
        n_put_rows=("put_row", "sum"),
        n_long_rows=("long_row", "sum"),
    ).reset_index()
    agg = agg[(agg["put_value"] > 0) & (agg["long_value"] > 0)].copy()
    agg["signal"] = agg["put_value"] / (agg["put_value"] + agg["long_value"])
    agg["quarter_end"] = agg["quarter"].map(quarter_end)
    return agg.sort_values(["quarter", "tkr"]).reset_index(drop=True)


def decision_index(cal: pd.DatetimeIndex, qe: pd.Timestamp) -> int | None:
    target = np.datetime64((qe + timedelta(days=LAG_DAYS)).normalize())
    i = int(cal.to_numpy().searchsorted(target))
    return i if i < len(cal) else None


def attach_outcomes(sq: pd.DataFrame, cal: pd.DatetimeIndex,
                    close: dict[str, pd.Series], open_: dict[str, pd.Series]) -> pd.DataFrame:
    """PIT decision date + forward excess return vs SPY (frozen steps 3-4)."""
    spy_c, spy_o = close[BENCH], open_[BENCH]
    out = sq.copy()
    dec_i = {}
    for q, qe in sq[["quarter", "quarter_end"]].drop_duplicates().itertuples(index=False):
        i = decision_index(cal, qe)
        dec_i[q] = i
        if i is not None:
            dec = cal[i]
            assert dec >= qe + pd.Timedelta(days=LAG_DAYS), \
                f"PIT violation: {q} decision {dec.date()} < quarter_end+45d"
    out["decision_date"] = out["quarter"].map(lambda q: cal[dec_i[q]] if dec_i[q] is not None else pd.NaT)

    for h in (HOLD_LONG, HOLD_SHORT):
        out[f"fwd_excess_{h}"] = np.nan
        out[f"exit_date_{h}"] = pd.NaT
    out["entry_date"] = pd.NaT
    out["entry_is_next_bar"] = False
    for q, idx in dec_i.items():
        if idx is None:
            continue
        pos = idx
        if pos + 1 < len(cal):
            entry_i = pos + 1
        else:
            entry_i = pos
        rows = out.index[out["quarter"] == q]
        out.loc[rows, "entry_date"] = cal[entry_i]
        out.loc[rows, "entry_is_next_bar"] = entry_i > pos
        for h in (HOLD_LONG, HOLD_SHORT):
            exit_i = entry_i + h
            if exit_i >= len(cal):
                continue
            out.loc[rows, f"exit_date_{h}"] = cal[exit_i]
            spy_e = spy_o.iloc[entry_i] if np.isfinite(spy_o.iloc[entry_i]) else spy_c.iloc[entry_i]
            spy_x = spy_c.iloc[exit_i]
            if not (np.isfinite(spy_e) and np.isfinite(spy_x) and spy_e > 0):
                continue
            spy_ret = spy_x / spy_e - 1.0
            for r in rows:
                sym = out.at[r, "tkr"]
                if sym not in close:
                    continue
                o, c = open_[sym], close[sym]
                entry_px = o.iloc[entry_i] if np.isfinite(o.iloc[entry_i]) else c.iloc[entry_i]
                exit_px = c.iloc[exit_i]
                if np.isfinite(entry_px) and np.isfinite(exit_px) and entry_px > 0:
                    out.at[r, f"fwd_excess_{h}"] = exit_px / entry_px - 1.0 - spy_ret
    ok = out["entry_date"].notna() & out["decision_date"].notna()
    assert (out.loc[ok, "entry_date"] >= out.loc[ok, "decision_date"]).all(), \
        "entry before decision"
    assert (out.loc[ok & out["entry_is_next_bar"], "entry_date"]
            > out.loc[ok & out["entry_is_next_bar"], "decision_date"]).all(), \
        "next-bar entry not strictly after decision"
    return out


# ---------------------------------------------------------------- inference
def _rank(a: np.ndarray) -> np.ndarray:
    return stats.rankdata(a)


def pair_matrices(panel: pd.DataFrame, feature: str, ycol: str
                  ) -> tuple[list[str], np.ndarray, np.ndarray, dict[str, int]]:
    """IC[i,j] / spread[i,j] = feature at quarter i vs outcome measured at quarter j.

    The diagonal is the correctly aligned PIT statistic; off-diagonals are the
    circular-shift null (outcome quarters shifted relative to feature quarters).
    """
    qs = sorted(panel["quarter"].unique())
    F, R = {}, {}
    for q in qs:
        g = panel[panel["quarter"] == q]
        f = g.dropna(subset=[feature]).set_index("tkr")[feature]
        r = g.dropna(subset=[ycol]).set_index("tkr")[ycol]
        if len(f) >= MIN_STOCKS_PER_Q and f.nunique() >= 2:
            F[q] = f
        if len(r) >= MIN_STOCKS_PER_Q:
            R[q] = r
    quarters = sorted(set(F) & set(R))
    n = len(quarters)
    ic = np.full((n, n), np.nan)
    sp = np.full((n, n), np.nan)
    n_by_q: dict[str, int] = {}
    for i, qi in enumerate(quarters):
        f = F[qi]
        for j, qj in enumerate(quarters):
            r = R[qj]
            idx = f.index.intersection(r.index)
            if i == j:
                n_by_q[str(qi)] = int(len(idx))
            if len(idx) < MIN_STOCKS_PER_Q:
                continue
            a = f.reindex(idx).to_numpy(dtype=float)
            b = r.reindex(idx).to_numpy(dtype=float)
            ra, rb = _rank(a), _rank(b)
            if ra.std() > 0 and rb.std() > 0:
                ic[i, j] = float(np.corrcoef(ra, rb)[0, 1])
            q1, q2 = np.quantile(a, 1 / 3), np.quantile(a, 2 / 3)
            top = b[a >= q2]
            bot = b[a <= q1]
            if len(top) and len(bot):
                sp[i, j] = float(top.mean() - bot.mean())
    return quarters, ic, sp, n_by_q


def summarize(mat: np.ndarray, quarters: list[str] | None = None) -> dict:
    n = mat.shape[0]
    if n < 3:
        return {"n_quarters": n, "note": "insufficient quarters"}
    shift_means = np.array([np.nanmean([mat[i, (i + k) % n] for i in range(n)])
                            for k in range(n)])
    if not np.isfinite(shift_means[0]):
        return {"n_quarters": n, "note": "diagonal statistic undefined"}
    obs = float(shift_means[0])
    diag = np.diag(mat)
    t = float(obs / (np.nanstd(diag, ddof=1) / np.sqrt(n)))
    p_exact = float(np.sum(np.abs(shift_means) >= abs(obs) - 1e-15) / n)
    rng = np.random.default_rng(SEED)
    offsets = rng.integers(1, n, size=N_SHIFTS)
    null = shift_means[offsets]
    p_shift = float((1 + np.sum(np.abs(null) >= abs(obs) - 1e-15)) / (N_SHIFTS + 1))
    n_pos = int(np.sum(diag > 0))
    n_neg = int(np.sum(diag < 0))
    p_sign = float(stats.binomtest(n_pos, n_pos + n_neg, 0.5).pvalue) if n_pos + n_neg else float("nan")
    labels = quarters if quarters is not None else [str(i) for i in range(n)]
    return {
        "n_quarters": n, "mean": obs, "t_stat": t,
        "p_shift999": p_shift, "p_exact_circular": p_exact,
        "p_sign_binom": p_sign, "n_pos": n_pos, "n_neg": n_neg,
        "min_attainable_p_exact": 1.0 / n,
        "null_mean": float(null.mean()), "null_sd": float(null.std(ddof=1)),
        "shift_means": [float(v) for v in shift_means],
        "diag_series": {str(q): float(v) for q, v in zip(labels, diag)},
    }


def run_inference(panel: pd.DataFrame, tag: str = "") -> dict:
    res = {}
    for feat in FEATURES:
        for hname, ycol in HORIZONS.items():
            quarters, ic, sp, n_by_q = pair_matrices(panel, feat, ycol)
            res[f"{feat}|{ycol}"] = {
                "feature": feat, "outcome": ycol, "tag": tag,
                "quarters": [str(q) for q in quarters],
                "stocks_per_quarter": n_by_q,
                "ic": summarize(ic, quarters), "tercile_spread": summarize(sp, quarters),
            }
    return res


def _fmt(s: dict) -> str:
    if "mean" not in s:
        return f"{s['n_quarters']:>3}  (insufficient)"
    return (f"{s['n_quarters']:>3}{s['mean']:>+10.4f}{s['t_stat']:>8.2f}"
            f"{s['p_shift999']:>9.3f}{s['p_exact_circular']:>9.3f}")


def main() -> int:
    cal, close, open_, panel = load_panel()
    index_syms = load_index_symbols()
    cmap, map_meta = build_cusip_map()
    raw, meta = scan_13f(cmap, index_syms, panel, close)
    sq = aggregate(raw)
    full = attach_outcomes(sq, cal, close, open_)
    full = full.sort_values(["quarter", "tkr"]).reset_index(drop=True)
    full.to_csv(OUT_CSV, index=False, date_format="%Y-%m-%d")
    csv_sha256 = hashlib.sha256(open(OUT_CSV, "rb").read()).hexdigest()

    results = {
        "meta": {**map_meta, **meta,
                 "panel_symbols": len(panel),
                 "mapped_cusips_in_panel": len({t for t in cmap.values() if t in panel}),
                 "stock_quarters": int(len(full)),
                 "distinct_stocks": int(full["tkr"].nunique()),
                 "quarters_with_signal": int(full["quarter"].nunique()),
                 "rows_fwd63": int(full["fwd_excess_63"].notna().sum()),
                 "rows_fwd21": int(full["fwd_excess_21"].notna().sum()),
                 "decision_min": str(full["decision_date"].min().date()),
                 "decision_max": str(full["decision_date"].max().date())},
        "seed": SEED, "n_shifts": N_SHIFTS,
        "csv_sha256": csv_sha256,
        "full": run_inference(full),
        "since_2022": run_inference(full[full["quarter"] >= "2022Q1"], tag="2022+"),
    }
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2, default=str)

    print(f"wrote {OUT_CSV} rows={len(full)}")
    print("coverage:", json.dumps(results["meta"], default=str))
    for tag, block in (("ALL", results["full"]), ("2022+", results["since_2022"])):
        print(f"\n=== {tag} ===")
        print(f"{'feature|outcome':<34}{'n_q':>3}{'mean':>10}{'t':>8}{'p999':>9}{'p_exact':>9}")
        for k, v in block.items():
            print(f"{k:<34}{_fmt(v['ic'])}")
        print("--- tercile spread ---")
        for k, v in block.items():
            print(f"{k:<34}{_fmt(v['tercile_spread'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
