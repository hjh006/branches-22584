"""Immutable typed-tree interface shared by the compiler and its check pass."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Kind:
    name: str
    variants: tuple[tuple[str, tuple[Kind, ...]], ...]


BOOL = Kind("Bool", (("False", ()), ("True", ())))


def product(*fields: Kind) -> Kind:
    return Kind("Tuple", (("Tuple", tuple(fields)),))


def enum(name: str, **constructors: tuple[Kind, ...]) -> Kind:
    return Kind(name, tuple(constructors.items()))


@dataclass(frozen=True, slots=True)
class Node:
    tag: str
    args: tuple[Node | None, ...] = ()


def ctor(tag: str, *args: Node | None) -> Node:
    return Node(tag, tuple(args))


@dataclass(frozen=True, slots=True)
class Arm:
    line: int
    pattern: Node | None
    guard: str = "always"


@dataclass(frozen=True, slots=True)
class Finding:
    line: int
    status: str
    covered_by: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class Report:
    missing: Node | None
    findings: tuple[Finding, ...]


def accepts(pattern: Node | None, value: Node) -> bool:
    """Interpreter pattern matching, on already type-checked trees."""
    if pattern is None:
        return True
    return (pattern.tag == value.tag and
            len(pattern.args) == len(value.args) and
            all(accepts(p, v) for p, v in zip(pattern.args, value.args)))
