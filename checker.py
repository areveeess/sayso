import ast
from pathlib import Path

from tools import read_text


def read_example(workspace: Path, path: str, call: str, expected: str) -> dict:
    """Check an example the model sent, like total([100, 100], 10) and 180. Raise ValueError if it can't become a test."""
    file = Path(path)
    if file.suffix != ".py" or not file.stem.isidentifier():
        raise ValueError("path must be a Python file, like cart.py.")
    try:
        code = ast.parse(read_text(workspace, path))
        parsed = ast.parse(call.strip(), mode="eval").body
    except SyntaxError as e:
        raise ValueError(f"That isn't valid Python: {e.msg}.")
    if not isinstance(parsed, ast.Call) or not isinstance(parsed.func, ast.Name):
        raise ValueError("call must be one function call, like total([100, 100], 10).")
    functions = [node.name for node in code.body if isinstance(node, ast.FunctionDef)]
    if parsed.func.id not in functions:
        raise ValueError(f"{path} has no function called {parsed.func.id}. It has: {', '.join(functions) or 'none'}.")
    try:
        for value in [*parsed.args, *(keyword.value for keyword in parsed.keywords)]:
            ast.literal_eval(value)                      # plain values only, never code
        result = ast.literal_eval(expected.strip())
    except (ValueError, SyntaxError):
        raise ValueError("Use only plain values, like 180, 'text' or [1, 2], in the call and in expected.")
    return {"path": path, "function": parsed.func.id, "call": ast.unparse(parsed), "expected": result}


def build_test(examples: list) -> str:
    """Turn the examples the user confirmed for one file into a pytest file."""
    module = Path(examples[0]["path"]).stem
    names = sorted({example["function"] for example in examples})
    lines = ['"""Examples you confirmed with /check."""', "import pytest", f"from {module} import {', '.join(names)}"]
    for number, example in enumerate(examples, start=1):
        expected = repr(example["expected"])
        if isinstance(example["expected"], float):
            expected = f"pytest.approx({expected})"      # 0.1 + 0.2 isn't exactly 0.3
        lines += ["", "", f"def test_{example['function']}_{number}():", f"    assert {example['call']} == {expected}"]
    return "\n".join(lines) + "\n"
