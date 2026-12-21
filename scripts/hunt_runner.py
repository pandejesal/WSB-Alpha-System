import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone

import yaml

from src.backtest.defend.discard_log import spec_sha256_of, append_failure, append_discard
from src.backtest.defend.trial_ledger import TrialLedger
from src.ops import preregistration, strategy_registry
from src.ops.hunt_gate_evaluator import HuntGateEvaluator, evaluate_candidate, load_metrics_from_eval

KNOWN_FAMILIES = ["momentum", "mean_reversion", "carry", "volatility", "sentiment", "arbitrage"]

# HUNT_PROTOCOL §2 freeze block: the runner-written fields bound by spec_hash.
FREEZE_FILENAME = "freeze.json"
FROZEN_BRIEF_SPEC = "brief_spec.yaml"
BRIEF_COPY = "brief.yaml"
HASH_SCHEME = "sha256-text-utf8-universal-newlines"
PROTOCOL_VERSION = 2

# HUNT_PROTOCOL §5: minimum gate-evidence keys an eval JSON must carry before
# collect treats a candidate as complete. Chosen from the metrics block shared
# by every existing hunt eval (hunts/*/results/eval_*.json) and mapped 1:1:
#   G1 in-sample Sharpe  -> sharpe
#   G2 max drawdown      -> max_dd
#   G3 out-of-sample     -> oos_sharpe
#   G4 permutation p     -> perm_p
#   G6 excess vs bench   -> excess
# G5 (walk-forward) and G7 (decay) evidence are deliberately NOT in this hard
# set: existing eval schemas carry them in incompatible shapes (top-level
# "wf"/"walk_forward", metrics "wf_status", "overlays"), and G7 is already
# evaluated numerically by the existing Gate 7 check below.
GATE_EVIDENCE_KEYS = ("sharpe", "max_dd", "oos_sharpe", "perm_p", "excess")

_SHA256_HEX_CHARS = frozenset("0123456789abcdef")

# B5a (P2-S9 / F3-H1): hunt→evolve taxonomy alignment.
# The hunt factory briefs use 6 conceptual families (KNOWN_FAMILIES above),
# while the evolve loop (evolve_real.py FAMILIES, READ-ONLY — do not edit)
# searches 10 concrete families:
#   ["spy_sma", "spy_rsi2", "btc_vol", "btc_donchian", "us_momentum",
#    "us_lowvol", "spy_ltrend", "us_ltrend", "gap_mr", "btc_regime"]
# This alias map translates each hunt family to the evolve families that can
# consume its briefs, so hunt output feeds the loop without manual rewrites.
# KNOWN_FAMILIES is intentionally left unchanged for backward compat.
FAMILY_EVOLVE_ALIASES = {
    # Trend/momentum briefs feed the momentum + long-trend evolve families.
    "momentum": ["us_momentum", "spy_sma", "spy_ltrend", "us_ltrend"],
    # Mean-reversion briefs feed the RSI and overnight-gap MR evolve families.
    "mean_reversion": ["spy_rsi2", "gap_mr"],
    # No dedicated carry family exists in the evolve loop; us_lowvol is the
    # nearest proxy (low-vol selection). Documented caveat, not a claim of fit.
    "carry": ["us_lowvol"],
    # Volatility briefs feed the three BTC volatility/regime evolve families
    # (evolve_real._BTC_FAMILIES = btc_vol, btc_donchian, btc_regime).
    "volatility": ["btc_vol", "btc_donchian", "btc_regime"],
    # Sentiment acts as an entry filter / risk modifier; its briefs feed the
    # gap-MR loop where the sentiment overlay is evaluated.
    "sentiment": ["gap_mr"],
    # No arbitrage family exists in the evolve loop: empty list on purpose,
    # so validation emits the no-evolve-target warning below.
    "arbitrage": [],
}


def resolve_evolve_families(family):
    """Return evolve-loop families consuming hunt briefs of `family`.

    Prints a validation warning and returns [] when the brief family has no
    evolve target (unknown family, or a known family with no loop coverage
    such as arbitrage). Never raises: hunt discovery stays fail-open here;
    the edge gate remains the fail-closed enforcement point.
    """
    targets = FAMILY_EVOLVE_ALIASES.get(family, [])
    if not targets:
        print(
            f"WARNING: Hunt family '{family}' has no evolve-loop target. "
            "Brief cannot feed evolve_real.py FAMILIES; add loop coverage or "
            "keep the hunt as registry-only."
        )
    return list(targets)


