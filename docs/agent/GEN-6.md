# GEN-6 — HPC site profiles: design step

Status: ADR-0007 proposed on branch `docs/adr-0007-site-profiles` (2026-12-24).
Nothing is implemented. No code, test, golden, BACKLOG row or generated file changed.
The next step is the maintainer's answer to the open questions of
`docs/adr/0007-hpc-site-profiles.md`.

## Why now

The maintainer deferred GEN-6 until early-to-mid November 2026 or later and wrote
that this is not an automatic restart date (BACKLOG, scheduling update of 2026-10-26).
That date has passed and AUDIT D-9 was folded into GEN-6 on 2026-12-24, so the
architecture review that AGENTS.md section 9 requires before any GEN item is done
now, as a proposal only.

## What was read

- AGENTS.md, CLAUDE.md, `docs/adr/0000-template.md`, ADR-0001 (`sites` layer),
  ADR-0006 (section (e) and the `site_defaults` row of the registry schema).
- BACKLOG rows GEN-6 and HPC-1 and the scheduling update; `docs/decisions.tsv` rows
  AUDIT D-9, GEN-7 S5 and GEN-7 S8; `docs/agent/GEN-7.md` sections 3.2 and 3.3;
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
  `tests/test_prep_generic_md.py` (argon run.sh asserts).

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
- No shell command or CLI flag sets `modules` or `lammps_bin`; only the API does.
- A file whose first line is `#!...sh` is checked as shell by `tools/check.py`, so a
  run-logic template stored as a shell file would have its `#PBS` lines reported as
  comments; strings in Python and JSON values are not checked.

## Prototype (throwaway, outside the repository, not committed)

A renderer with the slots proposed in ADR-0007 and the `nus-pbs` values of its
section 2, using run-logic lines cut from the rendered ACE case A script:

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
exactly in ADR-0007 section 5). Eleven open questions, each with a recommendation.

## Not done

No implementation, no test change, no BACKLOG or `docs/waiting-for-user.md` update, no
`docs/decisions.tsv` row, no real HPC or LAMMPS run.
