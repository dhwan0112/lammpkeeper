import contextlib
import io
import os
import subprocess
import sys
import tempfile
import warnings

import _util

LOG = os.path.join(
    _util.REPO_ROOT, 'tests', 'fixtures', 'ace_examples', 'regular_MD', 'log.lammps'
)


def _shell():
    from lammps_post.shell import LammpsPostShell

    shell = LammpsPostShell()
    shell.noninteractive = True
    return shell


def _run(shell, command):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            shell.onecmd(command)
    return out.getvalue()


def _assert_failure(shell, command, before=0):
    text = _run(shell, command)
    assert shell.last_command_ok is False, (command, text)
    assert shell.command_failures == before + 1, (command, shell.command_failures)
    return text


def test_load_with_undetectable_type_counts_as_failure():
    _util.require_numpy()
    with tempfile.TemporaryDirectory(prefix='lk-ui-') as tmp:
        path = os.path.join(tmp, 'mystery.txt')
        with open(path, 'w') as handle:
            handle.write('x\n')
        text = _assert_failure(_shell(), f'load {path}')
        assert 'Cannot auto-detect type' in text, text


def test_cd_to_missing_directory_counts_as_failure():
    _util.require_numpy()
    before = os.getcwd()
    try:
        text = _assert_failure(_shell(), 'cd /nonexistent-lkpr-dir')
        assert 'Directory not found' in text, text
        assert os.getcwd() == before
    finally:
        os.chdir(before)


def test_plot_redo_edit_save_defaults_without_recipe_count_as_failure():
    _util.require_numpy()
    for command in (
        'plot redo thermo',
        'plot edit thermo',
        'plot save_defaults thermo',
    ):
        text = _assert_failure(_shell(), command)
        assert 'No saved recipe' in text, (command, text)


def test_penetration_profile_without_o_atoms_counts_as_failure():
    _util.require_numpy()
    shell = _shell()
    import lammps_post.shell as module
    from unittest.mock import patch

    shell.state.dump_frames = [object()]
    shell.state.dump_col_idx = {}
    shell._ensure_cache = lambda *args, **kwargs: True
    shell._guard_geometry = lambda *args, **kwargs: None
    shell.state._guess_o_type = lambda: 3
    shell.state._guess_fe_types = lambda: (1,)
    with patch.object(module, 'analyze_penetration_profile', lambda *a, **k: None):
        text = _assert_failure(shell, 'plot penetration_profile')
    assert 'No O atoms' in text, text


def test_successful_commands_still_succeed():
    _util.require_numpy()
    shell = _shell()
    _run(shell, f'load log {LOG}')
    assert shell.last_command_ok and shell.command_failures == 0
    _run(shell, 'plot recipes')
    assert shell.last_command_ok and shell.command_failures == 0


def _cli(args, cwd, home):
    env = dict(
        os.environ,
        HOME=str(home),
        LKPR_NO_HISTORY='1',
        MPLBACKEND='Agg',
        PYTHONPATH=_util.REPO_ROOT + os.pathsep + os.environ.get('PYTHONPATH', ''),
    )
    return subprocess.run(
        [sys.executable, '-W', 'ignore', '-m', 'lammpkeeper', 'post'] + args,
        cwd=str(cwd),
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_batch_cd_to_missing_directory_exits_one():
    _util.require_numpy()
    with tempfile.TemporaryDirectory(prefix='lk-ui-') as tmp:
        script = os.path.join(tmp, 'run.lkpr')
        with open(script, 'w') as handle:
            handle.write('cd /nonexistent-lkpr-dir\npwd\n')
        result = _cli(['--batch', script], tmp, tmp)
        assert result.returncode == 1, (result.returncode, result.stdout, result.stderr)


def test_empty_batch_path_is_a_usage_error():
    _util.require_numpy()
    with tempfile.TemporaryDirectory(prefix='lk-ui-') as tmp:
        result = _cli(['--batch', ''], tmp, tmp)
        assert result.returncode == 2, (result.returncode, result.stdout, result.stderr)
        assert 'batch' in (result.stdout + result.stderr).lower()
        assert 'Goodbye' not in result.stdout


def test_plot_validation_failures_do_not_create_the_output_directory():
    _util.require_numpy()
    with tempfile.TemporaryDirectory(prefix='lk-ui-') as tmp:
        for command in ('plot nonsense', 'plot thermo'):
            target = os.path.join(tmp, 'out-' + command.split()[1])
            shell = _shell()
            shell.state.output_dir = target
            _run(shell, command)
            assert shell.last_command_ok is False, command
            assert not os.path.exists(target), (command, target)


def test_info_shows_a_zero_surface_z():
    _util.require_numpy()
    shell = _shell()
    shell.state.surface_z = 0.0
    shell.state.surface_z_manual = True
    text = _run(shell, 'info')
    line = [x for x in text.splitlines() if 'Surface z' in x]
    assert line and 'not set' not in line[0] and '0.0 A' in line[0], text


def test_manual_dt_that_differs_from_the_log_is_warned_in_thermo_plots():
    _util.require_numpy()
    shell = _shell()
    _run(shell, 'set dt 0.5')
    _run(shell, f'load log {LOG}')
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        with contextlib.redirect_stdout(io.StringIO()):
            units, dt_fs = shell._thermo_plot_metadata()
    text = ' '.join(str(w.message) for w in caught)
    assert dt_fs == 1.0, dt_fs
    assert 'Manual dt' in text and 'log' in text, text


def test_help_lists_every_command_and_plot_type():
    _util.require_numpy()
    shell = _shell()
    text = _run(shell, 'help')
    commands = sorted(n[3:] for n in dir(shell) if n.startswith('do_'))
    hidden = {'EOF', 'exit', 'q', 'help', 'back', 'post', 'prep'}
    missing = [c for c in commands if c not in hidden and c not in text]
    assert not missing, missing
    for kind in (
        'thermo',
        'thermostat',
        'pressure',
        'charge',
        'charge_z',
        'rdf',
        'oar',
        'or',
        'penetration',
        'density',
        'dissociation',
        'spin',
        'msd',
        'performance',
        'structure',
        'snapshot',
    ):
        assert kind in text.split(), kind
    for word in (
        'plot redo',
        'plot edit',
        'plot recipes',
        'plot save_defaults',
        'penetration_trend',
        'penetration_profile',
        'analyze penetration_trend',
    ):
        assert word in text, word


def test_dump_only_load_options_are_rejected_for_other_source_types():
    _util.require_numpy()
    for option in ('--max 5', '--stride 2', '--lite', '--all-columns', '--cache-mb 8'):
        shell = _shell()
        text = _run(shell, f'load log {LOG} {option}')
        assert shell.last_command_ok is False, (option, text)
        assert shell.state.log_data is None, option
        assert 'dump' in text and option.split()[0] in text, text


def test_z_focus_keywords_reject_extra_values():
    _util.require_numpy()
    for command in ('set z_focus off extra', 'set z_focus auto 1 2'):
        shell = _shell()
        shell.state.z_focus = (1.0, 2.0)
        text = _run(shell, command)
        assert shell.last_command_ok is False, (command, text)
        assert shell.state.z_focus == (1.0, 2.0), command
    shell = _shell()
    _run(shell, 'set z_focus off')
    assert shell.last_command_ok is True
