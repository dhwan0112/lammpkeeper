import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

import _util
from test_execution_contract import _execute, _log, _request


def test_symlink_loop_resolve_runtimeerror_is_io_error_not_internal_error():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'loop.log'
        _log(path)

        def looped(self, strict=False):
            raise RuntimeError(f'Symlink loop from {str(self)!r}')

        with patch('pathlib.Path.resolve', looped):
            response = _execute(_request(path))
    assert response['error']['code'] == 'io_error', response


def test_real_symlink_loop_is_io_error():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / 'a.log', Path(tmp) / 'b.log'
        a.symlink_to(b)
        b.symlink_to(a)
        response = _execute(_request(a))
    assert response['error']['code'] == 'io_error', response


def test_character_device_log_is_refused_before_any_read():
    _util.require_numpy()
    if not os.path.exists('/dev/zero'):
        _util.skip('no /dev/zero')
    with patch('lammps_post.parsers.parse_log') as parse:
        response = _execute(_request('/dev/zero'))
    assert not parse.called, 'parse_log opened a non-regular input'
    assert response['error']['code'] == 'io_error', response
    assert 'regular file' in response['error']['message'], response


def test_regular_file_through_a_symlink_still_succeeds():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        real = Path(tmp) / 'real.log'
        link = Path(tmp) / 'link.log'
        _log(real)
        link.symlink_to(real)
        response = _execute(_request(link))
    assert response['status'] == 'succeeded', json.dumps(response)[:300]


def test_keyboard_interrupt_during_parse_propagates_even_if_file_changed():
    _util.require_numpy()
    from lammpkeeper.application import summarize_thermo_file

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'changing.log'
        _log(path)

        def interrupted(source):
            with path.open('a') as stream:
                stream.write('\n# changed\n')
            raise KeyboardInterrupt()

        with patch('lammps_post.parsers.parse_log', side_effect=interrupted):
            try:
                summarize_thermo_file(path)
            except KeyboardInterrupt:
                return
            except BaseException as exc:
                raise AssertionError(
                    f'interrupt became {type(exc).__name__}: {exc}'
                ) from exc
        raise AssertionError('KeyboardInterrupt was swallowed')
