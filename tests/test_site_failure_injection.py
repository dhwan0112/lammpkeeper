import contextlib
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

import _util
from test_job_script_safety import _assert_outputs, _assert_preserved, _executable

from lammpkeeper import sites
from lammpkeeper.domains.fe_oxidation.prep_state import PreState
from lammpkeeper.domains.fe_oxidation.prep_templates import render_run_script
from lammpkeeper.domains.fe_oxidation.prep_writers import get_filenames

PROFILES = ('slurm-generic', 'local')
TOOLS = ('date', 'hostname', 'tee', 'wc', 'dirname', 'cmp')
SLURM_JOB_ID = 'hpc1-job'
NPROCS = '3'
TEST_MODULES = ('testmod/1.0', 'other/2')
SCHEDULER_ENV = {
    'slurm-generic': {
        'SLURM_SUBMIT_DIR': '{work}',
        'SLURM_JOB_ID': SLURM_JOB_ID,
        'SLURM_NTASKS': NPROCS,
        'TEST_JOB_ID': SLURM_JOB_ID,
    },
    'local': {'LKPR_NPROCS': NPROCS},
}
WRAPPER = (
    'job="${TEST_JOB_ID:-local_$$}"; '
    'TEST_SCRATCH="${TEST_SCRATCH:-$TEST_WORK/.lkpr-scratch/$job}"; '
    'TEST_ARCHIVE="$TEST_WORK/failed_$job"; '
    'export TEST_SCRATCH TEST_ARCHIVE; exec /bin/bash "$0"'
)
LMP = 'exit 0\n'
MPIRUN = '''
printf 'mpirun\\n' >> "$TEST_EVENTS"
printf '%s\\n' "$*" > "$TEST_ARGS"
printf '%s\\n' "$PWD" > "$TEST_MARKER"
printf 'trajectory payload\\n' > trajectory.out
printf 'hidden restart payload\\n' > .restart.hidden
mkdir -p nested .hidden-output
printf 'nested payload\\n' > nested/frame.out
printf 'hidden directory payload\\n' > .hidden-output/frame.out
exit "$TEST_LAMMPS_STATUS"
'''
MODULE = '''
printf 'module %s\\n' "$*" >> "$TEST_EVENTS"
if [[ "$1" == load && "$TEST_FAILURE" == module_load ]]; then
    echo "injected module load failure" >&2
    exit 1
fi
exit 0
'''
CP = '''
dest="${!#}"
dest="${dest%/}"
printf 'cp -> %s\\n' "$dest" >> "$TEST_EVENTS"
if [[ "$dest" == "$TEST_SCRATCH" ]]; then
    if [[ "$TEST_FAILURE" == stage_input_cp && "$1" == "$TEST_INPUT" ]] ||
       [[ "$TEST_FAILURE" == stage_required_cp && "$1" == "$TEST_REQUIRED" ]]; then
        echo "injected staging copy failure" >&2
        exit 71
    fi
elif [[ "$TEST_FAILURE" == partial_copyback ]]; then
    /bin/cp "$TEST_SCRATCH/trajectory.out" "$dest"/ || exit 77
    echo "injected partial result copy failure" >&2
    exit 72
elif [[ "$TEST_FAILURE" == copyback_cp || "$TEST_FAILURE" == archive_cp ]]; then
    echo "injected result copy failure" >&2
    exit 72
fi
exec /bin/cp "$@"
'''
MKDIR = '''
dest="${!#}"
dest="${dest%/}"
printf 'mkdir -> %s\\n' "$dest" >> "$TEST_EVENTS"
if [[ "$TEST_FAILURE" == stage_mkdir && "$dest" == "$TEST_SCRATCH" ]] ||
   [[ "$TEST_FAILURE" == stage_parent_mkdir && "$dest" == "${TEST_SCRATCH%/*}" ]] ||
   [[ "$TEST_FAILURE" == archive_mkdir && "$dest" == "$TEST_ARCHIVE" ]]; then
    echo "injected mkdir failure" >&2
    exit 73
fi
exec /bin/mkdir "$@"
'''
RM = '''
printf 'rm\\n' >> "$TEST_EVENTS"
if [[ "$TEST_FAILURE" == cleanup_rm ]]; then
    echo "injected cleanup rm failure" >&2
    exit 75
fi
exec /bin/rm "$@"
'''
BASH_ENV = '''
cd() {
    if [[ "$TEST_FAILURE" == stage_cd && "$1" == "$TEST_SCRATCH" ]]; then
        echo "injected cd failure" >&2
        return 74
    fi
    if [[ "$TEST_FAILURE" == cleanup_cd && "$PWD" == "$TEST_SCRATCH" &&
          "$1" != "$TEST_SCRATCH" ]]; then
        echo "injected cleanup cd failure" >&2
        return 76
    fi
    builtin cd "$@"
}
'''
STUBS = {'lmp': LMP, 'module': MODULE, 'mpirun': MPIRUN}
PRECREATED = ('existing_scratch', 'symlink_scratch')


