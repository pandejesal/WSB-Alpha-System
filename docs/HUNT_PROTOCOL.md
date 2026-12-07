# WSB-Alpha-System: Hunt Protocol (Enhanced v2)

This document defines the operating protocol for parallel OpenCode/Jules hunt sessions. These autonomous sessions are strictly designed to discover and evaluate **NEW** strategy families with **preregistered replication discipline** and **decay-adjusted acceptance gates**.

Any agent executing a hunt session MUST adhere to the discipline and contracts defined below.

---

## 1. SESSION BRIEF TEMPLATE (Enhanced)

Every hunt session must be initialized with a self-contained brief. This brief serves as the charter for the discovery process.

```markdown
### Hunt Session Brief: <Strategy Family Name>

**Family Hypothesis (Falsifiable):**
[State the core market inefficiency or edge being targeted. Must be testable. e.g., "Assets exhibiting a daily close > 20-day high with 1.5x average volume will outperform the baseline over a 20-day holding period."]

**Mechanism Story:**
[Explain the economic/behavioral mechanism. Required for replication-grade discipline.]

**Target Universe & Timeframe:**
[e.g., 100-stock liquid large-cap panel (excluding SPY/QQQ/AGG/BND), 2019-2026 Daily OHLCV]

**Data Sources:**
[e.g., YFinance daily OHLCV, FRED Macro endpoints, Reddit sentiment data]

**Data Version & Point-in-Time Flag:**
[Exact data version hash, survivorship-free universe flag, restatement-free fundamentals flag]

**Parameter Grid (Frozen):**
[Exact bounds/steps for every parameter. No post-hoc expansion.]

**Parameter Selection Rule (Frozen):**
[Pre-committed rule, e.g., "max OOS Sharpe, then deflate for N trials via DSR"]

**Indicator Definitions (Frozen):**
[Exact formulas/windows for every indicator used]

**Gate Thresholds (Frozen):**
[Numeric thresholds per gate: Sharpe_min, DD_max, OOS_min, Perm_p_max, WF_min, Excess_min, Decay_Sharpe_min]

**Benchmark Definition:**
[Exact benchmark construction: e.g., SPY identical-window twin, FF5 alpha vs raw return]

**Fee Model Spec:**
[Exact commission, slippage, borrow cost model. Pre-register cost sensitivity (0.5x/1x/2x).]

**Sample Split Rule (Frozen):**
[Exact dates for IS/OOS/walk-forward windows]

**Trial Count (N for DSR):**
[Total combos in frozen grid. Used for Deflated Sharpe Ratio.]

**Multiple Testing Correction:**
[Benjamini-Hochberg FDR / Harvey-Liu-Zhu t≥3.0 / Bonferroni]

**Permutation Details:**
[What is shuffled (entry signals / block-bootstrap), N permutations]

**Walk-Forward Windows:**
[Number of folds, purge/embargo periods, expanding vs rolling]

**Expected Deliverable:**
1. `strategies/<family_name>.yaml` (Specifying entry, exit, sizing, max_k, and params).
2. A new entry in `strategies/registry.json` configured for autonomous consumption.

**Acceptance Criteria (DONE):**
- Edge claim is pre-registered in `docs/data/`.
- YAML spec is fully complete and parses without errors.
- `registry.json` is updated and wired correctly.
- Strategy passes ALL 7 gates: Walk-Forward, Permutation, DSR, Decay-Adjusted Sharpe, and achieves positive Deflated Sharpe Ratio (DSR) ledger entry.

**Kill Criteria (Honest Abandonment):**
- Hypothesis is falsified during in-sample validation (p-value > 0.05).
- Strategy fails walk-forward out-of-sample testing.
- Over-parameterization detected, or no parameter set survives permutation gate.
- Decay-adjusted expected live Sharpe < minimum viable live Sharpe (e.g., 0.5–0.7 net).
```

---

## 2. FREEZE-BLOCK SCHEMA (Machine-Checkable)

The following fields are **frozen at `run` time** via `hunt_runner.py run` and bound by `spec_hash` (SHA-256). Any post-freeze change requires a **new hunt_id** with `parent_hunt` linkage.

