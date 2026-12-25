import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types

import _util

from lammpkeeper import sites
from lammpkeeper.sites import SiteError, SiteProfile
from lammpkeeper.sites import registry as site_registry
from lammpkeeper.sites import schema

ROOT = _util.REPO_ROOT
BUILTIN_DIR = os.path.join(ROOT, 'lammpkeeper', 'sites', 'builtin')
BUILTIN_NAMES = ['local', 'nus-pbs', 'slurm-generic']
GENERIC_ENTRY = {
    'schema_version': 1,
    'name': 'xy_lj',
    'family': 'generic',
    'label': 'XY LJ',
    'short_name': 'xy',
    'units': 'metal',
    'atom_style': 'atomic',
    'types': [{'type': 1, 'label': 'X', 'slot': 'X', 'mass_amu': 10.0}],
    'pair_style': 'lj/cut 6.0',
    'pair_coeff': ['1 1 0.01 3.0'],
    'timestep_fs': 2.0,
    'thermostat_damping': {'expr': '50.0*${dt}', 'fs': 100.0},
    'cutoff_angstrom': 6.0,
}


def _nus():
    return sites.get('nus-pbs').to_dict()


def _raises(data, *needles, source='<t>'):
    try:
        SiteProfile(data, source)
    except SiteError as exc:
        text = str(exc)
        for needle in needles:
            assert needle in text, (needle, text)
        assert text.startswith(f'{source}: '), text
        return text
    raise AssertionError(f'no SiteError for {json.dumps(data)[:200]}')


def _mutated(change, base=None):
    data = copy.deepcopy(_nus() if base is None else base)
    change(data)
    return data


def _write(directory, name, data):
    path = os.path.join(directory, name)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(data if isinstance(data, str) else json.dumps(data))
    return path


def test_builtin_profiles_load_by_name():
    assert sites.names() == BUILTIN_NAMES
    for name in BUILTIN_NAMES:
        profile = sites.get(name)
        assert profile.name == name
        assert profile.source == f'builtin:{name}.json'
    assert sites.get('NUS-PBS') is sites.get('nus-pbs')
    assert sites.DEFAULT_SITE == 'nus-pbs'


def test_unknown_name_lists_known_names():
    try:
        sites.get('pbs')
    except SiteError as exc:
        assert 'local, nus-pbs, slurm-generic' in str(exc), str(exc)
    else:
        raise AssertionError('no SiteError')


def test_nus_pbs_holds_todays_prestate_site_values():
    from lammpkeeper.domains.fe_oxidation.prep_state import PreState

    profile = sites.get('nus-pbs')
    state = PreState()
    assert profile.queue == state.queue == 'colo-chmlu'
    assert profile.modules['load'] == state.modules
    assert profile.lammps == {'path': state.lammps_bin}
    assert profile.kind == 'pbs' and profile.directive == '#PBS'
    assert profile.checks == 'legacy'
    assert profile.scratch_default == '/hpctmp/$USER/$JOBID'
    assert profile.launcher == ('mpirun', '-np', '"$NPROCS"')
    assert profile.nprocs == {'nodefile': 'PBS_NODEFILE', 'count_var': 'NCPUS'}


def test_nus_pbs_fallbacks_equal_the_prestate_resolver_literals():
    from lammpkeeper import forcefields
    from lammpkeeper.domains.fe_oxidation.prep_state import PreState

    state = PreState()
    state.set_ff_entry(forcefields.load_text(json.dumps(GENERIC_ENTRY), '<xy>'))
    fallbacks = sites.get('nus-pbs').resource_fallbacks
    assert fallbacks == {
        'ncpus': state.get_ncpus(),
        'memory_gb': state.get_memory_gb(),
        'walltime_hr': state.get_walltime_hr(),
    }
    assert fallbacks == {'ncpus': 24, 'memory_gb': 48, 'walltime_hr': 72}