def _modules_profile(site, verify):
    data = sites.get(site).to_dict()
    data['name'] = f'{site}-modules'
    data['description'] = f'test profile: {site} with a modules section'
    data['modules'] = {
        'init': None,
        'purge': True,
        'load': list(TEST_MODULES),
        'verify': verify,
    }
    return sites.SiteProfile(data, f'<test {site}-modules>')


def _state(profile, lammps_bin=None):
    state = PreState()
    state._select_site(profile)
    if lammps_bin is not None:
        state.lammps_bin = lammps_bin
    return state


def _tools(directory):
    directory.mkdir()
    for tool in TOOLS:
        found = shutil.which(tool, path='/usr/bin:/bin')
        assert found is not None, f'{tool} not found in /usr/bin or /bin'
        (directory / tool).symlink_to(found)


def _job_id(log):
    for line in log.splitlines():
        if line.startswith('Job ID: '):
            return line[len('Job ID: ') :]
    return None


@contextlib.contextmanager
def _run_job(
    site,
    failure='',
    lammps_status=0,
    override=False,
    profile=None,
    lammps_bin=None,
    missing=(),
    unexecutable=(),
    extra_env=None,
):
    profile = sites.get(site) if profile is None else profile
    with tempfile.TemporaryDirectory(prefix='lkpr_s5_') as tmp:
        root = Path(tmp)
        work = root / 'work directory'
        home = root / 'home'
        bin_dir = root / 'bin'
        tools = root / 'tools'
        for directory in (work, home, bin_dir):
            directory.mkdir()
        _tools(tools)
        events = root / 'events.log'
        marker = root / 'mpirun.called'
        args = root / 'mpirun.args'
        override = override or (site == 'local' and failure in PRECREATED)
        scratch = None
        if override:
            scratch = root / 'scratch root' / 'test-user' / 'override-job'
        elif site == 'slurm-generic':
            scratch = work / '.lkpr-scratch' / SLURM_JOB_ID
        existing_target = scratch
        if failure in PRECREATED:
            if failure == 'symlink_scratch':
                existing_target = root / 'unrelated existing directory'
                existing_target.mkdir()
                scratch.parent.mkdir(parents=True)
                scratch.symlink_to(existing_target, target_is_directory=True)
            else:
                scratch.mkdir(parents=True)
            (existing_target / 'previous-result').write_text('do not overwrite\n')

        if lammps_bin is not None:
            lammps_bin = lammps_bin.format(root=root)
        state = _state(profile, lammps_bin)
        names = get_filenames(state)
        for name in (
            names['input'],
            names['data'],
            names['regions'],
            state.ff['potential_file'],
        ):
            (work / name).write_text('staged input: ' + name + '\n')

        for name, body in STUBS.items():
            if name in unexecutable:
                (bin_dir / name).write_text('#!/bin/bash\n' + body)
            elif name not in missing:
                _executable(bin_dir / name, body)
        _executable(bin_dir / 'cp', CP)
        _executable(bin_dir / 'mkdir', MKDIR)
        _executable(bin_dir / 'rm', RM)
        (root / 'not-executable-lmp').write_text('#!/bin/bash\nexit 0\n')
        bash_env = root / 'bash_env'
        bash_env.write_text(BASH_ENV)
        path = f'{bin_dir}:{tools}'
        env = {
            'HOME': str(home),
            'USER': 'test-user',
            'PATH': path,
            'BASH_ENV': str(bash_env),
            'TEST_FAILURE': failure,
            'TEST_LAMMPS_STATUS': str(lammps_status),
            'TEST_WORK': str(work),
            'TEST_INPUT': str(work / names['input']),
            'TEST_REQUIRED': str(work / names['regions']),
            'TEST_EVENTS': str(events),
            'TEST_MARKER': str(marker),
            'TEST_ARGS': str(args),
        }
        for key, value in SCHEDULER_ENV[site].items():
            env[key] = value.format(work=work)
        if override:
            env['LKPR_SCRATCH'] = str(scratch)
            env['TEST_SCRATCH'] = str(scratch)
        if failure == 'relative_scratch':
            env['LKPR_SCRATCH'] = 'relative scratch'
        env.update(extra_env or {})
        rendered = render_run_script(None, state)
        syntax = subprocess.run(
            ['/bin/bash', '-n'],
            input=rendered,
            text=True,
            capture_output=True,
            env=env,
            timeout=10,
        )
        assert syntax.returncode == 0, syntax.stderr
        script = root / 'run.sh'
        script.write_text(rendered)
        result = subprocess.run(
            ['/bin/bash', '-c', WRAPPER, str(script)],
            cwd=root if site == 'slurm-generic' else work,
            env=env,
            text=True,
            capture_output=True,
            timeout=15,
        )
        log = (work / 'run.log').read_text()
        assert 'command not found' not in log, log
        job_id = _job_id(log)
        if site == 'slurm-generic':
            assert job_id == SLURM_JOB_ID, log
        else:
            assert job_id is not None and job_id.startswith('local_'), log
        if scratch is None:
            scratch = work / '.lkpr-scratch' / job_id
            existing_target = scratch
        yield SimpleNamespace(
            result=result,
            rendered=rendered,
            root=root,
            work=work,
            bin_dir=bin_dir,
            path=path,
            scratch=scratch,
            scratch_parent=work / '.lkpr-scratch',
            archive=work / f'failed_{job_id}',
            job_id=job_id,
            marker=marker,
            args=args.read_text() if args.exists() else '',
            log=log,
            existing_target=existing_target,
            events=events.read_text() if events.exists() else '',
            input_name=names['input'],
        )