def load_brief(brief_path):
    with open(brief_path, 'r') as f:
        brief = yaml.safe_load(f)

    if not isinstance(brief, dict):
        raise ValueError(f"Brief at {brief_path} is not a valid YAML mapping")

    required_fields = ["family", "universe", "hypothesis", "acceptance", "lookback_constraints", "edge_gate_params"]
    missing = [f for f in required_fields if f not in brief]
    if missing:
        raise ValueError(f"Brief at {brief_path} is missing required fields: {', '.join(missing)}")

    import re
    family = brief.get("family", "")
    if not re.match(r'^[a-z0-9_]+$', family):
        raise ValueError(f"Invalid family name '{family}'. Must contain only lowercase letters, numbers, and underscores.")

    if family not in KNOWN_FAMILIES:
        print(f"WARNING: Unknown family '{family}'. Discovery is encouraged, but ensure it does not overlap with existing families.")

    # B5a: validate hunt→evolve taxonomy coverage (warns when no loop target).
    resolve_evolve_families(family)

    return brief


def _is_sha256_hex(value):
    """True when ``value`` is a lowercase SHA-256 hex digest."""
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in _SHA256_HEX_CHARS for char in value)
    )


def _load_freeze_block(path):
    """Load and shape-check a hunt freeze block.

    Returns ``(block, error)``. ``block`` is the parsed mapping only when the
    file exists, parses as a JSON object and carries a 64-hex ``spec_hash``;
    otherwise it is ``None`` and ``error`` says why (missing, unreadable,
    malformed). Fail-closed by contract: callers must treat any error as a
    reason to reject, never as a reason to skip the check.
    """
    if not os.path.exists(path):
        return None, f"freeze block not found at {path} (run `hunt_runner.py run` first)"
    try:
        with open(path, "r", encoding="utf-8") as fh:
            block = json.load(fh)
    except (OSError, ValueError) as exc:
        return None, f"freeze block at {path} is unreadable or malformed ({exc})"
    if not isinstance(block, dict):
        return None, f"freeze block at {path} is malformed (expected a JSON object)"
    if not _is_sha256_hex(block.get("spec_hash")):
        return None, f"freeze block at {path} is malformed (missing or invalid spec_hash)"
    return block, None


def _git_head_sha():
    """Best-effort git HEAD sha for the freeze block's ``code_version``.

    Runs in the repository that owns this script, so it resolves even when the
    process cwd is elsewhere. Never raises: provenance, not a gate.
    """
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=os.path.dirname(os.path.abspath(__file__)),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        sha = proc.stdout.strip()
        return sha if proc.returncode == 0 and sha else "unknown"
    except Exception:  # noqa: BLE001 - code_version is best effort
        return "unknown"


