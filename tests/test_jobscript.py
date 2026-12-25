import contextlib
import dataclasses
import difflib
import io
import os
import shutil
import subprocess
import tempfile

import _prep_baseline
import _site_baseline
import _util
import test_prep_baseline
import test_site_baseline

from lammpkeeper import sites
from lammpkeeper.prep.jobscript import Job, render_job_script
from lammpkeeper.sites import SiteError, SiteProfile

STRICT_LINES = (
    'module load gcc/9.2.0 openmpi/4.1.2 || { echo "Error: module load failed: '
    'gcc/9.2.0 openmpi/4.1.2"; exit 1; }',
    'for lkpr_module in gcc/9.2.0 openmpi/4.1.2; do',
    '    case ":${LOADEDMODULES:-}:" in',
    '        *":$lkpr_module:"*|*":$lkpr_module/"*) ;;',
    '        *) echo "Error: module not loaded: $lkpr_module"; exit 1 ;;',
    '    esac',
    'done',
    'export LD_LIBRARY_PATH="/app1/centos7/gnu/gcc-9.2.0/lib64:/usr/lib64'
    '${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"',
    'if [ ! -x "$LAMMPS_EXECUTABLE" ]; then echo "Error: LAMMPS executable not '
    'found or not executable: $LAMMPS_EXECUTABLE"; exit 1; fi',
    'command -v mpirun >/dev/null 2>&1 || { echo "Error: mpirun not found on PATH"; '
    'exit 1; }',
)
LEGACY_ONLY_LINES = (
    'module load gcc/9.2.0 openmpi/4.1.2 2>/dev/null || echo "Warning: module load '
    'failed"',
    'export LD_LIBRARY_PATH="/app1/centos7/gnu/gcc-9.2.0/lib64:/usr/lib64:'
    '${LD_LIBRARY_PATH}"',
    'if [ ! -x "$LAMMPS_EXECUTABLE" ]; then',
    '    LAMMPS_EXECUTABLE=$(which lmp 2>/dev/null || which lmp_mpi 2>/dev/null)',
    '    if [ -z "$LAMMPS_EXECUTABLE" ]; then echo "Error: LAMMPS not found"; '
    'exit 1; fi',
    'fi',
)


def fe_job(state, overrides=True):
    from lammpkeeper.domains.fe_oxidation import prep_templates

    entry = prep_templates._entry(state)
    names = prep_templates.get_filenames(state)
    required = [names['data'], names['regions']]
    required.extend(item['name'] for item in entry.potential_files.values())
    version = prep_templates._reaxff_version(entry)
    if entry.family == 'ace':
        lammps_vars = f'-var T {state.temperature} -var SEED {state.velocity_seed}'
    elif entry.family == 'reaxff' and version is not None:
        lammps_vars = f'-var T {state.temperature} -var FF {version}'
    else:
        lammps_vars = f'-var T {state.temperature}'
    user = (
        {
            'queue': state.queue,
            'modules': state.modules,
            'lammps_bin': state.lammps_bin,
        }
        if overrides
        else {}
    )
    return Job(
        input_name=names['input'],
        required=required,
        lammps_vars=lammps_vars,
        job_name=state.get_job_name(),
        ncpus=state.get_ncpus(),
        memory_gb=state.get_memory_gb(),
        walltime_hr=state.get_walltime_hr(),
        **user,
    )


def _old(state, build):
    from lammpkeeper.domains.fe_oxidation.prep_templates import _legacy_run_script

    return _legacy_run_script(build, state)


def _build(state):
    from lammps_pre.builders import build_all

    with contextlib.redirect_stdout(io.StringIO()):
        return build_all(state)


def _nus():
    return sites.get('nus-pbs')


def _digest(text):
    return _site_baseline.digest(text.encode('utf-8'))


def _variant(base, change, name):
    data = base.to_dict()
    data['name'] = name
    change(data)
    return SiteProfile(data, f'<{name}>')


def _strict_nus():
    def change(data):
        data['checks'] = 'strict'
        data['environment'][-1] = {
            'name': 'LD_LIBRARY_PATH',
            'prepend': ['/app1/centos7/gnu/gcc-9.2.0/lib64', '/usr/lib64'],
        }

    return _variant(_nus(), change, 'nus-pbs-strict')


def _bash_n(text):
    _util.require(shutil.which('bash') is not None, 'bash not installed')
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'run.sh')
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(text)
        out = subprocess.run(['bash', '-n', path], capture_output=True, text=True)
    return out.returncode, out.stderr