def test_new_profiles_hold_the_adr_values():
    slurm = sites.get('slurm-generic')
    local = sites.get('local')
    assert slurm.kind == 'slurm' and slurm.directive == '#SBATCH'
    assert ('#SBATCH --partition=@queue@', 'queue') in slurm.header
    assert slurm.nprocs == {'nodefile': None, 'count_var': 'SLURM_NTASKS'}
    assert (slurm.submit_dir_var, slurm.job_id_var) == (
        'SLURM_SUBMIT_DIR',
        'SLURM_JOB_ID',
    )
    assert 'not run on a real Slurm cluster' in slurm.description
    assert 'checked with bash -n, shellcheck and stubs only' in slurm.description
    assert local.kind == 'none' and local.directive is None and local.header == ()
    assert (local.submit_dir_var, local.job_id_var) == (None, None)
    assert local.nprocs == {'nodefile': None, 'count_var': 'LKPR_NPROCS'}
    for profile in (slurm, local):
        assert profile.queue is None and profile.modules is None
        assert profile.lammps == {'command': 'lmp'}
        assert profile.checks == 'strict'
        assert profile.scratch_default == '$CurrDir/.lkpr-scratch/$JOBID'
        assert profile.environment == [
            {'name': 'OMP_NUM_THREADS', 'value': '1', 'quote': False}
        ]
        assert profile.resource_fallbacks == {
            'ncpus': 1,
            'memory_gb': 4,
            'walltime_hr': 1,
        }


def test_unknown_and_missing_keys_are_errors():
    _raises(_mutated(lambda d: d.update(extra=1)), 'profile', "unknown keys ['extra']")
    _raises(_mutated(lambda d: d.pop('checks')), "missing keys ['checks']")
    _raises(
        _mutated(lambda d: d['scheduler'].update(shell='x')),
        'scheduler',
        "unknown keys ['shell']",
    )
    _raises(
        _mutated(lambda d: d['scheduler']['nprocs'].update(command='x')),
        'scheduler.nprocs',
    )
    _raises(_mutated(lambda d: d['modules'].pop('verify')), 'modules', 'verify')
    _raises(
        _mutated(lambda d: d['environment'][0].update(prepend=['/x'])),
        'environment[0]',
        'unknown keys',
    )
    _raises(
        _mutated(lambda d: d['resource_fallbacks'].update(gpus=1)),
        'resource_fallbacks',
    )
    _raises(
        _mutated(
            lambda d: d['scheduler']['header'].append(
                {'text': '#PBS -V', 'if': 'queue', 'else': '#PBS -V'}
            )
        ),
        'scheduler.header[6]',
    )
    _raises([], 'must be an object')


def test_schema_version_and_closed_choices():
    for bad in (2, True, '1', None, 1.0):
        _raises(_mutated(lambda d: d.update(schema_version=bad)), 'schema_version')
    for bad in ('lsf', 'PBS', None, [], {}, ['pbs']):
        _raises(
            _mutated(lambda d: d['scheduler'].update(kind=bad)),
            'scheduler.kind',
            'is not one of',
        )
    _raises(_mutated(lambda d: d.update(checks='loose')), 'checks')
    _raises(
        _mutated(
            lambda d: d['scheduler']['header'].append({'text': '#PBS -V', 'if': 'x'})
        ),
        'scheduler.header[6].if',
    )
    for bad in (0, -1, True, 1.5, '24'):
        _raises(
            _mutated(lambda d: d['resource_fallbacks'].update(ncpus=bad)),
            'resource_fallbacks.ncpus',
        )
    for key in ('purge', 'verify'):
        _raises(_mutated(lambda d: d['modules'].update({key: 'yes'})), f'modules.{key}')
    _raises(
        _mutated(lambda d: d['environment'][0].update(quote=1)),
        'environment[0].quote',
    )
    _raises(_mutated(lambda d: d.update(description='  ')), 'description')


def test_json_level_errors():
    for text, needle in (
        ('{"name": "a", "name": "b"}', "duplicate key 'name'"),
        ('{"schema_version": NaN}', 'NaN is not valid JSON'),
        ('{"schema_version": Infinity}', 'Infinity is not valid JSON'),
        ('{"schema_version": -Infinity}', '-Infinity is not valid JSON'),
        ('{oops', 'invalid JSON'),
    ):
        try:
            sites.load_text(text, 'user.json')
        except SiteError as exc:
            assert needle in str(exc) and str(exc).startswith('user.json: '), str(exc)
        else:
            raise AssertionError(text)
    nested = json.dumps(_nus()).replace(
        '"purge": true', '"purge": true, "purge": false'
    )
    try:
        sites.load_text(nested, 'user.json')
    except SiteError as exc:
        assert "duplicate key 'purge'" in str(exc), str(exc)
    else:
        raise AssertionError('nested duplicate accepted')


