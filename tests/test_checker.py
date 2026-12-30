import subprocess
import sys

import pytest

from checker import build_test, read_example
from tools import write_text

CART = "def total(prices, discount):\n    return sum(prices) - discount\n"


def test_a_good_example_is_accepted(tmp_path):
    write_text(tmp_path, "cart.py", CART)
    example = read_example(tmp_path, "cart.py", " total([100, 100], discount=10) ", "180")
    assert example == {"path": "cart.py", "function": "total", "call": "total([100, 100], discount=10)", "expected": 180}


@pytest.mark.parametrize("path, call, expected", [
    ("cart.py", "total([1], 2", "1"),                               # not valid Python
    ("cart.py", "total", "1"),                                      # not a call
    ("cart.py", "bill([1], 2)", "1"),                               # no such function
    ("cart.py", "total([1], __import__('os').getpid())", "1"),      # code hidden in an argument
    ("cart.py", "total([1], *[2])", "1"),
    ("cart.py", "total([1], 2)", "print('hi')"),                    # code hidden in the answer
    ("notes.txt", "total([1], 2)", "1"),
    ("../cart.py", "total([1], 2)", "1"),                           # outside the workspace
])
def test_bad_examples_are_refused(tmp_path, path, call, expected):
    write_text(tmp_path, "session/cart.py", CART)
    write_text(tmp_path, "session/notes.txt", CART)
    write_text(tmp_path, "cart.py", CART)
    with pytest.raises(ValueError):
        read_example(tmp_path / "session", path, call, expected)


def test_confirmed_examples_become_a_real_test(tmp_path):
    write_text(tmp_path, "cart.py", CART)
    examples = [read_example(tmp_path, "cart.py", "total([100, 100], 10)", "180"),
                read_example(tmp_path, "cart.py", "total([0.1, 0.2], 0)", "0.3")]
    write_text(tmp_path, "test_checked_cart.py", build_test(examples))

    def run():
        return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_checked_cart.py"], cwd=tmp_path, capture_output=True, text=True).stdout

    assert "1 failed, 1 passed" in run()                            # it catches the bug
    write_text(tmp_path, "cart.py", "def total(prices, discount):\n    return sum(prices) * (100 - discount) / 100\n")
    assert "2 passed" in run()                                      # and passes once it's fixed
