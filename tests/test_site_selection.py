import contextlib
import io
import json
import os
import subprocess
import tempfile

import _site_baseline
import _util
import test_site_baseline

from lammpkeeper import sites
from lammpkeeper.prep import config as config_module

SMALL = {
    'schema_version': 1,
    'recipe': 'fe_oxidation',
    'forcefield': 'ace',
    'parameters': {'nx': 4, 'ny': 4, 'nz': 8, 'n_o2': 4},
}
REGISTERED_ONLY = 'name the profile with'
DEFAULT_NOTE = "Note: no site profile chosen, so run.sh uses the default 'nus-pbs'"
USER_NOTICE = 'Notice: run.sh uses your '


def _write(directory, name, data):
    path = os.path.join(directory, name)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(data if isinstance(data, str) else json.dumps(data))
    return path


def _profile(directory, name='my-site', queue='customq', filename=None):
    data = sites.get('nus-pbs').to_dict()
    data['name'] = name
    data['description'] = f'test profile {name}'
    data['queue'] = queue
    return _write(directory, filename or f'{name}.json', data)


def _cli(argv, environ=None):
    saved = {key: os.environ.get(key) for key in (environ or {})}
    os.environ.update(environ or {})
    try:
        return _site_baseline._cli(argv)
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _runscript(directory):
    with open(os.path.join(directory, 'run.sh'), 'r', encoding='utf-8') as handle:
        return handle.read()


def _raw(directory):
    with open(os.path.join(directory, 'run.sh'), 'rb') as handle:
        return handle.read()


def _shell():
    from lammpkeeper.prep.shell import LammpsPreShell

    shell = LammpsPreShell()
    shell.noninteractive = True
    return shell


def _cmd(shell, line):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        shell.onecmd(line)
    return shell.last_command_failed, out.getvalue()


def _flat(text):
    return ' '.join(text.replace('\u2502', ' ').split())


def _lines(text, needle):
    return [line for line in text.splitlines() if needle in line]


def _default_digest():
    return test_site_baseline.EXPECTED_RUNSCRIPTS['default'][1]


def test_site_file_without_site_is_a_cli_error():
    with tempfile.TemporaryDirectory() as tmp:
        path = _profile(tmp)
        code, text = _cli(['--site-file', path, '--preview'])
        assert code == 2, text
        assert '--site-file' in text and f'{REGISTERED_ONLY} --site' in text, text


def test_cli_rejects_an_unknown_site_and_a_shadowing_file():
    code, text = _cli(['--site', 'nosuch', '--preview'])
    assert code == 2 and 'unknown site profile' in text, text
    assert 'nus-pbs' in text and 'slurm-generic' in text and 'local' in text, text
    with tempfile.TemporaryDirectory() as tmp:
        clash = _profile(tmp, name='nus-pbs', filename='clash.json')
        code, text = _cli(['--site-file', clash, '--site', 'nus-pbs', '--preview'])
        assert code == 2 and 'shadowing' in text and clash in text, text


def test_cli_site_selects_a_builtin_profile():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, 'run.json', SMALL)
        out = os.path.join(tmp, 'out')
        code, text = _cli(['--site', 'slurm-generic', '--config', path, '--write', out])
        assert code == 0, text
        script = _runscript(out)
        assert '#SBATCH --job-name=ace_o2_4_300K\n' in script, script[:400]
        assert '#PBS' not in script and '--partition' not in script
        assert 'LAMMPS_EXECUTABLE=$(command -v lmp)' in script
        assert 'None' not in script
        assert '(site slurm-generic, 48 cores, 120 hr)' in text, text
        assert not _lines(text, DEFAULT_NOTE) and not _lines(text, USER_NOTICE), text
        proc = subprocess.run(['bash', '-n', os.path.join(out, 'run.sh')])
        assert proc.returncode == 0


def test_cli_site_file_registers_and_site_selects_it():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        profile = _profile(tmp)
        path = _write(tmp, 'run.json', SMALL)
        out = os.path.join(tmp, 'out')
        code, text = _cli(
            ['--site-file', profile, '--site', 'my-site', '--config', path]
            + ['--write', out]
        )
        assert code == 0, text
        assert '#PBS -q customq\n' in _runscript(out)
        assert '(site my-site, 48 cores, 120 hr)' in text, text


