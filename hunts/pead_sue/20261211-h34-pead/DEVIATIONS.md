# Cycle219 PEAD-SUE: documented deviations from the frozen prereg

The prereg (`docs/data/cycle219_prereg_pead_sue_wide_v1.md`) names
`src/backtest/walk_forward_engine.py` `WalkForwardValidator` with rolling
252/63 windows, 21-bar purge and 21-bar embargo.

`tools/run_pead_sue_backtest.py` does **not** wire that validator. It runs an
inline rolling loop: 63-bar test folds starting after 252 train bars + 21
purge bars, advancing 63 bars per fold, with no embargo and no per-window
refit. Wiring the canonical validator would move the fold boundaries and
silently change the already-recorded walk-forward numbers, so the substitution
is documented here and stamped in the eval JSON `framework_version` instead.

Other deviations, also stamped in `framework_version`:

- CPCV is signal-level-lite (entries restricted to test-block interiors with a
  21-bar boundary purge), not full path-level CPCV.
- Split handling is the v1 discontinuity-drop, not a full point-in-time
  split-factor table (see `results/build_summary.json`).
- Permutation offsets are drawn from `arange(21, n_days - 21)`, i.e. sessions
  21..1888, while the prereg text states `[21, 1889]`.

## Post-eval code changes (2026-12-21)

Two code fixes landed after this eval snapshot was regenerated:

- **Permutation method (H1):** the runner now shifts the event calendar as the
  prereg requires (the banned return-vector roll is gone). The committed eval
  was regenerated with the corrected method: perm_p 0.78 -> 0.715; every other
  metric is bit-identical; the verdict stays HONEST_ABANDON.
- **SUE event builder (H2):** `tools/build_pead_events.py` now appends exactly
  one seasonal diff per event (the non-positive-prior path no longer
  double-counts), applies a fail-closed split guard for non-positive prior EPS,
  and declares `SPLIT_ADJUSTMENT_STATUS = unadjusted_raw_basis_v1` (no local
  point-in-time split-factor source exists). This changes the event table
  (SUE-bearing events 2817 -> 1865 on the cached table), so the committed eval
  is a **pre-builder-fix snapshot**. Re-run the SEC build and the runner before
  any promotion decision; nothing may be promoted from this snapshot.