def _shellcheck(text):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'run.sh')
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(text)
        out = subprocess.run(
            ['shellcheck', '--severity=warning', path], capture_output=True, text=True
        )
    return out.returncode, out.stdout + out.stderr


def _ace_job(**changes):
    return dataclasses.replace(
        fe_job(_prep_baseline.make_state('ace', 'A'), overrides=False), **changes
    )


def _new_profile_renders():
    job = _ace_job()
    return {
        'slurm-generic': render_job_script(job, sites.get('slurm-generic')),
        'slurm-generic+queue': render_job_script(
            dataclasses.replace(job, queue='debug'), sites.get('slurm-generic')
        ),
        'local': render_job_script(job, sites.get('local')),
        'nus-pbs-strict': render_job_script(job, _strict_nus()),
    }


def test_nus_pbs_equals_render_run_script_for_the_six_frozen_files():
    _util.require_numpy()
    problems = []
    for preset in _prep_baseline.PRESETS:
        for case in ('A', 'B'):
            state = _prep_baseline.make_state(preset, case)
            old = _old(state, _build(state))
            frozen = test_prep_baseline.EXPECTED_HASHES[(preset, case)]['runscript'][1]
            for overrides in (True, False):
                new = render_job_script(fe_job(state, overrides), _nus())
                if new != old:
                    problems.append(f'{preset} {case} overrides={overrides}')
                if _digest(new) != frozen:
                    problems.append(f'{preset} {case} overrides={overrides}: hash')
    assert not problems, problems


def test_nus_pbs_equals_render_run_script_for_every_s0_override_on_the_state():
    _util.require_numpy()
    build = _site_baseline.shared_build()
    problems = []
    for case in _site_baseline.OVERRIDES:
        state = _site_baseline.state_for(case)
        old = _old(state, build)
        new = render_job_script(fe_job(state), _nus())
        if new != old:
            problems.append(f'{case}: differs')
        if _digest(new) != test_site_baseline.EXPECTED_RUNSCRIPTS[case][1]:
            problems.append(f'{case}: not the frozen S0 hash')
    assert not problems, problems


def test_nus_pbs_equals_render_run_script_for_every_s0_override_from_a_config():
    _util.require_numpy()
    from lammpkeeper.domains.fe_oxidation.prep_recipe import RECIPE

    build = _site_baseline.shared_build()
    problems = []
    for case in _site_baseline.OVERRIDES:
        config = _site_baseline.config_for(case)
        state = RECIPE.parameters(
            RECIPE.config_parameters({'parameters': config['parameters']})
        )
        state.set_ff(config['forcefield'])
        old = _old(state, build)
        new = render_job_script(fe_job(state), _nus())
        if new != old:
            problems.append(f'{case}: differs')
        if _digest(new) != test_site_baseline.EXPECTED_RUNSCRIPTS[case][1]:
            problems.append(f'{case}: not the frozen S0 hash')
    assert not problems, problems


def test_default_state_needs_no_user_values():
    _util.require_numpy()
    state = _site_baseline.state_for('default')
    old = _old(state, _site_baseline.shared_build())
    assert render_job_script(fe_job(state, overrides=False), _nus()) == old


def test_nus_pbs_equals_the_generic_md_argon_runscript():
    _util.require_numpy()
    from lammpkeeper.forcefields import build_registry
    from lammpkeeper.prep import get_recipe
    from lammpkeeper.prep.config import load_config
    from lammpkeeper.prep.recipes import generic_md

    config = load_config(_site_baseline.ARGON_CONFIG)
    recipe = get_recipe('generic_md')
    ff = build_registry(config['ff_files']).get(config['forcefield'])
    params = recipe.parameters(recipe.config_parameters(config['recipe_config']))
    build = recipe.build(params, ff)
    from lammpkeeper.domains.fe_oxidation.prep_state import PreState
    from lammpkeeper.domains.fe_oxidation.prep_templates import _legacy_run_script

    names = recipe.filenames(ff)
    holder = PreState()
    holder.set_ff_entry(ff)
    required = [names['data']] + [item['name'] for item in ff.potential_files.values()]
    lammps_vars = generic_md._lammps_vars(generic_md._resolved_protocol(params, ff))
    job_name = f'{ff.short_name}_md_{build.n_atoms}'
    old = _legacy_run_script(
        build,
        holder,
        names=names,
        required=required,
        lammps_vars=lammps_vars,
        job_name=job_name,
    )
    job = Job(
        input_name=names['input'],
        required=required,
        lammps_vars=lammps_vars,
        job_name=job_name,
        ncpus=holder.get_ncpus(),
        memory_gb=holder.get_memory_gb(),
        walltime_hr=holder.get_walltime_hr(),
    )
    new = render_job_script(job, _nus())
    assert new == old
    assert _digest(new) == test_site_baseline.EXPECTED_ARGON[1]
    assert recipe.render_run_script(build, params, ff) == old


