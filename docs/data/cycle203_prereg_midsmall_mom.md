# Pre-registration: midsmall_mom_top10 (NEW spec — mega-cap exclusion)
Cycle: 203
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. Mega-caps
(AAPL/MSFT/NVDA...) are the most efficiently priced names — hardest edge, and
they ballast BOTH actual picks and nulls (perm anchor). Excluding all 30
mega-cap panel names leaves the 76 mid/small caps, where trends are less
arbitraged AND nulls face real losers without mega-cap ballast.
Rule (frozen): universe = 106-panel MINUS the original 30 mega-cap tickers
  (list frozen in script from config history: the 31 pre-extension tickers
  minus QQQ/SPY... precisely: exclude exactly the 30 names in the ORIGINAL
  rotation_universe; 76 names remain). MOM 12-1 (126d/skip21) top-10 EW,
  monthly, T+1, ffill. Gross<=1.0, long-only.
Rationale (frozen): less-efficient segment concentrates edge; nulls lose
their mega-cap ballast (random mid/small rotations catch losers AND miss the
mega-cap drift that flatters every null). Perm should drop vs 0.115 IF the
edge lives outside mega-caps; if mega-caps CARRY W1's edge, Sharpe collapses
and the run shows where the edge lives (diagnostic either way).
Prediction: genuinely two-sided; costs understated for small-caps (disclosed
  fail-open — slips only hurt measured results).

## Strategy Spec (frozen)
id: midsmall_mom_top10
family: midsmall_momentum (novel subset; W1 full-panel TABOOd separately)
universe: 76 mid/small Alpaca names (106 minus original-30), 1910 bars, same SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery; UNDERSTATES small-cap slippage — flagged).
stats battery: standard + perm K=200 seed 7 (same null construction; different universe).
L056 checklist: print tmin, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: small-cap slippage understated (fail-open); 76-name universe
  thinner (single crashes hit harder); mega-cap exclusion may remove the edge itself.
