# VRP-Rank Meets Falsification: Two Abstracts, One Lesson — 2026-09-12 (loop #28)

Fresh-scan query (walk-forward-flavored, 21 hits) returned two papers that
belong together. Both PDF-only (ar5iv = abs chrome; loop #9 rule held twice
more), but both abstracts are substantive.

## Paper 1: 0DTE VRP learning-to-rank (abstract-level)

`abs/2608.24786` (Aug 2026): LightGBM LambdaRank over a daily 9-candidate
cross-section (8 delta-targeted short puts + SKIP), path-aware Sortino
labels at 1-min resolution, margin-aware sizing, model-uncertainty
abstention, 4-window walk-forward 2021–24 + strictly held-out 2025 OOT.
Claims: OOT Sharpe 4.31–5.76 across 7 sizing methods, PSR 0.964, maxDD
-2.28% on the hold-out year.

Design ideas worth borrowing regardless of claim validity: SKIP-as-candidate
(abstention as a ranked action), uncertainty-driven abstention rule,
margin-aware (not just vol-aware) sizing, walk-forward PLUS held-out-year
protocol as the reporting standard.

Claim calibration (loop #15 instruments, applied): 4–5 Sharpe on 0DTE short
premium with -2.28% maxDD is an extraordinary regime-dependent profile —
2025 OOT is one year, one regime. Demands: multi-regime OOT, borrow/margin
stress (short-put margin expands in stress — the abstention rule must prove
it fires THEN), and search-count disclosure (9-strategy cross-section × 7
sizing methods = selection surface). File as lead, not evidence.

## Paper 2: systematic falsification of intraday OHLCV signals (abstract-level)

`abs/2605.04004` (May 2026): 14 intraday momentum families on MNQ 5-min data
(947 days, 2021–25), uniform criteria (OOS walk-forward, |t|≥2, ≥30 trades,
net-positive after 2pt round-trip friction, cross-year consistency). Result:
NONE pass all criteria. Best gross economics 0.07–1.50 pts/trade vs 2pt
friction — the edge is smaller than the toll. One family (gap-continuation
short, t=3.23, +14.52 pts net) fails on sample size (22 trades/3yrs).

The per-trade lens is the transferable instrument: express EVERY candidate's
edge as gross-per-trade vs round-trip friction before any Sharpe is quoted.
Most intraday ideas die at this step in one line — this paper is the
template for that one line. Also corroborates loop #23's boundary (no
intraday timing edge) from an independent, non-LLM direction.

## The one lesson

Paper 1 shows the protocol done right (abstention, margin-awareness,
held-out year) attached to claims needing deflation; Paper 2 shows the same
protocol family returning NULL — and publishes it. Our hunt factory needs
both outputs: the ranked candidates AND the falsification ledger. A loop
that only ever promotes is a search-luck machine (loop #15); the falsified
families list is equally a deliverable.

## Repro (discovery query)

    # export.arxiv.org/api/query?search_query=cat:q-fin.CP+AND+all:%22walk-forward%22 ... (21 hits; AND/OR precedence is loose — screen manually)

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
