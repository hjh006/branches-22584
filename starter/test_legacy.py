"""Existing behavior that must survive replacement of the check pass."""
import unittest

from analysis import analyze
from syntax import BOOL, Arm, Finding, Report, accepts, ctor, enum


class Regression(unittest.TestCase):
    def test_duplicate(self):
        yes = ctor("True")
        arms = (Arm(3, yes), Arm(4, yes), Arm(8, None))
        expected = (Finding(3, "reachable"), Finding(4, "shadowed", (3,)),
                    Finding(8, "reachable"))
        self.assertEqual(analyze(BOOL, arms), Report(None, expected))

    def test_guards_do_not_commit(self):
        arms = (Arm(1, None, "never"), Arm(4, None, "unknown"), Arm(7, None))
        self.assertEqual(analyze(BOOL, arms).findings, (
            Finding(1, "false-guard"), Finding(4, "reachable"), Finding(7, "reachable")))

    def test_enum_catch_all(self):
        ty = enum("Path", Here=(), Down=(BOOL,))
        arms = (Arm(8, None), Arm(12, ctor("Down", None), "unknown"))
        self.assertEqual(analyze(ty, arms), Report(None, (
            Finding(8, "reachable"), Finding(12, "shadowed", (8,)))))

    def test_matching(self):
        v = ctor("Down", ctor("False"))
        self.assertTrue(accepts(ctor("Down", None), v))
        self.assertFalse(accepts(ctor("Down", ctor("True")), v))


if __name__ == "__main__":
    unittest.main()