def test_header_placeholders_are_a_closed_set():
    assert schema.header_placeholders('#PBS -N @job_name@ @@x') == ['job_name']
    for line, needle in (
        ('#PBS -N @name@', 'unknown placeholder @name@'),
        ('#PBS -N @job_name', 'unterminated placeholder'),
        ('#PBS -l mem=@MEMORY_GB@gb', 'unknown placeholder @MEMORY_GB@'),
    ):
        _raises(
            _mutated(lambda d: d['scheduler']['header'].append(line)),
            'scheduler.header[6]',
            needle,
        )
    _raises(
        _mutated(
            lambda d: d['scheduler']['header'].append(
                {'text': '#PBS -q @nope@', 'if': 'queue'}
            )
        ),
        'scheduler.header[6].text',
        'unknown placeholder @nope@',
    )


def test_header_lines_need_the_directive_and_a_safe_character_set():
    for line in ('#SBATCH --nodes=1', '#PBS', '#PBS-j oe', ' #PBS -j oe', 'echo hi'):
        _raises(
            _mutated(lambda d: d['scheduler']['header'].append(line)),
            'scheduler.header[6]',
            "does not start with '#PBS'",
        )
    for line in (
        '#PBS -N $USER',
        '#PBS -N `id`',
        '#PBS -N a\\b',
        '#PBS -N a\tb',
        '#PBS -N café',
    ):
        _raises(
            _mutated(lambda d: d['scheduler']['header'].append(line)),
            'scheduler.header[6]',
            'printable ASCII',
        )
    _raises(
        _mutated(lambda d: d['scheduler']['header'].append(3)),
        'scheduler.header[6]',
        'must be a string',
    )
    local = sites.get('local').to_dict()
    _raises(
        _mutated(lambda d: d['scheduler'].update(header=['#X -y']), local),
        'scheduler.header',
        "must be empty for kind 'none'",
    )
    slurm = sites.get('slurm-generic').to_dict()
    _raises(
        _mutated(lambda d: d['scheduler']['header'].append('#PBS -j oe'), slurm),
        "does not start with '#SBATCH'",
    )


def test_values_outside_their_character_set_are_errors_quoted_or_not():
    bad_values = (
        '/opt/x;rm -rf /',
        '/opt/x y',
        '/opt/"x"',
        "/opt/'x'",
        '/opt/`id`',
        '/opt/$(id)',
        '/opt/x|y',
        '/opt/x&y',
        '/opt/x\\y',
        '/opt/${x',
        '/opt/$1',
        '/opt/$$',
        '',
    )
    for quote in (True, False):
        for value in bad_values:
            _raises(
                _mutated(
                    lambda d: d['environment'].append(
                        {'name': 'X', 'value': value, 'quote': quote}
                    )
                ),
                'environment[6].value',
                'allowed character set',
            )
    for value in bad_values:
        _raises(
            _mutated(
                lambda d: d['environment'].append({'name': 'X', 'prepend': [value]})
            ),
            'environment[6].prepend[0]',
        )
        _raises(_mutated(lambda d: d.update(lammps={'path': value})), 'lammps.path')
        _raises(_mutated(lambda d: d.update(scratch_default=value)), 'scratch_default')
    good = _mutated(
        lambda d: d['environment'].append(
            {'name': 'X', 'value': '${HOME}/a:$PATH,b=c@d%e+f', 'quote': True}
        )
    )
    assert SiteProfile(good).environment[-1]['value'] == '${HOME}/a:$PATH,b=c@d%e+f'
    _raises(
        _mutated(lambda d: d['environment'].append({'name': 'X', 'prepend': []})),
        'environment[6].prepend',
        'nonempty',
    )


