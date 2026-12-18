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


def _data_text(masses):
    lines = ''.join(f'{t} {m}\n' for t, m in masses)
    return (
        'test\n\n2 atoms\n3 atom types\n\n'
        '0.0 10.0 xlo xhi\n0.0 10.0 ylo yhi\n0.0 10.0 zlo zhi\n\n'
        f'Masses\n\n{lines}\nAtoms # atomic\n\n1 1 0 0 0\n2 3 5 5 5\n'
    )


def _load(text, ff='ace'):
    import tempfile

    shell = _prep_shell()
    _run(shell, f'set ff {ff}')
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
        path = Path(tmp) / 'case.data'
        path.write_text(text)
        out = _run(shell, f'load {path}')
    return shell, out


def test_load_warns_when_file_mass_differs_from_preset():
    shell, out = _load(_data_text([(1, 55.845), (2, 54.938), (3, 15.999)]))
    assert 'Warning' in out and 'type 2' in out, out
    assert '54.938' in out and '55.845' in out and 'ACE' in out, out
    assert 'type 1' not in out.split('Warning')[1] and 'type 3' not in out, out
    assert shell.last_command_failed is False


def test_load_is_quiet_when_masses_match_within_tolerance():
    for masses in (
        [(1, 55.845), (2, 55.845), (3, 15.999)],
        [(1, 55.85), (2, 55.847), (3, 16.0)],
    ):
        shell, out = _load(_data_text(masses))
        assert 'Warning' not in out, out


def test_load_ignores_types_the_preset_does_not_map():
    shell, out = _load(_data_text([(1, 55.845), (2, 55.845), (3, 15.999), (4, 1.0)]))
    assert 'Warning' not in out, out


def test_load_checks_against_the_selected_force_field():
    shell, out = _load(_data_text([(1, 55.845), (2, 55.845)]), ff='reaxff2015')
    assert 'Warning' in out and 'type 2' in out and '15.999' in out, out
