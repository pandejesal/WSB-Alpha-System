# Pre-registration: wide_mom_top10 (NEW family — first wide-universe test)
Cycle: 173
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Thesis (L044/L050): perm wall was structural to the
30-mega-cap bull panel (nulls win ~40%+). The 108-stock Alpaca panel contains
genuine losers (AMC/BB/NOK/TRIP/GPRO/DBI...), so random-rotation nulls carry
real dispersion and a real edge MUST show perm<=0.05. This is the test the
whole universe build was for.

## Strategy Spec (frozen)
id: wide_mom_top10
family: wide_momentum (novel; high_exposure_momentum TABOO applied to 30-stock
  panel only — this is a different universe = different null = new test, allowed)
venue: alpaca (paper). Panel: 108-stock Alpaca equities (config/universe.json
  tickers incl 76 mid/small), 1910 bars 2019-01-02..2026-08-07. SPY twin same window.
signal (frozen):
  - MOM 12-1: mean daily return trailing 126d skipping last 21d, past-only at
    month-end grid. Pure price momentum, no composites/filters/overlays.
  - LONG top-10, equal weight 1/10. Long-only.
execution: shift+1 T+1, ffill. Gross<=1.0, never short/leverage.
costs: tiered W5 equities on turnover (same as cycle15-family runs).
stats battery: standard (Sharpe/OOS-last30%/maxDD/trips/excess/DSR T=1910
  N=30,100,200 / circular perm K=200 seed 7 / stationary boot / WF 252-63 /
  check_track()).
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO wide MOM long-only. Pass ALL + independent re-run -> ACCEPT.
risks disclosed: mid/small-cap spread reality vs 5-7bps cost assumption
  (W5 calibrated on large-cap; small-cap slippage understated — disclosed,
  fail-closed direction would only HURT measured Sharpe); 10-name concentration;
  momentum crowding; 2020-03/2022 whipsaw.
