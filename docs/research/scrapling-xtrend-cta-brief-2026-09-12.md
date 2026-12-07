# CTA/Trend Thread: X-Trend Few-Shot Brief + TSMOM Reading List — 2026-09-12 (loop #14)

Fourth uncovered-thread loop (PEAD #11, VRP #12, WSB-sentiment #13).
Discovery query `cat:q-fin.TR + "time-series momentum"` works first try →
7 hits, a compact reading list for the CTA/trend sleeve:

1. 2607.00475 — Pollok end-to-end futures (already briefed, loop #8).
2. 2310.10500 — X-Trend few-shot trend-following (this loop, full text).
3. 2112.08534 — Momentum Transformer (interpretable architecture).
4. 2105.13727 — Slow momentum + fast reversion via CPD.
5. 1911.10107 — Deep RL for trading.
6. 1904.04912 — Enhancing TSMOM with deep nets.
7. 1702.07374 — TSMOM/contrarian in China.

## Lead paper (full text, live this session)

`ar5iv.org/html/2310.10500v2` — "Few-Shot Learning Patterns in Financial
Time-Series for Trend-Following Strategies" (Wood et al., Oxford-Man
Institute — ManAHL-adjacent). OK, 90,252 chars via ScraplingProvider.
X-Trend: cross-attentive network + changepoint-segmented context set,
transfers trends from similar historical regimes to new ones.

Claims (from cached full text): +18.9% Sharpe vs baseline neural agent over
2018–2023; ~10x conventional TSMOM; COVID-drawdown recovery ~2x faster;
zero-shot Sharpe 0.47 on withheld (unseen) assets vs loss-making TSMOM
baselines; context-set CPD segmentation alone +11.3% Sharpe.

## Costing caveat (verified in text)

`turnover` ABSENT. Transaction costs appear only as FUTURE work: "bringing
transaction costs into the loss function [3]" is listed under avenues, not
methods. So the 18.9% / 10x figures are gross of cost-aware training —
precisely the LSTM pattern from loop #8 (gross-good, net-unknown). Any
evolve-loop trial of X-Trend-style cross-attention must cost it before
comparing against our trend families, and the zero-shot 0.47 Sharpe needs a
net-of-cost restatement before it means anything.

## Relevance to Default Project

- Regime-adaptation mechanism to trial: CPD-segmented context sets for trend
  transfer are a concrete upgrade over static-lookback TSMOM — and the +11.3%
  from segmentation alone suggests the context construction matters more
  than the attention architecture. Cheap experiment first (CPD windows on
  existing families), expensive architecture second.
- Zero-shot protocol as a gate asset: withholding entire assets (not just
  time periods) is a stronger generalization test than walk-forward alone —
  matches loop #6's positive-control spirit. Consider asset-holdout as an
  additional evolve gate for trend families.
- Oxford-Man lineage makes this the closest published proxy to the ManAHL
  thread in the universe — file accordingly.
- Remaining list (#3–#7) is queued reading, not yet ingested; #3 (Momentum
  Transformer) pairs naturally with this brief if the loop continues.

## Repro (discovery query)

    # https://export.arxiv.org/api/query?search_query=cat:q-fin.TR+AND+all:%22time-series+momentum%22&sortBy=submittedDate&sortOrder=descending&max_results=10

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