def _assert_stopped_before_scratch(job, message):
    assert job.result.returncode == 1, job.log
    assert message in job.log, job.log
    assert 'Success:' not in job.log, job.log
    assert '=== File Check ===' not in job.log, job.log
    assert '=== 2. Scratch ===' not in job.log, job.log
    assert 'mkdir ->' not in job.events and 'cp ->' not in job.events, job.events
    assert 'mpirun' not in job.events and not job.marker.exists(), job.events
    assert not job.scratch_parent.exists(), 'scratch parent created before the checks'
    assert not job.scratch.exists(), 'scratch created before the checks'


def _assert_success(job, lammps):
    assert job.result.returncode == 0, job.log
    assert job.marker.read_text().strip() == str(job.scratch)
    _assert_outputs(job.work)
    assert not job.scratch.exists(), 'verified copy should allow scratch cleanup'
    assert 'Success:' in job.log, job.log
    assert f'Cores: {NPROCS}' in job.log, job.log
    assert f'LAMMPS: {lammps}' in job.log, job.log
    words = job.args.split()
    assert words[:3] == ['-np', NPROCS, lammps], job.args
    assert words[-2:] == ['-in', job.input_name], job.args


def test_renders_are_the_profiles_own_text():
    for site in PROFILES:
        text = render_run_script(None, _state(sites.get(site)))
        assert 'tdir="${LKPR_SCRATCH:-$CurrDir/.lkpr-scratch/$JOBID}"' in text
        assert 'LAMMPS_EXECUTABLE=$(command -v lmp) || ' in text
        assert 'command -v mpirun >/dev/null 2>&1 || ' in text
        assert 'mpirun -np "$NPROCS" "$LAMMPS_EXECUTABLE"' in text
        for absent in ('/hpctmp', 'PBS', 'module', 'which lmp', 'None'):
            assert absent not in text, (site, absent)


