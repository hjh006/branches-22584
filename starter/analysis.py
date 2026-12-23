"""Legacy diagnostics: exact duplicate patterns and a top-level wildcard."""
from syntax import Arm, Finding, Kind, Report


def analyze(kind: Kind, arms: tuple[Arm, ...]) -> Report:
    seen = {}
    results = []
    for arm in arms:
        if arm.guard == "never":
            results.append(Finding(arm.line, "false-guard"))
        elif None in seen or arm.pattern in seen:
            line = seen[None] if None in seen else seen[arm.pattern]
            results.append(Finding(arm.line, "shadowed", (line,)))
        else:
            results.append(Finding(arm.line, "reachable"))
            if arm.guard == "always":
                seen[arm.pattern] = arm.line
    return Report(None, tuple(results))
