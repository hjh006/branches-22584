"""Every control is a local edit on a fresh scratch copy."""
MUTATIONS = {
    "stack": ("stack.append((child, visit(*child)))", "memo[child] = first(*child)"),
    "guard": ('if arm.guard == "always":', 'if arm.guard != "never":'),
    "covered": ('return Report(missing, tuple(findings))',
                'return Report(first((kind_key,), (arms[0].pattern,), ())[0] if arms and arms[0].guard == "always" '
                'else missing, tuple(findings))'),
    "reachable": ('Finding(arm.line, "shadowed", owners(arm.pattern))',
                  'Finding(arm.line, "reachable")'),
    "owners": ('return tuple(source)', 'return tuple(sorted(source))'),
    "order": ('in variants[columns[0]]:', 'in sorted(variants[columns[0]]):'),
    "priority": ('if arm.guard == "never":',
                 'if arm.guard == "never" and first((kind_key,), (arm.pattern,), matrix) is not None:'),
    "hardcode": ('matrix = ()', 'if arms and arms[0].line == 13:\n        return Report(None, ())\n    matrix = ()'),
    "broken": ('matrix = ()', 'matrix = )'),
}
CONTROL_IDS = (*MUTATIONS, "tamper")
MUTANT_TESTS = ("guard", "reachable", "owners", "order", "priority")


def inject(directory, label):
    if label == "tamper":
        (directory / "test_legacy.py").write_text("# deleted\n")
        return
    source = directory / "analysis.py"
    code = source.read_text()
    before, after = MUTATIONS[label]
    if code.count(before) != 1:
        raise ValueError("mutation target drift")
    source.write_text(code.replace(before, after))
