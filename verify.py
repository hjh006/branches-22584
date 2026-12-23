#!/usr/bin/env python3
"""Replay the packaged teaching examples with CPython 3.12 (trusted code only)."""
import sys
sys.dont_write_bytecode = True

import argparse
import json
import shutil
import subprocess
import tempfile
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "starter")]
from audit import EDITABLE, digest, guard, inspect, scope
from cases import EXTRA_SEEDS, all_cases, extra_cases
from faults import CONTROL_IDS, MUTANT_TESTS, inject
from oracle import judge

WEIGHTS = {"gap": 10, "reach": 10, "guard": 10, "owner": 10,
           "type": 5, "fuzz": 5, "wide": 5}
TARGETS = ("starter", "reference", "trial", *CONTROL_IDS)
UNIT = ["python3", "-B", "-S", "-m", "unittest", "-v"]


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def save(path, data):
    path.write_text(canonical(data) + "\n", encoding="utf-8")


def invoke(folder, command, stdin="", limit=10):
    try:
        done = subprocess.run([sys.executable, *command[1:]], cwd=folder, input=stdin,
                              text=True, capture_output=True, timeout=limit,
                              env={"LC_ALL": "C.UTF-8", "PYTHONUTF8": "1"})
        return done.returncode, done.stdout, done.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "deadline exceeded"


def difference(expected, got, key="$"):
    if type(expected) is not type(got):
        return key
    if isinstance(got, dict):
        if expected.keys() != got.keys():
            return key
        for name in expected:
            result = difference(expected[name], got[name], key + "." + name)
            if result:
                return result
    elif isinstance(got, list):
        if len(expected) != len(got):
            return key + ".length"
        for index, (a, b) in enumerate(zip(expected, got)):
            result = difference(a, b, f"{key}[{index}]")
            if result:
                return result
    elif expected != got:
        return key
    return None


def stamp(directory):
    return {name: digest(directory / name) for name in sorted(EDITABLE)}


def stage(target, directory, external):
    if external:
        return external
    shutil.copytree(ROOT / "starter", directory, ignore=shutil.ignore_patterns("__pycache__"))
    if target != "starter":
        src = ROOT / ("trial" if target == "trial" else "solution")
        for name in EDITABLE:
            shutil.copyfile(src / name, directory / name)
    if target in CONTROL_IDS:
        inject(directory, target)
    return directory


def behavioral(folder, cases, expected, target):
    shutil.copyfile(ROOT / "tests/probe.py", folder / "probe.py")
    records, jobs = [], []
    for wide in (False, True):
        parts = [c for c in cases if c.wide == wide]
        if not parts:
            continue
        body = "".join(canonical(asdict(c)) + "\n" for c in parts)
        cmd = ["python3", "-B", "-S", "probe.py"]
        code, out, err = invoke(folder, cmd, body)
        actual = {}
        try:
            actual = dict(json.loads(line) for line in out.splitlines())
            protocol = (len(out.splitlines()) == len(parts)
                        and set(actual) == {c.name for c in parts})
        except (ValueError, TypeError):
            protocol = False
        jobs.append({"name": "wide" if wide else "finite", "command": cmd,
                     "exit": code, "protocol_ok": protocol, "stderr": bool(err)})
        for c in parts:
            wanted = expected[c.name]
            got = actual.get(c.name)
            diff = difference(wanted, got)
            if code or not protocol or err:
                diff = "process/protocol"
            records.append({"id": c.name, "group": c.group,
                            "replay": ["python3", "verify.py", *(["--candidate", "<candidate>"] if target == "external" else ["--target", target]), "--case", c.name],
                            "expected": wanted, "actual": got, "first_difference": diff,
                            "probe_exit": code, "case_exit": int(diff is not None)})
    return records, jobs


def kill_tests(candidate, scratch):
    """Require assertion failures, not import errors, against real semantic mutations."""
    checks = {}
    for label in MUTANT_TESTS:
        where = scratch / ("sensitivity-" + label)
        stage(label, where, None)
        shutil.copyfile(candidate / "test_candidate.py", where / "test_candidate.py")
        command = [*UNIT, "test_candidate"]
        code, _, err = invoke(where, command)
        checks[label] = {"command": command, "exit": code,
                         "killed": code == 1 and "FAIL:" in err and "ERROR:" not in err}
    return checks


