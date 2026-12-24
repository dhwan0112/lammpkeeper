# REV-PREP-19 — job script blocked for ever in its last `wait` after SIGTERM

Status: **approved 2026-12-25**, done on the branch
`fix/rev-prep-19-job-script-wait` (based on `c627bed`, item 48). The
maintainer's answer of 2026-12-25 to question 7 (REV-PREP-19) of the waiting
list. That question is not part of this PR: on this branch
`docs/waiting-for-user.md` has no REV-PREP-19 entry, and its answer table's
item 7 is the older manifest commit lookup question.

> 질문 7(REV-PREP-19, 작업 스크립트가 마지막 wait에서 멈추는 문제)의 수정을
> 승인합니다. 생성되는 run.sh가 바뀌는 것과, 그에 따라 시험의 해시를 다시 정하는
> 것을 포함합니다. ... 종료 코드의 뜻은 그대로 두세요. tests/fixtures 아래 파일을
> 바꿔야 하면 바꾸지 말고 적어 두세요.

In English: the fix of question 7 (REV-PREP-19, the job script stopping in
its last `wait`) is approved, including the changed bytes of every generated
`run.sh` and the rebaselined test hashes that follow from it; the meaning of
the exit codes stays as it is; files under `tests/fixtures/` that would have
to change are not changed but listed. Pushing the branch and one PR are
approved; merging is not.

Both human gates of AGENTS.md §8 that the item crosses are covered by this
answer: the change to a generated job script and the rebaseline of the six
frozen `run.sh` hashes (dedicated commit, below).

Files under `tests/fixtures/` that would have had to change: **none**.

## Finding

Found in REV-TEST-8 (`docs/agent/REV-TEST-8.md` on the branch of that item,
not part of this PR): when SIGTERM reaches the job script and the solver at
the same moment (every hang was measured with SIGTERM; for SIGINT see
"SIGINT" below), the generated `run.sh` can block for ever in the
`wait "$SOLVER_PID"` that follows its wait loop. On PBS that is a walltime
kill or `qdel` that reaches mpirun and the job script together: the script
would never copy results back from scratch, and PBS kills it after its kill
delay with the results left in scratch.

## Where the logic lives

`git grep` for `SOLVER_PID`, `forward_signal`, `trap '` and `wait "$` outside
`docs/`: the wait loop is emitted only by `render_run_script` in
`lammpkeeper/domains/fe_oxidation/prep_templates.py`. The `generic_md`
recipe, the fe_oxidation recipe, `prep_writers.py` and the legacy
`lammps_pre.templates` all call that one function, so every recipe gets the
fix. `.cursor/rules/hpc-job-scripts.mdc` describes the job script in general
terms and needs no change.

## Cause

Measured in REV-TEST-8 on kramers with markers in a test copy: the TERM trap
ran inside `wait "$SOLVER_PID"`; afterwards `kill -0 "$SOLVER_PID"` failed
(the process was gone and reaped) while `jobs -l` still listed the solver as
`Running`; the second `wait` then blocked with only the run log's `tee` left
as a child.

Inferred, not checked against the bash source: bash reaped the solver inside
the `wait` builtin and the trapped signal interrupted the builtin before bash
recorded the status, so the job stays "running" in bash's table and its exit
status is lost. A later `wait` for that pid waits for any child and so
blocks as long as `tee` lives.

The defect is therefore not the second `wait` alone: any status taken from
bash's job table after a trapped signal can be lost.

## Design

The solver's status no longer comes from the job script's job table. The
script starts mpirun under a launcher subshell that ignores the signals, so
its own `wait` is never interrupted by a trap, and the launcher writes the
real status to a file in scratch.

```bash
SOLVER_PID_FILE="$tdir/.lkpr-solver-pid"
SOLVER_STATUS_FILE="$tdir/.lkpr-solver-status"
(
    trap '' TERM INT QUIT
    (
        trap - TERM
        sh -c 'echo "$PPID"' > "$SOLVER_PID_FILE"
        exec mpirun -np "$NPROCS" "$LAMMPS_EXECUTABLE" $LAMMPS_VARS -in "$lammps_input_script"
    ) &
    wait "$!"
    SOLVER_STATUS=$?
    echo "$SOLVER_STATUS" > "$SOLVER_STATUS_FILE"
    exit "$SOLVER_STATUS"
) &
LAUNCHER_PID=$!
while [ ! -s "$SOLVER_PID_FILE" ] && kill -0 "$LAUNCHER_PID" 2>/dev/null; do sleep 0.1; done
if [ -s "$SOLVER_PID_FILE" ]; then read -r SOLVER_PID < "$SOLVER_PID_FILE"; fi
if [ -n "$SIGNAL_NAME" ] && [ -n "$SOLVER_PID" ]; then kill -s TERM "$SOLVER_PID" 2>/dev/null; fi
```

