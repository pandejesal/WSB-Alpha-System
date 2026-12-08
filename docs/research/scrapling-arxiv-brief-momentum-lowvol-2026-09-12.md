# arXiv Research Brief via Scrapling: Momentum + Low-Volatility — 2026-09-12 (loop #4)

First loop to use the tool for substance instead of testing it: pulled the
two most relevant queries for the strategy universe through
`ScraplingProvider` (proven lane, loop #2) and parsed the cached results.

## Queries (both OK, live this session)

- `cat:q-fin.TR AND all:momentum`, newest 5 (8,579 chars cached)
- `cat:q-fin.PM AND all:"low volatility"`, newest 5 (8,157 chars cached)

## Papers most relevant to Default Project

1. `arxiv.org/abs/2607.20093` — "Retail Trader's Ruin: An Anatomy of Popular
   Signal Failure" (2026-07-22). Tests five retail signal families (trend,
   oscillator, candlestick, volume, calendar) against three predeclared gates:
   statistical edge after multiplicity correction, economic viability net of
   costs, finite-bankroll survival under leverage. This is the user's
   anti-overfitting stance in paper form — pull the full text and diff its
   three gates against our 5-gate spec; adopt anything stricter.
2. `arxiv.org/abs/2508.16598` — "Sizing the Risk: Kelly, VIX, and Hybrid
   Approaches in Put-Writing on Index Options" (2025-08-09). Directly on point
   for the Kelly/VRP thread in the strategy universe. Candidate for the
   sizing review behind `fred_macro_provider` / position-sizer work.
3. `arxiv.org/abs/2410.14841` — "Dynamic Factor Allocation Leveraging
   Regime-Switching Signals" (2024-10-18). U.S. equity factors incl. momentum,
   low vol, quality with factor-specific regime inference. Relevant to
   us_momentum / us_lowvol families + regime_detection docs.
4. `arxiv.org/abs/2607.00475` — "End-to-End Parametric Portfolio Policies for
   Cross-Asset Futures Timing" (2026-07-01). Asks when AI policies beat simple
   rules on 16 liquid CME futures. Relevant to the CTA-ensemble question and
   as a cautionary reference for evolve-vs-baseline comparisons.
5. `arxiv.org/abs/2605.27848` — "Regime-Based Allocation Using HMMs and RL"
   (2026-05-27). SPY/TLT/GLD rotation via 3-state Gaussian HMM. Small,
   reproducible regime baseline worth benchmarking against.

## Parsing recipe (new, for R4)

Loop #2 said "parse the cached file as XML downstream" — correction: the
Adaptor cache stores FLATTENED text, not XML (`ET.fromstring` fails:
`not well-formed, line 1 col 6`). Entries are still recoverable because field
order is preserved: split cached text on `http://arxiv.org/abs/...` markers;
per entry, line 1 = title, line 2 = published timestamp, rest = summary.
Verified on both queries (10/10 entries recovered). Any R4 helper should
implement this split-parser, not an XML parser. (Or bypass the cache and hit
`export.arxiv.org` with a raw XML fetch when structured fields are needed.)

## Note

Provider file unchanged since loop #1: `scrapling_provider.py:78` still uses
the generic UA (R1 not implemented — SEC HTML still 403s; JSON lane from
loop #1 remains the EDGAR path). No code changed this cycle; research only.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    p = ScraplingProvider()
    print(len(p.fetch_content('https://export.arxiv.org/api/query?search_query=cat:q-fin.TR+AND+all:momentum&sortBy=submittedDate&sortOrder=descending&max_results=5')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
