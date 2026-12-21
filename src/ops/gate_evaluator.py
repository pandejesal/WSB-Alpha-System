import json
import logging
import os
from typing import Any

from src.ops.alerts import AlertManager
from src.ops.artifacts import extract_fills, is_confirmed_fill, sleeve_of
from src.ops.killswitch import KillSwitch

logger = logging.getLogger(__name__)

MIN_PAPER_TRADES = 50
MIN_TRADES_PER_SLEEVE = 10
SMA200_EXEMPT = "spy_sma200"
MIN_CONSECUTIVE_HEARTBEAT_DAYS = 7
# Registry rows with these statuses are not deployed sleeves (the registry's
# inactive/retired convention; rows without a status count as alive).
REGISTRY_INACTIVE_STATUSES = frozenset({"inactive", "retired"})
# G4 (audit F12): README promotion bar for the in-sample permutation
# protocol (see docs/research/VIABILITY-REPRO-2026-08-10.md, validation.main).
G4_P_MAX = 0.01


class GateEvaluator:
    """
    Gate evaluator computing G1-G7 from docs/data/ops/* artifacts.
    If G1/G2/G3 fail -> CRITICAL alert + auto-halt NEW orders only (never auto-flat).
    evaluate_g1..g7 and evaluate_all are PURE functions of data dictionaries:
    no file I/O, no network, no broker. All I/O lives in main()/load_artifacts().

    Artifact contract (src/ops/artifacts.py): fills is the list extracted from
    docs/data/ops/fills.json, which PaperExecutor writes as
    {"run_id": ..., "fills": [...]}. Only broker-confirmed fills (status
    FILLED/PARTIAL with avg_px) count toward G1/G2; submissions do not.

    Gate semantics (audit F12 — one promotion rule, documented):
    ----------------------------------------------------------
    OPERATIONAL INTEGRITY gates (G1-G3) auto-halt NEW orders on failure:
      G1 volume, G2 per-sleeve coverage, G3 OOS-Sharpe CI — their failure
      means the LIVE/operational process itself is not functioning or not
      measurable (not running, wrong portfolio coverage, negative edge CI).
      Halting protects real capital.
    PROMOTION QUALITY gates (G4-G7) do NOT auto-halt:
      G4 permutation evidence, G5 heartbeat history, G6 kill-switch
      rehearsal, G7 reconciliation-clean. Gap: these gates measure
      RESEARCH QUALITY / READINESS FOR PROMOTION, not live operational
      integrity. Failing them blocks promotion (registry stays paper-only;
      evaluate_all results gate registry promotion); they are not evidence
      that a running process is broken, so halting live ops for them would
      conflate "not promotable" with "unsafe to operate". G4/G7 failures are
      still logged loudly the moment they are computed.
    """
    def __init__(self, data_dir: str = "docs/data", registry_path: str = "strategies/registry.json"):
        self.data_dir = data_dir
        self.ops_dir = os.path.join(data_dir, "ops")
        self.paper_dir = os.path.join(data_dir, "paper")
        self.registry_path = registry_path

    def evaluate_g1(self, fills: list) -> tuple[bool, int]:
        """G1: >= 50 broker-confirmed paper trades executed by the live system."""
        count = len([f for f in (fills or []) if is_confirmed_fill(f)])
        return count >= MIN_PAPER_TRADES, count

    def evaluate_g2(
        self,
        fills: list,
        active_sleeves: list[str] | None = None,
    ) -> tuple[bool, dict[str, int]]:
        """G2: >= 10 broker-confirmed trades per active sleeve (spy_sma200 exempt).

        ``active_sleeves`` is the roster of sleeves that are supposed to be
        trading. When it is provided, every non-exempt roster sleeve must reach
        MIN_TRADES_PER_SLEEVE confirmed fills; a roster sleeve with no fills is
        treated as zero and fails the gate. When it is None only sleeves that
        appear in fills can be checked (historical behavior), so callers that
        know the roster should always pass it.
        """
        counts: dict[str, int] = {}
        for fill in fills or []:
            if not is_confirmed_fill(fill):
                continue
            sleeve = sleeve_of(fill)
            if sleeve:
                counts[sleeve] = counts.get(sleeve, 0) + 1

        passed = True
        for sleeve, count in counts.items():
            if sleeve != SMA200_EXEMPT and count < MIN_TRADES_PER_SLEEVE:
                passed = False

        # A sleeve with zero fills must be checked against the active roster, not
        # silently skipped: without any fills the gate cannot pass.
        if not counts:
            passed = False

        # Roster coverage: a roster sleeve missing from counts has zero
        # confirmed fills. Without this loop one traded sleeve hid every silent
        # sleeve, which is fail-open for an operational halt gate.
        for sleeve in active_sleeves or []:
            if not sleeve or sleeve == SMA200_EXEMPT:
                continue
            count = counts.get(sleeve, 0)
            if count < MIN_TRADES_PER_SLEEVE:
                logger.warning(
                    f"G2 sleeve {sleeve} has {count} confirmed fills (< {MIN_TRADES_PER_SLEEVE}) — failing."
                )
                passed = False
        return passed, counts

    def evaluate_g3(self, sharpe_data: dict) -> tuple[bool, float]:
        """G3: Sharpe with CI; lower bound of 90% CI > 0."""
        ci_lower = (sharpe_data or {}).get("ci_lower", 0.0)
        return ci_lower > 0.0, ci_lower

    def evaluate_g4(self, perm_data: dict) -> bool:
        """G4: permutation-test promotion evidence (audit F12 semantics).

        Hypothesis (aligned with docs/README + validation.py,audit F10/12):
          H0 : the strategy's joint (return, Sharpe) performance is
               exchangeable with the performance of the SAME strategy on
               permuted/random signal schedules — there is no exploitable
               edge.
          H1 : the real performance dominates the permutation null.
        Statistic: empirical one-sided upper-tail permutation p-value
               p = (k + 1) / (N + 1), k = number of permutations at least as
               extreme as the real run (both return AND Sharpe), N = 200.
        Direction: SMALLER p = stronger evidence of a real edge.
        Promotion condition: p < G4_P_MAX (0.01 — the README's in-sample
               permutation bar). A p >= threshold means the null distribution
               plausibly produced the observed performance → no promotion.
        Missing/corrupt p_value fails closed (>= threshold).
        """
        p_value = (perm_data or {}).get("p_value", 1.0)
        try:
            numeric = float(p_value)
        except (TypeError, ValueError):
            logger.error(f"G4 non-numeric p_value {p_value!r} — failing closed.")
            return False
        if numeric != numeric:  # NaN guard
            logger.error("G4 NaN p_value — failing closed.")
            return False
        return numeric < G4_P_MAX

    def evaluate_g5(self, heartbeats: dict) -> bool:
        """G5: Telegram heartbeat seen for >= 7 consecutive trading days."""
        if not isinstance(heartbeats, dict):
            return False
        dates = _trading_days_from_data(heartbeats)
        return _has_consecutive_trading_days(dates, MIN_CONSECUTIVE_HEARTBEAT_DAYS)

    def evaluate_g6(self, rehearsal: dict) -> bool:
        """G6: Kill-switch rehearsal documented once (tier-2 + tier-3 exercised, then restored)."""
        return rehearsal is not None and rehearsal.get("restored") is True

    def evaluate_g7(self, recon: dict) -> bool:
        """G7: Reconciliation check: zero unresolved fill/order mismatches."""
        return recon is not None and recon.get("status") == "clean"

    def evaluate_all(self, data: dict) -> dict:
        """
        Pure evaluation of all gates from a data dictionary:
        data = {"fills": [...], "active_sleeves": [...], "sharpe": {...},
                "permutation": {...}, "heartbeats": {...}, "rehearsal": {...},
                "reconciliation": {...}}
        ``active_sleeves`` is optional; when omitted G2 cannot see silent sleeves.
        """
        g1_pass, g1_count = self.evaluate_g1(data.get("fills", []))
        g2_pass, g2_counts = self.evaluate_g2(data.get("fills", []), data.get("active_sleeves"))
        g3_pass, g3_ci = self.evaluate_g3(data.get("sharpe", {}))
        g4_pass = self.evaluate_g4(data.get("permutation", {}))
        g5_pass = self.evaluate_g5(data.get("heartbeats", {}))
        g6_pass = self.evaluate_g6(data.get("rehearsal", {}))
        g7_pass = self.evaluate_g7(data.get("reconciliation", {}))

        return {
            "G1": g1_pass,
            "G2": g2_pass,
            "G3": g3_pass,
            "G4": g4_pass,
            "G5": g5_pass,
            "G6": g6_pass,
            "G7": g7_pass,
            "details": {
                "G1": {"trades": g1_count},
                "G2": {"per_sleeve": g2_counts},
                "G3": {"ci_lower": g3_ci}
            }
        }

    def load_artifacts(self) -> dict:
        """Reads all gate inputs from disk (the ONLY I/O surface).

        fills.json is read through src.ops.artifacts.extract_fills so the
        canonical wrapper shape and per-fill schema are validated here; a
        malformed artifact fails closed (empty fills -> G1/G2 fail) with an
        error log rather than silently counting the wrong thing.
        """
        return {
            "fills": self._read_fills(os.path.join(self.ops_dir, "fills.json")),
            "active_sleeves": self._active_sleeves(),
            "sharpe": self._read_json(os.path.join(self.paper_dir, "sharpe.json")) or {},
            "permutation": self._read_json(os.path.join(self.data_dir, "permutation_study.json")) or {},
            "heartbeats": self._read_json(os.path.join(self.ops_dir, "heartbeat.json")) or {},
            "rehearsal": self._read_json(os.path.join(self.ops_dir, "kill_switch_rehearsal.json")) or {},
            "reconciliation": self._read_json(os.path.join(self.ops_dir, "reconciliation.json")) or {}
        }

    def _active_sleeves(self) -> list[str] | None:
        """Active sleeve roster, or None when no roster is knowable.

        Union of the registry's deployed rows and the latest plan's sleeves:
        a sleeve is active if either artifact says so. That is deliberately
        fail-closed (an extra roster entry can only make G2 stricter), and it
        matters because plan.json is optional in CI while the registry is
        tracked. Both artifacts are optional; a missing or corrupt one
        contributes nothing.
        """
        registry = self._read_json(self.registry_path)
        plan = self._read_json(os.path.join(self.ops_dir, "plan.json"))
        return _merge_sleeves(_sleeves_from_registry(registry), _sleeves_from_plan(plan))

    def _read_fills(self, path: str) -> list:
        """Parse + validate the fills artifact; fail closed to [] on any problem."""
        raw = self._read_json(path)
        if raw is None:
            return []
        try:
            return extract_fills(raw)
        except ValueError as e:
            logger.error(f"Malformed fills artifact {path}: {e} — failing closed (no confirmed fills).")
            return []

    def _read_json(self, path: str) -> Any:
        if os.path.exists(path):
            try:
                with open(path, "r") as f:
                    return json.load(f)
            except Exception as e:  # noqa: BLE001 - Catching Exception to log error
                logger.error(f"Failed to read {path}: {e}")
        return None

    def enforce_halt(self, results: dict) -> None:
        """CRITICAL alert + auto-halt NEW orders only when G1/G2/G3 fail. Never auto-flat.

        Why only G1-G3 (audit F12): they measure live operational integrity
        (trade volume, sleeve coverage, OOS-Sharpe CI). Their failure is
        evidence the running system is broken or unsafe, so the halt is
        automatic. G4-G7 failures assess promotion readiness instead; they
        block PROMOTION through evaluate_all results but must not halt a
        functioning live/paper process. See the class docstring.
        """
        if not (results.get("G1") and results.get("G2") and results.get("G3")):
            logger.warning("G1, G2, or G3 failed. Triggering auto-halt of new orders.")
            ks = KillSwitch()
            if ks.get_state() == "off":
                ks.set_state("halt_new_orders")
                try:
                    AlertManager().send("CRITICAL", f"Gate Evaluator auto-halt triggered. Results: {results}")
                except Exception as e:  # noqa: BLE001 - alerting must not crash the job
                    logger.error(f"Failed to send CRITICAL alert: {e}")


