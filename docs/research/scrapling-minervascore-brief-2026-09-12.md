# MinervaScore Brief: A 5-Gate Robustness Grade to Compare Against Ours — 2026-09-12 (loop #16)

Follow-through on loop #15's queued complement. `ar5iv/html/2608.23808v2` =
abs chrome only (PDF-only, loop #9 rule applied); brief built from the full
abstract via `arxiv.org/abs/2608.23808` (live fetch, this session).

## Paper substance

"MinervaScore" (Aug 2026): post-selection robustness grade combining four
established quantities — Deflated Sharpe Ratio, Probability of Backtest
Overfitting, Superior Predictive Ability (White), Minimum Track Record Length —
plus a regime-stability diagnostic. Components converted to signed margins
from admissibility thresholds, aggregated, mapped to 0–100 display. Display
tied to a binary Robustness Seal: 80+ shown ONLY when all five gates pass.
Calibrated on 359,062 production backtest records.

Two results, reported with unusual honesty:
- Synthetic markets (known ground truth): AUROC 0.989 at headline difficulty
  — but improvement over corrected-DSR-alone is MODEST. The composite
  barely beats its best component.
- Pre-registered real-market test: NO significant forward relationship
  (Spearman 0.013, one-sided permutation p = 0.40) in a low-surviving-edge
  population. Authors present it as "an auditable validation and reporting
  layer, rather than evidence of" profit — the null forward result is IN the
  abstract.

## Relevance to Default Project (direct gate-spec comparison)

Our gates (Sharpe > threshold, maxDD cap, p-value) vs Minerva (DSR, PBO, SPA,
MinTRL, regime-stability): different instruments for the same job. Takeaways:

1. Signed-margins aggregation > binary pass/fail per gate. Our registry
   records pass/fail; Minerva records HOW FAR each gate cleared. Margins let
   downstream comparison rank two passing strategies — binary gates cannot.
   Cheap schema upgrade with real selection value.
2. The Seal rule (headline score gated on ALL sub-gates passing) is the
   anti-cherry-picking device our reporting lacks: no single-metric headlines
   unless everything passes. Adopt as reporting policy, not just code.
3. "Ranks statistical support, NOT probability of future profit" — the exact
   framing our registry status field should carry. Paper-status means
   support-ranked, never profit-promised. Consider renaming/annotating
   accordingly.
4. Sobriety data point: even a 5-instrument composite with 0.989 synthetic
   AUROC shows zero forward rank correlation in depleted-edge populations.
   Calibrates what our own gates can claim — validation grades buy auditability,
   not alpha. Pairs with loop #15's "certifies benchmarks, rejects
   discoveries" as the two-paper honest-evaluation core.
5. Modest-gain-over-DSR warning: before stacking more tests onto our gates,
   note the best composite barely beat DSR-alone. Each added gate must prove
   marginal value (loop #6 positive-control harness applies to gate changes
   themselves).

## Threads now covered (16 loops)

Tool capability (#1–#3) · momentum/low-vol papers (#4–#10) · PEAD (#11) ·
VRP/quality (#12) · WSB sentiment (#13) · CTA/trend (#14) · honest
evaluation + robustness grading (#15–#16). Remaining universe threads without
arXiv coverage: SMC, dual_momentum specifics, ManAHL internals (proprietary
by nature — arXiv is the wrong venue; industry papers/SSRN would be the lane).

## Repro (discovery query)

    # https://export.arxiv.org/api/query?search_query=cat:q-fin.ST+AND+all:%22backtest+overfitting%22&sortBy=submittedDate&sortOrder=descending&max_results=10

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