def test_lkpr_site_path_registers_only():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        directory = os.path.join(tmp, 'sites')
        os.makedirs(directory)
        _profile(directory)
        environ = {'LKPR_SITE_PATH': directory}
        path = _write(tmp, 'run.json', SMALL)
        chosen = os.path.join(tmp, 'chosen')
        code, text = _cli(
            ['--site', 'my-site', '--config', path, '--write', chosen], environ
        )
        assert code == 0, text
        assert '#PBS -q customq\n' in _runscript(chosen)
        plain = os.path.join(tmp, 'plain')
        code, text = _cli(['--config', path, '--write', plain], environ)
        assert code == 0, text
        assert '#PBS -q colo-chmlu\n' in _runscript(plain)
        assert len(_lines(text, DEFAULT_NOTE)) == 1, text
        code, text = _cli(['--site', 'my-site', '--preview'])
        assert code == 2 and 'unknown site profile' in text, text


def test_config_site_files_without_site_is_an_error():
    with tempfile.TemporaryDirectory() as tmp:
        _profile(tmp)
        path = _write(tmp, 'run.json', dict(SMALL, site_files=['my-site.json']))
        code, text = _cli(['--config', path, '--preview'])
        assert code == 2, text
        assert 'site_files' in text and f'{REGISTERED_ONLY} site' in text, text
        shell = _shell()
        failed, text = _cmd(shell, f'config {path}')
        assert failed and f'{REGISTERED_ONLY} site' in text, text
        assert shell.site_files == []


def test_config_keys_site_and_site_files_are_common_keys():
    assert config_module.COMMON_KEYS == (
        'schema_version',
        'recipe',
        'forcefield',
        'ff_files',
        'site',
        'site_files',
    )
    with tempfile.TemporaryDirectory() as tmp:
        _profile(tmp)
        path = _write(
            tmp, 'run.json', dict(SMALL, site='my-site', site_files=['my-site.json'])
        )
        config = config_module.load_config(path)
        assert config['site'] == 'my-site'
        assert config['site_files'] == [os.path.join(tmp, 'my-site.json')]
        assert 'site' not in config['recipe_config']
        assert 'site_files' not in config['recipe_config']
        for bad in ({'site': 3}, {'site': ' '}, {'site_files': 'x.json'}):
            data = dict(SMALL, site='local')
            data.update(bad)
            path = _write(tmp, 'bad.json', data)
            try:
                config_module.load_config(path)
            except ValueError as exc:
                assert next(iter(bad)) in str(exc), exc
            else:
                raise AssertionError(bad)


def test_config_site_is_applied_before_parameters():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        parameters = dict(SMALL['parameters'], queue='debug', lammps_bin='/opt/lmp')
        path = _write(
            tmp,
            'run.json',
            dict(SMALL, site='slurm-generic', parameters=parameters),
        )
        out = os.path.join(tmp, 'out')
        code, text = _cli(['--config', path, '--write', out])
        assert code == 0, text
        script = _runscript(out)
        assert '#SBATCH --partition=debug\n' in script, script[:400]
        assert 'LAMMPS_EXECUTABLE="/opt/lmp"\n' in script
        assert len(_lines(text, USER_NOTICE)) == 1, text


def test_config_site_files_are_relative_to_the_config():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        sub = os.path.join(tmp, 'cfg')
        os.makedirs(sub)
        _profile(sub)
        path = _write(
            sub, 'run.json', dict(SMALL, site='my-site', site_files=['my-site.json'])
        )
        out = os.path.join(tmp, 'out')
        code, text = _cli(['--config', path, '--write', out])
        assert code == 0, text
        assert '#PBS -q customq\n' in _runscript(out)
        assert not _lines(text, DEFAULT_NOTE), text


def test_cli_site_and_a_different_config_site_conflict():
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, 'run.json', dict(SMALL, site='local'))
        code, text = _cli(['--site', 'slurm-generic', '--config', path, '--preview'])
        assert code == 2 and 'does not match' in text and 'local' in text, text
        code, text = _cli(['--site', 'LOCAL', '--config', path, '--preview'])
        assert code == 0, text


