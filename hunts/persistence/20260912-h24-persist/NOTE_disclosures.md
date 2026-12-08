# H24 disclosures (2026-09-12, cycle192, HONEST_ABANDON)

- Thesis outcome: deleverage-only vol-target COMPRESSED DD 0.5244 -> 0.2980
  (PASS, H4 precedent confirmed) and PRESERVED Sharpe 1.2567 -> 1.291; L1 now
  passes; WF mean 1.2662 / CPCV 6/6 positive. Falsified by dsr_gate 0.7758
  (< 0.90) + perm 0.435 (> 0.05). Smoothing did NOT fix perm (0.505 -> 0.435).
- DSR anatomy: dsr_fam(N=55) = 0.8915 (near-miss by 0.0085) but fail-closed
  min(lineage-N, fam-N) binds at lineage 0.7758. A 6-bet annual strategy
  cannot clear lineage-N DSR at Sharpe ~1.29.
- Scale binds hard: mean 0.529 / min 0.500 / 98.4% bars scaled — the 4-stock
  sleeve runs far above 15% target vol; floor 0.5 hit constantly. A lower
  target (e.g. 10%) would flatline at the floor; a higher target (e.g. 20%)
  would scale less but restore DD. Neither escapes the DSR/perm wall.
- CPCV-proxy limits: returns-level, no embargo/purge, disclosed (same as H23).
- Lineage `_rotation_result` hardcodes trips=12/trades=12 (rotation-family
  convention); real annual reselections usable = 8 of 8 year-ends.
- Registry READ ONLY honored: `record` wrote only docs/data cycle192 eval +
  trials ledger append; strategies/registry.json untouched (git-verified).
- Paper only. No live flags/circuits/gates/thresholds/commissions changed.
- Self-verify: validate_spec 2-arg True; independent rerun bit-identical.
- TABOO add: vol-targeted-annual-persistence (252,21,decile,annual,vt15-[0.5,1.0]).
