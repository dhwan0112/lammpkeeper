import contextlib
import importlib.util
import io
import os
import tempfile

import _util
from test_audit_verifier import _run_verifier
from test_verify_refs import _good_spec, _refdir

SCRIPT = os.path.join(
    _util.REPO_ROOT, '.claude', 'skills', 'verify', 'scripts', 'verify_refs.py'
)


def _load():
    spec = importlib.util.spec_from_file_location('verify_refs_native', SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@contextlib.contextmanager
def _parser_state(native, disabled):
    import lammpkeeper.post.parsers as parsers

    saved_native = parsers._native
    saved_env = os.environ.get('LKPR_NO_NATIVE')
    parsers._native = native
    if disabled:
        os.environ['LKPR_NO_NATIVE'] = '1'
    else:
        os.environ.pop('LKPR_NO_NATIVE', None)
    try:
        yield
    finally:
        parsers._native = saved_native
        if saved_env is None:
            os.environ.pop('LKPR_NO_NATIVE', None)
        else:
            os.environ['LKPR_NO_NATIVE'] = saved_env


def _native_line(report):
    lines = [x for x in report.splitlines() if x.strip().startswith('native parser:')]
    assert len(lines) == 1, report
    return lines[0].strip()


def test_doctor_reports_native_parser_available():
    _util.require_numpy()
    mod = _load()
    with _parser_state(object(), False):
        _, report = mod.doctor()
    line = _native_line(report)
    assert 'available' in line and 'not available' not in line, line
    assert 'native path' in line and 'NumPy' not in line, line


def test_doctor_reports_native_parser_not_built():
    _util.require_numpy()
    mod = _load()
    with _parser_state(None, False):
        _, report = mod.doctor()
    line = _native_line(report)
    assert 'not available' in line and 'NumPy' in line, line


def test_doctor_reports_native_parser_disabled_by_environment():
    _util.require_numpy()
    mod = _load()
    with _parser_state(None, True):
        _, report = mod.doctor()
    line = _native_line(report)
    assert 'LKPR_NO_NATIVE' in line and 'NumPy' in line, line


def test_doctor_txt_in_the_evidence_directory_has_the_native_line():
    _util.require_numpy()
    mod = _load()
    with tempfile.TemporaryDirectory() as root:
        with _refdir(
            mod, {'fake-check.json': _good_spec()}, {'fake-check': lambda: {'a': 1.0}}
        ):
            with _parser_state(None, False):
                with contextlib.redirect_stdout(io.StringIO()):
                    mod.main(['--only', 'fake-check', '--evidence-dir', root])
        (name,) = os.listdir(root)
        with open(os.path.join(root, name, 'doctor.txt')) as fh:
            text = fh.read()
    assert 'not available' in _native_line(text), text


def test_verify_sh_fails_when_the_fixture_is_missing():
    details = {}
    code, summary = _run_verifier(
        'ok', mode='quick', details=details, with_fixture=False
    )
    assert code != 0, (code, summary)
    assert 'FAIL post' in summary and 'fixture missing' in summary, summary
    assert 'SKIP post' not in summary, summary
    assert 'FAIL post' in details['stdout'], details['stdout']


def test_verify_sh_still_passes_post_when_the_fixture_exists():
    code, summary = _run_verifier('ok', mode='quick')
    assert code == 0, summary
    assert 'PASS post' in summary and 'fixture missing' not in summary, summary