def test_shell_set_site_file_registers_but_does_not_select():
    _util.require_numpy()
    shell = _shell()
    with tempfile.TemporaryDirectory() as tmp:
        profile = _profile(tmp)
        failed, text = _cmd(shell, f'set site_file {profile}')
        assert not failed and 'my-site' in text, text
        assert shell.state._site.name == 'nus-pbs'
        assert _cmd(shell, 'set ff ace')[0] is False
        assert _cmd(shell, 'build')[0] is False
        out = os.path.join(tmp, 'out')
        failed, text = _cmd(shell, f'write runscript {out}')
        assert failed and REGISTERED_ONLY in text and 'set site' in text, text
        assert not os.path.exists(os.path.join(out, 'run.sh'))
        failed, text = _cmd(shell, f'write all {out}')
        assert failed and REGISTERED_ONLY in text, text
        assert not os.path.exists(os.path.join(out, 'run.sh'))
        failed, text = _cmd(shell, 'matrix temps=300 o2=1 output=' + out)
        assert failed and REGISTERED_ONLY in text, text
        failed, text = _cmd(shell, f'write data {out}')
        assert not failed, text
        failed, text = _cmd(shell, 'set site my-site')
        assert not failed, text
        failed, text = _cmd(shell, f'write runscript {out}')
        assert not failed, text
        assert '#PBS -q customq\n' in _runscript(out)
        assert '(site my-site, ' in text and not _lines(text, DEFAULT_NOTE), text


def test_shell_set_site_file_rejects_missing_and_shadowing_files():
    shell = _shell()
    with tempfile.TemporaryDirectory() as tmp:
        failed, text = _cmd(shell, f"set site_file {os.path.join(tmp, 'absent.json')}")
        assert failed and 'File not found' in text, text
        clash = _profile(tmp, name='local', filename='clash.json')
        failed, text = _cmd(shell, f'set site_file {clash}')
        assert failed and 'shadowing' in text, text
        assert shell.site_files == []
        failed, text = _cmd(shell, 'set site nosuch')
        assert failed and 'unknown site profile' in text, text
        assert shell.state._site.name == 'nus-pbs'


def test_shell_set_site_reinitialises_queue_modules_and_binary():
    shell = _shell()
    state = shell.state
    assert _cmd(shell, 'set queue otherq')[0] is False
    state.modules = ['foo/1.0']
    state.lammps_bin = '/opt/other/lmp'
    failed, text = _cmd(shell, 'set site slurm-generic')
    assert not failed, text
    assert (state.queue, state.modules, state.lammps_bin) == (None, None, None)
    assert state._site.name == 'slurm-generic'
    lines = _lines(text, 're-initialised')
    assert len(lines) == 1, text
    for needle in ('queue otherq', 'modules foo/1.0', '/opt/other/lmp'):
        assert needle in lines[0], (needle, lines[0])
    failed, text = _cmd(shell, 'set site nus-pbs')
    assert not failed, text
    assert state.queue == 'colo-chmlu'
    assert state.modules == ['gcc/9.2.0', 'openmpi/4.1.2']
    assert state.lammps_bin == '${HOME}/local/lammps/bin/lmp'
    assert len(_lines(text, 're-initialised')) == 1, text
    assert _cmd(shell, 'set queue q2')[0] is False
    failed, text = _cmd(shell, 'reset')
    assert not failed and state._site.name == 'nus-pbs'
    assert _cmd(shell, 'set site local')[0] is False
    failed, text = _cmd(shell, 'reset')
    assert not failed and state._site.name == 'local', text
    assert (state.queue, state.modules, state.lammps_bin) == (None, None, None)
    assert state._site_chosen is True
    failed, text = _cmd(shell, 'show hpc')
    assert not failed and 'none chosen' not in _flat(text), text


def test_shell_site_commands_work_for_stateless_recipes():
    shell = _shell()
    assert _cmd(shell, 'set recipe generic_md')[0] is False
    failed, text = _cmd(shell, 'set queue otherq')
    assert failed and 'fe_oxidation recipe only' in text, text
    failed, text = _cmd(shell, 'set site local')
    assert not failed, text
    failed, text = _cmd(shell, 'show hpc')
    text = _flat(text)
    assert not failed, text
    profile = sites.get('local')
    for needle in ('local', 'builtin:local.json', profile.sha256()):
        assert needle in text, (needle, text)
    assert 'Queue' not in text and 'CPUs' not in text, text
    with tempfile.TemporaryDirectory() as tmp:
        failed, text = _cmd(shell, f'set site_file {_profile(tmp)}')
        assert not failed, text
        failed, text = _cmd(shell, 'show hpc')
        text = _flat(text)
        assert 'my-site.json' in text and 'not selected' in text, text


