import pytest

from scripts.build_investigation_demo import load_runs, render


def test_frozen_comparisons():
    pairs = load_runs()
    assert len(pairs) == 24
    for variant, expected, p50 in (("no_reviewer", 23, 20425), ("single_agent", 4, 26529)):
        runs = [pair[variant] for pair in pairs.values()]
        assert sorted(run["latency_ms"] for run in runs)[11] == p50
        assert sum(
            run["deterministic_score"]["deterministic_checks_passed"] for run in runs
        ) == expected
    assert not pairs["PP-H-002-r3"]["no_reviewer"]["deterministic_score"]["hitl_correct"]
    html = render(pairs)
    assert "/*FROZEN_RUNS*/" not in html
    assert "ms[Math.ceil(ms.length/2)-1]" in html
    assert "</script><script>" not in render({"label": "</script><script>"})


def test_missing_suite(tmp_path):
    with pytest.raises(ValueError, match="Incomplete"):
        load_runs(tmp_path)