def _sleeves_from_registry(registry: Any) -> list[str]:
    """Active sleeve ids from a registry document.

    A row is active unless its status is inactive/retired; a row without a
    status is active, matching the registry's alive/dead convention
    (src/ops/strategy_registry.recompute_generation_counts) and
    PortfolioManager's ``status != "inactive"`` filter.
    """
    if not isinstance(registry, dict):
        return []
    rows = registry.get("strategies")
    if not isinstance(rows, list):
        return []
    roster: list[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        if str(row.get("status", "")).lower() in REGISTRY_INACTIVE_STATUSES:
            continue
        sleeve_id = row.get("id")
        if isinstance(sleeve_id, str) and sleeve_id and sleeve_id not in roster:
            roster.append(sleeve_id)
    return roster


def _sleeves_from_plan(plan: Any) -> list[str]:
    """Sleeve ids from a plan artifact's ``sleeves`` entries, order preserved."""
    if not isinstance(plan, dict):
        return []
    entries = plan.get("sleeves")
    if not isinstance(entries, list):
        return []
    roster: list[str] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        sleeve_id = entry.get("id")
        if isinstance(sleeve_id, str) and sleeve_id and sleeve_id not in roster:
            roster.append(sleeve_id)
    return roster


def _merge_sleeves(*rosters: list[str]) -> list[str] | None:
    """Ordered union of rosters; None when all are empty (roster unknowable)."""
    merged: list[str] = []
    for roster in rosters:
        for sleeve_id in roster:
            if sleeve_id not in merged:
                merged.append(sleeve_id)
    return merged or None


def _trading_days_from_data(heartbeats: dict) -> list[str]:
    """Extracts distinct Mon-Fri dates (YYYY-MM-DD) from a heartbeat artifact's history."""
    history = heartbeats.get("history", [])
    dates: list[str] = []
    for entry in history:
        ts_str = entry.get("ts", "")
        if not ts_str:
            continue
        try:
            ts = __import__("datetime").datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        except Exception:  # noqa: BLE001 - skip corrupt entries
            continue
        if ts.weekday() >= 5:
            continue
        day = ts.strftime("%Y-%m-%d")
        if not dates or dates[-1] != day:
            dates.append(day)
    return dates


def _has_consecutive_trading_days(dates: list[str], min_days: int) -> bool:
    """True if dates contains >= min_days consecutive trading days (Mon-Fri, weekend gaps allowed)."""
    if len(dates) < min_days:
        return False
    from datetime import datetime as _dt

    current_streak = 1
    prev = None
    for day in dates:
        if prev is None:
            prev = day
            continue
        prev_dt = _dt.strptime(prev, "%Y-%m-%d")
        cur_dt = _dt.strptime(day, "%Y-%m-%d")
        delta_days = (cur_dt - prev_dt).days
        if delta_days == 1:
            current_streak += 1
        elif delta_days == 3 and prev_dt.weekday() == 4 and cur_dt.weekday() == 0:
            current_streak += 1  # Friday -> Monday
        elif delta_days == 2 and prev_dt.weekday() == 4 and cur_dt.weekday() == 1:
            current_streak += 1  # Friday -> Tuesday (Monday holiday)
        else:
            current_streak = 1
        prev = day
        if current_streak >= min_days:
            return True
    return current_streak >= min_days


def main() -> int:
    logging.basicConfig(level=logging.INFO)
    evaluator = GateEvaluator()
    data = evaluator.load_artifacts()
    results = evaluator.evaluate_all(data)
    logger.info(f"Gate Evaluation Results: {results}")
    evaluator.enforce_halt(results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())