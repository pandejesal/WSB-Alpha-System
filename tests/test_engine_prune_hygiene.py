"""R5 engine-hygiene: prune and registry never diverge again.

Fixture-only contract (the live strategies/registry.json is engine-owned and
is NEVER touched here — every test builds its own tmp_path tree):

1. prune-then-validate leaves zero dangling pointers;
2. registry round-trip through the evolve_continuous writer keeps every
   spec_file resolvable;
3. load_registry skip-warning fires for a hand-planted stale row (merge-fix
   integration);
4. generations bookkeeping invariant (alive + retired + purged_stub == len)
   survives the hygiene pass.
"""
import json
import logging

import yaml

from scripts.evolve_generations import purge_dangling_pointers
import evolve_continuous as ec
from src.ops.strategy_registry import load_registry


def _spec(sid, family="momentum"):
    return {
        "id": sid,
        "name": sid,
        "family": family,
        "universe": "SPY",
        "parameters": {"lookback": 10},
        "signal": {"entry": "buy"},
    }


def _write_spec(path, spec):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(spec, f)


def _fixture_tree(tmp_path):
    """Fixture tree mirroring the live disease: one good evolved YAML, one
    evolved row whose Aug-29-style YAML is gone, one good curated spec, one
    missing curated spec (must stay loud)."""
    root = tmp_path
    good_id = "fam_evol_20260909-150948"
    good_yaml = root / "hunts" / "evolve" / "fam" / f"{good_id}.yaml"
    _write_spec(good_yaml, _spec(good_id))
    curated = root / "strategies" / "curated.yaml"
    _write_spec(curated, _spec("curated"))
    entries = [
        {"id": good_id, "family": "momentum", "status": "paper",
         "method": "evolve_real", "evolved_from": "fam",
         "spec_file": f"hunts/evolve/fam/{good_id}.yaml",
         "metrics": {"oos_sharpe": 1.0}},
        {"id": "fam_evol_20260829-151807", "family": "momentum", "status": "paper",
         "evolved_from": "fam",
         "spec_file": "hunts/evolve/fam/fam_evol_20260829-151807.yaml",
         "metrics": {"oos_sharpe": 0.9}},
        {"id": "curated", "family": "momentum", "status": "ported",
         "spec_file": "strategies/curated.yaml"},
        {"id": "curated_gone", "family": "momentum", "status": "ported",
         "spec_file": "strategies/curated_gone.yaml"},
    ]
    return root, entries


def _dangling(entries, root):
    out = []
    for s in entries:
        ptr = (s.get("spec_file") or "").replace("\\", "/")
        if ptr and not (root / ptr).is_file():
            out.append(s["id"])
    return out


def test_prune_then_validate_leaves_zero_dangling_evolved_pointers(tmp_path):
    root, entries = _fixture_tree(tmp_path)
    kept, purged = purge_dangling_pointers(
        entries, root=root, quarantine_dir=tmp_path / "q",
        log_fn=lambda m: None)
    # The Aug-29-style evolved row is quarantined (record kept, not dropped).
    assert [s["id"] for s in purged] == ["fam_evol_20260829-151807"]
    assert list((tmp_path / "q").glob("registry_dangling_quarantine_*.json"))
    # Missing curated row stays in place (still loud downstream).
    assert "curated_gone" in [s["id"] for s in kept]
    # Zero dangling pointers among kept EVOLVED rows (curated_gone excluded:
    # curated misses stay loud by design, asserted above).
    evolved_dangling = [s["id"] for s in kept
                        if s["id"] != "curated_gone"
                        and not (root / s["spec_file"].replace("\\", "/")).is_file()]
    assert evolved_dangling == []
    # Healthy rows byte-identical (only dangling rows are touched).
    good = next(s for s in kept if s["id"] == "fam_evol_20260909-150948")
    assert good["spec_file"] == "hunts/evolve/fam/fam_evol_20260909-150948.yaml"


def test_writer_roundtrip_keeps_every_spec_file_resolvable(tmp_path):
    root = tmp_path
    reg_path = root / "strategies" / "registry.json"
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    reg_path.write_text(json.dumps({"strategies": []}), encoding="utf-8")
    sid = "fam_evol_20260909-160000"
    ypath = root / "hunts" / "evolve" / "fam" / f"{sid}.yaml"
    _write_spec(ypath, _spec(sid))
    entry = {"id": sid, "family": "momentum", "status": "paper",
             "evolved_from": "fam",
             "spec_file": ec.normalize_spec_pointer(ypath, root=root),
             "metrics": {"tracks_cleared": 0}}
    assert ec.append_promotion(reg_path, entry, root=root) is True
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    assert len(reg["strategies"]) == 1
    ptr = reg["strategies"][0]["spec_file"].replace("\\", "/")
    assert (root / ptr).is_file()
    assert "\\" not in reg["strategies"][0]["spec_file"]  # posix canonical
    # Fail-closed: a promotion whose YAML is already gone appends nothing.
    ghost = dict(entry, id="ghost", spec_file="hunts/evolve/fam/ghost.yaml")
    assert ec.append_promotion(reg_path, ghost, root=root) is False
    reg2 = json.loads(reg_path.read_text(encoding="utf-8"))
    assert len(reg2["strategies"]) == 1


def test_load_registry_skip_warning_for_hand_planted_stale_row(tmp_path, caplog):
    root = tmp_path
    reg_dir = root / "strategies"
    reg_dir.mkdir(parents=True, exist_ok=True)
    _write_spec(reg_dir / "good.yaml", _spec("good"))
    reg = {"strategies": [
        {"id": "good", "family": "momentum", "status": "paper",
         "spec_file": str(reg_dir / "good.yaml")},
        {"id": "stale_evol_20260829", "family": "momentum", "status": "paper",
         "evolved_from": "fam",
         "spec_file": "hunts/evolve/fam/stale_evol_20260829.yaml"},
    ]}
    reg_path = reg_dir / "registry.json"
    reg_path.write_text(json.dumps(reg), encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="src.ops.strategy_registry"):
        entries, _ = load_registry(str(reg_path))
    assert [e["id"] for e in entries] == ["good"]
    assert any("Skipping registry entry stale_evol_20260829" in r.message
               for r in caplog.records)


def test_generations_bookkeeping_invariant_survives_hygiene(tmp_path):
    root, entries = _fixture_tree(tmp_path)
    # Drop the loud-curated row for the invariant check (it stays in the real
    # pipeline by design; the invariant governs the prune-rewritten set).
    entries = [s for s in entries if s["id"] != "curated_gone"]
    kept, purged = purge_dangling_pointers(
        entries, root=root, quarantine_dir=tmp_path / "q",
        log_fn=lambda m: None)
    alive = [s for s in kept if s.get("status") != "retired"]
    dead = [s for s in kept if s.get("status") == "retired"]
    purged_stub = 0 + len(purged)  # mirrors main(): len(stub) + len(dangling_purged)
    # Same math as tests/test_strategy_specs.py:44.
    assert len(alive) + len(dead) + purged_stub == len(entries)
    assert _dangling([s for s in kept], root) == []
