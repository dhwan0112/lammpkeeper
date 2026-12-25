import contextlib
import io
import json
import os
import tempfile

import _prep_baseline
import _site_baseline
import _util
import test_site_baseline

from lammpkeeper import forcefields, sites
from lammpkeeper.sites import SiteProfile

NOTICE = 'Notice: run.sh uses your '
MISMATCH_CASES = {
    'modules_one': ("modules foo/1.0 (profile: gcc/9.2.0 openmpi/4.1.2)",),
    'modules_three': (
        'modules gcc/11.2.0 openmpi/4.1.5 lammps/2Aug2023 (profile: gcc/9.2.0 '
        'openmpi/4.1.2)',
    ),
    'lammps_bin': (
        'LAMMPS binary /opt/other/lmp (profile: ${HOME}/local/lammps/bin/lmp)',
    ),
}
QUIET_CASES = ('default', 'queue', 'ncpus', 'walltime_hr', 'memory_gb', 'job_name')


def _nus():
    return sites.get('nus-pbs')


def _variant(change, name='nus-pbs-test'):
    data = _nus().to_dict()
    data['name'] = name
    change(data)
    return SiteProfile(data, f'<{name}>')


def _notices(text):
    return [line for line in text.splitlines() if NOTICE in line]


def _write_all(state):
    from lammps_pre.writers import write_all

    build = _site_baseline.shared_build()
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        with contextlib.redirect_stdout(out):
            write_all(build, state, tmp)
        with open(os.path.join(tmp, 'run.sh'), 'rb') as handle:
            data = handle.read()
    return data, out.getvalue()


def _write_config(case, extra=None):
    config = _site_baseline.config_for(case)
    config['parameters'].update(extra or {})
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'run.json')
        with open(path, 'w', encoding='utf-8') as handle:
            json.dump(config, handle)
        out = os.path.join(tmp, 'out')
        code, text = _site_baseline._cli(['--config', path, '--write', out])
        assert code == 0, text
        with open(os.path.join(out, 'run.sh'), 'rb') as handle:
            data = handle.read()
    return data, text


def _check_notice(label, text, needles):
    found = _notices(text)
    assert len(found) == 1, (label, found, text)
    line = found[0]
    for needle in needles + (
        "site profile 'nus-pbs'",
        'environment entries',
        'OMPI_CC, OMPI_CXX, OMPI_FC, PATH, OMP_NUM_THREADS, LD_LIBRARY_PATH',
        'are kept as they are',
        'register a site profile file with --site-file and select it with --site '
        '(config: site_files and site; shell: set site_file and set site).',
    ):
        assert needle in line, (label, needle, line)


def test_a_differing_modules_or_lammps_bin_prints_one_notice_on_the_state_route():
    _util.require_numpy()
    for case, needles in MISMATCH_CASES.items():
        data, text = _write_all(_site_baseline.state_for(case))
        assert (
            _site_baseline.digest(data)
            == (test_site_baseline.EXPECTED_RUNSCRIPTS[case][1])
        ), case
        _check_notice(case, text, needles)


def test_a_differing_modules_or_lammps_bin_prints_one_notice_on_the_config_route():
    _util.require_numpy()
    for case, needles in MISMATCH_CASES.items():
        data, text = _write_config(case)
        assert (
            _site_baseline.digest(data)
            == (test_site_baseline.EXPECTED_RUNSCRIPTS[case][1])
        ), case
        _check_notice(case, text, needles)


def test_both_differing_values_share_one_notice():
    _util.require_numpy()
    state = _site_baseline.state_for('modules_one')
    state.lammps_bin = '/opt/other/lmp'
    _, text = _write_all(state)
    _check_notice(
        'both',
        text,
        MISMATCH_CASES['modules_one'] + MISMATCH_CASES['lammps_bin'],
    )
    _, text = _write_config('modules_one', {'lammps_bin': '/opt/other/lmp'})
    _check_notice(
        'both config',
        text,
        MISMATCH_CASES['modules_one'] + MISMATCH_CASES['lammps_bin'],
    )


