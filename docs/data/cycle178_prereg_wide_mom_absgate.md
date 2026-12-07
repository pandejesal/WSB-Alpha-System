# Pre-registration: wide_mom_absgate (NEW spec — WHEN-invested axis)
Cycle: 178
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation L055: formation length can't move perm;
remaining levers are rebalance frequency or WHEN invested. This tests WHEN:
absolute-momentum gate (dual-momentum style).
Rule (frozen): each month-end, rank top-10 by MOM 12-1 as in c173; then
DROP any pick with trailing-252d absolute return <= 0, replacing its 1/10
weight with SPY (defensive asset — keeps equity exposure; disclosed risk:
in deep stress the book converges toward SPY = SPY-hugger dynamics, L047).
Rationale (frozen): crash months concentrate negative-absolute names; the
gate dodges holding them through the fall while staying invested via SPY.
Nulls (mistimed books) dodge different windows, so crash-timing edge should
separate actual from nulls where raw selection could not.
(If the gate binds rarely/poorly, excess will hug c173 and perm won't move —
the run decides.)

## Strategy Spec (frozen; delta vs c173 ONLY the absolute gate)
id: wide_mom_absgate
family: wide_momentum
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin (SPY doubles
  as defensive asset — twin comparison stays valid: book >= SPY only via selection).
signal: MOM 12-1 top-10; absolute filter trailing-252d ret > 0 else SPY weight.
execution: shift+1 T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery; gate switches add turnover, costed).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: SPY-hugger in stress; gate binds rarely in bull (test may be
  near-vacuous outside 2020/2022); 252d window lags fresh breakdowns.