def test_new_profiles_and_the_strict_variant_pass_bash_n():
    _util.require_numpy()
    for name, text in _new_profile_renders().items():
        code, err = _bash_n(text)
        assert code == 0, (name, err)


def test_new_profiles_and_the_strict_variant_pass_shellcheck():
    _util.require_numpy()
    _util.require(shutil.which('shellcheck') is not None, 'shellcheck not installed')
    for name, text in _new_profile_renders().items():
        code, out = _shellcheck(text)
        assert code == 0, (name, out)


def test_new_profile_renders_hold_their_site_lines_and_no_nus_text():
    _util.require_numpy()
    renders = _new_profile_renders()
    slurm = renders['slurm-generic'].split('\n')
    local = renders['local'].split('\n')
    assert slurm[1:8] == [
        '#SBATCH --job-name=ace_o2_4_300K',
        '#SBATCH --nodes=1',
        '#SBATCH --ntasks=48',
        '#SBATCH --mem=96G',
        '#SBATCH --time=120:00:00',
        '#SBATCH --output=slurm_output.log',
        'lammps_input_script="ace_oxidation.in"',
    ]
    assert '#SBATCH --partition=debug' in renders['slurm-generic+queue'].split('\n')
    assert local[:2] == ['#!/bin/bash', 'lammps_input_script="ace_oxidation.in"']
    for name, lines in (('slurm-generic', slurm), ('local', local)):
        text = '\n'.join(lines)
        for absent in (
            'PBS',
            '/hpctmp',
            'gcc-9.2.0',
            'module ',
            'colo-chmlu',
            'which lmp',
        ):
            assert absent not in text, (name, absent)
        for present in (
            'LAMMPS_EXECUTABLE=$(command -v lmp) || { echo "Error: lmp not found on '
            'PATH"; exit 1; }',
            'command -v mpirun >/dev/null 2>&1 || { echo "Error: mpirun not found on '
            'PATH"; exit 1; }',
            'export OMP_NUM_THREADS=1',
            'tdir="${LKPR_SCRATCH:-$CurrDir/.lkpr-scratch/$JOBID}"',
            'mpirun -np "$NPROCS" "$LAMMPS_EXECUTABLE" $LAMMPS_VARS -in '
            '"$lammps_input_script" &',
        ):
            assert present in lines, (name, present)
    assert 'CurrDir="${SLURM_SUBMIT_DIR:-$(pwd)}"' in slurm
    assert 'JOBID="${SLURM_JOB_ID:-local_$$}"' in slurm
    assert 'NPROCS=${SLURM_NTASKS:-48}' in slurm
    assert 'CurrDir="$(pwd)"' in local and 'JOBID="local_$$"' in local
    assert 'NPROCS=${LKPR_NPROCS:-48}' in local
    nus = render_job_script(_ace_job(), _nus()).split('\n')
    assert len(slurm) < len(nus) and len(local) < len(slurm)
    assert slurm[-30:] == nus[-30:] == local[-30:]


def test_strict_variant_changes_only_the_adr_lines():
    _util.require_numpy()
    job = _ace_job()
    legacy = render_job_script(job, _nus()).split('\n')
    strict = render_job_script(job, _strict_nus()).split('\n')
    matcher = difflib.SequenceMatcher(None, legacy, strict, autojunk=False)
    removed = []
    added = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != 'equal':
            removed += legacy[i1:i2]
            added += strict[j1:j2]
    assert removed == list(LEGACY_ONLY_LINES), removed
    assert added == list(STRICT_LINES), added


def _changed_lines(old, new):
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    removed = []
    added = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != 'equal':
            removed += old[i1:i2]
            added += new[j1:j2]
    return removed, added


def test_strict_variant_without_verify_drops_only_the_module_loop():
    _util.require_numpy()
    job = _ace_job()
    legacy = render_job_script(job, _nus()).split('\n')
    no_verify = _variant(
        _strict_nus(), lambda d: d['modules'].update(verify=False), 'no-verify'
    )
    lines = render_job_script(job, no_verify).split('\n')
    removed, added = _changed_lines(legacy, lines)
    assert removed == list(LEGACY_ONLY_LINES), removed
    assert added == [STRICT_LINES[0]] + list(STRICT_LINES[7:]), added
    assert not any('lkpr_module' in line for line in lines)
    assert 'LOADEDMODULES' not in '\n'.join(lines)