def test_show_hpc_prints_name_source_and_sha256():
    shell = _shell()
    failed, text = _cmd(shell, 'show hpc')
    text = _flat(text)
    assert not failed, text
    profile = sites.get('nus-pbs')
    for needle in (
        'nus-pbs',
        'default, none chosen',
        'builtin:nus-pbs.json',
        profile.sha256(),
        'colo-chmlu',
        'gcc/9.2.0, openmpi/4.1.2',
    ):
        assert needle in text, (needle, text)
    with tempfile.TemporaryDirectory() as tmp:
        path = _profile(tmp)
        assert _cmd(shell, f'set site_file {path}')[0] is False
        assert _cmd(shell, 'set site my-site')[0] is False
        failed, text = _cmd(shell, 'show hpc')
        text = _flat(text)
        mine = sites.load_file(path)
        for needle in ('my-site', path, mine.sha256(), 'customq'):
            assert needle in text, (needle, text)
        assert 'default, none chosen' not in text
        assert _cmd(shell, 'set site slurm-generic')[0] is False
        failed, text = _cmd(shell, 'show hpc')
        text = _flat(text)
        assert not failed and 'command lmp' in text, text
        assert 'Queue: none' in text and 'Modules: none' in text, text


def test_default_output_is_unchanged_and_names_the_site_once():
    _util.require_numpy()
    data, text = _site_baseline_config('default', [])
    assert _site_baseline.digest(data) == _default_digest()
    assert len(_lines(text, DEFAULT_NOTE)) == 1, text
    note = _lines(text, DEFAULT_NOTE)[0]
    for needle in ('--site NAME', 'set site NAME', '"site"'):
        assert needle in note, (needle, note)
    assert 'Warning' not in text, text
    assert '(site nus-pbs, 48 cores, 120 hr)' in text, text
    assert '(PBS, ' not in text, text
    data, text = _site_baseline_config('default', ['--site', 'nus-pbs'])
    assert _site_baseline.digest(data) == _default_digest()
    assert not _lines(text, DEFAULT_NOTE), text


def _site_baseline_config(case, extra):
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, 'run.json', _site_baseline.config_for(case))
        out = os.path.join(tmp, 'out')
        code, text = _cli(extra + ['--config', path, '--write', out])
        assert code == 0, text
        return _raw(out), text


def test_state_writers_print_the_default_note():
    _util.require_numpy()
    from lammps_pre.writers import write_all

    state = _site_baseline.state_for('default')
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        with contextlib.redirect_stdout(out):
            write_all(_site_baseline.shared_build(), state, tmp)
        assert _site_baseline.digest(_raw(tmp)) == _default_digest()
    assert len(_lines(out.getvalue(), DEFAULT_NOTE)) == 1, out.getvalue()


def test_generic_recipe_uses_the_selected_site_and_the_note():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, 'argon.json', _site_baseline.argon_config())
        out = os.path.join(tmp, 'out')
        code, text = _cli(['--config', path, '--write', out])
        assert code == 0, text
        assert _site_baseline.digest(_raw(out)) == test_site_baseline.EXPECTED_ARGON[1]
        assert len(_lines(text, DEFAULT_NOTE)) == 1, text
        assert 'until site profiles exist' not in text, text
        assert '(runscript, site nus-pbs)' in text, text
        local = os.path.join(tmp, 'local')
        code, text = _cli(['--site', 'local', '--config', path, '--write', local])
        assert code == 0, text
        script = _runscript(local)
        assert '#PBS' not in script and 'NPROCS=${LKPR_NPROCS:-1}' in script
        assert not _lines(text, DEFAULT_NOTE), text
        assert '(runscript, site local)' in text, text
        config = dict(_site_baseline.argon_config(), site='local')
        path = _write(tmp, 'argon_local.json', config)
        again = os.path.join(tmp, 'again')
        code, text = _cli(['--config', path, '--write', again])
        assert code == 0, text
        assert _raw(again) == _raw(local)


