import contextlib
import datetime
import importlib.util
import io
import os
import re
import tempfile
from types import SimpleNamespace

import _util

SCRIPT = os.path.join(
    _util.REPO_ROOT, '.claude', 'skills', 'verify', 'scripts', 'verify_refs.py'
)
SKILL = os.path.join(_util.REPO_ROOT, '.claude', 'skills', 'verify', 'SKILL.md')


def _load():
    spec = importlib.util.spec_from_file_location('verify_refs_evid', SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_twice_same_second(compute, git=None):
    from test_verify_refs import _good_spec, _refdir

    mod = _load()
    if git is not None:
        mod._git = git
    frozen = datetime.datetime(2026, 12, 18, 12, 0, 0)

    class Clock(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return frozen

    mod._dt = SimpleNamespace(datetime=Clock)
    outputs = []
    with tempfile.TemporaryDirectory() as root:
        with _refdir(mod, {'fake-check.json': _good_spec()}, compute=compute):
            for _ in range(2):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    mod.main(['--only', 'fake-check', '--evidence-dir', root])
                outputs.append(out.getvalue())
        listing = sorted(os.listdir(root))
        summaries = {
            name: open(os.path.join(root, name, 'summary.txt')).read()
            for name in listing
        }
    return listing, outputs, summaries


def test_same_second_runs_get_distinct_evidence_directories():
    _util.require_numpy()
    listing, outputs, _ = _run_twice_same_second({'fake-check': lambda: {'a': 1.0}})
    assert len(listing) == 2, listing
    assert all(re.fullmatch(r'20261218T120000(-\d+)?-.+-refs', n) for n in listing), (
        listing
    )
    printed = [re.search(r'^evidence: (.+)$', o, re.M).group(1) for o in outputs]
    assert len(set(printed)) == 2, printed
    assert {os.path.basename(p) for p in printed} == set(listing), (printed, listing)


def test_evidence_directory_outside_git_is_named_nogit():
    _util.require_numpy()
    for answer in ('', '<git unavailable: [Errno 2] No such file>'):
        listing, outputs, _ = _run_twice_same_second(
            {'fake-check': lambda: {'a': 1.0}}, git=lambda *args, a=answer: a
        )
        assert listing == [
            '20261218T120000-2-nogit-refs',
            '20261218T120000-nogit-refs',
        ], (answer, listing)


def test_error_summary_line_carries_the_exception_reason_not_the_traceback_header():
    _util.require_numpy()

    def boom():
        raise ValueError('sentinel boom')

    _, _, summaries = _run_twice_same_second({'fake-check': boom})
    text = next(iter(summaries.values()))
    assert 'ValueError: sentinel boom' in text, text
    assert 'Traceback (most recent call last):' not in text, text


def test_skill_launch_fixes_the_evidence_dir_before_switching_home():
    with open(SKILL) as fh:
        text = fh.read()
    launch = text.split('## Launch', 1)[1].split('## Doctor', 1)[0]
    assert 'LKPR_VERIFY_DIR' in launch, launch
    assert launch.index('LKPR_VERIFY_DIR') < launch.index('LKPR_HOME="$(mktemp'), launch
    assert 'starts no processes' not in text
