# Scrapling Provider Field Test — 2026-09-12

Loop research task: empirically exercise the installed Scrapling stack
(`scrapling==0.4.15`, `Adaptor` import verified) against research URLs the
trading system actually needs, via the repo's own
`src/research/scrapling_provider.py` (`ScraplingProvider.fetch_content`,
cache-first plain tier: stdlib urllib + `scrapling.parser.Adaptor`).

## Method

Ran live, from `WSB-Alpha-System-build`, `PYTHONPATH=.`:

    from src.research.scrapling_provider import ScraplingProvider
    p = ScraplingProvider()
    p.fetch_content(url)   # for each URL below

Follow-up probe: `data.sec.gov` JSON endpoint with SEC-compliant contact UA.

## Results (real tool output, this session)

| # | URL | Result |
|---|-----|--------|
| 1 | `https://arxiv.org/abs/2407.01667` | OK — 4,514 chars, title/abstract text extracted cleanly |
| 2 | `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001318605&type=10-K` | FAIL — `RuntimeError: scrapling fetch failed: HTTP Error 403 Forbidden` |
| 3 | `https://alpaca.markets/docs/market-data` | OK — 11,159 chars extracted |
| 4 | `https://data.sec.gov/submissions/CIK0001318605.json` (contact UA probe) | OK — 162,409 bytes, Tesla CIK JSON (`sic 3711 Motor Vehicles…`) |

Cache check: `docs/data/scrape_cache/` gained entries for the two OK fetches
(cache-first works — repeat runs cost zero network).

## Findings

1. arXiv abs pages: plain tier is sufficient. No browser/stealth needed.
   Research queue can fetch paper pages directly.
2. Alpaca docs fetch works AND the page itself advertises a better path:
   `https://docs.alpaca.markets/us/llms.txt` index, plus "append .md to any
   documentation page URL". Prefer `.md` / `llms.txt` over HTML scraping for
   Alpaca docs — cheaper, cleaner, structured.
3. SEC `cgi-bin/browse-edgar` 403 is a User-Agent policy block, NOT a
   scrapling parse failure. The provider's hardcoded UA
   (`WSB-Alpha-Research/1.0 (paper research)`) is rejected by SEC.
   The `data.sec.gov` JSON API succeeds with a contact-format UA
   (`Name contact@domain`, per SEC fair-access rules). Tesla 10-K metadata
   confirmed retrievable (162 KB JSON).
4. Implication for 13F / filing pipelines (`cycle3_13f_*` scripts): route EDGAR
   through `data.sec.gov/submissions/CIK*.json` with contact UA, not through
   `cgi-bin` HTML + generic UA.

## Recommendations (for Default Project)

- R1 (small fix): give `ScraplingProvider` a SEC-compliant contact UA, or a
  per-host UA override for `sec.gov` / `data.sec.gov`. Unblocks EDGAR HTML.
- R2 (preferred for filings): add a JSON-first EDGAR path — fetch
  `data.sec.gov/submissions/CIK{padded}.json`, parse accession numbers, then
  fetch filing documents. Skip HTML scraping for this source entirely.
- R3 (docs): for Alpaca documentation, fetch the `.md` variant of the page
  (or `llms.txt` index) instead of HTML — note in `GOOGLE_SPARK_CRON_…` /
  research-queue docs wherever Alpaca URLs are listed.
- No change needed for arXiv: current plain-tier path is proven working.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://arxiv.org/abs/2407.01667')))"

Environment: Python 3.11.15, scrapling 0.4.15, Windows host, 2026-09-12.
Scrapling source checkout: `Default Project/Scrapling/` (upstream D4Vinci/Scrapling).
Repo provider: `WSB-Alpha-System-build/src/research/scrapling_provider.py`.
