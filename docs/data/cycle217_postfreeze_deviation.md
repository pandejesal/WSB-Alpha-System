# Post-freeze deviation record: G8/G9 gates added after pre-registration

**Date:** 2026-12-06
**Applies to:** `cycle217_prereg_india_momentum_6_12m`, `cycle217_prereg_india_near_52w_high`
**Recorded by:** the session that performed the adversarial review and remediation

## What happened

Both specs were frozen and hash-bound (`Spec-SHA256` in the prereg markdown, verified by
`verify_prereg_freeze`) BEFORE any candidate was evaluated. After freezing, an adversarial
review found that two declared protections were not actually enforced:

1. `min_trades = 30` appeared in the spec's `gate_thresholds` but no gate tested it.
2. DSR was computed and reported but never gated, while the spec's
   `multiple_testing_correction` field asserted that "DSR carries the multiple-testing
   burden". That assertion was false as written.

Two gates were therefore added to the engine:

- `G8_min_trades` — requires `n_trades >= 30`
- `G9_dsr` — requires `dsr >= 0.80` using the actual enumerated trial count

## Why the specs were not amended

The pre-registration freeze binds the **spec file SHA-256**. Editing the spec to add
`dsr_confidence` would change the hash and cause `verify_prereg_freeze` to raise
`ValueError: spec hash mismatch ... re-freeze before recording`. Re-freezing after seeing
the first result would defeat the purpose of pre-registration. The frozen specs are
therefore left byte-identical and this deviation is recorded out-of-band instead.

## Direction of the deviation

**Strictly conservative.** Both additions can only cause a candidate to FAIL that would
otherwise have passed. Neither can turn a failing candidate into a passing one:

- A candidate with fewer than 30 trades previously could have passed G1-G7 on a handful
  of lucky trades. It now cannot.
- A candidate whose DSR is below 0.80 previously could have passed despite the spec
  claiming otherwise. It now cannot.

No threshold was relaxed. No parameter grid was expanded. No failed trial was dropped.
The `trial_count` values (36 and 18) are unchanged, and DSR uses them.

## What this means for interpreting the frozen spec text

The `multiple_testing_correction` field in both frozen specs states that DSR carries the
multiple-testing burden. As of this record that statement is **true of the engine**, but
the frozen text did not name a numeric DSR threshold because none was enforced at freeze
time. The operative threshold is `dsr_confidence = 0.80` in
`src/ops/india_gate_spec.py`.

## Also changed post-freeze, and equally conservative

The Newey-West HAC bandwidth. The frozen spec did not specify a lag length; the engine
defaulted to 5. Review measured a 1.84x t-stat overstatement on an overlapping-63-day-hold
series (t=22.60 at lags=5 vs t=12.29 at lags=126). The engine now uses
`maxlags = max(max_holding_days, 21)`. A wider bandwidth raises the standard error and
LOWERS the t-stat, so this too can only cause additional failures.

## Also changed post-freeze: position accounting

A held name reaching a date with no bar is now carried at its last known price rather than
marked to zero. This is a **correctness fix, not a threshold change**, and its measured
effect was large: OOS Sharpe moved from -0.603 to +0.447 on identical parameters, and
max single-day |return| from 94.55% to 23.89%. The mark-to-zero behaviour was producing
fabricated losses, so the pre-fix numbers were not meaningful and the post-fix numbers are
the valid ones. The superseded trial ledgers are retained:

- `run-logs/india_trials.SUPERSEDED-buggy-engine-20261206.jsonl` (HAC/gate/NaN bugs)
- `run-logs/india_trials.SUPERSEDED-mark-to-zero-bug-20261206.jsonl`

## Effect on the first evaluated candidate

`india_momentum_6_12m`, lb=126 skip=0 top_n=1 reb=21:
OOS Sharpe +0.447, HAC t=0.974 (at the corrected bandwidth), perm_p=0.25,
verdict HONEST_ABANDON. Fails G3 (t < 2.0) and G4 (p > 0.05).

## Recommendation for future hunts

Add `dsr_confidence` and `hac_maxlags` to the `gate_thresholds` block BEFORE freezing, so
the frozen text and the engine agree by construction. This deviation record is the
workaround, not the fix.
