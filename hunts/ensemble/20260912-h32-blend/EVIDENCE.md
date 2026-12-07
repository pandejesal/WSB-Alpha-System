# H32 evidence map (2026-09-12, solo sequential, model-locked 1.3)

Verdict: HONEST_ABANDON (corr kill-gate fired; zero blend backtest).

## Step 1 — sleeve rebuild + re-verify (probe, evolve_real lineage)
- Sleeve L (H16 frozen spy_ltrend w298, semantics identical to
  scripts/hunt_ltrend_H16.py): sharpe 1.0730 / dd 0.1874 / oos 1.4317 /
  excess -96.62pp / tmin 0.6906 / trips 10 / perm 0.055 / boot 0.0 /
  n 1910 — EXACT vs cycle184/h16 recorded eval. match=True.
- Sleeve R (H30 frozen conviction rotation, logic identical to
  scripts/hunt_rotation_H30.py): sharpe 1.5925 / dd 0.2080 / oos 1.7296 /
  excess +234.37pp / tmin 0.9995 / trips 12 / perm 0.075 / boot 0.0 /
  n 1910, deep 3 / shallow 11 episodes — EXACT vs cycle198/h30
  recorded eval. match=True.

## Step 2 — corr kill-gate (identical window, n=1910)
- rho_all 0.6646 >= 0.50 bar -> KILL-GATE FIRED, decision ABANDON.
- rho_covid 0.0504 (diversified inside covid crash) / rho_bear2022 0.4144 —
  crisis-diversification is real but full-sample equity-beta dominance kills
  the blend thesis (same 0.66 as H15; H14 0.96 / H22 0.93 precedents).
- Risk-parity (trailing-63d vol, never used): volL 0.1021 / volR 0.1506 ->
  wL 0.5959 / wR 0.4041, frozen into candidate spec for the record.
- No blend backtest run (by design — full mode fail-closed refuses
  ABANDON probes; never invoked).

## Records
- Brief: hunts/ensemble/20260912-h32-blend/brief.yaml
- Script: scripts/hunt_ensemble_H32.py (probe/full; full never run)
- Candidate: .../candidates/ensemble_h32.yaml (validate_spec 2-arg: True,
  twice; verdict PENDING_RECORD byte-final, never edited post-freeze)
- Probe: .../results/probe_h32.json (+ .run1.json backup of first run)
- Freeze: docs/data/cycle200_prereg_ensemble.md (verify exit 0)
- BARE record: docs/data/cycle200_eval_ensemble.json (HONEST_ABANDON,
  eval-path = probe_h32.json) + run-logs/trials.jsonl mirror row.
- Registry: UNTOUCHED (record added no row; zero live). No fixture copy:
  nothing to promote. No live-file writes. No /tmp (repo-local backup
  .run1.json inside run dir).

## Notes vs mandate wording
- "record HONEST_ABANDON pre-freeze": record_evaluation is fail-closed and
  REFUSES without a matching freeze, so the audited H22 precedent was
  followed — freeze the abandon claim (with measured rho/weights and the
  no-backtest fact in the claim text), verify, then record HONEST_ABANDON
  with probe evidence. No blend claim was ever frozen or backtested.

## Self-verify
- validate_spec(spec, filepath) 2-arg: True pre-freeze AND post-record.
- Independent probe rerun: BYTE-IDENTICAL (cmp clean), incl. perm/boot.
- Scope: only hunts/ensemble/20260912-h32-blend/, scripts/hunt_ensemble_H32.py,
  docs/data/cycle200_* are mine (all new, untracked). Other tree modifications
  are the concurrent engine's, not this worker's.
