# REV-PREP-8: scratch and failure archives are claimed with noclobber, not by mkdir alone

## Scope

Found during REV-VERIFY-2: the generated job script claims its scratch
directory and its `failed_<JOBID>` archive with `mkdir` (no `-p`), relying on
`mkdir` failing when the directory exists. GNU coreutils does; uutils
coreutils 0.8.0 (measured on the dev host) reported success to two of three
concurrent callers in 2 of 30 races, so two jobs could share one scratch or
archive. Approved under the AGENTS.md §8 gate on 2026-12-18.

## Design

- `claim_directory DIR` (generated shell function) succeeds only if DIR is a
  real directory, not a link, and `( set -C; echo "$JOBID" > DIR/.lkpr-claim )`
  creates the marker. `set -C` is bash's noclobber, an exclusive create
  (`O_EXCL`) done by the shell, so it does not depend on the `mkdir`
  implementation.
- Scratch: `mkdir` and then `claim_directory`; a lost claim stops the job
  before staging with "scratch directory is already claimed by another job".
- Failure archive: `mkdir` and `claim_directory`; a lost claim leaves
  `DEST_READY=0`, so the existing path keeps scratch and returns the solver's
  status.
- The scratch marker is not copied back; the archive keeps its marker, which
  names the job that wrote it. Scratch cleanup removes the scratch marker.

## Decisions and rejected alternatives

- Marker inside the directory rather than a sibling claim file: nothing extra
  is left beside scratch or in the submit directory on success.
- Rejected: checking that the new directory is empty (two racers both see it
  empty); `mkdir` from a different implementation (the node decides);
  `flock` (not on every node, and the claim must persist across the job).

## Verification

New `tests/test_exclusive_claim.py` with a `mkdir` shim that, like the
measured uutils race, reports success for an existing directory:
a scratch already claimed by another job stops this job before staging and
leaves the other job's files alone; an archive already claimed by another job
is not written into and scratch is kept with the solver's status 37; the
scratch marker is not copied back on success; a normal failure archive holds
this job's claim. 1 of 4 before (the success case), 4 of 4 after; with the
other job-script modules 52 passed. The rendered script passes
`shellcheck --severity=warning`.
