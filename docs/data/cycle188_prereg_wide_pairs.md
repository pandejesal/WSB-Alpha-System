# Pre-registration: wide_pairs_top5 (NEW spec — statarb on wide panel)
Cycle: 188
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. Pairs
failed on 30 mega-caps (c36: flat 0.3% CAGR — spreads too well-behaved to
overcome costs). The 106-stock panel changes the opportunity set structurally:
loser-pairs (AMC/BB/NOK/TRIP/GPRO and crash cohorts) DIVERGE hard and snap
back hard — more profit per completed trade AND more blowup risk. 5,565 pairs
vs 435. Different null, different economics: not a retest, a new test.
Rule (frozen, identical Gatev mechanics to c36 for comparability):
  12m formation / 6m trading books stepped 6m; SSD on normalized log prices
  over ALL pairs; top-5 (greedy name de-overlap: no two pairs share a name.
  AMENDED pre-run 2026-09-12, before any backtest — concentration guard); OLS beta clip [0.3,3]; enter |z|>2, exit |z|<0.5 or
  book end; per-pair gross 0.20 (cap 1.0); T+1; W5 turnover + 3% borrow.
Rationale (frozen): wide-panel spreads have fatter tails (more divergence
events to harvest) while mistimed-self nulls hold loser-pairs through
continued falls (nulls bleed — the c183 mechanism in statarb form).
Prediction: Sharpe/DD fatter both ways than c36; perm should beat 0.08
(nulls suffer); costs manageable at 6m holding.
(If wide spreads mean-revert LESS (losers keep falling = momentum regime at
pair level too), the book bleeds and DD fails — the run decides.)

## Strategy Spec (frozen)
id: wide_pairs_top5
family: statarb_pairs_wide (novel panel; c36 narrow-panel version TABOOd separately)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: book grid/T+1, ffill gaps. Gross<=1.0, net~0.
costs: W5 turnover + 3% borrow (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print books/active-days/tmin, abort if tmin<0.5 bizarrely low
  (pairs books are often sparse — abort ONLY if tmin<0.05, disclosed).
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: loser-pair blowups (single pair -30% at 0.2 gross = 6% event);
  2020-03 correlation-1 across 5,565 pairs simultaneously; borrow availability
  on distressed small-caps (assumed, disclosed); formation compute heavy.
