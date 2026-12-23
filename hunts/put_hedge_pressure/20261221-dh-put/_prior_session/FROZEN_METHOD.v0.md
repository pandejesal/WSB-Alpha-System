# FROZEN METHOD — put-hedge pressure data hunt (20261221-dh-put)

**Frozen at:** 2026-12-21, BEFORE any IC/return result was computed or viewed.
No change after this point is allowed; any deviation = new hunt id.

## Hypothesis (falsifiable)
Stocks in the top tercile of institutional put-hedging intensity —
`signal = put_value / (put_value + long_value)` per stock-quarter across tracked
13F funds — underperform bottom-tercile stocks over the following quarter,
cross-sectionally, after the 45-day filing lag.

## Data (local only, no network)
- `market_data_2019_2026/institutions/13f/<fund>_<quarter>.csv`
  (columns: name_of_issuer, cusip, value_usd_thousands, shares, put_call, ticker).
  Observed before freeze: 1230 files, 49 funds, 30 quarters 2019Q1..2026Q2.
- `market_data_2019_2026/ohlcv/*.csv` + `ohlcv/instruments.csv` (563 files).

## Frozen steps

1. **Single-stock rows only.** Exclude issuers whose ticker maps to
   `instruments.csv` with `kind == INDEX` (ETF/index names), exclude rows whose
   `name_of_issuer` matches a known-ETF name list, and drop warrant/preferred/unit
   tickers (suffix patterns `-P`, `-W`, `-U`, `-WS`, `-WT`, `-R`, `-UW`, or
   any suffix after a `.` class marker that is not the primary common class is
   NOT filtered — only the dash suffixes above plus `-P*`/`-W*`). Map
   CUSIP -> ticker using ONLY rows with non-empty `ticker`; intersect with the
   OHLCV panel. Coverage (rows kept / all rows, CUSIPs mapped, stock-quarters)
   reported honestly.
2. **Per stock-quarter:** `put_value = sum(value_usd_thousands of rows with
   put_call == 'PUT')`; `long_value = sum of non-put rows`
   (put_call empty or CALL). `signal = put_value / (put_value + long_value)`
   requiring `put_value > 0 AND long_value > 0`. Also record `put_value`,
   `long_value`, `n_funds_with_puts`, `n_funds_total`.
3. **Point-in-time:** filename quarter label = period end;
   `quarter_end = last day of that quarter` (2019Q1 -> 2019-03-31).
   `decision_date = first OHLCV trading day on/after quarter_end + 45 calendar
   days`. Assert in code `decision_date >= quarter_end + 45d`. Signal known at
   decision date only.
4. **Forward outcome:** excess return vs SPY over the next 63 trading days from
   the decision-date close: enter at the next bar's OPEN if present (the bar
   after decision_date), else at decision_date close; exit at the close 63
   trading days after the entry bar. Same construction with 21 trading days
   (robustness). Non-trading days / missing bars -> NaN, dropped.
5. **Per quarter with >= 30 stocks:** Spearman IC between signal and forward
   excess return across stocks. Report mean IC, t-stat (mean/sd*sqrt(n_q)),
   n quarters, median n stocks/quarter. Circular-shift null on the quarterly IC
   series (999 shifts, seed 20261221), two-sided empirical p = (1+count)/(1000).
   Also average top-tercile minus bottom-tercile forward excess return per
   quarter with the same circular-shift null. Same for the 21d window.
6. **Thin-sample honesty:** report per-year put-row counts; if pre-2021 is thin,
   say so and additionally report 2022+ restricted IC series.

## Frozen thresholds for the verdict
- `VERIFIED_LEAD`: mean |IC| >= 0.03 AND circular-shift p <= 0.05 on the 63d IC
  series AND tercile spread sign consistent with the IC sign AND 21d sign
  consistent.
- `WEAK`: p <= 0.10 but effect size < 0.03, or p <= 0.05 on one window only.
- `FALSIFIED`: p > 0.10 on 63d, or sign flips vs the hypothesis direction.

No other thresholds, no feature variants, no alternate windows beyond 63d/21d.
