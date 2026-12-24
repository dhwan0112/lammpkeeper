# REV-TEST-8 — pre-push tests that failed on a loaded kramers

Status: test changes done on the local branch `fix/rev-test-7-load-tolerant-timing`
(the branch name was chosen before the item number; REV-TEST-7 is already the
runner BaseException item). One cause is a defect of the generated job script
and is **not fixed here** (AGENTS.md §8, generated job scripts): see
[Job script hang after SIGTERM](#job-script-hang-after-sigterm-not-fixed).
Base: `c627bed`.

## Finding

The pre-push hook (layer 2: fast `tests/run.py` and `cargo test` of
`rust/lkpr-rs`) failed three times in a row on kramers for one branch while
other work kept the load at 8 to 20 on 8 cores:

| Try | Load at start | Python failures | Rust failures |
|---|---|---|---|
| 1 | about 15 | `test_charge_integrity_session` ×2, `test_job_signals.test_interrupt_stops_the_solver_with_term`, `test_job_signals.test_solver_that_finishes_cleanly_after_the_signal_keeps_success` | `fake_probe_reports_capabilities_or_the_failure` (10.05 s), `fake_backend_slow_then_cancelled` (`supervisor_unresponsive`) |
| 2 | 19.3 | `test_interrupt_stops_the_solver_with_term`, `test_solver_that_finishes_cleanly_after_the_signal_keeps_success` | the same two |
| 3 | 7.8 | `test_interrupt_stops_the_solver_with_term` | the same two |

`cargo test` stops after the first failing test binary, so `tests/cli.rs`
did not run in these tries. Three separate causes were found; only one of them
is load.

## Cause 1: the hook ran with SIGINT ignored (deterministic)

The loop that ran `git push` was started as a background job of a
non-interactive shell. Such a job starts with SIGINT and SIGQUIT ignored
(`SigIgn: 0000000000000006` in `/proc/<pid>/status` of the loop), and every
process under the hook inherits that. Bash cannot trap a signal that was
ignored when it started, and Python keeps the ignore. This is the same
mechanism as REV-TEST-3.

- `test_job_signals.test_interrupt_stops_the_solver_with_term`: the job script
  inherited the ignored SIGINT, so `trap 'forward_signal INT' INT` had no
  effect and the solver stub ran its 500 sleeps of 0.02 s to the end. On an
  idle machine that is about 12 s and the test fails on `solver-got-term`; on a
  loaded one the 500 forks take more than the 20 s deadline and it fails with
  `TimeoutExpired`. Measured on kramers (load 11): with SIGINT ignored, FAIL
  after 12.4 s; with SIGINT at its default, PASS in 1.4 s.
- `tui::client` `fake_backend_slow_then_cancelled` and
  `fake_probe_reports_capabilities_or_the_failure`: these unit tests call
  `probe()` and `start()` directly. The `lkpr-rs` binary installs its SIGINT
  handler before it spawns a backend, so a real backend starts with SIGINT at
  its default, but the test binary installs none, and the fake bash backends
  inherited the ignore. The forwarded SIGINT was lost and the supervisor forced
  the fake after `INTERRUPT_GRACE` (10 s). Measured on kramers (load 13): with
  SIGINT ignored, both fail exactly as in the hook log (10.03 s;
  `supervisor_unresponsive ... after Ctrl-C`); with SIGINT at its default,
  both pass.

Fix (test only):

- `tests/test_job_signals.py` starts the job script with SIGINT and SIGTERM
  reset to `SIG_DFL` in the child (`preexec_fn`, as `test_jobs` does for
  `lkpr run` since REV-TEST-3). This is the disposition a batch system is
  expected to give a job script; it was not checked on the PBS nodes (no
  measurement of a PBS job's `SigIgn` exists for this item), so it is an
  assumption, not a measured fact. The commit body of `2ed4627` states it as
  fact; this paragraph corrects it.
- The two Rust tests reset an inherited `SIG_IGN` of SIGINT to `SIG_DFL` in the
  test process (`interrupts_reach_children`), which gives the fake backends the
  disposition the binary gives real ones. A SIGINT handler that is already
  installed is left alone.

## Cause 2: bash drops a SIGINT that arrives during a foreground sleep (load)

The cancelled-probe fake was `for i in $(seq 1 300); do sleep 0.1; done`
without a trap, and the supervisor sends SIGINT to the fake's pid only. When
bash receives SIGINT while it waits for a foreground child, and the child then
exits normally, bash assumes the child handled the signal and continues.
Measured on kramers (bash 5.3.9): a SIGINT 0.5 s after start was ignored and
the loop ran to its end; a SIGINT at 0 s or 2 ms (before the loop) ended bash.
The probe sends its SIGINT at the first supervision poll, so the test passed
only while the probe thread won the race against the fake's start, which a
loaded machine makes less likely.

Fix (test only): both cancel fakes run one background `sleep 60` and `wait`
for it, with an INT trap that kills the sleep and exits (`exit 130` for the
probe; the cancelled snapshot and `exit 0` for the run). `wait` returns as soon
as a trapped signal arrives, so the SIGINT is acted on wherever it lands, and
the 100-fork loop is gone. The sleep writes to `/dev/null` so that it cannot
hold the backend's pipes.

Assertions: unchanged except the two elapsed bounds, which were 8 s (run) and
5 s (probe). Both are now `backend::INTERRUPT_GRACE / 2` (5 s). A first
version of this branch set them to `INTERRUPT_GRACE` itself; review showed that
this no longer checks cancel latency, because a cancel acted on late but before
the force passed. Measured on kramers with the poll interval of the supervisor
in `backend.rs` raised as a mutation: at 4500 ms the run test takes 9.0 s and
now fails (it passed with the grace bound), at 6000 ms both tests fail (12.0 s
and 6.0 s). With the new fakes the cancel itself is immediate, so half the grace
is a latency bound and not a load allowance. The probe test also asserts that
its error is not `supervisor_unresponsive`, which names the forced path
directly.

## Cause 3: matplotlib rebuilt its font cache in every fresh-HOME child (load)

`test_charge_integrity_session.test_batch_success_after_bad_charge_does_not_hide_failure`
and `test_charge_cli_rejects_nonfinite_and_accepts_finite` give their
`python -m lammpkeeper post` child a new HOME with a 30 s timeout. matplotlib
keeps its font list under HOME (or `MPLCONFIGDIR`), so the first child of each
test rebuilt it from about 1250 system fonts on kramers. Measured on kramers at
load 10: first child 9.9 s, second child 2.9 s; under cProfile 60 of 69 s were
in `font_manager.addfont`. Under load the rebuild alone exceeds 30 s.

Fix (test only): `tests/_util.shared_matplotlib_cache()` imports
`matplotlib.font_manager` in the test process, which builds or loads the cache
with no timeout, and returns `MPLCONFIGDIR` pointing at that cache for the child
environment (an empty dict when matplotlib is not installed; the CLI treats it
as optional). HOME stays isolated, so history and user configuration are still
per test; only the font list is shared. The 30 s timeouts of the two charge
tests and of `test_execution_contract.test_invalid_legacy_show_is_visible_and_batch_fails`
(the same pattern) are 120 s, a hang guard. The helper is also used by the
other fresh-HOME post children with a 60 s timeout (`test_stale_cache`,
`test_spin_species`, `test_session_overrides`, `test_triclinic_session`),
whose timeouts are kept. Measured on kramers after the change: the first
charge test 17.4 s including the one in-process build, the twelve children of
the second 21.4 s in total.

## Cause 4: the CLI tests' fake interpreter was busy when executed (race)

Seen on 2026-12-25 in the pre-push hook of item 44 on kramers (load about 17):
`lkpr-rs` `tests/cli.rs` `human_mode_write_failure_is_not_success` failed with
`python_not_found: cannot start ".../fake python": Text file busy (os error 26)`.
The `fake` helper of `tests/cli.rs` wrote the executable with `fs::write` from
the test process. A parallel test that forks between that open and its exec
inherits the write descriptor, and while that copy is open, executing the
script fails with ETXTBSY. AUDIT-20261104-REVIEW fixed the same race in the TUI
client's unit tests (`src/tui/client.rs`, `fake`) by writing the script to a
`.src` file and installing it with a separate `install -m 755` process; the
integration tests in `tests/cli.rs` had kept the old helper. They now use the
same method, and the unused `PermissionsExt` import is gone.

The race is rare (one failure in the hook runs of items 40 to 44), so no
fail-first count was attempted. After the change, on planck (Rust 1.100.1,
`cargo test -j 8`, isolated HOME and TMPDIR): the whole `lkpr-rs` suite once,
38 and 20 passed, then `--test cli` 30 times, 30 of 30 passed, none with
ETXTBSY. That shows the helper works; it does not prove the race gone, which
rests on the mechanism above.

The same hook run also failed
`test_triclinic_session.test_triclinic_session_actual_cli_batch_success_and_visible_failures`
on item 44, which does not yet have this item's shared font cache (cause 3).

## Job script hang after SIGTERM (not fixed)

`test_job_signals.test_solver_that_finishes_cleanly_after_the_signal_keeps_success`
in tries 1 and 2, and the other SIGTERM tests of that module under load, fail
with `TimeoutExpired` because the **generated job script hangs** (inferred for
the hook tries, whose tracebacks were not kept; measured below). This is a
product defect; the tests are right to fail.

Mechanism, seen in a hang on kramers with markers added to a test copy of the
script: the TERM trap (`forward_signal`) ran inside `wait "$SOLVER_PID"`, the
loop then found the solver gone (`kill -0` failed) and left, while `jobs -l`
still listed the solver as `Running`; the second `wait "$SOLVER_PID"` after the
loop then blocked forever in `do_wait`, with only the `tee` of the run log left
as a child. The solver had exited at the same moment because the signal reached
its process group too. On PBS this is a walltime kill or `qdel` that reaches
mpirun and the job script together: the script would never copy results back,
and PBS kills it after its kill delay, leaving the results in scratch.

Minimal reproduction, independent of lkpr (the wait loop of the script with a
solver that exits on SIGTERM; start it in a new session, wait for the flag
file, send SIGTERM to the group, and treat no exit within 10 s as a hang):

```bash
#!/bin/bash
exec > >(trap '' TERM; exec cat) 2>&1
SIGNAL_NAME=""
SOLVER_PID=""
forward_signal() {
    SIGNAL_NAME="$1"
    echo "signal $1"
    if [ -n "$SOLVER_PID" ]; then kill -s TERM "$SOLVER_PID" 2>/dev/null; fi
}
trap 'forward_signal TERM' TERM
bash -c 'sleep 60 >/dev/null 2>&1 & p=$!; trap "kill \$p 2>/dev/null; exit 143" TERM; echo started > "$0"; wait $p' "$1" &
SOLVER_PID=$!
while :; do
    wait "$SOLVER_PID"
    EXIT_CODE=$?
    if [ -z "$SIGNAL_NAME" ] || ! kill -0 "$SOLVER_PID" 2>/dev/null; then break; fi
done
if [ -n "$SIGNAL_NAME" ]; then
    wait "$SOLVER_PID" 2>/dev/null
    LAST_STATUS=$?
fi
echo "done exit=$EXIT_CODE last=${LAST_STATUS:-}"
```

Measured: kramers, bash 5.3.9, kernel 7.0: 2 hangs in 60 runs and 5 in 200
(unpinned, load 8 to 13). planck, bash 5.0.17 (Fedora 33), idle, two cores:
0 in 200. But the module's SIGTERM tests also timed out on planck under the
4-core stress below (bash 5.0.17), so the race is not specific to bash 5.3; it
is rarer there. The bash on the PBS nodes was not checked. With the module's own tests on kramers: the unchanged
stub (500 sleeps of 0.02 s) hung 0 times in 60 at load 9 and once in one run of
the module at load 17; a stub that waits on one interruptible sleep (it exits
at the same instant as the script's trap) hung in 10 of 30 TERM runs at load 11.

Left for the maintainer (AGENTS.md §8, generated job scripts): a proposed new
item, for example REV-PREP-19, to make the wait loop of `render_run_script`
safe against this, for instance by not calling `wait` again once `kill -0`
reports the solver gone and keeping the status from the loop, or by bounding
the post-signal wait. When it is fixed, the single-sleep stub above makes a
much stronger regression test than the current 500-sleep stub, which is kept
unchanged here so that these tests neither hide nor amplify the hang.

## SIGTERM tests do not check forwarding (older than this item, not fixed)

Found in review of this branch. `test_job_signals._signalled_job` sends its
signal with `os.killpg` to the whole session, so the `mpirun` stub receives
SIGTERM directly and runs its own trap whether or not the job script forwards
it. The SIGTERM tests (`test_walltime_term_stops_the_solver_and_archives_its_results`,
`test_run_log_keeps_the_lines_written_after_the_signal`,
`test_solver_that_finishes_cleanly_after_the_signal_keeps_success`) therefore
still pass when `forward_signal` no longer sends TERM to the solver. Only
`test_interrupt_stops_the_solver_with_term` depends on forwarding, because the
stub, started in the background by a non-interactive bash, has SIGINT ignored.
Measured on kramers in a throwaway copy of this branch with the forwarding
line of `forward_signal` replaced by `:`, with the runner's SIGINT ignored and
at its default: the three TERM tests pass (0.1 to 0.4 s) and the INT test fails
on its assertion (13.0 s and 13.7 s). The review saw the TERM test pass under
the same mutation on the base `c627bed` as well, so the gap is older than this
branch, which leaves every assertion in place.

Not fixed here: a walltime kill or `qdel` on PBS is expected to send SIGTERM
to every process of the job, not only to the script (inferred from how PBS
describes job deletion; not checked on the PBS nodes), so the group signal is
the case the tests should keep. A test that signals only the script's pid
would check forwarding, but it reaches the same `wait` loop as the
[job script hang](#job-script-hang-after-sigterm-not-fixed), so until that is
fixed it would be a flaky test. Proposed for the maintainer together with the
hang item: after the wait loop is fixed, add a TERM test that signals only the
job script and asserts `solver-got-term`.

## Stress verification on planck

Setup (measured 2026-12-24/25): planck, 96 logical CPUs, bash 5.0.17. Each run
was pinned with `taskset` to 4 logical CPUs together with 12 pinned bash busy
loops (about 4 runnable processes per CPU), from a `git archive` of the base
`c627bed` and of the fix tip. One repetition is the seven touched Python
modules (69 tests, a fresh HOME per repetition) and then `cargo test` of
`lkpr-rs` (38 unit and 20 CLI tests; cargo stops after the first failing test
binary, as in the hook). Two signal settings: SIGINT at its default, and SIGINT
and SIGQUIT ignored as in the hook. The four runs used separate CPU sets
(16 CPUs in all); every busy loop was stopped afterwards.

| Tree | SIGINT | Python modules passed | `cargo test` passed |
|---|---|---|---|
| base | default | 5 of 5 | 5 of 5 |
| base | ignored | 0 of 5 (each: `test_interrupt_stops_the_solver_with_term`, 10.4 s) | 0 of 5 (each: both `tui::client` cancel tests) |
| fix | default | 5 of 5 | 5 of 5 |
| fix | ignored | 4 of 5 (one: `test_run_log_keeps_the_lines_written_after_the_signal`, `TimeoutExpired` after 60 s, the job script hang) | 5 of 5 |

After the bounds of the two `tui::client` cancel tests were changed from
`INTERRUPT_GRACE` to `INTERRUPT_GRACE / 2` (measured 2026-12-25, same planck
setup: 4 pinned CPUs with 12 busy loops each, two CPU sets, a `git archive` of
the tip): `cargo test` of `lkpr-rs` passed 10 of 10 with SIGINT at its default
and 10 of 10 with SIGINT and SIGQUIT ignored (38 unit and 20 CLI tests each).
To measure the margin, a copy with both bounds set to `Duration::ZERO` ran only
the two tests 20 times per setting, so each failed on the elapsed assertion
after every other check had passed and printed its time. Run test (cancel sent
at 0.6 s): 0.633 to 0.665 s with SIGINT at its default, 0.635 to 0.663 s with
it ignored. Probe test: 0.043 to 0.069 s and 0.043 to 0.082 s. The 5 s bound
is about 7 times the slowest run test and 60 times the slowest probe.

A full fast `tests/run.py` on the base under the same stress: 1230 / 0 / 20
with SIGINT at its default, 1229 / 1 / 20 with SIGINT ignored (the one failure
is `test_interrupt_stops_the_solver_with_term`); `cargo test` 38 + 20 passed
and 36 / 2 failed respectively. So under CPU stress alone the base passes on
planck: the two charge tests did not fail there (its font cache builds
faster); their failure was seen on kramers only (try 1), where the mechanism of
cause 3 was measured.

On kramers after the change (nice 10, `CARGO_BUILD_JOBS=2`, load 9 to 18 from
other work): the seven modules 69 / 0 / 0 with SIGINT at its default and
68 / 1 / 0 with SIGINT ignored, the failure being
`test_walltime_term_stops_the_solver_and_archives_its_results` timing out in
the job script hang; `cargo test` of `lkpr-rs` 38 + 20 passed in both
settings, where the base failed the two cancel tests with SIGINT ignored.

## What was searched

The `timeout=`, `sleep`, `join(timeout=...)`, `recv_timeout`, monotonic
deadline and elapsed assertions in `tests/*.py`, `rust/lkpr-rs/src/**` and
`rust/lkpr-rs/tests/cli.rs` were listed and classified as a hang guard (may be
raised) or a feature bound (kept). `native/` has no timed tests. The first
version of this list missed `test_engine` and `test_native_build_script`;
review found them with a grep over `tests/*.py` for `timeout=`, `time.sleep`,
`join(timeout`, `monotonic()`, `signal.`, `SIGINT` and `killpg`, and they are
added below. That grep names no other module that this section leaves out,
except `test_cell_validation`, which matches only on the word "signal" in a
comment and has no timing.

Changed: see causes 1 to 3.

Checked and kept, Python:

- Runs of the rendered job script without a signal, with 10 to 20 s guards:
  `test_copyback_safety`, `test_job_script_safety`, `test_audit_prep`
  (`_edge_job`), `test_exclusive_claim`, `test_runlog_link`. Bash and stub
  commands only, under a second each; they send no signal, so the hang above
  does not apply.
- Python children that keep the runner's HOME, so they reuse its font cache, or
  do not import matplotlib: `test_audit_prep._cli` (30 s, prep),
  `test_audit_workflow._cli` (30 s), `test_slab_reference` (20 s stdlib-only
  `-S` child; 30 s post child with the runner's HOME), `test_species_map` (20 s,
  `-S`), the `exec` and `-c` children of `test_execution_contract` (30 s; they
  must not import matplotlib).
- Fresh-HOME post or prep children with 120 s or more: `test_session_metadata`,
  `test_output_failures`, `test_shell_exit_status`, `test_cli_flags`,
  `test_prep_batch_flags`, `test_prep_audit_p3`, `test_main_import_guard`,
  `test_jobs_child_path`, `test_gen9_layout` (180 s). Margin about four times
  the observed failure point; not changed.
- `test_audit_verifier` (60 s): a fake interpreter, no real post run.
- `test_audit_parsers.test_audit_abandoned_shared_iterator_and_changed_source`,
  `join(timeout=2)`: detects a deadlocked shared pass over eight two-atom
  frames, which takes milliseconds; kept.
- `test_engine` (`join(timeout=120)` of the four consumer threads, followed by
  `assert not any(t.is_alive() ...)`, "shared pass deadlocked"): a hang guard
  over a shared pass of a small fixture that takes milliseconds; kept.
- `test_native_build_script` (`timeout=60` around `bash native/build.sh` with a
  shell-only fake `cargo` on `PATH`): a hang guard; the build does no real
  compilation; kept.
- `test_jobs`: the startup waits (2, 5 and 10 s) and the feature bounds made
  load-tolerant in REV-TEST-2 (`DRAIN_WAIT <= elapsed < DRAIN_WAIT + 5`,
  `timeout <= elapsed < bound`); passed in all three hook tries and under the
  stress below; kept.
- `test_rust_cli`: `_stopped(timeout=3.0)` is a feature bound (backend
  processes must be gone when `lkpr-rs` returns; a longer wait would accept a
  process that dies late on its own), the 30 to 600 s values are hang guards;
  kept.

Checked and kept, Rust:

- `tui::client` `fake_backend_unresponsive_is_forced`: its fake ignores INT and
  TERM on purpose, and `< 25 s` bounds the forced path (0.5 s timeout + 15 s
  slack + 2 s kill grace). `recv_timeout` of 5, 30 and 60 s are hang guards.
- `tui` `input_ready_distinguishes_data_timeout_and_hang_up`: the 10 ms polls
  assert readiness that does not depend on time, the 5 s grace covers a forked
  copy of the pipe.
- `tests/cli.rs`: `wait_gone` (3 s, feature: gone after return), `await_pid`
  (10 s startup guard), and the bounds built from `INTERRUPT_GRACE`,
  `KILL_GRACE`, `DEADLINE_SLACK` and `STDOUT_CLOSE_WAIT` (10, 16, 15 to 20 and
  15 s). The binary installs its SIGINT handler, so these fakes start with
  SIGINT at its default even when the runner ignores it.
- `main.rs`, `tui/app.rs`, `tui/view.rs` tests have no timing.

## Files

- `tests/test_job_signals.py`, `rust/lkpr-rs/src/tui/client.rs` (cause 1 and 2)
- `tests/_util.py`, `tests/test_charge_integrity_session.py`,
  `tests/test_execution_contract.py`, `tests/test_stale_cache.py`,
  `tests/test_spin_species.py`, `tests/test_session_overrides.py`,
  `tests/test_triclinic_session.py` (cause 3)
- `rust/lkpr-rs/tests/cli.rs` (cause 4)
- No product code changed.
