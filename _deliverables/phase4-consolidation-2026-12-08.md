# Phase 4 — Consolidation Inventory (2026-12-08)

After Phases 1-3 (execution safety, backtest trust, CI trust) were merged in
PR #188, this pass inventories the duplicated implementations named in the
remediation plan and defines one canonical owner per concern.

## Ground rules
- Behaviour-preserving: every consolidation is bracketed by the existing
  suite, and touched clusters get known-answer tests.
- No live-execution path is restructured without dedicated tests; clusters
  that touch order placement are sequenced last.
- One canonical module per concern; duplicates either delegate or are
  documented as a distinct layer with an explicit boundary.

## Clusters

### C1. Backtest metrics math — ✅ DONE this pass
- Canonical: `src/backtest/metrics.py` (`safe_sharpe`, `safe_sortino`,
  `max_drawdown`, `profit_factor`).
- Duplicates found: `src/backtest/qlib_topk.py::compute_metrics` (Sharpe +
  drawdown), `src/backtest/incubation_manager.py::calculate_metrics`
  (profit factor + drawdown), `src/research/self_learning_agent.py::calculate_metrics`
  (Sharpe + drawdown).
- Action: helpers extracted into `metrics.py`; the three modules delegate.
  Their module-specific outputs (turnover, CAGR, win rate) stay local.
- Risk: low (research/reporting only).

### C2. Validation interfaces
- Canonical: `src/backtest/walk_forward_engine.py` (`validate` = fixed
  strategy OOS; `validate_fit` = fit-then-test with purge).
- Distinct layer: `src/backtest/optimization/walk_forward.py::WalkForwardOptimizer`
  (calendar windows + parameter grid + best-train Sharpe → OOS scoring).
  It is a *research optimizer*, not a promotion gate; it lacks purge/embargo.
- Action (done): boundary documented in the optimizer docstring (research
  tooling, never promotes; purge/embargo lives in `validate_fit`). Its metric
  math stays with the strategy objects it scores, so there is no C1 reuse to
  make here.
- Risk: low-medium (tests/test_optimization.py pins window shapes).

### C3. Position sizing / portfolio risk
- Canonical: `src/risk/position_sizing.py` (audited, capped, fail-closed).
- Others: `src/risk/position_sizer.py` (Kelly research sizing),
  `src/risk/alptrading_sizing.py` (safety caps), `src/risk/portfolio_manager.py`,
  `src/risk/portfolio_optimization.py`, `src/ops/portfolio.py`,
  `src/risk/circuit_breakers.py` vs `src/ops/risk.py`.
- Decision: sizing that produces trade orders must flow through the
  canonical module's caps. Kelly/safety helpers may stay, but must delegate
  final clamp. Comparing the circuit-breaker pair needs a semantics diff
  first (one may read ops state while the other is pure math).
- Risk: HIGH (changes order sizes) → dedicated pass with tests, not this one.
- Status: documented boundary only.

### C4. Broker executors
- Layering observed: `base_broker` (interface) → `alpaca_broker` /
  `ccxt_broker` / `india_paper_broker` (venues) → `execution_wrapper`
  (retries/idempotency) → `paper_executor` / `live_alpaca_executor` /
  `live_crypto_executor` (flows) → `universal_broker` / `execution_adapter` /
  `execution_bridge` / `async_executor` (plumbing).
- Action: no code change in this pass; the boundary is the
  `BaseBroker` interface plus `ExecutionWrapper` (single retry/idempotency
  owner). Any executor bypassing the wrapper is a bug to fix individually.
- Risk: HIGH → later pass.

### C5. Reconciliation schemas — ✅ DONE this pass
- Canonical: `src/ops/artifacts.py` (Phase 1), consumed by `gate_evaluator`,
  `scripts/reconcile.py`, `scripts/baseline_paper_track.py`.
- Remaining ad-hoc parsing found and migrated: `scripts/baseline_paper_track.py`
  (`sleeve_summary`, `monthly_pnl`) and `scripts/build_paper_months.py`
  (`month_key`, `monthly_pnl`) each re-implemented fill iteration.
- Action: new `src/ops/paper_analytics.py` holds the one implementation
  (`month_key`, `monthly_pnl`) built on `extract_fills` / `is_confirmed_fill`;
  both scripts import it. `sleeve_summary` now uses `sleeve_of` (canonical
  `sleeve_id` + legacy fallback). Test fixtures moved to the canonical fill
  schema.
- Behaviour note: PARTIAL fills with `avg_px` now count (they are real
  executed quantity) where the scripts previously accepted only FILLED.
- Risk: low.

### C6. Promotion gates
- Three levels: `src/ops/gate_evaluator.py` (live-promotion G1-G7),
  `src/ops/hunt_gate_evaluator.py` (hunt selection G1-G4 etc.),
  `scripts/promotion_gate.py` (registry-level dashboard gate), plus
  `src/ops/india_gate_spec.py`.
- Action: they operate at different layers; the shared concern is the
  *threshold vocabulary* (p-value direction, DSR, min trades). Next step is a
  single `src/ops/gate_common.py` with shared thresholds/result type, then
  make each evaluator import it.
- Risk: medium (threshold semantics) → own pass.

## Sequencing
1. C1 (done) → C5 scan → C2 → C6 → C3 → C4.
