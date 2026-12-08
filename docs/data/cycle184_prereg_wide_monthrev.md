# Pre-registration: wide_monthrev_bot10 (NEW spec — slow mean-reversion)
Cycle: 184
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. c183
(RSI2 daily) proved loser-buying nulls bleed (perm 0.04 pass) but died
economically (105%/day turnover + knives, DD 60%). This keeps the null
structure (buy recent losers) while fixing the diagnosed killer: MONTHLY
grid (turnover ~12x/yr not ~250x) + 21d formation (less microstructure noise
than 2d).
Rule (frozen): each month-end, rank all 106 by trailing-21d total return
(past-only); LONG bottom-10 equal 1/10; hold 1 month; T+1 shift; ffill.
Rationale (frozen): Jegadeesh-1990 monthly reversal without the daily churn;
loser bounce diversified across 10 names; mistimed-self nulls hold crash
names through further falls (perm should discriminate as in c183).
Prediction: turnover ~1-2/day (vs 105); DD still the risk (serial losers);
perm <= 0.10 expected, <= 0.05 hoped.
(If monthly losers don't bounce — momentum dominates at 1M horizon in this
panel — Sharpe fails and the family dies honestly.)

## Strategy Spec (frozen)
id: wide_monthrev_bot10
family: mean_reversion_monthly (novel; distinct from daily RSI2 c183)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin + turnover/day, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: 1-month losers keep losing (momentum regime); crash-month
  concentration (all 10 picks from the same falling sector); small-cap cost
  understated.
