"""build_put_features.py — DH put-hedge-pressure features (LOCAL ONLY, no network).

Reads market_data_2019_2026/institutions/13f/*.csv + ohlcv/*.csv,
writes put_features.csv next to this script.

Method is FROZEN in FROZEN_METHOD.md (written before any result was computed).
No registry writes, no src/ edits.

Run:  C:\\Users\\DELL\\anaconda3\\python.exe build_put_features.py
"""
from __future__ import annotations

import glob
import os
import re
import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
F13_DIR = os.path.join(REPO, "market_data_2019_2026", "institutions", "13f")
OHLCV_DIR = os.path.join(REPO, "market_data_2019_2026", "ohlcv")
INSTRUMENTS = os.path.join(OHLCV_DIR, "instruments.csv")
OUT_CSV = os.path.join(HERE, "put_features.csv")

LAG_DAYS = 45
HOLD_LONG = 63
HOLD_SHORT = 21
MIN_STOCKS_PER_Q = 30

# --- frozen filters -------------------------------------------------------
# Warrant / preferred / unit / right share-class suffixes (dash suffix).
BAD_SUFFIX = re.compile(r"-(P|W|U|WS|WT|R|UW|CL|WD|PR|CV)([A-Z0-9]{0,3})$")
# Known ETF / index issuer names (name_of_issuer substring, uppercase).
ETF_NAME_HINTS = [
    "ETF", "TRUST", "SPDR", "ISHARES", "INVESCO", "SELECT SECTOR",
    "VANGUARD", "FUND", "INDEX", "ETN", "EXCHANGE TRADED",
    "UNITED STATES TREASURY", "NOTES", "DEPOSITARY", "TRANCHE",
]


def load_instruments() -> tuple[set[str], set[str]]:
    ins = pd.read_csv(INSTRUMENTS, dtype=str)
    index_syms = set(ins.loc[ins["kind"] == "INDEX", "symbol"].str.upper())
    eq_syms = set(ins.loc[ins["kind"] == "EQUITY", "symbol"].str.upper())
    return index_syms, eq_syms


def quarter_end(q: str) -> pd.Timestamp:
    """2019Q1 -> 2019-03-31 (filename quarter label = period end)."""
    year = int(q[:4])
    qn = int(q[-1])
    month = qn * 3
    if month == 12:
        return pd.Timestamp(year=year, month=12, day=31)
    return pd.Timestamp(year=year, month=month + 1, day=1) - pd.Timedelta(days=1)


def is_bad_ticker(t: str) -> bool:
    if not t:
        return True
    if BAD_SUFFIX.search(t):
        return True
    return False


def build_cusip_map(index_syms: set[str]) -> dict[str, str]:
    """CUSIP -> ticker using ONLY rows with non-empty ticker (frozen step 1)."""
    mapping: dict[str, str] = {}
    conflicts = 0
    for f in sorted(glob.glob(os.path.join(F13_DIR, "*.csv"))):
        df = pd.read_csv(f, dtype=str, keep_default_na=False)
        sub = df[df["ticker"].str.strip() != ""]
        for cusip, tkr in zip(sub["cusip"], sub["ticker"]):
            t = tkr.strip().upper()
            if t in index_syms or is_bad_ticker(t):
                continue
            if cusip in mapping and mapping[cusip] != t:
                conflicts += 1
                continue
            mapping.setdefault(cusip, t)
    print(f"cusip->ticker map: {len(mapping)} cusips ({conflicts} conflicts skipped)")
    return mapping


