# Slow Momentum + Fast Reversion (CPD-DMN) Brief — 2026-09-12 (loop #18)

From loop #14's queued list (#4). `ar5iv.org/html/2105.13727v3` — OK, 55,708
chars via ScraplingProvider (Wood/Roberts/Zohren, Oxford-Man). Same group as
loops #14/#17, completing their trilogy.

## Design idea (the value of this paper)

Online changepoint detection module inside a Deep Momentum Network: the CPD
emits changepoint LOCATION + SEVERITY, and the network learns to balance two
sub-strategies — slow momentum (persisting trends, no overreaction to local
moves) vs fast mean-reversion (flip fast at turning points, flip back).
TSMOM's known failure (bad bets right after momentum turning points, e.g.
2020 crash) is addressed structurally: severity-scored regime response rather
than fixed lookbacks. Vol-rescaled to 15% target for comparability; 50-asset
(realistic) portfolio instead of the full 88.

## Costing caveat (same pattern, verified in text)

"We focus on raw predictive power of the model and do not account for
transaction costs at this stage" — costs deferred to appendix + companion
paper [1] (= the Momentum Transformer, loop #17, which showed what happens:
death by 1.5–3bp). A fast-flipping mean-reversion sleeve is inherently
higher-turnover than slow momentum, so its gross figures deserve MORE cost
skepticism, not less. Break-even-bps (loop #17) applied per-sleeve would
settle it.

## Trilogy synthesis (loops #14 + #17 + #18, one group, one story)

| Paper | Contribution | Cost status |
|---|---|---|
| CPD-DMN (2105.13727) | severity-scored slow/fast balance | deferred |
| Momentum Transformer (2112.08534) | attention > LSTM; cost table | REPORTED (dies 1.5–3bp) |
| X-Trend (2310.10500) | few-shot regime transfer | future work |

Read together: the group moved from deferring costs → reporting them →
proposing cost-in-loss as future work. The arc validates our loop stance
(costs are the binding constraint on every ML-trend claim) and gives the
evolve loop a ready-made design ladder: CPD severity gating (cheap, rule-based
first) → attention architectures → cross-asset transfer — each step costed
with break-even-bps before proceeding.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2105.13727v3')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
