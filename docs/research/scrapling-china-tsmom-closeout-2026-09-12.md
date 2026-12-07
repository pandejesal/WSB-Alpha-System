# China TSMOM/Contrarian Brief: Reading List 7/7 Closed — 2026-09-12 (loop #21)

Last item on loop #14's list (#7). `ar5iv.org/html/1702.07374v1` — OK, 66,116
chars via ScraplingProvider (Shi et al., 2017, SHCI/SZCI/CSI 300).

## Substance (from cached full text)

- Term structure: time-series momentum in the SHORT run, contrarian effect in
  the LONG run, in Chinese indices. Momentum decays into reversal as
  lookback/holding extend — strategy choice is a horizon parameter, not an
  identity.
- Sensitivity: profitability highly dependent on look-back AND holding
  periods AND firm characteristics (higher price, higher market value, lower
  trading volume → more profitable TSMOM).
- Authors' puzzle: measured efficiency looks HIGHER than the US; attributed
  to data frequency, framed under Adaptive Markets Hypothesis.

## Relevance to Default Project (bounded — US-only venue)

No direct application (Alpaca-only, US equities): do not import parameters.
Two generalizable points:
1. Momentum-then-reversal term structure corroborates loop #4's herding
   paper and loop #18's turning-point problem from an independent market:
   every trend family should specify the holding horizon at which it flips
   from momentum to reversal exposure — or prove it doesn't.
2. Lookback/holding-period sensitivity surface should be a standard exhibit
   for any trend-family proposal (heat map, not a single picked pair) —
   this paper is the citation for requiring it.

## Loop #14 list: 7/7 CLOSED. Series totals

21 docs in `docs/research/scrapling-*`: 3 tool-capability, 2 routing/coverage,
16 paper briefs across momentum, low-vol, PEAD, VRP, sentiment, CTA/trend,
honest evaluation. All from live fetches; all cached under
`WSB-Alpha-System-build/docs/data/scrape_cache/` for zero-cost re-read.

The self-generated mandates (shortlist, queued lists) are now complete.
Fresh research remains possible indefinitely (new papers, SSRN lane,
uncovered SMC/dual-momentum specifics), so the loop stays open — but the
backlog it created for the project is: gate-gap implementations (#6),
break-even-bps adoption (#17), trial-ledger completeness check (#15),
horizon-split sentiment replication (#11), regime-model bake-off (#9).

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/1702.07374v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
