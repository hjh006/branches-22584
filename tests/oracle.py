"""Value-by-value first consumption. No compiler or solution calls."""
from itertools import product

from syntax import Finding, Node, Report


def inhabitants(kind):
    for tag, children in kind.variants:
        for args in product(*(inhabitants(child) for child in children)):
            yield Node(tag, args)


def domain(case):
    if not case.wide:
        yield from inhabitants(case.kind)
        return
    # A flat boolean product only. Discard coordinates ignored by EVERY row.
    # The false representative minimizes each such equivalence class.
    (tag, fields), = case.kind.variants
    grid = []
    for index, child in enumerate(fields):
        bits = tuple(inhabitants(child))
        observed = any(a.pattern is not None and a.pattern.args[index] is not None
                       for a in case.rows)
        grid.append(bits if observed else bits[:1])
    for assignment in product(*grid):
        yield Node(tag, assignment)


def matches(pattern, value):
    todo = [(pattern, value)]
    while todo:
        p, v = todo.pop()
        if p is not None:
            if p.tag != v.tag or len(p.args) != len(v.args):
                return False
            todo.extend(zip(p.args, v.args))
    return True


def judge(case):
    values = tuple(domain(case))
    owner = {}
    findings = []
    for row in case.rows:
        subset = [v for v in values if matches(row.pattern, v)]
        if row.guard == "never":
            findings.append(Finding(row.line, "false-guard"))
        elif all(v in owner for v in subset):
            used = {owner[v] for v in subset}
            responsible = tuple(a.line for a in case.rows if a.line in used)
            findings.append(Finding(row.line, "shadowed", responsible))
        else:
            findings.append(Finding(row.line, "reachable"))
            if row.guard == "always":
                for v in subset:
                    owner.setdefault(v, row.line)
    return Report(next((v for v in values if v not in owner), None), tuple(findings))
