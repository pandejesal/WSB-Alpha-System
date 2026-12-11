"""Build point-in-time PEAD event table from SEC FSDS (cycle219 prereg).

Streams each quarterly FSDS zip from SEC (one at a time, deleted after use),
keeps only panel-CIK 10-Q/10-K filings and EarningsPerShareDiluted rows, then
constructs first-filing-per-period events with seasonal SUE. Fail-closed:
missing CIK mappings are listed, amendments/restated values never used, and
the run aborts (exit 2, NOT_EVALUABLE_MISSING_PLUMBING) when coverage is thin.

Split handling (v1, documented deviation): instead of a full point-in-time
split-factor table, events whose EPS ratio vs the year-ago quarter is outside
[0.4, 2.5] (split-like discontinuity) are dropped. See build_summary.json.

Usage:
    python tools/build_pead_events.py [--quarters 2009Q1..2026Q3] [--out DIR]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import stream_upload_drive as sud

EXCLUDE_TICKERS = {"QQQ", "GLD", "TLT", "AGG", "SPY"}
EPS_TAG = "EarningsPerShareDiluted"


def load_panel_tickers() -> list[str]:
    uni = json.loads((ROOT / "config" / "universe.json").read_text(encoding="utf-8"))
    tickers: list[str] = []
    for key in ("tickers", "symbols", "universe"):
        val = uni.get(key)
        if isinstance(val, list):
            for item in val:
                if isinstance(item, str):
                    tickers.append(item.upper())
                elif isinstance(item, dict):
                    t = item.get("ticker") or item.get("symbol")
                    if t:
                        tickers.append(str(t).upper())
            break
    if not tickers and isinstance(uni, list):
        tickers = [str(x).upper() for x in uni if isinstance(x, str)]
    panel = sorted(set(tickers) - EXCLUDE_TICKERS)
    if not panel:
        raise ValueError("no panel tickers parsed from config/universe.json")
    return panel


def fetch_cik_map(session: requests.Session) -> dict[str, int]:
    r = session.get("https://www.sec.gov/files/company_tickers.json", headers=sud.SEC_UA, timeout=120)
    r.raise_for_status()
    raw = r.json()
    out: dict[str, int] = {}
    for entry in raw.values():
        out[str(entry["ticker"]).upper()] = int(entry["cik_str"])
    return out


def quarters_range(start: str, end: str) -> list[str]:
    def parse(q: str) -> tuple[int, int]:
        return int(q[:4]), int(q[-1])

    (y0, q0), (y1, q1) = parse(start), parse(end)
    out = []
    y, q = y0, q0
    while (y, q) <= (y1, q1):
        out.append(f"{y}q{q}")
        q += 1
        if q > 4:
            y, q = y + 1, 1
    return out


def process_quarter(session: requests.Session, quarter: str, panel_ciks: set[int],
                    filings: dict, eps_rows: list) -> None:
    url = f"https://www.sec.gov/files/dera/data/financial-statement-data-sets/{quarter}.zip"
    with tempfile.TemporaryDirectory() as td:
        zpath = Path(td) / "fsd.zip"
        sud.stream_to_temp(session, url, zpath, headers=sud.SEC_UA)
        with zipfile.ZipFile(zpath) as zf:
            names = set(zf.namelist())
            if "sub.txt" not in names or "num.txt" not in names:
                raise ValueError(f"{quarter}: unexpected zip contents {sorted(names)[:8]}")
            panel_adsh: dict[str, dict] = {}
            with zf.open("sub.txt") as fh:
                reader = csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace"), delimiter="\t")
                for row in reader:
                    try:
                        cik = int(row["cik"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    if cik not in panel_ciks or row.get("form") not in ("10-Q", "10-K"):
                        continue
                    panel_adsh[row["adsh"]] = row
            if panel_adsh:
                with zf.open("num.txt") as fh:
                    reader = csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace"), delimiter="\t")
                    for row in reader:
                        adsh = row.get("adsh")
                        if adsh not in panel_adsh or row.get("tag") != EPS_TAG:
                            continue
                        if row.get("qtrs") not in ("1", "4"):
                            continue
                        try:
                            value = float(row["value"])
                        except (KeyError, TypeError, ValueError):
                            continue
                        eps_rows.append({
                            "adsh": adsh, "ddate": row.get("ddate", ""),
                            "qtrs": row["qtrs"], "uom": row.get("uom", ""), "value": value,
                        })
            filings.update(panel_adsh)
    print(f"  {quarter}: panel filings cumulative={len(filings)} eps rows={len(eps_rows)}", flush=True)


def build_events(filings: dict, eps_rows: list, cik_to_ticker: dict[int, str]) -> pd.DataFrame:
    eps_by_key: dict[tuple, set[float]] = {}
    for r in eps_rows:
        eps_by_key.setdefault((r["adsh"], r["ddate"], r["qtrs"]), set()).add(r["value"])

    def eps_of(adsh: str, ddate: str, qtrs: str) -> float | None:
        vals = eps_by_key.get((adsh, ddate, qtrs))
        if not vals or len(vals) != 1:
            return None
        return next(iter(vals))

    first_filing: dict[tuple, dict] = {}
    for row in filings.values():
        key = (int(row["cik"]), row["period"])
        cur = first_filing.get(key)
        if cur is None or row.get("accepted", "") < cur.get("accepted", ""):
            first_filing[key] = row

    events: list[dict] = []
    by_cik_period: dict[tuple, dict] = {}
    for (cik, period), row in first_filing.items():
        eps = eps_of(row["adsh"], period, "1")
        if row["form"] == "10-K":
            annual = eps_of(row["adsh"], period, "4")
            quarters = []
            fy = row.get("fy", "")
            ok = annual is not None
            for fp in ("Q1", "Q2", "Q3"):
                qeps = None
                # find first filing for (cik, fy, fp) via period lookup below
                quarters.append((fp, qeps))
            eps_q4 = None
            if ok:
                # Q1..Q3 first-filing EPS by (fy, fp) match
                q_by_fp: dict[str, float] = {}
                for (c2, _p2), r2 in first_filing.items():
                    if c2 == cik and r2.get("fy") == fy and r2["form"] == "10-Q":
                        v = eps_of(r2["adsh"], r2["period"], "1")
                        if v is not None:
                            q_by_fp[r2.get("fp", "")] = v
                if all(q_by_fp.get(fp) is not None for fp in ("Q1", "Q2", "Q3")):
                    eps_q4 = annual - (q_by_fp["Q1"] + q_by_fp["Q2"] + q_by_fp["Q3"])
            eps = eps_q4
            kind = "Q4_from_10K"
        else:
            kind = "10Q"
        if eps is None:
            continue
        ev = {
            "cik": cik, "ticker": cik_to_ticker.get(cik, ""), "form": row["form"],
            "period_end": period, "accepted": row.get("accepted", ""),
            "accession": row["adsh"], "eps": float(eps), "kind": kind,
            "fy": row.get("fy", ""), "fp": row.get("fp", ""),
        }
        events.append(ev)
        by_cik_period[(cik, period)] = ev

    events.sort(key=lambda e: (e["cik"], e["accepted"]))
    out: list[dict] = []
    by_cik: dict[int, list[dict]] = {}
    for ev in events:
        by_cik.setdefault(ev["cik"], []).append(ev)
    dropped_discontinuity = 0
    for cik, evs in by_cik.items():
        evs.sort(key=lambda e: e["accepted"])
        diffs: list[float] = []
        for i, ev in enumerate(evs):
            sue = None
            if i >= 4:
                prev = evs[i - 4]
                gap_days = (pd.Timestamp(ev["period_end"]) - pd.Timestamp(prev["period_end"])).days
                if 300 <= gap_days <= 420:
                    d = ev["eps"] - prev["eps"]
                    # split-like discontinuity -> drop event (v1 rule, see docstring)
                    if prev["eps"] > 0 and not (0.4 <= (ev["eps"] / prev["eps"]) <= 2.5):
                        dropped_discontinuity += 1
                    else:
                        prior = [x for x in diffs[-8:] if x is not None]
                        if len(prior) >= 6 and float(np.std(prior, ddof=1)) > 0:
                            sue = float(d / np.std(prior, ddof=1))
                        diffs.append(float(d))
                    if prev["eps"] <= 0:
                        diffs.append(float(d))
                else:
                    diffs.append(None)  # type: ignore[arg-type]
            out.append({**ev, "sue": sue})
    df = pd.DataFrame(out)
    df.attrs["dropped_discontinuity"] = dropped_discontinuity
    return df


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quarters", default="2009Q1..2026Q3")
    ap.add_argument("--out", type=Path, default=ROOT / "hunts" / "pead_sue" / "20261211-h34-pead" / "results")
    args = ap.parse_args()

    start_q, end_q = args.quarters.split("..")
    tickers = load_panel_tickers()
    session = requests.Session()
    cik_map = fetch_cik_map(session)
    cik_to_ticker: dict[int, str] = {}
    missing = []
    for t in tickers:
        cik = cik_map.get(t)
        if cik is None:
            missing.append(t)
        else:
            cik_to_ticker[cik] = t
    panel_ciks = set(cik_to_ticker)
    print(f"panel tickers={len(tickers)} mapped={len(panel_ciks)} missing={missing}", flush=True)

    filings: dict[str, dict] = {}
    eps_rows: list[dict] = []
    for q in quarters_range(start_q.upper(), end_q.upper()):
        process_quarter(session, q, panel_ciks, filings, eps_rows)

    df = build_events(filings, eps_rows, cik_to_ticker)
    args.out.mkdir(parents=True, exist_ok=True)
    valid = df[df["sue"].notna()] if not df.empty else df
    payload = df.to_csv(index=False)
    (args.out / "event_table.csv").write_text(payload, encoding="utf-8")
    table_sha = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    cik_sha = hashlib.sha256(json.dumps(cik_to_ticker, sort_keys=True).encode()).hexdigest()
    summary = {
        "panel_tickers": len(tickers),
        "mapped_ciks": len(panel_ciks),
        "missing_tickers": missing,
        "filings_first_per_period": int(df.shape[0]) if not df.empty else 0,
        "events_with_sue": len(valid),
        "dropped_discontinuity": int(df.attrs.get("dropped_discontinuity", 0)),
        "event_table_sha256": table_sha,
        "cik_map_sha256": cik_sha,
        "split_handling": "v1 discontinuity-drop (ratio outside [0.4,2.5] vs year-ago EPS drops event); full PIT split-factor table is a documented deviation to resolve before ACCEPT",
        "quarters": args.quarters,
    }
    (args.out / "build_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    if len(valid) < 200:
        print("ABORT: NOT_EVALUABLE_MISSING_PLUMBING (fewer than 200 valid SUE events)")
        return 2
    print(f"OK: {len(valid)} valid events -> {args.out / 'event_table.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