def test_help_and_set_usage_name_the_site_commands():
    shell = _shell()
    failed, text = _cmd(shell, 'help')
    lines = _lines(text, 'write runscript')
    assert len(lines) == 1 and 'Write the site job script (run.sh) only' in lines[0]
    assert 'PBS' not in text, text
    assert _lines(text, 'set site <name>') and _lines(text, 'set site_file <path>')
    failed, text = _cmd(shell, 'set')
    assert 'site, site_file' in text, text
    assert 'site ' in shell.complete_set('si', 'set si', 4, 6)
    assert 'site_file ' in shell.complete_set('si', 'set si', 4, 6)
    assert shell.complete_set('slu', 'set site slu', 9, 12) == ['slurm-generic ']


def test_mismatch_notice_names_site_file():
    _util.require_numpy()
    from lammps_pre.writers import write_all

    state = _site_baseline.state_for('modules_one')
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        with contextlib.redirect_stdout(out):
            write_all(_site_baseline.shared_build(), state, tmp)
    (line,) = _lines(out.getvalue(), USER_NOTICE)
    assert '--site-file' in line and '--site' in line, line
    assert 'not available in this version' not in line, line


def test_a_profile_without_queue_modules_or_path_renders_no_none():
    _util.require_numpy()
    from lammps_pre.templates import render_run_script

    state = _site_baseline.state_for('default')
    state._select_site(sites.get('slurm-generic'))
    script = render_run_script(None, state)
    assert 'None' not in script and '--partition' not in script
    assert 'module load' not in script
    state.queue = 'debug'
    assert '#SBATCH --partition=debug\n' in render_run_script(None, state)
    nus = _site_baseline.state_for('default')
    nus.queue = None
    assert '#PBS -q None\n' in render_run_script(None, nus)


def test_user_modules_on_a_profile_without_modules_are_an_error():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        for site in ('slurm-generic', 'local'):
            for modules in (['foo/1.0'], []):
                parameters = dict(SMALL['parameters'], modules=modules)
                config = dict(SMALL, site=site, parameters=parameters)
                path = _write(tmp, 'run.json', config)
                out = os.path.join(tmp, f'out-{site}-{len(modules)}')
                code, text = _cli(['--config', path, '--write', out])
                assert code == 1, (site, modules, text)
                expected = (
                    f"profile '{site}' has no modules section, so the modules "
                    f'{modules} cannot be loaded'
                )
                assert expected in text, (site, modules, text)
                assert not os.path.exists(os.path.join(out, 'run.sh'))
        parameters = dict(SMALL['parameters'], modules=['foo/1.0'])
        path = _write(
            tmp, 'run.json', dict(SMALL, site='nus-pbs', parameters=parameters)
        )
        out = os.path.join(tmp, 'nus')
        code, text = _cli(['--config', path, '--write', out])
        assert code == 0, text
        assert 'module load foo/1.0 ' in _runscript(out)
        assert len(_lines(text, USER_NOTICE)) == 1, text


def test_cli_site_may_name_a_site_that_the_config_registers():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        _profile(tmp)
        config = dict(SMALL, site='my-site', site_files=['my-site.json'])
        path = _write(tmp, 'run.json', config)
        plain = os.path.join(tmp, 'plain')
        code, text = _cli(['--config', path, '--write', plain])
        assert code == 0, text
        for name in ('my-site', 'MY-SITE'):
            out = os.path.join(tmp, name)
            code, text = _cli(['--site', name, '--config', path, '--write', out])
            assert code == 0, (name, text)
            assert '#PBS -q customq\n' in _runscript(out)
            assert _raw(out) == _raw(plain)
            assert '(site my-site, 48 cores, 120 hr)' in text, text
            assert len(_lines(text, 're-initialised')) == 1, text
        other = os.path.join(tmp, 'other')
        os.makedirs(other)
        clash = _profile(other, queue='otherq')
        code, text = _cli(['--site-file', clash, '--site', 'my-site', '--config', path])
        assert code == 2 and '--config' in text and 'shadowing' in text, text


