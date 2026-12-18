import os
import subprocess
import sys
import tempfile

import _util


def _python(*args):
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, HOME=home, PYTHONPATH=_util.REPO_ROOT)
        return subprocess.run(
            [sys.executable, *args],
            capture_output=True,
            text=True,
            env=env,
            cwd=home,
            timeout=120,
        )


def test_importing_main_module_does_not_exit():
    _util.require_numpy()
    proc = _python('-c', 'import lammpkeeper.__main__; print("imported")')
    assert proc.returncode == 0, (proc.returncode, proc.stdout, proc.stderr)
    assert proc.stdout.strip() == 'imported', (proc.stdout, proc.stderr)


def test_python_dash_m_still_runs_the_router():
    _util.require_numpy()
    proc = _python('-m', 'lammpkeeper', '--help')
    assert proc.returncode == 0, (proc.returncode, proc.stdout, proc.stderr)
    assert 'usage' in (proc.stdout + proc.stderr).lower(), (proc.stdout, proc.stderr)
