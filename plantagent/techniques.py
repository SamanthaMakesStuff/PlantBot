"""The plant's technique library: reusable stroke programs it writes itself, for things they found a good way to make.

A technique is plain data, never code. It has named numbers (its params, with defaults) and a list of steps:
  {"stroke": {...}}                         one stroke; any number in it may be a little sum like "x + 20*i"
  {"repeat": {"count": "n", "steps": [...]}} the steps again and again, with i counting 0, 1, 2...
  {"use": "other technique", "args": {...}} another technique, so skills build on each other
The sums are worked out by a tiny evaluator that only understands numbers, names, + - * / % **, brackets and a few
maths functions. Nothing they write is ever run as Python. Standard library only."""
from __future__ import annotations

import ast
import json
import math
import re

from . import drawspec

MAX_TECHNIQUES = 60
MAX_PROGRAM_CHARS = 8000
MAX_EXPANDED = 300      # strokes one use can make
MAX_DEPTH = 4           # techniques inside techniques
MAX_REPEAT = 200
FUNCS = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "sqrt": math.sqrt, "abs": abs, "min": min, "max": max,
         "round": round, "floor": math.floor}
CONSTS = {"pi": math.pi}
_OPS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b, ast.Mod: lambda a, b: a % b, ast.FloorDiv: lambda a, b: a // b,
        ast.Pow: lambda a, b: a ** b}
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9 _-]{1,39}$")


class TechniqueError(ValueError):
    pass


def evaluate(expr, names: dict) -> float:
    """A number, or a small sum over the given names. Raises TechniqueError for anything else."""
    if isinstance(expr, bool):
        raise TechniqueError("true/false isn't a number")
    if isinstance(expr, (int, float)):
        return float(expr)
    if not isinstance(expr, str) or len(expr) > 200:
        raise TechniqueError(f"{str(expr)[:30]!r} should be a number or a short sum like \"x + 20*i\"")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        raise TechniqueError(f"\"{expr[:40]}\" isn't a sum the program can read")

    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id in names:
                return float(names[node.id])
            if node.id in CONSTS:
                return CONSTS[node.id]
            raise TechniqueError(f"\"{node.id}\" isn't one of this technique's numbers")
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            v = walk(node.operand)
            return -v if isinstance(node.op, ast.USub) else v
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            a, b = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Pow) and (abs(b) > 8 or abs(a) > 1e6):
                raise TechniqueError("powers are limited to small numbers")
            try:
                return _OPS[type(node.op)](a, b)
            except (ZeroDivisionError, OverflowError, ValueError):
                raise TechniqueError(f"\"{expr[:40]}\" can't be worked out (dividing by zero?)")
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCS
                and not node.keywords and 1 <= len(node.args) <= 4):
            try:
                return float(FUNCS[node.func.id](*[walk(a) for a in node.args]))
            except (ValueError, OverflowError):
                raise TechniqueError(f"\"{expr[:40]}\" can't be worked out")
        raise TechniqueError(f"\"{expr[:40]}\" uses something the program doesn't allow in a sum")
    value = walk(tree)
    if not math.isfinite(value) or abs(value) > 1e6:
        raise TechniqueError(f"\"{expr[:40]}\" comes out too big")
    return value


def check_program(program) -> dict:
    """The shape of a technique, checked without running it."""
    if not isinstance(program, dict):
        raise TechniqueError('a technique is an object like {"params": {"x": 500}, "steps": [...]}')
    if len(json.dumps(program)) > MAX_PROGRAM_CHARS:
        raise TechniqueError(f"a technique can be at most {MAX_PROGRAM_CHARS} characters")
    params = program.get("params", {})
    if not isinstance(params, dict) or not all(isinstance(k, str) and re.match(r"^[a-z_][a-z0-9_]{0,19}$", k)
                                               for k in params):
        raise TechniqueError("params should be an object of short lower-case names, like {\"x\": 500, \"size\": 40}")
    for k, v in params.items():
        evaluate(v, {})
    steps = program.get("steps")
    if not isinstance(steps, list) or not steps:
        raise TechniqueError("steps should be a list of {\"stroke\": ...}, {\"repeat\": ...} or {\"use\": ...}")
    return {"params": params, "steps": steps}


def expand(library: dict, name: str, args: dict | None = None, aspect: str = "square", depth: int = 0,
           budget: list | None = None) -> list:
    """Runs a technique (its data, not code) into a list of checked strokes."""
    budget = budget if budget is not None else [MAX_EXPANDED]
    if depth > MAX_DEPTH:
        raise TechniqueError(f"techniques can only go {MAX_DEPTH} deep inside each other")
    t = library.get(name.lower())
    if not t:
        raise TechniqueError(f"there's no technique called \"{name}\"")
    program = t["program"]
    names = {k: evaluate(v, {}) for k, v in program["params"].items()}
    for k, v in (args or {}).items():
        if k not in names:
            raise TechniqueError(f"\"{name}\" has no number called \"{k}\"; it has {', '.join(names) or 'none'}")
        names[k] = evaluate(v, {})
    out: list = []
    _run(library, program["steps"], names, aspect, depth, budget, out)
    return out


def _num(v, names):
    return evaluate(v, names)


def _run(library, steps, names, aspect, depth, budget, out):
    if not isinstance(steps, list):
        raise TechniqueError("steps should be a list")
    for step in steps[:100]:
        if not isinstance(step, dict) or len(step) != 1:
            raise TechniqueError("each step should be one of {\"stroke\": ...}, {\"repeat\": ...} or {\"use\": ...}")
        kind, body = next(iter(step.items()))
        if kind == "stroke":
            if budget[0] <= 0:
                raise TechniqueError(f"one use of a technique can make at most {MAX_EXPANDED} strokes")
            if not isinstance(body, dict) or not isinstance(body.get("points"), list):
                raise TechniqueError("a stroke step needs points")
            s = {k: v for k, v in body.items() if k in ("tool", "color", "grade")}
            s["points"] = [[_num(c, names) for c in p] for p in body["points"] if isinstance(p, list)]
            for k in ("size", "opacity"):
                if k in body:
                    s[k] = _num(body[k], names)
            if isinstance(body.get("params"), dict):
                s["params"] = {k: _num(v, names) for k, v in body["params"].items()}
            try:
                out.append(drawspec.stroke(s, aspect))
            except drawspec.SpecError as e:
                raise TechniqueError(f"a stroke in it is wrong: {e}")
            budget[0] -= 1
        elif kind == "repeat":
            if not isinstance(body, dict):
                raise TechniqueError("repeat needs {\"count\": ..., \"steps\": [...]}")
            count = int(_num(body.get("count", 1), names))
            if not 0 <= count <= MAX_REPEAT:
                raise TechniqueError(f"repeat count should be 0 to {MAX_REPEAT}")
            var = str(body.get("var", "i"))
            if not re.match(r"^[a-z_][a-z0-9_]{0,19}$", var):
                raise TechniqueError("var should be a short lower-case name")
            for i in range(count):
                _run(library, body.get("steps", []), {**names, var: i, "n": count}, aspect, depth, budget, out)
        elif kind == "use":
            target = body.get("name") if isinstance(body, dict) else body
            args = body.get("args", {}) if isinstance(body, dict) else {}
            if not isinstance(target, str) or not isinstance(args, dict):
                raise TechniqueError("use needs {\"name\": ..., \"args\": {...}}")
            out.extend(expand(library, target, {k: _num(v, names) for k, v in args.items()}, aspect, depth + 1, budget))
        else:
            raise TechniqueError(f"\"{kind}\" isn't a kind of step; use stroke, repeat or use")