def do_run(args):
    brief = load_brief(args.brief)
    family = brief["family"]

    now = datetime.now(timezone.utc)
    # YYYYMMDD-HHMM family-slug
    run_id_prefix = now.strftime('%Y%m%d-%H%M')
    family_slug = family.replace('_', '-')
    run_id = f"{run_id_prefix} {family_slug}"
    run_id_slug = f"{run_id_prefix}_{family_slug}"

    # Setup directories
    out_dir = args.out
    if not out_dir:
        out_dir = os.path.join("hunts", family, run_id_slug)

    os.makedirs(out_dir, exist_ok=True)
    candidates_dir = os.path.join(out_dir, "candidates")
    results_dir = os.path.join(out_dir, "results")
    os.makedirs(candidates_dir, exist_ok=True)
    os.makedirs(results_dir, exist_ok=True)

    # Copy brief
    brief_copy_path = os.path.join(out_dir, "brief.yaml")
    shutil.copy(args.brief, brief_copy_path)

    # Session log stub
    log_path = os.path.join(out_dir, "session_log.yaml")
    with open(log_path, 'w') as f:
        yaml.safe_dump({
            "run_id": run_id,
            "family": family,
            "evolve_targets": resolve_evolve_families(family),
            "started_at": now.isoformat(),
            "status": "initialized",
            "cycle_id": f"{family}-{run_id_slug}"
        }, f)

    # Copy registry via load_registry
    registry_snapshot_path = os.path.join(out_dir, "registry_snapshot.json")
    try:
        entries, portfolio = strategy_registry.load_registry("strategies/registry.json")
        registry_data = {
            "strategies": [{k: v for k, v in e.items() if k != 'spec'} for e in entries],
            "portfolio": portfolio
        }
        with open(registry_snapshot_path, "w") as f:
             json.dump(registry_data, f, indent=2)
    except Exception: # noqa: BLE001
        # Fallback to direct copy if registry validation fails
        if os.path.exists("strategies/registry.json"):
            shutil.copy("strategies/registry.json", registry_snapshot_path)

    # Freeze preregistration
    brief_spec_path = os.path.join(out_dir, "brief_spec.yaml")
    with open(brief_spec_path, 'w') as f:
        yaml.safe_dump(brief, f)

    dummy_spec_path = os.path.join(out_dir, "dummy_spec.yaml")
    with open(dummy_spec_path, 'w') as f:
        yaml.safe_dump({"family": family}, f)

    cycle_int = int(now.strftime('%Y%m%d'))
    cycle_id_str = f"{family}-{run_id_slug}"

    docs_dir = os.path.join(out_dir, "docs", "data")
    os.makedirs(docs_dir, exist_ok=True)

    freeze_result = None
    try:
        freeze_result = preregistration.freeze_preregistration(
            spec_path=dummy_spec_path,
            claim=brief["hypothesis"],
            cycle=cycle_int,
            docs_dir=docs_dir
        )
    except FileExistsError as e:
        if not args.force_reuse:
            print(f"Error: {e}")
            print("Use --force-reuse to bypass.")
            sys.exit(2)
        else:
            print("WARNING: Reusing existing preregistration freeze (--force-reuse).")
    except Exception as e: # noqa: BLE001
        print(f"Error freezing preregistration: {e}")
        sys.exit(2)

    # Update session log with frozen prereg
    with open(log_path, 'r') as f:
        log_data = yaml.safe_load(f)

    log_data["prereg_frozen_at"] = datetime.now(timezone.utc).isoformat()
    log_data["prereg_cycle_id"] = cycle_id_str
    with open(log_path, 'w') as f:
        yaml.safe_dump(log_data, f)

    # Remove dummy spec
    if os.path.exists(dummy_spec_path):
        os.remove(dummy_spec_path)

    # ------------------------------------------------------------------
    # Freeze block (HUNT_PROTOCOL §2 / §8.6): bind the frozen brief spec
    # bytes to a deterministic SHA-256 so a post-freeze candidate edit is
    # detectable at collect time. spec_sha256_of is reused on purpose: it is
    # the same text-mode utf-8 scheme as the eval's spec_fingerprint, so one
    # hashing convention covers freeze, eval and discard records.
    # ------------------------------------------------------------------
    spec_hash = spec_sha256_of(brief_spec_path)
    if not spec_hash:
        print(f"Error: could not hash frozen brief spec at {brief_spec_path}")
        sys.exit(2)

    freeze_path = os.path.join(out_dir, FREEZE_FILENAME)
    existing_freeze, existing_error = _load_freeze_block(freeze_path)
    if existing_freeze is not None and existing_freeze["spec_hash"] == spec_hash:
        # Idempotent re-run: keep the original frozen_at/frozen_by record.
        print(f"Freeze block unchanged at {freeze_path} (spec_hash {spec_hash[:12]}...).")
    else:
        if os.path.exists(freeze_path) and not args.force_reuse:
            bound = existing_error or f"spec_hash {existing_freeze.get('spec_hash')}"
            print(
                f"Error: freeze block at {freeze_path} already binds a different brief spec "
                f"({bound}). Post-freeze changes require a new hunt with parent_hunt linkage; "
                "use --force-reuse to override."
            )
            sys.exit(2)
        if os.path.exists(freeze_path):
            print("WARNING: Rewriting existing freeze block (--force-reuse).")

        prereg_doc = (
            freeze_result
            if isinstance(freeze_result, str) and os.path.exists(freeze_result)
            else os.path.join(docs_dir, f"cycle{cycle_int}_prereg_{family}.md")
        )
        freeze_block = {
            "protocol_version": PROTOCOL_VERSION,
            "spec_hash": spec_hash,
            "hash_scheme": HASH_SCHEME,
            "frozen_at": datetime.now(timezone.utc).isoformat(),
            "frozen_by": os.environ.get("OPENCODE_SESSION_ID") or "hunt_runner",
            "brief_path": BRIEF_COPY,
            "brief_spec_path": FROZEN_BRIEF_SPEC,
            "family": family,
            "cycle_id": cycle_id_str,
            "prereg_cycle": cycle_int,
            "prereg_ref": (
                os.path.relpath(prereg_doc, out_dir) if os.path.exists(prereg_doc) else None
            ),
            "code_version": _git_head_sha(),
        }
        with open(freeze_path, "w", encoding="utf-8") as f:
            json.dump(freeze_block, f, indent=2)
            f.write("\n")
        print(f"Freeze block written to {freeze_path} (spec_hash {spec_hash[:12]}...).")

    # Print the session brief payload
    print("=========================================")
    print("Session Brief Payload for OpenCode/Jules")
    print("=========================================")
    print("```markdown")
    print(f"**Family**: {family}")
    print(f"**Universe**: {brief['universe']}")
    print(f"**Acceptance Criteria**:\n{brief['acceptance']}")
    print(f"**Pre-registration Cycle ID**: {cycle_id_str}")
    print(f"**Output Contract Path**: {candidates_dir}/")
    print("**Edge-gate Commands**:")
    print("  python scripts/generate_strategy_data.py <ticker-universe>")
    print("  python scripts/run_full_backtest.py <spec.yaml>")
    print("  python scripts/comprehensive_backtest_report.py <spec.yaml>")
    print("```")
    print("=========================================")

