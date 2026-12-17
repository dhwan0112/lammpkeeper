import contextlib
import io
import tempfile
import warnings
from pathlib import Path

import _util

from test_species_plot_labels import _fake_backend

COL = {'id': 0, 'type': 1, 'x': 2, 'y': 3, 'z': 4}
PBC3 = (True, True, True)


def _frame(rows, lengths=(10.0, 10.0, 10.0), step=0, lo=(0.0, 0.0, 0.0)):
    import numpy as np

    box = np.array([[l, l + n] for l, n in zip(lo, lengths)], dtype=float)
    return {
        'atoms': np.asarray(rows, dtype=float).reshape((-1, 5)),
        'box': box,
        'timestep': step,
    }


def _scaled_rows(fractions, lengths, types=None):
    rows = []
    for i, s in enumerate(fractions):
        t = 1 if types is None else types[i]
        rows.append([i + 1, t] + [s[d] * lengths[d] for d in range(3)])
    return rows


def _static_lattice():
    fractions = [(0.9, 0.2, 0.05), (0.5, 0.5, 0.5), (0.1, 0.7, 0.3), (0.25, 0.75, 0.95)]
    sizes = [10.0, 10.2, 10.4]
    frames = [
        _frame(_scaled_rows(fractions, (n, n, n)), (n, n, n), step=100 * i)
        for i, n in enumerate(sizes)
    ]
    return fractions, sizes, frames


def _value_error(call, *needles):
    try:
        call()
    except ValueError as exc:
        message = str(exc).lower()
        assert message, 'validation error must explain the problem'
        for needle in needles:
            assert str(needle).lower() in message, str(exc)
        return
    raise AssertionError('expected a ValueError')


def _quiet(call):
    with contextlib.redirect_stdout(io.StringIO()):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            return call()


def test_static_lattice_under_scaling_box_lab_inflates_and_comoving_is_zero():
    _util.require_numpy()
    import numpy as np
    from lammps_post.analysis import analyze_msd

    fractions, sizes, frames = _static_lattice()
    s2 = np.array(fractions) ** 2
    per_atom = s2.sum(axis=1)
    expected_lab = [0.0] + [
        float(np.mean(per_atom) * (n - sizes[0]) ** 2) for n in sizes[1:]
    ]
    lab = analyze_msd(frames, COL, dt_fs=1.0, pbc=PBC3)
    np.testing.assert_allclose(lab['msd'], expected_lab, rtol=1e-12, atol=1e-15)
    assert lab['msd'][2] > 3.9 * lab['msd'][1] > 0
    comoving = analyze_msd(frames, COL, dt_fs=1.0, pbc=PBC3, frame='comoving')
    np.testing.assert_allclose(comoving['msd'], 0.0, atol=1e-12)
    np.testing.assert_allclose(comoving['time'], lab['time'])


def test_constant_box_comoving_equals_lab_with_boundary_crossings():
    _util.require_numpy()
    import numpy as np
    from lammps_post.analysis import analyze_msd

    rng = np.random.default_rng(7)
    n = 12
    pos = rng.uniform(0, 10, size=(n, 3))
    frames = []
    for step in range(6):
        wrapped = np.mod(pos, 10.0)
        rows = [[i + 1, 1, *wrapped[i]] for i in range(n)]
        frames.append(_frame(rows, step=10 * step))
        pos = pos + rng.normal(0, 1.4, size=(n, 3))
    lab = analyze_msd(frames, COL, dt_fs=0.5, pbc=PBC3)
    comoving = analyze_msd(frames, COL, dt_fs=0.5, pbc=PBC3, frame='comoving')
    np.testing.assert_allclose(comoving['msd'], lab['msd'], rtol=0, atol=1e-12)
    np.testing.assert_array_equal(comoving['time'], lab['time'])
    assert lab['msd'][-1] > 1.0


