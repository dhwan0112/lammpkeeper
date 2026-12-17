import os
import subprocess
import tempfile
from pathlib import Path

from test_copyback_safety import _executable, _isolated_render
from lammps_pre.state import PreState
from lammps_pre.writers import get_filenames


def _run(seed):
    with tempfile.TemporaryDirectory(prefix='lkpr_runlog_') as tmp:
        root = Path(tmp)
        work, home, bins = (root / name for name in ('work dir', 'home', 'bin'))
        for path in (work, home, bins):
            path.mkdir()
        state = PreState()
        state.set_ff('ace')
        state.lammps_bin = str(bins / 'lmp')
        names = get_filenames(state)
        for name in (
            names['input'],
            names['data'],
            names['regions'],
            state.ff['potential_file'],
        ):
            (work / name).write_text('staged ' + name + '\n')
        _executable(bins / 'module', 'exit 0\n')
        _executable(bins / 'lmp', 'exit 99\n')
        _executable(
            bins / 'mpirun', 'printf "solver output\\n"; printf "x\\n" > out.dat\n'
        )
        seed(root, work)
        script = root / 'run.sh'
        script.write_text(_isolated_render(state, root))
        env = {
            'HOME': str(home),
            'USER': 'runlog-only',
            'PATH': str(bins) + ':/bin:/usr/bin',
            'BASH_ENV': '/dev/null',
            'PBS_O_WORKDIR': str(work),
            'PBS_JOBID': 'runlog-job',
            'LKPR_SCRATCH': str(root / 'scratch'),
            'LKPR_NO_HISTORY': '1',
        }
        result = subprocess.run(
            ['/bin/bash', str(script)],
            cwd=work,
            env=env,
            capture_output=True,
            text=True,
            timeout=20,
        )
        files = {
            p.name: (os.readlink(p) if p.is_symlink() else p.read_text())
            for p in work.iterdir()
            if p.is_symlink() or p.is_file()
        }
        target = root / 'outside target'
        outcome = (
            result,
            files,
            target.read_text() if target.exists() else None,
            (root / 'scratch').exists(),
        )
    return outcome


def _link_run_log(root, work):
    (root / 'outside target').write_text('unrelated bytes\n')
    (work / 'run.log').symlink_to(root / 'outside target')


def test_linked_run_log_is_not_followed_and_a_job_log_is_used():
    result, files, target, scratch_left = _run(_link_run_log)
    assert result.returncode == 0, result.stdout + result.stderr
    assert target == 'unrelated bytes\n'
    assert files['run.log'].endswith('outside target')
    log = files['run_runlog-job.log']
    assert 'is a symlink or not a regular file' in log, log
    assert 'solver output' in log and 'Success: results copied' in log, log
    assert files['out.dat'] == 'x\n'
    assert not scratch_left


def test_existing_job_log_beside_a_linked_run_log_stops_before_staging():
    def seed(root, work):
        _link_run_log(root, work)
        (work / 'run_runlog-job.log').write_text('earlier log\n')

    result, files, target, scratch_left = _run(seed)
    assert result.returncode == 1, result.stdout
    assert 'already exists' in result.stdout, result.stdout
    assert target == 'unrelated bytes\n'
    assert files['run_runlog-job.log'] == 'earlier log\n'
    assert 'out.dat' not in files and not scratch_left


def test_directory_named_run_log_is_not_appended_to():
    def seed(root, work):
        (root / 'outside target').write_text('unrelated bytes\n')
        (work / 'run.log').mkdir()

    result, files, target, scratch_left = _run(seed)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'Success: results copied' in files['run_runlog-job.log']


def test_regular_run_log_is_still_appended():
    def seed(root, work):
        (root / 'outside target').write_text('unrelated bytes\n')
        (work / 'run.log').write_text('previous run\n')

    result, files, target, scratch_left = _run(seed)
    assert result.returncode == 0, result.stdout + result.stderr
    assert files['run.log'].startswith('previous run\n')
    assert 'Success: results copied' in files['run.log']
    assert 'run_runlog-job.log' not in files
