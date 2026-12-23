"""Behavior tests, intentionally independent of the matrix helpers."""
import unittest

from analysis import analyze
from syntax import BOOL, Arm, Finding, Report, ctor, enum, product

F = ctor("False")
T = ctor("True")


def pair(a, b):
    return ctor("Tuple", a, b)


class Diagnostics(unittest.TestCase):
    def test_pair_hole_and_partial_overlap(self):
        arms = (Arm(12, pair(T, None)), Arm(3, pair(None, T)))
        self.assertEqual(analyze(product(BOOL, BOOL), arms), Report(
            pair(F, F), (Finding(12, "reachable"), Finding(3, "reachable"))))

    def test_joint_owners_and_implicit_intersection(self):
        arms = (Arm(91, pair(T, None)), Arm(10, pair(None, T)),
                Arm(19, pair(T, T)), Arm(22, pair(F, F)), Arm(20, None))
        self.assertEqual(analyze(product(BOOL, BOOL), arms), Report(None, (
            Finding(91, "reachable"), Finding(10, "reachable"),
            Finding(19, "shadowed", (91,)), Finding(22, "reachable"),
            Finding(20, "shadowed", (91, 10, 22)))))

    def test_guards_shadow_and_priority(self):
        arms = (Arm(1, None, "unknown"), Arm(5, F), Arm(8, F, "unknown"),
                Arm(3, F, "never"), Arm(2, T, "unknown"))
        self.assertEqual(analyze(BOOL, arms), Report(T, (
            Finding(1, "reachable"), Finding(5, "reachable"),
            Finding(8, "shadowed", (5,)), Finding(3, "false-guard"),
            Finding(2, "reachable"))))

    def test_declaration_order_and_evolution(self):
        old = enum("Petal", Zulu=(), Alpha=())
        new = enum("Petal", Zulu=(), Alpha=(), Added=(BOOL,))
        arms = (Arm(5, ctor("Zulu")), Arm(8, ctor("Alpha")))
        self.assertEqual(analyze(old, ()).missing, ctor("Zulu"))
        self.assertIsNone(analyze(old, arms).missing)
        self.assertEqual(analyze(new, arms).missing, ctor("Added", F))
        self.assertIsNone(analyze(old, arms).missing)

    def test_empty_tuple_is_not_a_wildcard(self):
        self.assertEqual(analyze(product(), ()).missing, ctor("Tuple"))
        self.assertIsNone(analyze(product(), (Arm(9, ctor("Tuple")),)).missing)

    def test_nontrivial_lexical_order(self):
        colour = enum("Colour", Zinc=(), Ash=())
        ty = enum("Outer", Box=(product(colour, BOOL), BOOL), End=())
        first = ctor("Box", pair(ctor("Zinc"), F), F)
        report = analyze(ty, (Arm(1, first),))
        self.assertEqual(report.missing, ctor("Box", pair(ctor("Zinc"), F), T))

    def test_48_flags_last_field_partition(self):
        ty = product(*([BOOL] * 48))
        def suffix(bit):
            return ctor("Tuple", *([None] * 47), bit)

        arms = (Arm(15, suffix(T)), Arm(4, suffix(F)), Arm(20, None))
        self.assertEqual(analyze(ty, arms), Report(None, (
            Finding(15, "reachable"), Finding(4, "reachable"),
            Finding(20, "shadowed", (15, 4)))))

    def test_large_singleton_and_trailing_boolean(self):
        # One value, but 1,111 constructor steps distributed across four levels.
        unit = product()
        value = ctor("Tuple")
        for _ in range(3):
            unit = product(*([unit] * 10))
            value = ctor("Tuple", *([value] * 10))
        self.assertEqual(analyze(unit, ()), Report(value, ()))
        ty = product(unit, BOOL)
        left = Arm(7, pair(None, F))
        right = Arm(5, pair(None, T))
        self.assertEqual(analyze(ty, (left,)), Report(
            pair(value, T), (Finding(7, "reachable"),)))
        self.assertEqual(analyze(ty, (left, right, Arm(3, None))), Report(None, (
            Finding(7, "reachable"), Finding(5, "reachable"),
            Finding(3, "shadowed", (7, 5)))))
