# Multi-Scale Regime Tensor Brief + Index Refresh — 2026-09-12 (loop #40)

## Fresh item: triple-timeframe MS-GARCH (abstract-level, verified)

`abs/2606.06190` (Jun 2026): three independent AR(1)-MS-GARCH models on
EUR/USD (daily/4H/hourly for macro/meso/micro), Filardo-style time-varying
transition probabilities at short horizons via composite stress indicators,
fused by outer product into a 27-state cross-scale probability tensor.
Calm/Turbulent/Crisis regimes statistically distinct; beats conventional
GARCH OOS (2015–25).

Relevance (bounded — FX-only, no direct application): the PORTABLE idea is
the cross-scale tensor — regime is not one state but a scale-stack, and
single-timescale regime labels (all of our current regime work) collapse
macro/meso/micro disagreements that the tensor keeps. Proposal: when the
regime bake-off (loop #9) runs, add a multi-scale contestant (daily +
hourly regime stacks on our universe) rather than only single-scale models.
TVTP-via-stress-indicators also ports as a transition-model upgrade.

## Index refresh (loops #31–#40 additions since the #30 capstone)

- #31 `scrapling-intraday-triptych` — intraday nulls ×3; feature-not-edge rule.
- #32 `scrapling-deep-hedging-audit` — ML-deployment protocol (mechanism,
  fragility map, distillation).
- #33 `scrapling-drawdown-restart` — live DD controller complement to the gate.
- #34 `scrapling-signature-trading` — path-signature features; analytic DD control.
- #35 `scrapling-kelly-fractional-metaCTA` — fractional sizing theory + crowding model.
- #36 `scrapling-multipair-statarb` — stack-audit rule from ablation honesty.
- #37 `scrapling-frequency-kelly` — concentration guardrail; frequency-as-parameter.
- #38 `scrapling-pairs-verdict` — pairs as crisis sleeve, not family.
- #39 `scrapling-volforecast-regime-routing` — regime routes, never predicts;
  matched-evaluation protocol.
- #40 this doc.

Backlog additions: multi-scale regime contestant (this loop); stack-audit
rule (#36); dominance-test guardrail (#37); feature-not-edge routing (#31);
distillation-before-promotion (#32).

## Repro (discovery query)

    # export.arxiv.org: cat:q-fin.ST+AND+all:%22volatility+forecasting%22+AND+all:regime (7 hits)

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