def load_ohlcv_calendar() -> tuple[pd.DatetimeIndex, pd.DataFrame]:
    """SPY session calendar + close panel (log returns for outcomes)."""
    files = sorted(glob.glob(os.path.join(OHLCV_DIR, "*.csv")))
    closes: dict[str, pd.Series] = {}
    for f in files:
        sym = os.path.splitext(os.path.basename(f))[0].upper()
        try:
            d = pd.read_csv(f, usecols=["date", "close"], parse_dates=["date"])
        except Exception:
            continue
        d = d.dropna().drop_duplicates("date").set_index("date")["close"]
        d = d[d > 0]
        if len(d) > 100:
            closes[sym] = d
    px = pd.DataFrame(closes).sort_index()
    cal = px.index[px["SPY"].notna()]  # equity session calendar (crypto weekends out)
    px = px.loc[cal]
    print(f"ohlcv panel: {px.shape[1]} symbols x {px.shape[0]} sessions "
          f"({px.index[0].date()} -> {px.index[-1].date()})")
    return cal, px


def scan_13f(cusip_map: dict[str, str], index_syms: set[str]) -> tuple[pd.DataFrame, dict]:
    rows = []
    stats = {
        "files": 0, "rows_all": 0, "rows_mapped": 0, "rows_kept": 0,
        "rows_put": 0, "rows_put_mapped": 0, "cusips_all": set(),
        "cusips_mapped": set(),
    }
    put_by_year: dict[str, int] = {}
    for f in sorted(glob.glob(os.path.join(F13_DIR, "*.csv"))):
        base = os.path.basename(f)[:-4]
        i = base.rfind("_")
        fund, qtr = base[:i], base[i + 1:]
        stats["files"] += 1
        df = pd.read_csv(f, dtype=str, keep_default_na=False)
        stats["rows_all"] += len(df)
        stats["cusips_all"].update(df["cusip"].tolist())
        df["value"] = pd.to_numeric(df["value_usd_thousands"], errors="coerce").fillna(0.0)
        df["ticker"] = df["ticker"].str.strip().str.upper()
        df["put_call"] = df["put_call"].str.strip().str.upper()
        mapped = df["cusip"].isin(cusip_map)
        stats["rows_mapped"] += int(mapped.sum())
        stats["cusips_mapped"].update(df.loc[mapped, "cusip"].tolist())
        df = df[mapped].copy()
        df["tkr"] = df["cusip"].map(cusip_map)
        # single-stock rows only: drop INDEX-mapped tickers, ETF-ish names,
        # and warrant/preferred/unit suffixes (frozen step 1)
        name_up = df["name_of_issuer"].str.upper()
        etf_name = name_up.apply(
            lambda s: any(h in s for h in ETF_NAME_HINTS) and len(s) < 120
        )
        keep = (
            ~df["tkr"].isin(index_syms)
            & ~df["tkr"].map(is_bad_ticker)
            & ~etf_name
            & (df["tkr"] != "")
        )
        df = df[keep]
        stats["rows_kept"] += len(df)
        df["is_put"] = df["put_call"] == "PUT"
        stats["rows_put"] += int(df["is_put"].sum())
        put_by_year[qtr[:4]] = put_by_year.get(qtr[:4], 0) + int(df["is_put"].sum())
        df["fund"] = fund
        df["qtr"] = qtr
        rows.append(df[["tkr", "fund", "qtr", "value", "is_put"]])
    out = pd.concat(rows, ignore_index=True)
    stats["put_by_year"] = put_by_year
    print(f"13f scan: files={stats['files']} rows_all={stats['rows_all']} "
          f"rows_mapped={stats['rows_mapped']} rows_kept={stats['rows_kept']} "
          f"rows_put={stats['rows_put']}")
    print(f"  mapped cusips {len(stats['cusips_mapped'])}/{len(stats['cusips_all'])} "
          f"({100*len(stats['cusips_mapped'])/max(1,len(stats['cusips_all'])):.1f}%)")
    print(f"  put rows by year: {dict(sorted(put_by_year.items()))}")
    return out, stats


