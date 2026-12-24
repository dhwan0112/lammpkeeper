import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import warnings

import _util

CIF_TEXT = """data_test
_cell_length_a {a}
_cell_length_b {b}
_cell_length_c {c}
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma {gamma}
_space_group_name_H-M_alt 'P 1'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
A1 A 0.0 0.0 0.0
B1 B 0.5 0.5 0.5
"""

DATA_TEXT = """made-up two-type crystal

3 atoms
2 atom types

0.0 6.0 xlo xhi
0.0 5.0 ylo yhi
0.0 4.0 zlo zhi
{tilt}
Masses

1 10.0 # {m1}
2 20.0 # {m2}

Atoms # {style}

1 1 {q}0.5 0.5 0.5
2 2 {q}2.5 1.5 1.5
3 1 {q}4.5 3.5 2.5
{extra}"""


def _write(tmp, name, text):
    path = os.path.join(tmp, name)
    with open(path, 'w') as handle:
        handle.write(text)
    return path


def _cif(tmp, gamma=90, a=4.0, b=5.0, c=6.0):
    return _write(tmp, 'x.cif', CIF_TEXT.format(a=a, b=b, c=c, gamma=gamma))


def _data(tmp, m1='A', m2='B', style='atomic', extra='', tilt='', q=''):
    text = DATA_TEXT.format(m1=m1, m2=m2, style=style, extra=extra, tilt=tilt, q=q)
    return _write(tmp, 'x.data', text)


