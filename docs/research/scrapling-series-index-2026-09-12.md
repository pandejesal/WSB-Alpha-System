# Scrapling Research Series: Capstone Index (loops #1–#30) — 2026-09-12

State audit this session: 27 `scrapling-*` docs present in
`docs/research/` (listed); scrape cache at 56 files / ~2.0 MB — every claim
in the series re-verifiable at zero network cost. This index is the map.

## A. Tool capability (loops #1–#3, #9)

- `scrapling-provider-field-test` — plain tier works (arXiv, Alpaca docs);
  SEC HTML 403 is UA policy; data.sec.gov JSON is the EDGAR lane.
- `scrapling-followup-docs-md-arxiv` — `.md` trick is docs.alpaca.markets-only;
  llms.txt discovery flow; arXiv API lane.
- `scrapling-negative-sources-reddit-gdelt-fred` — Reddit/GDELT/FRED unreachable
  plain; keyed paths mandatory. Source-routing table.
- `scrapling-hmm-coverage-limit` — ar5iv coverage lottery; abstract-fallback rule.

## B. Gate integrity (loops #5, #6, #15–#17, #19, #28)

- `scrapling-ar5iv-fulltext-ruin-gatediff` — 3-gate paper; 4 candidates.
- `scrapling-gate-gap-kelly-brief` — candidates → VERIFIED gaps (grep).
- `scrapling-honest-evaluation-brief` — Sharpe-35 leaky oracle survives DSR/PBO;
  trial-ledger = deflation instrument; pre-registration pricing.
- `scrapling-minervascore-brief` — signed margins, Seal rule, support-not-profit.
- `scrapling-momentum-transformer-costs` — cost-decay table; break-even-bps metric.
- `scrapling-dmn-origin-3bp-bar` — 3bp death zone stable 2019–2024; the bar.
- `scrapling-vrp-rank-falsification` — SKIP/abstention designs; falsification ledger.

## C. Strategy threads

- Momentum/low-vol: `scrapling-arxiv-brief-momentum-lowvol`,
  `scrapling-factor-allocation-sjm-brief`, `scrapling-cointegration-lowvol-shortlist-done`.
- CTA/trend: `scrapling-xtrend-cta-brief`, `scrapling-cpd-dmn-trilogy`,
  `scrapling-drl-trading-brief`, `scrapling-china-tsmom-closeout`,
  `scrapling-endtoend-futures-brief`.
- PEAD: `scrapling-pead-horizon-brief` (horizon-split flow).
- VRP: `scrapling-vrp-reconfiguration-brief` (+ rank paper in B).
- Sentiment: `scrapling-wsb-llm-sentiment-brief`, `scrapling-finsmart-brief`,
  `scrapling-freshscan-rag-briefs` (pipeline template).
- Regime/risk: `scrapling-deeppm-spatiotemporal` (EVaR, graph prior, cost model),
  `scrapling-chmm-scenarios-alphazerobeta` (synthetic stress lane, beta-penalty).
- LLM boundary: `scrapling-llm-macro-tilt-boundary` (weekly yes, intraday no).

## Consolidated backlog (for the project, from the series)

1. Break-even-bps gate metric (#17, #19). 2. Trial-ledger completeness (#15).
3. Positive-control harness (#6). 4. INCONCLUSIVE verdict + margins (#6, #16).
5. Per-instrument cost model (#27). 6. falsification ledger (#28).
7. Horizon-split sentiment replication (#11). 8. SJM-vs-HMM bake-off (#9).
9. CHMM synthetic stress lane (#29). 10. Contact-UA EDGAR path (#1).

## Procedures established (for future loops)

Cache-first provider; arXiv API discovery; ar5iv full-text with abstract
fallback; abs-check every ID (regex titles misalign); ElementTree with
opensearch namespace; 60–90s backoff on transient drops; split-on-abs-URL
parser for flattened cache entries.

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
