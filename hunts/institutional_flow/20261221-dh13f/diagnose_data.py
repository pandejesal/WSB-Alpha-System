"""Temporary data-quality diagnostics (run once; lives inside the hunt dir)."""
import glob
import os

import numpy as np
import pandas as pd

BASE = r"C:\Users\DELL\Documents\Default Project\WSB-Alpha-System-build"
D = os.path.join(BASE, "market_data_2019_2026", "institutions", "13f")
OH = os.path.join(BASE, "market_data_2019_2026", "ohlcv")

close = {}
for f in glob.glob(os.path.join(OH, "*.csv")):
    s = os.path.basename(f)[:-4].upper()
    if s in ("INSTRUMENTS", "MISSING"):
        continue
    close[s] = pd.read_csv(f, usecols=["date", "close"])

rows = []
for f in sorted(glob.glob(os.path.join(D, "*.csv"))):
    b = os.path.basename(f)[:-4]
    fund, q = b.rsplit("_", 1)
    x = pd.read_csv(f)
    x = x[(x["shares"] > 0) & (x["put_call"].isna()) & (x["ticker"].fillna("") != "")]
    x = x.assign(ticker=x["ticker"].fillna("").astype(str).str.upper())
    x = x[x["ticker"].isin(close)]
    if len(x) < 5:
        continue
    qend = pd.Period(q, freq="Q").end_time.normalize()
    imp = []
    for t, gp in x.groupby("ticker"):
        cl = close[t]
        cl = cl[pd.to_datetime(cl["date"]) <= qend]
        if cl.empty:
            continue
        c = cl["close"].iloc[-1]
        r = (gp["value_usd_thousands"] / gp["shares"]) / c
        imp.append(float(np.log10(r).median()))
    if len(imp) < 5:
        continue
    med = float(np.median(imp))
    unit = "dollars" if med > -1.5 else "thousands"
    rows.append((fund, q, round(med, 2), unit, len(imp)))

t = pd.DataFrame(rows, columns=["fund", "q", "med_log10", "unit", "n"])
print(t["unit"].value_counts().to_string())
border = t[(t["med_log10"] > -3.0) & (t["med_log10"] <= -1.5)]
print("borderline (-3, -1.5]:", len(border))
print(t.sort_values("med_log10").head(12).to_string())
print(t.sort_values("med_log10").tail(12).to_string())
print("\nfunds that switch units:")
for fund, g in t.groupby("fund"):
    if g["unit"].nunique() > 1:
        seq = " ".join(r.q + ":" + ("D" if r.unit == "dollars" else "T") for r in g.sort_values("q").itertuples())
        print(" ", fund, seq)

# --------------------------------------------------------------- continuity
long_rows = []
for f in sorted(glob.glob(os.path.join(D, "*.csv"))):
    b = os.path.basename(f)[:-4]
    fund, q = b.rsplit("_", 1)
    x = pd.read_csv(f)
    x = x[(x["shares"] > 0) & (x["put_call"].isna())]
    if x.empty:
        continue
    long_rows.append(
        pd.DataFrame({"fund": fund, "quarter": q, "cusip": x["cusip"], "shares": x["shares"]})
    )
long = pd.concat(long_rows, ignore_index=True)
long = long.groupby(["fund", "quarter", "cusip"], as_index=False)["shares"].sum()

flags_total = 0
pairs_total = 0
per_fund = []
for (fund, cusip), g in long.groupby(["fund", "cusip"]):
    g = g.sort_values("quarter").reset_index(drop=True)
    if len(g) < 3:
        continue
    sh = g["shares"].to_numpy()
    for i in range(1, len(g) - 1):
        neigh = [sh[i - 1], sh[i + 1]]
        med = np.median(neigh)
        if med <= 0:
            continue
        pairs_total += 1
        if sh[i] > 4 * med or sh[i] < 0.25 * med:
            flags_total += 1
            per_fund.append(fund)
print("\ncontinuity: flagged", flags_total, "of", pairs_total,
      "eligible (fund,cusip,quarter) =", round(100 * flags_total / max(pairs_total, 1), 1), "%")
pf = pd.Series(per_fund).value_counts()
print(pf.head(15).to_string())
