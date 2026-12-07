# Fresh-Scan Loop: RAG Fundamental-Briefs System (AGH) — 2026-09-12 (loop #22)

New loop mode validated this cycle: fresh-scan (bypass the provider's
cache-first behavior with a direct dated query) instead of mining the
existing shortlists. The provider cache served the 2026-09-11 snapshot for
the backtest-overfitting query — same bytes, no Controlled freshness. Fresh
query `q-fin.TR + LLM + trading strategy` (raw urllib, real XML) returned 4
uncovered papers, newest 2026-08-28.

## Methodological correction (important for R4)

My first-pass regex (`<id>...<published>...<title>` across the raw Atom)
MISALIGNED titles to IDs — I initially reported 2607.09121 as an
"execution assumptions" paper; the abs page + ar5iv full text prove it is a
RAG fundamental-analysis paper. The next loop iteration must use a real XML
parser (ElementTree on the fresh response), never cross-entry regex. This
incidentally confirms loop #4's advice from the other direction: structure
must be parsed, not pattern-matched.

## Lead paper (full text, live this session)

`ar5iv.org/html/2607.09121v1` — "Augmenting Fundamental Analysis with LLMs: A
RAG-Based System for Generating Investor Briefs" (AGH Krakow). OK, 60,945
chars. GPT-4o + RAG over company reports, macro docs (GDP/inflation/PMI),
and SEC EDGAR filings; exemplar-investor knowledge doc built on Kitchin
cycles; daily briefs on 9 companies for 4 weeks, usefulness-rated by 9
individual investors.

Demonstrated capabilities (from cached full text): cross-domain synthesis
(Tesla 10-Q + real-time news + PMI into one narrative), salience-ranked news
flow (NVIDIA), thematic clustering of narratives (Lululemon), prompt-guided
quantitative analysis. Conclusion frames it as investor co-pilot, not
replacement.

## Relevance to Default Project (research-pipeline template)

- This is the published shape of what `scripts/run_research.py` (scraper +
  debate engine + FRED macro) wants to become: retrieval over filings +
  macro + news, synthesized into briefs, with an explicit investor-knowledge
  prior (their Kitchin-cycles doc = our Workflow/universe docs as system
  context — we already do the equivalent, now with precedent).
- EDGAR-as-RAG-source corroborates loop #1's JSON-first EDGAR lane: filings
  are the highest-value corpus in their pipeline, same as ours would be.
- Evaluation gap to note: usefulness-rated by 9 investors (subjective,
  n=9, 4 weeks) — no P&L or decision-quality metric. If we replicate the
  brief-generator pattern, evaluate briefs by downstream debate-decision
  quality, not reader satisfaction.
- Other 3 fresh hits queued (titles UNVERIFIED — abs-check each before
  citing, per this loop's lesson): 2608.28399 (LLM parent-order execution),
  2607.28127 (state-dependent L2 liquidity transitions, crypto futures),
  2606.08283 (memory-controlled benchmark for LLM trading agents).

## Repro (fresh-scan pattern)

    python -c "
    import urllib.request
    u = ('https://export.arxiv.org/api/query?search_query=cat:q-fin.TR+AND+all:LLM'
         '+AND+all:trading+strategy&sortBy=submittedDate&sortOrder=descending&max_results=8')
    req = urllib.request.Request(u, headers={'User-Agent': 'WSB-Alpha-Research/1.0'})
    raw = urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'replace')
    import xml.etree.ElementTree as ET  # parse, never regex
    root = ET.fromstring(raw)
    ..."

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