def test_cli_site_is_applied_before_the_config_parameters():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        parameters = dict(SMALL['parameters'], queue='debug', lammps_bin='/opt/lmp')
        path = _write(tmp, 'run.json', dict(SMALL, parameters=parameters))
        out = os.path.join(tmp, 'out')
        code, text = _cli(['--site', 'slurm-generic', '--config', path, '--write', out])
        assert code == 0, text
        script = _runscript(out)
        assert '#SBATCH --partition=debug\n' in script, script[:400]
        assert 'LAMMPS_EXECUTABLE="/opt/lmp"\n' in script
        assert '(site slurm-generic, ' in text and not _lines(text, DEFAULT_NOTE), text


def _shell_site_snapshot(shell):
    state = shell.state
    return (
        state._site.name,
        state._site_chosen,
        state.queue,
        list(state.modules),
        state.lammps_bin,
        list(shell.site_files),
        list(shell.site_pending),
    )


def test_a_failed_shell_config_changes_no_site_state():
    with tempfile.TemporaryDirectory() as tmp:
        _profile(tmp)
        unknown = dict(SMALL, site='nosuch', site_files=['my-site.json'])
        bad = dict(SMALL, site='local', parameters=dict(SMALL['parameters'], nx='bad'))
        for name, config, needle in (
            ('unknown.json', unknown, 'unknown site profile'),
            ('bad.json', bad, 'nx'),
        ):
            shell = _shell()
            assert _cmd(shell, 'set queue keptq')[0] is False
            before = _shell_site_snapshot(shell)
            failed, text = _cmd(shell, f'config {_write(tmp, name, config)}')
            assert failed and needle in text, (name, text)
            assert _shell_site_snapshot(shell) == before, name
            assert shell.state.queue == 'keptq' and shell.site_files == []


def test_unselected_site_file_blocks_run_sh_for_stateless_recipes():
    _util.require_numpy()
    shell = _shell()
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, 'argon.json', _site_baseline.argon_config())
        failed, text = _cmd(shell, f'config {path}')
        assert not failed, text
        assert _cmd(shell, 'build')[0] is False
        assert _cmd(shell, f'set site_file {_profile(tmp)}')[0] is False
        out = os.path.join(tmp, 'out')
        for target in ('runscript', 'all'):
            failed, text = _cmd(shell, f'write {target} {out}')
            assert failed and REGISTERED_ONLY in text, (target, text)
            assert not os.path.exists(os.path.join(out, 'run.sh')), target
        failed, text = _cmd(shell, f'write data {out}')
        assert not failed, text
        assert _cmd(shell, 'set site my-site')[0] is False
        failed, text = _cmd(shell, f'write runscript {out}')
        assert not failed and '(runscript, site my-site)' in text, text
        assert '#PBS -q customq\n' in _runscript(out)


def test_a_broken_lkpr_site_path_does_not_break_the_default():
    _util.require_numpy()
    from lammpkeeper.domains.fe_oxidation.prep_state import PreState

    with tempfile.TemporaryDirectory() as tmp:
        missing = os.path.join(tmp, 'no-such-dir')
        environ = {'LKPR_SITE_PATH': missing}
        saved = os.environ.get('LKPR_SITE_PATH')
        os.environ['LKPR_SITE_PATH'] = missing
        try:
            state = PreState()
        finally:
            if saved is None:
                os.environ.pop('LKPR_SITE_PATH', None)
            else:
                os.environ['LKPR_SITE_PATH'] = saved
        assert state._site.name == 'nus-pbs' and state._site_chosen is False
        path = _write(tmp, 'run.json', _site_baseline.config_for('default'))
        out = os.path.join(tmp, 'out')
        code, text = _cli(['--config', path, '--write', out], environ)
        assert code == 0, text
        assert _site_baseline.digest(_raw(out)) == _default_digest()
        code, text = _cli(['--site', 'local', '--preview'], environ)
        assert code == 2 and 'not a directory of site profiles' in text, text


def test_unknown_config_key_message_names_the_site_keys():
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, 'run.json', dict(SMALL, site='local', bogus=1))
        code, text = _cli(['--config', path, '--preview'])
        assert code == 1, text
        expected = (
            "unknown config keys ['bogus']; the recipe reads only 'parameters' "
            'besides schema_version, recipe, forcefield, ff_files, site and site_files'
        )
        assert expected in text, text
