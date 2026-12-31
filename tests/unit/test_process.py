import sys
import time

from devsetup_doctor.core.process import CommandRunner

runner = CommandRunner(timeout=10)


def test_captures_output_and_exit_code() -> None:
    ok = runner.run([sys.executable, "-c", "print('hello')"])
    assert ok.ok and ok.stdout.strip() == "hello"
    bad = runner.run([sys.executable, "-c", "raise SystemExit(3)"])
    assert bad.outcome == "nonzero" and bad.returncode == 3


def test_missing_executable_is_reported_not_raised() -> None:
    assert runner.run(["devdoctor-no-such-program"]).outcome == "not_found"


def test_timeout_stops_the_process() -> None:
    started = time.monotonic()
    slow = runner.run([sys.executable, "-c", "import time; time.sleep(60)"], timeout=0.5)
    assert slow.outcome == "timeout" and slow.returncode is None
    assert time.monotonic() - started < 10


def test_output_is_limited_without_blocking() -> None:
    big = runner.run([sys.executable, "-c", "print('x' * 5_000_000)"], max_output=1000)
    assert big.ok and len(big.stdout) == 1000 and big.truncated


def test_arguments_are_never_interpreted_by_a_shell() -> None:
    text = "$(echo hacked) ; echo hacked && `id`"
    echoed = runner.run([sys.executable, "-c", "import sys; print(sys.argv[1])", text])
    assert echoed.stdout.strip() == text


def test_risky_environment_variables_are_removed(monkeypatch) -> None:
    monkeypatch.setenv("PYTHONPATH", "/evil")
    monkeypatch.setenv("NODE_OPTIONS", "--require /evil.js")
    code = "import os; print('PYTHONPATH' in os.environ, 'NODE_OPTIONS' in os.environ)"
    assert runner.run([sys.executable, "-c", code]).stdout.strip() == "False False"
