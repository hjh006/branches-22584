"""Pattern checks including an independently computed small-domain oracle."""
import random
import unittest

from analysis import analyze
from syntax import BOOL, Arm, Finding, Report, accepts, ctor, enum, product


F = ctor("False")
T = ctor("True")


def pair(left, right):
    return ctor("Tuple", left, right)


def by_value(values, arms):
    """Concrete first successful rows for a small ordered fixture only."""
    first = {}
    findings = []
    for arm in arms:
        hits = [v for v in values if accepts(arm.pattern, v)]
        if arm.guard == "never":
            findings.append(Finding(arm.line, "false-guard"))
        elif all(v in first for v in hits):
            sources = {first[v] for v in hits}
            lines = tuple(a.line for a in arms if a.line in sources)
            findings.append(Finding(arm.line, "shadowed", lines))
        else:
            findings.append(Finding(arm.line, "reachable"))
            if arm.guard == "always":
                for value in hits:
                    first.setdefault(value, arm.line)
    return Report(next((v for v in values if v not in first), None),
                  tuple(findings))


class PatternDiagnostics(unittest.TestCase):
    def test_empty_product_and_empty_match(self):
        unit = product()
        self.assertEqual(analyze(unit, ()), Report(ctor("Tuple"), ()))
        self.assertEqual(analyze(unit, (Arm(9, ctor("Tuple")), Arm(1, None))),
                         Report(None, (Finding(9, "reachable"),
                                       Finding(1, "shadowed", (9,)))))

    def test_overlap_first_consumers_only_in_source_order(self):
        arms = (Arm(99, pair(T, None)), Arm(4, pair(None, T)),
                Arm(7, pair(T, T)), Arm(8, pair(F, F)), Arm(2, None))
        self.assertEqual(analyze(product(BOOL, BOOL), arms), Report(None, (
            Finding(99, "reachable"), Finding(4, "reachable"),
            Finding(7, "shadowed", (99,)), Finding(8, "reachable"),
            Finding(2, "shadowed", (99, 4, 8)))))

    def test_unknown_never_and_precedence(self):
        arms = (Arm(1, None, "unknown"), Arm(2, F, "never"), Arm(3, F),
                Arm(4, F, "unknown"), Arm(5, F, "never"), Arm(6, T, "unknown"))
        self.assertEqual(analyze(BOOL, arms), Report(T, (
            Finding(1, "reachable"), Finding(2, "false-guard"),
            Finding(3, "reachable"), Finding(4, "shadowed", (3,)),
            Finding(5, "false-guard"), Finding(6, "reachable"))))

    def test_minimum_payload_before_next_variant(self):
        ty = enum("Box", Z=(product(BOOL, BOOL), BOOL), A=())
        arms = (Arm(3, ctor("Z", pair(F, F), None)),
                Arm(4, ctor("Z", None, F)))
        result = analyze(ty, arms)
        self.assertEqual(result.missing, ctor("Z", pair(F, T), T))
        self.assertFalse(any(accepts(a.pattern, result.missing) for a in arms))

    def test_enum_evolution_and_same_name_reuse(self):
        old = enum("State", Ready=(), Pending=())
        new = enum("State", Ready=(), Pending=(), Extra=(BOOL,))
        arms = (Arm(8, ctor("Pending")), Arm(2, ctor("Ready")))
        self.assertIsNone(analyze(old, arms).missing)
        self.assertEqual(analyze(new, arms).missing, ctor("Extra", F))
        self.assertIsNone(analyze(old, arms).missing)

    def test_distinct_payload_slots(self):
        inner = enum("Choice", Z=(), A=(), B=())
        ty = enum("Choice", Z=(BOOL,), A=(inner,))
        arms = (Arm(19, ctor("Z", F)), Arm(8, ctor("A", ctor("Z"))),
                Arm(10, ctor("Z", T)), Arm(3, ctor("A", ctor("A"))))
        self.assertEqual(analyze(ty, arms).missing, ctor("A", ctor("B")))

    def test_wide_suffix_guards(self):
        ty = product(*([BOOL] * 48))
        prefix = [None] * 47
        arms = (Arm(8, ctor("Tuple", *prefix, F)),
                Arm(4, ctor("Tuple", *prefix, T), "unknown"))
        self.assertEqual(analyze(ty, arms).missing, ctor("Tuple", *([F] * 47), T))
        result = analyze(ty, arms + (Arm(2, ctor("Tuple", *prefix, T)),
                                     Arm(9, None)))
        self.assertIsNone(result.missing)
        self.assertEqual(result.findings[-1], Finding(9, "shadowed", (8, 2)))

    def test_wide_joint_coverage(self):
        ty = product(*([BOOL] * 48))
        arms = tuple(Arm(100 - i, ctor("Tuple", *([None] * i), F,
                                       *([None] * (47 - i)))) for i in range(48))
        target = ctor("Tuple", *([T] * 48))
        self.assertEqual(analyze(ty, arms).missing, target)
        result = analyze(ty, arms + (Arm(51, target), Arm(50, None)))
        self.assertIsNone(result.missing)
        self.assertEqual(result.findings[-1],
                         Finding(50, "shadowed", tuple(range(100, 52, -1)) + (51,)))

    def test_small_structured_fixtures(self):
        ty = enum("Sum", Two=(BOOL, BOOL), One=(BOOL,), Zero=())
        values = (ctor("Two", F, F), ctor("Two", F, T), ctor("Two", T, F),
                  ctor("Two", T, T), ctor("One", F), ctor("One", T), ctor("Zero"))
        pool = values + (ctor("Two", None, F), ctor("Two", T, None),
                         ctor("One", None), ctor("Two", None, None), None)
        rng = random.Random(48371)
        for index in range(180):
            lines = rng.sample(range(1, 80), rng.randrange(18))
            arms = tuple(Arm(n, rng.choice(pool), rng.choice(
                ("always", "always", "unknown", "never"))) for n in lines)
            with self.subTest(index=index):
                self.assertEqual(analyze(ty, arms), by_value(values, arms))
