# Momentum Transformer Brief: The Cost Table That Quantifies Everything — 2026-09-12 (loop #17)

From loop #14's queued list (#3). `ar5iv.org/html/2112.08534v3` — OK, 79,987
chars via ScraplingProvider (Wood et al., Oxford-Man, 1995–2020 backtest).
Unlike X-Trend, this paper REPORTS net-of-cost tables — the numbers our loops
kept demanding.

## The cost table (their Table 10, portfolio Sharpe 2015–2020 by cost in bps)

| Model | 0.0 | 0.5 | 1.0 | 1.5 | 2.0 | 2.5 | 3.0 |
|---|---|---|---|---|---|---|---|
| LSTM portfolio | 0.82 | 0.51 | 0.20 | -0.12 | -0.43 | -0.74 | -1.05 |
| Transformer portfolio | 1.53 | 1.26 | 0.99 | 0.72 | 0.45 | 0.18 | -0.09 |

LSTM dies at 1.5bp. Transformer survives to ~2.5bp and dies at 3bp. The
gross-to-net collapse is total: a 1.53 Sharpe system is one bad cost
assumption from worthless. Method note: turnover regularizer folded into the
loss function [8] — costs handled in TRAINING, not as an afterthought overlay.

Other findings: attention models learn longer (1-year) patterns vs LSTM;
robust through the COVID crash; TFT best overall but plain Transformer won
during the crash itself → authors suggest ensembling across architectures by
asset class/regime. Attention maps segment into regimes with weight on
momentum turning points (interpretability claim for the "interpretable"
title).

## Relevance to Default Project

- This table is the exhibit to attach to every costing discussion: print it
  wherever fixed-bps conventions are documented. Our loops' repeated
  "pre-cost Sharpe means nothing" now has a published calibration curve —
  Sharpe halves roughly every 1bp for these architectures.
- Break-even-bps as a gate metric: instead of (or alongside) fixed-cost
  Sharpe, report the cost level at which a candidate's Sharpe hits zero
  (Transformer ≈ 2.7bp, LSTM ≈ 1.3bp here). Break-even-bps is directly
  comparable across families and robust to cost-model arguments — it turns
  the cost debate from "your bps are wrong" into "beat 2bp and we talk."
- Turnover-regularized training as the standard for any ML-based family:
  cost in the loss, not in the report.
- Ensemble-by-regime suggestion converges with loop #7 (SJM) and #9 (HMM):
  architecture/regime-conditioned model selection, not one model everywhere.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2112.08534v3')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
