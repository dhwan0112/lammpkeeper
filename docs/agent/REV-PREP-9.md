# REV-PREP-9: a symlinked input no longer fails a successful run (AUDIT-20261104 D-1)

## Scope

AUDIT-20261104 D-1. The generated job script stages the input script and the
required files (data, regions, potential) into scratch with `cp`, so scratch
holds regular-file copies under the same names. On success the copyback
preflight walks every scratch child, including those staged copies, and
`copyback_path_safe` rejects any destination that is a symlink. A run
directory whose potential (or any other staged input) is a symlink, the usual
way to share one potential across a matrix of runs, therefore ended with
"failed to copy results", exit 1 and the results left in scratch although
LAMMPS exited 0.

Approved under the AGENTS.md §8 gate for generated job scripts on 2026-12-18
(maintainer answer "권장안으로 전부 진행", D-1 and D-2 first).

## Design

- `staged_input_unchanged NAME` (generated shell function) is true when NAME
  is the basename of the input script or of a required file, the scratch entry
  is a regular file and not a link, and `cmp -s` finds its bytes equal to the
  submit-directory original (followed through any link).
- On success (`EXIT_CODE` 0) the copyback list skips such entries and prints
  `Unchanged staged input, not copied back: NAME`. The submit directory already
  holds those bytes, so nothing is lost and the user's link is never touched.
- A staged input that the run changed stays in the list, so a symlinked
  destination is still refused by the existing preflight (exit 1, scratch kept),
  and a regular one is overwritten as before.
- The failure path is unchanged: the fresh `failed_<JOBID>` archive still
  receives every staged input.
- If `cmp` is missing the function returns nonzero and the previous behaviour
  applies (visible failure, scratch kept).

## Decisions and rejected alternatives

- Compare contents instead of skipping staged names outright: a run that
  rewrites its own input must not lose that change silently.
- Rejected: staging with links instead of copies (a solver writing to a staged
  file would then write through to the shared original); dereferencing or
  replacing user links at copyback (AGENTS.md: never remove user symlinks);
  copying staged inputs on the failure path only (same result, more branches).

## Verification

New `tests/test_staged_input_links.py`, built on the rendered-script harness
of `test_copyback_safety.py` (stub `mpirun`, guarded `cp`/`rm`):

| Test | Before | After |
|---|---|---|
| symlinked potential, solver exit 0: success, outputs copied, link and target unchanged, scratch removed | fail (exit 1, scratch kept) | pass |
| every staged input a symlink | fail | pass |
| solver rewrites the linked potential: exit 1, link target unchanged, scratch kept with the rewritten copy | pass | pass |
| solver exit 37 with a linked potential: archive holds every staged input | pass | pass |

`test_copyback_safety` and `test_job_script_safety` (35 tests) pass unchanged;
`test_audit_prep`, `test_cli_flags` and `test_audit_verifier` pass; the rendered
ACE and ReaxFF scripts pass `shellcheck --severity=warning`. Not run on a PBS
system (no site access from the session).

## Limits

- Equality is checked by content only. A staged input whose link target is
  replaced during the run by another file with identical bytes is treated as
  unchanged, which is harmless.
- Required files given with a directory part are compared through their path
  in the submit directory, and their scratch copy by basename, as staging does.
