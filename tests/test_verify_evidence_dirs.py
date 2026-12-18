import importlib.util
import os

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


def test_skill_launch_fixes_the_evidence_dir_before_switching_home():
    with open(SKILL) as fh:
        text = fh.read()
    launch = text.split('## Launch', 1)[1].split('## Doctor', 1)[0]
    assert 'LKPR_VERIFY_DIR' in launch, launch
    assert launch.index('LKPR_VERIFY_DIR') < launch.index('LKPR_HOME="$(mktemp'), launch
    assert 'starts no processes' not in text