def test_purge_false_drops_only_the_module_purge_line():
    _util.require_numpy()
    job = _ace_job()
    legacy = render_job_script(job, _nus()).split('\n')
    assert 'module purge 2>/dev/null' in legacy
    for base in (_nus(), _strict_nus()):
        with_purge = render_job_script(job, base).split('\n')
        no_purge = _variant(
            base, lambda d: d['modules'].update(purge=False), 'no-purge'
        )
        lines = render_job_script(job, no_purge).split('\n')
        assert _changed_lines(with_purge, lines) == (
            ['module purge 2>/dev/null'],
            [],
        )
        assert not any('module purge' in line for line in lines)


def test_a_doubled_at_sign_in_a_header_line_renders_as_one():
    _util.require_numpy()
    escaped = _variant(
        _nus(),
        lambda d: d['scheduler']['header'].extend(
            ['#PBS -M me@@example.org', '#PBS -N @job_name@@@x']
        ),
        'escaped',
    )
    lines = render_job_script(_ace_job(job_name='j1'), escaped).split('\n')
    assert '#PBS -M me@example.org' in lines, lines[:10]
    assert '#PBS -N j1@x' in lines, lines[:10]
    assert not any('@@' in line for line in lines[:10])


def test_missing_resources_take_the_profile_fallbacks():
    _util.require_numpy()
    job = _ace_job(ncpus=None, memory_gb=None, walltime_hr=None)
    nus = render_job_script(job, _nus()).split('\n')
    assert '#PBS -l select=1:ncpus=24:mpiprocs=24:mem=48gb' in nus
    assert '#PBS -l walltime=72:00:00' in nus
    slurm = render_job_script(job, sites.get('slurm-generic')).split('\n')
    assert '#SBATCH --ntasks=1' in slurm and '#SBATCH --mem=4G' in slurm
    assert '#SBATCH --time=1:00:00' in slurm and 'NPROCS=${SLURM_NTASKS:-1}' in slurm


def test_a_header_placeholder_without_a_value_and_modules_without_a_section_fail():
    _util.require_numpy()
    no_queue = _variant(_nus(), lambda d: d.update(queue=None), 'no-queue')
    try:
        render_job_script(_ace_job(), no_queue)
    except SiteError as exc:
        assert "'#PBS -q @queue@'" in str(exc) and '<no-queue>' in str(exc), str(exc)
    else:
        raise AssertionError('missing queue rendered')
    text = render_job_script(_ace_job(queue='short'), no_queue)
    assert '#PBS -q short\n' in text
    try:
        render_job_script(_ace_job(modules=['foo/1.0']), sites.get('local'))
    except SiteError as exc:
        assert 'no modules section' in str(exc) and "['foo/1.0']" in str(exc)
    else:
        raise AssertionError('modules without a section rendered')


def test_user_values_are_rendered_as_given():
    _util.require_numpy()
    job = _ace_job(
        queue='q.1', modules=['a/1', 'b/2'], lammps_bin='/opt/my lmp/lmp', job_name='x'
    )
    lines = render_job_script(job, _nus()).split('\n')
    assert '#PBS -q q.1' in lines and '#PBS -N x' in lines
    assert (
        'module load a/1 b/2 2>/dev/null || echo "Warning: module load failed"' in lines
    )
    assert 'LAMMPS_EXECUTABLE="/opt/my lmp/lmp"' in lines
    strict = render_job_script(
        dataclasses.replace(job, lammps_bin='/x/lmp'), _strict_nus()
    )
    assert 'LAMMPS_EXECUTABLE="/x/lmp"' in strict.split('\n')
    command = render_job_script(_ace_job(lammps_bin='/x/lmp'), sites.get('local'))
    assert 'command -v lmp)' not in command
    assert 'LAMMPS_EXECUTABLE="/x/lmp"' in command.split('\n')


def test_job_is_frozen_and_keeps_tuples():
    job = Job('in', ['a', 'b'], '', 'j', modules=['m/1'])
    assert job.required == ('a', 'b') and job.modules == ('m/1',)
    try:
        job.queue = 'x'
    except dataclasses.FrozenInstanceError:
        pass
    else:
        raise AssertionError('Job is mutable')


def test_an_empty_user_module_list_renders_as_today():
    _util.require_numpy()
    state = _site_baseline.state_for('default')
    state.modules = []
    old = _old(state, _site_baseline.shared_build())
    new = render_job_script(fe_job(state), _nus())
    assert new == old
    assert 'module load  2>/dev/null || echo "Warning: module load failed"\n' in new
