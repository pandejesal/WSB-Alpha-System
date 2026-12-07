# Pre-registration: wide_rsi2_oversold (NEW FAMILY — mean-reversion)
Cycle: 183
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered "other way". Every tested
family is momentum/trend/timing/pairs. Cross-sectional short-horizon
mean-reversion is the structural opposite: it buys LOSERS (recent 2-day
underperformers), so mistimed-self nulls hold crash names through further
falls — maximum null dispersion, opposite bias to all MOM nulls.
Rule (frozen): DAILY grid. RSI(2) Wilder per name (past-only, close prices).
Hold the 10 LOWEST RSI(2) names each day, equal 1/10 (oversold bounce).
T+1 (signal at close t, effective t+1). Forward-filled across days with no
rank change (weights persist; turnover only on membership change).
Rationale (frozen): 2-day loser bounce is the best-documented cross-sectional
reversal (Jegadeesh-1990/Bali-Cakici-2008); on a 106-name panel with genuine
losers the bounce leg is diversified; daily rotation keeps picks fresh.
Costs are the known enemy (daily turnover x W5) — fully costed, no adjustment.
Prediction: trips very high; Sharpe must survive turnover drag; DD from
catching falling knives; perm SHOULD discriminate hard (nulls bleed).

## Strategy Spec (frozen)
id: wide_rsi2_oversold
family: mean_reversion_rsi2 (novel)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: daily signal/T+1, ffill. Gross<=1.0, long-only, never short.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin + turnover/day, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: falling-knife DD (March-2020/2022 serial losers keep
  qualifying); turnover drag may exceed edge (test decides); RSI(2) microstructure
  noise on small-caps; close-timing assumption (MOC) vs W5 slippage.
