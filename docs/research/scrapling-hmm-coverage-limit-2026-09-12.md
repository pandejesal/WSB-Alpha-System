# Coverage Limit: No-HTML Papers + HMM Regime Brief (Abstract-Level) — 2026-09-12 (loop #9)

## Coverage finding (new, bounds the ar5iv lane)

`ar5iv.org/html/2605.27848v1` returned only 5,595 chars of abs-page chrome —
ar5iv has NO rendered HTML for this paper (its HTML conversion fails on some
sources). Control probes: `arxiv.org/html/2605.27848v1` → 404; abs page →
5,591 chars OK. Conclusion: full-text ingestion via ar5iv is opportunistic,
not universal. Research-queue rule: try ar5iv HTML first; on <~10KB or
abs-chrome signature, fall back to abstract-only and flag the paper as
PDF-only (PDF parsing is out of scope for the plain-tier provider — a future
lane, not this loop).

## HMM regime paper (abstract-level brief)

"Regime-Based Portfolio Allocation Using HMMs and RL" (abs/2605.27848,
May 2026). Framework, from the abstract:
- 3-state Gaussian HMM (low-vol / transitional / high-vol), order selected
  by BIC, on daily SPY/TLT/GLD 2004–2025. Regimes persistent with
  state-dependent returns.
- State-conditional finding: SPY dominates stable regimes; TLT + GLD protect
  in stress. Regime-conditioned rotation rules motivated directly.
- Evaluation: 30% OOS window with one-day execution lag (no look-ahead).
  Both HMM allocations beat passive SPY; RL policy best Sharpe + materially
  lower drawdowns, still interpretable via discrete regime-dependent actions.

## SJM (loop #7) vs HMM (this loop) — head-to-head notes for regime work

- Same job (identify the current regime for allocation), different machinery:
  SJM = penalized temporal clustering on factor active returns; HMM =
  probabilistic state model on ETF returns, BIC-selected.
- The HMM paper's own honesty baseline: rule-based rotation ALSO beats SPY —
  the regime signal carries the value, RL is incremental. Pairs with loop #8's
  lesson 1 (benchmark against the simple rule first).
- Practical implication for `regime_detection`: trial BOTH on the same
  data with the same OOS + execution-lag protocol and keep the one with
  fewer whipsaw transitions (SJM's transition penalty vs HMM persistence are
  two answers to the same turnover problem). Do not stack them without proof
  of independent information (cf. loop #7's low-cross-correlation check —
  rerun that test for SJM-vs-HMM signals before combining).

## Series status

Shortlist ingestion: 4 full texts + 1 abstract-level (this paper, PDF-only).
Remaining: Bayesian-cointegration low-vol (2407.10175) — try ar5iv next loop;
expect the same coverage lottery.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://arxiv.org/abs/2605.27848')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
