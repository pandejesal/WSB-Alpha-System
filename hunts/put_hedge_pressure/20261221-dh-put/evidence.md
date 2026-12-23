# Evidence — put-hedge pressure (13F) data hunt

- **Hunt id:** `20261221-dh-put` (feature verification only; no strategy promotion)
- **Repo:** `WSB-Alpha-System-build` · **Date:** 2026-12-21 · **Seed:** 20261221
- **Data:** local 13F filings + OHLCV panel only, no network
- **Artifacts:** `build_put_features.py`, `put_features.csv`, `put_results.json`,
  `FROZEN_METHOD.md`, `test_pit_put.py`, `build_log.txt`
  (`_prior_session/` holds the abandoned draft from an earlier failed session;
  its method file is superseded by `FROZEN_METHOD.md` rev 2.)

## Hypothesis (falsifiable)

Stocks in the top tercile of institutional put-hedging intensity
(`signal = put_value / (put_value + long_value)` per stock-quarter across
tracked 13F funds) **underperform** bottom-tercile stocks over the following
quarter, cross-sectionally, after the 45-day filing lag.  Directional
prediction: Spearman IC < 0.

## Coverage (honest)

| Item | Value |
|---|---|
| 13F files / funds / quarters | 1,230 files from 49 funds (48 contribute kept rows), 2019Q1–2026Q2 (30 quarters) |
| 13F rows | 1,540,366 |
| Rows whose CUSIP has a known ticker | 655,463 (**42.6%**); 6,520 CUSIPs tickered, 226 with conflicting source tickers |
| Rows landing in the OHLCV panel | 153,058 (**9.9%**) |
| Rows kept after ETF/index/suffix filters | 150,596 (**9.8%**); 2,460 dropped as ETF/index issuer names, 529 as `instruments.csv` INDEX tickers, 0 as warrant/preferred suffixes |
| PUT rows kept | **5,872 of 37,852** PUT rows (15.5%) |
| Panel symbols receiving 13F rows | **285 of 561** |
| Stock-quarters with a signal | **3,978** (276 distinct stocks) |
| With 63d outcome / 21d outcome | 3,870 / 3,978 |
| Decision dates | 2019-05-15 … 2026-05-15 |

Per-year sample (kept PUT rows after the panel intersection and filters):

| Year | PUT rows | Stock-quarters | Stocks (distinct, year) |
|---|---:|---:|---:|
| 2019 | 315 | 275 | 170 |
| 2020 | 290 | 258 | 149 |
| 2021 | 572 | 418 | 210 |
| 2022 | 1,168 | 735 | 244 |
| 2023 | 1,344 | 876 | 255 |
| 2024 | 1,045 | 692 | 249 |
| 2025 | 1,004 | 616 | 227 |
| 2026 | 134 | 108 | 108 |

**Pre-2021 is thin** (~300 put rows/year vs ~1,000–1,350 from 2022).  Results
are therefore also reported restricted to 2022+.  Per IC quarter there are
35 / 130 / 226 stocks (min / median / max).

## Frozen method

`FROZEN_METHOD.md` (rev 0 + rev 2 written **before** any IC or return was
computed).  In brief:

1. CUSIP→ticker by majority vote over non-empty `ticker` rows; intersect with
   the OHLCV panel.
2. Single-stock rows only: `instruments.csv` INDEX tickers, word-boundary
   ETF/index issuer names, and warrant/preferred/unit suffixes excluded.
3. Per fund-quarter value units normalised to USD thousands (filers switched
   from thousands to whole dollars around 2022Q4; 587 files whole-dollar,
   643 thousands after classification).
4. `put_value` = sum of PUT rows; `long_value` = sum of non-PUT rows;
   `signal = put/(put+long)` requiring both > 0.
5. PIT: `decision_date` = first session ≥ quarter-end + 45 calendar days
   (asserted in code and in the test); entry next session open (fallback
   close); exit close 63 (and 21) sessions later; excess vs SPY.
6. Per quarter with ≥ 30 stocks: Spearman IC; mean IC, t-stat; circular-shift
   null applied to the feature-quarter→outcome-quarter pairing matrix
   (999 seeded offsets + all n exact offsets); same for top−bottom tercile.

## IC table (63d excess return is primary; 21d robustness)

`p999` = circular-shift empirical p (999 shifts), `p_ex` = exact over all n
offsets.  The shift null preserves each series' autocorrelation while breaking
the feature→return pairing; the plain t-stat ignores overlap and is shown for
reference only.

| Feature | Horizon | n_q | Mean IC | t | p999 | p_ex | IC>0 / IC<0 | sign p |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **signal** | 63d | 27 | **+0.0157** | 0.74 | 0.604 | 0.593 | 16 / 11 | 0.442 |
| signal | 21d | 28 | +0.0101 | 0.44 | 0.748 | 0.750 | — | — |
| put_value | 63d | 27 | +0.0232 | 1.06 | 0.654 | 0.667 | 12 / 15 | 0.701 |
| put_value | 21d | 28 | +0.0250 | 1.43 | 0.792 | 0.786 | — | — |
| n_funds_with_puts | 63d | 27 | +0.0266 | 1.20 | 0.439 | 0.444 | 19 / 8 | 0.052 |
| n_funds_with_puts | 21d | 28 | +0.0268 | 1.26 | 0.584 | 0.571 | — | — |

