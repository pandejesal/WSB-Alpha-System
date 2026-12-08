# Pre-registration: stress_defensive_cond (NEW family — bear-conditional edge)
Cycle: 35
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: L046 last untried direction
(bear-window-conditional edge). Unlike timing-to-cash (fails excess) this
stays fully invested: it rotates WHAT it holds, not WHETHER.

## Strategy Spec (frozen)
id: stress_defensive_cond
family: stress_conditional (novel)
venue: alpaca (paper)
universe: 30-stock rotation_universe + SPY baseline, 1910 bars, same window.
regime (frozen, ONE threshold, past-only):
  stress_t = (SPY close[t-1] / max(SPY close[t-61:t-1]) - 1) < -0.10
  i.e. SPY >10% below trailing-60d high at yesterday's close.
  Evaluated daily; persistent (no whipsaw timer — disclosed).
allocation (frozen):
  - calm: SPY 1.0 (full equity exposure — excess wall cannot come from cash).
  - stress: equal-weight top-5 LOWEST trailing-20d-vol names in 30-stock
    panel (1/5 each, gross 1.0). Rationale: low-vol falls less in crashes;
    pays only in bear windows, carries ~market in calm (fully invested).
execution: regime + picks shifted +1 (T+1), forward-filled. Gross<=1.0,
  never short, never levered.
costs: tiered W5 on turnover (regime switches turn the whole book: costed).
stats battery: standard (Sharpe/OOS/DD/trips/excess/DSR/perm K=200 seed7/
  boot/WF/check_track).
  perm note: nulls roll the CONDITIONAL book; stress months are rare
  (~5-10% of bars), so nulls rarely match timing — test discriminates.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO conditional-defensive shape.
risks disclosed: single threshold (no sweep — frozen), low-vol still falls
  in crashes (2020-03 correlation-1), regime persistence whipsaw at
  boundaries, 5-name concentration in stress.
