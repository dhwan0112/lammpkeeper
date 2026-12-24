import os
import tempfile
import warnings

from _util import have_numpy, skip


def _write(name, text):
    path = os.path.join(tempfile.mkdtemp(), name)
    with open(path, 'w') as f:
        f.write(text)
    return path


def _log(units, timestep):
    return _write(
        'log.lammps',
        f'units {units}\ntimestep {timestep}\nrun 20\n'
        'Step Temp PotEng\n0 300 -10\n10 301 -11\n20 302 -12\n'
        'Loop time of 1 on 1 procs for 20 steps with 4 atoms\n',
    )


def _input(units, timestep):
    return _write(
        'in.test',
        f'units {units}\natom_style atomic\npair_style pace\ntimestep {timestep}\n',
    )


def test_every_call_site_gives_the_same_fs_per_time_unit():
    if not have_numpy():
        skip('numpy not installed')
    from lammpkeeper.io.metadata import derive_dt_fs, fs_per_time_unit
    from lammps_post.parsers import parse_input, parse_log

    for units, scale in (('metal', 1000.0), ('real', 1.0)):
        step = 0.002
        assert fs_per_time_unit(units) == scale
        assert derive_dt_fs(units, step) == (step * scale, None)
        assert parse_log(_log(units, step))['dt_fs'] == step * scale
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            assert parse_input(_input(units, step))['dt_fs'] == step * scale


def test_unsupported_units_are_rejected_at_every_call_site():
    if not have_numpy():
        skip('numpy not installed')
    from lammpkeeper.io.metadata import derive_dt_fs, fs_per_time_unit
    from lammps_post.parsers import parse_input, parse_log

    try:
        fs_per_time_unit('lj')
    except ValueError as e:
        assert "'lj'" in str(e)
    else:
        raise AssertionError('expected ValueError')
    value, reason = derive_dt_fs('lj', 0.005)
    assert value is None and 'no supported femtosecond conversion' in reason
    try:
        parse_log(_log('lj', 0.005))
    except ValueError as e:
        assert 'unsupported units style' in str(e)
    else:
        raise AssertionError('expected ValueError')
    try:
        parse_input(_input('lj', 0.005))
    except ValueError as e:
        assert 'unsupported units style' in str(e)
    else:
        raise AssertionError('expected ValueError')
