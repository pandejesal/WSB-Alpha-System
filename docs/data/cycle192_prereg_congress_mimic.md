# Pre-registration: congress_mimic_top10 (NEW FAMILY — congressional filings signal)
Cycle: 192
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. First
signal from OUTSIDE price/volume/sentiment: House/Senate Periodic Transaction
Reports (data/h4_raw/_main_tx.csv, 39k rows, 3k tickers). Venue rule intact:
signal is a local filings file (like the sentiment CSV precedent); ALL prices
Alpaca; no OHLCV mixing.
Data cleaning (frozen, disclosed — file has dirty rows, e.g. tx year 4190):
  keep rows with ticker in 106-panel AND tx_type_norm in (purchase, sale_full)
  AND notify_date_iso in [2019-01-01, 2026-08-07] (valid parse required);
  drop everything else (counts printed). Ticker form must match panel files
  exactly (BRK.B-style dots have no panel file -> dropped by panel membership).
Tradability (frozen, the whole game): signal may use ONLY notify_date_iso
  (public disclosure date), NEVER tx_date_iso (private trade date). A
  transaction known 2026-08-07.
Rule (frozen): each month-end m, for each panel ticker: pressure =
  sum(amount_min_usd of purchases with notify in (m-90d, m]) -
  sum(amount_min_usd of sale_full with notify in (m-90d, m]).
  HOLD top-10 by pressure (must be >0; if fewer than 10 positive, hold those
  + remainder SPY; if none positive, SPY 1.0). EW. T+1, ffill.
Rationale (frozen): informed-trader mimicry (members outperform per academic
literature); 45-day disclosure lag + 90d window + monthly cadence = implementable
replication. Nulls (shifted mimicry books) hold the same popular mega-caps at
wrong times — null strength unknown, the honest question.
Prediction: honest priors WEAK (crowded since 2021, lagged); most likely fails
  excess/perm. Run because the data axis is virgin, not because edge is expected.

## Strategy Spec (frozen)
id: congress_mimic_top10
family: congressional_mimicry (novel)
universe: 106-stock Alpaca panel subset with filing coverage, 1910 bars, SPY twin (+fallback).
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin + filing-months + avg picks, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: disclosure lag decay; member trades may hedge/mirror spouses
  (noise); amount_min understates size; ticker_confident ignored (uses raw
  ticker intersected to panel — mismatches drop out); small-cap cost understated.