| Field | Type | Description |
|-------|------|-------------|
| `spec_hash` | string | SHA-256 of frozen spec YAML |
| `frozen_at` | ISO-8601 | Timestamp of freeze |
| `frozen_by` | string | Agent/session identifier |
| `hypothesis` | string | Falsifiable claim + mechanism |
| `parameter_grid` | dict | Exact bounds/steps per parameter |
| `parameter_selection_rule` | string | Pre-committed selection logic |
| `indicator_definitions` | dict | Exact formulas/windows |
| `gate_thresholds` | dict | Numeric per-gate thresholds |
| `benchmark_definition` | string | Exact benchmark construction |
| `fee_model_spec` | dict | Commission, slippage, borrow, cost sensitivity |
| `sample_split_rule` | dict | Exact IS/OOS/WF dates |
| `trial_count` | int | Total combos in frozen grid (N for DSR) |
| `multiple_testing_correction` | string | Method + parameters |
| `permutation_details` | dict | What shuffled, N permutations |
| `walk_forward_windows` | dict | Folds, purge/embargo, expanding/rolling |
| `data_version` | string | Data version hash |
| `universe_hash` | string | Universe composition hash |
| `point_in_time_flag` | bool | Survivorship-free / restatement-free |
| `code_version` | string | Git SHA of evaluation code |
| `seed` | int | RNG seed for reproducibility |
| `replication_instructions` | string | How to reproduce exactly |
| `cost_sensitivity` | list | [0.5x, 1x, 2x] fee multipliers |
| `regime_notes` | string | Known regime dependencies |
| `known_limitations` | string | Pre-committed limitations |
| `next_steps` | string | Pre-committed follow-up |
| `parent_hunt` | string | Hunt ID if retry/revision |

---

## 3. TARGET FAMILIES

- **Selection and Scoping:** Target families are derived from macroeconomic shifts, market microstructure observations, or external research (e.g., WSB sentiment, fundamental anomalies). A family represents a distinct conceptual edge, not just a variation of moving average lengths.
- **Concurrency & Isolation:** Hunt sessions operate in parallel. However, **never** run two sessions concurrently on the exact same strategy family to prevent merge conflicts and duplicate parameter sweeping. One session owns one family end-to-end.
- **Replication vs Discovery:** Two brief types:
  - `discovery` — New family, novel hypothesis
  - `replication` — Preregistered replication of published paper (exact definition frozen)

---

## 4. OUTPUT CONTRACT

Every successfully completed hunt session MUST produce exactly the following artifacts:

1. **Strategy Specification (`strategies/<family_name>.yaml`):** A strictly formatted YAML document outlining the universe, entry/exit logic, sizing rules, concurrency caps, and exact parameters. It must match the structure of existing strategies (e.g., `breakout_burst.yaml`).
2. **Registry Integration (`strategies/registry.json`):** A new dictionary entry appended to the `strategies` list. It must be wired so that `src/ops/signals.py` and the daily operational pipeline can consume the strategy **WITHOUT** any manual Python code changes.
3. **Evaluation Record (`docs/data/`):** A formalized record proving the strategy passed the Edge Gate (see Section 5). This includes a pre-registration markdown doc, an evaluation JSON output, and the final recorded verdict.
4. **Trial Ledger Entry:** Every parameter combo evaluated is logged to `run-logs/trials.jsonl` (append-only) enabling Deflated Sharpe Ratio (DSR) and Probability of Backtest Overfitting (PBO) computation.

---

## 5. ACCEPTANCE PATH THROUGH THE EDGE GATE (7 Gates)

We enforce an absolute "honest-claims discipline." No post-hoc cherry-picking is allowed.

### Gates 1–6 (Existing)
1. **In-Sample Sharpe** ≥ threshold
2. **Max Drawdown** ≤ threshold
3. **Out-of-Sample Sharpe** ≥ threshold (Newey-West HAC t-stat)
4. **Permutation Test** p-value ≤ 0.05 (block-bootstrap, N≥200)
5. **Walk-Forward** validation PASSED (combinatorial purged CV, purge/embargo)
6. **Excess vs Benchmark** > 0 (net of costs)

### Gate 7: Decay-Adjusted Expected Live Sharpe (NEW)
**Threshold:** Expected live Sharpe ≥ minimum viable live Sharpe (default 0.5–0.7 net)