def test_scaling_box_with_known_fractional_displacement_and_boundary_crossing():
    _util.require_numpy()
    import numpy as np
    from lammps_post.analysis import analyze_msd

    s = [(0.95, 0.40, 0.50), (1.03 - 1.0, 0.35, 0.50), (0.10, 0.30, 0.52)]
    sizes = [10.0, 10.5, 11.0]
    frames = [
        _frame(_scaled_rows([si], (n, n, n)), (n, n, n), step=i)
        for i, (si, n) in enumerate(zip(s, sizes))
    ]
    lab = analyze_msd(frames, COL, dt_fs=1.0, pbc=PBC3)
    comoving = analyze_msd(frames, COL, dt_fs=1.0, pbc=PBC3, frame='comoving')
    step1 = np.array([0.08, -0.05, 0.0]) * 10.0
    step2 = np.array([0.07, -0.05, 0.02]) * 10.0
    expected = [0.0, float(np.sum(step1**2)), float(np.sum((step1 + step2) ** 2))]
    np.testing.assert_allclose(comoving['msd'], expected, rtol=1e-12, atol=1e-12)
    assert abs(lab['msd'][1] - expected[1]) > 0.1


def test_remove_com_uniform_translation_gives_zero_and_default_keeps_it():
    _util.require_numpy()
    import numpy as np
    from lammps_post.analysis import analyze_msd

    d = np.array([0.3, -0.2, 0.1])
    base = np.array([[1.0, 1.0, 1.0], [4.0, 5.0, 6.0], [8.5, 2.0, 7.0]])
    types = [1, 2, 1]
    f0 = _frame([[i + 1, types[i], *base[i]] for i in range(3)])
    f1 = _frame([[i + 1, types[i], *(base[i] + d)] for i in range(3)], step=10)
    masses = {1: 55.85, 2: 16.0}
    default = analyze_msd([f0, f1], COL, dt_fs=1.0, pbc=PBC3)
    np.testing.assert_allclose(default['msd'], [0.0, float(d @ d)], rtol=1e-12)
    removed = analyze_msd(
        [f0, f1], COL, dt_fs=1.0, pbc=PBC3, remove_com=True, masses=masses
    )
    np.testing.assert_allclose(removed['msd'], [0.0, 0.0], atol=1e-12)


def test_remove_com_mass_weighted_hand_computed_with_subset_and_all_atom_com():
    _util.require_numpy()
    import numpy as np
    from lammps_post.analysis import analyze_msd

    f0 = _frame([[1, 1, 2.0, 2.0, 2.0], [2, 2, 6.0, 6.0, 6.0]])
    f1 = _frame([[1, 1, 2.4, 2.0, 2.0], [2, 2, 6.0, 6.2, 6.0]], step=10)
    masses = {1: 1.0, 2: 3.0}
    com = np.array([0.4 * 1.0, 0.2 * 3.0, 0.0]) / 4.0
    d1 = np.array([0.4, 0.0, 0.0]) - com
    d2 = np.array([0.0, 0.2, 0.0]) - com
    both = analyze_msd(
        [f0, f1], COL, dt_fs=1.0, pbc=PBC3, remove_com=True, masses=masses
    )
    np.testing.assert_allclose(both['msd'][1], (d1 @ d1 + d2 @ d2) / 2, rtol=1e-12)
    np.testing.assert_allclose(both['msd'][1], 0.0625, rtol=1e-12)
    only_fe = analyze_msd(
        [f0, f1],
        COL,
        species_type=1,
        dt_fs=1.0,
        pbc=PBC3,
        remove_com=True,
        masses=masses,
    )
    np.testing.assert_allclose(only_fe['msd'][1], d1 @ d1, rtol=1e-12)
    np.testing.assert_allclose(only_fe['msd'][1], 0.1125, rtol=1e-12)


def test_remove_com_with_comoving_removes_scaling_and_translation_together():
    _util.require_numpy()
    import numpy as np
    from lammps_post.analysis import analyze_msd

    fractions = [(0.2, 0.2, 0.2), (0.7, 0.6, 0.8)]
    drift = np.array([0.02, 0.0, -0.01])
    f0 = _frame(_scaled_rows(fractions, (10.0,) * 3, types=[1, 2]), (10.0,) * 3)
    shifted = [tuple(np.array(si) + drift) for si in fractions]
    f1 = _frame(_scaled_rows(shifted, (10.4,) * 3, types=[1, 2]), (10.4,) * 3, step=5)
    masses = {1: 2.0, 2: 5.0}
    out = analyze_msd(
        [f0, f1],
        COL,
        dt_fs=1.0,
        pbc=PBC3,
        frame='comoving',
        remove_com=True,
        masses=masses,
    )
    np.testing.assert_allclose(out['msd'], [0.0, 0.0], atol=1e-12)
    assert out['msd_convention']['frame'] == 'comoving'
    assert out['msd_convention']['remove_com'] is True


