"""Unit tests for shared strict-field helpers (pure, stdlib-only)."""

from __future__ import annotations

import inspect

from src.ops.strict_fields import (
    check_cost_haircut,
    check_cpcv_signal,
    check_perm_method,
    check_perm_n,
    check_tstat,
    enrich_metrics,
    strict_missing_fields,
)


class TestTstat:
    def test_missing_fails(self) -> None:
        assert check_tstat(None) is False

    def test_hurdle(self) -> None:
        assert check_tstat(3.5) is True
        assert check_tstat(2.9) is False

    def test_garbage_fails(self) -> None:
        assert check_tstat("abc") is False
        assert check_tstat(float("nan")) is False


class TestPermN:
    def test_missing_fails(self) -> None:
        ok, n = check_perm_n(None)
        assert ok is False and n == 0

    def test_threshold(self) -> None:
        assert check_perm_n(200)[0] is True
        assert check_perm_n(199)[0] is False


class TestPermMethod:
    def test_iid_banned(self) -> None:
        ok, _ = check_perm_method("iid_shuffle K=200")
        assert ok is False

    def test_block_passes(self) -> None:
        ok, known = check_perm_method("circular_shift_entry_signals")
        assert ok is True and known is True

    def test_unknown_passes_flagged(self) -> None:
        ok, known = check_perm_method("")
        assert ok is True and known is None


class TestCost:
    def test_missing_fails(self) -> None:
        ok, _ = check_cost_haircut(None)
        assert ok is False

    def test_range(self) -> None:
        assert check_cost_haircut(0.9)[0] is True
        assert check_cost_haircut(1.0)[0] is True
        assert check_cost_haircut(0.0)[0] is False
        assert check_cost_haircut(1.5)[0] is False


class TestCpcv:
    def test_proxy_fails(self) -> None:
        d = {"cpcv_proxy_paths": [1, 1, 1, 1, 1, 1], "cpcv_disclosure": "returns-level proxy, no embargo/purge"}
        ok, _ = check_cpcv_signal(d)
        assert ok is False

    def test_signal_passes(self) -> None:
        d = {"cpcv_signal_level": True, "cpcv_purge": 21, "cpcv_embargo": 21}
        ok, _ = check_cpcv_signal(d)
        assert ok is True


class TestEnrich:
    def test_copy_not_mutate_and_marks_missing(self) -> None:
        m = {"sharpe": 1.2}
        out = enrich_metrics(m, perm_n=200, perm_method="circular_shift")
        assert "perm_n" not in m  # input untouched
        assert out["perm_n"] == 200
        assert "oos_tstat (HAC)" in out["strict_missing"]
        assert "cost_haircut (net/gross)" in out["strict_missing"]

    def test_no_invention(self) -> None:
        out = enrich_metrics({}, perm_n=200, perm_method="block_bootstrap")
        assert "oos_tstat" not in out
        assert "cost_haircut" not in out


class TestNoExecutionSurface:
    def test_stdlib_only(self) -> None:
        import src.ops.strict_fields as mod

        src = inspect.getsource(mod)
        roots: set[str] = set()
        for line in src.splitlines():
            s = line.strip()
            if s.startswith("import ") or s.startswith("from "):
                roots.add(s.split()[1].split(".")[0])
        assert roots <= {"math", "typing", "__future__", "dataclasses"}, roots
