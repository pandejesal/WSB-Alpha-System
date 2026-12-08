# Drawdown Modulation + Restart: The Live-Risk Complement to Our Gate — 2026-09-12 (loop #33)

Drawdown-control query (2 hits) → lead paper full-text via ar5iv: OK, 34,424
chars (`ar5iv.org/html/2303.02613v1`; first attempt died on DNS getaddrinfo,
90s-backoff retry succeeded — transient class, same as #23). IFAC World
Congress 2023, equity-ETF + crypto evidence, nonzero-cost robustness claimed.

## Substance (from cached full text)

Drawdown modulation (Barmish lineage): position scaler that guarantees max
percentage drawdown ≤ prespecified limit for all time, with probability one.
The catch (authors' own): near the limit the policy degenerates into a
stop-loss — capital preserved, recovery participation forfeited. Fix: a
data-driven RESTART mechanism that re-engages after drawdown events,
auto-tuning performance. With restart: superior performance to no-restart,
even with nonzero transaction costs.

## Relevance to Default Project (gate vs controller distinction)

Our maxDD<15% is a SELECTION gate — it filters strategies by historical
drawdown. This paper is the other half: a POSITION-level controller that
enforces a drawdown cap live, with a restart rule so the cap doesn't become
a permanent stop-out at the worst moment. Both halves matter because a gate
says "this strategy stayed under 15% in the past" while modulation says "and
it cannot exceed X% tomorrow, w.p.1."

Concrete proposal: evaluate modulation+restart as the live-risk wrapper for
paper-status families — set the controller limit at the gate limit (15%),
backtest gate+controller JOINTLY (controller changes the return path, so
gate metrics must be recomputed under it, not bolted on after), and treat
the restart rule's re-engagement timing as a tuned parameter with its own
OOS validation (restart too eager = whipsaw costs; too slow = missed
recovery — the paper's tradeoff, our loop #17's costing applies).

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2303.02613v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