**Computation:**
```
expected_live_sharpe = IS_sharpe × decay_haircut × cost_haircut
```

**Decay Haircut Estimation:**
- Fit exponential decay α(t) = α₀·e^(−λt) on rolling OOS alpha per family
- Report half-life τ = ln(2)/λ
- Seed priors from OSCAP replication database (Chen & Zimmermann 2022) per family
- Published anomalies: ~58% mean decay (McLean & Pontiff 2016)
- Unpublished/proprietary: ~32% OOS decay

**Cost Haircut:**
- Net-of-cost Sharpe at target capacity (AUM drag included)
- Pre-registered cost sensitivity: 0.5x / 1x / 2x fees

**Structural Break / Decay-Onset Detection (for monitoring):**
- Bai–Perron (1998/2003) multiple-break test on rolling alpha series
- CUSUMSQ for variance breaks
- Kalman filter with time-varying alpha (state-space) for continuous decay estimate
- Online: Chu–Stinchcombe–White (1996) monitoring for real-time onset

**Acceptance Rule:** Pass Gate 7 iff `expected_live_sharpe ≥ min_viable_live_sharpe` AND OOS t-stat ≥ 3.0 (Harvey-Liu-Zhu hurdle).

---

## 6. CADENCE RULES

- **Concurrency:** A maximum of 3-5 parallel hunt sessions may run at any given time.
- **New Cycles:** A new hunt cycle begins when the active queue drops below the concurrency limit, or a major regime shift invalidates existing active strategies.
- **Handling Failures:** If a candidate fails the Edge Gate (kill criteria met):
  - An honest failed verdict is recorded in the evaluation record.
  - The family is either permanently retired, OR it is heavily revised requiring a completely new, distinct pre-registration document before any further testing. Failed hypotheses are never silently overwritten.
  - Failure is logged to the **Failure Ledger** (Section 9).

---

## 7. RUNNING A HUNT SESSION

The `scripts/hunt_runner.py` tool orchestrates the lifecycle of a hunt session, enforcing pre-registration discipline and validating outputs before registry entry.

### Subcommands:

**`run`**: Initializes a new session workspace.
```bash
python scripts/hunt_runner.py run --brief <brief.yaml> --out hunts/<family>/...
```
Creates session directory, copies brief, freezes claims ledger via `preregistration.freeze_preregistration`, computes `spec_hash`, writes freeze-block to `hunts/<family>/<run_id>/freeze.json`.

**`collect`**: Validates candidate artifacts.
```bash
python scripts/hunt_runner.py collect --dir hunts/<family>/<run_id> --registry strategies/registry.json
```
Scans `candidates/` for spec YAMLs, validates against `strategy_registry.validate_spec`, verifies `spec_hash` matches freeze-block, checks all 7 gate artifacts in `results/`. Invalid specs → rejected list. **Refuses to write to registry.**

**`status`**: Summarizes all hunt sessions.
```bash
python scripts/hunt_runner.py status
```
Per-cycle summary: frozen claims, candidate validation status, edge-gate artifacts, trial counts.

**Candidate Output Contract:** Every valid candidate in `candidates/` must be paired with its edge-gate artifacts (evaluation JSON) in `results/`, verifying the claim frozen during `run`.

---

## 8. ENFORCEMENT MECHANISMS (Fail-Closed)

1. **Fail-Closed Runner:** `hunt_runner.py collect` refuses evaluation without valid `spec_hash` matching freeze-block.
2. **Append-Only Trial Ledger:** Every parameter combo run is logged to `run-logs/trials.jsonl` (enables DSR/PBO).
3. **Role Separation:** Freezer (preregistration) ≠ Runner (evaluation) ≠ Collector (validation).
4. **Deviation = New Hunt:** Any post-freeze change → new `hunt_id` with `parent_hunt` linkage.
5. **Mechanical Verdict:** Verdict computed deterministically from `eval_records` vs frozen `gate_thresholds` — no human "close enough."
6. **Spec Hash Binding:** `hunt_runner.py run` writes `freeze.json` with `spec_hash`; `collect` verifies match.

---

## 9. FAILURE LEDGER (Honest-Failure Recording)