def _append_hunt_trial_to_ledger(target_dir, results_dir, cand_file, spec):
    """Best-effort ledger wiring for the non-loop hunt collect path.

    Appends one TrialLedger row per validated candidate (default
    run-logs/trials.jsonl, overridable via TRIAL_LEDGER_PATH). The
    data_range is stable per (run, candidate file) so re-collecting an
    unchanged candidate dedups instead of double-counting. Never raises:
    ledger failure must not fail the collect command.
    """
    try:
        if not isinstance(spec, dict):
            print(f"WARNING: ledger skipped for {cand_file} (spec is not a YAML mapping)", file=sys.stderr)
            return None
        family = str(spec.get("family", "unknown"))
        run = os.path.basename(os.path.normpath(target_dir))
        strategy_id = str(spec.get("id") or spec.get("name") or family)
        params = spec.get("parameters")
        if params is None:
            params = spec.get("params", {})
        if not isinstance(params, dict):
            params = {}
        metrics = {}
        try:
            eval_ref = spec.get("eval_records")
            eval_candidates = []
            if isinstance(eval_ref, str) and eval_ref:
                eval_candidates.append(eval_ref)
                eval_candidates.append(os.path.join(results_dir, os.path.basename(eval_ref)))
            eval_data = {}
            for eval_path in eval_candidates:
                if os.path.exists(eval_path):
                    with open(eval_path, "r") as fh:
                        eval_data = json.load(fh)
                    break
            if isinstance(eval_data, dict):
                wf = eval_data.get("walk_forward")
                if isinstance(wf, dict):
                    for key in ("sharpe", "profit_factor", "max_dd", "max_drawdown_pct",
                                "max_drawdown", "total_trades"):
                        if key in wf:
                            metrics[key] = wf[key]
                dsr = eval_data.get("dsr")
                if isinstance(dsr, (int, float)) and "sharpe" not in metrics:
                    metrics["sharpe"] = dsr
        except Exception:  # noqa: BLE001, S110 - metrics are best-effort
            pass
        data_range = f"hunt:{family}:{run}:{cand_file}"
        ledger_path = os.environ.get("TRIAL_LEDGER_PATH", "run-logs/trials.jsonl")
        sha = TrialLedger(path=ledger_path).append_experiment(
            strategy_id=strategy_id,
            params=params,
            data_range=data_range,
            metrics=metrics,
            provider="hunt:collect",
        )
        if sha is None:
            print(f"WARNING: ledger skipped duplicate trial for {cand_file} (already logged)", file=sys.stderr)
        else:
            print(f"Ledger appended trial {sha} to {ledger_path}")
        return sha
    except Exception as exc:  # noqa: BLE001 - ledger is best-effort
        print(f"WARNING: ledger append failed for {cand_file} ({exc}); collect kept", file=sys.stderr)
        return None


