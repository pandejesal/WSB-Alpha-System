# DeePM + Spatio-Temporal Momentum: Cost-Rigorous ML Macro — 2026-09-12 (loop #27)

Fresh-scan query (`q-fin.TR + transaction cost + backtest`, 9 hits,
ElementTree-parsed) surfaced two high-value papers. Also closes loop #25's
open failure: its ET crash was a namespace bug — `totalResults` lives in the
opensearch namespace (`http://a9.com/-/spec/opensearch/1.1/`), not Atom.
R4 rule: declare both namespaces.

## Lead paper (full text, live this session)

`ar5iv.org/html/2601.05975v1` — "DeePM" (Wood, Oxford-Man, Jan 2026). OK,
148,251 chars. Three mechanisms: Directed Delay / Causal Sieve (prioritize
causal impulse-response over data freshness for async global markets),
Macroeconomic Graph Prior (static sector graph regularizing cross-asset
dependence), SoftMin-EVaR objective (differentiable worst-window penalty).

Headline results (from cached full text): Net Sharpe 0.93 with graph prior
vs 0.79 pure attention (structure beats pure learning OOS); EVaR loss beats
mean-variance/pooled by avoiding low-vol-regime overfit and the "inertia
trap"; ~2x net risk-adjusted returns on 50 futures 2010–2025.

Cost treatment — the most rigorous in our whole series: appendix Structural
Minimum Cost Model, `c_i ≈ max(C_floor, C_struct,i × λ_i)` from tick-size
theory (Harris 2003) + per-contract liquidity scalars. Costs are
per-instrument structural floors, not a single bps convention — strictly
stronger than loop #17's table and the standard this loop series should now
cite as best practice.

## Second paper (abstract-level)

`abs/2302.10175` — Spatio-Temporal Momentum (same group lineage): single
fully-connected layer unifying TSMOM + cross-sectional momentum, 46 US
equities + 12 index futures. Implication for us: our us_momentum (cross)
and trend families (time-series) may be one joint problem — a one-layer
joint model is the cheap experiment before any deep architecture.

## Relevance to Default Project

- EVaR/worst-window objective maps directly onto our maxDD gate philosophy:
  optimize the adverse window, not the average. Candidate loss/objective for
  any evolve-loop ML family.
- Graph-prior lesson (0.93 vs 0.79) is priors-beat-parameters evidence for
  the hunt factory: economic structure first, learning second. Pre-registered
  structure (their sector graph) is also loop #15-compatible.
- Filtration-compliant delays (no peeking at async closes) belong next to
  loop #15's PIT discipline as the量化 async-data rule.
- Cost-model upgrade path: per-instrument tick-floor + liquidity scalar
  replaces single-bps convention when the costing review happens.

## Repro (fresh-scan with fixed namespaces)

    python -c "
    import urllib.request, xml.etree.ElementTree as ET
    u = ('https://export.arxiv.org/api/query?search_query=cat:q-fin.TR+AND+all:%22transaction+cost%22'
         '+AND+all:backtest&sortBy=submittedDate&sortOrder=descending&max_results=8')
    raw = urllib.request.urlopen(urllib.request.Request(
        u, headers={'User-Agent': 'WSB-Alpha-Research/1.0'}), timeout=30).read()
    root = ET.fromstring(raw)
    ns = {'a': 'http://www.w3.org/2005/Atom', 'os': 'http://a9.com/-/spec/opensearch/1.1/'}
    print(root.find('os:totalResults', ns).text)"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
