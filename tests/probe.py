"""One process for each input group. Only serialized inputs come from stdin."""
import json
import sys
from dataclasses import asdict

from analysis import analyze
from syntax import Arm, Finding, Kind, Node, Report


def kind(data):
    return Kind(data["name"], tuple((tag, tuple(kind(t) for t in fields))
                                   for tag, fields in data["variants"]))


def node(data):
    if data is None:
        return None
    return Node(data["tag"], tuple(node(p) for p in data["args"]))


def concrete(value, ty):
    if type(value) is not Node or type(value.args) is not tuple:
        return False
    for tag, fields in ty.variants:
        if value.tag == tag:
            return len(value.args) == len(fields) and all(
                concrete(v, t) for v, t in zip(value.args, fields))
    return False


def check(report, ty):
    if type(report) is not Report or type(report.findings) is not tuple:
        raise TypeError("expected Report with tuple of findings")
    for item in report.findings:
        if (type(item) is not Finding or type(item.line) is not int
                or type(item.status) is not str or type(item.covered_by) is not tuple
                or any(type(line) is not int for line in item.covered_by)):
            raise TypeError("malformed finding")
    if report.missing is not None and not concrete(report.missing, ty):
        raise TypeError("witness must be a concrete inhabitant")


for raw in sys.stdin:
    data = json.loads(raw)
    try:
        ty = kind(data["kind"])
        rows = tuple(Arm(r["line"], node(r["pattern"]), r["guard"]) for r in data["rows"])
        before = repr((ty, rows))
        first = analyze(ty, rows)
        check(first, ty)
        second = analyze(ty, rows)
        check(second, ty)
        if first != second or repr((ty, rows)) != before:
            raise ValueError("unstable result or changed input")
        value = asdict(first)
    except Exception as error:
        value = {"error": type(error).__name__, "detail": str(error)[:100]}
    print(json.dumps([data["name"], value], separators=(",", ":")))
