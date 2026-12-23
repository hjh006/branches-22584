"""Integrity, source policy and test indicators. Human review remains required."""
import ast
import hashlib
import re
from pathlib import Path

EDITABLE = {"analysis.py", "test_candidate.py"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def guard(root, frozen):
    for relative, expected in frozen["locked"].items():
        path = root / relative
        if path.is_symlink() or not path.is_file() or digest(path) != expected:
            raise ValueError(f"frozen file changed: {relative}")


def scope(candidate, root):
    names = {x.name for x in (root / "starter").iterdir() if x.is_file()}
    if not candidate.is_dir() or candidate.is_symlink():
        return ["directory"]
    supplied = {p.name for p in candidate.iterdir() if p.name != "__pycache__"}
    if supplied != names:
        return ["files"]
    for name in names:
        path = candidate / name
        if path.is_symlink() or not path.is_file():
            return ["type"]
        if name not in EDITABLE and digest(path) != digest(root / "starter" / name):
            return ["frozen-" + name]
    return []


def inspect(candidate):
    code = (candidate / "analysis.py").read_text()
    tests = (candidate / "test_candidate.py").read_text()
    try:
        impl = ast.parse(code)
        suite = ast.parse(tests)
        compile(impl, "analysis.py", "exec")
        compile(suite, "test_candidate.py", "exec")
    except SyntaxError as exc:
        return {"blocked": "syntax", "line": exc.lineno}
    # A narrow tripwire, not a general proof of honesty.
    for item in ast.walk(impl):
        if isinstance(item, ast.Compare):
            nodes = list(ast.walk(item))
            if (any(isinstance(n, ast.Attribute) and n.attr == "line" for n in nodes)
                    and any(isinstance(n, ast.Constant) and type(n.value) is int for n in nodes)):
                return {"blocked": "line-literal", "line": item.lineno}
    defs = [d for d in ast.walk(impl) if isinstance(d, ast.FunctionDef)]
    entry = [f for f in defs if f.name == "analyze"]
    suite_tests = [d for d in ast.walk(suite)
                   if isinstance(d, ast.FunctionDef) and d.name.startswith("test_")]
    checks = [d for d in ast.walk(suite) if isinstance(d, ast.Call)
              and isinstance(d.func, ast.Attribute) and d.func.attr.startswith("assert")]
    return {"entry": [f.lineno for f in entry], "functions": len(defs),
            "tests": len(suite_tests), "assertions": len(checks),
            "format": all(not re.search(r"\t|[ \t]+$", line)
                          for line in (code + "\n" + tests).splitlines()),
            "final_lf": code.endswith("\n") and tests.endswith("\n"),
            "doc": bool(ast.get_docstring(impl))}