def test_remove_com_missing_mass_or_masses_raises_naming_types():
    _util.require_numpy()
    from lammps_post.analysis import analyze_msd

    f0 = _frame([[1, 1, 2.0, 2.0, 2.0], [2, 2, 6.0, 6.0, 6.0], [3, 3, 1.0, 1.0, 1.0]])
    f1 = _frame(
        [[1, 1, 2.1, 2.0, 2.0], [2, 2, 6.0, 6.0, 6.0], [3, 3, 1.0, 1.0, 1.0]], step=1
    )
    _value_error(
        lambda: analyze_msd(
            [f0, f1],
            COL,
            dt_fs=1.0,
            pbc=PBC3,
            species_type=1,
            remove_com=True,
            masses={1: 1.0},
        ),
        'mass',
        '2',
        '3',
    )
    _value_error(
        lambda: analyze_msd([f0, f1], COL, dt_fs=1.0, pbc=PBC3, remove_com=True), 'mass'
    )
    _value_error(
        lambda: analyze_msd(
            [f0, f1],
            COL,
            dt_fs=1.0,
            pbc=PBC3,
            remove_com=True,
            masses={1: 1.0, 2: 0.0, 3: 1.0},
        ),
        'mass',
    )


def test_invalid_frame_or_remove_com_raises_before_any_frame_is_read():
    _util.require_numpy()
    from lammps_post.analysis import analyze_msd

    sentinel = [object(), object()]
    for bad in ('Lab', 'affine', '', None, 1):
        _value_error(lambda: analyze_msd(sentinel, COL, frame=bad), 'frame')
    for bad in ('yes', 1, None):
        _value_error(lambda: analyze_msd(sentinel, COL, remove_com=bad), 'remove_com')


def test_nonperiodic_z_keeps_lab_displacement_under_comoving():
    _util.require_numpy()
    import numpy as np
    from lammps_post.analysis import analyze_msd

    f0 = _frame([[1, 1, 3.0, 4.0, 5.0]], (10.0, 10.0, 30.0))
    f1 = _frame(
        [[1, 1, 3.0 * 10.2 / 10.0, 4.0 * 10.2 / 10.0, 5.5]], (10.2, 10.2, 31.0), step=1
    )
    f2 = _frame(
        [[1, 1, 3.0 * 10.4 / 10.0, 4.0 * 10.4 / 10.0, 6.5]], (10.4, 10.4, 32.0), step=2
    )
    out = analyze_msd(
        [f0, f1, f2], COL, dt_fs=1.0, pbc=(True, True, False), frame='comoving'
    )
    np.testing.assert_allclose(out['msd'], [0.0, 0.25, 2.25], rtol=1e-12, atol=1e-12)
    assert out['msd_convention']['reference_lengths'][2] is None
    assert out['msd_convention']['reference_lengths'][0] == 10.0


def test_id_tracking_with_type_swaps_holds_under_new_options():
    _util.require_numpy()
    import numpy as np
    from lammps_post.analysis import analyze_msd

    f0 = _frame([[1, 1, 2.0, 2.0, 2.0], [2, 2, 6.0, 6.0, 6.0]])
    f1 = _frame([[2, 1, 6.0, 6.2, 6.0], [1, 2, 2.4, 2.0, 2.0]], step=10)
    masses = {1: 1.0, 2: 3.0}
    out = analyze_msd(
        [f0, f1],
        COL,
        dt_fs=1.0,
        pbc=PBC3,
        frame='comoving',
        remove_com=True,
        masses=masses,
    )
    np.testing.assert_allclose(out['msd'], [0.0, 0.0625], rtol=1e-12)
    only = analyze_msd(
        [f0, f1],
        COL,
        species_type=1,
        dt_fs=1.0,
        pbc=PBC3,
        frame='comoving',
        remove_com=True,
        masses=masses,
    )
    np.testing.assert_allclose(only['msd'], [0.0, 0.1125], rtol=1e-12)


