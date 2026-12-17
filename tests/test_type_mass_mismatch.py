import contextlib
import io
import itertools
import shlex
import tempfile
import warnings
from pathlib import Path

import _util

FIXTURE = Path(__file__).parent / 'fixtures' / 'ace_examples' / 'regular_MD'
DATA = FIXTURE / 'POSCAR_Fe3O4_FeM.lmp'
INPUT = FIXTURE / 'run_md.lammps'
DUMP = FIXTURE / 'traj.dump'
FILES = {'data': DATA, 'input': INPUT, 'dump': DUMP}


def _shell():
    from lammps_post.shell import LammpsPostShell
    from lammps_post.state import SessionState

    shell = LammpsPostShell.__new__(LammpsPostShell)
    shell.state = SessionState()
    shell.noninteractive = True
    return shell


def _load_all(shell, order, files):
    out = io.StringIO()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        with contextlib.redirect_stdout(out):
            for kind in order:
                shell.do_load(f'{kind} {shlex.quote(str(files[kind]))}')
    mass = [
        w
        for w in caught
        if issubclass(w.category, RuntimeWarning)
        and 'mass' in str(w.message).lower()
        and 'amu' in str(w.message).lower()
    ]
    return [str(w.message) for w in mass], out.getvalue()


def _synthetic(root, masses, labels=None):
    labels = labels or {1: 'A', 2: 'A', 3: 'B'}
    data = root / 'run.data'
    data.write_text(
        'Generic system\n\n%d atoms\n%d atom types\n\n'
        '0 20 xlo xhi\n0 20 ylo yhi\n0 20 zlo zhi\n\nMasses\n\n%s\n'
        '\nAtoms # atomic\n\n%s\n'
        % (
            len(labels),
            len(labels),
            '\n'.join(f'{t} {masses[t]} # species={labels[t]}' for t in sorted(labels)),
            '\n'.join(f'{t} {t} {t} 1 1' for t in sorted(labels)),
        )
    )
    inp = root / 'run.in'
    inp.write_text(
        'units metal\nboundary p p p\natom_style atomic\n'
        'pair_style pace\npair_coeff * * generic.yace '
        + ' '.join(labels[t] for t in sorted(labels))
        + '\ntimestep 0.001\n'
    )
    return {'data': data, 'input': inp}


def test_fixture_ace_data_warns_with_types_and_masses():
    _util.require_numpy()
    shell = _shell()
    messages, out = _load_all(shell, ('input', 'data'), FILES)
    assert len(messages) == 1, messages
    text = messages[0]
    for needle in (
        'Fe',
        '1',
        '2',
        '55.845',
        '54.938045',
        'Fe_down',
        'Mn',
        'listed masses',
    ):
        assert needle in text, (needle, text)
    assert 'mass' in out.lower() and '54.938045' in out


def test_same_element_types_with_shared_mass_do_not_warn():
    _util.require_numpy()
    with tempfile.TemporaryDirectory(prefix='lk-mass-') as tmp:
        fixed = Path(tmp) / 'fixed.lmp'
        fixed.write_text(DATA.read_text().replace('54.93804500', '55.84500000'))
        shell = _shell()
        messages, out = _load_all(shell, ('input', 'data'), dict(FILES, data=fixed))
        assert messages == []
        assert 'differ' not in out


def test_synthetic_labels_with_unequal_masses_warn():
    _util.require_numpy()
    with tempfile.TemporaryDirectory(prefix='lk-mass-') as tmp:
        files = _synthetic(Path(tmp), {1: 10.0, 2: 20.0, 3: 5.0})
        shell = _shell()
        messages, out = _load_all(shell, ('input', 'data'), files)
        assert len(messages) == 1, messages
        text = messages[0]
        for needle in ("'A'", '1', '2', '10.0', '20.0'):
            assert needle in text, (needle, text)
        assert "'B'" not in text
        assert 'Fe_down' not in text and 'Mn' not in text


def test_mass_gap_below_threshold_does_not_warn():
    _util.require_numpy()
    from lammps_post.state import TYPE_MASS_MISMATCH_AMU

    assert TYPE_MASS_MISMATCH_AMU == 0.5
    with tempfile.TemporaryDirectory(prefix='lk-mass-') as tmp:
        files = _synthetic(Path(tmp), {1: 10.0, 2: 10.4, 3: 5.0})
        messages, _out = _load_all(_shell(), ('input', 'data'), files)
        assert messages == []
        files = _synthetic(Path(tmp), {1: 10.0, 2: 10.6, 3: 5.0})
        messages, _out = _load_all(_shell(), ('input', 'data'), files)
        assert len(messages) == 1


def test_every_load_order_warns_exactly_once():
    _util.require_numpy()
    for order in itertools.permutations(('data', 'input', 'dump')):
        messages, _out = _load_all(_shell(), order, FILES)
        assert len(messages) == 1, (order, messages)
    with tempfile.TemporaryDirectory(prefix='lk-mass-') as tmp:
        files = _synthetic(Path(tmp), {1: 10.0, 2: 20.0, 3: 5.0})
        for order in (('data', 'input'), ('input', 'data')):
            messages, _out = _load_all(_shell(), order, files)
            assert len(messages) == 1, (order, messages)


def test_data_only_without_species_grouping_does_not_warn():
    _util.require_numpy()
    messages, _out = _load_all(_shell(), ('data',), FILES)
    assert messages == []


def test_masses_and_session_numbers_are_unchanged():
    _util.require_numpy()
    from lammps_post.parsers import read_data_file

    expected = {1: 55.845, 2: 54.938045, 3: 15.999}
    assert read_data_file(DATA)['masses'] == expected
    shell = _shell()
    _load_all(shell, ('input', 'data'), FILES)
    state = shell.state
    assert state.data_masses == expected
    types = state.data_atoms[:, 1].astype(int)
    total = sum(float((types == t).sum()) * m for t, m in expected.items())
    assert abs(state.total_mass_amu - total) < 1e-9
    assert state.species_map.resolve('Fe') == frozenset({1, 2})
    assert state.atom_types == {1: 'Fe_up', 2: 'Fe_down', 3: 'O'}
