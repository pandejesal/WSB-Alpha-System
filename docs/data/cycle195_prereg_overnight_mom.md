# Pre-registration: wide_overnight_mom (NEW spec — overnight return slice)
Cycle: 195
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. Every
tested signal is built on CLOSE prices only. The panel HAS open/high/low/volume
columns no signal has ever touched. Overnight returns (open_t/close_{t-1}-1)
are information-driven (earnings land overnight) and institutionally dominated;
intraday is retail-dominated noise (Lou-Polk-Skouras 2019 tug-of-war). A
different return SLICE = different null structure, honestly new content.
Rule (frozen): each month-end, ONRET = compounded trailing-63d overnight
returns per name (past-only, from open+close columns); LONG top-10 by ONRET,
equal 1/10; T+1 shift; ffill. Gross<=1.0, long-only.
Rationale (frozen): overnight trends persist differently than close-to-close
trends (news drift vs price pressure); mistimed-self nulls hold different
overnight cohorts than close-rank nulls — the null differs from c173's, so
perm answers a new question even with identical gates.
Prediction: unknown direction on all axes (virgin slice); costs monthly-normal;
  DD/OOS/perm all genuinely open.

## Strategy Spec (frozen)
id: wide_overnight_mom
family: overnight_momentum (novel; first OHLC-column signal)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null construction; different slice).
L056 checklist: print tmin, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: overnight gaps concentrate in earnings months (event risk);
  open-price execution assumption (MOO fills) vs W5 slippage calibrated on closes;
  small-cap cost understated.