def test_the_default_and_other_overrides_print_no_notice():
    _util.require_numpy()
    for case in QUIET_CASES:
        _, text = _write_all(_site_baseline.state_for(case))
        assert not _notices(text), (case, text)
        _, text = _write_config(case)
        assert not _notices(text), (case, text)
    state = _site_baseline.state_for('default')
    state.modules = list(_nus().modules['load'])
    state.lammps_bin = _nus().lammps['path']
    _, text = _write_all(state)
    assert not _notices(text), text


def test_an_empty_user_module_list_is_a_differing_value():
    _util.require_numpy()
    state = _site_baseline.state_for('default')
    state.modules = []
    _, text = _write_all(state)
    _check_notice('empty', text, ('modules (none) (profile: gcc/9.2.0 openmpi/4.1.2)',))


def test_the_shell_runscript_target_prints_the_notice():
    _util.require_numpy()
    from lammpkeeper.prep.shell import LammpsPreShell

    shell = LammpsPreShell()
    shell.noninteractive = True
    state = _site_baseline.state_for('lammps_bin')
    shell.state = state
    state.build_result = _site_baseline.shared_build()
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        with contextlib.redirect_stdout(out):
            shell.onecmd(f'write runscript {tmp}')
        assert not shell.last_command_failed, out.getvalue()
        assert os.path.isfile(os.path.join(tmp, 'run.sh'))
    _check_notice('shell', out.getvalue(), MISMATCH_CASES['lammps_bin'])


def test_render_run_script_itself_prints_nothing():
    _util.require_numpy()
    from lammps_pre.templates import render_run_script

    state = _site_baseline.state_for('modules_one')
    state.lammps_bin = '/opt/other/lmp'
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        render_run_script(None, state)
    assert out.getvalue() == ''


def test_prestate_site_values_come_from_the_default_profile():
    from lammps_pre.state import PreState

    state = PreState()
    profile = _nus()
    assert state._site.name == sites.DEFAULT_SITE == 'nus-pbs'
    assert state._site.sha256() == profile.sha256()
    assert state.queue == profile.queue == 'colo-chmlu'
    assert state.modules == profile.modules['load'] == ['gcc/9.2.0', 'openmpi/4.1.2']
    assert state.lammps_bin == profile.lammps['path']
    state.modules.append('x/1')
    assert PreState().modules == ['gcc/9.2.0', 'openmpi/4.1.2']
    assert state._site.modules['load'] == ['gcc/9.2.0', 'openmpi/4.1.2']
    state.reset()
    assert state.modules == ['gcc/9.2.0', 'openmpi/4.1.2']


def test_render_run_script_uses_the_state_profile():
    _util.require_numpy()
    from lammps_pre.templates import render_run_script

    state = _prep_baseline.make_state('ace', 'A')
    state._site = _variant(
        lambda d: d.update(
            scratch_default='/scratch/$USER/$JOBID',
            launcher=['mpiexec', '-n', '"$NPROCS"'],
        )
    )
    lines = render_run_script(None, state).split('\n')
    assert 'tdir="${LKPR_SCRATCH:-/scratch/$USER/$JOBID}"' in lines
    assert (
        'mpiexec -n "$NPROCS" "$LAMMPS_EXECUTABLE" $LAMMPS_VARS -in '
        '"$lammps_input_script" &' in lines
    )
    assert not any('/hpctmp' in line for line in lines)


def _entry_without_site_defaults():
    data = forcefields.get('ace').to_dict()
    del data['site_defaults']
    data['name'] = 'ace_nosite'
    data['aliases'] = []
    return forcefields.ForceField(data, '<ace_nosite>')


