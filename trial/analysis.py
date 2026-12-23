"""Diagnose ordered, typed pattern matches by symbolic constructor constraints.

A slot is a constructor choice at a tree path. Paths include the enclosing
variant, so two unrelated payloads never share a slot. A pattern is a cube
(conjunction of equalities) including every nontrivial ancestor choice.
Assigning slots in inactive alternatives is harmless: those cubes already
disagree on an ancestor. Wildcards introduce no slots or descendants.

For A arms, there are O(A**2) nonemptiness queries, plus constructor choices
along the single returned witness. Each solver node scans at most the total
pattern size; the worst case is exponential in constrained slots (general
Boolean SAT is expressible), with bounded memoization and a depth-first
search stack. Neither large wildcard products nor all values are expanded.
"""
from collections import Counter
from functools import lru_cache

from syntax import Arm, Finding, Kind, Node, Report, accepts


Path = tuple[tuple[int, int], ...]
Choices = dict[Path, int]
Cube = frozenset[tuple[Path, int]]
Exclusions = tuple[Cube, ...]


def _compile(kind: Kind, pattern: Node | None, sizes: Choices) -> Choices:
    """Encode equalities using declaration indices, never textual tag order."""
    fixed = {}

    def visit(ty: Kind, node: Node | None, path: Path) -> None:
        if node is None:
            return
        for rank, (tag, fields) in enumerate(ty.variants):
            if tag == node.tag:
                if len(ty.variants) > 1:
                    fixed[path] = rank
                    sizes[path] = len(ty.variants)
                for i, (field, child) in enumerate(zip(fields, node.args)):
                    visit(field, child, path + ((rank, i),))
                return
        raise ValueError("pattern constructor not found in type")

    visit(kind, pattern, ())
    return fixed


def _restrict(blocked: Exclusions, fixed: Choices) -> Exclusions | None:
    """Specialize forbidden cubes. None means an entire cube now matches."""
    remaining = []
    for cube in blocked:
        if any(p in fixed and fixed[p] != v for p, v in cube):
            continue
        rest = frozenset((p, v) for p, v in cube if p not in fixed)
        if not rest:
            return None
        remaining.append(rest)
    return tuple(remaining)


def _solver(sizes: Choices):
    """Each invocation owns a bounded cache scoped to just this type."""
    @lru_cache(maxsize=4096)
    def possible(blocked: Exclusions | None) -> bool:
        if blocked is None:
            return False
        if not blocked:
            return True
        # Resolve short exclusions first. Among their slots prefer one
        # affecting many other cubes. Numeric paths make ties deterministic.
        shortest = min(blocked, key=len)
        if not shortest:  # An unrestricted wildcard forbids the whole domain.
            return False
        counts = Counter(path for cube in blocked for path, _ in cube)
        slot = min((p for p, _ in shortest), key=lambda p: (-counts[p], p))
        used = {v for cube in blocked for p, v in cube if p == slot}
        if len(used) < sizes[slot]:
            # A fresh choice breaks every cube mentioning this slot. Any
            # other choice only adds constraints, so this branch dominates.
            fresh = next(i for i in range(sizes[slot]) if i not in used)
            return possible(_restrict(blocked, {slot: fresh}))
        return any(possible(_restrict(blocked, {slot: i}))
                   for i in range(sizes[slot]))

    return possible


def _witness(kind: Kind, blocked: Exclusions, possible) -> Node | None:
    """Keep the least extendible prefix in preorder, left fields first."""
    if not possible(blocked):
        return None

    def build(ty: Kind, path: Path) -> Node:
        nonlocal blocked
        for rank, (tag, fields) in enumerate(ty.variants):
            rest = _restrict(blocked, {path: rank})
            if rest is not None and possible(rest):
                blocked = rest
                args = tuple(build(field, path + ((rank, i),))
                             for i, field in enumerate(fields))
                return Node(tag, args)
        raise AssertionError("a feasible prefix must extend")

    return build(kind, ())


def analyze(kind: Kind, arms: tuple[Arm, ...]) -> Report:
    sizes = {}
    patterns = [_compile(kind, arm.pattern, sizes) for arm in arms]
    possible = _solver(sizes)
    blocked: Exclusions = ()
    owners = []
    results = []
    for arm, fixed in zip(arms, patterns):
        if arm.guard == "never":
            results.append(Finding(arm.line, "false-guard"))
            continue
        rest = _restrict(blocked, fixed)
        if possible(rest):
            results.append(Finding(arm.line, "reachable"))
            if arm.guard == "always":
                # The first-owner region is fixed minus all earlier always
                # matches, already specialized here. These regions partition
                # the union. A fully shadowed arm never changes that union.
                owners.append((arm.line, fixed, rest))
                blocked += (frozenset(fixed.items()),)
            continue

        sources = []
        for line, prior, exclusions in owners:
            if any(p in prior and prior[p] != v for p, v in fixed.items()):
                continue
            if possible(_restrict(exclusions, fixed)):
                sources.append(line)
        results.append(Finding(arm.line, "shadowed", tuple(sources)))

    missing = _witness(kind, blocked, possible)
    if missing is not None and any(
        arm.guard == "always" and accepts(arm.pattern, missing) for arm in arms
    ):
        raise AssertionError("reported witness was already consumed")
    return Report(missing, tuple(results))