def test_closed_forms_for_names_modules_queue_scratch_and_lammps():
    for bad in ('lower', '1X', 'A-B', '', None):
        _raises(
            _mutated(
                lambda d: d['environment'].append(
                    {'name': bad, 'value': '1', 'quote': False}
                )
            ),
            'environment[6].name',
        )
    for key in ('submit_dir_var', 'job_id_var'):
        for bad in ('pbs_jobid', 'PBS JOBID', '$PBS_JOBID', ''):
            _raises(
                _mutated(lambda d: d['scheduler'].update({key: bad})),
                f'scheduler.{key}',
            )
    for bad in ('gcc 9', 'gcc;x', '', 9):
        _raises(_mutated(lambda d: d['modules'].update(load=[bad])), 'modules.load[0]')
    _raises(
        _mutated(lambda d: d['modules'].update(load=[])), 'modules.load', 'nonempty'
    )
    for bad in ('etc/modules.sh', '/etc/mod ules.sh', '/etc/$X'):
        _raises(_mutated(lambda d: d['modules'].update(init=bad)), 'modules.init')
    for bad in ('colo chmlu', 'q;x', '', 3):
        _raises(_mutated(lambda d: d.update(queue=bad)), 'queue')
    for bad in ('hpctmp/$USER', '$HOME/x', 'CurrDir/x', '$CurrDirX/y'):
        _raises(
            _mutated(lambda d: d.update(scratch_default=bad)),
            'scratch_default',
            'must start with',
        )
    for bad in (
        {},
        {'path': '/a', 'command': 'lmp'},
        {'binary': '/a'},
        '/a',
    ):
        _raises(_mutated(lambda d: d.update(lammps=bad)), 'lammps')
    strict = sites.get('local').to_dict()
    assert strict['checks'] == 'strict'
    for bad in ('lmp mpi', '/usr/bin/lmp', 'lmp);id;(', 'lmp;id', '$(id)', '', 3):
        _raises(
            _mutated(lambda d: d.update(lammps={'command': bad}), strict),
            'lammps.command',
            'is not a name',
        )
    for good in ('lmp', 'lmp_mpi', 'lmp-2Aug2023', 'lmp.serial'):
        changed = _mutated(lambda d: d.update(lammps={'command': good}), strict)
        assert SiteProfile(changed).lammps == {'command': good}
    _raises(
        _mutated(lambda d: d.update(lammps={'command': 'lmp'})),
        'lammps',
        'checks "legacy" needs',
    )


def test_launcher_words_and_nprocs_fields_keep_their_forms():
    for bad in (
        [],
        'mpirun -np 4',
        ['"$NPROCS"', 'mpirun'],
        ['mpirun', '-np', '$NPROCS'],
        ['mpirun', '-np', '"$NCPUS"'],
        ['mpirun', '-np', '4;', 'id'],
        ['mpirun', '--bind-to core x'],
        ['mpirun', '$(id)'],
        ['mpi run'],
    ):
        _raises(_mutated(lambda d: d.update(launcher=bad)), 'launcher')
    ok = _mutated(
        lambda d: d.update(launcher=['srun', '--mpi=pmix', '-n', '"$NPROCS"'])
    )
    assert SiteProfile(ok).launcher == ('srun', '--mpi=pmix', '-n', '"$NPROCS"')
    for field, bad in (
        ('nodefile', 'pbs_nodefile'),
        ('nodefile', '$PBS_NODEFILE'),
        ('nodefile', 'wc -l'),
        ('count_var', None),
        ('count_var', 'NCPUS:-4'),
        ('count_var', ''),
    ):
        _raises(
            _mutated(lambda d: d['scheduler']['nprocs'].update({field: bad})),
            f'scheduler.nprocs.{field}',
        )


def test_bad_profile_names():
    for bad in ('NUS-PBS', '-pbs', '_pbs', 'nus pbs', 'nus.pbs', '', 3, None):
        _raises(_mutated(lambda d: d.update(name=bad)), 'name')
    for good in ('a', 'my-site_2', '0site'):
        assert SiteProfile(_mutated(lambda d: d.update(name=good))).name == good


