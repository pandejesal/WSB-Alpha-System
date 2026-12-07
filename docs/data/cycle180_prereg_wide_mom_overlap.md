# Pre-registration: wide_mom_overlap3 (NEW spec — hold-quantization axis)
Cycle: 180
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation L057: remaining structural axis #1.
Jegadeesh-Titman (1993) overlapping portfolios: each month's top-10 is held
a FIXED 3 months (not chased/filled until dropped); the book each day is the
equal-weighted average of the 3 live cohorts. Structurally distinct from
ffill-chasing (c173: winners held indefinitely until they fall out).
Rationale (frozen): overlapping cohorts diversify ENTRY timing — the book
always contains picks formed 0/1/2 months ago, so a single month's formation
luck (which mistimed nulls exploit) washes out while persistent trends
compound across cohorts. Turnover should fall vs ffill-chasing (no drift
rebalancing within the fixed hold), cutting costs; crash exits lag by up to
3 months (disclosed DD risk).
Prediction: trips < 57, costs lower, DD ambiguous, perm moves (direction unknown).

## Strategy Spec (frozen)
id: wide_mom_overlap3
family: wide_momentum
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
signal: MOM 12-1 (126d mean skip 21d, past-only, month-end); each month-end
  form cohort = top-10 equal 1/10; cohort lives exactly 3 calendar months
  (dissolved at the 3rd following month-end grid date).
book: daily weight = mean of live cohorts' weights (each cohort contributes
  1/3 of book; per-name weight = (# cohorts holding it)/30). T+1: cohort
  formed at month-end m takes effect next bar (shift the cohort grid +1
  before averaging — implemented as weight-frame shift+1, same as siblings).
execution: gross<=1.0 always (3 cohorts x 1/3). Long-only.
costs: tiered W5 on book turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin, abort if <0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: 3-month forced holds ride losers into crashes (DD lag);
  overlapping cohorts correlate month-to-month (effective diversification < 3x);
  small-cap cost understated (same as c173).
