# Phase 7 Hunt Cycle: Autonomous Execution Plan

## Overview
This document defines the autonomous execution plan for Phase 7 hunt cycle, targeting 5 new strategy families that pass all 7 gates (including Gate 7: Decay-Adjusted Expected Live Sharpe).

## Infrastructure Ready
✅ Enhanced HUNT_PROTOCOL.md v2 with freeze-block, Gate 7, failure ledger
✅ Enhanced preregistration with freeze-block verification
✅ 7-gate evaluator with Gate 7 (decay-adjusted Sharpe)
✅ Failure ledger with zombie guard
✅ Hunt runner with Gate 7 evaluation in collect
✅ 5 Phase 7 briefs created in `hunts/phase7_briefs/`

## 5 Priority Families for Phase 7

| # | Family | Brief File | Key Innovation |
|---|--------|------------|----------------|
| 1 | rotation_perm_fix | brief_rotation_fix.yaml | 30d exit delay + regime-filtered entries to fix permutation (p=0.075-0.125) |
| 2 | event_drift_wf_fix | brief_event_drift_fix.yaml | Dispersion regime gating to fix walk-forward consistency |
| 3 | xasset_crypto_regime | brief_xasset_crypto.yaml | Cross-asset risk-parity trend with crypto inclusion |
| 4 | tail_risk_positive_excess | brief_tail_risk_positive.yaml | Tail-risk sentinel with positive carry excess |
| 5 | factor_momentum_genuine | brief_factor_momentum.yaml | Regime-aware multi-factor timing |

## Delegation Chain (Per AGENTS.md)

```
Prime Agent (evolves new families)
    → OpenCode Swarm (parallel validation against 7 gates)
    → Hermes (records approved strategies to registry.json + docs/data/)
```

## Prime Agent Delegation (When Available)

```bash
prime-agent --cwd "C:/Users/DELL/Documents/Default Project" \
  "Evolve 5 new strategy families for Phase 7 hunt cycle targeting all 7 gates. 
  Briefs in hunts/phase7_briefs/: 
  1) rotation_perm_fix - fix rotation family permutation via 30d exit delay
  2) event_drift_wf_fix - fix event_drift walk-forward via dispersion gating
  3) xasset_crypto_regime - cross-asset risk-parity with crypto
  4) tail_risk_positive_excess - tail-risk with positive carry
  5) factor_momentum_genuine - regime-aware multi-factor timing.
  Each brief has frozen parameter grids, 7 gates including decay-adjusted Sharpe.
  Generate YAML specs for each family that pass all 7 gates." \
  --provider opencode --model muse-spark-1.3-contributor-free
```

## OpenCode Swarm Validation (Parallel)

When Prime Agent produces candidate specs, launch parallel validation:

```bash
# For each candidate spec produced by Prime Agent:
python scripts/hunt_runner.py run --brief <brief.yaml> --out hunts/<family>/<run_id>
python scripts/hunt_runner.py collect --dir hunts/<family>/<run_id> --registry strategies/registry.json
```

## Hermes Recording (Automatic)

When candidates pass all 7 gates:
```bash
# Hermes records to registry.json and docs/data/
# Updates strategies/registry.json with new entry
# Creates eval JSON in docs/data/cycleXXX_eval_<family>.json
```

## Current Status (As of 2026-09-21)

### Evaluation Results (62 candidates)
| Status | Count |
|--------|-------|
| Passed ALL 7 gates | 2 (event_drift_h20, event_drift_h21) |
| Pass G7 only | 19 |
| Pass G4 only | 12 |
| Fail both | 41 |

### Closest to Full Passage
| Family | G4 (perm_p) | G7 (decay_sharpe) | Gap |
|--------|-------------|-------------------|-----|
| rotation_h25-h31 | 0.075-0.125 | 0.65-0.72 | Fix G4 |
| event_drift_h18 | 0.005 | 0.506 | Fix G7 |
| ensemble_h14 | 0.175 | 0.587 | Fix G4 |

## Autonomous Execution Loop

```python
# Pseudocode for autonomous execution
while not 5_strategies_pass_all_7_gates:
    # 1. Prime Agent evolves candidates from briefs
    candidates = prime_agent.evolve(phase7_briefs)
    
    # 2. OpenCode Swarm validates in parallel
    for candidate in candidates:
        opencode_swarm.validate(candidate, gates=7)
    
    # 3. Hermes records approved
    for approved in validated:
        hermes.record(approved)
    
    # 4. Failure ledger updated
    for rejected in rejected:
        failure_ledger.log(rejected)
    
    # 5. Check completion
    if count_passed_all_7() >= 5:
        break
    
    # 6. Update briefs with lessons from failure ledger
    phase7_briefs.update(failure_ledger.lessons())
```

## Automation Scripts Ready

| Script | Purpose | Status |
|--------|---------|--------|
| `scripts/hunt_runner.py` | Run/collect/status with Gate 7 | ✅ |
| `scripts/preregister.py` | Freeze/record with freeze-block | ✅ |
| `src/ops/hunt_gate_evaluator.py` | 7-gate evaluator with Gate 7 | ✅ |
| `src/backtest/defend/discard_log.py` | Failure ledger + zombie guard | ✅ |
| `src/ops/preregistration.py` | Freeze-block verification | ✅ |
| `scripts/hunt_rotation_H29.py` | Template for rotation family | ✅ |
| `scripts/hunt_drift_H21.py` | Template for event_drift family | ✅ |
| `scripts/hunt_xasset_H33.py` | Template for xasset family | ✅ |
| `scripts/hunt_tail_sentinel_H9.py` | Template for tail_risk family | ✅ |

## Next Autonomous Actions

1. **Create hunt scripts** for 5 Phase 7 families (using templates)
2. **Launch Prime Agent** with 5 briefs (when available)
3. **Launch OpenCode Swarm** for parallel validation
4. **Monitor failure ledger** for lessons
5. **Iterate** until 5 strategies pass all 7 gates

## Success Criteria

- [ ] 5 strategies pass all 7 gates
- [ ] All 5 recorded in `strategies/registry.json`
- [ ] All 5 have eval JSONs in `docs/data/`
- [ ] Failure ledger populated with lessons
- [ ] Phase 7 hunt cycle complete

---

*Generated: 2026-09-21 | Hunt Protocol v2 | Gate 7 Active | Autonomous Execution Ready*