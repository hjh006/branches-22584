"""Pattern diagnostics by specialization of a constructor coverage matrix.

Each query subtracts previously accepted unconditional patterns from its goal.
Keep suspended column searches on an explicit stack. A shallow tree can have
many more constructor positions than the interpreter's call-stack budget.
There can be exponentially many distinct submatrices in the worst case.
Time and memo space depend on reached states and their row/column sizes.
"""
from syntax import Arm, Finding, Kind, Node, Report, accepts


def _meet(left, right):
    """Return (compatible, intersection). None itself is a valid pattern."""
    if left is None:
        return True, right
    if right is None:
        return True, left
    if left.tag != right.tag:
        return False, None
    fields = []
    for a, b in zip(left.args, right.args, strict=True):
        compatible, field = _meet(a, b)
        if not compatible:
            return False, None
        fields.append(field)
    return True, Node(left.tag, tuple(fields))


def _specialize(row, tag, arity):
    head = row[0]
    if head is None:
        return (None,) * arity + row[1:]
    if head.tag != tag:
        return None
    return head.args + row[1:]


def _index_types(root):
    """Use compact per-call keys to avoid re-hashing large pending types."""
    index = {}
    table = []

    def encode(ty):
        key = index.get(ty)
        if key is None:
            options = tuple((tag, tuple(encode(t) for t in fields))
                            for tag, fields in ty.variants)
            key = index[ty] = len(table)
            table.append(options)
        return key

    return encode(root), table


def analyze(kind: Kind, arms: tuple[Arm, ...]) -> Report:
    """Each witness query subtracts the union of earlier unconditional rows."""
    kind_key, variants = _index_types(kind)
    memo = {}

    def first(columns, wanted, matrix):
        # The number of pending constructor steps can exceed the AST depth.
        # Suspend a parent until the child submatrix has been memoized.
        root = columns, wanted, matrix
        if root in memo:
            return memo[root]
        stack = [(root, visit(*root))]
        while stack:
            key, choices = stack[-1]
            try:
                child = next(choices)
            except StopIteration as done:
                memo[key] = done.value
                stack.pop()
            else:
                stack.append((child, visit(*child)))
        return memo[root]

    def visit(columns, wanted, matrix):
        # None = impossible; () = the one successful empty assignment.
        if not columns:
            return None if matrix else ()
        if (None,) * len(columns) in matrix:
            return None
        # Declaration order, fields before remaining columns: lexical minimum.
        for tag, fields in variants[columns[0]]:
            n = len(fields)
            goal = _specialize(wanted, tag, n)
            if goal is None:
                continue
            narrowed = tuple(s for row in matrix
                             if (s := _specialize(row, tag, n)) is not None)
            child = fields + columns[1:], goal, narrowed
            if child not in memo:
                yield child
            result = memo[child]
            if result is not None:
                return (Node(tag, result[:n]),) + result[n:]
        return None

    def owners(pattern):
        # Only rows whose *first-consumed* part meets the query can own it.
        source = []
        for i, row in enumerate(matrix):
            ok, common = _meet(pattern, row[0])
            if ok and first((kind_key,), (common,), matrix[:i]) is not None:
                source.append(lines[i])
        return tuple(source)

    matrix = ()
    lines = []
    findings = []
    for arm in arms:
        if arm.guard == "never":
            finding = Finding(arm.line, "false-guard")
        elif first((kind_key,), (arm.pattern,), matrix) is None:
            finding = Finding(arm.line, "shadowed", owners(arm.pattern))
        else:
            finding = Finding(arm.line, "reachable")
            # A shadowed row would not change the union or any first owner.
            if arm.guard == "always":
                matrix += ((arm.pattern,),)
                lines.append(arm.line)
        findings.append(finding)

    uncovered = first((kind_key,), (None,), matrix)
    missing = uncovered[0] if uncovered is not None else None
    if missing is not None and any(
        a.guard == "always" and accepts(a.pattern, missing) for a in arms
    ):
        raise AssertionError("covered witness")
    memo.clear()
    return Report(missing, tuple(findings))
