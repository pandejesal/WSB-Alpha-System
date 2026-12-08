# PEAD Thread: Retail-Horizon Earnings Drift Brief — 2026-09-12 (loop #11)

First loop into an uncovered universe thread (PEAD sets). Query path had a
finding of its own: `cat:q-fin.TR + "earnings announcement"` → 0 hits;
`all:PEAD + cat:q-fin.GN` → 0 hits. PEAD literature on arXiv does not live
under those filters — the working query is
`all:"post-earnings-announcement drift"` (3 hits, all fetched live via
ScraplingProvider). Query lesson documented so the research queue does not
burn cycles on the empty filters.

## Hits

1. `abs/2512.00280` — "Retail Investor Horizon and Earnings Announcements"
   (Vamossy, Pitt, Aug 2026). Full text via ar5iv: OK, 118,132 chars.
2. `abs/2505.18419` — managers' earnings-call non-responses (LLM-measured)
   → analyst forecast errors/dispersion. NLP signal paper; abstract-level.
3. `abs/2009.03094` — XGBoost PEAD model on fundamental + technical factors.
   Abstract-level (2020; likely PDF-only era, not attempted full-text).

## Paper substance: horizon-split PEAD (from cached full text)

Self-reported StockTwits holding periods (2010–2021) split retail flow into
long- vs short-horizon cohorts, with opposite anomalies:
- Long-horizon composition → underreaction: stronger immediate reaction
  (esp. to positive news) + larger, persistent PEAD. Fully-controlled: +0.21pp
  over first 2 days, +2.08pp over the subsequent quarter vs short-horizon
  stocks.
- Short-horizon activity → sentiment overreaction: elevated pre-event
  sentiment precedes weaker performance + reversals.
- Long-minus-short zero-cost strategy: 0.43%/month risk-adjusted alpha.

## Relevance to Default Project

- This is the WSB-sentiment × PEAD intersection the universe implies but no
  family currently exploits: retail flow is not one signal — horizon
  composition determines whether flow predicts drift (tradeable) or reversal
  (fade). Any sentiment feature built on undifferentiated retail intensity
  mixes the two and attenuates both.
- Actionable research direction: proxy horizon composition from WSB/Reddit
  data (account age, post history depth, options-vs-shares language, YOLO vs
  DD diction) and test whether the long/short split replicates the 2-day and
  quarterly drift differentials around earnings. The paper's mechanism
  (optimism bias + information sets) gives the pre-registration story our
  gates require.
- Caveats: StockTwits self-reported horizons (selection + honesty bias);
  2010–2021 sample (pre-2022 regime); 0.43%/mo is pre-cost — shorting
  short-horizon names around earnings carries borrow/visibility costs the
  paper does not center. Same costing discipline as loops #8/#10.
- Paper #2 (NORs → forecast errors) is a second NLP-signal lead if the
  transcript pipeline ever gets built; #3 (XGBoost PEAD) is the modeling
  baseline to beat, not a design to copy.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    p = ScraplingProvider()
    print(len(p.fetch_content('https://ar5iv.org/html/2512.00280v2')))"
    # discovery query:
    # https://export.arxiv.org/api/query?search_query=all:%22post-earnings-announcement+drift%22&sortBy=submittedDate&sortOrder=descending&max_results=10

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
