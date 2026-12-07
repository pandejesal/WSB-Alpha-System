# Frequency-Kelly Brief: Concentration Guardrail + Assumption Audit — 2026-09-12 (loop #37)

From loop #35's Kelly query. `ar5iv.org/html/2004.12099v1` — OK, 36,926
chars (Hsieh/Barmish lineage — same control-theoretic school as loop #33's
drawdown-modulation paper).

## Substance (from cached full text)

Frequency-based Kelly: rebalancing frequency as an explicit optimization
parameter (not a fixed convention) with necessary-and-sufficient optimality
conditions; Extended Dominant Asset Theorem (all-in-one-asset iff dominance,
necessity now proved); data-driven all-in algorithm from the dominance test;
survivability/no-bankruptcy analysis included.

## Relevance to Default Project (two rules + one audit)

1. Concentration guardrail: Kelly-optimal all-in requires PROVED dominance.
   Any sizing output approaching single-name concentration must pass the
   dominance test first — otherwise fractional/diversified by construction
   (converges with loop #35's fractional prescription from the other side).
2. Frequency-as-parameter: rebalancing cadence belongs in the optimization,
   jointly with costs — monthly/quarterly is a choice to justify per family
   (loop #10's monthly re-estimation defense is one instance; make it the
   standard exhibit).
3. Assumption audit (authors' own future-work list, honestly disclosed):
   no shorting, i.i.d. returns, KNOWN return distribution — all three fail
   in our setting. The theory transfers as structure (dominance test shape,
   frequency parameterization), never as plug-in numbers. Data-driven
   Section-IV direction is the bridge to our empirical setting.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2004.12099v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
