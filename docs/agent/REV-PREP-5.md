# REV-PREP-5: the job log does not write through a run.log symlink

## Scope

Prior review, parent-reproduced: the generated job script starts with
`exec > >(tee -a "$RUNLOG")` where `RUNLOG=$CurrDir/run.log`. If `run.log` in
the submit directory is a symlink, `tee -a` appends the whole job log to the
link's target, before any copyback preflight runs. The parent measured an
append to the target with exit 0 and scratch removed. Approved under the
AGENTS.md §8 gate on 2026-12-18.

## Design

- Before the `exec`, a `run.log` that is a symlink, or that exists and is not a
  regular file, is not used. The script prints
  `Warning: <dir>/run.log is a symlink or not a regular file; logging to run_<JOBID>.log instead`
  (to the PBS output, and again into the new log) and logs to
  `run_<JOBID>.log`.
- If `run_<JOBID>.log` itself exists or is a link, the script stops with exit 1
  before staging, so nothing is appended to an unknown file and no scratch is
  created.
- A regular `run.log` is appended to as before.

## Decisions and rejected alternatives

- Fall back to a per-job log rather than refusing the job: a stale link left by
  an earlier setup should not cost a queue slot, and the link is never touched.
- Rejected: removing or replacing the user's link (AGENTS.md: never remove user
  symlinks); resolving the link and checking its target (the target may be
  anywhere and shared).
- Like the copyback preflight, this assumes the submit directory does not change
  under the job (no protection against concurrent replacement).

## Verification

New `tests/test_runlog_link.py` (rendered ACE script, stub `mpirun`):
linked `run.log` leaves its target unchanged and the job logs to
`run_runlog-job.log` with exit 0; an existing `run_<JOBID>.log` beside a linked
`run.log` stops with exit 1 before staging; a directory named `run.log` falls
back too; a regular `run.log` is still appended. 1 of 4 before (the regular
case), 4 of 4 after. With the other job-script modules: 48 passed. The rendered
script passes `shellcheck --severity=warning`.
