# H15 evidence map (2026-09-12, solo, model-locked 1.3)

Verdict: HONEST_ABANDON (double kill, no blend backtest run — by design).

## Kill 1 — sleeve B unverifiable (mandated pre-condition)
- tail_v3 recorded eval (`hunts/tail_risk_sentinel/20260909-tail-sentinel/results/eval_tail_risk_sentinel_v3.json`):
  sharpe 1.114 / dd 0.25 / oos 1.446 / excess -0.142 / tmin 0.95 / dsr 0.784 / trips 14 / perm 0.04 / boot 0.03.
- H1-lineage reconstruction in `scripts/hunt_ensemble_H15.py` (VIX60<=30 + ATR3.0x + volcap0.25, T+1, tiered W5):
  sharpe 1.0229 / dd 0.2059 / oos 0.9934 / excess -74.81 / tmin 0.8377 / trips 27 / dsr_fam50 0.7041 / perm 0.12 / boot 0.0.
- Gate VIX-pass rate 0.8487 explains tmin 0.84 vs recorded 0.95: structural mismatch with the lost v3 script
  (no v3 hunt script exists in repo; v1 perm 0.06 / v2 perm 0.07 also fail perm<=0.05, so no compliant
  defensive sleeve is recoverable). Reconstruction perm 0.12 > 0.05 mandated bar. No parameter tuning
  attempted (would be fabrication). Blend refused on this ground alone.

## Kill 2 — correlation gate (independent)
- Sleeve A re-verified EXACTLY vs recorded H11 eval (sharpe 1.2455 / dd 0.3098 / oos 1.5030 /
  excess +153.71 / tmin 0.9885 / trips 12 / dsr 0.7369 / perm 0.295 / n 1910 — all match).
- Inter-sleeve daily net-return correlation, identical 1910-bar window: rho_all 0.6636 >= 0.50 gate
  (covid 0.2685 / bear2022 0.7346 — crash decorrelation is real but the pre-registered full-window gate fails).

## Risk-parity weights (measured pre-freeze per frozen formula, never used)
- Mean trailing-63d vol: A 0.1614 / B 0.1323 -> wA 0.4505 / wB 0.5495 (frozen in candidate spec + prereg claim).

## Records
- Brief: `hunts/ensemble/20260912-h15-ensemble/brief.yaml`
- Candidate: `hunts/ensemble/20260912-h15-ensemble/candidates/ensemble_h15.yaml` (validate_spec 2-arg: True)
- Freeze: `docs/data/cycle183_prereg_ensemble.md` (verify exit 0)
- Probe evidence (basis of abandon): `hunts/ensemble/20260912-h15-ensemble/results/probe_h15.json`
  (+ `probe_h15_run1.json`; independent rerun reproduces decision + all metrics exactly)
- BARE record: `docs/data/cycle183_eval_ensemble.json` (HONEST_ABANDON) + ledger mirror appended +
  discard-log entry. DISCLOSURE: record tool pinned the pre-existing shared `docs/data/backtest_report.json`
  (R-B1 machinery prefers it when present; same hash/behavior as H14 cycle37 record) — that shared file is
  NOT H15 evidence; the probe JSON above is. Registry: BARE tool added inactive `ensemble_h15` row only
  (H14 precedent); real registry otherwise untouched, zero live.