def test_success_copies_hidden_outputs_before_cleanup():
    for site in PROFILES:
        with _run_job(site) as job:
            _assert_success(job, str(job.bin_dir / 'lmp'))
            assert job.scratch.parent == job.work / '.lkpr-scratch', job.scratch


def test_scratch_override_is_used_instead_of_the_profile_default():
    for site in PROFILES:
        with _run_job(site, override=True) as job:
            _assert_success(job, str(job.bin_dir / 'lmp'))
            assert job.scratch.parent.name == 'test-user', job.scratch
            assert not job.scratch_parent.exists()
        with _run_job(site, 'copyback_cp', override=True) as job:
            assert 'injected result copy failure' in job.log, job.log
            _assert_preserved(job)


def test_configured_lammps_path_is_launched():
    for site in PROFILES:
        with _run_job(site, lammps_bin='{root}/bin/lmp') as job:
            _assert_success(job, str(job.bin_dir / 'lmp'))
            assert 'command -v lmp' not in job.rendered


def test_successful_lammps_failed_copyback_preserves_scratch():
    for site in PROFILES:
        with _run_job(site, 'copyback_cp') as job:
            assert job.marker.exists(), 'LAMMPS stub was not called'
            assert 'injected result copy failure' in job.log, job.log
            _assert_preserved(job)
            assert not (job.work / 'trajectory.out').exists()


def test_failed_lammps_archives_hidden_outputs_and_keeps_exit_status():
    for site in PROFILES:
        with _run_job(site, lammps_status=37) as job:
            assert job.result.returncode == 37, job.log
            _assert_outputs(job.archive)
            assert not job.scratch.exists(), 'successful archive should allow cleanup'
            assert 'Success:' not in job.log, job.log
            assert str(job.archive) in job.log, job.log
            assert not (job.work / 'trajectory.out').exists()


def test_partial_copyback_preserves_complete_scratch():
    for site in PROFILES:
        with _run_job(site, 'partial_copyback') as job:
            assert 'injected partial result copy failure' in job.log, job.log
            _assert_preserved(job)
            assert (job.work / 'trajectory.out').read_text() == 'trajectory payload\n'
            assert not (job.work / '.restart.hidden').exists()


def test_relative_scratch_is_rejected_before_staging():
    for site in PROFILES:
        with _run_job(site, 'relative_scratch') as job:
            assert job.result.returncode != 0, job.log
            assert 'scratch path must be absolute' in job.log, job.log
            assert not job.marker.exists()
            assert not (job.work / 'relative scratch').exists()
            assert not job.scratch.exists()


def test_failed_lammps_failed_archive_copy_preserves_scratch():
    for site in PROFILES:
        with _run_job(site, 'archive_cp', lammps_status=37) as job:
            assert 'injected result copy failure' in job.log, job.log
            _assert_preserved(job)
            assert job.result.returncode == 37, job.log
            assert not (job.archive / 'trajectory.out').exists()


def test_failed_lammps_failed_archive_mkdir_preserves_scratch():
    for site in PROFILES:
        with _run_job(site, 'archive_mkdir', lammps_status=37) as job:
            assert 'injected mkdir failure' in job.log, job.log
            _assert_preserved(job)
            assert not job.archive.exists()
            assert f'cp -> {job.archive}' not in job.events, job.events


