import contextlib
import importlib.util
import io
import os
import sys
import tempfile

import _util

RUNNER = os.path.join(_util.REPO_ROOT, 'tests', 'run.py')


def _run_fake_module(body):
    spec = importlib.util.spec_from_file_location('runner_under_test', RUNNER)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    with tempfile.TemporaryDirectory() as tmp:
        name = 'fake_runner_mod_' + str(abs(hash(body)))
        with open(os.path.join(tmp, name + '.py'), 'w') as fh:
            fh.write(body)
        sys.path.insert(0, tmp)
        saved = list(runner.MODULES)
        runner.MODULES[:] = [name]
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                status = runner.main()
        finally:
            runner.MODULES[:] = saved
            sys.path.remove(tmp)
            sys.modules.pop(name, None)
    return status, out.getvalue()


def test_system_exit_zero_from_a_test_is_a_failure_and_later_tests_still_run():
    status, text = _run_fake_module(
        'def test_a_exits():\n    raise SystemExit(0)\ndef test_b_after():\n    pass\n'
    )
    assert status != 0, text
    assert 'FAIL fake_runner_mod' in text and 'test_a_exits' in text, text
    assert 'PASS fake_runner_mod' in text and 'test_b_after' in text, text
    assert '1 passed, 1 failed, 0 skipped' in text, text


def test_keyboard_interrupt_stops_the_run_with_nonzero_status():
    status, text = _run_fake_module(
        'def test_a_interrupt():\n'
        '    raise KeyboardInterrupt()\n'
        'def test_b_after():\n'
        '    pass\n'
    )
    assert status != 0, text
    assert 'test_b_after' not in text, text