Append-only ledger at `docs/data/failure_ledger.jsonl` (or `run-logs/failures.jsonl`). Every failed hunt writes one entry:

```json
{
  "hunt_id": "rotation_h29",
  "status": "FAILED_GATE",
  "failed_gates": [
    {"gate": 7, "name": "Decay-Adjusted Sharpe", "actual": 0.42, "threshold": 0.50}
  ],
  "failure_stage": "collect",
  "failure_reason": "mechanical",
  "lessons": "Decay half-life 4 months < 6-month minimum; permutation p=0.105 > 0.05",
  "would_retry": true,
  "what_changes": "Increase hold period to 30d; test regime-filtered entries only",
  "zombie_guard": false,
  "parent_hunt": null,
  "timestamp": "2026-09-20T14:30:00Z"
}
```

**Fields:**
- `status`: `FAILED_GATE` | `FAILED_REPLICATION` | `ABANDONED` | `SUPERSEDED`
- `failure_reason`: `mechanical` (gate miss) | `methodological` (flawed hypothesis)
- `would_retry`: boolean (retry = new hunt with `parent_hunt` link)
- `zombie_guard`: true if same hypothesis retried >2x without structural change

**Lessons Feed:** Failure ledger entries feed into `dedup` section of future briefs so new hunts check failures first.

---

## 10. COEXISTENCE WITH WEEKLY SELF-IMPROVEMENT AGENT (FR-012)

Strict division of labor:
- **Hunt Sessions OWN Discovery:** New families, new YAML specs, new registry entries. Never tune active strategies.
- **Self-Improvement Agent OWNS Tuning:** Optimizes parameters of ACTIVE strategies in `registry.json`. Never introduces new families.

**Coordination Point:** Both observe `strategies/registry.json` and `docs/data/` as source of truth.

---

## 11. SINGLE-COMMAND RECORD DISCIPLINE (R-C2)

- Run `freeze` and `record` as SEPARATE commands, one invocation each.
- Do NOT chain them with `&&` (this host rejects chained shells).
- Passing pattern: run `freeze ...`, wait for exit 0, then run `record ...`.
- Zero/flat price frames are rejected by `price_guards` — fix data first.
- Commission reference: `config/risk_config.py` (reference only; values unchanged).

---

## 12. STATISTICAL STANDARDS (Reference)

- **Deflated Sharpe Ratio (DSR):** Bailey & López de Prado (2014)
  ```
  DSR = Φ[(SR̂−SR₀)√(T−1) / √(1−γ₃SR̂+((γ₄−1)/4)SR̂²)]
  SR₀ = √V[SR]·[(1−γ)Φ⁻¹(1−1/N)+γΦ⁻¹(1−1/(Ne))]
  γ≈0.5772, V[SR]≈(1−γ₃SR̂+((γ₄−1)/4)SR̂²)/(T−1)
  ```
- **Probability of Backtest Overfitting (PBO):** CSCV (Bailey et al. 2014)
- **Harvey-Liu-Zhu Hurdle:** t ≥ 3.0 for new factors
- **Benjamini-Hochberg FDR:** For multi-gate correction
- **Bai–Perron Structural Breaks:** For decay onset detection
- **Kalman Filter / Chu–Stinchcombe–White:** For online decay monitoring

---

## 13. GOTCHAS & COMMON PITFALLS

- **Grid search inflates best result** — correct for `trial_count` in DSR
- **Crypto survivorship** — delisted coins bias returns upward
- **Fee/funding sensitivity** — thin pairs die at 2x costs
- **Vague preregistration is worse than none** — must be machine-checkable
- **Shuffling returns destroys autocorrelation** — shuffle entry signals or block-bootstrap
- **Overlapping walk-forward windows inflate significance** — use purge/embargo
- **Ambiguous "what counts as a trade"** = hidden degrees of freedom
- **DSR with N=1 is meaningless** — never let a hunt agent tune after seeing results
- **Published vs unpublished decay** — published ~58%, unpublished ~32% OOS
- **Always net-of-cost** — many "decayed" anomalies are alive gross, dead net
- **Monitoring snooping** — pre-register kill thresholds; never tune on evaluation data

---

*End of Enhanced Hunt Protocol v2*