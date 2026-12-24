# GEN-6 — HPC site profiles: design step

Status: ADR-0007 proposed on branch `docs/adr-0007-site-profiles` (2026-12-24).
Nothing is implemented. No code, test, golden, BACKLOG row or generated file changed.
The next step is the maintainer's answer to the open questions of
`docs/adr/0007-hpc-site-profiles.md`.

## Why now

GEN-6 is still deferred. The maintainer deferred it until early-to-mid November 2026
or later and wrote that this is not an automatic restart date (BACKLOG, scheduling
update of 2026-10-26). Later decisions restate the deferral: the 2026-12-18 GEN order
(`docs/decisions.tsv:51`, delegated by the maintainer: "GEN-6 stays deferred"), the
BACKLOG order line (`docs/agent/BACKLOG.md:538`) and its 2026-12-24 checkpoint (`:463`),
and `docs/waiting-for-user.md:160` (2026-12-24). The AUDIT D-9 answer of 2026-12-24
(`docs/decisions.tsv:109`) folds D-9 into GEN-6 but does not lift the deferral.

So the November date passing is not a reason to start. ADR-0007 is a proposal made
against that status: it does the architecture review that AGENTS.md section 9 requires
before any GEN item, so that the maintainer can decide with a concrete design. Its
first open question is whether to lift the deferral, and no stage starts before that
answer.

## What was read

- AGENTS.md, CLAUDE.md, `docs/adr/0000-template.md`, ADR-0001 (`sites` layer),
  ADR-0006 (section (e) and the `site_defaults` row of the registry schema).
- BACKLOG rows GEN-6 and HPC-1, the scheduling update, the Phase 2 order line and the
  2026-12-24 checkpoint; `docs/decisions.tsv` rows GEN order (2026-12-18), AUDIT D-9,
  GEN-7 S5 and GEN-7 S8; `docs/waiting-for-user.md`; `docs/agent/GEN-7.md` sections 3.2 and 3.3;
  AUDIT-20261104 D-9 and its "Not findings" note on the run script; REV-PREP-1, 5, 8,
  9 and 10 devlogs; `.cursor/rules/hpc-job-scripts.mdc`.
- Code, in full where it emits or feeds the job script:
  `lammpkeeper/domains/fe_oxidation/prep_templates.py` (`render_run_script`, 535-764),
  `prep_state.py` (site attributes and resolvers), `prep_writers.py`
  (`write_run_script`, `write_all`), `prep_recipe.py`, `prep/recipes/generic_md.py`
  (`_site_state`, `render_run_script`), `prep/shell.py` (`set queue|ncpus|walltime|memory`,
  `show hpc`, recipe write warning), `prep/cli.py`, `forcefields/schema.py` and
  `registry.py` (`site_defaults`, built-in loading), `pyproject.toml`, `tools/check.py`
  (`kind_of`).
- Tests: `tests/_prep_baseline.py`, `tests/test_prep_baseline.py`, the HPC-1 harness
  `tests/test_job_script_safety.py`, `tests/test_copyback_safety.py`,
  `tests/test_audit_prep.py` (the three that edit rendered text),
  `tests/test_exclusive_claim.py`, `tests/test_job_signals.py`,
  `tests/test_runlog_link.py` (with the three above, the six that set
  `state.lammps_bin` to a stub), `tests/test_prep_generic_md.py` (argon run.sh asserts);
  `domains/fe_oxidation/prep_recipe.py` (`parameter_names`, `apply`),
  `prep/config.py` (`COMMON_KEYS`).

## Measured facts

- `render_run_script` is the only producer of run.sh. It is called by the legacy
  writers, the fe_oxidation recipe and `generic_md`, which builds a throwaway
  `PreState` only to carry the site values.
- Rendered ACE case A run.sh: 199 lines, 7886 bytes; ReaxFF files 7887 bytes. The six
  frozen run.sh hashes of `test_prep_baseline.py` were reproduced from this checkout
  (`61d8d8be...` for ACE case A, and so on).
- Site text in the generated file: lines 2-7 (PBS header), 11-12 (`PBS_O_WORKDIR`,
  `PBS_JOBID`), 31-33 (modules), 34-39 (gcc-9.2.0 compiler variables, PATH,
  `OMP_NUM_THREADS`, `LD_LIBRARY_PATH`), 40-44 (binary and its fallback), 52
  (`PBS_NODEFILE` process count), 55 (`/hpctmp` scratch default) and the launcher
  words of the `mpirun` line. The table with template line numbers is in ADR-0007,
  Context.