def test_user_profiles_cannot_shadow_builtins_or_each_other():
    with tempfile.TemporaryDirectory() as tmp:
        clash = _write(tmp, 'clash.json', _nus())
        try:
            sites.build_registry([clash])
        except SiteError as exc:
            text = str(exc)
            assert text.startswith(clash) and 'builtin:nus-pbs.json' in text, text
            assert 'no shadowing' in text
        else:
            raise AssertionError('shadowing accepted')
        mine = _mutated(lambda d: d.update(name='my-site'))
        first = _write(tmp, 'a.json', mine)
        second = _write(tmp, 'b.json', mine)
        try:
            sites.build_registry([first, second])
        except SiteError as exc:
            assert str(exc).startswith(second) and first in str(exc), str(exc)
        else:
            raise AssertionError('duplicate user name accepted')
        sub = os.path.join(tmp, 'dir')
        os.mkdir(sub)
        _write(sub, 'c.json', mine)
        try:
            sites.build_registry([first], directories=[sub])
        except SiteError as exc:
            assert 'my-site' in str(exc), str(exc)
        else:
            raise AssertionError('directory clash accepted')
    assert sites.names() == BUILTIN_NAMES


def test_the_same_real_path_is_loaded_once():
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, 'mine.json', _mutated(lambda d: d.update(name='mine')))
        link = os.path.join(tmp, 'link.json')
        os.symlink(path, link)
        dotted = os.path.join(tmp, '.', 'mine.json')
        registry = sites.build_registry([path, link, dotted, path])
        assert registry.names() == sorted(BUILTIN_NAMES + ['mine'])
        assert registry.get('mine').source == path
        directory = sites.build_registry([path], directories=[tmp])
        assert directory.names() == sorted(BUILTIN_NAMES + ['mine'])
        try:
            sites.build_registry(directories=[os.path.join(tmp, 'missing')])
        except SiteError as exc:
            assert 'not a directory' in str(exc)
        else:
            raise AssertionError('missing directory accepted')


def test_a_directory_named_like_a_profile_file_is_skipped():
    with tempfile.TemporaryDirectory() as tmp:
        _write(tmp, 'mine.json', _mutated(lambda d: d.update(name='mine')))
        os.mkdir(os.path.join(tmp, 'x.json'))
        _write(tmp, 'notes.txt', 'not a profile')
        registry = sites.build_registry(directories=[tmp])
        assert registry.names() == sorted(BUILTIN_NAMES + ['mine'])


def test_profile_keeps_its_own_copy_of_the_input():
    data = _nus()
    profile = SiteProfile(data, '<copy>')
    want = profile.sha256()
    data['modules']['load'].append('x/1')
    data['environment'].clear()
    data['scheduler']['header'].clear()
    data['queue'] = 'other'
    assert profile.modules['load'] == ['gcc/9.2.0', 'openmpi/4.1.2']
    assert len(profile.environment) == 6 and len(profile.header) == 6
    assert profile.queue == 'colo-chmlu'
    assert profile.sha256() == want == sites.describe('nus-pbs')


def test_unreadable_and_invalid_files_name_the_file():
    with tempfile.TemporaryDirectory() as tmp:
        missing = os.path.join(tmp, 'missing.json')
        try:
            sites.load_file(missing)
        except SiteError as exc:
            assert str(exc).startswith(missing) and 'cannot read' in str(exc)
        else:
            raise AssertionError('missing file accepted')
        bad = _write(tmp, 'bad.json', _mutated(lambda d: d.update(queue='a b')))
        try:
            sites.load_file(bad)
        except SiteError as exc:
            assert str(exc).startswith(f'{bad}: queue: '), str(exc)
        else:
            raise AssertionError('bad file accepted')
    assert issubclass(SiteError, ValueError)


def test_describe_is_sha256_of_canonical_json_and_accessors_copy():
    import hashlib

    profile = sites.get('nus-pbs')
    data = profile.to_dict()
    want = hashlib.sha256(sites.canonical_json(data).encode('utf-8')).hexdigest()
    assert sites.describe('nus-pbs') == profile.sha256() == want
    relaid = sites.load_text(json.dumps(data, indent=7, sort_keys=True), 'x')
    assert relaid.sha256() == want
    changed = sites.load_text(json.dumps(_mutated(lambda d: d.update(queue='q2'))))
    assert changed.sha256() != want
    profile.modules['load'].append('x/1')
    profile.environment.clear()
    profile.to_dict()['queue'] = 'other'
    assert sites.get('nus-pbs').modules['load'] == ['gcc/9.2.0', 'openmpi/4.1.2']
    assert len(sites.get('nus-pbs').environment) == 6
    assert sites.get('nus-pbs').queue == 'colo-chmlu'


