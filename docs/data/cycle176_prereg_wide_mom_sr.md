# Pre-registration: wide_mom_sharpe_rank (NEW spec — signal content)
Cycle: 176
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation L053: construction axes exhausted
(filter refuted c174, concentration refuted c175). Standing best raw top-10
(perm 0.115). This changes WHAT is ranked, not portfolio construction.
Signal (frozen): rank by trailing Sharpe-like score = mean/std of daily
returns over the same 126d window skipping 21d (past-only, month-end);
LONG top-10 equal weight. Volatility enters RANKING only — every name stays
eligible every month (L052-compliant: no exclusion, rockets not trimmed).
Rationale (frozen): raw-mean MOM crowns lottery spikes that subsequently
crash (actual DD) and that nulls also catch (perm mass). Sharpe-ranking
prefers persistent trends: smoother actual path (DD/Sharpe) + picks whose
edge is timing-sensitive (mistimed nulls hold smooth trends through their
flat/crash phases, separating null distribution downward).
(If smooth trends are just slow proxies, nulls correlate and perm stays —
the run decides.)

## Strategy Spec (frozen; delta vs c173 ONLY the ranking score)
id: wide_mom_sharpe_rank
family: wide_momentum
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: shift+1 T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same mistimed-self null; comparable).
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: Sharpe-ranking lags regime breaks (slow to crown new leaders);
  std estimated on 126d has noise; small-cap cost understated (same as c173).