def build_stock_quarters(df: pd.DataFrame, panel_syms: set[str]) -> pd.DataFrame:
    g = df.groupby(["tkr", "qtr"], sort=True)
    agg = g.apply(
        lambda x: pd.Series({
            "put_value": x.loc[x["is_put"], "value"].sum(),
            "long_value": x.loc[~x["is_put"], "value"].sum(),
            "n_funds_with_puts": x.loc[x["is_put"], "fund"].nunique(),
            "n_funds_total": x["fund"].nunique(),
        }),
        include_groups=False,
    ).reset_index()
    # panel intersection (frozen step 1)
    agg = agg[agg["tkr"].isin(panel_syms)].copy()
    ok = (agg["put_value"] > 0) & (agg["long_value"] > 0)
    agg = agg[ok].copy()
    agg["signal"] = agg["put_value"] / (agg["put_value"] + agg["long_value"])
    agg["quarter_end"] = agg["qtr"].map(quarter_end)
    print(f"stock-quarters with signal: {len(agg)} "
          f"({agg['tkr'].nunique()} distinct stocks, {agg['qtr'].nunique()} quarters)")
    return agg


def attach_outcomes(sq: pd.DataFrame, cal: pd.DatetimeIndex, px: pd.DataFrame) -> pd.DataFrame:
    """Point-in-time decision date + forward excess return vs SPY (frozen 3-4)."""
    cal_arr = cal.to_numpy()
    spy = px["SPY"]
    spy_log = np.log(spy / spy.shift(1))
    rows = []
    for _, r in sq.iterrows():
        qe = r["quarter_end"]
        target = qe + timedelta(days=LAG_DAYS)
        idx = cal_arr.searchsorted(np.datetime64(target))
        if idx >= len(cal_arr):
            continue
        dec = pd.Timestamp(cal_arr[idx])
        assert dec.to_pydatetime().date() >= (qe + timedelta(days=LAG_DAYS)).date(), \
            f"PIT violation {r['tkr']} {r['qtr']} {dec} < {qe}+45d"
        sym = r["tkr"]
        if sym not in px.columns:
            continue
        s = px[sym]
        # entry bar = bar after decision date if present, else decision bar
        pos = cal.get_loc(dec)
        entry_i = pos + 1 if pos + 1 < len(cal) else pos
        entry_is_next = entry_i != pos
        for hold in (HOLD_LONG, HOLD_SHORT):
            end_i = entry_i + hold
            if end_i >= len(cal):
                rows.append({**r.to_dict(), "decision_date": dec,
                             "fwd_excess_63" if hold == HOLD_LONG else "fwd_excess_21": np.nan})
                continue
            e0 = s.iloc[entry_i]
            e1 = s.iloc[end_i]
            sp0 = spy.iloc[entry_i]
            sp1 = spy.iloc[end_i]
            if not all(np.isfinite([e0, e1, sp0, sp1])):
                val = np.nan
            else:
                val = np.log(e1 / e0) - np.log(sp1 / sp0)
            key = "fwd_excess_63" if hold == HOLD_LONG else "fwd_excess_21"
            if entry_is_next:
                # decided at dec close, entered next open -> still point-in-time
                pass
            rows.append({**r.to_dict(), "decision_date": dec, key: val})
    out = pd.DataFrame(rows)
    # collapse duplicate rows (the nan/continue path appends once per hold)
    out = out.groupby(["tkr", "qtr"], as_index=False).agg({
        "put_value": "first", "long_value": "first",
        "n_funds_with_puts": "first", "n_funds_total": "first",
        "signal": "first", "quarter_end": "first", "decision_date": "first",
        "fwd_excess_63": "first", "fwd_excess_21": "first",
    })
    return out