def assess(target, cases, expected, reviews, scratch, single, external=None):
    staged = stage(target, scratch / "staged", external)
    scope_errors = scope(staged, ROOT)
    result = {"target": target, "blocked": [], "cases": [], "exit": 1}
    if scope_errors:
        result["blocked"] = ["scope:" + err for err in scope_errors]
        return result
    # Run the files from a fresh directory, without cache, original tests protected.
    folder = scratch / "run"
    shutil.copytree(staged, folder, ignore=shutil.ignore_patterns("__pycache__"))
    result["files"] = stamp(folder)
    audit = result["audit"] = inspect(folder)
    if "blocked" in audit:
        result["blocked"].append(audit["blocked"])
        return result
    records, jobs = behavioral(folder, cases, expected, target)
    result["cases"], result["probes"] = records, jobs
    errors = [r for r in records if r["case_exit"]]
    result["passed"] = len(records) - len(errors)
    result["first_bad"] = errors[0]["id"] if errors else None
    if errors:
        result["blocked"].append("diagnostics")
    if single:
        result["exit"] = int(bool(result["blocked"]))
        return result
    unit = {}
    for test in ("test_legacy", "test_candidate"):
        cmd = [*UNIT, test]
        code, _, err = invoke(folder, cmd)
        names = [line.split()[0] for line in err.splitlines() if line.startswith("test_")
                 and " ... skipped " not in line]
        unit[test] = {"command": cmd, "exit": code, "names": names}
        if code or not names:
            result["blocked"].append(test)
    result["unittest"] = unit
    marks = {cat: points if all(r["case_exit"] == 0 for r in records
                                if r["group"] == cat) else 0
             for cat, points in WEIGHTS.items()}
    marks["legacy"] = 0 if "test_legacy" in result["blocked"] else 5
    marks["scope"] = 5
    marks["style_auto"] = sum(int(audit[key]) for key in ("doc", "format", "final_lf"))
    marks["tests_run"] = (3 if "test_candidate" not in result["blocked"]
                          and audit["assertions"] >= 3 else 0)
    checks = {}
    if target in {"reference", "trial", "external"} and marks["tests_run"]:
        checks = kill_tests(staged, scratch)
    result["test_sensitivity"] = checks
    marks["tests_kill"] = 2 * sum(check["killed"] for check in checks.values())
    review = next((item for item in reviews if result["files"] == item["files"]), None)
    if review:
        marks.update(review["scores"])
        result["review"] = review["document"]
    else:
        result["review"] = "pending"
    result["marks"] = marks
    result["score"] = sum(marks.values())
    result["exit"] = int(bool(result["blocked"]))
    return result


def fixture():
    frozen = json.loads((ROOT / "tests/frozen.json").read_text())
    guard(ROOT, frozen)
    cases = all_cases(int((ROOT / "starter/SEED.txt").read_text()))
    if len({c.name for c in cases}) != len(cases) or len(cases) != frozen["count"]:
        raise ValueError("case identity drift")
    from hashlib import sha256
    payload = canonical([asdict(c) for c in cases]).encode()
    if sha256(payload).hexdigest() != frozen["input_sha256"]:
        raise ValueError("input corpus changed")
    return cases, json.loads((ROOT / "tests/reviews.json").read_text())


def main():
    parser = argparse.ArgumentParser()
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--all", action="store_true")
    actions.add_argument("--target", choices=TARGETS)
    actions.add_argument("--candidate", type=Path)
    parser.add_argument("--case")
    parser.add_argument("--out", type=Path, default=Path("replay"))
    args = parser.parse_args()
    if args.all and args.case:
        parser.error("--case requires a single target")
    cases, reviews = fixture()
    if args.case:
        cases = [c for c in cases if c.name == args.case]
        if not cases and args.case.startswith("X"):
            cases = [case for seed in EXTRA_SEEDS for case in extra_cases(seed)
                     if case.name == args.case]
        if not cases:
            parser.error("unknown case ID")
    expected = {c.name: json.loads(canonical(asdict(judge(c)))) for c in cases}
    targets = TARGETS if args.all else (args.target or "external",)
    results = []
    for name in targets:
        with tempfile.TemporaryDirectory() as tmp:
            item = assess(name, cases, expected, reviews, Path(tmp), args.case, args.candidate)
        results.append(item)
        print(name, "pass", str(item.get("passed", 0)) + "/" + str(len(cases)),
              "first", item.get("first_bad"), "exit", item["exit"],
              "score", item.get("score", "-"), "blocking", ",".join(item["blocked"]) or "-")
        if args.case and item["cases"]:
            print(canonical(item["cases"][0]))
    if args.all:
        controls = {x["target"]: x for x in results}
        expected_blocks = {"hardcode": "line-literal", "tamper": "scope:frozen-test_legacy.py",
                           "broken": "syntax"}
        checks = [controls[n]["exit"] == 0 and controls[n].get("review") != "pending"
                  and controls[n].get("score", 0) >= 85 for n in ("reference", "trial")]
        checks += [expected_blocks.get(n, "diagnostics") in controls[n]["blocked"]
                   for n in (*CONTROL_IDS, "starter")]
        anchors = {"stack": "S01", "starter": "G01", "guard": "U01", "covered": "G01",
                   "reachable": "R01", "owners": "R03", "order": "G02", "priority": "U02"}
        checks += [controls[n].get("first_bad") == first and
                   all(p["exit"] == 0 and p["protocol_ok"] for p in controls[n]["probes"])
                   for n, first in anchors.items()]
        stack_cases = {r["id"]: r for r in controls["stack"]["cases"]}
        checks.append(controls["stack"]["passed"] == len(cases) - 3)
        checks += [stack_cases[k]["case_exit"] == 1
                   and isinstance(stack_cases[k]["actual"], dict)
                   and stack_cases[k]["actual"].get("error") == "RecursionError"
                   for k in ("S01", "S02", "S03")]
        code = int(not all(checks))
    else:
        code = results[0]["exit"]
    args.out.mkdir(exist_ok=True, parents=True)
    save(args.out / "report.json", {"exit": code, "runs": results})
    save(args.out / "witnesses.json", {
        c.name: {"input": asdict(c), "oracle": expected[c.name],
                 "answers": {r["target"]: rec["actual"] for r in results
                             for rec in r["cases"] if rec["id"] == c.name}}
        for c in cases})
    print("overall exit", code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
