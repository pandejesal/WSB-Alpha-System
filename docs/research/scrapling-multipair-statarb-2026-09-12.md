# Multi-Pair Stat-Arb Brief: Stack Anatomy + Ablation Honesty — 2026-09-12 (loop #36)

From loop #35's Kelly query. `ar5iv.org/html/2406.10695v1` — OK, 95,990
chars (Slepaczuk group, 33pp, S&P 500 constituents via Yahoo, OOS
03.2006–12.2022). Graph-clustering multi-pair stat-arb (Cartea 2023 base,
decreased frequency) + ML-ensemble signal filter (MLP/HGB/Ada/LogReg/SGD on
Brier+Precision) + Kelly sizing + time-variant TP/SL + likelihood-weighted
positions.

## The ablation honesty (the point of this brief)

Sensitivity analysis (verified in text): TP/SL modifications cut vol and
returns "by roughly the same factor" — Calmar/Sortino gains marginal, "the
strategy is not sensitive to the removal of these modifications." Ensemble
weights "selected for the base case were the optimal ones" (read: tuned).
So the stack's headline outperformance rests on base + ML-filter + Kelly,
with two advertised enhancements contributing ~nothing. The authors report
this plainly — exemplary, and exactly the ablation discipline loop #23
asked of our debate engine.

## Relevance to Default Project

- Stack-audit rule for the hunt factory: every multi-layer strategy must
  ship a removal ablation (performance WITHOUT each layer). Layers that
  don't move net metrics get deleted, not documented — complexity that
  doesn't pay is overfitting surface (loop #15).
- Data note: Yahoo Finance constituents — our Alpaca-only venue rule means
  any replication re-sources data first; constituent-history (not current
  S&P 500 list) is the PIT-correct universe construction, worth copying.
- Likelihood-weighted positions + time-variant TP/SL are exits research
  (cf. `docs/research/XGBOOST-EXITS` thread) — take as exits-design leads,
  with the marginal-gains caveat attached.
- Frequency note: decreasing Cartea's frequency was a core modification —
  turnover control by design, loop #17-compatible.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2406.10695v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
