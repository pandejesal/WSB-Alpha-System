# FinSMART Brief: Market-Aligned Sentiment RL, Read Carefully — 2026-09-12 (loop #24)

Third misalignment caught and converted: queued title said L2 liquidity;
abs-check proves 2607.28127 = "FinSMART" (ACML conference). Full text via
ar5iv: OK, 50,082 chars. The loop #22 verification rule has now paid for
itself three times — abs-check every ID, no exceptions.

## Substance (from cached full text)

Market-aligned RL (GRPO) for financial sentiment: replace human labels with
realized market outcomes as reward; market-aware data filtering + discrete
asymmetric trading reward for stable training; market-aware retraining on new
articles + outcomes (adaptation without annotation). Beats FinDPO on
profitability, risk-adjusted performance, RankIC; headline +220% cumulative
returns over strongest baseline.

## The detail that reframes the headline (verified in text)

Sentiment↔return correlation is 0.41/0.37 on PUBLICATION-day returns but
collapses to 0.03/0.03 on NEXT-day returns (TMF/MarketWatch). Training uses
same-day rewards (strong alignment); all trading evaluation uses next-day
(execution realism, no look-ahead — properly disclosed in Remark 2). So the
+220% is achieved by a model trained on a signal 10x stronger than anything
available at the tradable horizon. Transfer across that gap is the entire
ballgame, and the paper's own 0.03 says how thin it is. Costs: `transaction
cost` and `turnover` ABSENT — the +220% is gross.

## Relevance to Default Project

- Architecture direction worth trialing: RL-tuning the sentiment extractor
  on market outcomes (rather than hand-labeling or prompting) is the natural
  upgrade path for our sentiment stack — loop #13 established LLM sentiment
  as conditioning feature; FinSMART is how to TRAIN that feature. Market-aware
  retraining also fits our self-improvement loop shape.
- But replicate the HONEST ablation first: report our own same-day vs
  next-day sentiment↔return correlation gap before any training investment.
  If our gap looks like 0.41→0.03, the expected transfer is near-zero and
  the project should stay with prompted/supervised sentiment.
- Costing + loop #15 instruments apply in full to the +220%: gross,
  un-deflated by search, no turnover. Do not let the headline into any
  decision doc without those qualifiers.
- Queued titles from loop #22 are now exhausted (all three resolved to
  different, verified papers — a 100% misalignment rate that retires regex
  title extraction permanently).

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2607.28127v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
