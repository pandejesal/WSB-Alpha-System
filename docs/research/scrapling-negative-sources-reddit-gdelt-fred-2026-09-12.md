# Scrapling Negative Results: Reddit / GDELT / FRED — 2026-09-12 (loop #3)

Question: can the plain-tier `ScraplingProvider` (urllib + Adaptor, no
browser, no keys) serve the sentiment/macro research sources? Tested live,
with a 90s-backoff retry + a browser-UA control probe.

## Results (real tool output, this session)

| # | URL | Attempt 1 | After 90s backoff / control |
|---|-----|-----------|------------------------------|
| 1 | `reddit.com/r/wallstreetbets/hot/.json?limit=3` | 403 Blocked | 403 Blocked EVEN with full browser UA (control probe) |
| 2 | `api.gdeltproject.org/api/v2/doc/doc?...maxrecords=5&format=json` | 429 Too Many Requests | 429 again after 90s backoff |
| 3 | `fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10` | read timed out (30s) | read timed out again |

## Diagnosis

1. Reddit: the browser-UA control also 403s, so this is NOT a User-Agent
   policy issue — it is IP-level blocking (egress IP reputation / Reddit's
   bot wall against unauthenticated scraping). Public `.json` endpoints are
   dead from this host regardless of headers. No plain-tier workaround exists;
   StealthyFetcher/browser tier would only burn resources against the same wall.
2. GDELT: persistent 429 across requests 90s+ apart points to IP-level
   throttling of anonymous access from this egress, not per-request rate.
   Single slow requests still refused.
3. FRED CSV: repeated 30s read timeouts on `fredgraph.csv`. Endpoint
   unreachable via plain HTTP from this host (whether block or path
   degradation is indistinguishable — either way, unusable).

## Grounding in repo (verified by grep this session)

- `src/data/providers/reddit_provider.py` already uses PRAW with
  `reddit_client_id` / `reddit_client_secret` (OAuth, authenticated).
- `src/risk/fred_macro_provider.py` exists as the keyed FRED path.
- `src/alpha/wsb_{sentiment_alpha,alpha_legacy}.py` label PRAW the
  "[PAID/KEY]" tier explicitly.

## Conclusion

Three negative results that validate existing architecture: for Reddit, GDELT,
and FRED there is no free plain-scraping lane from this environment — the
repo's authenticated/keyed paths (PRAW-OAuth, FRED API key, GDELT via queued/
keyed access or the existing `scripts/debug_gdelt_api.py` investigation) are
not optional conveniences, they are requirements. Do NOT route these three
sources through `ScraplingProvider`; keep it scoped to what loops #1–#2 proved
working (arXiv abs/API, `docs.alpaca.markets` markdown, generic static pages).

Recommended source routing (summary of loops #1–#3):

| Source | Path |
|---|------|
| arXiv papers / search | ScraplingProvider (abs pages + export.arxiv.org API) |
| Alpaca docs | llms.txt index + per-page `.md` on docs.alpaca.markets |
| SEC EDGAR | data.sec.gov JSON with contact UA (loop #1 probe) |
| Reddit sentiment | PRAW OAuth only — never plain scrape |
| FRED macro | API key via fred_macro_provider — never plain scrape |
| GDELT news | keyed/queued access — never anonymous plain scrape |

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    p = ScraplingProvider()
    try: p.fetch_content('https://www.reddit.com/r/wallstreetbets/hot/.json?limit=3')
    except Exception as e: print('expected:', type(e).__name__, str(e)[:120])"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
Prior loops: `scrapling-provider-field-test-2026-09-12.md`,
`scrapling-followup-docs-md-arxiv-2026-09-12.md`.
