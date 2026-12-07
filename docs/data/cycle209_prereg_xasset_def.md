# Pre-registration: xasset_def_top2 (NEW spec — rotation WITH defense)
Cycle: 209
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. c34
(SPY/QQQ/BTC/ETH top-2) failed on DD 63% + OOS — no defensive leg existed.
GLD/TLT/AGG joined the panel this cycle (full 2016+). Rotation across
SPY/QQQ/BTC/GLD/TLT lets gold win slots in crashes (2020-03, 2022) — the
diversifier that worked, participating instead of spectating.
Rule (frozen): monthly MOM 12-1 (126d mean skip 21d, past-only) across the 5
assets; LONG top-2 equal 1/2; T+1; ffill. Gross<=1.0, long-only, no shorts.
Window: 2019-01-02..2026-08-07 (BTC exists only 2021+! use 2021-01-04..2026-08-07
  for the full 5-asset book — disclosed shorter window; SPY twin same window).
  (BTC 2021+ venue limit, L050-manifested. A 2019-window 4-asset variant without
  BTC is NOT run — one spec, no variants.)
costs (frozen, per-leg): SPY/QQQ/GLD/TLT turnover at equity W5 (~8bps);
  BTC turnover at BTC W5 (~22bps); sanity-assert BTC-leg median > eq-leg median.
stats battery: standard with n=actual (~1150 bars) + perm K=200 seed 7 + WF + DSR.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: 2-asset concentration (50% per name); 5-asset universe = 10
  pairs (selection luck); short 2021+ window (fewer regimes, DSR T smaller);
  BTC crash participation when it ranks top-2 into winters.