def _resolve_eval_path(spec, results_dir):
    """Eval JSON path for a candidate: the spec's ref, else results/<basename>.

    The spec ref is tried first (it may point anywhere), then the same
    filename inside the run's results/ directory. Returns ``None`` when the
    spec carries no usable ref or neither location exists.
    """
    eval_ref = spec.get("eval_records") if isinstance(spec, dict) else None
    if not isinstance(eval_ref, str) or not eval_ref:
        return None
    if os.path.exists(eval_ref):
        return eval_ref
    candidate = os.path.join(results_dir, os.path.basename(eval_ref))
    if os.path.exists(candidate):
        return candidate
    return None


def _current_brief_hash(target_dir, freeze_block):
    """SHA-256 of the frozen brief spec as it exists on disk right now.

    Tries the path recorded in the freeze block first (relative to the hunt
    run directory), then ``brief_spec.yaml``, then ``brief.yaml``. Returns
    ``(sha256, path, error)``; any error means the freeze binding cannot be
    verified and collect must reject.
    """
    names = []
    recorded = freeze_block.get("brief_spec_path")
    if isinstance(recorded, str) and recorded:
        names.append(recorded)
    for default_name in (FROZEN_BRIEF_SPEC, BRIEF_COPY):
        if default_name not in names:
            names.append(default_name)
    for name in names:
        path = name if os.path.isabs(name) else os.path.join(target_dir, name)
        if os.path.exists(path):
            digest = spec_sha256_of(path)
            if digest is None:
                return None, path, f"brief spec at {path} is unreadable; cannot verify freeze.spec_hash"
            return digest, path, None
    return None, None, (
        "cannot verify freeze.spec_hash: none of the brief specs exist "
        f"({', '.join(names)}) under {target_dir}"
    )


def _candidate_integrity_errors(spec, target_dir, results_dir, freeze_block, freeze_error):
    """Fail-closed artifact checks for one candidate (HUNT_PROTOCOL §7-§8).

    Returns a list of human-readable reasons; an empty list means the
    candidate's freeze binding and eval artifacts are intact. Checks, in
    order:
      (a) the run's freeze block exists and is well formed,
      (b) the brief spec on disk still hashes to ``freeze.spec_hash``
          (a post-freeze edit is therefore detectable),
      (c) ``pre_registration_ref`` is present and its file exists,
      (d) ``eval_records`` is present and resolves to a file,
      (e) that eval JSON carries the minimum gate evidence keys
          (``GATE_EVIDENCE_KEYS``) as a metrics mapping.
    """
    errors = []

    # (a) Freeze block: without it the spec hash cannot be verified at all.
    if freeze_block is None:
        errors.append(freeze_error or "freeze block missing")
        return errors

    # (b) Spec hash binding.
    current_hash, current_path, hash_error = _current_brief_hash(target_dir, freeze_block)
    if hash_error:
        errors.append(hash_error)
    elif current_hash != freeze_block["spec_hash"]:
        errors.append(
            f"brief spec hash mismatch: freeze.spec_hash={freeze_block['spec_hash']} "
            f"!= current {current_path} sha256={current_hash} "
            "(post-freeze edit; open a new hunt with parent_hunt linkage)"
        )

    # (c) Pre-registration doc.
    prereg_ref = spec.get("pre_registration_ref")
    if prereg_ref is None:
        errors.append("Missing pre_registration_ref in spec")
    elif not isinstance(prereg_ref, (str, os.PathLike)):
        errors.append(
            f"pre_registration_ref must be a path, got {type(prereg_ref).__name__}"
        )
    elif not os.path.exists(prereg_ref):
        errors.append(f"Pre-registration doc not found at {prereg_ref}")

    # (d) Eval records file.
    eval_path = _resolve_eval_path(spec, results_dir)
    if "eval_records" not in spec:
        errors.append("Missing eval_records in spec")
    elif eval_path is None:
        errors.append(
            f"Eval records not found at {spec.get('eval_records')} or in results/"
        )

    # (e) Eval gate evidence.
    if eval_path is not None:
        try:
            metrics = load_metrics_from_eval(eval_path)
        except (OSError, ValueError, TypeError) as exc:
            errors.append(f"Eval records at {eval_path} are unreadable or not JSON ({exc})")
            metrics = None
        if metrics is not None:
            if not isinstance(metrics, dict):
                errors.append(f"Eval records at {eval_path} have no metrics mapping")
            else:
                missing_keys = [key for key in GATE_EVIDENCE_KEYS if key not in metrics]
                if missing_keys:
                    errors.append(
                        f"Eval records at {eval_path} lack gate evidence keys: "
                        f"{', '.join(missing_keys)}"
                    )
    return errors


