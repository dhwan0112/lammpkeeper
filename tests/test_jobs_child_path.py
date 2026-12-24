import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

import _util


def _request(log):
    return {
        'protocol_version': 1,
        'request_id': 'child-path',
        'operation': 'thermo.summary',
        'operation_version': 1,
        'input': {'log': str(log)},
        'parameters': {},
    }


def _log():
    return Path(_util.FIXTURE).with_name('log.lammps')


def _captured_env(python, cwd):
    from lammpkeeper import jobs

    seen = {}

    def popen(*args, **kwargs):
        seen.update(kwargs['env'])
        raise OSError('stop before spawning')

    with patch.object(jobs.subprocess, 'Popen', popen):
        jobs.start_job(_request(_log()), python=python, cwd=cwd).wait(5)
    return seen


def test_stdlib_is_not_shadowed_by_the_run_directory():
    _util.require_numpy()
    from lammpkeeper.jobs import start_job

    with _util.scratch_dir() as tmp:
        run = Path(tmp) / 'run'
        run.mkdir()
        marker = Path(tmp) / 'shadowed'
        (run / 'json.py').write_text(
            f'open({str(marker)!r}, "w").close()\nraise RuntimeError("shadowed json")\n'
        )
        snapshot = start_job(_request(_log()), cwd=run).wait(30)
        assert snapshot['state'] == 'succeeded', snapshot
        assert not marker.exists()


def test_child_imports_the_package_of_an_uninstalled_tree():
    _util.require_numpy()
    import numpy

    with _util.scratch_dir() as tmp:
        root = Path(tmp)
        tree = root / 'tree'
        tree.mkdir()
        for name in ('lammpkeeper', 'lammps_pre', 'lammps_post'):
            shutil.copytree(
                Path(_util.REPO_ROOT) / name,
                tree / name,
                ignore=shutil.ignore_patterns('__pycache__', '*.so'),
            )
        venv = root / 'venv'
        subprocess.run(
            [sys.executable, '-m', 'venv', '--without-pip', str(venv)],
            check=True,
            capture_output=True,
        )
        numpy_site = str(Path(numpy.__file__).parent.parent)
        run = root / 'run'
        run.mkdir()
        python = str(venv / 'bin' / 'python')
        base = {
            k: v
            for k, v in os.environ.items()
            if k not in ('PYTHONPATH', 'PYTHONSAFEPATH', 'LKPR_PYTHON')
        }
        base.update(HOME=str(root / 'home'), PYTHONPATH=numpy_site)
        probe = subprocess.run(
            [python, '-c', 'import lammpkeeper; print(lammpkeeper.__file__)'],
            cwd=tree,
            env=base,
            capture_output=True,
            text=True,
        )
        assert probe.stdout.strip() == str(tree / 'lammpkeeper' / '__init__.py'), probe
        absent = subprocess.run(
            [python, '-c', 'import lammpkeeper'],
            cwd=run,
            env=base,
            capture_output=True,
            text=True,
        )
        assert absent.returncode != 0 and 'lammpkeeper' in absent.stderr, absent
        script = (
            'import json, sys\n'
            'from lammpkeeper.jobs import start_job\n'
            'request = json.loads(sys.argv[1])\n'
            f'snapshot = start_job(request, cwd={str(run)!r}).wait(60)\n'
            'print(json.dumps({"state": snapshot["state"], "error": snapshot.get("error")}))\n'
        )
        done = subprocess.run(
            [python, '-c', script, json.dumps(_request(_log()))],
            cwd=tree,
            env=base,
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert done.returncode == 0, done
        assert '"state": "succeeded"' in done.stdout, done


def test_parent_interpreter_gets_package_root_first_and_safe_path():
    import lammpkeeper

    package_root = os.path.dirname(
        os.path.dirname(os.path.abspath(lammpkeeper.__file__))
    )
    with _util.scratch_dir() as tmp:
        with patch.dict(
            os.environ, {'PYTHONPATH': 'existing-a' + os.pathsep + 'existing-b'}
        ):
            os.environ.pop('LKPR_PYTHON', None)
            env = _captured_env(None, tmp)
    assert env['PYTHONPATH'].split(os.pathsep) == [
        package_root,
        'existing-a',
        'existing-b',
    ]
    assert env['PYTHONSAFEPATH'] == '1'
    assert env['LKPR_NO_HISTORY'] == '1'
    with _util.scratch_dir() as tmp:
        with patch.dict(os.environ):
            os.environ.pop('PYTHONPATH', None)
            os.environ.pop('LKPR_PYTHON', None)
            env = _captured_env(sys.executable, tmp)
    assert env['PYTHONPATH'] == package_root


def test_other_interpreter_environment_is_unchanged():
    with _util.scratch_dir() as tmp:
        other = Path(tmp) / 'other-python'
        other.write_text('#!/bin/sh\nexit 0\n')
        other.chmod(0o755)
        with patch.dict(os.environ, {'PYTHONPATH': 'keep-me'}):
            os.environ.pop('PYTHONSAFEPATH', None)
            env = _captured_env(str(other), tmp)
        assert env['PYTHONPATH'] == 'keep-me'
        assert 'PYTHONSAFEPATH' not in env
        with patch.dict(os.environ):
            os.environ.pop('PYTHONPATH', None)
            os.environ.pop('PYTHONSAFEPATH', None)
            env = _captured_env(str(other), tmp)
        assert 'PYTHONPATH' not in env
        assert 'PYTHONSAFEPATH' not in env
