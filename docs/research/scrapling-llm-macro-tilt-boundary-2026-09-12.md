# LLM Strategy Agents: Macro-Tilt Value + Intraday Anti-Value — 2026-09-12 (loop #23)

Follow-through on loop #22's queued titles, with abs-verification (loop #22's
lesson applied — and it caught TWO more misalignments: neither queued title
survived the abs-check; the real titles/abstracts below are authoritative).

## Paper 1: LLMs as constrained macro-interpretation layer (full text)

`ar5iv.org/html/2606.08283v1` — OK, 81,222 chars (first attempt: ar5iv
connection drop; 60s-backoff retry succeeded — transient, not coverage gap).
Commodity-ETF portfolio, 124 weekly rebalances across the 2023 rate peak +
2024–25 soft landing. Identical FRED macro z-scores + identical portfolio
engine for all arms; ONLY the macro→tilt mapping differs (Hawkish / Dovish /
Debate LLM agents vs deterministic z-score Rule Agent).

Results (from cached full text + verified abstract):
- All three LLM arms beat the Rule Agent in Sharpe; Hawkish +0.044, Debate
  +0.040 (p < 0.10, block bootstrap); net-of-cost edge vs passive
  inverse-vol benchmark holds to 30bp one-way.
- Honest caveats IN the conclusion: gains concentrate in the soft landing;
  strongest comparisons DO NOT survive conservative multiple-testing
  adjustment; Debate adds NO deliberation premium over the best single
  agent — its value is stability (prior-averaging when regime
  interpretation is uncertain).
- Authors' framing: "LLMs are more credible as constrained interpretation
  tools" than as unrestricted trading systems.

## Paper 2: LLMs mistime intraday (abstract-level)

`abs/2608.28399` — "RetailAgent": LLMs choosing long/flat on anonymized
intraday equity paths show PERSISTENT NEGATIVE timing across modality,
horizon, state, and model family (exposure-matched; shuffling attenuates →
action-return alignment drives it, not exposure bias).

## Synthesis for Default Project (the pair is the point)

- Papers 1+2 together draw the LLM competence boundary our architecture
  should respect: LLMs add (small, honest, cost-robust) value at WEEKLY
  macro-interpretation with fixed implementation rails; they DESTROY value
  at intraday directional timing. Our debate engine + FRED macro + weekly
  cadence sits on the right side of that boundary — keep it there. No
  intraday LLM timing experiments without pre-registered justification.
- Effect-size discipline: +0.04 Sharpe is what a real, cost-surviving LLM
  edge looks like. Any hunt claiming LLM-driven multiples of that at weekly
  horizons should be met with loop #15's instruments.
- Debate-engine scoping: run our own Hawkish-vs-Dovish-vs-Debate ablation —
  if debate doesn't beat the best single prior here either, keep it as a
  stability device (their finding) rather than assuming deliberation alpha.
- 2607.28127 (L2 liquidity transitions) remains queued, still unverified.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2606.08283v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
