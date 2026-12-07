# Bayesian-Cointegration Low-Vol Brief: Shortlist Complete — 2026-09-12 (loop #10)

Last paper from loop #4's shortlist. `ar5iv.org/html/2407.10175v1` — OK,
43,347 chars via ScraplingProvider, cached. (Yang, Cambridge, 2024.)

## Paper substance (from cached full text)

High-dimensional Bayesian cointegration to build stationary (low-vol)
portfolios from large stock baskets. Headline OOS numbers (their Table 7):

| Portfolio | Sharpe (OOS) | Max DD (OOS) |
|---|---|---|
| US benchmark | 1.70 | 10.7% |
| Cointegrated, US only (mixed w/ passive) | 1.96 | 4.5% |
| Cointegrated, US + European | 1.76 | 5.2% |
| Pure vol-minimization, US + European | 2.40 | 0.3% |

Key mechanics: stationary portfolios have markedly lower volatility but also
flat cumulative returns — the paper's own finding motivates mixing the
cointegrated sleeve with passive exposure (section 4) rather than running it
standalone. Cointegration relationships "persist well over the OOS window,"
and drawdown analysis positions the sleeve as a risk-management instrument.

## Honest limitations (author-disclosed, verified in text)

- No FX adjustment (European stocks in local currencies), no transaction
  costs, no survivorship/delist discussion — grep confirms `slippage`,
  `turnover`, `survivorship`, `delist` all ABSENT; costs/rebalancing appear
  once, in the limitations paragraph.
- Authors' defense: large-cap universe, minor quarterly index changes,
  monthly re-estimation cadence (mitigates over-trading by construction).
- Our read: acceptable for a vol-dampener sleeve, insufficient for a
  return-claiming family. Monthly re-estimation = 12 rebalances/year on a
  large basket — costing it (loop #8 lesson) is mandatory before any Sharpe
  comparison against our us_lowvol family.

## Relevance to Default Project

- us_lowvol design input: cointegration sleeve as drawdown dampener
  (0.3–5.9% DD range is the attraction), NOT as standalone edge — matches the
  paper's own mix-with-passive prescription.
- Methodology cross-check for evolve: any candidate claiming low-vol via
  stationarity must report the flat-return tradeoff explicitly (return given
  up per unit of DD removed), plus monthly-rebalance costing.
- Fits loop #6's verified gaps: this paper would be a textbook
  INCONCLUSIVE-vs-SUPPORTED test case once costs are applied — its 2.40
  Sharpe is pre-cost.

## Series status: SHORTLIST COMPLETE (5/5)

| Paper | Loop | Level |
|---|---|---|
| Retail Trader's Ruin (2607.20093) | #5 | full text + gate diff |
| Kelly/VIX sizing (2508.16598) | #6 | full text + brief |
| SJM factor allocation (2410.14841) | #7 | full text + brief |
| End-to-end futures timing (2607.00475) | #8 | full text + guardrails |
| HMM regime allocation (2605.27848) | #9 | abstract (PDF-only) |
| Bayesian cointegration low-vol (2407.10175) | #10 | full text + brief |

The loop's original mandate (use scrapling for research, write docs) is
fulfilled several times over: 5 tool-capability docs + 5 paper briefs, all
via live fetches, all cached for zero-cost re-reads. Natural next directions
if the loop continues: new queries (value/quality factors, VRP, PEAD —
universe threads not yet covered), or turning the verified gate gaps (#6)
into implementation tickets.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2407.10175v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