def test_remove_com_missing_atom_raises_even_when_unselected():
    _util.require_numpy()
    from lammps_post.analysis import analyze_msd

    f0 = _frame([[1, 1, 2.0, 2.0, 2.0], [2, 2, 6.0, 6.0, 6.0]])
    f1 = _frame([[1, 1, 2.1, 2.0, 2.0]], step=1)
    _value_error(
        lambda: analyze_msd(
            [f0, f1],
            COL,
            species_type=1,
            dt_fs=1.0,
            pbc=PBC3,
            remove_com=True,
            masses={1: 1.0, 2: 1.0},
        ),
        'missing',
    )


def test_default_result_records_lab_convention_and_values_are_unchanged():
    _util.require_numpy()
    import numpy as np
    from lammps_post.analysis import analyze_msd

    _fractions, _sizes, frames = _static_lattice()
    default = analyze_msd(frames, COL, dt_fs=1.0, pbc=PBC3)
    explicit = analyze_msd(
        frames, COL, dt_fs=1.0, pbc=PBC3, frame='lab', remove_com=False
    )
    assert default['msd_convention'] == {
        'frame': 'lab',
        'remove_com': False,
        'reference_lengths': None,
    }
    np.testing.assert_array_equal(default['msd'], explicit['msd'])
    comoving = analyze_msd(frames, COL, dt_fs=1.0, pbc=PBC3, frame='comoving')
    assert comoving['msd_convention']['reference_lengths'] == (10.0, 10.0, 10.0)


def test_constant_triclinic_cell_comoving_equals_lab():
    _util.require_numpy()
    import numpy as np
    from lammps_post.analysis import analyze_msd

    box = np.array([[0.0, 10.0], [0.0, 10.0], [0.0, 10.0]])
    tilt = dict(tilt=(1.0, 0.0, 0.0), triclinic=True)
    rows0 = [[1, 1, 2.0, 2.0, 2.0]]
    rows1 = [[1, 1, 2.3, 2.1, 2.0]]
    f0 = dict(_frame(rows0), box=box, **tilt)
    f1 = dict(_frame(rows1, step=1), box=box, **tilt)
    try:
        lab = analyze_msd([f0, f1], COL, dt_fs=1.0, pbc=PBC3)
    except ValueError:
        _value_error(
            lambda: analyze_msd([f0, f1], COL, dt_fs=1.0, pbc=PBC3, frame='comoving')
        )
        return
    comoving = analyze_msd([f0, f1], COL, dt_fs=1.0, pbc=PBC3, frame='comoving')
    np.testing.assert_allclose(comoving['msd'], lab['msd'], atol=1e-12)


def _shell_with(frames, masses=None):
    from test_species_selection import _shell

    shell = _shell(frames, labels={1: 'Fe', 2: 'O'}, ff='ace')
    shell.state.data_masses = masses
    return shell


def test_shell_option_selects_convention_and_records_it():
    _util.require_numpy()
    import numpy as np

    _fractions, _sizes, frames = _static_lattice()
    shell = _shell_with(frames)
    _quiet(lambda: shell._analyze_msd(['--species', 'Fe'], _batch=True))
    default = shell.state.cache['msd_Fe']
    assert default['msd'][-1] > 0
    assert default['msd_convention']['frame'] == 'lab'
    _quiet(
        lambda: shell._analyze_msd(
            ['--species', 'Fe', '--frame', 'comoving'], _batch=True
        )
    )
    np.testing.assert_allclose(shell.state.cache['msd_Fe']['msd'], 0.0, atol=1e-12)
    assert shell.state.cache['msd_Fe']['msd_convention']['frame'] == 'comoving'
    shell.state.data_masses = {1: 1.0}
    _quiet(
        lambda: shell._analyze_msd(['--frame', 'comoving', '--remove-com'], _batch=True)
    )
    assert shell.state.cache['msd_Fe']['msd_convention']['frame'] == 'comoving'


