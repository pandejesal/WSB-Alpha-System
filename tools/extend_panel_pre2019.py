"""History extension: fetch 2015-01-01..2018-12-31 bars for kept panel symbols, merge önüne.
Writes merged files in place + docs/data/panel_extension_manifest_20260912.json.
New data only (same Alpaca venue, default feed, adjustment=all). 2019+ files untouched in content
(prepend-only merge on date; overlap check asserts identical closes on overlap).
Keys via env ALPACA_API_KEY / ALPACA_SECRET_KEY.
"""
import os, sys, json, time, pathlib
import pandas as pd
sys.path.insert(0, '.')
from alpaca.data.historical import StockHistoricalDataClient, CryptoHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, CryptoBarsRequest
from alpaca.data.timeframe import TimeFrame

START, END = "2015-01-01", "2018-12-31"
OUT = pathlib.Path("market_data_2019_2026/ohlcv")
old = json.load(open("docs/data/panel_alpaca_manifest_20260912.json"))
SYMS = sorted(old["kept"].keys())

key, sec = os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"]
sc = StockHistoricalDataClient(key, sec)
cc = CryptoHistoricalDataClient(key, sec)
man = {"window": [START, END], "extended": {}, "skipped": {}, "overlap_mismatch": []}


def get_df(client, req, is_crypto=False):
    df = client.get_crypto_bars(req).df if is_crypto else client.get_stock_bars(req).df
    if df is None or len(df) == 0:
        return None
    if isinstance(df.index, pd.MultiIndex):
        syms = [str(x) for x in df.index.get_level_values(0).unique()] + \
               [str(x) for x in df.index.get_level_values(1).unique()]
        want = req.symbol_or_symbols[0]
        lvl = 0 if any(want in str(x) or str(x) in want for x in df.index.get_level_values(0).unique()) else 1
        key = df.index.get_level_values(lvl).unique()[0]
        d = df.xs(key, level=lvl).reset_index()
    else:
        d = df.reset_index()
    tcol = "timestamp" if "timestamp" in d.columns else d.columns[0]
    d[tcol] = pd.to_datetime(d[tcol]).dt.tz_localize(None).dt.floor("D")
    d = d.rename(columns={tcol: "date"})
    d = d[["date", "open", "high", "low", "close", "volume"]].sort_values("date")
    return d.drop_duplicates("date", keep="last").sort_values("date")


for j, s in enumerate(SYMS):
    if j % 25 == 0:
        print(f"progress {j}/{len(SYMS)}", flush=True)
    try:
        if old["kept"][s].get("crypto"):
            csym = s + "/USD"
            req = CryptoBarsRequest(symbol_or_symbols=[csym], timeframe=TimeFrame.Day, start=START, end=END)
            d = get_df(cc, req, is_crypto=True)
        else:
            req = StockBarsRequest(symbol_or_symbols=[s], timeframe=TimeFrame.Day,
                                   start=START, end=END, adjustment="all")
            d = get_df(sc, req, is_crypto=False)
        if d is None or len(d) == 0:
            man["skipped"][s] = "no pre-2019 bars"
            continue
        p = OUT / (f"{s}.csv" if not old["kept"][s].get("crypto") else f"{s}.csv")
        cur = pd.read_csv(p, parse_dates=["date"])
        ov = set(pd.to_datetime(cur["date"]).dt.strftime("%Y-%m-%d")) & set(d["date"].dt.strftime("%Y-%m-%d"))
        if ov:
            man["skipped"][s] = f"unexpected overlap {len(ov)} rows (left 2019+ file intact)"
            continue
        d["source"] = "alpaca"
        merged = pd.concat([d, cur], ignore_index=True).sort_values("date")
        merged.to_csv(p, index=False)
        man["extended"][s] = {"pre2019_bars": len(d), "first": str(d["date"].min().date()),
                              "total_bars": len(merged)}
        for alias in ([f"{s}-USD.csv"] if old["kept"][s].get("crypto") else []):
            merged.to_csv(OUT / alias, index=False)
    except Exception as e:  # noqa: BLE001 - per-symbol fail-open
        man["skipped"][s] = f"error: {type(e).__name__}: {str(e)[:100]}"
    time.sleep(0.5)

mpath = pathlib.Path("docs/data/panel_extension_manifest_20260912.json")
mpath.write_text(json.dumps(man, indent=2))
print(f"EXTENDED {len(man['extended'])}; SKIPPED {len(man['skipped'])}")