- **Launcher.** `trap '' TERM INT QUIT` comes first, before mpirun is
  forked, so a group TERM (PBS signals the whole job) cannot kill the
  launcher once its trap has run, which is before the solver exists, and
  nothing interrupts its `wait`. Before that first command there is an
  instant in which TERM and INT are at the default in the launcher: bash
  resets caught signals to the default in a `( ... ) &` subshell. A TERM or
  INT in that instant kills the launcher before it forks mpirun (see the
  fallback below). The
  launcher's status is mpirun's real exit status: 0, mpirun's own nonzero
  code, 128+n when mpirun dies of signal n, 127 when `exec` cannot find
  mpirun.
- **Solver dispositions.** The inner subshell restores TERM with
  `trap - TERM` before it execs mpirun. INT and QUIT stay ignored. Measured
  on bash 5.3.9 (kramers) and 5.0.17 (planck), `SigIgn` of the exec'd
  program, compared with the old `mpirun ... &`:

  | Job script started with | old mpirun ignores | new mpirun ignores |
  |---|---|---|
  | default dispositions | INT, QUIT | INT, QUIT |
  | TERM ignored | INT, QUIT, TERM | INT, QUIT, TERM |
  | INT ignored | INT, QUIT | INT, QUIT |
  | QUIT ignored | INT, QUIT | INT, QUIT |

  Identical on both bash versions. Two variants that were tried are not
  identical: `trap - TERM INT` in the inner subshell restores INT and QUIT
  to the default on bash 5.0.17 (not on 5.3.9), and without `QUIT` in the
  launcher's `trap ''` bash 5.0.17 leaves QUIT at the default in the nested
  subshell. Both would have changed what mpirun gets on one bash version. A
  job script that starts with TERM ignored cannot trap it (non-interactive
  bash), so then, as before, neither the script nor mpirun reacts to TERM.
- **Solver pid.** The inner subshell writes its own pid, which mpirun keeps
  after `exec`, after it restored TERM: `sh -c 'echo "$PPID"'` prints the
  pid of the subshell that forked it. This works in every bash (`$BASHPID`
  needs bash 4). Writing `$!` from the launcher instead would publish the
  pid while the inner subshell still ignores TERM, so a TERM forwarded in
  that instant would be lost.
- **Forwarding.** `forward_signal` is unchanged and sends TERM to mpirun's
  pid, never to the launcher. The script polls for the pid file every 0.1 s
  while the launcher lives. A signal that arrived before the pid was known
  (`SOLVER_PID` empty in the trap) is forwarded right after the poll; the old
  script did not forward such a signal at all. So there are two forwarding
  paths: the trap, for a signal that arrives once the script waits for the
  launcher, and the post-poll `kill`, for one that arrives while it polls.
  The tests cover each path separately (below).

After the solver:

```bash
while :; do
    wait "$LAUNCHER_PID"
    EXIT_CODE=$?
    if [ -z "$SIGNAL_NAME" ] || ! kill -0 "$LAUNCHER_PID" 2>/dev/null; then break; fi
done
SOLVER_STATUS=""
if [ -s "$SOLVER_STATUS_FILE" ]; then read -r SOLVER_STATUS < "$SOLVER_STATUS_FILE"; fi
case "$SOLVER_STATUS" in
    "" | *[!0-9]*)
        if [ -n "$SIGNAL_NAME" ]; then
            wait "$LAUNCHER_PID" 2>/dev/null
            LAST_STATUS=$?
            if [ $LAST_STATUS -ne 127 ]; then EXIT_CODE=$LAST_STATUS; fi
        fi
        ;;
    *) EXIT_CODE=$SOLVER_STATUS ;;
esac
```

