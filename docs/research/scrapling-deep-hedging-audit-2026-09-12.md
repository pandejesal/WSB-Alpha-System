# Deep Hedging Audit: Mechanism, Fragility Map, Distillation — 2026-09-12 (loop #32)

`ar5iv.org/html/2605.21696v1` — OK, 84,909 chars via ScraplingProvider
(Zernikov, 34pp, code + replication package). TD3 deep hedging vs
daily-updated Black–Scholes delta on SPX options, 2015–2023 walk-forward.

## What the paper actually does (beyond the horse race)

1. Mechanism: the agent learns a systematic delta haircut (short less
   underlying on long SPX calls), EXPLAINED by spot↔implied-vol co-movement —
   declines cushioned by higher IV need smaller shorts for downside
   objectives. Named channel, not black box.
2. Fragility map: 2022 adverse states punish the underhedge (vol channel
   doesn't compensate); 2023 spot-dominated P&L makes residual exposure
   costly under ordinary variance. Failures identify the regimes AND metrics
   where the correction stops helping — the paper ships its own boundary
   conditions.
3. Symbolic distillation: neural policies compressed to closed-form formulas,
   traded OOS, preserving reward/downside-variance/CVaR edge (sometimes
   sharpening it) — while inheriting the same fragility. Auditability without
   performance tax, but also without robustness gain.

## Relevance to Default Project (the ML-deployment protocol)

This paper is the deployment template for ANY evolve-loop ML family:
(a) mechanism analysis before promotion — what economic channel does the
model exploit, in words; (b) fragility map — the regimes/metrics where it
breaks, published with the candidate; (c) symbolic distillation — compress
to auditable closed form and re-validate OOS before any paper status.
A neural policy that can't be distilled to something explicable stays in
research. Note the honesty structure matches loops #15/#16 (boundaries
held, failures reported) and the cost mentions are present though not
central — apply break-even-bps (#17) to the distilled formulas, not the
neural headline.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2605.21696v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