def _reject_candidate(cand_path, cand_file, rejected_dir, reason):
    """Archive a rejected candidate with its reason file and ledger rows.

    Same contract as the original reject path (move to rejected/, write
    ``<file>.reason``, append failure + discard rows) but never raises, so one
    bad candidate can never abort the collect loop. On a name collision in
    rejected/ a numeric suffix keeps the earlier rejection intact.
    """
    dest = os.path.join(rejected_dir, cand_file)
    try:
        if os.path.exists(dest):
            stem, ext = os.path.splitext(cand_file)
            counter = 1
            while os.path.exists(os.path.join(rejected_dir, f"{stem}.{counter}{ext}")):
                counter += 1
            dest = os.path.join(rejected_dir, f"{stem}.{counter}{ext}")
        shutil.move(cand_path, dest)
    except OSError as exc:
        print(f"[REJECTED] {cand_file} - {reason} (could not archive: {exc})")
        return

    print(f"[REJECTED] {cand_file} - {reason}")

    try:
        with open(dest + ".reason", "w", encoding="utf-8") as f:
            f.write(str(reason))
    except OSError:
        pass

    try:
        append_failure(
            hunt_id=os.path.splitext(cand_file)[0],
            spec_sha256=spec_sha256_of(dest),
            status="FAILED_GATE",
            failed_gates=[{"gate": "validation", "detail": str(reason)}],
            failure_stage="collect",
            failure_reason="mechanical",
            lessons=f"Validation failed: {reason}",
            would_retry=False,
            what_changes="",
            parent_hunt=None,
        )
    except Exception:  # noqa: BLE001, S110 - failure logging is fail-open
        pass
    try:
        append_discard(
            os.path.splitext(cand_file)[0],
            spec_sha256_of(dest),
            "REJECTED",
            [str(reason)],
            "hunt:collect:reject",
        )
    except Exception:  # noqa: BLE001, S110 - discard logging is fail-open
        pass


def do_collect(args):
    target_dir = args.dir
    candidates_dir = os.path.join(target_dir, "candidates")
    results_dir = os.path.join(target_dir, "results")

    if not os.path.exists(candidates_dir):
        print(f"Error: candidates directory not found at {candidates_dir}")
        return

    rejected_dir = os.path.join(target_dir, "rejected")
    os.makedirs(rejected_dir, exist_ok=True)

    candidates = [f for f in os.listdir(candidates_dir) if f.endswith(('.yaml', '.yml'))]
    if not candidates:
        print("No candidates found.")
        return

    print(f"Collecting {len(candidates)} candidates from {candidates_dir}...")

    # Freeze block is per run, read once; any error rejects every candidate
    # (fail-closed) with the same explicit reason.
    freeze_block, freeze_error = _load_freeze_block(
        os.path.join(target_dir, FREEZE_FILENAME)
    )

    for cand_file in candidates:
        cand_path = os.path.join(candidates_dir, cand_file)
        try:
            spec = strategy_registry.load_yaml(cand_path)
            if not isinstance(spec, dict):
                raise strategy_registry.MalformedSpecError(f"Spec {cand_file} is not a YAML mapping")
            strategy_registry.validate_spec(spec, cand_path)

            # Fail-closed artifact checks: freeze binding, prereg doc, eval
            # file and the eval's minimum gate evidence. A failing candidate
            # is archived and the loop continues; it never aborts collect.
            integrity_errors = _candidate_integrity_errors(
                spec=spec,
                target_dir=target_dir,
                results_dir=results_dir,
                freeze_block=freeze_block,
                freeze_error=freeze_error,
            )
            if integrity_errors:
                _reject_candidate(
                    cand_path, cand_file, rejected_dir, "; ".join(integrity_errors)
                )
                continue

            _append_hunt_trial_to_ledger(
                target_dir=target_dir,
                results_dir=results_dir,
                cand_file=cand_file,
                spec=spec,
            )

            # Spec is valid and its artifacts are intact. Check remaining
            # registry requirements (Gate 7 is evaluated, not assumed).
            missing_items = []

            eval_path = _resolve_eval_path(spec, results_dir)
            if eval_path is not None:
                try:
                    family = spec.get('family', 'unknown')
                    publication_status = spec.get('publication_status', 'unpublished')
                    gate7_eval = evaluate_candidate(eval_path, family=family, publication_status=publication_status)
                    gate7_result = gate7_eval['results']['gates']['G7']
                    if not gate7_result['passed']:
                        missing_items.append(f"Gate 7 (Decay-Adjusted Sharpe) FAILED: {gate7_result['value']:.4f} < {gate7_result['threshold']:.4f}")
                except Exception as e:
                    print(f"   WARNING: Gate 7 evaluation failed: {e}")

            print(f"[OK] Valid Spec: {cand_file}")
            if missing_items:
                print("   Missing items for registry entry:")
                for item in missing_items:
                    print(f"   - {item}")
            else:
                print("   Ready for registry merging (human-gated step).")

        # TypeError/ValueError included on purpose: candidate-controlled paths
        # and eval JSON must reject this candidate, never abort the whole loop.
        except (
            strategy_registry.MalformedSpecError,
            yaml.YAMLError,
            OSError,
            TypeError,
            ValueError,
        ) as e:
            _reject_candidate(
                cand_path, cand_file, rejected_dir, f"{type(e).__name__}: {e}"
            )