- The wait loop is the old loop on the launcher's pid. It leaves when no
  signal was seen or when the launcher is gone (`kill -0` fails, also when
  bash lost the launcher's status). A zombie answers `kill -0`, so the loop
  waits once more and reaps it.
- Whenever the status file holds a number, it is the exit code, and **no
  further `wait` runs**. That is every case in which the launcher ran to its
  end.
- Only when the file is missing or not a number does the script fall back
  to the old logic, on the launcher's pid. Without a signal the loop's
  status is the launcher's real status; after a signal the old second wait
  runs as before. The file is missing or not a number in these cases:
  - the launcher is killed by a signal it does not ignore, such as KILL;
  - a TERM or INT arrives in the instant between the fork of the launcher
    and its `trap ''`: the launcher dies before it forks mpirun, so neither
    state file exists and the solver never starts. *Measured* with that
    instant widened by a 0.5 s pause before the `trap ''` in the standalone
    repro and a group TERM sent during the pause ("The fork instant,
    widened" under "Standalone repro measurements"): every run exits 143
    through the fallback, with no hang, the same status the old script gave
    for a group TERM at the fork of mpirun. *Inferred* why it does not hang: the script's trap runs while
    the script polls for the pid file, not inside a `wait`, so the
    launcher's status is recorded before the loop's `wait` asks for it;
  - the status cannot be written, for example because scratch is full. The
    pid file lives in the same directory, so it is empty as well. Not
    measured.
- **State files.** `.lkpr-solver-pid` and `.lkpr-solver-status` live in the
  fresh, claimed scratch directory, so no stale file can exist. Copyback
  skips them exactly as it skips `.lkpr-claim` (one `case` line), so they
  are never copied to the submission directory or to `failed_<jobid>`; the
  scratch removal after a verified copy deletes them, and a kept scratch
  keeps them for manual recovery. They are not removed with `rm` before
  copyback: the copyback tests replace `rm` by a stub that accepts only the
  final scratch removal, and a failed `rm` would have copied them back.

### Exit-code contract

Unchanged: the script exits with the solver's status; 0 copies results to the
submission directory, anything else to `failed_<jobid>`; a failed copy keeps
scratch and exits 1 (or the solver's nonzero status). Every case the old
script got right gives the same code: 0, the solver's own nonzero code,
128+n for a death by signal n, 127 for a missing mpirun (measured with a
missing command in the standalone repro: 127 before and after). The cases
the old script got wrong (hang) now give the solver's real status, including
0 for a solver that exits cleanly at the moment of the signal.

Visible differences besides the hang: the message for a missing mpirun is
bash's `exec: mpirun: not found` instead of `mpirun: command not found`; a
TERM that arrives between the trap and the solver start now reaches the
solver; each job starts one `sh` and polls up to a few times 0.1 s for the
pid file.

### Rejected designs

- **The draft's 128+signal fallback** (the first version of this fix,
  never pushed): skip the last wait when `jobs -rp` still lists the
  solver as running although `kill -0` shows it gone, warn and report the
  interrupted wait's 128+signal. It removed the hang but changed the meaning
  of the exit code in one case: a solver that exits 0 at the moment of the
  signal is reported as 143 and its results go to `failed_<jobid>`.
  Measured: 16 of 200 such standalone runs on kramers and 2 of 60 (kramers)
  and 5 of 100 (planck under stress) runs of the existing clean-exit test.
  The maintainer requires the exit code to keep its meaning.
- **Never wait again once `kill -0` fails, keeping the loop's status:** the
  loop's status after a trapped signal is the interrupted wait's 128+signal,
  so it has the same wrong case, more often.
- **A watchdog signal to bound the last wait:** more processes, a fixed
  timeout, and the status is still lost.
- **A wrapper that traps TERM and forwards it to mpirun:** its own `wait`
  would be interrupted by its trap, the same race one level down. Ignoring
  the signals in the launcher and forwarding from the job script straight to
  mpirun's pid avoids that.
- **`wait -n` or `wait -p`:** bash 4.3 and 5.1; the template keeps to bash
  3.2 constructs.
- **Removing the state files with `rm` before copyback:** see State files
  above.
- **Skipping the fallback's last `wait` when the pid file is empty as
  well** (suggested in review, to keep 143 without a `wait` when the
  launcher died in the fork instant): an empty pid file does not mean that
  the solver never ran. With scratch full or `sh` missing the pid file stays
  empty while mpirun runs, and skipping the `wait` there would report the
  interrupted wait's 128+signal for a solver that exited 0, the draft's
  wrong case. In the fork instant itself the fallback did not hang (above).

## Byte diff of one rendered run.sh (ace, case A)

The same two hunks for all six frozen cases (ace, reaxff2010, reaxff2015 ×
cases A and B); ace A grows from 7886 to 8823 bytes, the ReaxFF files from
7887 to 8824.

```diff
@@ -84,17 +84,42 @@
 }
 trap 'forward_signal TERM' TERM
 trap 'forward_signal INT' INT
-mpirun -np "$NPROCS" "$LAMMPS_EXECUTABLE" $LAMMPS_VARS -in "$lammps_input_script" &
-SOLVER_PID=$!
+SOLVER_PID_FILE="$tdir/.lkpr-solver-pid"
+SOLVER_STATUS_FILE="$tdir/.lkpr-solver-status"
+(
+    trap '' TERM INT QUIT
+    (
+        trap - TERM
+        sh -c 'echo "$PPID"' > "$SOLVER_PID_FILE"
+        exec mpirun -np "$NPROCS" "$LAMMPS_EXECUTABLE" $LAMMPS_VARS -in "$lammps_input_script"
+    ) &
+    wait "$!"
+    SOLVER_STATUS=$?
+    echo "$SOLVER_STATUS" > "$SOLVER_STATUS_FILE"
+    exit "$SOLVER_STATUS"
+) &
+LAUNCHER_PID=$!
+while [ ! -s "$SOLVER_PID_FILE" ] && kill -0 "$LAUNCHER_PID" 2>/dev/null; do sleep 0.1; done
+if [ -s "$SOLVER_PID_FILE" ]; then read -r SOLVER_PID < "$SOLVER_PID_FILE"; fi
+if [ -n "$SIGNAL_NAME" ] && [ -n "$SOLVER_PID" ]; then kill -s TERM "$SOLVER_PID" 2>/dev/null; fi
 while :; do
-    wait "$SOLVER_PID"
+    wait "$LAUNCHER_PID"
     EXIT_CODE=$?
-    if [ -z "$SIGNAL_NAME" ] || ! kill -0 "$SOLVER_PID" 2>/dev/null; then break; fi
+    if [ -z "$SIGNAL_NAME" ] || ! kill -0 "$LAUNCHER_PID" 2>/dev/null; then break; fi
 done
+SOLVER_STATUS=""
+if [ -s "$SOLVER_STATUS_FILE" ]; then read -r SOLVER_STATUS < "$SOLVER_STATUS_FILE"; fi
+case "$SOLVER_STATUS" in
+    "" | *[!0-9]*)
+        if [ -n "$SIGNAL_NAME" ]; then
+            wait "$LAUNCHER_PID" 2>/dev/null
+            LAST_STATUS=$?
+            if [ $LAST_STATUS -ne 127 ]; then EXIT_CODE=$LAST_STATUS; fi
+        fi
+        ;;
+    *) EXIT_CODE=$SOLVER_STATUS ;;
+esac
 if [ -n "$SIGNAL_NAME" ]; then
-    wait "$SOLVER_PID" 2>/dev/null
-    LAST_STATUS=$?
-    if [ $LAST_STATUS -ne 127 ]; then EXIT_CODE=$LAST_STATUS; fi
     echo "Interrupted by SIG$SIGNAL_NAME; restart_*.a/.b hold the latest periodic restart"
 fi
 echo "=== LAMMPS Done: $(date) | exit=$EXIT_CODE ==="
@@ -154,7 +179,9 @@
     shopt -s dotglob nullglob
     outputs=()
     for output in "$tdir"/*; do
-        if [ "${output##*/}" = .lkpr-claim ]; then continue; fi
+        case "${output##*/}" in
+            .lkpr-claim | .lkpr-solver-pid | .lkpr-solver-status) continue ;;
+        esac
         if [ $EXIT_CODE -eq 0 ] && staged_input_unchanged "${output##*/}"; then
             echo "  Unchanged staged input, not copied back: ${output##*/}"
             continue
```

`bash -n` and `shellcheck --severity=warning` (0.11.0, kramers) pass on all
six rendered files; at all severities shellcheck reports the same 8 notes
(SC2086 and SC2329, info) before and after.

## Rebaselined hashes

Commit `test(golden): rebaseline run.sh hashes — job script launcher status
fix (REV-PREP-19)` changes only the six `run.sh` entries of
`tests/test_prep_baseline.py`:

| Case | Old sha256 | New sha256 |
|---|---|---|
| ace A | `61d8d8bea7b9d45f9c2d66f98be7dac57fc67c236c16cd92db01030bbc8d4207` | `f64a600d264e6cef286d7b10edd83268c9399ced9138f9d9e303e984ad2b77ff` |
| ace B | `45dec531b3269d891f64e90f4b2f65ec92ae128488cbdfef7320d6521b021d27` | `e5ff3379b9d5d6adb7108edc7472c1239eb7fa554268c1fad03d3e51979a780b` |
| reaxff2010 A | `e1bfab2cca280faf4c50059a14e86a2ebcb16be2aeaccbc7d53b77951a536dfa` | `e0de85559c66a4106d9ff99bbf8035d1c027caf4b2057cef8e14c297504eabd2` |
| reaxff2010 B | `71022b0bb941be5a978deb561829a43580d7768eaf6957b3e84f954285e7e098` | `d5d7b0b5d2883711bf54c691eaa5299717736384ce0fccc7fda321d57647c7f5` |
| reaxff2015 A | `d679ed6d24a37ed2852f7a259d5c408d894f01db50ea6140031074c4ca044dc9` | `f97b1913dad9de3fb8176e120893e690c98df1b5bbdb1b3e21e0ee726e160481` |
| reaxff2015 B | `75a9e4fc30034d6e31cc32aa07bd0b614dafbcee1289310c828e4dbb083b5b7d` | `f99bf4209a13572c0635d3a69870b0705b53ffda3b145c4d7d3f63485629171c` |

No input, structure, data or region
hash changes.

## Regression tests (`tests/test_job_signals.py`)

`_signalled_job` takes the solver body as a parameter, can signal the job
script alone and can wait a given time after `solver-started` before it
signals. The four existing signal tests keep their 500-sleep stub, their
10 s start and 20 s stop limits and every assertion. Five new tests use a
stub that waits on one background `sleep 30` and leaves from its trap the
moment it gets TERM:

- `test_term_sent_only_to_the_job_script_is_forwarded_to_the_solver`: TERM
  to the script's pid only, the moment the solver started; the solver must
  get the forwarded TERM, status 143, results in `failed_signal-job`. The
  script is then nearly always still in its pid-file poll, so this test
  covers the post-poll `kill`, not the trap's forwarding.
- `test_term_sent_only_to_the_job_script_after_its_startup_is_forwarded_by_the_trap`
  and
  `test_interrupt_sent_only_to_the_job_script_after_its_startup_is_forwarded_by_the_trap`:
  TERM or INT to the script's pid only, 1.0 s (ten poll periods,
  `PAST_STARTUP_DELAY`) after the solver started, when the script waits for
  the launcher; the same checks, with `Interrupted by SIGINT` for INT. They
  cover the trap's forwarding.
- `test_term_that_stops_the_solver_at_once_never_leaves_the_job_script_waiting`:
  group TERM, 50 runs, solver exits 143.
- `test_solver_that_exits_cleanly_at_the_signal_keeps_success_every_time`:
  group TERM, 50 runs, solver exits 0 from its trap; status 0, results in
  the submission directory, `Success`.

All five compare the copied file set exactly (the four inputs, the two
outputs, and the archive's own `.lkpr-claim` or `run.log`). A run still
waiting after 20 s fails with its attempt number. The 50-run tests send
TERM only. The INT tests need SIGINT at its default disposition in the test
process (REV-TEST-8), which this branch does not change.

Which forwarding path each script-only test takes, *measured* with a copy
of the fixed template that writes a marker on each path, 20 runs per test:

| Test | kramers (bash 5.3.9, load 4) | planck (bash 5.0.17, load 32), driver and 8 busy loops pinned to CPUs 40 to 43 |
|---|---|---|
| immediate TERM | post-poll `kill` 20 of 20 | post-poll `kill` 20 of 20 |
| TERM after 1.0 s | trap 20 of 20 | trap 20 of 20 |
| INT after 1.0 s | trap 20 of 20 | trap 20 of 20 |

Before the two delayed tests were added (review finding), removing the
`kill` from `forward_signal` went unnoticed: the whole module passed, and
`test_interrupt_stops_the_solver_with_term`, whose group INT the stub
cannot trap (INT is ignored in a background job), was then forwarded by the
post-poll `kill` too.

Fail → pass, kramers (bash 5.3.9, nice 10, load 11 to 21), five module runs
of the new tests each (*measured*):

| Template | 50-run group TERM | 50-run clean exit | script-only TERM |
|---|---|---|---|
| base `c627bed` | fails 4 of 5 (attempts 1 to 16, hang) | fails 5 of 5 (attempts 2 to 7, hang) | passes 5 of 5 |
| draft (128+signal fallback) | passes 5 of 5 | fails 4 of 5 (attempts 2 to 10, status 143) | passes 5 of 5 |
| this branch | passes | passes | passes |

With 30 runs the clean-exit test failed in 4 of 5 module runs on the base
and in 7 of 8 on the draft, which is why it has 50. On the base the
three script-only tests pass because the base forwards in its trap (the two
delayed ones measured 2 of 2 on kramers); they guard the forwarding.
Mutations of the fixed template, kramers unless stated:

| Mutation | Result |
|---|---|
| `SOLVER_PID` set to the launcher's pid | script-only test fails 2 of 2 (20 s timeout) |
| both forwarding paths (trap and post-poll) removed | script-only test fails 2 of 2 (20 s timeout) |
| only the trap's forwarding removed | immediate script-only test passes: the post-poll forwarding sends the TERM (the signal arrived while the script still polled); the two delayed script-only tests fail 2 of 2 on kramers and 2 of 2 under the planck stress (20 s timeout); `test_interrupt_stops_the_solver_with_term` passes |
| copyback exclusion of the state files removed | the three tests added in `ba02dff` fail on the copied file set |
| launcher writes no status file (old logic on the launcher's pid) | both 50-run tests pass 3 of 3, see below |

All eight tests of the module as first committed, 20 times in a row on
kramers (load 12 to 16, other jobs including Rust builds): 160 of 160 pass;
the two 50-run tests take 7 s on average and at most 12 s per run of the
test. All ten tests with the two delayed ones: 10 times in a row on kramers
(load 4 to 13, Rust builds of other projects running), 100 of 100 pass, the
50-run tests at most 17 s; on planck under the same 4-CPU stress, 5 times
in a row, 50 of 50 pass, the 50-run tests at most 4.3 s.

## Standalone repro measurements

A standalone repro is built from each rendered `run.sh` (base, draft, this
branch): the lines from `SIGNAL_NAME=""` to the line before
`=== LAMMPS Done`, with mpirun replaced by a bash solver stub, after the
run log's `exec > >(trap '' TERM; exec cat) 2>&1` and a 0.2 s pause that
stands for the file checks and staging between the run log and the solver
in `run.sh`. The driver starts the repro in a new session, waits for the
solver's flag file, sends SIGTERM to the process group and counts a run as a
hang when it has not exited 10 s later. Three solvers: exit 0 on TERM, exit
143 on TERM (both wait on one background sleep and exit from their trap),
and killed by TERM (`exec sleep 60`). Expected statuses 0, 143, 143. Every
process ran with SIGINT and SIGQUIT at the default.

kramers (bash 5.3.9, nice 10, load 8 to 26 from other jobs), 200 runs per
cell, the three templates interleaved run by run:

| Template | exit 0 on TERM | exit 143 on TERM | killed by TERM |
|---|---|---|---|
| base | 14 hangs, 186 status 0 | 19 hangs, 181 status 143 | 17 hangs, 183 status 143 |
| draft | 0 hangs, **16 status 143**, 184 status 0 | 200 status 143 | 200 status 143 |
| this branch | 200 status 0 | 200 status 143 | 200 status 143 |

planck (bash 5.0.17), driver and 12 busy loops `bash -c 'while :; do :; done'`
pinned to CPUs 40 to 43 with `taskset` (as in REV-TEST-8), 200 runs per
cell, interleaved; every busy loop was stopped afterwards:

| Template | exit 0 on TERM | exit 143 on TERM | killed by TERM |
|---|---|---|---|
| base | 138 hangs, 62 status 0 | 141 hangs, 59 status 143 | 200 status 143 |
| draft | 0 hangs, **137 status 143**, 63 status 0 | 200 status 143 | 200 status 143 |
| this branch | 200 status 0 | 200 status 143 | 200 status 143 |

The rates swing between measurement runs on the same machine (REV-TEST-8 and the
draft saw 1 to 33 hangs in 150 to 200 base runs under the same stress); this
run was a high one. The draft's wrong statuses track the base's hangs
in the exit-0 column, as expected: they are the same lost-status state.

On this branch every run had its status file, so the fallback never ran:
the driver signals after the solver started, so the instant between the
launcher's fork and its `trap ''` was never hit.

The fork instant, widened: the repro of this branch with `echo w >
"$FLAG"; sleep 0.5` inserted before the launcher's `trap ''`, the group
TERM sent as soon as the flag appears, i.e. while the launcher still has
TERM at the default. kramers (bash 5.3.9, load 10 to 11), 100 runs: every
run exited 143 through the fallback, none hung, none had a status file. In
10 more runs that kept the scratch directory, it held only the flag: no
state file, and the solver never started.

A first kramers block of the same repro without the 0.2 s pause was stopped
after 60 rounds: base 7, 9 and 9 hangs, draft 14 wrong statuses in the
exit-0 column, and 1 of 60 exit-0 runs of this branch with a status other
than 0, which that driver version did not record. 600 later runs of this
branch without the pause (200 per solver) and 400 more exit-0 runs
interleaved with the base (which hung 28 times) all had the right status. On
planck the same repro without the pause killed the script by SIGPIPE in 27
of 200 base runs with the killed solver and 3 of 600 draft runs: the group
TERM can arrive before the run log's `cat` has run `trap '' TERM`. The
unrecorded run is inferred to be one of those SIGPIPE deaths, not measured.
`run.sh` starts the solver long after the run log, which is why the
measurements above use the pause.

How much of the fix is the status file: the same repro with the launcher but
without the status file (the script always takes the old logic on the
launcher's pid), kramers, 200 runs per cell interleaved with the base, load
8 to 25:

| Template | exit 0 on TERM | exit 143 on TERM | killed by TERM |
|---|---|---|---|
| base | 22 hangs | 18 hangs | 28 hangs |
| launcher without status file | 0 hangs, 200 status 0 | 0 hangs, 200 status 143 | **1 hang**, 199 status 143 |

The launcher alone moves its exit away from the moment of the trap (it
exits only after mpirun has handled the signal), so the lost-status state
becomes rare but not impossible; the status file removes the wait that can
block. The 50-run tests cannot see this mutation (3 of 3 passes above).

### SIGINT

The hang and status measurements above use SIGTERM. A group SIGINT reaches
the job script's INT trap. The solver stubs do not see it: a background job
of a non-interactive shell starts with INT ignored, before and after this
change, so they stop only on the TERM that the trap forwards, after the
trap has started. The same standalone repro with a group SIGINT instead of
SIGTERM, kramers (bash 5.3.9, nice 10, load 7 to 11), 200 runs per cell,
the two templates interleaved (*measured*):

| Template | exit 0 on TERM | exit 143 on TERM | killed by TERM |
|---|---|---|---|
| base | 200 status 0 | 200 status 143 | 200 status 143 |
| this branch | 200 status 0 | 200 status 143 | 200 status 143 |

No hang on either template: with SIGINT the base did not reproduce the
hang in 600 runs, so the "SIGTERM or SIGINT" of `c463890` and of the
CHANGELOG entry as first written overstated what was measured. The fix
covers SIGINT by inference: INT goes through the same trap, and the status
no longer comes from the job table. A real mpirun may install its own INT
handler and then react to a group INT itself; not checked.

## Other observations

- SIGPIPE (REV-TEST-8): a group TERM in the first moments of the job can
  kill the run log's `tee` before it ignores TERM; the script's next write
  then kills it. Not changed here and not made worse: the launcher and the
  inner subshell write nothing to the run log.
- Pid reuse: if mpirun's pid were reused right after the launcher reaped it,
  a forwarded TERM could reach another process of the same user. The old
  script had the same window after its own reap. Not measured.
- A signal arriving while the script polls for the pid file is handled when
  the current `sleep 0.1` ends, at most 0.1 s later.
- If the pid file could not be written (`sh` missing, scratch full), the
  script polls until the launcher exits, i.e. until the solver ends, and
  cannot forward a TERM sent to the script alone; a group TERM still reaches
  mpirun directly. With `sh` missing the status is still recorded. With
  scratch full the status file cannot be written either (same `$tdir`), so
  the script takes the fallback: the old logic on the launcher's pid,
  including its last `wait` after a signal. Not measured.
- Not caused by this branch: a second group TERM that lands during
  copyback kills the script's foreground `cp` or `rm`, which keep the
  default TERM disposition; the script then exits 1 (`Error: scratch
  cleanup incomplete` or a failed copy) instead of the solver's status, and
  scratch with the two state files is kept as designed. Measured during
  review on planck (bash 5.0.17, 8 busy loops pinned with the driver to
  CPUs 40 to 43, solver exits 143 on TERM, two group TERMs 10 ms apart):
  2 of 200 runs of this branch and 1 of 200 of the base exited 1. PBS sends
  one TERM and then KILL. Hardening copyback against group signals would be
  a separate item.

## Not checked

- The PBS nodes: their bash version, the dispositions a PBS job script starts
  with, and whether a walltime kill or `qdel` signals the whole job or only
  the script. No job was submitted.
- bash 3.x and 4.x (not installed on kramers or planck): the template uses
  only bash 3.2 constructs, but the disposition table above was measured on
  5.3.9 and 5.0.17 only.
- A real `mpirun` and LAMMPS; all runs use shell stubs. Open MPI's reaction
  to a second TERM (a signal in the instant between reading the pid and the
  post-poll forwarding can send two) was not checked.
- macOS (`sleep 0.1` needs a `sleep` that accepts fractions; GNU and BSD do).
- SIGINT at the solver's exit beyond the standalone SIGINT repro above and
  the single-run INT tests: the fix covers SIGINT by inference, because INT
  goes through the same trap and the status no longer comes from the job
  table.
- The fork instant with real timing (only the widened one was measured)
  and a full scratch.

## Verification

- Layer 1 (`tools/check.py pre-commit`) passed for every commit.
- kramers: `test_job_signals` (20 × 8 tests, above, and 10 × 10 with the
  two delayed script-only tests) and `test_prep_baseline` (4 of 4) with an
  isolated HOME and nice 10, plus the repro loops. No full
  suite on kramers (other jobs, including Rust builds, kept the load at 9 to
  26).
- planck: `git archive` of the tip of the code and test commits (`b341981`), bash
5.0.17, NumPy without the native parser, isolated HOME and TMPDIR, SIGINT
and SIGQUIT at the default, pinned to 8 CPUs: fast `tests/run.py` 1220
passed, 0 failed, 33 skipped in 396 s. The skips: 13 `cargo not installed
(Rust CLI not built)`, 13 for the native parser not built or unavailable, 5
`LKPR_SLOW=1 not set`, ruff not installed, and the package not in a git
checkout (an archive).
- planck, the same way, `git archive` of `363de47` (the two delayed
  script-only tests added): fast `tests/run.py` 1222 passed, 0 failed, 33
  skipped (the same skips) in 434 s.
- Not run: layer 2 (the pre-push hook runs at push time), layer 3
  (`LKPR_SLOW=1` in NumPy and native mode, `/verify-lkpr full`), `cargo
  test` (no Rust change).

## Corrections to the commit messages

The branch is not pushed, but rewriting its commits is a history rewrite
(a human gate, AGENTS.md §8), so the first commits keep their messages and
are corrected here and in the later commits:

- `ba02dff`: "It guards the forwarding that the fix must keep" holds only
  for the post-poll `kill`; the trap's forwarding is guarded by the two
  delayed script-only tests of `363de47`. Its reference
  `docs/agent/REV-TEST-8.md` is on the REV-TEST-8 branch, not part of this
  PR; the cause is in the Finding and Cause sections above.
- `c463890`: "a group signal cannot kill it" holds once the launcher's
  `trap ''` has run (see Launcher and the fallback cases above). "When
  SIGTERM or SIGINT reaches the job script and the solver at the same
  moment": the hang was measured with SIGTERM only; SIGINT is covered by
  inference (see SIGINT above).

## Files

- `lammpkeeper/domains/fe_oxidation/prep_templates.py` (fix)
- `tests/test_job_signals.py` (five new tests, stub body, script-only and
  signal-delay parameters)
- `tests/test_prep_baseline.py` (six run.sh hashes, dedicated commit)
- `CHANGELOG.md`, `docs/decisions.tsv`, `docs/agent/BACKLOG.md`, this file