def test_shell_remove_com_uses_data_masses_and_rejects_missing_ones():
    _util.require_numpy()
    import numpy as np

    d = np.array([0.3, -0.2, 0.1])
    base = np.array([[1.0, 1.0, 1.0], [4.0, 5.0, 6.0]])
    f0 = _frame([[i + 1, i + 1, *base[i]] for i in range(2)])
    f1 = _frame([[i + 1, i + 1, *(base[i] + d)] for i in range(2)], step=10)
    shell = _shell_with([f0, f1], masses=None)
    shell.state.cache['msd_Fe'] = {'msd': 'stale'}
    _value_error(
        lambda: _quiet(lambda: shell._analyze_msd(['--remove-com'], _batch=True)),
        'mass',
    )
    assert 'msd_Fe' not in shell.state.cache
    shell.state.data_masses = {1: 55.85}
    _value_error(
        lambda: _quiet(lambda: shell._analyze_msd(['--remove-com'], _batch=True)),
        'mass',
        '2',
    )
    shell.state.data_masses = {1: 55.85, 2: 16.0}
    _quiet(lambda: shell._analyze_msd(['--remove-com'], _batch=True))
    np.testing.assert_allclose(shell.state.cache['msd_Fe']['msd'], 0.0, atol=1e-12)
    assert shell.state.cache['msd_Fe']['msd_convention']['remove_com'] is True


def test_shell_rejects_bad_frame_values_and_unknown_options():
    _util.require_numpy()
    _fractions, _sizes, frames = _static_lattice()
    shell = _shell_with(frames)
    shell.state.cache['msd_Fe'] = {'msd': 'stale'}
    for opts in (
        ['--frame'],
        ['--frame', 'affine'],
        ['--frame', 'comoving', '--frame', 'lab'],
        ['--remove-com', '--remove-com'],
        ['--bogus'],
    ):
        _value_error(lambda: _quiet(lambda: shell._analyze_msd(opts, _batch=True)))
        assert 'msd_Fe' not in shell.state.cache
        shell.state.cache['msd_Fe'] = {'msd': 'stale'}


def test_shell_command_line_passes_options_through_analyze():
    _util.require_numpy()
    _fractions, _sizes, frames = _static_lattice()
    shell = _shell_with(frames)
    shell.noninteractive = True
    _quiet(lambda: shell.do_analyze('msd --species Fe --frame comoving'))
    assert shell.state.cache['msd_Fe']['msd_convention']['frame'] == 'comoving'


def test_exports_and_plot_title_carry_the_convention():
    _util.require_numpy()
    import numpy as np
    from lammps_post.analysis import describe_msd_convention

    _fractions, _sizes, frames = _static_lattice()
    shell = _shell_with(frames)
    shell.state.data_masses = {1: 1.0}
    _quiet(
        lambda: shell._analyze_msd(
            ['--species', 'Fe', '--frame', 'comoving', '--remove-com'], _batch=True
        )
    )
    data = shell.state.cache['msd_Fe']
    line = f"msd_convention: {describe_msd_convention(data['msd_convention'])}"
    assert 'comoving' in line and 'COM' in line, line
    assert line in shell._export_header_lines(data)
    with tempfile.TemporaryDirectory(prefix='lk-msd-') as temp:
        shell.state.output_dir = temp
        summary = Path(temp) / 'summary.txt'
        _quiet(lambda: shell.onecmd(f'export summary {summary}'))
        assert f'  {line}' in summary.read_text(encoding='utf-8')
        if _util.have_module('pandas'):
            csv = Path(temp) / 'msd.csv'
            _quiet(lambda: shell.onecmd(f'export csv msd_Fe {csv}'))
            assert f'# {line}' in csv.read_text(encoding='utf-8').splitlines()[:3]
            tex = Path(temp) / 'msd.tex'
            _quiet(lambda: shell.onecmd(f'export latex msd_Fe {tex}'))
            assert f'% {line}' in tex.read_text(encoding='utf-8').splitlines()[:3]
    base = {'time': np.array([0.0, 1.0]), 'msd': np.array([0.0, 1.0])}
    with _fake_backend() as (plotting, axes, paths):
        plotting.plot_msd(
            dict(base, msd_convention=data['msd_convention']), 'Fe', 'out'
        )
    title = axes.properties['title']
    assert 'comoving' in title and 'COM' in title, title
    with _fake_backend() as (plotting, axes, paths):
        plotting.plot_msd(
            dict(
                base,
                msd_convention={
                    'frame': 'lab',
                    'remove_com': False,
                    'reference_lengths': None,
                },
            ),
            'Fe',
            'out',
        )
    assert axes.properties['title'] == 'Mean Square Displacement — Fe'
    with _fake_backend() as (plotting, axes, paths):
        plotting.plot_msd(base, 'Fe', 'out')
    assert axes.properties['title'] == 'Mean Square Displacement — Fe'