def do_status(args):
    hunts_dir = "hunts"
    if not os.path.exists(hunts_dir):
        print("No hunts directory found.")
        return

    print(f"{'FAMILY':<20} | {'RUN ID':<30} | {'PREREG CYCLE':<35} | {'CANDS':<6} | {'VALID':<6} | {'REJECTED':<8}")
    print("-" * 115)

    for family in os.listdir(hunts_dir):
        family_dir = os.path.join(hunts_dir, family)
        if not os.path.isdir(family_dir) or family.startswith('_'):
            continue

        for run_dir_name in os.listdir(family_dir):
            run_dir = os.path.join(family_dir, run_dir_name)
            if not os.path.isdir(run_dir):
                continue

            log_path = os.path.join(run_dir, "session_log.yaml")

            run_id = run_dir_name
            prereg_cycle = "N/A"
            prereg_time = ""

            if os.path.exists(log_path):
                try:
                    with open(log_path, 'r') as f:
                        log_data = yaml.safe_load(f)
                    run_id = log_data.get("run_id", run_id)
                    prereg_cycle = log_data.get("prereg_cycle_id", prereg_cycle)
                    if "prereg_frozen_at" in log_data:
                        # Extract just the date/time part for compact display
                        pt = log_data["prereg_frozen_at"]
                        if 'T' in pt:
                            pt = pt.split('T')[0] + ' ' + pt.split('T')[1][:5]
                        prereg_time = f" ({pt})"
                except Exception: # noqa: BLE001, S110 - acceptable to ignore missing or malformed log when checking status
                    pass

            cycle_display = f"{prereg_cycle}{prereg_time}"

            # Count candidates
            cands_dir = os.path.join(run_dir, "candidates")
            cands_count = 0
            if os.path.exists(cands_dir):
                cands_count = len([f for f in os.listdir(cands_dir) if f.endswith(('.yaml', '.yml'))])

            rej_dir = os.path.join(run_dir, "rejected")
            rej_count = 0
            if os.path.exists(rej_dir):
                rej_count = len([f for f in os.listdir(rej_dir) if f.endswith(('.yaml', '.yml'))])

            # If we don't know validity, we assume anything in cands is unprocessed or valid
            # In a real workflow, valid might be those that pass validate_spec
            # Here we just show counts based on what's left in candidates/ vs rejected/
            valid_count = cands_count

            print(f"{family:<20} | {run_id:<30} | {cycle_display:<35} | {cands_count + rej_count:<6} | {valid_count:<6} | {rej_count:<8}")

def main():
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--brief", required=True)
    run_parser.add_argument("--out", required=False)
    run_parser.add_argument("--force-reuse", action="store_true")

    collect_parser = subparsers.add_parser("collect")
    collect_parser.add_argument("--dir", required=True)
    collect_parser.add_argument("--registry", required=True)

    subparsers.add_parser("status")

    args = parser.parse_args()
    if args.command == "run":
        do_run(args)
    elif args.command == "collect":
        do_collect(args)
    elif args.command == "status":
        do_status(args)

if __name__ == "__main__":
    main()
