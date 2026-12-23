"""Finite domains, directed regressions, and a reproducible grammar sampler."""
from dataclasses import dataclass
from random import Random

from syntax import BOOL, Arm, Kind, Node, ctor, enum, product

F, T = ctor("False"), ctor("True")
PAIR = product(BOOL, BOOL)
ORDER = enum("Dial", Zenith=(), Amber=(), Mid=())
MAYBE = enum("Choice", Some=(BOOL,), Absent=())
WRAP = enum("Wrap", Nest=(MAYBE, PAIR), Empty=())


def tup(*children):
    return ctor("Tuple", *children)


@dataclass(frozen=True)
class Case:
    name: str
    group: str
    kind: Kind
    rows: tuple[Arm, ...]
    wide: bool = False


def directed():
    def add(key, area, ty, *arms):
        return Case(key, area, ty, tuple(arms))

    front, back = Arm(13, tup(T, None)), Arm(4, tup(None, T))
    yield add("G01", "gap", PAIR, front, back)
    yield add("G02", "gap", ORDER)
    yield add("G03", "gap", PAIR, Arm(6, tup(F, F)))
    yield add("G04", "gap", BOOL, Arm(10, T), Arm(8, F))
    yield add("G05", "gap", WRAP, Arm(22, ctor("Nest", ctor("Some", F), tup(F, F))))
    yield add("G06", "gap", ORDER, Arm(9, ctor("Zenith")), Arm(11, ctor("Amber")))
    yield add("R01", "reach", PAIR, Arm(40, None), front, back)
    yield add("R02", "reach", PAIR, front, back, Arm(24, tup(T, T)), Arm(44, tup(F, F)))
    yield add("R03", "reach", BOOL, Arm(70, F), Arm(3, T), Arm(19, None))
    yield add("R04", "reach", WRAP,
              Arm(32, ctor("Nest", None, tup(None, T))),
              Arm(8, ctor("Nest", ctor("Some", F), None)),
              Arm(15, ctor("Nest", ctor("Some", F), tup(F, T))))
    yield add("U01", "guard", BOOL, Arm(2, None, "unknown"), Arm(7, F))
    yield add("U02", "guard", BOOL, Arm(11, F), Arm(61, F, "never"), Arm(23, F, "unknown"))
    yield add("U03", "guard", PAIR, Arm(6, None, "never"), front, back,
              Arm(9, tup(F, F), "unknown"), Arm(101, tup(F, F), "unknown"))
    yield add("U04", "guard", MAYBE, Arm(8, ctor("Some", None), "unknown"),
              Arm(6, ctor("Absent")), Arm(22, None), Arm(46, None, "never"))
    yield add("U05", "guard", WRAP, Arm(1, None, "never"))
    yield add("U06", "guard", BOOL, Arm(31, None, "unknown"), Arm(23, None, "unknown"))
    yield add("O01", "owner", PAIR, front, back, Arm(22, tup(F, F)), Arm(25, None))
    yield add("O02", "owner", PAIR, front, back, Arm(31, tup(T, T)), Arm(5, tup(None, T)))
    yield add("O03", "owner", BOOL, Arm(90, None), Arm(2, T), Arm(5, T))
    yield add("O04", "owner", MAYBE, Arm(70, ctor("Some", T)),
              Arm(3, ctor("Some", F)), Arm(13, ctor("Some", None), "unknown"))
    yield add("O05", "owner", PAIR, Arm(29, tup(T, F)), back, front,
              Arm(39, None), Arm(5, None))
    old = enum("Body", Atom=(), Sum=(BOOL,))
    new = enum("Body", Atom=(), Sum=(BOOL,), Expansion=(ORDER, BOOL))
    fixed = (Arm(2, ctor("Atom")), Arm(3, ctor("Sum", None)))
    for name, ty in (("E01", old), ("E02", new), ("E03", old)):
        yield add(name, "type", ty, *fixed)
    yield add("E04", "type", product())
    yield add("E05", "type", product(), Arm(9, tup()), Arm(5, None))
    yield add("E06", "type", product(enum("L", Same=(ORDER,)), enum("R", Same=(BOOL,))),
              Arm(8, tup(ctor("Same", ctor("Zenith")), ctor("Same", F))))
    chain, concrete = BOOL, T
    for depth in range(7):
        chain = enum(f"Layer{depth}", Up=(chain,), Down=())
        concrete = ctor("Up", concrete)
    yield add("E07", "type", chain, Arm(6, concrete), Arm(2, ctor("Down")))
    yield add("E08", "type", enum("One", Only=(product(),)), Arm(1, ctor("Only", None)))
    yield add("E09", "type", enum("Different", **{"True": (), "False": ()}))


def sampler(random, kind, optional=True):
    if optional and random.random() < 0.32:
        return None
    tag, fields = random.choice(kind.variants)
    return Node(tag, tuple(sampler(random, field) for field in fields))


def generated(seed):
    rng = Random(seed)
    palette = (BOOL, MAYBE, WRAP, PAIR, ORDER, product(), product(ORDER, MAYBE, BOOL),
               enum("Hue", Code=(ORDER, BOOL), Spill=(MAYBE,), Dry=()))
    for i in range(160):
        kind = rng.choice(palette)
        if i % 5 == 0:
            kind = product(kind, BOOL)
        elif i % 5 == 1:
            kind = enum("Outer", Left=(kind,), Right=(MAYBE,))
        rows = []
        for line in rng.sample(range(1, 300), rng.randrange(1, 13)):
            pattern = sampler(rng, kind, optional=rng.random() < 0.42)
            rows.append(Arm(line, pattern, rng.choice(("always",) * 4 + ("unknown", "never"))))
        yield Case(f"D{i:03}", "fuzz", kind, tuple(rows))


def wide():
    kind = product(*([BOOL] * 48))

    def suffix(*bits):
        return tup(*([None] * (48 - len(bits))), *bits)

    a, b = Arm(73, suffix(F)), Arm(25, suffix(T))
    cases = [
        (a, b, Arm(13, None)),
        (a, Arm(9, suffix(T, T), "unknown")),
        (Arm(31, suffix(None, F, T)), Arm(18, suffix(F, None, T)), b, a,
         Arm(6, suffix(F, F, T)), Arm(1, None)),
        tuple(Arm(150 - i, suffix(*[T if i & (1 << j) else F for j in range(6)]))
              for i in range(64)),
    ]
    for i, rows in enumerate(cases, start=1):
        yield Case(f"W{i:02}", "wide", kind, rows, True)


def shallow_products():
    # One inhabitant, over a thousand columns processed in sequence.
    unit = product()
    for _ in range(3):
        unit = product(*([unit] * 10))
    yield Case("S01", "type", unit, ())
    pair = product(unit, BOOL)
    left, right = Arm(7, tup(None, F)), Arm(5, tup(None, T))
    yield Case("S02", "type", pair, (left,))
    yield Case("S03", "type", pair, (left, right, Arm(3, None)))


EXTRA_SEEDS = (14, 937, 30011)


def extra_cases(seed):
    for case in generated(seed):
        yield Case(f"X{seed}-{case.name}", case.group, case.kind, case.rows)


def all_cases(seed):
    return [*directed(), *generated(seed), *wide(), *shallow_products()]