- The six frozen files differ from each other only in lines 2, 4, 5, 8-10 and 52.
- Site values come from `PreState` literals (`queue`, `modules`, `lammps_bin`,
  `use_scratch`; fallbacks 24 cores, 48 GB, 72 h) and from the force-field entries'
  `site_defaults`. `use_scratch` is shown by `show hpc` and read nowhere else.
- No shell command sets `modules` or `lammps_bin`, but a run config does: the
  fe_oxidation recipe takes every public `PreState` field under `parameters`, applied by
  `--config` and the shell `config` command. A config setting `modules: ["foo/1.0"]`,
  `lammps_bin: "/opt/other/lmp"` and `queue: "otherq"` wrote `#PBS -q otherq` (line 3),
  `module load foo/1.0 ...` (line 33) and `LAMMPS_EXECUTABLE="/opt/other/lmp"` (line 40)
  with `--build --write runscript`. The Python API sets them too.
- A file whose first line is `#!...sh` is checked as shell by `tools/check.py`, so a
  run-logic template stored as a shell file would have its `#PBS` lines reported as
  comments. Python files are checked for comments and for bare string statements
  (docstrings included); an assigned or returned string and JSON values are not
  checked.

## Prototype (throwaway, outside the repository, not committed)

A renderer with the slots of the first ADR-0007 draft (process-count line and
launcher as free text, before the closed forms of the review revision) and the
`nus-pbs` values of its section 2, using run-logic lines cut from the rendered ACE
case A script:

| Check | Result (measured) |
|---|---|
| `nus-pbs` (legacy checks) against `render_run_script` for ACE, ReaxFF-2010, ReaxFF-2015, cases A and B | 6 of 6 byte-identical |
| `nus-pbs` with strict checks (D-9 text) | +276 bytes in all six files (199 to 203 lines); `bash -n` 0; `shellcheck --severity=warning` clean |
| `slurm-generic` render (ACE case A job) | 188 lines, 7282 bytes; `bash -n` 0; shellcheck clean |
| `local` render | 182 lines, 7095 bytes; `bash -n` 0; shellcheck clean |
| `local` with stub `lmp` and `mpirun`: success / `mpirun` exit 3 / no `mpirun` on a restricted PATH | exit 0, outputs copied, scratch removed / exit 3, `failed_<JOBID>` archive / exit 1 with "Error: mpirun not found on PATH" before scratch was created |

A first "no mpirun" attempt was invalid because the development host has a system
`mpirun` in `/usr/bin`; the repeated run used a PATH with only the needed tools. The
prototype is evidence for feasibility, not a replacement for the staged tests.

## Proposed

ADR-0007: JSON site profiles under `lammpkeeper/sites/` (built-ins `nus-pbs`,
`slurm-generic`, `local`), one run-logic template in `lammpkeeper/prep/jobscript.py`,
explicit selection (`--site`, `--site-file`, `LKPR_SITE_PATH`, config `site`, shell
`set site`; default `nus-pbs`; nothing detected), byte identity of `nus-pbs` proven
by the existing frozen hashes through stages S0 to S5, and the run-time D-9 checks in a
separately gated stage S6 that changes five places of every `nus-pbs` run.sh (listed
exactly in ADR-0007 section 5). User values for `queue`, `modules` and `lammps_bin`
keep winning over the profile through 1.x (a notice, never an error, for a differing
`modules` or `lammps_bin`). Twelve open questions, each with a recommendation; the
first asks whether to lift the GEN-6 deferral.

## Review corrections (2026-12-24)

A review of the first draft found, and this revision fixes: the claim that only the
API sets `modules` and `lammps_bin` (run configs do); an S6 mismatch error that would
have broken the six stub harnesses, existing run configs and SemVer inside 1.x (now a
notice only); a deprecation list that also named `queue`; no frozen hashes for
`modules` and `lammps_bin` overrides (added to S0 and the S3 done-when); a "why now"
that left out the 2026-12-18 and 2026-12-24 statements that GEN-6 stays deferred (now
open question 1); free shell text in profile slots (now closed forms and character
sets); a strict-mode rewrite of `:${NAME}` values (now an explicit `prepend` entry);
D-9 counted as closed with `modules.verify` false (now partly fixed); the shell help
line `shell.py:1082`, the `COMMON_KEYS` change, stateless `set site`/`show hpc` and the
"registered but not selected" rule for config and shell; the `tools/check.py`
description; the harness string citations; the ADR-0001 site-name spelling.

## Not done

No implementation, no test change, no BACKLOG or `docs/waiting-for-user.md` update, no
`docs/decisions.tsv` row, no real HPC or LAMMPS run.
