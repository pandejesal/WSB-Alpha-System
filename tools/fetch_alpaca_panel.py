"""Wider-universe build: fetch Alpaca (IEX, adjustment=all) daily bars 2019-01-01..2026-08-07.
Core 31 + BTC/ETH (re-fetch for single-venue consistency) + ~75 mid/small caps.
Keeps symbols with >=95% of SPY trading days AND first bar <= 2019-02-15.
Writes market_data_2019_2026/ohlcv/{T}.csv (date,open,high,low,close,volume,source).
Manifest: docs/data/panel_alpaca_manifest_20260912.json. NO secrets in outputs.
Keys via env ALPACA_API_KEY / ALPACA_SECRET_KEY.
"""
import os, sys, json, time, pathlib
import pandas as pd
sys.path.insert(0, '.')
from alpaca.data.historical import StockHistoricalDataClient, CryptoHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, CryptoBarsRequest
from alpaca.data.timeframe import TimeFrame

CORE = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA", "QQQ", "JPM", "V",
        "JNJ", "WMT", "MA", "PG", "UNH", "XOM", "HD", "DIS", "BAC", "CVX", "KO",
        "PEP", "COST", "AVGO", "LLY", "ABBV", "NKE", "CRM", "ORCL", "NFLX", "AMD", "SPY"]
MIDSMALL = ["ANF", "URBN", "AEO", "GPS", "M", "DBI", "CROX", "DECK", "SKX", "WWW",
            "GES", "BKE", "WING", "SHAK", "TXRH", "DPZ", "DRI", "EAT", "CAKE",
            "BJRI", "FAST", "GWW", "WSO", "SITE", "ROLL", "PNR", "DOV", "ITT",
            "MIDD", "KMT", "AOS", "LII", "CSL", "MANH", "EXLS", "FORM", "TER",
            "ENTG", "MKSI", "COHR", "LITE", "BOX", "DOCU", "TWLO", "DXC", "FIVN",
            "PEGA", "NEWR", "LOGM", "HALO", "UTHR", "NBIX", "IONS", "EXEL",
            "INCY", "ALKS", "PCRX", "SM", "MTDR", "PR", "MUR", "CVI", "PBF",
            "SEIC", "AMG", "EVR", "PJT", "HLI", "LAZ", "WETF", "WWE", "PLNT",
            "SCI", "YETI", "COLM", "GPRO", "SAVE", "JBLU", "ALK", "TRIP", "CCL",
            "NCLH", "AMC", "BB", "NOK"]
CRYPTO = ["BTC/USD", "ETH/USD"]
START, END = "2019-01-01", "2026-08-08"
OUT = pathlib.Path("market_data_2019_2026/ohlcv")

key, sec = os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"]
sc = StockHistoricalDataClient(key, sec)
cc = CryptoHistoricalDataClient(key, sec)

spy_ref = None
manifest = {"feed": "default (IEX-only lacks pre-2020-07 history, verified 0 rows for 2019; default returns full 2019+)",
            "adjustment": "all", "window": [START, END],
            "kept": {}, "excluded": {}, "core_refetched": []}


def fetch_stocks(syms):
    out = {}
    for j, s in enumerate(syms):
        if j % 20 == 0:
            print(f"progress {j}/{len(syms)} kept={len(out)}", flush=True)
        try:
            req = StockBarsRequest(symbol_or_symbols=[s], timeframe=TimeFrame.Day,
                                   start=START, end=END, adjustment="all")
            df = sc.get_stock_bars(req).df
            if df is None or len(df) == 0:
                manifest["excluded"][s] = "no bars returned"
                continue
            if isinstance(df.index, pd.MultiIndex):
                try:
                    d = df.xs(s, level="symbol")
                except KeyError:
                    d = df.xs(s, level=0)
                d = d.reset_index()
            else:
                d = df.reset_index()
            tcol = "timestamp" if "timestamp" in d.columns else d.columns[0]
            d[tcol] = pd.to_datetime(d[tcol]).dt.tz_localize(None)
            d = d.rename(columns={tcol: "date", "open": "open", "high": "high",
                                  "low": "low", "close": "close", "volume": "volume"})
            d = d[["date", "open", "high", "low", "close", "volume"]].sort_values("date")
            d["date"] = d["date"].dt.floor("D")  # date-only trading days (panel spec parity)
            d = d.drop_duplicates("date", keep="last").sort_values("date")
            d["source"] = "alpaca"
            out[s] = d
        except Exception as e:  # noqa: BLE001 - per-symbol fail-open into excluded list
            manifest["excluded"][s] = f"fetch error: {type(e).__name__}: {str(e)[:120]}"
        time.sleep(0.5)
    return out


eq = fetch_stocks(CORE + MIDSMALL)
spy_ref = eq.get("SPY")
if spy_ref is None:
    raise SystemExit("SPY fetch failed - abort, nothing written")
ref_dates = set(spy_ref["date"].dt.strftime("%Y-%m-%d"))
print("SPY bars:", len(spy_ref))

for s, d in eq.items():
    cov = len(set(d["date"].dt.strftime("%Y-%m-%d")) & ref_dates) / len(ref_dates)
    first = str(d["date"].min().date())
    ok = cov >= 0.95 and first <= "2019-02-15"
    dest = OUT / f"{s}.csv"
    if ok:
        d.to_csv(dest, index=False)
        manifest["kept"][s] = {"bars": len(d), "first": first,
                               "last": str(d["date"].max().date()),
                               "coverage_vs_spy": round(cov, 4)}
        if s in CORE:
            manifest["core_refetched"].append(s)
    else:
        manifest["excluded"][s] = f"coverage {cov:.3f} first {first}"

for csym in CRYPTO:
    try:
        req = CryptoBarsRequest(symbol_or_symbols=[csym], timeframe=TimeFrame.Day,
                                start=START, end=END)
        df = cc.get_crypto_bars(req).df.reset_index()
        tcol = "timestamp" if "timestamp" in df.columns else df.columns[0]
        df[tcol] = pd.to_datetime(df[tcol]).dt.tz_localize(None)
        df = df.rename(columns={tcol: "date"})
        df = df[["date", "open", "high", "low", "close", "volume"]].sort_values("date")
        df["date"] = df["date"].dt.floor("D")
        df = df.drop_duplicates("date", keep="last").sort_values("date")
        df["source"] = "alpaca"
        base = csym.replace("/USD", "")
        df.to_csv(OUT / f"{base}.csv", index=False)
        manifest["kept"][base] = {"bars": len(df), "first": str(df["date"].min().date()),
                                  "last": str(df["date"].max().date()), "crypto": True}
        # keep -USD alias files in sync for legacy loaders
        df.to_csv(OUT / f"{base}-USD.csv", index=False)
    except Exception as e:  # noqa: BLE001
        manifest["excluded"][csym] = f"crypto fetch error: {type(e).__name__}"
    time.sleep(1)

mpath = pathlib.Path("docs/data/panel_alpaca_manifest_20260912.json")
mpath.write_text(json.dumps(manifest, indent=2))
kept_eq = [s for s in manifest["kept"] if not manifest["kept"][s].get("crypto")]
print(f"KEPT {len(manifest['kept'])} (equities {len(kept_eq)} + crypto 2); EXCLUDED {len(manifest['excluded'])}")
print("excluded:", json.dumps(manifest["excluded"], indent=1)[:1500])
