import subprocess
import tempfile
from pathlib import Path

from test_copyback_safety import _executable, _isolated_render
from lammps_pre.state import PreState
from lammps_pre.writers import get_filenames

RACING_MKDIR = 'exec /bin/mkdir -p -- "${@: -1}"\n'


def _run(seed, status=0, racing_mkdir=True):
    with tempfile.TemporaryDirectory(prefix='lkpr_claim_') as tmp:
        root = Path(tmp)
        work, home, bins = (root / name for name in ('work dir', 'home', 'bin'))
        for path in (work, home, bins):
            path.mkdir()
        scratch = root / 'scratch'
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
            bins / 'mpirun',
            'printf "x\\n" > out.dat\nprintf "ran\\n" >> "$TEST_ROOT/solver-ran"\n'
            f'exit {status}\n',
        )
        if racing_mkdir:
            _executable(bins / 'mkdir', RACING_MKDIR)
        seed(root, work, scratch)
        script = root / 'run.sh'
        script.write_text(_isolated_render(state, root))
        env = {
            'HOME': str(home),
            'USER': 'claim-only',
            'PATH': str(bins) + ':/bin:/usr/bin',
            'BASH_ENV': '/dev/null',
            'PBS_O_WORKDIR': str(work),
            'PBS_JOBID': 'claim-job',
            'LKPR_SCRATCH': str(scratch),
            'TEST_ROOT': str(root),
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
        tree = {
            str(p.relative_to(root)): p.read_text()
            for p in root.rglob('*')
            if p.is_file() and 'bin' not in p.parts and p.name != 'run.sh'
        }
        return result, tree


def _nothing(root, work, scratch):
    return None


def _claimed_scratch(root, work, scratch):
    scratch.mkdir()
    (scratch / '.lkpr-claim').write_text('other-job\n')
    (scratch / 'other.dat').write_text('other job output\n')


def test_racing_mkdir_cannot_hand_a_claimed_scratch_to_a_second_job():
    result, tree = _run(_claimed_scratch)
    assert result.returncode == 1, result.stdout
    assert 'already claimed by another job' in result.stdout, result.stdout
    assert tree['scratch/.lkpr-claim'] == 'other-job\n'
    assert tree['scratch/other.dat'] == 'other job output\n'
    assert 'solver-ran' not in tree
    assert not any(name.startswith('scratch/ace') for name in tree), tree


def test_racing_mkdir_cannot_hand_a_claimed_archive_to_a_second_job():
    def seed(root, work, scratch):
        archive = work / 'failed_claim-job'
        archive.mkdir()
        (archive / '.lkpr-claim').write_text('other-job\n')

    result, tree = _run(seed, status=37)
    assert result.returncode == 37, result.stdout
    assert 'Scratch kept for manual recovery' in result.stdout, result.stdout
    assert tree['work dir/failed_claim-job/.lkpr-claim'] == 'other-job\n'
    assert 'work dir/failed_claim-job/out.dat' not in tree
    assert tree['scratch/out.dat'] == 'x\n'


def test_claim_marker_is_not_copied_back_on_success():
    result, tree = _run(_nothing)
    assert result.returncode == 0, result.stdout + result.stderr
    assert tree['work dir/out.dat'] == 'x\n'
    assert 'work dir/.lkpr-claim' not in tree
    assert not any(name.startswith('scratch') for name in tree), tree


def test_failure_archive_holds_this_job_claim():
    result, tree = _run(_nothing, status=37, racing_mkdir=False)
    assert result.returncode == 37, result.stdout
    assert tree['work dir/failed_claim-job/.lkpr-claim'] == 'claim-job\n'
    assert tree['work dir/failed_claim-job/out.dat'] == 'x\n'
