"""Out-of-corpus cross-check on two verified answers with three extra seeds."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "starter"))
from cases import EXTRA_SEEDS, extra_cases
from oracle import judge


def load(label):
    spec = importlib.util.spec_from_file_location(label, ROOT / label / "analysis.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.analyze


implementations = {name: load(name) for name in ("solution", "trial")}
for seed in EXTRA_SEEDS:
    count = 0
    for case in extra_cases(seed):
        expected = judge(case)
        for source, analyze in implementations.items():
            if analyze(case.kind, case.rows) != expected:
                raise AssertionError((source, seed, case.name))
        count += 1
    print(f"seed={seed} solution={count}/{count} trial={count}/{count}")
