# Verified Gate Gap + Kelly/VIX Sizing Brief — 2026-09-12 (loop #6)

Two items this cycle: (1) verify loop #5's four "candidate additions" against
the actual gate docs instead of leaving them as hedges; (2) ingest the second
paper from loop #4's shortlist.

## 1. Gap verification (grep, fresh this session)

Searched `docs/GATESPEC_TRACKS.md`, `docs/GATESPEC38_TRACKS.md`,
`docs/OPTIMIZATION_PLAYBOOK.md`, `docs/HUNT_PROTOCOL.md` for:
`equivalence | claim-exclusion | positive control | INCONCLUSIVE |
benjamini | survival | leverage`.

Result: ZERO substantive hits. The single match is an incidental
"leveraged/derivative yield" phrase in GATESPEC38_TRACKS.md:219. Confirmed:
- No equivalence / claim-exclusion machinery anywhere in the gate docs.
- No third verdict — registry outcomes are binary (promote/refute), so
  underpowered-but-real edges are indistinguishable from refuted noise.
- No positive-control requirement on methodology changes.
- No leverage-scenario survival test (only maxDD).

Loop #5's four items graduate from "candidates to evaluate" to verified gaps.
Suggested severity ordering if queued as work: positive-control harness first
(cheapest, guards all future gate edits), INCONCLUSIVE verdict second
(registry schema change — needs design), equivalence testing third
(methodology upgrade), survival scenarios last (only binds under margin,
which no live family uses).

## 2. "Sizing the Risk" full text (live fetch, this session)

`ar5iv.org/html/2508.16598v1` — OK, 137,494 chars via ScraplingProvider
(Wysocki, UW Warsaw; SPXW 0–5 DTE put-writing; Kelly vs VIX-rank sizing vs
hybrid; in-sample + out-of-sample validation).

Findings relevant to the Kelly/VRP thread:
- Moneyness + DTE dominate sizing performance; estimator choice and memory
  length matter less. Far OTM (5–10%) > ATM on risk-adjusted basis.
- 0–1 DTE: highest information ratios, favorable drawdowns. 5 DTE: highest
  absolute returns. Classic risk/return slope across expiry.
- Hybrid Kelly–VIX sizing balances return with drawdown control, notably in
  low-vol regimes (2024-type). Directly supports a regime-conditioned Kelly
  fraction rather than full-Kelly or fixed-fraction — cross-reference with
  `fred_macro_provider` regime work and the position-sizer review.
- Scope note: SPX index options only; harvesting VRP via short-dated OTM
  puts is a different instrument than any current equity family — treat as
  sizing-methodology input, not a strategy to clone.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2508.16598v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
