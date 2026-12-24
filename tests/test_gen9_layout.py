import importlib
import os
import subprocess
import sys
import tempfile
import warnings

import _util

REPO = _util.REPO_ROOT

POST_MODULES = (
    'analysis',
    'cli',
    'display',
    'parsers',
    'plotting',
    'references',
    'shell',
    'state',
)
PREP_MODULES = ('cli', 'shell', 'display')
DOMAIN_SHIMS = {
    'builders': 'lammpkeeper.domains.fe_oxidation.prep_builders',
    'state': 'lammpkeeper.domains.fe_oxidation.prep_state',
    'templates': 'lammpkeeper.domains.fe_oxidation.prep_templates',
    'writers': 'lammpkeeper.domains.fe_oxidation.prep_writers',
}
NEW_IMPORTS = (
    'lammpkeeper.cli',
    'lammpkeeper.shell',
    'lammpkeeper.prep.cli',
    'lammpkeeper.prep.shell',
    'lammpkeeper.prep.display',
    'lammpkeeper.prep.recipes.generic_md',
    'lammpkeeper.post.cli',
    'lammpkeeper.post.shell',
    'lammpkeeper.post.analysis',
    'lammpkeeper.post.parsers',
    'lammpkeeper.post.plotting',
    'lammpkeeper.post.references',
    'lammpkeeper.post.state',
    'lammpkeeper.post.display',
    'lammpkeeper.domains.fe_oxidation.prep_state',
    'lammpkeeper.domains.fe_oxidation.prep_builders',
    'lammpkeeper.domains.fe_oxidation.prep_writers',
    'lammpkeeper.domains.fe_oxidation.prep_templates',
)


def _run(args, cwd, warning_filter='default'):
    env = dict(
        os.environ,
        HOME=str(cwd),
        LKPR_NO_HISTORY='1',
        PYTHONDONTWRITEBYTECODE='1',
        PYTHONPATH=REPO + os.pathsep + os.environ.get('PYTHONPATH', ''),
    )
    return subprocess.run(
        [sys.executable, '-W', warning_filter] + args,
        cwd=str(cwd),
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=180,
    )


def test_legacy_post_modules_are_the_new_module_objects():
    _util.require_numpy()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', DeprecationWarning)
        for name in POST_MODULES:
            legacy = importlib.import_module(f'lammps_post.{name}')
            new = importlib.import_module(f'lammpkeeper.post.{name}')
            assert legacy is new, name
            assert sys.modules[f'lammps_post.{name}'] is new, name


def test_legacy_prep_modules_are_the_new_module_objects():
    _util.require_numpy()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', DeprecationWarning)
        for name in PREP_MODULES:
            legacy = importlib.import_module(f'lammps_pre.{name}')
            new = importlib.import_module(f'lammpkeeper.prep.{name}')
            assert legacy is new, name
        for name, target in DOMAIN_SHIMS.items():
            legacy = importlib.import_module(f'lammps_pre.{name}')
            assert legacy is importlib.import_module(target), name


def test_legacy_names_import_from_the_old_paths():
    _util.require_numpy()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', DeprecationWarning)
        from lammps_post.cli import main as post_main
        from lammps_post.shell import LammpsPostShell
        from lammps_post.state import SessionState
        from lammps_pre.cli import main as prep_main
        from lammps_pre.shell import LammpsPreShell
        from lammps_pre.state import PreState
    from lammpkeeper.domains.fe_oxidation.prep_state import PreState as new_state
    from lammpkeeper.post.cli import main as new_post_main
    from lammpkeeper.post.shell import LammpsPostShell as new_post_shell
    from lammpkeeper.post.state import SessionState as new_session
    from lammpkeeper.prep.cli import main as new_prep_main
    from lammpkeeper.prep.shell import LammpsPreShell as new_pre_shell

    assert post_main is new_post_main
    assert LammpsPostShell is new_post_shell
    assert SessionState is new_session
    assert prep_main is new_prep_main
    assert LammpsPreShell is new_pre_shell
    assert PreState is new_state


def test_legacy_package_constants_forward_reads_and_writes():
    _util.require_numpy()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', DeprecationWarning)
        import lammps_post
        import lammps_pre
    import lammpkeeper
    import lammpkeeper.post
    from lammpkeeper.domains.fe_oxidation import constants

    assert lammps_post.VERSION == lammpkeeper.VERSION
    assert lammps_pre.VERSION == lammpkeeper.VERSION
    assert lammps_post.WONG_PALETTE is lammpkeeper.post.WONG_PALETTE
    assert lammps_pre.A_FE_BCC == constants.A_FE_BCC == 2.87
    assert (lammps_pre.O2_BOND_LENGTH, lammps_pre.MASS_FE, lammps_pre.MASS_O) == (
        1.21,
        55.845,
        15.999,
    )
    original = lammpkeeper.post.CM_PER_INCH
    try:
        lammps_post.CM_PER_INCH = 99.0
        assert lammpkeeper.post.CM_PER_INCH == 99.0
        assert lammps_post.CM_PER_INCH == 99.0
    finally:
        lammpkeeper.post.CM_PER_INCH = original
    assert lammps_post.CM_PER_INCH == original
    try:
        lammps_post.no_such_name
    except AttributeError as exc:
        assert 'no_such_name' in str(exc)
    else:
        raise AssertionError('unknown attribute did not raise')


