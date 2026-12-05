# Pre-Freeze Mechanism Check: `residual_liquidity_reversal` — KILLED

**Date:** 2026-12-05
**Script:** `tools/check_resid_rev_mechanism.py`
**Artifact:** `docs/data/resid_rev_mechanism_check.json`
**Status:** Family rejected before pre-registration. No hunt cycle run. No trial-ledger entry.

---

## What was tested

The one candidate from the strategy research that had repo precedent for clearing the
permutation gate (`cycle183`, `perm_p = 0.04`). Hypothesis, per Nagel (2012) and
Cheng-Hameed-Subrahmanyam-Titman (2017): short-horizon returns that are negative *after*
stripping market beta, concentrated in names with high price impact per dollar traded, are
compensated liquidity provision rather than information, and revert over the next 10 sessions.

Parameters were taken verbatim from the design doc and **not tuned**: `W=5` residual window,
`252d` beta lookback with `180` min obs, `20d` Amihud ILLIQ, `0.60` panel quantile,
`$20M` ADV20 floor, `H=10` forward horizon, bottom-vs-top decile.

## Pre-committed kill criterion

> If the beta-adjusted bottom-minus-top residual-decile forward-10-day spread is <= 19 bps
> (round-trip cost at ~9.5 bps/side), the mechanism is untradeable at retail costs and the
> family is dead before any hunt cycle.

## Result

| Metric | Value |
|---|---|
| Cohort dates | 2,469 (independent subset: 247) |
| Window | 2016-09-26 → 2026-07-24 |
| Mean eligible names | 162.9 |
| Spread (bottom − top) | **+12.91 bps** per 10d cohort |
| Std | 503.71 bps |
| **t-stat (non-overlapping)** | **+0.38** |
| t-stat (naive, overlapping) | +1.27 — inflated, reported for audit only |
| Round-trip cost | 19.00 bps |
| **Spread minus cost** | **−6.09 bps** |

**Verdict: KILLED.** The point estimate does not clear the cost hurdle, and on the
independent sample the spread is statistically indistinguishable from zero (t = 0.38).

## Two bugs found in the check itself, both corrected before the verdict was accepted

The first run of this script reported **SURVIVES** at +38.29 bps, t = +1.98 over
2016-09-26 → 2020-12-29. That was wrong. Two independent defects:

1. **Calendar union broke the rolling windows.** The panel was built on the union of all
   561 files' dates, which includes weekend and holiday rows where SPY has no bar. A long
   run of NaNs inside a 252-day window makes `min_periods=180` unreachable, so every rolling
   statistic went NaN for the remainder of the series. The sample silently truncated at
   2020-12-29 while the data ran to 2026-08-07. Fixed by reindexing to SPY's actual trading
   calendar. Verified after the fix: 2,663 dates, zero weekend rows, SPY has exactly one NaN
   (the first row), and signal coverage is 556-560 names at every spot-checked date through
   2026-06-01.

2. **The naive t-stat treated overlapping returns as independent.** Sampling a 10-day
   forward return every day shares ~9 of 10 observations between neighbours, inflating the
   t-stat by roughly `sqrt(10)`. Now reported on the non-overlapping subsample (every
   `HOLD_DAYS`-th date), which is independent by construction. The naive figure is still
   printed so the inflation is visible rather than hidden.

Both bugs inflated the result in the same direction — a truncated bull-market sample and an
understated standard error. Correcting them moved the spread from +38.29 to +12.91 bps and
the t-stat from 1.98 to 0.38. This is a useful reminder that the failure mode of a
mechanism probe is reporting a false positive, not a false negative.

## No-lookahead discipline

Signal at `t` uses returns through `t` only (rolling OLS on `[t-252, t-1]` applied to the
window ending at `t`). The forward return is `log(close[t+10] / close[t+1])`, i.e. it starts
at the next session — T+1 fill, no same-bar execution.

## Interpretation

The mechanism is **not absent** — the sign is correct (losers outperform winners), which is
consistent with the published literature. But in this liquid large/mid-cap panel the
magnitude is ~13 bps per 10-day cohort against a ~19 bps round-trip toll. This is the
"mechanism present but untradeable at retail costs" outcome the design doc predicted as the
most likely result, and it is the discriminating negative the registry did not previously
contain.

The design doc's own caveats apply and are not resolved by this check:

- **Survivorship bias flatters reversal specifically.** `config/universe.json` is today's
  liquid names; delisted losers are absent. A survivorship-free panel could push the spread
  either way, and this check cannot correct for it.
- **Large caps, not microcaps.** The literature's premium is concentrated in thin names. The
  `$20M` ADV20 floor deliberately excludes them, so this tests the tradeable end of the
  anomaly, not the anomaly.

## Consequence

`residual_liquidity_reversal` is **not** pre-registered and **not** run through the gate
stack. Per `docs/HUNT_PROTOCOL.md` this was a pre-freeze diagnostic, not a trial, so the DSR
ledger is correctly untouched.

Escalated to the operator as a gate-calibration question, unchanged and still open: the
strict G3 gate (`oos_tstat >= 3.0` on a 573-bar OOS) requires OOS Sharpe >= 1.99, which
SPY itself fails at 1.34. Until that is amended, the strict evaluator is closed to any
strategy whose risk profile resembles the benchmark — independent of this family's result.
