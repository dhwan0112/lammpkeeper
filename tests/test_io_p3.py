import os
import tempfile

from _util import have_numpy, skip
from test_dump_reader import REAX_ROWS, _frame, _write


def _both_paths(path, **kwargs):
    import numpy as np
    from lammps_post.parsers import DumpReader, LazyFrames

    streamed = list(DumpReader(path, **kwargs))
    lazy = list(LazyFrames(DumpReader(path, **kwargs)))
    assert len(streamed) == len(lazy)
    for a, b in zip(streamed, lazy):
        assert a['timestep'] == b['timestep']
        assert a['natoms'] == b['natoms']
        assert np.array_equal(a['atoms'], b['atoms'])
        assert np.array_equal(a['box'], b['box'])
    return [f['timestep'] for f in streamed]


def _variants():
    one = _frame(0, REAX_ROWS)
    two = _frame(10, REAX_ROWS)
    empty = _frame(20, [])
    return {
        'blank_between': one + '\n' + two,
        'blank_at_eof': one + two + '\n',
        'blank_many': one + '\n\n  \n' + two + '\n \n\n',
        'empty_frame_blank': one + empty + '\n' + two,
    }


def test_blank_lines_agree_between_stream_and_lazy_frames():
    if not have_numpy():
        skip('numpy not installed')
    expected = {
        'blank_between': [0, 10],
        'blank_at_eof': [0, 10],
        'blank_many': [0, 10],
        'empty_frame_blank': [0, 20, 10],
    }
    for name, text in _variants().items():
        path = _write(text)
        try:
            assert _both_paths(path) == expected[name], name
        finally:
            os.remove(path)


def test_blank_lines_agree_without_native_backend():
    if not have_numpy():
        skip('numpy not installed')
    from lammps_post.parsers import DumpReader, LazyFrames

    path = _write(_variants()['blank_between'])
    try:
        reader = DumpReader(path)
        reader._native = None
        assert [f['timestep'] for f in reader] == [0, 10]
        reader = DumpReader(path)
        reader._native = None
        assert [f['timestep'] for f in LazyFrames(reader)] == [0, 10]
    finally:
        os.remove(path)


def test_blank_row_inside_a_frame_fails_on_both_paths():
    if not have_numpy():
        skip('numpy not installed')
    from lammps_post.parsers import DumpReader, LazyFrames

    path = _write(_frame(0, REAX_ROWS).replace('\n2 2', '\n\n2 2'))
    try:
        for make in (
            lambda: list(DumpReader(path)),
            lambda: list(LazyFrames(DumpReader(path))),
        ):
            try:
                make()
            except ValueError as e:
                assert 'atom lines' in str(e), str(e)
            else:
                raise AssertionError('expected ValueError')
    finally:
        os.remove(path)


DATA_HEAD = (
    'LAMMPS data file\n\n2 atoms\n2 atom types\n\n'
    '0.0 10.0 xlo xhi\n0.0 10.0 ylo yhi\n0.0 10.0 zlo zhi\n'
)


def _data_error(text, **kwargs):
    from lammps_post.parsers import parse_data_file

    fd, path = tempfile.mkstemp(suffix='.data')
    with os.fdopen(fd, 'w') as f:
        f.write(text)
    try:
        parse_data_file(path, **kwargs)
    except ValueError as e:
        return path, str(e)
    finally:
        os.remove(path)
    raise AssertionError('expected ValueError')


def test_data_header_errors_name_file_and_line():
    if not have_numpy():
        skip('numpy not installed')
    cases = {
        'x atoms': (DATA_HEAD.replace('2 atoms', 'x atoms'), 3),
        'x atom types': (DATA_HEAD.replace('2 atom types', 'x atom types'), 4),
        'bad xlo': (DATA_HEAD.replace('0.0 10.0 xlo xhi', '0.0 q xlo xhi'), 6),
        'bad zhi': (DATA_HEAD.replace('0.0 10.0 zlo zhi', 'a b zlo zhi'), 8),
    }
    for name, (text, lineno) in cases.items():
        path, message = _data_error(text)
        assert message.startswith(f'{path}:{lineno}:'), (name, message)


def _reaction_type(pair_coeff_elements):
    from lammps_post.parsers import parse_input

    path = _write(
        'units metal\natom_style atomic\npair_style pace\n'
        f'pair_coeff * * pot.yace {pair_coeff_elements}\n'
    )
    try:
        return parse_input(path)['reaction_type']
    finally:
        os.remove(path)


def test_reaction_type_uses_whole_element_symbols():
    if not have_numpy():
        skip('numpy not installed')
    assert _reaction_type('Fe Mn O') == 'Fe-O interaction'
    assert _reaction_type('Fe O') == 'Fe-O interaction'
    assert _reaction_type('Fe Os') == 'unknown'
    assert _reaction_type('Fe Og') == 'unknown'
    assert _reaction_type('Fe Ni') == 'unknown'
    assert _reaction_type('Fe FeO') == 'unknown'


def test_reaction_type_keeps_oxidation_label_for_oxid_stage_text():
    if not have_numpy():
        skip('numpy not installed')
    from lammps_post.parsers import parse_input

    path = _write(
        'units metal\natom_style atomic\npair_style pace\n'
        'pair_coeff * * pot.yace Fe O\nprint "Stage 3 oxidation"\nrun 10\n'
    )
    try:
        assert parse_input(path)['reaction_type'] == 'Fe oxidation (slab + O₂ gas)'
    finally:
        os.remove(path)


def test_changing_timestep_error_names_line_and_values():
    if not have_numpy():
        skip('numpy not installed')
    from lammps_post.parsers import parse_log

    path = _write(
        'units metal\ntimestep 0.0005\nrun 20\n'
        'Step Temp PotEng\n0 300 -10\n20 302 -12\n'
        'Loop time of 1 on 1 procs for 20 steps with 4 atoms\n'
        'timestep 0.001\nrun 20\n'
        'Step Temp PotEng\n20 302 -12\n40 303 -13\n'
        'Loop time of 1 on 1 procs for 20 steps with 4 atoms\n'
    )
    try:
        parse_log(path)
    except ValueError as e:
        message = str(e)
        assert message.startswith(f'{path}:8:'), message
        assert '0.0005' in message and '0.001' in message, message
        assert 'requires separate thermo timelines' in message
    else:
        raise AssertionError('expected ValueError')
    finally:
        os.remove(path)
