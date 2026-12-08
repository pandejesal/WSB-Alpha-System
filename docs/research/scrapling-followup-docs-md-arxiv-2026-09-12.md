# Scrapling Follow-up: Alpaca .md Docs Path + arXiv API — 2026-09-12 (loop #2)

Follows `scrapling-provider-field-test-2026-09-12.md` (loop #1), which
recommended (R3) fetching Alpaca docs as `.md` instead of HTML. This cycle
verifies that recommendation live, via the same `ScraplingProvider`.

## Results (real tool output, this session)

| # | URL | Result |
|---|-----|--------|
| 1 | `https://alpaca.markets/docs/market-data.md` | FAIL — HTTP 404. The `.md` trick does NOT apply on the `alpaca.markets` marketing host. Loop #1's R3 was imprecisely scoped — correction below. |
| 2 | `https://docs.alpaca.markets/us/llms.txt` | OK — 128,318 chars. Full documentation index, markdown-native. |
| 3 | `https://export.arxiv.org/api/query?search_query=all:momentum+factor&max_results=3` | OK — 4,661 chars. arXiv API Atom feed parses through the plain-tier Adaptor (titles/ids/dates extractable). |
| 4 | `https://docs.alpaca.markets/us/docs/about-market-data-api.md` (URL taken from llms.txt) | OK — 8,089 chars clean markdown with frontmatter (`updatedAt: 2026-07-16`). |

## Corrected finding (supersedes loop #1 R3)

- WRONG: append `.md` to `alpaca.markets/docs/*` (404).
- RIGHT: use the `docs.alpaca.markets` host. Discovery flow for the research
  queue: fetch `https://docs.alpaca.markets/us/llms.txt` once (cached), extract
  `.../us/docs/<page>.md` links, fetch those directly. No HTML scraping, no
  browser tier, content arrives pre-structured with update timestamps.
- Bonus: every `.md` page carries an `updatedAt` frontmatter field — the
  research queue can use it for staleness checks on cached docs.

## arXiv API note

`export.arxiv.org/api/query` works through `ScraplingProvider.fetch_content`
as-is (static XML, no auth). The research pipeline (`scripts/run_research.py`)
can query it directly for paper discovery instead of scraping `arxiv.org`
search-result HTML. Note the Adaptor returns flattened text, not parsed XML —
for field-level access (authors, categories) parse the cached file as XML
downstream rather than re-fetching.

## Recommendations

- R3-fixed: document the `docs.alpaca.markets` + `llms.txt` discovery flow
  wherever Alpaca URLs are listed (replaces the `alpaca.markets/docs/*` links).
- R4 (new): add an arXiv-API query helper to the research queue that builds
  `export.arxiv.org/api/query` URLs and parses cached responses as XML for
  structured fields.
- Cache status: `docs/data/scrape_cache/` now holds entries for llms.txt,
  the about-market-data `.md`, and the arXiv query (repeat runs = zero network).

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    p = ScraplingProvider()
    print(len(p.fetch_content('https://docs.alpaca.markets/us/llms.txt')))
    print(len(p.fetch_content('https://docs.alpaca.markets/us/docs/about-market-data-api.md')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
