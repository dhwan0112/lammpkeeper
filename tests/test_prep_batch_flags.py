import os
import subprocess
import sys
import tempfile
from pathlib import Path

import _util

REPO = Path(__file__).resolve().parents[1]


def _prep_cli(args, cwd):
    env = dict(
        os.environ,
        HOME=str(cwd),
        LKPR_NO_HISTORY='1',
        PYTHONDONTWRITEBYTECODE='1',
        PYTHONPATH=str(REPO) + os.pathsep + os.environ.get('PYTHONPATH', ''),
    )
    return subprocess.run(
        [sys.executable, '-W', 'ignore', '-m', 'lammps_pre'] + args,
        cwd=str(cwd),
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_prep_batch_with_one_shot_flags_is_usage_error():
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
        script = Path(tmp) / 's.txt'
        script.write_text('show\n')
        for extra in (
            ['--build'],
            ['--write', str(Path(tmp) / 'out')],
            ['--preview'],
            ['--matrix', 'temps=300 o2=4'],
        ):
            r = _prep_cli(['--batch', str(script)] + extra, Path(tmp))
            assert r.returncode == 2, (extra, r.returncode, r.stdout, r.stderr)
            assert '--batch cannot be combined' in r.stderr, (extra, r.stderr)
            assert not (Path(tmp) / 'out').exists()


def test_prep_batch_alone_still_runs():
    _util.require_numpy()
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
        script = Path(tmp) / 's.txt'
        script.write_text('set o2 3\nquit\n')
        r = _prep_cli(['--batch', str(script)], Path(tmp))
        assert r.returncode == 0, (r.stdout, r.stderr)
        assert 'O2 molecules: 3' in r.stdout, r.stdout