def _assert_staging_failure(failure, message, created):
    for site in PROFILES:
        with _run_job(site, failure) as job:
            assert message in job.log, job.log
            assert not job.marker.exists(), f'LAMMPS ran after {failure}: {job.log}'
            assert job.result.returncode == 1, job.log
            assert 'Success:' not in job.log, job.log
            assert (job.work / 'run.log').is_file()
            kept = f'Scratch kept for manual recovery (if created): {job.scratch}'
            assert kept in job.log, job.log
            if created:
                assert job.scratch.is_dir(), f'scratch removed after {failure}'
                assert (job.scratch / '.lkpr-claim').is_file()
                assert (job.scratch / job.input_name).is_file() == (
                    failure != 'stage_input_cp'
                )
            else:
                assert not job.scratch.exists(), job.log
                assert job.scratch_parent.exists() == (failure == 'stage_mkdir')


def test_stage_mkdir_failure_prevents_lammps():
    _assert_staging_failure('stage_mkdir', 'injected mkdir failure', False)


def test_stage_parent_mkdir_failure_prevents_lammps():
    _assert_staging_failure('stage_parent_mkdir', 'injected mkdir failure', False)


def test_stage_input_copy_failure_prevents_lammps():
    _assert_staging_failure('stage_input_cp', 'injected staging copy failure', True)


def test_stage_required_copy_failure_prevents_lammps():
    _assert_staging_failure('stage_required_cp', 'injected staging copy failure', True)


def test_stage_cd_failure_prevents_lammps():
    _assert_staging_failure('stage_cd', 'injected cd failure', True)


def _assert_existing_scratch_rejected(failure):
    for site in PROFILES:
        with _run_job(site, failure) as job:
            assert not job.marker.exists(), f'LAMMPS reused existing scratch: {job.log}'
            assert job.result.returncode != 0, job.log
            assert (
                job.existing_target / 'previous-result'
            ).read_text() == 'do not overwrite\n'
            assert sorted(path.name for path in job.existing_target.iterdir()) == [
                'previous-result'
            ], 'existing scratch contents were changed'
            assert 'Success:' not in job.log, job.log
            assert str(job.scratch) in job.log, 'rejection must identify scratch path'
            if failure == 'symlink_scratch':
                assert job.scratch.is_symlink(), 'pre-existing symlink was removed'


def test_existing_scratch_is_not_reused_or_deleted():
    _assert_existing_scratch_rejected('existing_scratch')


def test_symlink_scratch_is_not_followed_or_deleted():
    _assert_existing_scratch_rejected('symlink_scratch')


def test_cleanup_rm_failure_returns_nonzero_and_keeps_copied_results():
    for site in PROFILES:
        with _run_job(site, 'cleanup_rm') as job:
            assert 'injected cleanup rm failure' in job.log, job.log
            assert job.result.returncode != 0, f'cleanup failure returned 0: {job.log}'
            _assert_outputs(job.work)
            _assert_outputs(job.scratch)
            assert str(job.scratch) in job.log, 'cleanup error must identify scratch'


def test_cleanup_cd_failure_keeps_scratch_without_attempting_rm():
    for site in PROFILES:
        with _run_job(site, 'cleanup_cd') as job:
            assert 'injected cleanup cd failure' in job.log, job.log
            assert job.result.returncode != 0, job.log
            _assert_outputs(job.work)
            _assert_outputs(job.scratch)
            assert 'rm\n' not in job.events, 'cleanup continued after failed cd'
            assert str(job.scratch) in job.log, 'cleanup error must identify scratch'


def test_missing_lmp_stops_before_scratch():
    for site in PROFILES:
        with _run_job(site, missing=('lmp',)) as job:
            assert shutil.which('lmp', path=job.path) is None
            _assert_stopped_before_scratch(job, 'Error: lmp not found on PATH')


def test_missing_configured_lmp_stops_without_a_path_fallback():
    for site in PROFILES:
        with _run_job(site, lammps_bin='{root}/missing/lmp') as job:
            assert shutil.which('lmp', path=job.path) == str(job.bin_dir / 'lmp')
            _assert_stopped_before_scratch(
                job,
                'Error: LAMMPS executable not found or not executable: '
                f'{job.root}/missing/lmp',
            )


