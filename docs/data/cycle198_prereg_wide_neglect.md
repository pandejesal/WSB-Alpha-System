# Pre-registration: wide_neglect_lowvolratio (NEW spec — volume column, neglected-firm)
Cycle: 198
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. VOLUME
is the last OHLCV column no signal has touched (O/H/L/C all mapped: c195-c197).
The neglected-firm premium (Arbel-Strebel 1983): stocks institutions ignore
outperform on information-asymmetry compensation. Testable as abnormal-volume
lows.
Rule (frozen): each month-end, VRATIO = 20d mean share volume / 63d median
share volume (past-only; median resists spike distortion); LONG bottom-10 by
VRATIO (most neglected vs own history — cross-name comparable by construction),
equal 1/10; T+1; ffill. Gross<=1.0, long-only. Raw volume never ranked
(mega-cap bias refused by construction — ratio only).
Rationale (frozen): neglected names carry asymmetric upside (analyst pickup,
takeover) while attracting no crowded selling; crash behavior genuinely
unknown (neglected names gap on illiquidity AND dodge fire-sales) — the honest
question. Nulls (shifted neglected books) hold random quiet names at wrong
times with real dispersion (quiet losers keep dying quietly).
Prediction: genuinely open; turnover moderate; DD unknown; perm unknown.

## Strategy Spec (frozen)
id: wide_neglect_lowvolratio
family: volume_neglect (novel; first volume-column signal)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery; NOTE: neglected names are
  less liquid — W5 likely UNDERSTATES their slippage; disclosed, fail-open
  direction flagged honestly against the strategy).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: illiquidity slippage understated (flagged fail-open);
  neglected = dying names (value-trap overlap); volume units/splits adjust
  with adjustment=all (consistent); small-cap cost understated.
