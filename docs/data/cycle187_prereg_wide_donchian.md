# Pre-registration: wide_donchian_break (NEW FAMILY — breakout entry)
Cycle: 187
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. All
tested selection is RANK-based (momentum/reversal/vol/factor cross-sections).
Time-series BREAKOUT entry (buy 20d-high breaks, exit 10d-low breaks — Turtle
S1 mechanics) is a different species: positions trigger on level breaks, not
relative standing. Nothing in the campaign uses breakout mechanics as the
primary signal (btc_donchian lives only in the background loop's gene pool).
Rule (frozen, classic Turtle S1 adapted cross-sectionally):
  per name, per day (past-only): LONG signal ON when close > max(high, prior
  20 bars, excl today); signal OFF when close < min(low, prior 10 bars).
  Book = equal weight across all ON names each day (count varies; concentrated
  in breakouts by construction). If ZERO names ON, hold SPY 1.0 (fallback —
  disclosed hugger risk; expected rare in bull).
  Skip the last-bar lookahead trap: break evaluated on bar t using high/low
  of t-20..t-1 and t-10..t-1 strictly (never today's own high/low).
execution: signals shifted +1 (T+1), ffill across days (positions persist by
  rule, not by rebalance). Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery; breakout churn costed).
stats battery: standard + perm K=200 seed 7 (same null; comparable; nulls =
  mistimed breakout books).
L056 checklist: print tmin + avg names-ON, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: breakout whipsaw in chop (false breaks bleed); crowded 2020
  triggers concentrate entries at crash bottoms (buys the falling knife
  bounce — or the next leg down); count varies 0..106 (concentration swings);
  no ATR sizing (fixed EW — disclosed simplification); small-cap cost understated.
