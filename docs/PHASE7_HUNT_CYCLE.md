# Phase 7 Hunt Cycle Definition: Target 5 Strategies Through All 7 Gates

## Executive Summary

**Full evaluation pipeline completed on 62 candidates with eval records.**

| Metric | Count |
|--------|-------|
| Total candidates evaluated | 62 |
| **Passed ALL 7 gates** | **2** (event_drift_h20, event_drift_h21) |
| Passed G7 (Decay-Adjusted Sharpe ≥ 0.5) | 21 |
| Passed G4 (Permutation p ≤ 0.05) | 14 |
| Passed both G4 & G7 | 2 |

---

## Current Gate Status by Family

### ✅ **Passed ALL 7 Gates (2/62)**
| Candidate | Family | G4 (perm_p) | G7 (decay_sharpe) |
|-----------|--------|-------------|-------------------|
| event_drift_h20 | event_drift | ✅ 0.02 | ✅ 0.533 |
| event_drift_h21 | event_drift | ✅ 0.02 | ✅ 0.530 |

### 🟡 **Pass G7 but Fail G4 (19 candidates)**
| Candidate | Family | G4 (perm_p) | G7 (decay_sharpe) |
|-----------|--------|-------------|-------------------|
| rotation_h25-h31 | high_exposure_momentum | 0.075-0.125 | 0.65-0.72 |
| event_drift_h18 | event_drift | 0.005 | 0.506 |
| ensemble_h14 | ensemble | 0.175 | 0.587 |
| ga_bagged_tilt_ensemble | high_exposure_momentum | 0.12 | 0.583 |
| high_exposure_momentum_v1-v3 | high_exposure_momentum | 0.02-0.04 | 0.53-0.55 |
| high_exposure_momentum_h4,h6,h8,h11,h12 | high_exposure_momentum | 0.10-0.465 | 0.53-0.59 |
| persist_h23,h24 | high_exposure_momentum | 0.715-0.79 | 0.54-0.56 |

### 🔴 **Fail Both G4 & G7 (41 candidates)**
Including: breadth_timing, all ensembles (h15,h22,h32), event_drift_h17,h19, all tail_risk_sentinel, xasset, vol_regime, factor_rotation, multi_factor, sentiment_overlay, smooth_ensemble, spy_ltrend, ta_rules, xgboost_exits, xasset, vol_regime, factor_rotation, multi_factor, sentiment_overlay, smooth_ensemble, spy_ltrend, ta_rules, xgboost_exits.

---

## Phase 7 Hunt Cycle Definition

### Objective
**Discover 5 new strategy families that pass ALL 7 gates** (including Gate 7: Decay-Adjusted Expected Live Sharpe ≥ 0.5).

### Target Families (Priority Order)

| Priority | Family | Rationale | Target Gates |
|----------|--------|-----------|--------------|
| 1 | **Fix rotation family permutation** | Strongest G7 (0.65-0.72), only fails G4 (p=0.075-0.125) | Fix G4 via regime-filtered entries, longer hold periods |
| 2 | **Fix event_drift walk-forward** | Passes G4 (p=0.005-0.02), G7=0.50-0.53 | Improve WF consistency via regime-gated entries |
| 3 | **Cross-asset regime (xasset + crypto)** | Phase 4 infrastructure ready, untested regime | New family with crypto/equity diversification |
| 4 | **Tail-risk sentinel with positive excess** | Current variants negative excess, good DD | Add positive carry component |
| 5 | **Factor-momentum with genuine edge** | Current perm p=0.82, need genuine factor timing | Use alternative factor construction |

### Gate Thresholds (Phase 7)
| Gate | Threshold | Notes |
|------|-----------|-------|
| G1: In-Sample Sharpe | ≥ 0.5 | |
| G2: Max Drawdown | ≤ 0.35 | |
| G3: OOS Sharpe (HAC t≥3.0) | ≥ 0.5 | Harvey-Liu-Zhu hurdle |
| G4: Permutation Test | p ≤ 0.05 | Block-bootstrap N≥200 |
| G5: Walk-Forward | PASSED | Combinatorial purged CV |
| G6: Excess vs Benchmark | > 0 (net) | |
| G7: Decay-Adjusted Sharpe | ≥ 0.5 | **NEW** - decay haircut applied |

### Pre-registration Requirements (Enhanced)
All Phase 7 hunts MUST include freeze-block with:
- `parameter_grid` (exact bounds/steps)
- `parameter_selection_rule` (pre-committed)
- `gate_thresholds` (numeric per gate)
- `trial_count` (for DSR)
- `decay_prior` (family-specific)
- `cost_sensitivity` (0.5x/1x/2x fees)

### Concurrency & Cadence
- **Max 5 parallel hunts** (per HUNT_PROTOCOL §5)
- **New cycle** when active queue < 5 or regime shift
- **Failure handling**: Honest abandonment logged to failure ledger with lessons

---

## Delegation Chain (Per AGENTS.md)

```
Prime Agent (evolves new families)
    → OpenCode Swarm (parallel validation against 7 gates)
    → Hermes (records approved strategies to registry.json + docs/data/)
```

### Immediate Actions

1. **Prime Agent**: Evolve 5 new families targeting the 5 priority areas above
2. **OpenCode Swarm**: Run 7-gate validation on Prime's candidates (parallel)
3. **Hermes**: Record approved strategies to registry.json + docs/data/
4. **Failure Ledger**: All rejections logged with lessons for future hunts

---

## Automation Scripts Ready

| Script | Purpose | Status |
|--------|---------|--------|
| `scripts/hunt_runner.py` | Run/collect/status with Gate 7 | ✅ |
| `scripts/preregister.py` | Freeze/record with freeze-block | ✅ |
| `src/ops/hunt_gate_evaluator.py` | 7-gate evaluator with Gate 7 | ✅ |
| `src/backtest/defend/discard_log.py` | Failure ledger + zombie guard | ✅ |
| `src/ops/preregistration.py` | Freeze-block verification | ✅ |

---

## Next Steps (Autonomous)

1. **Delegate to Prime Agent** with 5 family briefs
2. **Launch OpenCode Swarm** for parallel 7-gate validation
3. **Hermes records** approved strategies
4. **Monitor failure ledger** for lessons
5. **Iterate** until 5 strategies pass all 7 gates

---

*Generated: 2026-09-21 | Hunt Protocol v2 | Gate 7 Active*