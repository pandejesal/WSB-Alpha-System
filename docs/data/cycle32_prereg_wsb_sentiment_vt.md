# Pre-registration: wsb_sentiment_top3_vt (NEW spec, followup to cycle31)
Cycle: 32
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. NOT a retry: new vol-target parameter, new spec.
Parent cycle31 (wsb_sentiment_top3 raw): Sharpe 1.015 / DD 0.503 / OOS 0.88 /
  trips 49 / excess +465 / perm 0.44 / WF FAILED -> HONEST_ABANDON (DD+perm+WF).

## Hypothesis
DD 50% came from full-gross concentration through 2022. A past-only
vol-target overlay (scale gross to 20% ann trailing vol, never lever, floor
0.25) cuts crash participation while keeping sentiment selection edge.
Target: DD<=35% with Sharpe>=0.8, OOS>=0.5, excess>0, perm<=0.05.

## Strategy Spec (frozen params)
id: wsb_sentiment_top3_vt
family: wsb_sentiment
signal: IDENTICAL to cycle31 (63d sentiment rank, top-3, 9 names, monthly grid,
  T+1 shift + ffill). No signal change.
overlay (new, frozen):
  scale_t = 0.20 / (std(port_unscaled[t-20:t-1]) * sqrt(252)), computed
  past-only from UNSCALED sentiment-portfolio returns, shifted +1 (no lookahead).
  scale clipped to [0.25, 1.0]. NEVER above 1.0 (no leverage). Floor 0.25
  preserves exposure (no timing-to-cash collapse like vol_regime).
  final_w = w_signal_shifted * scale_shifted.
costs: tiered W5 on turnover of final_w (daily scale changes add turnover;
  costed honestly, same machinery).
stats battery: same as cycle31 (Sharpe/OOS-last30%/maxDD/trips/excess-vs-SPY/
  DSR T=1910 N=30,100,200 / circular perm K=200 seed 7 / stationary boot /
  WalkForwardValidator 252/63 / check_track).
perm honesty: EACH null recomputes its own rv20 scale from its own rolled
  portfolio (no sharing of actual scale timing).
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive row + TABOO vt-variant. Second consecutive family fail does NOT
  change loop stop (ACCEPTED 0/2, continue).