def _rank(a: np.ndarray) -> np.ndarray:
    order = np.argsort(a, kind="mergesort")
    ranks = np.empty(len(a))
    sv = a[order]
    i = 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and sv[j + 1] == sv[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0
        i = j + 1
    return ranks


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra, rb = _rank(a), _rank(b)
    ra = ra - ra.mean()
    rb = rb - rb.mean()
    den = np.sqrt((ra ** 2).sum() * (rb ** 2).sum())
    if den == 0:
        return float("nan")
    return float((ra * rb).sum() / den)


def quarterly_ics(sq: pd.DataFrame, ycol: str) -> pd.DataFrame:
    out = []
    for q, g in sq.groupby("qtr"):
        g = g.dropna(subset=[ycol, "signal"])
        if len(g) < MIN_STOCKS_PER_Q:
            continue
        ic = _spearman(g["signal"].to_numpy(), g[ycol].to_numpy())
        top = g[g["signal"] >= g["signal"].quantile(2 / 3)][ycol].mean()
        bot = g[g["signal"] <= g["signal"].quantile(1 / 3)][ycol].mean()
        out.append({"qtr": q, "ic": ic, "n": len(g),
                    "top_minus_bot": top - bot,
                    "top": top, "bot": bot})
    return pd.DataFrame(out)


def circ_null(series: pd.Series, n_shifts: int = 999, seed: int = 20261221) -> tuple[float, float, float]:
    """Circular-shift null on a quarterly series (DH1 methodology)."""
    x = series.dropna().to_numpy(dtype=float)
    obs = float(np.mean(x))
    t_obs = obs / (np.std(x, ddof=1) / np.sqrt(len(x))) if len(x) > 1 else float("nan")
    rng = np.random.default_rng(seed)
    cnt = 0
    cnt_t = 0
    shifts = rng.integers(1, len(x), size=n_shifts)
    for s in shifts:
        xs = np.roll(x, int(s))
        m = xs.mean()
        if abs(m) >= abs(obs):
            cnt += 1
        t = m / (np.std(xs, ddof=1) / np.sqrt(len(xs)))
        if abs(t) >= abs(t_obs):
            cnt_t += 1
    return obs, t_obs, (cnt + 1) / (n_shifts + 1)


def main() -> int:
    index_syms, _ = load_instruments()
    cal, px = load_ohlcv_calendar()
    cusip_map = build_cusip_map(index_syms)
    raw, stats = scan_13f(cusip_map, index_syms)
    sq = build_stock_quarters(raw, set(px.columns))
    full = attach_outcomes(sq, cal, px)
    os.makedirs(HERE, exist_ok=True)
    full = full.sort_values(["qtr", "tkr"]).reset_index(drop=True)
    full.to_csv(OUT_CSV, index=False)
    print(f"wrote {OUT_CSV}: rows={len(full)} cols={list(full.columns)}")
    print(f"NaN rates: fwd63={full['fwd_excess_63'].isna().mean():.4f} "
          f"fwd21={full['fwd_excess_21'].isna().mean():.4f}")
    print(f"decision_date min={full['decision_date'].min().date()} "
          f"max={full['decision_date'].max().date()}")
    # PIT assertion (frozen step 3)
    assert (pd.to_datetime(full["decision_date"])
            >= pd.to_datetime(full["quarter_end"]) + pd.Timedelta(days=LAG_DAYS)).all()
    print("PIT assert OK: decision_date >= quarter_end + 45d for all rows")

    for ycol in ("fwd_excess_63", "fwd_excess_21"):
        ic_df = quarterly_ics(full, ycol)
        if ic_df.empty:
            print(f"{ycol}: no quarter with >= {MIN_STOCKS_PER_Q} stocks")
            continue
        m, t, p = circ_null(ic_df["ic"])
        ms, ts, ps = circ_null(ic_df["top_minus_bot"])
        print(f"\n== {ycol} | quarters={len(ic_df)} "
              f"n/quarter median={ic_df['n'].median():.0f} min={ic_df['n'].min()} "
              f"max={ic_df['n'].max()}")
        print(f"  mean IC={m:+.4f} t={t:+.2f} circ_p={p:.4f}")
        print(f"  mean top-bot={ms:+.5f} t={ts:+.2f} circ_p={ps:.4f}")
        # 2022+ restricted
        ic2 = ic_df[ic_df["qtr"] >= "2022Q1"]
        if len(ic2) >= 8:
            m2, t2, p2 = circ_null(ic2["ic"])
            ms2, ts2, ps2 = circ_null(ic2["top_minus_bot"])
            print(f"  [2022+ q={len(ic2)}] mean IC={m2:+.4f} t={t2:+.2f} circ_p={p2:.4f}"
                  f" | top-bot={ms2:+.5f} circ_p={ps2:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
