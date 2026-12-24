# REV-PREP-10: walltime and qdel no longer lose a run in scratch (AUDIT-20261104 D-2)

## Scope

AUDIT-20261104 D-2. The generated job script had no `trap` for TERM or INT and
the LAMMPS inputs wrote only a final `write_restart`. PBS delivers SIGTERM at
walltime or `qdel` (then SIGKILL after the site's kill delay). The script died
before "4. Copy Results", printed no "scratch kept" line, and the trajectory,
log and every restart stayed in `/hpctmp`, which may be purged. Nothing allowed
the run to be resumed.

Approved under the AGENTS.md §8 gate for generated job scripts and inputs on
2026-12-18 (maintainer answer "권장안으로 전부 진행", D-1 and D-2 first).

## Design

Job script:

- `mpirun` runs in the background and the script waits for it, with traps for
  TERM and INT. A trap records the signal, prints `Signal X received ...` and
  sends TERM to the launcher. TERM is used for both signals because a
  background job of a non-interactive bash starts with SIGINT ignored, so a
  forwarded INT would not reach it.
- The script keeps waiting while the launcher is alive, then takes the
  launcher's own exit status (`wait` again after an interrupted `wait`) and
  prints `Interrupted by SIGX; restart_*.a/.b hold the latest periodic restart`.
- Copyback then runs as for any other run: a nonzero status goes to the fresh
  `failed_<JOBID>` archive and the script exits with that status; a launcher
  that still exits 0 keeps the success path. The traps stay installed during
  copyback, so a second TERM does not cut the copy short (SIGKILL still can).
- The `tee` that writes `run.log` ignores TERM (`trap ''` before `exec`) and
  INT (`tee -i`, POSIX). Without this, a signal sent to the whole job killed
  `tee` and the next line the script printed ended it with SIGPIPE. A
  subshell `trap '' INT` does not survive `exec` in bash, hence `-i`.

Inputs (ACE and both ReaxFF presets):

- `restart ${restart_steps} restart_${label}.a restart_${label}.b` after the
  `log` line, with `restart_steps = round(RESTART_INTERVAL_PS / dt)` in steps
  (ACE, metal units, dt in ps) or `round(RESTART_INTERVAL_PS*1000 / dt)`
  (ReaxFF, real units, dt in fs). `RESTART_INTERVAL_PS = 10.0` in
  `lammps_pre/templates.py`. Two alternating files bound the disk use to two
  restarts; the final `write_restart` is unchanged.

## Decisions and rejected alternatives

- 10 ps of simulated time: at most 10 ps of an oxidation run is lost after a
  kill, the interval is the same physical time for both force fields, and two
  restart files are small against the trajectories.
- Rejected: a separate copy of results inside the trap (the normal copyback
  path already handles a nonzero status and is tested); `timeout` before the
  walltime (the site's walltime is not known to the script reliably);
  numbered restarts (unbounded disk use); a new prep option for the interval
  (can be added when someone needs another value).

## Verification

New `tests/test_job_signals.py` runs the rendered ACE script in its own
process group with a stub `mpirun` and sends the signal to the whole group, as
PBS does:

| Test | Before | After |
|---|---|---|
| TERM: launcher receives TERM, exit 143, partial trajectory and restart in `failed_<JOBID>`, scratch removed | fail | pass |
| `run.log` keeps the lines written after the signal, up to `=== Complete` | fail | pass |
| launcher exits 0 after TERM: success path, results in the submit directory | fail | pass |
| INT: launcher receives TERM, exit 143, archive written | fail | pass |
| ACE, ReaxFF 2010 and 2015 inputs: one alternating `restart` line, 10 ps in steps, before the first `run` | fail | pass |

Three consecutive runs of the new module with `test_staged_input_links`,
`test_copyback_safety` and `test_job_script_safety`: 44 passed each. The rendered
ACE and ReaxFF scripts pass `shellcheck --severity=warning`.

LAMMPS check on planck (`~/lammps/bin/lmp`, 1 core, 1.7 s, 108-atom LJ box,
metal units, dt 0.001 ps, the same `variable`/`restart` lines): LAMMPS expands
the line to `restart 10000 restart_check.a restart_check.b` and writes `.a` at
step 10000 and `.b` at step 20000. Not executed under PBS.

## Limits

- The site's kill delay between SIGTERM and SIGKILL bounds the copy. A large
  trajectory may not finish copying; scratch is then kept and the path printed,
  as on any copy failure, but SIGKILL can still interrupt the copy.
- Resuming from `restart_*.a/.b` is manual; the input does not offer a
  read-restart mode.
