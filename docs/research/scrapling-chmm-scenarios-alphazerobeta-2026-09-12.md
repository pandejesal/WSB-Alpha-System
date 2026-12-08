# Synthetic Scenarios + Market-Neutral DRL: Two-utils Brief — 2026-09-12 (loop #29)

Two more #28-query hits, both verified this session. One full text (largest
ingestion of the series), one abstract.

## Paper 1: continuous-HMM synthetic return generator (full text)

`ar5iv.org/html/2606.23492v1` — OK, 272,284 chars (series record).
Continuous HMM: regime chain governs autocorrelation, per-regime densities
govern marginals. Unified EM across Gaussian / Student-t / Laplace / GED
emissions; K≥3 states; shared-nu Student-t narrows kurtosis gap (4.68 vs
observed 7.68, no tuning hyperparameter); GED partition recovers
Gaussian-bulk/Laplace-tail split from data. Regime-conditional VaR with
Kupiec + Christoffersen backtests, OOS validated.

Relevance — fills a validation hole our gates don't cover: single-history
backtests can't supply unseen regimes. A fitted CHMM-t generator gives
scenario-based stress testing (heavy tails + slow abs-return decay
reproduced, not assumed). Concrete proposal: fit K=3 Student-t CHMM on our
universe, generate synthetic histories, and require candidates to survive
them alongside real-history gates — the stress-test lane beside the
statistical lane. Kupiec/Christoffersen coverage tests also port directly to
any VaR-based risk reporting we add.

## Paper 2: AlphaZeroBeta market-neutral DRL (abstract-level)

`abs/2607.18001` (59pp, accepted Financial Innovation/Springer): CNN-GRU +
Recurrent PPO, composite reward = excess return + benchmark correlation +
transaction costs, rolling walk-forward 2014–24 across 7 equity indices,
near-zero beta with competitive drawdowns.

Relevance: beta-neutrality as a TRAINED objective (not a hoped-for
byproduct) operationalizes loop #8's beta-vs-alpha decomposition from the
other direction — instead of decomposing after the fact, penalize benchmark
correlation in the reward. For any evolve-loop ML family: add a beta-penalty
term option to the training objective and report pre/post beta alongside
Sharpe. Costs-in-reward corroborates the turnover-regularizer standard
(loops #17/#19).

## Series note

27 scrapling docs. The fresh-scan query pattern (dated, ET-parsed,
namespace-correct) keeps yielding; the bottleneck is now titular
verification (abs-check everything) and full-text coverage lottery, both
solved procedures.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/2606.23492v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
