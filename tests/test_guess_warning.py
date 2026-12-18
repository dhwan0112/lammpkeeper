import contextlib
import io
import os
import shlex
import tempfile
import warnings
from pathlib import Path

import _util

FIXTURE_IN = os.path.join(
    _util.REPO_ROOT, 'tests', 'fixtures', 'ace_examples', 'regular_MD', 'run_md.lammps'
)
FULL_TEXT = (
    "Dump forcefield/units/timestep are heuristic guesses: "
    "hdnnp, metal, dt_fs=1.0; atom labels="
)


def _dump(path):
    text = ''
    for step in range(3):
        rows = '\n'.join(
            f'{i + 1} {1 + i % 2} {1.0 + i + 0.1 * step:.6f} 2 3' for i in range(4)
        )
        text += (
            f'ITEM: TIMESTEP\n{step * 100}\nITEM: NUMBER OF ATOMS\n4\n'
            'ITEM: BOX BOUNDS pp pp pp\n0 20\n0 20\n0 20\n'
            f'ITEM: ATOMS id type x y z\n{rows}\n'
        )
    Path(path).write_text(text)


def _input(path, lines):
    Path(path).write_text('\n'.join(lines) + '\n')


def _guess_warnings(commands):
    from lammps_post.shell import LammpsPostShell

    shell = LammpsPostShell()
    shell.noninteractive = True
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        with contextlib.redirect_stdout(io.StringIO()):
            for command in commands:
                shell.onecmd(command)
    return shell, [
        str(w.message)
        for w in caught
        if issubclass(w.category, RuntimeWarning)
        and 'heuristic guesses' in str(w.message)
    ]


def _load(kind, path):
    return f'load {kind} {shlex.quote(str(path))}'


def _water_input(tmp):
    path = Path(tmp) / 'water.in'
    _input(
        path,
        [
            'units real',
            'atom_style full',
            'pair_style lj/cut 10.0',
            'pair_coeff * * 0.1 3.0',
            'timestep 2.0',
        ],
    )
    return path


def test_explicit_input_then_dump_has_no_guess_warning():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / 'w.dump'
        _dump(dump)
        shell, seen = _guess_warnings(
            [_load('input', _water_input(tmp)), _load('dump', dump)]
        )
        assert shell.state.ff_info['unit_system'] == 'real'
        assert shell.state.ff_info['dt_fs'] == 2.0
        assert seen == [], seen


def test_dump_then_explicit_input_keeps_single_early_warning():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / 'w.dump'
        _dump(dump)
        _, seen = _guess_warnings(
            [_load('dump', dump), _load('input', _water_input(tmp))]
        )
        assert len(seen) == 1 and seen[0].startswith(FULL_TEXT), seen


def test_dump_only_warning_text_unchanged():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / 'w.dump'
        _dump(dump)
        _, seen = _guess_warnings([_load('dump', dump)])
        assert len(seen) == 1, seen
        assert seen[0] == (
            FULL_TEXT + "{1: 'Fe', 2: 'O'}. Supply input metadata to confirm."
        ), seen


def test_partial_input_names_only_guessed_fields():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / 'w.dump'
        _dump(dump)
        inp = Path(tmp) / 'pair.in'
        _input(inp, ['pair_style lj/cut 10.0', 'pair_coeff * * 0.1 3.0'])
        _, seen = _guess_warnings([_load('input', inp), _load('dump', dump)])
        assert len(seen) == 1, seen
        head = seen[0].split(';')[0]
        assert 'units' in head, seen
        assert 'forcefield' not in head and 'timestep' not in head, seen
        assert not seen[0].startswith(FULL_TEXT), seen


def test_ace_fixture_input_then_dump_has_no_guess_warning():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / 'a.dump'
        _dump(dump)
        shell, seen = _guess_warnings([_load('input', FIXTURE_IN), _load('dump', dump)])
        md = shell.state.run_metadata
        assert md.units.status == 'explicit' and md.dt_fs.status == 'explicit'
        assert seen == [], seen
