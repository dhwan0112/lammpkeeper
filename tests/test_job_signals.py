import contextlib
import os
import re
import signal
import subprocess
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from test_copyback_safety import _executable, _isolated_render
from lammps_pre.state import PreState
from lammps_pre.templates import RESTART_INTERVAL_PS, render_input_script
from lammps_pre.writers import get_filenames

REPEATS = 50
PAST_STARTUP_DELAY = 1.0
SLEEP_LOOP = (
    'printf "solver-started\\n" >> "$TEST_EVENTS"\n'
    'for _ in $(seq 1 500); do sleep 0.02; done\n'
)
SINGLE_SLEEP = (
    'sleep 30 >/dev/null 2>&1 &\n'
    'pause=$!\n'
    'printf "solver-started\\n" >> "$TEST_EVENTS"\n'
    'wait "$pause"\n'
)
STOP_PAUSE = 'kill "$pause" 2>/dev/null || :; '
STOP_WITH_TERM = STOP_PAUSE + 'printf "solver-got-term\\n" >> "$TEST_EVENTS"; exit 143'
STOP_CLEANLY = STOP_PAUSE + 'printf "solver-got-term\\n" >> "$TEST_EVENTS"; exit 0'
OUTPUTS = {'traj_partial.lammpstrj', 'restart_ace_300K.a'}


