# Pre-registration: wsb_sentiment_top3 (NEW family)
Cycle: 31
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Code hash recorded in eval JSON at run time (L042).

## Claim
Monthly top-3 rotation on trailing WSB retail sentiment beats SPY buy-hold
same-window net of T+1 + tiered W5 costs with Sharpe>=0.8, maxDD<=35%,
WF-OOS>=0.5, trips>=10, perm_p<=0.05, DSR>0.

## Strategy Spec
id: wsb_sentiment_top3
family: wsb_sentiment (novel; sentiment-overlay Aug briefs never produced an eval)
venue: alpaca
universe: 9 mega-caps with full 1910-bar panels AND sentiment rows:
  AAPL MSFT GOOGL AMZN NVDA META TSLA NFLX AMD.
  (PLTR/GME have sentiment rows but NO price panel: W13 universe filter blocks
  them. Respected: excluded, disclosed. Survivorship note: 9 mega-cap winners.)
sentiment source: wsb_factual_research_data.csv (500 rows, 11 tickers,
  2020-01-07..2026-07-27, local file only, no new feed)
signal:
  - At each month-end m (first-trading-day-of-month grid, past-only):
    eligible = tickers with >=1 sentiment row in (m-63d, m].
    score = mean(normalized_sentiment_score) over that window.
    top-3 by score, equal weight 1/3. If 1-2 eligible, equal-weight them.
    If 0 eligible (all of 2019 + early 2020), hold CASH (weight 0).
  - Weights shifted +1 bar (T+1), forward-filled until next month-end.
  - NEVER short, NEVER leverage, gross <= 1.0.
costs: tiered W5 identical to run_w11 (equities 5-7bps+1bp vol-scaled, fallback 5bps)
evaluation window: full 1910-bar panel 2019-01-02..2026-08-07 with
  identical-window SPY twin (2019 cash drag included HONESTLY, not trimmed).
  Secondary: sentiment-covered sub-window reported for context only (not gates).
stats: safe_sharpe full + last-30% OOS, maxDD, trips (weight-change days),
  DSR T=1910 N=30/100/200, circular-shift permutation K=200 seed 7,
  stationary bootstrap, WalkForwardValidator(252/63), check_track().
kill criteria (pre-committed): fail ANY of G1/G2/G3/G4/G5-conjunction
  -> HONEST_ABANDON + registry inactive row + TABOO shape. No retry without
  new prereg. No promotion on this cycle unless ALL pass + independent re-run.
