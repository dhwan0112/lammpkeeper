import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest import mock

from _util import require_numpy


def _dump(tag):
    rows = ['1 1 5 -5 3', '2 2 6 -4 %s' % tag]
    lines = [
        'ITEM: TIMESTEP',
        '0',
        'ITEM: NUMBER OF ATOMS',
        '2',
        'ITEM: BOX BOUNDS pp pp pp',
        '0 10',
        '0 10',
        '0 10',
        'ITEM: ATOMS id type x y z',
        *rows,
    ]
    return ''.join(line.ljust(60) + '\n' for line in lines)


def _pin_ctime(path, ctime_ns):
    real = os.stat

    def stat(target, *args, **kwargs):
        st = real(target, *args, **kwargs)
        if os.fspath(target) != os.fspath(path):
            return st
        return SimpleNamespace(
            st_dev=st.st_dev,
            st_ino=st.st_ino,
            st_size=st.st_size,
            st_mtime_ns=st.st_mtime_ns,
            st_ctime_ns=ctime_ns,
        )

    return mock.patch('lammps_post.parsers.os.stat', side_effect=stat)


def _rewrite_same_tick(path, text):
    before = os.stat(path)
    with open(path, 'r+b') as handle:
        handle.write(text.encode())
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert os.stat(path).st_mtime_ns == before.st_mtime_ns
    assert os.stat(path).st_size == before.st_size
    return before.st_ctime_ns


def test_same_tick_rewrite_rejects_stale_index():
    require_numpy()
    from lammps_post.parsers import DumpReader

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'racy.dump'
        path.write_text(_dump('3'))
        original = DumpReader(path)
        old_index = original.index()
        ctime = os.stat(path).st_ctime_ns
        _rewrite_same_tick(path, _dump('4'))
        with _pin_ctime(path, ctime):
            fresh = DumpReader(path)
            with mock.patch.object(
                fresh,
                '_parse_block',
                side_effect=AssertionError('atom parsing forbidden'),
            ):
                try:
                    fresh.read_frame(old_index, 0)
                except ValueError as exc:
                    assert 'index source' in str(exc), str(exc)
                else:
                    raise AssertionError('stale index accepted')
            try:
                original._check_source()
            except ValueError as exc:
                assert 'source changed' in str(exc), str(exc)
            else:
                raise AssertionError('same-tick rewrite not detected')
            try:
                original.read_frame(old_index, 0)
            except ValueError as exc:
                assert 'source changed' in str(exc), str(exc)
            else:
                raise AssertionError('same-tick rewrite read through old index')


def test_unchanged_racy_source_is_accepted():
    require_numpy()
    from lammps_post.parsers import DumpReader

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'racy.dump'
        path.write_text(_dump('3'))
        original = DumpReader(path)
        index = original.index()
        original._check_source()
        original.read_frame(index, 0)
        DumpReader(path).read_frame(index, 0)


def test_old_source_never_computes_digest():
    require_numpy()
    from lammps_post.parsers import DumpReader

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'old.dump'
        path.write_text(_dump('3'))
        old = os.stat(path).st_mtime_ns - 3600 * 10**9
        os.utime(path, ns=(old, old))
        with mock.patch(
            'lammps_post.parsers._content_digest',
            side_effect=AssertionError('digest forbidden'),
        ):
            original = DumpReader(path)
            index = original.index()
            original._check_source()
            original.read_frame(index, 0)
            DumpReader(path).read_frame(index, 0)


def _counted():
    from lammps_post import parsers

    return mock.patch(
        'lammps_post.parsers._content_digest', wraps=parsers._content_digest
    )


def _later(path, extra_ns):
    return mock.patch(
        'lammps_post.parsers.time.time_ns',
        return_value=os.stat(path).st_mtime_ns + extra_ns,
    )


def test_racy_signature_upgrades_after_margin_and_stops_hashing():
    require_numpy()
    from lammps_post.parsers import DumpReader, _RACY_MARGIN_NS

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'racy.dump'
        path.write_text(_dump('3'))
        reader = DumpReader(path)
        index = reader.index()
        with _counted() as digest, _later(path, _RACY_MARGIN_NS + 1):
            reader._check_source()
            assert digest.call_count == 1
            for _ in range(5):
                reader._check_source()
                reader._check_stream_source()
            assert digest.call_count == 1
            reader.read_frame(index, 0)
            assert digest.call_count == 1
        assert reader._source_signature[-1] is None


def test_racy_signature_keeps_hashing_inside_margin():
    require_numpy()
    from lammps_post.parsers import DumpReader, _RACY_MARGIN_NS

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'racy.dump'
        path.write_text(_dump('3'))
        reader = DumpReader(path)
        with _counted() as digest, _later(path, _RACY_MARGIN_NS - 1):
            for _ in range(4):
                reader._check_source()
            assert digest.call_count == 4
        assert reader._source_signature[-1] is not None


def test_rewrite_before_upgrade_is_detected_and_upgraded_index_is_accepted():
    require_numpy()
    from lammps_post.parsers import DumpReader, _RACY_MARGIN_NS

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'racy.dump'
        path.write_text(_dump('3'))
        reader = DumpReader(path)
        ctime = os.stat(path).st_ctime_ns
        _rewrite_same_tick(path, _dump('4'))
        with _pin_ctime(path, ctime), _later(path, _RACY_MARGIN_NS + 1):
            for check in (reader._check_source, reader._check_stream_source):
                try:
                    check()
                except ValueError as exc:
                    assert 'source changed' in str(exc), str(exc)
                else:
                    raise AssertionError('rewrite before upgrade not detected')
            assert reader._source_signature[-1] is not None
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'racy.dump'
        path.write_text(_dump('3'))
        reader = DumpReader(path)
        racy_index = reader.index()
        with _later(path, _RACY_MARGIN_NS + 1):
            reader._check_source()
            assert reader._source_signature[-1] is None
            reader.read_frame(racy_index, 0)
            reader.read_frame(reader.index(), 0)
