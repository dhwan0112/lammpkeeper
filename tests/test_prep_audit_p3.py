import contextlib
import io
import os
import subprocess
import sys
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]


def _prep_shell():
    from lammps_pre.shell import LammpsPreShell

    shell = LammpsPreShell()
    shell.noninteractive = True
    return shell


def _run(shell, command):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        shell.onecmd(command)
    return out.getvalue()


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


def test_velocity_seed_outside_lammps_range_is_rejected():
    for key in ('velocity_seed', 'vseed'):
        for value in ('0', '-5', '2147483648', '99999999999'):
            shell = _prep_shell()
            before = shell.state.velocity_seed
            text = _run(shell, f'set {key} {value}')
            assert shell.last_command_failed is True, (key, value, text)
            assert 'velocity_seed must be' in text, (key, value, text)
            assert shell.state.velocity_seed == before, (key, value)


def test_velocity_seed_inside_lammps_range_is_accepted():
    for value in (1, 12345, 2147483647):
        shell = _prep_shell()
        _run(shell, f'set velocity_seed {value}')
        assert shell.last_command_failed is False, value
        assert shell.state.velocity_seed == value


def test_set_usage_and_completion_list_velocity_seed():
    shell = _prep_shell()
    text = _run(shell, 'set velocity_seed')
    assert 'velocity_seed' in text, text
    assert 'velocity_seed ' in shell.complete_set('vel', 'set vel', 4, 7)