def _wait_for(path, text, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists() and text in path.read_text():
            return True
        time.sleep(0.02)
    return False


@contextlib.contextmanager
def _signalled_job(
    solver_on_term,
    signal_number=signal.SIGTERM,
    solver_body=SLEEP_LOOP,
    script_only=False,
    signal_delay=0.0,
):
    with tempfile.TemporaryDirectory(prefix='lkpr_signal_') as tmp:
        root = Path(tmp)
        work, home, bins = (root / name for name in ('work dir', 'home', 'bin'))
        for path in (work, home, bins):
            path.mkdir()
        scratch = root / 'scratch dir'
        events = root / 'events'
        state = PreState()
        state.set_ff('ace')
        state.lammps_bin = str(bins / 'lmp')
        names = get_filenames(state)
        inputs = {
            names['input'],
            names['data'],
            names['regions'],
            state.ff['potential_file'],
        }
        for name in inputs:
            (work / name).write_text('staged ' + name + '\n')
        _executable(bins / 'module', 'exit 0\n')
        _executable(bins / 'lmp', 'exit 99\n')
        _executable(
            bins / 'mpirun',
            'printf "partial trajectory\\n" > traj_partial.lammpstrj\n'
            'printf "restart a\\n" > restart_ace_300K.a\n'
            "trap '"
            + solver_on_term
            + "' TERM INT\n"
            + solver_body
            + 'printf "solver-finished-unsignalled\\n" >> "$TEST_EVENTS"\n'
            'exit 0\n',
        )
        env = {
            'HOME': str(home),
            'USER': 'signal-only',
            'PATH': str(bins) + ':/bin:/usr/bin',
            'BASH_ENV': '/dev/null',
            'PBS_O_WORKDIR': str(work),
            'PBS_JOBID': 'signal-job',
            'LKPR_SCRATCH': str(scratch),
            'TEST_EVENTS': str(events),
            'LKPR_NO_HISTORY': '1',
        }
        script = root / 'run.sh'
        script.write_text(_isolated_render(state, root))
        process = subprocess.Popen(
            ['/bin/bash', str(script)],
            cwd=work,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        try:
            assert _wait_for(events, 'solver-started\n'), 'solver stub never started'
            time.sleep(signal_delay)
            if script_only:
                os.kill(process.pid, signal_number)
            else:
                os.killpg(process.pid, signal_number)
            output, _ = process.communicate(timeout=20)
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate()
        yield SimpleNamespace(
            status=process.returncode,
            output=output,
            events=events.read_text() if events.exists() else '',
            work=work,
            scratch=scratch,
            archive=work / 'failed_signal-job',
            inputs=inputs,
            runlog=(work / 'run.log').read_text()
            if (work / 'run.log').exists()
            else '',
        )


def test_walltime_term_stops_the_solver_and_archives_its_results():
    with _signalled_job(
        'printf "solver-got-term\\n" >> "$TEST_EVENTS"; exit 143'
    ) as job:
        assert 'solver-got-term\n' in job.events, job.output
        assert 'solver-finished-unsignalled' not in job.events, job.output
        assert job.status == 143, job.output
        assert (
            job.archive / 'traj_partial.lammpstrj'
        ).read_text() == 'partial trajectory\n'
        assert (job.archive / 'restart_ace_300K.a').read_text() == 'restart a\n'
        assert not job.scratch.exists(), job.output
        assert 'Interrupted by SIGTERM' in job.output, job.output
        assert 'Failed: results copied to' in job.output, job.output


def _names(directory):
    return {path.name for path in directory.iterdir()}


def _assert_term_archived(job, context='', signal_name='TERM'):
    message = context + job.output
    assert 'solver-got-term\n' in job.events, message
    assert 'solver-finished-unsignalled' not in job.events, message
    assert job.status == 143, message
    assert (
        job.archive / 'traj_partial.lammpstrj'
    ).read_text() == 'partial trajectory\n', message
    assert (job.archive / 'restart_ace_300K.a').read_text() == 'restart a\n', message
    assert _names(job.archive) == job.inputs | OUTPUTS | {'.lkpr-claim'}, message
    assert not job.scratch.exists(), message
    assert f'Interrupted by SIG{signal_name}' in job.output, message
    assert 'Failed: results copied to' in job.output, message


def _assert_clean_success(job, context=''):
    message = context + job.output
    assert 'solver-got-term\n' in job.events, message
    assert job.status == 0, message
    assert (
        job.work / 'traj_partial.lammpstrj'
    ).read_text() == 'partial trajectory\n', message
    assert _names(job.work) == job.inputs | OUTPUTS | {'run.log'}, message
    assert not job.scratch.exists(), message
    assert 'Interrupted by SIGTERM' in job.output, message
    assert 'Success: results copied to' in job.output, message


def _repeat_group_term(solver_on_term, check):
    for attempt in range(1, REPEATS + 1):
        context = f'attempt {attempt} of {REPEATS}\n'
        try:
            with _signalled_job(solver_on_term, solver_body=SINGLE_SLEEP) as job:
                check(job, context)
        except subprocess.TimeoutExpired as error:
            raise AssertionError(
                context + 'job script still running 20 s after SIGTERM'
            ) from error


def test_term_sent_only_to_the_job_script_is_forwarded_to_the_solver():
    with _signalled_job(
        STOP_WITH_TERM, solver_body=SINGLE_SLEEP, script_only=True
    ) as job:
        _assert_term_archived(job)


def test_term_sent_only_to_the_job_script_after_its_startup_is_forwarded_by_the_trap():
    with _signalled_job(
        STOP_WITH_TERM,
        solver_body=SINGLE_SLEEP,
        script_only=True,
        signal_delay=PAST_STARTUP_DELAY,
    ) as job:
        _assert_term_archived(job)


def test_interrupt_sent_only_to_the_job_script_after_its_startup_is_forwarded_by_the_trap():
    with _signalled_job(
        STOP_WITH_TERM,
        signal.SIGINT,
        solver_body=SINGLE_SLEEP,
        script_only=True,
        signal_delay=PAST_STARTUP_DELAY,
    ) as job:
        _assert_term_archived(job, signal_name='INT')


def test_term_that_stops_the_solver_at_once_never_leaves_the_job_script_waiting():
    _repeat_group_term(STOP_WITH_TERM, _assert_term_archived)


def test_solver_that_exits_cleanly_at_the_signal_keeps_success_every_time():
    _repeat_group_term(STOP_CLEANLY, _assert_clean_success)


def test_run_log_keeps_the_lines_written_after_the_signal():
    with _signalled_job('exit 143') as job:
        assert 'Signal TERM received' in job.runlog, job.runlog
        assert 'Interrupted by SIGTERM' in job.runlog, job.runlog
        assert '=== Complete:' in job.runlog, job.runlog


def test_solver_that_finishes_cleanly_after_the_signal_keeps_success():
    with _signalled_job('exit 0') as job:
        assert job.status == 0, job.output
        assert (
            job.work / 'traj_partial.lammpstrj'
        ).read_text() == 'partial trajectory\n'
        assert not job.archive.exists(), job.output
        assert 'Success: results copied to' in job.output, job.output


def test_interrupt_stops_the_solver_with_term():
    with _signalled_job(
        'printf "solver-got-term\\n" >> "$TEST_EVENTS"; exit 143', signal.SIGINT
    ) as job:
        assert 'solver-got-term\n' in job.events, job.output
        assert job.status == 143, job.output
        assert (job.archive / 'traj_partial.lammpstrj').exists(), job.output
        assert 'Interrupted by SIGINT' in job.output, job.output


def test_inputs_write_alternating_restarts_every_ten_picoseconds():
    for forcefield, steps_per_ps in (
        ('ace', None),
        ('reaxff2010', 1000),
        ('reaxff2015', 1000),
    ):
        state = PreState()
        state.set_ff(forcefield)
        text = render_input_script(None, state)
        restart = re.findall(
            r'^restart\s+\$\{restart_steps\}\s+restart_\$\{label\}\.a\s+restart_\$\{label\}\.b$',
            text,
            re.M,
        )
        assert len(restart) == 1, forcefield
        (expression,) = re.findall(
            r'^variable\s+restart_steps\s+equal\s+(.+)$', text, re.M
        )
        dt = float(re.search(r'^variable\s+dt\s+equal\s+(\S+)$', text, re.M).group(1))
        scale = '' if steps_per_ps is None else f'*{steps_per_ps}'
        assert expression == f'round({RESTART_INTERVAL_PS}{scale}/${{dt}})', expression
        steps = RESTART_INTERVAL_PS * (steps_per_ps or 1) / dt
        assert steps * dt / (steps_per_ps or 1) == RESTART_INTERVAL_PS
        assert text.index('restart_steps') < text.index('\nrun '), forcefield
