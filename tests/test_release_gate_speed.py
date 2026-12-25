"""A release that made a step slower must not pass the gate unnoticed."""
import importlib.util
import sys
from pathlib import Path


def _gate():
    path = Path(__file__).parents[1] / "scripts/validation/release_gate.py"
    spec = importlib.util.spec_from_file_location("release_gate", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["release_gate"] = module
    spec.loader.exec_module(module)
    return module


def test_only_a_really_slower_step_is_reported():
    gate = _gate()
    before = {"variants": 1000, "seconds": {"annotate": 100, "population": 100, "acmg": 5}}
    now = {"variants": 2000, "seconds": {"annotate": 220, "population": 700, "acmg": 20, "new-step": 90}}
    assert gate.slower_steps(now, before) == {"population": {"seconds": 700, "before": 100, "times_slower": 3.5}}
    assert gate.slower_steps(now, None) == {}