def test_resource_precedence_user_then_forcefield_then_profile_fallbacks():
    _util.require_numpy()
    from lammps_pre.templates import render_run_script

    fallbacks = _variant(
        lambda d: d.update(
            resource_fallbacks={'ncpus': 5, 'memory_gb': 6, 'walltime_hr': 7}
        )
    )
    state = _prep_baseline.make_state('ace', 'A')
    state.set_ff_entry(_entry_without_site_defaults())
    state._site = fallbacks
    assert (state.get_ncpus(), state.get_memory_gb(), state.get_walltime_hr()) == (
        5,
        6,
        7,
    )
    lines = render_run_script(None, state).split('\n')
    assert '#PBS -l select=1:ncpus=5:mpiprocs=5:mem=6gb' in lines
    assert '#PBS -l walltime=7:00:00' in lines
    state.set_ff('ace')
    assert (state.get_ncpus(), state.get_memory_gb(), state.get_walltime_hr()) == (
        48,
        96,
        120,
    )
    state.ncpus, state.memory_gb, state.walltime_hr = 16, 32, 24
    lines = render_run_script(None, state).split('\n')
    assert '#PBS -l select=1:ncpus=16:mpiprocs=16:mem=32gb' in lines
    assert '#PBS -l walltime=24:00:00' in lines


def test_none_on_the_state_renders_as_before_the_adapter():
    _util.require_numpy()
    from lammpkeeper.domains.fe_oxidation.prep_templates import _legacy_run_script
    from lammps_pre.templates import render_run_script

    default = render_run_script(None, _site_baseline.state_for('default'))
    for attr, line in (
        ('queue', '#PBS -q None'),
        ('lammps_bin', 'LAMMPS_EXECUTABLE="None"'),
    ):
        state = _site_baseline.state_for('default')
        setattr(state, attr, None)
        text = render_run_script(None, state)
        assert text == _legacy_run_script(None, state), attr
        assert text != default, attr
        assert line in text.split('\n'), attr
    state = _site_baseline.state_for('default')
    state.modules = None
    for render in (render_run_script, _legacy_run_script):
        try:
            render(None, state)
        except TypeError:
            continue
        raise AssertionError(f'{render.__name__} accepted modules None')
    state = _site_baseline.state_for('default')
    state.queue = None
    _, text = _write_all(state)
    assert not _notices(text), text
    state = _site_baseline.state_for('default')
    state.lammps_bin = None
    _, text = _write_all(state)
    _check_notice('None', text, ('LAMMPS binary None (profile: ',))


def test_the_writers_and_recipes_never_reach_the_legacy_body():
    _util.require_numpy()
    from lammpkeeper.domains.fe_oxidation import prep_templates
    from lammpkeeper.prep import get_recipe

    assert callable(getattr(prep_templates, '_legacy_run_script', None))
    saved = prep_templates._legacy_run_script

    def refuse(*args, **kwargs):
        raise AssertionError('legacy run-script body reached')

    prep_templates._legacy_run_script = refuse
    try:
        data, _ = _write_all(_site_baseline.state_for('lammps_bin'))
        assert (
            _site_baseline.digest(data)
            == (test_site_baseline.EXPECTED_RUNSCRIPTS['lammps_bin'][1])
        )
        recipe = get_recipe('fe_oxidation')
        params = recipe.parameters(dict(_prep_baseline.CASES['A']['attrs']))
        recipe.render_run_script(None, params, forcefields.get('ace'))
        assert (
            _site_baseline.digest(_site_baseline.render_argon())
            == (test_site_baseline.EXPECTED_ARGON[1])
        )
    finally:
        prep_templates._legacy_run_script = saved


def test_generic_md_needs_no_prestate_site_holder():
    _util.require_numpy()
    from lammpkeeper.domains.fe_oxidation import prep_state
    from lammpkeeper.prep import get_recipe
    from lammpkeeper.prep.config import load_config
    from lammpkeeper.prep.recipes.generic_md import GenericMdRecipe

    assert not hasattr(GenericMdRecipe, '_site_state')
    config = load_config(_site_baseline.ARGON_CONFIG)
    recipe = get_recipe('generic_md')
    ff = forcefields.build_registry(config['ff_files']).get(config['forcefield'])
    params = recipe.parameters(recipe.config_parameters(config['recipe_config']))
    build = recipe.build(params, ff)
    saved = prep_state.PreState.__init__

    def refuse(self):
        raise AssertionError('generic_md built a PreState')

    prep_state.PreState.__init__ = refuse
    try:
        text = recipe.render_run_script(build, params, ff)
    finally:
        prep_state.PreState.__init__ = saved
    assert (
        _site_baseline.digest(text.encode('utf-8'))
        == (test_site_baseline.EXPECTED_ARGON[1])
    )