def test_builtin_files_are_named_after_their_profiles_and_listed_in_package_data():
    shipped = sorted(n for n in os.listdir(BUILTIN_DIR) if n.endswith('.json'))
    assert shipped == [f'{name}.json' for name in BUILTIN_NAMES]
    with open(os.path.join(ROOT, 'pyproject.toml'), encoding='utf-8') as handle:
        text = handle.read()
    listed = re.search(r'^packages = \[(.*)\]$', text, re.M).group(1)
    assert '"lammpkeeper.sites"' in listed
    section = text.split('[tool.setuptools.package-data]\n', 1)[1]
    lines = section.split('\n\n', 1)[0].splitlines()
    assert '"lammpkeeper.sites" = ["builtin/*.json"]' in lines, lines


def test_builtins_load_from_an_uninstalled_copy_of_the_tree():
    with tempfile.TemporaryDirectory() as tmp:
        copy_root = os.path.join(tmp, 'tree')
        shutil.copytree(
            os.path.join(ROOT, 'lammpkeeper'),
            os.path.join(copy_root, 'lammpkeeper'),
            ignore=shutil.ignore_patterns('__pycache__', '*.so'),
        )
        code = (
            'import sys\n'
            'sys.path.insert(0, sys.argv[1])\n'
            'import lammpkeeper.sites as s\n'
            'print(s.__file__)\n'
            'print(",".join(s.names()))\n'
            'print(s.describe("nus-pbs"))\n'
        )
        elsewhere = os.path.join(tmp, 'elsewhere')
        os.mkdir(elsewhere)
        out = subprocess.run(
            [sys.executable, '-I', '-c', code, copy_root],
            cwd=elsewhere,
            capture_output=True,
            text=True,
        )
        assert out.returncode == 0, out.stderr
        lines = out.stdout.split()
        assert lines[0].startswith(copy_root), lines[0]
        assert lines[1] == ','.join(BUILTIN_NAMES)
        assert lines[2] == sites.describe('nus-pbs')
        shutil.rmtree(os.path.join(copy_root, 'lammpkeeper', 'sites', 'builtin'))
        broken = subprocess.run(
            [sys.executable, '-I', '-c', code, copy_root],
            cwd=elsewhere,
            capture_output=True,
            text=True,
        )
        assert broken.returncode != 0
        assert 'SiteError' in broken.stderr, broken.stderr
        assert 'missing from this installation' in broken.stderr


def test_builtin_name_must_match_its_file_name():
    data = _nus()

    class Item:
        name = 'other.json'

        def read_text(self, encoding):
            return json.dumps(data)

    class Root:
        def iterdir(self):
            return [Item()]

        def joinpath(self, name):
            return self

    saved = site_registry.resources
    site_registry.resources = types.SimpleNamespace(files=lambda package: Root())
    try:
        site_registry._builtin_profiles()
    except SiteError as exc:
        assert 'builtin:other.json' in str(exc) and "'nus-pbs'" in str(exc), str(exc)
    else:
        raise AssertionError('mismatched built-in name accepted')
    finally:
        site_registry.resources = saved
    assert sites.names() == BUILTIN_NAMES


def test_a_builtin_root_without_json_files_is_an_error():
    class Item:
        name = 'README.txt'

    class Root:
        def iterdir(self):
            return [Item()]

        def joinpath(self, name):
            return self

    saved = site_registry.resources
    site_registry.resources = types.SimpleNamespace(files=lambda package: Root())
    try:
        site_registry._builtin_profiles()
    except SiteError as exc:
        assert 'hold no .json file' in str(exc), str(exc)
    else:
        raise AssertionError('empty built-in directory accepted')
    finally:
        site_registry.resources = saved
    assert sites.names() == BUILTIN_NAMES


def test_sites_import_nothing_from_prep_or_domains():
    code = (
        'import sys\n'
        'import lammpkeeper.sites\n'
        'bad = sorted(m for m in sys.modules if m.startswith(('
        '"lammpkeeper.prep", "lammpkeeper.domains", "lammpkeeper.forcefields", '
        '"numpy")))\n'
        'print(bad)\n'
    )
    out = subprocess.run(
        [sys.executable, '-c', code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={**os.environ, 'PYTHONPATH': ROOT},
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == '[]', out.stdout
