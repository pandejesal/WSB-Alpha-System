# DH13F — Does 13F institutional accumulation predict forward excess returns?

**Hunt:** `hunts/institutional_flow/20261221-dh13f/` · **Date:** 2026-12-21 · **Branch:** `feat/drive-upload-hardening-20261211`
**Scope:** feature verification only. No strategy, no backtest, no registry writes, no network, no API keys. All writes confined to this directory.

---

## 1. Hypothesis (frozen before any IC was computed)

> Cross-sectional differences in quarter-over-quarter institutional position
> changes (13F filings, strictly point-in-time) carry predictive content for a
> stock's forward 63-session excess return vs SPY, with a 21-session
> robustness horizon.

Six features were frozen before any outcome was computed:

| feature | definition (per stock × quarter, aggregated across funds) |
|---|---|
| `net_dshares` | Σ over funds of (shares_q − shares_prev) |
| `net_dvalue_k` | Σ over funds of (value_q − value_prev), USD thousands |
| `mean_flow_shares` | mean over funds of Δshares / max(prev, cur, 1), clipped ±1 (new = +1, exit = −1) |
| `mean_flow_value` | same, on value |
| `breadth_norm` | (#funds increasing − #funds decreasing) / #funds with nonzero Δshares |
| `n_funds` | number of contributing funds holding the stock now (level) |

"Prev" = that fund's most recent EARLIER filing on disk. A fund-quarter with no earlier filing contributes nothing (48 fund-quarters skipped; cannot distinguish "new position" from "missing history").

Two data-quality corrections were added **after** running data diagnostics and **before** trusting any IC (both motivated by data diagnostics, never by IC values; all three variants are reported in §7):

1. **Value-unit normalization** — `value` is reported in whole USD by some filers and USD thousands by others (systemic switch for most funds at 2022Q4/2023Q1). Per (fund, quarter), median log10((value/shares)/quarter-end close) over panel stocks classifies the unit; whole-dollar filings are rescaled ×0.001. 445 fund-quarters classified dollars, 702 thousands, 186 insufficient evidence (kept as harvested).
2. **Causal share-continuity filter** — the harvest kept only the first row per (CUSIP, issuer-name), so filers that split positions across voting-authority rows contribute partial share counts (e.g. vanguard/AAPL 2025Q1: 93 shares). An observation is dropped when its shares lie outside [¼, 4] × median of its **previous** raw observations (PIT: the next filing is published after our decision date and is never read). 22,909 of 100,571 eligible observations flagged (21.1%), concentrated in high-churn funds (jane_street, aqr, millennium, citadel); 36,994 fund-stock-quarter pairs dropped from the aggregation.

## 2. Data and coverage (honest numbers)

Inputs: `market_data_2019_2026/institutions/13f/` (1,230 fund-quarter CSVs, 49 funds, 30 quarters 2019Q1–2026Q2), `market_data_2019_2026/ohlcv/` (560 symbols + SPY calendar, panel 2019-01-02 → 2026-08-07).

| stage | rows |
|---|---|
| total 13F rows | 1,540,366 |
| option rows dropped (`put_call` ∈ {PUT, CALL}) | 161,741 (10.5%) |
| non-option rows | 1,378,625 |
| …with own `ticker` field non-empty | 378,064 (27.4%) |
| …back-filled via CUSIP→ticker map | 194,373 |
| …resolved ticker but NOT in OHLCV panel (delisted/foreign/preferred e.g. `JPM-PM`, `BRK-A`, `GOOGN`) | 448,992 |
| ETF/index rows excluded (`SPY`, `GLD`, `SLV`) | 809 |
| **rows kept (mapped to a panel equity)** | **122,636 = 8.9% of non-option rows** |

- CUSIP→ticker map: 4,603 CUSIPs, built **only** from rows whose own ticker is non-empty (majority vote per CUSIP, ties → ticker ascending; 177 CUSIPs have >1 distinct ticker — conflicts recorded, majority wins). No issuer-name fuzzy matching anywhere.
- Panel coverage: 284 distinct stocks ever; per-quarter 265–283 (median 277) vs ~560 panel symbols. 48 funds contribute.
- Feature quarters: 2019Q2–2026Q2 (29). 2019Q1 has no earlier filing → no features.
- Forward outcomes: decision quarter 2019Q2–2025Q4 for 63d (27 quarters), 2019Q2–2026Q1 for 21d (28). 2026Q2 has no decision date yet (278 rows NaN); 2026Q1 has no 63d window left in the panel (283 rows NaN); 0 rows missing a stock bar; 0 missing entry/exit sessions.
- Rows in `institutional_features.csv`: 8,009 (7,731 with a decision date).

## 3. Exact PIT rule (asserted in code)

```
qend         = calendar end of quarter q
earliest     = qend + 45 calendar days
decision_date= first SPY session >= earliest        # assert decision_date >= qend + 45d
entry_date   = next session after decision_date     # T+1, stock OPEN
exit_63      = CLOSE of the 63rd session after entry   (exit_21 for robustness)
fwd_excess_h = (stock_exit / stock_entry − 1) − (SPY_exit / SPY_entry − 1)   same sessions
```

Example decision dates: 2019Q2 → 2019-08-14, 2020Q1 → 2020-05-15, 2024Q4 → 2025-02-17 (first session ≥ 2025-02-14), 2026Q1 → 2026-05-15. Hard assertions in `build_features.py` + `tests/test_pit_13f.py` verify: decision ≥ qend+45d, entry > decision, and that truncating all filings at 2022Q4 leaves 2022Q4 features bit-identical (features use no future filing).

## 4. Frozen inference method

- Per-quarter Spearman rank IC between each feature and forward excess (n ≥ 30 stocks per quarter, feature non-constant); mean IC, t = mean / (sd/√n).
- Quintile spread: mean forward excess of top-20% minus bottom-20% by feature, per quarter, same summary.
- **Circular-shift null (corrected):** outcome quarters are shifted relative to feature quarters — the alignment (i, i+k) for k = 0…n−1 preserves each series' autocorrelation while breaking the feature→return pairing (DH1 precedent: autocorrelation-preserving shifts). Off-diagonal means are the null. `p_exact` = fraction of all n offsets with |mean_k| ≥ |obs|; `p_shift999` = 999 seeded (SEED=1313) draws from the n−1 nonzero offsets. Two-sided binomial sign test on quarterly diagonals reported as `p_sign_binom`.
  - **Known limitation:** with n = 27/28 quarters there are only 26/27 distinct nonzero shifts, so `p_exact` cannot fall below 1/27 = 0.037. An earlier version rolled the already-collapsed IC series against itself (degenerate: the mean is shift-invariant) — that p-value family was discarded and recomputed; only the corrected numbers appear here.
- Multiple comparisons: 6 features × 2 horizons × 2 statistics = 24 tests; BH-FDR at 0.05 needs p ≤ 0.002 at rank 1 — unreachable given the shift grid, so conclusions rest on effect size + t + consistency, not on any single p.

## 5. Results (canonical run: unit-normalized + causal continuity filter, sha256 `e025790ec0d9a854`)

### Spearman IC vs forward excess, 63 sessions (n = 27 quarters)

| feature | mean IC | t | p999 | p_exact | p_sign |
|---|---:|---:|---:|---:|---:|
| net_dshares | +0.0277 | 2.14 | 0.093 | 0.111 | 0.052 |
| net_dvalue_k | +0.0261 | 1.19 | 0.234 | 0.259 | 0.701 |
| mean_flow_shares | +0.0180 | 1.14 | 0.177 | 0.222 | 0.701 |
| mean_flow_value | +0.0112 | 0.58 | 0.451 | 0.444 | 0.701 |
| breadth_norm | +0.0080 | 0.48 | 0.557 | 0.593 | 1.000 |
| n_funds | −0.0035 | −0.17 | 0.884 | 0.889 | 0.701 |

### Spearman IC vs forward excess, 21 sessions robustness (n = 28)

| feature | mean IC | t | p999 | p_exact | p_sign |
|---|---:|---:|---:|---:|---:|
| net_dshares | +0.0212 | 1.45 | 0.031 | 0.071 | 0.185 |
| net_dvalue_k | +0.0050 | 0.20 | 0.726 | 0.750 | 0.572 |
| mean_flow_shares | +0.0054 | 0.36 | 0.740 | 0.750 | 0.851 |
| mean_flow_value | −0.0076 | −0.38 | 0.729 | 0.714 | 0.851 |
| breadth_norm | +0.0009 | 0.06 | 0.964 | 0.964 | 1.000 |
| n_funds | +0.0007 | 0.03 | 1.000 | 1.000 | 0.185 |

### Quintile (top 20% − bottom 20%) mean forward excess, 63 sessions (n = 27)

| feature | spread/quarter | t | p999 | p_exact |
|---|---:|---:|---:|---:|
| net_dshares | +1.46% | 1.79 | 0.037 | 0.074 |
| net_dvalue_k | +1.82% | 1.83 | 0.116 | 0.148 |
| mean_flow_shares | +0.29% | 0.34 | 0.393 | 0.444 |
| mean_flow_value | +0.68% | 0.58 | 0.402 | 0.407 |
| breadth_norm | +0.71% | 0.88 | 0.362 | 0.407 |
| n_funds | −1.19% | −1.21 | 0.288 | 0.296 |

### Quintile spread, 21 sessions (n = 28)

| feature | spread/21d | t | p999 | p_exact |
|---|---:|---:|---:|---:|
| net_dshares | +0.62% | 1.21 | 0.109 | 0.143 |
| net_dvalue_k | +0.31% | 0.53 | 0.565 | 0.571 |
| mean_flow_shares | −0.18% | −0.26 | 0.859 | 0.857 |
| mean_flow_value | −0.25% | −0.39 | 0.585 | 0.607 |
| breadth_norm | −0.13% | −0.34 | 0.897 | 0.893 |
| n_funds | −0.79% | −1.21 | 0.118 | 0.143 |

Reading: every |mean IC| ≤ 0.028 (DH1's flagged effects were 0.07–0.12). The smallest exact circular p over all 24 tests is 0.071 (net_dshares IC, 21d) — above the 0.05 falsification line in `docs/HUNT_PROTOCOL.md` §"falsified during in-sample validation (p > 0.05)", and BH-FDR admits nothing (min p ≫ 0.002). The one nominal p999 = 0.031 sits on a 26-offset grid whose exact value is 0.071; with 24 draws, a marginal value like this is expected under the null.

## 6. Per-quarter stability (best feature, net_dshares IC vs 63d excess)

2019Q2 +0.05, 2019Q3 +0.07, 2019Q4 +0.06, 2020Q1 −0.07, 2020Q2 +0.13, 2020Q3 +0.02, 2020Q4 −0.06, 2021Q1 +0.03, 2021Q2 +0.05, 2021Q3 +0.04, 2021Q4 +0.16, 2022Q1 −0.03, 2022Q2 −0.02, 2022Q3 +0.03, 2022Q4 −0.07, 2023Q1 +0.12, 2023Q2 +0.06, 2023Q3 +0.01, 2023Q4 −0.09, 2024Q1 +0.04, 2024Q2 +0.05, 2024Q3 −0.06, 2024Q4 +0.08, 2025Q1 +0.03, 2025Q2 −0.04, 2025Q3 +0.16, 2025Q4 +0.01.

20/27 positive (sign p = 0.052) but the series straddles zero in bear/chop quarters (2020Q1, 2022Q1–Q2, 2022Q4, 2023Q4, 2024Q3) and the effect is small and unstable — consistent with noise plus a slight positive tilt, not a tradeable lead.

## 7. Sensitivity across data-quality variants (63d IC, mean / t)

| variant | net_dshares | net_dvalue_k | mean_flow_shares | mean_flow_value | breadth_norm | n_funds |
|---|---|---|---|---|---|---|
| v1: no unit fix, no continuity filter (`institutional_features_prefix_v1.csv`) | 0.015 / 1.69 | 0.011 / 0.44 | 0.020 / 1.19 | 0.021 / 1.13 | 0.016 / 1.04 | −0.003 / −0.13 |
| v2: unit fix + **non-causal** neighbor filter — abandoned, lookahead (`*_fixed.csv`) | 0.017 / 1.79 | 0.020 / 1.00 | 0.013 / 0.84 | 0.006 / 0.33 | 0.004 / 0.25 | −0.003 / −0.12 |
| **v3 canonical: unit fix + causal filter** | **0.028 / 2.14** | 0.026 / 1.19 | 0.018 / 1.14 | 0.011 / 0.58 | 0.008 / 0.48 | −0.004 / −0.17 |

No variant produces a significant feature (best exact p per variant: 0.222 / 0.185 / 0.111). The verdict does not depend on the data-quality choices.

## 8. Limitations

1. **45-day reporting lag** is baked in (decision = qend + 45d, T+1 open entry): by construction we trade on stale information; any real edge would have to survive that lag.
2. **Coverage is thin: 8.9% of non-option rows** reach the panel. The harvest's ticker attachment failed for internal-comma issuer names (TSLA, META, GOOGL, ORCL, JPM, XOM, BAC all have empty tickers), preferreds (`JPM-PM`), share-class mismatches (`BRK-A` vs panel `BRK-B`, `ALPHABET`→`GOOGN`), and delisted/foreign names. This attenuates ICs toward zero: we cannot distinguish "no effect" from "effect too small to see through this measurement chain."
3. **Only 8.9% coverage also means the cross-section is the ~277 largest, still-listed, still-filed names** — panel survivorship (delisted stocks absent), no small caps.
4. **Shift-grid resolution:** only 26/27 distinct circular offsets → min p_exact 0.037; no p below that is attainable, and with 24 tests nothing can survive BH-FDR. The test as designed can only ever *fail to falsify*, never strongly confirm.
5. **Reporting noise:** 13F values/shares are self-reported, restated, and inconsistently unit-scaled (445 fund-quarters in whole dollars, switch clustered at 2022Q4); 177 CUSIPs map to conflicting tickers; 21.1% of share observations trip the causal continuity filter (some of those are genuine high-churn trading, not defects — the filter trades false drops for defect removal).
6. **Options excluded** (161,741 PUT/CALL rows): dealer hedging flow not captured. **ETF/index rows excluded** (809). Full exits by all funds drop out of the universe (no short-side / exit signal for stocks nobody holds anymore).
7. **Unit of observation:** quarter-frequency with 27 usable quarters — low power by construction; a daily/weekly refinement of the same idea is untested here.
8. **Unverified offline:** no network was allowed, so the CUSIP→ticker map, issuer identities, and SEC parse correctness were NOT verified against EDGAR/`company_tickers.json` (local cache absent). `diagnose_data.py` documents the offline diagnostics.

## 9. Files

| file | purpose |
|---|---|
| `build_features.py` | deterministic builder + inference (`--inference-only`, `--no-continuity-filter` flags); SEED=1313, 999 shifts |
| `institutional_features.csv` | canonical feature/outcome panel, 8,009 rows, sha256 `e025790ec0d9a854…` |
| `results/ic_results.json` | full IC/quintile statistics incl. per-quarter diagonals, shift means, meta, sha256 |
| `tests/test_pit_13f.py` | PIT lag assertions, truncation purity test, option exclusion, map provenance, deterministic rebuild |
| `diagnose_data.py` | offline data-quality diagnostics (unit classification, share continuity) |
| `institutional_features_prefix_v1.csv`, `institutional_features_fixed.csv` + `results/ic_results_prefix_v1.json`, `results/ic_results_fixed.json` | sensitivity variants (§7) |

## 10. VERDICT

**VERDICT: FALSIFIED** — under the frozen point-in-time method, none of the six 13F accumulation features predicts forward 63-session or 21-session excess returns beyond noise: all |mean IC| ≤ 0.028, best exact circular-shift p = 0.071 (> 0.05 falsification line), nothing survives BH-FDR over 24 tests, and the sign is not stable across market regimes. Residual observation for the record: `net_dshares` is positive-mean at both horizons in all three data variants (small, uncorrected p ≈ 0.05–0.09) — worth at most a re-test on a complete ticker-resolved dataset (§8.2), not a lead.
