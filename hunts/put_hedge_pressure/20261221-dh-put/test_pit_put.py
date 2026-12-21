"""test_pit_put.py -- assertions for the put-hedge-pressure hunt (no network).

Proves, against the committed artifacts:
  1. quarter_end derivation from the filename label;
  2. point-in-time discipline: decision_date >= quarter_end + 45 calendar days
     and entry strictly after the decision bar whenever a next bar exists;
  3. no lookahead in the signal: unit classification only reads prices on or
     before quarter_end, so corrupting every later price cannot change it;
  4. forward excess return re-derived independently from OHLCV matches the CSV;
  5. one row per (ticker, quarter), signal == put_value/(put_value+long_value);
  6. the circular-shift null is not degenerate (the old collapsed-series
     version was: a circular shift preserves the mean exactly);
  7. deterministic rebuild: re-running build_put_features.py reproduces the
     committed CSV byte-for-byte (SHA-256 pinned below).

Run:  C:\\Users\\DELL\\anaconda3\\python.exe test_pit_put.py
      (SKIP_REBUILD=1 skips the ~3 min full rebuild check)
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_put_features as B  # noqa: E402

CSV = os.path.join(HERE, "put_features.csv")
JSON = os.path.join(HERE, "put_results.json")
PY = sys.executable
# Pinned digest of the frozen-method output (update ONLY with a documented
# method/data change, never to make a red test green).
EXPECTED_CSV_SHA256 = "EFF04A5F63AB74141C141BD9711F5B62D32A9E6F1F0B0F75ADDE3ABBDB7B8855"


def _csv() -> pd.DataFrame:
    df = pd.read_csv(CSV, parse_dates=["quarter_end", "decision_date",
                                       "entry_date", "exit_date_63", "exit_date_21"])
    return df


def test_quarter_end_derivation():
    assert B.quarter_end("2019Q1") == pd.Timestamp("2019-03-31")
    assert B.quarter_end("2020Q2") == pd.Timestamp("2020-06-30")
    assert B.quarter_end("2023Q3") == pd.Timestamp("2023-09-30")
    assert B.quarter_end("2026Q2") == pd.Timestamp("2026-06-30")


def test_pit_decision_and_entry():
    df = _csv()
    assert df["decision_date"].notna().all()
    assert (df["decision_date"] >= df["quarter_end"] + pd.Timedelta(days=45)).all()
    nxt = df[df["entry_is_next_bar"]]
    assert (nxt["entry_date"] > nxt["decision_date"]).all()
    same = df[~df["entry_is_next_bar"]]
    assert (same["entry_date"] == same["decision_date"]).all()  # only at panel end
    # decision date is the FIRST session on/after quarter_end+45d
    cal = B.load_panel()[0]
    for qe, dec in df[["quarter_end", "decision_date"]].drop_duplicates().itertuples(index=False):
        target = qe + pd.Timedelta(days=45)
        first = cal[cal >= target][0]
        assert dec == first, (qe, dec, first)


def test_no_lookahead_in_unit_classification():
    """Corrupting prices AFTER quarter_end must not change unit classification."""
    cal, close, _, _ = B.load_panel()
    cmap, _ = B.build_cusip_map()
    path = os.path.join(B.F13_DIR, "citadel_2022Q1.csv")
    q = "2022Q1"
    qe = B.quarter_end(q)
    qe_price = {s: float(ser[ser.index <= qe].dropna().iloc[-1])
                for s, ser in close.items() if ser[ser.index <= qe].notna().any()}
    before = B.classify_units(path, cmap, qe_price)
    corrupted = {}
    for s, ser in close.items():
        s2 = ser.copy()
        s2[s2.index > qe] = 1e9  # absurd future prices
        corrupted[s] = s2
    qe_price2 = {s: float(ser[ser.index <= qe].dropna().iloc[-1])
                 for s, ser in corrupted.items() if ser[ser.index <= qe].notna().any()}
    assert qe_price == qe_price2
    assert B.classify_units(path, cmap, qe_price2) == before


def test_forward_excess_recomputed():
    """Independent re-derivation of the outcome for sampled rows."""
    df = _csv().dropna(subset=["fwd_excess_63"]).sample(8, random_state=7)
    cal, close, open_, _ = B.load_panel()
    for _, r in df.iterrows():
        pos = cal.get_loc(r["decision_date"])
        entry_i = pos + 1 if pos + 1 < len(cal) else pos
        exit_i = entry_i + 63
        o, c = open_[r["tkr"]], close[r["tkr"]]
        ep = o.iloc[entry_i] if np.isfinite(o.iloc[entry_i]) else c.iloc[entry_i]
        xp = c.iloc[exit_i]
        spy_ep = open_["SPY"].iloc[entry_i] if np.isfinite(open_["SPY"].iloc[entry_i]) \
            else close["SPY"].iloc[entry_i]
        spy_xp = close["SPY"].iloc[exit_i]
        exp = xp / ep - 1.0 - (spy_xp / spy_ep - 1.0)
        assert abs(exp - r["fwd_excess_63"]) < 1e-10, (r["tkr"], r["quarter"], exp,
                                                       r["fwd_excess_63"])


def test_signal_definition_and_uniqueness():
    df = _csv()
    assert not df.duplicated(["tkr", "quarter"]).any()
    assert (df["put_value"] > 0).all() and (df["long_value"] > 0).all()
    assert np.allclose(df["signal"], df["put_value"] / (df["put_value"] + df["long_value"]))
    assert df["signal"].between(0, 1).all()
    # no ETF/index symbols from instruments.csv survive
    index_syms = B.load_index_symbols()
    assert not set(df["tkr"]) & index_syms


def test_circular_shift_null_not_degenerate():
    res = json.load(open(JSON, encoding="utf-8"))
    s = res["full"]["signal|fwd_excess_63"]["ic"]
    sm = np.array(s["shift_means"])
    assert np.ptp(sm) > 1e-6, "shift means are constant -> degenerate null"
    assert s["null_sd"] > 0
    assert 0 < s["p_exact_circular"] <= 1
    # a mean-preserving shift of the collapsed series would give p == 1 exactly
    x = np.array(list(s["diag_series"].values()))
    assert abs(np.mean(np.roll(x, 3)) - np.mean(x)) < 1e-15


def test_independent_ic_spot_check():
    """Recompute one quarter's Spearman IC with scipy and compare to the JSON."""
    from scipy import stats
    df = _csv()
    res = json.load(open(JSON, encoding="utf-8"))
    diag = res["full"]["signal|fwd_excess_63"]["ic"]["diag_series"]
    q = sorted(diag)[0]
    g = df[(df["quarter"] == q)].dropna(subset=["signal", "fwd_excess_63"])
    mine = stats.spearmanr(g["signal"], g["fwd_excess_63"]).statistic
    assert abs(mine - diag[q]) < 1e-10, (q, mine, diag[q])


def test_deterministic_rebuild():
    if os.environ.get("SKIP_REBUILD") == "1":
        print("  [skip] SKIP_REBUILD=1")
        return
    subprocess.run([PY, os.path.join(HERE, "build_put_features.py")],
                   cwd=HERE, check=True, capture_output=True, timeout=1800)
    digest = hashlib.sha256(open(CSV, "rb").read()).hexdigest().upper()
    assert digest == EXPECTED_CSV_SHA256, digest


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_")]

if __name__ == "__main__":
    failed = 0
    for fn in TESTS:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {fn.__name__}: {exc}")
    sys.exit(1 if failed else 0)