def test_monkeypatch_through_the_legacy_path_reaches_the_new_module():
    _util.require_numpy()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', DeprecationWarning)
        import lammps_post.parsers as legacy_parsers
        import lammps_post.shell as legacy_shell
        import lammps_pre.shell as legacy_prep_shell
    import lammpkeeper.post.parsers as parsers
    import lammpkeeper.post.shell as shell
    import lammpkeeper.prep.shell as prep_shell

    sentinel = object()
    for legacy, new, attribute in (
        (legacy_parsers, parsers, '_native'),
        (legacy_shell, shell, 'parse_log'),
        (legacy_prep_shell, prep_shell, 'build_all'),
    ):
        original = getattr(new, attribute)
        try:
            setattr(legacy, attribute, sentinel)
            assert getattr(new, attribute) is sentinel, attribute
        finally:
            setattr(new, attribute, original)
        assert getattr(legacy, attribute) is original, attribute


def test_internal_paths_raise_no_deprecation_warning():
    _util.require_numpy()
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
        code = '; '.join(f'import {name}' for name in NEW_IMPORTS)
        proc = _run(['-c', code], tmp, 'error::DeprecationWarning')
        assert proc.returncode == 0, proc.stderr[-2000:]
        assert 'DeprecationWarning' not in proc.stderr
        proc = _run(
            [
                '-c',
                code
                + '; import sys; print(sorted(m for m in sys.modules if m.startswith(("lammps_pre", "lammps_post"))))',
            ],
            tmp,
        )
        assert proc.stdout.strip() == '[]', proc.stdout


def test_legacy_package_import_warns_once_and_names_the_new_package():
    _util.require_numpy()
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
        for legacy, new in (
            ('lammps_pre', 'lammpkeeper.prep'),
            ('lammps_post', 'lammpkeeper.post'),
        ):
            proc = _run(['-c', f'import {legacy}'], tmp, 'error::DeprecationWarning')
            assert proc.returncode != 0, legacy
            assert 'DeprecationWarning' in proc.stderr, proc.stderr
            assert new in proc.stderr, proc.stderr
            code = (
                'import warnings\n'
                'with warnings.catch_warnings(record=True) as caught:\n'
                '    warnings.simplefilter("always")\n'
                f'    import {legacy}\n'
                f'    import {legacy}.cli\n'
                f'    import {legacy}.shell\n'
                'kinds = [w.category.__name__ for w in caught]\n'
                f'print(kinds, all("{new}" in str(w.message) for w in caught))\n'
            )
            proc = _run(['-c', code], tmp)
            assert proc.returncode == 0, proc.stderr[-2000:]
            assert proc.stdout.strip() == "['DeprecationWarning'] True", proc.stdout


def test_entry_points_keep_working():
    _util.require_numpy()
    from lammpkeeper import VERSION

    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
        legacy = (
            (['-m', 'lammps_pre', '--version'], 'lammps-pre'),
            (['-m', 'lammps_post', '--version'], 'lammps-post'),
        )
        for args, label in legacy:
            proc = _run(args, tmp, 'ignore')
            assert proc.returncode == 0, (args, proc.stderr[-1000:])
            assert proc.stdout.strip() == f'{label} {VERSION}', proc.stdout
        silent = (
            (['-m', 'lammpkeeper.prep', '--version'], 'lammps-pre'),
            (['-m', 'lammpkeeper.post', '--version'], 'lammps-post'),
            ([os.path.join(REPO, 'lammps-pre.py'), '--version'], 'lammps-pre'),
            ([os.path.join(REPO, 'lammps-post.py'), '--version'], 'lammps-post'),
        )
        for args, label in silent:
            proc = _run(args, tmp, 'error::DeprecationWarning')
            assert proc.returncode == 0, (args, proc.stderr[-1000:])
            assert proc.stdout.strip() == f'{label} {VERSION}', proc.stdout
        for sub, label in (('prep', 'lammps-pre'), ('post', 'lammps-post')):
            proc = _run(
                ['-m', 'lammpkeeper', sub, '--version'],
                tmp,
                'error::DeprecationWarning',
            )
            assert proc.returncode == 0, (sub, proc.stderr[-1000:])
            assert proc.stdout.strip() == f'{label} {VERSION}', proc.stdout


def test_pyproject_lists_the_new_and_the_legacy_packages():
    import re

    with open(os.path.join(REPO, 'pyproject.toml'), encoding='utf-8') as fh:
        text = fh.read()
    listed = re.search(r'^packages = \[(.*)\]$', text, re.MULTILINE).group(1)
    names = {item.strip().strip('"') for item in listed.split(',')}
    for name in ('lammpkeeper.post', 'lammpkeeper.prep', 'lammps_pre', 'lammps_post'):
        assert name in names, name
    for directory in (
        'lammpkeeper/post',
        'lammpkeeper/prep',
        'lammps_pre',
        'lammps_post',
    ):
        assert os.path.isfile(os.path.join(REPO, directory, '__init__.py')), directory
