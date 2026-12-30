import pytest
import shutil, subprocess
from tools import Sandbox, write_text
import tools

def docker_available():
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0

pytestmark = pytest.mark.skipif(not docker_available(), reason="Docker is not running")

@pytest.fixture
def sandbox(tmp_path):
    s = Sandbox(owner="test", workspace=tmp_path)
    s.start()
    yield s
    s.discard()

def test_run_code(sandbox):
    assert sandbox.run("2 + 2").strip() == "4"

def test_variables_persist(sandbox):
    sandbox.run("x = 42")
    assert sandbox.run("x * 2").strip() == "84"

def test_no_network(sandbox):
    result = sandbox.run(
        "import urllib.request\n"
        "urllib.request.urlopen('http://example.com', timeout=3)"
    )
    assert "Error" in result

def test_sees_its_own_workspace(sandbox):
    write_text(sandbox.workspace, "hello.txt", "hi from outside")
    result = sandbox.run("open('hello.txt').read()")
    assert "hi from outside" in result

def test_timeout_restarts_and_keeps_files(sandbox, monkeypatch):
    monkeypatch.setattr(tools, "SANDBOX_TIMEOUT", 2)
    write_text(sandbox.workspace, "keep.txt", "still here")

    result = sandbox.run("while True: pass")
    assert "Stopped" in result

    assert sandbox.run("2 + 2").strip() == "4"
    assert "still here" in sandbox.run("open('keep.txt').read()")

def test_can_import_workspace_files(sandbox):
    sandbox.run("import hello")          # fails: the file doesn't exist yet
    write_text(sandbox.workspace, "hello.py", "def greet(name):\n    return 'Hello, ' + name\n")
    assert "Hello, Ada" in sandbox.run("import hello\nhello.greet('Ada')")

def test_run_tests_reports_failures(sandbox):
    write_text(sandbox.workspace, "test_math.py", "def test_ok():\n    assert 1 + 1 == 2\n\ndef test_bad():\n    assert 1 + 1 == 3\n")
    assert "1 failed, 1 passed" in sandbox.run_tests()


def test_run_tests_stops_endless_tests(sandbox, monkeypatch):
    monkeypatch.setattr(tools, "TESTS_TIMEOUT", 2)
    write_text(sandbox.workspace, "test_loop.py", "def test_loop():\n    while True:\n        pass\n")
    assert "Stopped" in sandbox.run_tests()
    assert sandbox.run("2 + 2").strip() == "4"      # the Python session survived


CART_TEST = """const test = require("node:test");
const assert = require("node:assert");
const { total } = require("./cart.js");

test("ten percent", () => {
  assert.strictEqual(total([100, 100], 10), 180);
});
"""
BUGGY = "exports.total = (prices, discount) => prices.reduce((a, b) => a + b, 0) - discount;\n"
FIXED = "exports.total = (prices, discount) => prices.reduce((a, b) => a + b, 0) * (100 - discount) / 100;\n"


def test_run_tests_runs_javascript(sandbox):
    write_text(sandbox.workspace, "cart.test.js", CART_TEST)
    write_text(sandbox.workspace, "cart.js", BUGGY)
    assert "190 !== 180" in sandbox.run_tests()
    assert sandbox.tests_passed is False
    write_text(sandbox.workspace, "cart.js", FIXED)
    sandbox.run_tests()
    assert sandbox.tests_passed is True


def test_both_languages_must_pass(sandbox):
    write_text(sandbox.workspace, "cart.test.js", CART_TEST)
    write_text(sandbox.workspace, "cart.js", FIXED)
    write_text(sandbox.workspace, "test_math.py", "def test_bad():\n    assert 1 + 1 == 3\n")
    output = sandbox.run_tests()
    assert output.startswith("Some tests are failing.")
    assert "1 failed" in output and "ten percent" in output
    assert sandbox.tests_passed is False


@pytest.mark.parametrize("content", ["", "process.exit(0);", "const t = require('node:test'); t.skip('later', () => {});"])
def test_js_files_without_a_passing_test_are_not_a_pass(sandbox, content):
    write_text(sandbox.workspace, "cart.test.js", content)
    sandbox.run_tests()
    assert sandbox.tests_passed is False


def test_no_tests_is_not_a_pass(sandbox):
    assert "no test files" in sandbox.run_tests()
    assert sandbox.tests_passed is False


SKIPPED = "import pytest\n\n@pytest.mark.skip\ndef test_total():\n    assert False\n"
QUITS = "import os\n\ndef test_total():\n    os._exit(0)\n"
REAL = "def test_total():\n    assert 1 + 1 == 2\n"


@pytest.mark.parametrize("content, passed", [(SKIPPED, False), (QUITS, False), (REAL, True)])
def test_python_needs_a_real_pass(sandbox, content, passed):
    write_text(sandbox.workspace, "test_total.py", content)
    sandbox.run_tests()
    assert sandbox.tests_passed is passed
