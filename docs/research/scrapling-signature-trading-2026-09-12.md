# Signature Trading Brief: Path-Features Unification, Theory-Grade — 2026-09-12 (loop #34)

Second hit from loop #33's query. `ar5iv.org/html/2308.15135v2` — OK, 164,581
chars via ScraplingProvider (Kalsi/Sström?/Lyons-group lineage; Perez thesis
foundation). Rough-path signatures as strategy representation.

## Substance (from cached full text)

Strategies = linear functionals on path signatures ("Sig-Trading"): encodes
whole-path evolution (momentum and mean-reversion are inherently path
features) into portfolio optimization with CLOSED-FORM mean-variance solution
+ drawdown control derived inside the formula (finite horizon). Unifies
momentum, mean-reversion, pairs, exogenous-signal trading under one
"Signature Efficient Frontier"; examples on synthetic + market data.

## Validation gap (verified by grep)

`out-of-sample` ABSENT. "Transaction cost" hits are bibliography entries only
(Gârleanu-Pedersen et al. cited, not implemented). This is a theory +
in-sample demonstration paper: representation power proven, tradability not
attempted. Cite accordingly — never as performance evidence.

## Relevance to Default Project

- Family-design input: signature features (iterated integrals of price/signal
  paths) are a principled alternative to hand-rolled lookback windows for
  trend/momentum families — fixed-length signature truncation = compact
  path memory. Cheap to trial as features inside existing families before
  adopting the full framework.
- Closed-form drawdown control pairs with loop #33's modulation controller:
  #33 enforces the cap live via position scaling; Sig-Trading bakes it into
  the optimal policy analytically. Two implementations of the same guarantee —
  evaluate which survives costs better (both need break-even-bps, #17).
- The unification claim (momentum + mean-reversion + pairs = one frontier)
  supports loop #27's joint-model note: our separate families may be slices
  of one path-dependent problem. Long-range research direction, not a ticket.
- Validation rule enforced: any Sig-Trading trial inherits OOS + cost
  requirements from day one — the paper supplies neither.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2308.15135v2')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