def test_non_executable_configured_lmp_stops_before_scratch():
    for site in PROFILES:
        with _run_job(site, lammps_bin='{root}/not-executable-lmp') as job:
            _assert_stopped_before_scratch(
                job,
                'Error: LAMMPS executable not found or not executable: '
                f'{job.root}/not-executable-lmp',
            )


def test_non_executable_lmp_on_path_stops_before_scratch():
    for site in PROFILES:
        with _run_job(site, unexecutable=('lmp',)) as job:
            assert (job.bin_dir / 'lmp').is_file()
            _assert_stopped_before_scratch(
                job,
                'Error: LAMMPS executable not found or not executable: '
                f'{job.bin_dir}/lmp',
            )


def test_missing_mpirun_stops_before_scratch():
    for site in PROFILES:
        with _run_job(site, missing=('mpirun',)) as job:
            assert shutil.which('mpirun', path=job.path) is None
            _assert_stopped_before_scratch(job, 'Error: mpirun not found on PATH')


def test_failing_module_load_stops_before_scratch():
    names = ' '.join(TEST_MODULES)
    for site in PROFILES:
        for verify in (True, False):
            profile = _modules_profile(site, verify)
            with _run_job(site, 'module_load', profile=profile) as job:
                _assert_stopped_before_scratch(
                    job, f'Error: module load failed: {names}'
                )
                assert 'injected module load failure' in job.log, job.log
                assert job.events.startswith(f'module purge\nmodule load {names}\n'), (
                    job.events
                )
                assert 'Error: module not loaded' not in job.log, job.log


def test_module_missing_from_loadedmodules_stops_before_scratch():
    for site in PROFILES:
        profile = _modules_profile(site, True)
        with _run_job(site, profile=profile) as job:
            _assert_stopped_before_scratch(
                job, f'Error: module not loaded: {TEST_MODULES[0]}'
            )
        with _run_job(
            site, profile=profile, extra_env={'LOADEDMODULES': TEST_MODULES[0]}
        ) as job:
            _assert_stopped_before_scratch(
                job, f'Error: module not loaded: {TEST_MODULES[1]}'
            )


def test_modules_profile_runs_when_the_modules_load():
    loaded = {'LOADEDMODULES': 'base/1:' + ':'.join(TEST_MODULES)}
    for site in PROFILES:
        for verify, extra in ((True, loaded), (False, None)):
            profile = _modules_profile(site, verify)
            with _run_job(site, profile=profile, extra_env=extra) as job:
                _assert_success(job, str(job.bin_dir / 'lmp'))
                assert f'module load {" ".join(TEST_MODULES)}\n' in job.events


def _renders():
    renders = {}
    for site in PROFILES:
        renders[site] = render_run_script(None, _state(sites.get(site)))
        renders[f'{site} path'] = render_run_script(
            None, _state(sites.get(site), '/opt/lammps/bin/lmp')
        )
        for verify in (True, False):
            renders[f'{site} modules verify={verify}'] = render_run_script(
                None, _state(_modules_profile(site, verify))
            )
    return renders


def test_renders_pass_bash_n():
    for name, text in _renders().items():
        proc = subprocess.run(
            ['bash', '-n'], input=text, text=True, capture_output=True, timeout=10
        )
        assert proc.returncode == 0, (name, proc.stderr)


def test_renders_pass_shellcheck():
    _util.require(shutil.which('shellcheck') is not None, 'shellcheck not installed')
    with tempfile.TemporaryDirectory(prefix='lkpr_s5_sc_') as tmp:
        for index, (name, text) in enumerate(sorted(_renders().items())):
            path = Path(tmp) / f'run{index}.sh'
            path.write_text(text)
            proc = subprocess.run(
                ['shellcheck', '--severity=warning', str(path)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            assert proc.returncode == 0, (name, proc.stdout + proc.stderr)
