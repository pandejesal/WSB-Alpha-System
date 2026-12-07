# Pre-registration: wide_mom_top10_ext16 (NEW EVIDENCE — extended window)
Cycle: 205
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way (history extension
project). First test on the EXTENDED 2016+ window: same MOM12-1 top-10 spec as
c173, new evidence including Feb-2016 chop, Dec-2018 crash (-19% SPY), COVID,
2022 bear. Fresh bear-market OOS was reopen criterion #3 — this delivers two
extra years of it (2016-2018) on the same venue.
Rule (frozen, identical to c173 except window+universe):
  universe = 100 extended-window names (universe.json tickers with first bar
  <= 2016-03-01 and >=2400 bars; drops PR/SITE/TWLO/DXC/DOCU/YETI/QQQ/BTC/ETH;
  frozen list printed by script); MOM 12-1 (126d/skip21) top-10 EW monthly;
  T+1; ffill. Gross<=1.0, long-only.
  Window: full available 2016-01-04..2026-08-07 (~2660 bars, printed).
Rationale (frozen): if W1's edge (perm 0.115 on 2019+) is real, it should
SURVIVE extra bear evidence with gates intact (DD has only 2.6pp margin to
35% — 2018Q4 is the stress test); if DD breaches or perm worsens, the edge
is bull-conditional and the standing-best claim weakens accordingly.
Genuinely two-sided on DD/perm; Sharpe/OOS/excess expected similar-or-better
(more data, same mechanism).

## Strategy Spec (frozen)
id: wide_mom_top10_ext16
family: wide_momentum_extended (same signal, longer window)
universe: 100 extended names (frozen by rule above), SPY twin same extended window.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard with n=actual bars + perm K=200 seed 7 (same null construction).
L056 checklist: print tmin + bars + names, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO extended-window MOM. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: survivorship hardens with longer window (must survive to 2026 AND
  trade since 2016 — bias acknowledged, direction favors measured results); small-cap costs.
