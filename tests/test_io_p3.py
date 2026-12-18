import os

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
