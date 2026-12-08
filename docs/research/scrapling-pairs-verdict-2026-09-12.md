# Pairs Trading Verdict: Bear-Market Sleeve + Robust Alternative — 2026-09-12 (loop #38)

Pairs/cointegration query (6 hits) → two complementary papers, both verified.

## Paper 1: Gold Standard pairs on trial (full text)

`ar5iv.org/html/2010.01157v1` — OK, 22,557 chars (Fil, Oxford, US equities
1990–2020 incl. COVID). Distance + cointegration methods, tuned, vs market:
FAILS to outperform overall — but performs VERY strongly in crises (incl.
COVID). Gatev-1999 baseline params "essentially outdated," especially for
cointegration; optimal formation/trading params track market conditions;
formation-stage still viable with adapted rules. Costs addressed in-text.

Verdict for our universe: classic pairs is not a standalone family — it is
a REGIME-CONDITIONAL sleeve (bear-market/crisis alpha, benchmark-lag
otherwise). Promotion logic inverted: deploy on crisis-regime signal, not
unconditionally. Params must be regime-adaptive (static Gatev params are
the documented failure mode).

## Paper 2: robust stat-arb DNN (abstract-level)

`abs/2203.03179`: pair-free robust stat-arb under model ambiguity — ambiguity
sets built from market data, no cointegration identification, claimed
profitable at 50 dimensions / crises / cointegration breakdown. The
constructive counterpart to Paper 1's null: if pairs must be traded, trade
them without depending on identified pairs. Cost/scrutiny treatment unknown
(abstract only) — loop #15 instruments apply before any weight.

## Relevance to Default Project

- Any mean-reversion/pairs proposal inherits Paper 1's verdict as prior:
  unconditional expectation = benchmark-lag; burden of proof is
  crisis-conditional edge + regime-adaptive params.
- Crisis-sleeve design: pairs as tail-risk-sentinel complement (GATESPEC38
  Track 4 language exists — this paper is its empirical backing).
- Robust-ambiguity framing (Paper 2) converges with loop #27's EVaR
  worst-window objective: optimize the adverse case, not the average.

## Repro (discovery query)

    # export.arxiv.org: cat:q-fin.TR+AND+all:%22pairs+trading%22+AND+all:cointegration (6 hits)

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