The hypothesis predicts **negative** IC.  Every point estimate is **positive**
and none is remotely significant.  With 27 quarters the smallest attainable
exact p is 0.037; the observed p is 0.59.

## Tercile spread (top − bottom tercile forward excess return, per quarter)

| Feature | Horizon | n_q | Mean spread | t | p999 | p_ex |
|---|---:|---:|---:|---:|---:|---:|
| **signal** | 63d | 27 | **+0.0149** | 1.46 | 0.424 | 0.444 |
| signal | 21d | 28 | +0.0028 | 0.50 | 0.683 | 0.679 |
| put_value | 63d | 27 | +0.0167 | 1.73 | 0.400 | 0.407 |
| put_value | 21d | 28 | +0.0037 | 0.83 | 0.723 | 0.714 |
| n_funds_with_puts | 63d | 27 | +0.0073 | 1.39 | 0.557 | 0.556 |
| n_funds_with_puts | 21d | 28 | +0.0011 | 0.51 | 0.935 | 0.929 |

For the signal, the average top-tercile excess return is **+0.80%** and the
bottom-tercile **−0.69%** per 63 sessions: the top put-hedging tercile did
*slightly better*, the opposite of the hypothesis (and not significant).

## 2022+ restricted sample (thin pre-2021 evidence removed)

| Statistic | n_q | Value | t | p999 | p_ex |
|---|---:|---:|---:|---:|---:|
| signal IC, 63d | 16 | +0.0299 | 1.13 | 0.230 | 0.250 |
| signal IC, 21d | 17 | +0.0176 | 0.60 | 0.192 | 0.235 |
| signal tercile spread, 63d | 16 | +0.0267 | 1.99 | 0.220 | 0.250 |
| signal tercile spread, 21d | 17 | +0.0039 | 0.55 | 0.551 | 0.588 |
| put_value IC, 63d | 16 | +0.0285 | 1.20 | 0.415 | 0.438 |
| put_value IC, 21d | 17 | +0.0413 | 1.81 | 0.348 | 0.412 |
| n_funds_with_puts IC, 63d | 16 | +0.0182 | 0.63 | 0.690 | 0.688 |
| n_funds_with_puts IC, 21d | 17 | +0.0161 | 0.87 | 0.251 | 0.294 |

Restricting to the better-covered years keeps the sign opposite to the
hypothesis and does not approach significance (floor p for 16 quarters is
0.0625).

## Interpretation

The hypothesis is not supported.  The cross-sectional relation between put
hedging intensity and next-quarter excess return is indistinguishable from
noise under an autocorrelation-preserving null, and its sign points the other
way in both horizons and for all three features.  The smallest p across all
reported tests is 0.192 (2022+, signal, 21d), far above any threshold that
survives multiple-testing awareness (3 features × 2 horizons × 2 samples).

## Known limitations

- **13F lag:** 45 calendar days is the statutory deadline; late filers exist
  and amendments can restate.  The snapshot is quarter-end only, so intra-
  quarter hedging changes are invisible, and the 63d holding window overlaps
  the next filing.
- **Reporting errors:** source tickers are dirty (an iShares CUSIP votes to
  JNJ); 226 CUSIPs have conflicting tickers.  Majority vote cannot fix rows
  where the wrong ticker is the *only* one; the row-wise issuer-name filter
  mitigates but cannot eliminate this.
- **ETF noise:** 2,460 panel-mapped rows dropped as ETF/index names, 529 as
  INDEX tickers.  Residual ETF rows with non-fund-like names can remain.
- **Options double counting / mismatch:** `long_value` includes CALL rows (the
  frozen definition says non-put rows).  A put and the underlying may be filed
  by different funds, so the ratio is a *market-wide hedging proxy*, not a
  per-position hedge ratio.  13F put values are notional of the underlying and
  are not economically netted against longs.
- **Value-unit switch:** handled by per-filing classification, but a filing
  with <5 usable observations falls back to the quarter majority.
- **Panel coverage / survivorship:** only 285 of 561 harvested symbols ever
  appear in 13F rows, and the OHLCV panel itself is a fixed harvested universe
  (delisted names are likely absent), so the cross-section is survivor-biased.
- **Small cross-section:** median 130 stocks per quarter; terciles of ~40.
- **Overlapping returns:** adjacent quarters share forward windows, so the
  naive t-stat is overstated; the circular-shift p is the primary inference.
- **Multiple testing:** 3 features × 2 horizons (× 2 samples) reported.  No
  correction could rescue p ≥ 0.19.

## Verdict

Frozen rule: `VERIFIED_LEAD` needs |mean IC| ≥ 0.03 **and** p ≤ 0.05 with
consistent tercile/21d signs; `FALSIFIED` if p > 0.10 on 63d **or** the sign
flips against the hypothesis.  Observed: mean IC +0.0157 (p = 0.604), positive
sign in both horizons, tercile spread positive.

**VERDICT: FALSIFIED** — no put-hedge-pressure lead in this data; the point
estimate is opposite to the hypothesis and not significant.  A retry would
need a structurally different signal (e.g. change in put value vs the fund's
prior filing, or put value scaled by shares rather than pooled dollars) and a
new pre-registration.