def _raises(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except ValueError as exc:
        return exc
    raise AssertionError('no error raised')


def _load_quiet(source):
    with contextlib.redirect_stdout(io.StringIO()):
        return source.load()


def test_cif_source_builds_a_periodic_supercell_with_the_cif_labels():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.prep import CifSource

    with tempfile.TemporaryDirectory() as tmp:
        path = _cif(tmp)
        one = _load_quiet(CifSource(path))
        assert one.labels == ('A', 'B')
        assert np.allclose(one.positions, [[0, 0, 0], [2.0, 2.5, 3.0]])
        assert one.box.pbc == (True, True, True)
        assert one.box.lo == (0.0, 0.0, 0.0) and one.box.hi == (4.0, 5.0, 6.0)
        big = _load_quiet(CifSource(path, repeat=(2, 1, 3)))
        assert len(big.labels) == 12
        assert big.labels.count('A') == 6 and big.labels.count('B') == 6
        assert big.box.hi == (8.0, 5.0, 18.0)
        assert big.positions[:, 0].max() < 8.0 and big.positions[:, 2].max() < 18.0
        assert np.allclose(big.positions[2], [0.0, 0.0, 6.0])
        json.dumps(big.provenance)
        assert big.provenance['kind'] == 'cif'


def test_cif_source_rejects_cod_missing_files_and_bad_repeat():
    _util.require_numpy()
    from lammpkeeper.prep import CifSource, StructureError

    assert 'cod:' in str(_raises(CifSource, 'cod:9009768'))
    assert isinstance(_raises(CifSource, 'COD:1'), StructureError)
    with tempfile.TemporaryDirectory() as tmp:
        missing = os.path.join(tmp, 'none.cif')
        assert 'not found' in str(_raises(CifSource(missing).load))
        path = _cif(tmp)
        for repeat in ((0, 1, 1), (1, 1), (1.5, 1, 1), (True, 1, 1)):
            _raises(CifSource, path, repeat)


def test_cif_triclinic_cell_raises():
    _util.require_numpy()
    from lammpkeeper.prep import CifSource

    with tempfile.TemporaryDirectory() as tmp:
        exc = _raises(_load_quiet, CifSource(_cif(tmp, gamma=120)))
        assert 'triclinic cell not supported by prep writers yet (ADR-0003)' in str(exc)


def test_non_lower_triangular_cells_raise_instead_of_rotating():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.prep.structure import _orthogonal_box_from_cell

    upper = np.array([[4.0, 1.0, 0.0], [0.0, 5.0, 0.0], [0.0, 0.0, 6.0]])
    assert 'lower-triangular' in str(
        _raises(_orthogonal_box_from_cell, upper, (True, True, True))
    )
    lower = np.array([[4.0, 0.0, 0.0], [1.0, 5.0, 0.0], [0.0, 0.0, 6.0]])
    assert 'triclinic' in str(
        _raises(_orthogonal_box_from_cell, lower, (True, True, True))
    )


def test_importing_prep_does_not_import_the_post_package():
    code = (
        'import sys; import lammpkeeper.prep; '
        "print('lammps_post.references' in sys.modules)"
    )
    root = _util.REPO_ROOT
    env = dict(os.environ, PYTHONPATH=root)
    out = subprocess.run(
        [sys.executable, '-c', code],
        capture_output=True,
        text=True,
        cwd=root,
        env=env,
        check=True,
    )
    assert out.stdout.strip() == 'False', out.stdout + out.stderr


def test_data_file_requires_explicit_pbc():
    _util.require_numpy()
    from lammpkeeper.prep import DataFileSource

    with tempfile.TemporaryDirectory() as tmp:
        path = _data(tmp)
        assert 'pbc' in str(_raises(DataFileSource, path))
        for pbc in ((True, True), (1, 1, 0), 'ppp'):
            _raises(DataFileSource, path, None, pbc)


def test_data_file_labels_come_from_masses_comments():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.prep import DataFileSource

    with tempfile.TemporaryDirectory() as tmp:
        path = _data(tmp, m1='A', m2='species=B')
        s = DataFileSource(path, pbc=(True, True, False)).load()
        assert s.labels == ('A', 'B', 'A')
        assert s.box.pbc == (True, True, False)
        assert s.box.hi == (6.0, 5.0, 4.0)
        assert np.allclose(s.positions[2], [4.5, 3.5, 2.5])
        json.dumps(s.provenance)


def test_data_file_explicit_labels_beat_comments_and_missing_labels_raise():
    _util.require_numpy()
    from lammpkeeper.prep import DataFileSource

    with tempfile.TemporaryDirectory() as tmp:
        commented = _data(tmp, m1='A', m2='B')
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            s = DataFileSource(
                commented, type_labels={1: 'X'}, pbc=(True, True, True)
            ).load()
        assert s.labels == ('X', 'B', 'X')
        assert any("'A'" in str(w.message) and "'X'" in str(w.message) for w in caught)
        bare = _data(tmp, m1='', m2='')
        exc = _raises(DataFileSource(bare, pbc=(True, True, True)).load)
        assert '[1, 2]' in str(exc), exc
        s = DataFileSource(
            bare, type_labels={1: 'P', 2: 'Q'}, pbc=(True, True, True)
        ).load()
        assert s.labels == ('P', 'Q', 'P')
        partial = DataFileSource(bare, type_labels={1: 'P'}, pbc=(True, True, True))
        assert '[2]' in str(_raises(partial.load))
        _raises(DataFileSource, bare, {0: 'P'}, (True, True, True))
        _raises(DataFileSource, bare, {1: 'two words'}, (True, True, True))


def test_data_file_ignored_sections_are_named_in_a_warning():
    _util.require_numpy()
    from lammpkeeper.prep import DataFileSource

    extra = (
        '\nVelocities\n\n1 0.0 0.0 0.0\n2 0.0 0.0 0.0\n3 0.0 0.0 0.0\n'
        '\nBonds\n\n1 1 1 2\n'
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = _data(tmp, extra=extra)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            s = DataFileSource(path, pbc=(True, True, True)).load()
        text = ' '.join(str(w.message) for w in caught)
        assert 'Velocities' in text and 'Bonds' in text, text
        assert s.provenance['ignored_sections'] == ['Velocities', 'Bonds']
        assert len(s.labels) == 3


def test_data_file_other_atom_styles_and_tilt_raise():
    _util.require_numpy()
    from lammpkeeper.prep import DataFileSource

    with tempfile.TemporaryDirectory() as tmp:
        full = _data(tmp, style='full')
        exc = _raises(DataFileSource(full, pbc=(True, True, True)).load)
        assert 'full' in str(exc) and 'not supported by prep yet' in str(exc), exc
        tilted = _data(tmp, tilt='1.0 0.0 0.0 xy xz yz\n')
        exc = _raises(DataFileSource(tilted, pbc=(True, True, True)).load)
        assert 'triclinic' in str(exc), exc


def test_data_file_charge_style_is_read():
    _util.require_numpy()
    from lammpkeeper.prep import DataFileSource

    with tempfile.TemporaryDirectory() as tmp:
        path = _data(tmp, style='charge', q='0.0 ')
        s = DataFileSource(path, pbc=(True, True, True)).load()
        assert s.labels == ('A', 'B', 'A')
        assert s.positions.shape == (3, 3)


def test_ase_source_builds_slabs_with_a_made_up_symbol():
    _util.require(_util.have_module('ase'), 'ase not installed')
    import numpy as np
    from lammpkeeper.prep import AseSource

    s = AseSource('bcc100', 'X', (2, 2, 3), {'a': 3.0, 'vacuum': 5.0}).load()
    assert set(s.labels) == {'X'} and len(s.labels) == 12
    assert s.box.pbc == (True, True, False)
    assert s.box.hi == (6.0, 6.0, 13.0)
    assert np.all(s.positions >= 0)
    assert s.provenance['text'].startswith('ASE ') and s.provenance['text'].endswith(
        ' bcc100'
    )
    json.dumps(s.provenance)
    bulk = AseSource(
        'bulk', 'X', (2, 1, 1), {'crystalstructure': 'bcc', 'a': 3.0, 'cubic': True}
    ).load()
    assert len(bulk.labels) == 4 and bulk.box.pbc == (True, True, True)
    ortho = AseSource(
        'bcc110', 'X', (2, 2, 3), {'a': 3.0, 'vacuum': 5.0, 'orthogonal': True}
    ).load()
    assert ortho.box.is_orthogonal


def test_ase_source_rejects_triclinic_cells_and_unknown_builders():
    _util.require(_util.have_module('ase'), 'ase not installed')
    from lammpkeeper.prep import AseSource

    exc = _raises(AseSource('bcc111', 'X', (2, 2, 3), {'a': 3.0, 'vacuum': 5.0}).load)
    assert 'triclinic cell not supported by prep writers yet (ADR-0003)' in str(exc)
    for name in ('molecule', "__import__('os')", 'ase.build.bcc100', 'BULK', ''):
        assert 'unknown ASE builder' in str(_raises(AseSource, name, 'X'))


def test_ase_source_validates_arguments_without_evaluating_them():
    _util.require_numpy()
    from lammpkeeper.prep import AseSource

    _raises(AseSource, 'bcc100', 'X', (2, 2), {})
    _raises(AseSource, 'bcc100', 'X', (2, 0, 1), {})
    _raises(AseSource, 'bcc100', '', (1, 1, 1), {})
    _raises(AseSource, 'bcc100', 'X', (1, 1, 1), {'a': object()})
    _raises(AseSource, 'bcc100', 'X', (1, 1, 1), {'a': float('nan')})
    _raises(AseSource, 'bcc100', 'X', (1, 1, 1), {'size': (2, 2, 2)})
    _raises(AseSource, 'bcc100', 'X', (1, 1, 1), {1: 2})
    ok = AseSource('bcc100', 'X', (1, 1, 1), {'a': 3.0, 'extra': [1, {'k': None}]})
    assert ok.kwargs == {'a': 3.0, 'extra': [1, {'k': None}]}


def test_ase_missing_names_the_install_command():
    _util.require_numpy()
    from lammpkeeper.prep import AseSource

    saved = {k: v for k, v in sys.modules.items() if k == 'ase' or k.startswith('ase.')}
    for key in saved:
        del sys.modules[key]
    sys.modules['ase'] = None
    try:
        exc = _raises(AseSource('bcc100', 'X', (1, 1, 1), {'a': 3.0}).load)
    finally:
        del sys.modules['ase']
        sys.modules.update(saved)
    assert 'pip install ase' in str(exc), exc


def test_structure_validates_shape_labels_pbc_and_tilt():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.io.box import Box
    from lammpkeeper.prep import Structure, StructureError

    box = Box((0, 0, 0), (5, 5, 5), pbc=(True, True, True))
    ok = Structure(np.zeros((2, 3)), ('A', 'B'), box, {'kind': 'x'})
    assert ok.n_atoms == 2 and not ok.positions.flags.writeable
    empty = Structure([], (), box)
    assert empty.positions.shape == (0, 3)
    unresolved = Box((0, 0, 0), (5, 5, 5))
    tilted = Box((0, 0, 0), (5, 5, 5), tilt=(1, 0, 0), pbc=(True, True, True))
    for args in (
        (np.zeros((2, 2)), ('A', 'B'), box),
        (np.zeros((2, 3)), ('A',), box),
        (np.zeros((2, 3)), ('A', 'a b'), box),
        (np.full((1, 3), np.nan), ('A',), box),
        (np.zeros((1, 3)), ('A',), unresolved),
        (np.zeros((1, 3)), ('A',), tilted),
    ):
        assert isinstance(_raises(Structure, *args), StructureError)
