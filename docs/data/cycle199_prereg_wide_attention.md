# Pre-registration: wide_attention_highvolratio (NEW spec — attention tail)
Cycle: 199
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. c198
mapped LOW volume-ratio (neglect = dying). The OPPOSITE tail — HIGH abnormal
volume (attention) — is untested, with GENUINELY opposed academic predictions:
Lee-Swaminathan (momentum life cycle: high-volume winners continue) vs
Barber-Odean (attention-grabbing stocks underperform on retail pressure then
reverse). A real two-sided question, not a predicted fail.
Rule (frozen): each month-end, VRATIO = 20d mean / 63d median share volume
(past-only, same construction as c198); LONG top-10 by VRATIO (highest
attention), equal 1/10; T+1; ffill. Gross<=1.0, long-only.
Rationale (frozen): attention concentrates in event months (earnings, news);
if institutional sponsorship dominates the volume, trends continue; if retail
FOMO dominates, they reverse into underperformance. The run adjudicates
between two published priors — whichever wins was unpredictable ex ante.
Prediction: genuinely two-sided; DD unknown (attention spikes in crashes);
  perm unknown (attention books differ from all tested books).

## Strategy Spec (frozen)
id: wide_attention_highvolratio
family: volume_attention (novel tail; c198 neglect version TABOOd separately)
universe: same 106-stock Alpaca panel, 1910 bars, same SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery; high-attention names are
  LIQUID — slippage assumption conservative here, disclosed in strategy's favor).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: attention spikes coincide with crashes (buys the event);
  mega-cap tilt (big names dominate raw attention — ratio mitigates, not fully);
  small-cap cost understated for the thin tail.
