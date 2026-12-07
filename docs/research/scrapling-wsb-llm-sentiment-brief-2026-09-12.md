# WSB Sentiment Thread: LLM-vs-Lexicon Meme-Stock Brief — 2026-09-12 (loop #13)

Third uncovered-thread loop (PEAD #11, VRP #12). Query lessons: narrow
filters (`q-fin.TR + wallstreetbets` → 1 hit; `q-fin.GN + "retail sentiment"`
→ 0). Working discovery query:
`all:"meme stock" OR all:"social media sentiment"` → 51 hits, newest-first.
Lead paper ingested full-text below; the queue now has a proven sentiment
discovery filter.

## Lead paper (full text, live this session)

`ar5iv.org/html/2607.24072v1` — "LLM-Based vs. Lexicon-Based Sentiment
Signals for Tail-Risk Detection in Meme Stocks" (Kilian/Kleffmann, IU,
July 2026). OK, 49,304 chars via ScraplingProvider. WSB data, GME/AMC/NOK;
VADER baseline vs LLM multidimensional indicators (polarity, bullishness,
sarcasm likelihood, topical relevance + composite LMI); lead/lag
correlations, OLS, ROC-AUC directional classification, quantile early-warning.

Findings (from cached full text):
- VADER has ~no explanatory or directional power on WSB text. Lexicon
  methods are a dead end for this corpus — any sentiment family still on
  VADER-class tooling is measuring noise.
- LLM indicators (esp. composite LMI) show stronger asset-specific structure;
  most pronounced: LMI significantly NEGATIVELY related to next-day AMC
  returns. Sarcasm dimension matters — WSB diction breaks lexicons exactly
  where the signal lives.
- BUT: directional classification weak overall, relationships heterogeneous
  across assets, early-warning evidence "not sufficiently stable to support
  interpretation as a standalone forecasting system." Richer representation ≠
  robust predictability in retail-driven volatility regimes.
- Costing: `transaction cost` and `turnover` ABSENT from the text. All
  associations are gross/statistical — no tradeable claim established.

## Relevance to Default Project

- Directly adjudicates a build decision for the WSB sentiment stack
  (`reddit_scraper`, debate engine): LLM-based multidimensional sentiment
  (with sarcasm/irony handling) over lexicon baselines — with the explicit
  expectation that output is a conditioning feature, not a standalone signal.
- The AMC-negative-next-day result is a candidate pre-registered hypothesis
  for our own data (does WSB bullishness negatively predict next-day meme
  returns post-2022?), testable through the existing pipeline + PRAW OAuth
  lane (loop #3: never plain-scrape Reddit).
- Pairs with loop #11's horizon split: BOTH papers say undifferentiated
  retail intensity is the wrong feature — split by horizon (#11) AND measure
  with LLM multidimensional sentiment (this loop). The interaction
  (horizon × LLM-sentiment) is an untested cell neither paper covers.
- Honesty note the authors model: report heterogeneity across assets instead
  of cherry-picking AMC. Our hunt reports should do the same (per-family
  breakdowns, not best-sleeve headlines — cf. loop #8).

## Repro (discovery query)

    # https://export.arxiv.org/api/query?search_query=all:%22meme+stock%22+OR+all:%22social+media+sentiment%22&sortBy=submittedDate&sortOrder=descending&max_results=10

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
