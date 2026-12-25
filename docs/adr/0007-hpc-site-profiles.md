# ADR-0007: HPC site profiles: scheduler, environment and scratch as data, run logic as one template

- **Status:** accepted on 2026-12-25 for stages S0 to S5 (open questions 1 and 2);
  open questions 3 to 12 and stage S6 not yet answered
- **Date:** 2026-12-24
- **Deciders:** 김동환 (maintainer). Agents may draft; only the maintainer accepts.
- **Backlog:** GEN-6 (also AUDIT-20261104 D-9; touches ADR-0006 (e) and the
  `site_defaults` note of its registry schema)
- **Baseline:** `c627bed`
- **Evidence:** `docs/agent/GEN-6.md` (what was read, measured site lines, prototype
  results)

Accepted by the maintainer on 2026-12-25, in answer to open questions 1 and 2: both
approved ("둘 다 승인"); the GEN-6 deferral is lifted and stages S0 to S5 start, with the
new package `lammpkeeper/sites/` and `lammpkeeper/prep/jobscript.py` as designed below.
Every `nus-pbs` run.sh must stay byte-identical. Open questions 3 to 12 and stage S6
were not part of that answer: S6 stays behind its own gate, and where S3 to S5 need one
of questions 5 to 12 they follow the recommended option as a provisional choice, listed
in `docs/agent/GEN-6.md`. The proposal of 2026-12-24 said GEN-6 was still deferred and
that nothing started before this answer; that paragraph is in the history of this file.

## Context

### What emits the job script today (measured by reading, line numbers at `c627bed`)

- `lammpkeeper/domains/fe_oxidation/prep_templates.py:535-764` `render_run_script(build,
  state, names=None, required=None, lammps_vars=None, job_name=None)` returns one
  f-string. It is the only producer of `run.sh`. Callers:
  - `prep_writers.py:164-175` `write_run_script` and `:202` `write_all` (Fe-O, legacy
    state path); the save message says `(PBS, N cores, H hr)` (`:173`).
  - `domains/fe_oxidation/prep_recipe.py:147-148` (fe_oxidation recipe).
  - `prep/recipes/generic_md.py:667-689`: `_site_state(ff)` builds a throwaway
    `PreState` only to carry the site values, then calls the same function with its own
    names, required files, `-var` options and job name (decision GEN-7 S8).
  - `prep/shell.py:637-646` prints, for recipe writes, "run.sh targets the NUS PBS site
    (modules, /hpctmp scratch, queue) until site profiles exist (GEN-6)".
  - `prep/shell.py:1082`, the shell help, describes `write runscript` as "Write PBS
    run.sh only". *Measured:* `git grep -i pbs` over the Python code of `lammpkeeper/`
    finds, besides the template, only `prep_writers.py:173`, `shell.py:645` and
    `shell.py:1082`; the queue literal `prep_state.py:146` is the other site value
    outside the template.
- Site values live on the Fe-O parameter object, `domains/fe_oxidation/prep_state.py`:
  `queue = 'colo-chmlu'` (`:146`), `modules = ['gcc/9.2.0', 'openmpi/4.1.2']` (`:150`),
  `lammps_bin = '${HOME}/local/lammps/bin/lmp'` (`:151`), `use_scratch = True` (`:152`).
  Resource fallbacks are literals in the resolvers: 24 cores (`get_ncpus`, `:248-254`),
  48 GB (`get_memory_gb`, `:273-278`), 72 h (`get_walltime_hr`, `:280-285`). The
  force-field entry's `site_defaults` (`forcefields/schema.py:56`, `:370-375`;
  `registry.py:159-160`) is copied into the preset view (`prep_state.py:48-52`): ACE 48
  cores / 96 GB / 120 h / grid 6x8, ReaxFF 24 / 48 / 72.
- Shell: `set queue`, `set ncpus`, `set walltime`, `set memory|mem`, `set job_name`
  (`prep/shell.py:337-355`); `show hpc` (`:807-819`) prints `s.modules`, `s.lammps_bin`
  and `Scratch: Yes/No` from `use_scratch`. These `set` keys and `show hpc` apply to the
  fe_oxidation recipe only; the generic recipe refuses them (`shell.py:166-167`,
  `:665-668`). *Measured:* `use_scratch` is read only by `show hpc`; the script always
  stages to scratch.
- Run config: the fe_oxidation recipe takes every public `PreState` field under
  `parameters` (`domains/fe_oxidation/prep_recipe.py:82-87` `parameter_names()`,
  `apply()` at `:114-126` calls `setattr` for each), including `queue`, `modules`,
  `lammps_bin`, `use_scratch`, `ncpus`, `memory_gb`, `walltime_hr` and `job_name`. Both
  `--config` and the shell `config` command apply them (`prep/shell.py:498`). So
  `modules` and `lammps_bin` are set by run configs as well as by the Python API (the
  six stub job-script tests set `state.lammps_bin`). *Measured:* a config with
  `"parameters": {..., "modules": ["foo/1.0"], "lammps_bin": "/opt/other/lmp",
  "queue": "otherq"}` and `--build --write runscript` writes `#PBS -q otherq`,
  `module load foo/1.0 ...` and `LAMMPS_EXECUTABLE="/opt/other/lmp"`. The generic recipe
  has no config key for any site or resource value (`prep/recipes/generic_md.py:24`).
- No CLI flag touches the site directly (`prep/cli.py:13-66`); `--config` does, through
  the run config above.

### Which generated lines are site text (measured on the rendered `ace`, case A run.sh: 199 lines, 7886 bytes)

| Generated line(s) | Text (case A, ACE) | Template line | Owner |
|---|---|---|---|
| 1 | `#!/bin/bash` | 565 | run logic |
| 2-7 | `#PBS -N ace_o2_4_300K`, `-q colo-chmlu`, `-l select=1:ncpus=48:mpiprocs=48:mem=96gb`, `-l walltime=120:00:00`, `-j oe`, `-o pbs_output.log` | 566-571 | **site** (scheduler header) |
| 8-10 | `lammps_input_script=`, `required_files=`, `LAMMPS_VARS=` | 572-574 | recipe (ADR-0006 (e)) |
| 11 | `CurrDir="${PBS_O_WORKDIR:-$(pwd)}"` | 575 | **site** (submit-dir variable) |
| 12 | `JOBID="${PBS_JOBID:-local_$$}"` | 576 | **site** (job-id variable) |
| 13-30 | run.log handling (REV-PREP-5), environment echo | 577-594 | run logic |
| 31-33 | `source /etc/profile.d/modules.sh 2>/dev/null \|\| true`, `module purge 2>/dev/null`, `module load gcc/9.2.0 openmpi/4.1.2 2>/dev/null \|\| echo "Warning: module load failed"` | 595-597 | **site** (modules) |
| 34-39 | `export OMPI_CC/OMPI_CXX/OMPI_FC=/app1/centos7/gnu/gcc-9.2.0/...`, `PATH="${HOME}/local/lammps/bin:${HOME}/local/bin:$PATH"`, `OMP_NUM_THREADS=1`, `LD_LIBRARY_PATH="/app1/centos7/gnu/gcc-9.2.0/lib64:/usr/lib64:${LD_LIBRARY_PATH}"` | 598-603 | **site** (compiler and run environment) |
| 40-44 | `LAMMPS_EXECUTABLE="${HOME}/local/lammps/bin/lmp"` and the fallback to `which lmp \|\| which lmp_mpi` | 604-608 | **site** (binary) |
| 45-51 | LAMMPS echo, required-file check | 609-615 | run logic |
| 52 | `if [ -f "$PBS_NODEFILE" ]; then NPROCS=$(wc -l < "$PBS_NODEFILE"); else NPROCS=${NCPUS:-48}; fi` | 616 | **site** (process count) |
| 53-54 | echo lines | 617-618 | run logic |
| 55 | `tdir="${LKPR_SCRATCH:-/hpctmp/$USER/$JOBID}"` | 619 | **site** (scratch default; the `LKPR_SCRATCH` override is HPC-1 run logic) |
| 56-199 | scratch claim (REV-PREP-8), staging, signals (REV-PREP-10), copyback preflight (REV-PREP-1, REV-PREP-9), cleanup (HPC-1); `mpirun -np "$NPROCS"` at template line 651 | 620-764 | run logic, except the launcher word `mpirun -np "$NPROCS"` (**site**) |

*Measured:* the six frozen run.sh files (ACE, ReaxFF-2010, ReaxFF-2015, cases A and B of
`tests/_prep_baseline.py`) differ from each other only in lines 2, 4, 5, 8-10 and 52.
No line after 55 other than the launcher holds a site or scheduler word.

### Constraints

- ADR-0001 (accepted) puts HPC/scheduler profiles in a `sites` layer: modules, scratch,
  paths, never physics. AGENTS.md section 3: explicit beats inferred.
- ADR-0006 (e) (accepted) kept every site line byte-for-byte in one block for GEN-6 and
  says a `nus-pbs` profile must reproduce it byte for byte. Its registry schema marks
  `site_defaults` as "moves to a site profile in GEN-6".
- BACKLOG GEN-6 done-when: `nus-pbs` output byte-identical to today's script (after the
  HPC-1 fix); `slurm-generic` and `local` pass `bash -n` and the stubbed
  failure-injection test. BACKLOG and `docs/decisions.tsv` (2026-12-24, AUDIT D-9): the
  gcc-9.2.0 paths and the quiet module and binary fallbacks are fixed in GEN-6, not
  before.
- AUDIT-20261104 D-9 (P3, confidence medium): compiler paths ignore `state.modules`;
  `module load ... 2>/dev/null || echo Warning` stays silent where Environment Modules
  3.x returns 0 on a failed load; `LD_LIBRARY_PATH=...:${LD_LIBRARY_PATH}` leaves an
  empty entry (current directory) when unset; a missing configured `lmp` silently falls
  back to any `lmp`/`lmp_mpi` on PATH; `mpirun` is never checked.
- Three harnesses edit the rendered text by string replacement before running it. All
  three replace the line `source /etc/profile.d/modules.sh 2>/dev/null || true`.
  `tests/test_job_script_safety.py:180-187` asserts that `/hpctmp/` is present and
  replaces the prefix `/hpctmp/`; `tests/test_copyback_safety.py:40-48` and
  `tests/test_audit_prep.py:372-377` replace `/hpctmp/$USER/$JOBID` (the first also
  asserts each string occurs exactly once and that no `/hpctmp/` is left). They depend
  on those exact strings, so any profile change to the scratch default must keep both
  the `/hpctmp/` prefix and the full `/hpctmp/$USER/$JOBID` text.
- Six stub harnesses render the real script with a stub `lmp`, `mpirun` and `module`
  and set `state.lammps_bin` to the stub path: `tests/test_job_script_safety.py:60`,
  `tests/test_copyback_safety.py:76`, `tests/test_audit_prep.py:348`,
  `tests/test_exclusive_claim.py:21`, `tests/test_job_signals.py:37`,
  `tests/test_runlog_link.py:19`. Each value differs from the `nus-pbs` binary
  `${HOME}/local/lammps/bin/lmp`. Today they would not notice an ignored `lammps_bin`:
  the template fallback `which lmp` (`prep_templates.py:605-607`) finds the stub on
  their PATH.
- `tools/check.py:51-72` classifies any file whose first line is `#!...sh` as shell and
  checks it for comments, so a template file that starts with `#!/bin/bash` would have
  its `#PBS` lines reported as comments. Python files are checked for comments
  (`tokenize`) and for bare string statements, docstrings included (`ast`,
  `python_comment_lines` at `:74`); a string that is assigned or returned is not
  checked, and JSON files have no kind and are not checked. So the template must be an
  assigned or returned string, never a bare triple-quoted statement. *Inferred from
  reading.*
- `pyproject.toml:63-67` lists packages explicitly and ships `lammpkeeper.forcefields`
  JSON as package data; a new package must be added to both lists.
- GEN-6 is deferred. The maintainer deferred site work until "early-to-mid November
  2026 or later" and wrote that this is not an automatic restart date (BACKLOG
  scheduling update, 2026-10-26). Later decisions keep it deferred: the 2026-12-18 GEN
  order (`docs/decisions.tsv:51`, delegated by the maintainer: "GEN-6 stays deferred"),
  the BACKLOG order line (`docs/agent/BACKLOG.md:538`) and 2026-12-24 checkpoint
  (`:463`), and `docs/waiting-for-user.md:160` (2026-12-24). The AUDIT D-9 answer of
  2026-12-24 (`docs/decisions.tsv:109`) folds D-9 into GEN-6 but does not lift the
  deferral. So the November date passing is not a reason to start; this ADR is only a
  proposal and waits on open question 1. No real HPC run is part of this ADR.

## Options

- **A. Do nothing.** run.sh stays NUS-only; the generic recipe keeps its warning and its
  `PreState` site holder; D-9 stays open. Fe-O: unchanged. Generality: none (ADR-0001
  goal "any HPC site" unmet). Compatibility: unchanged.
- **B. Site profiles as JSON package data plus one run-logic template in Python
  (chosen).** Every site line of the table above becomes a field of a profile; the
  run logic (lines 1, 8-10, 13-30, 45-51, 53-54, 56-199) stays one Python string with
  named slots. Built-ins `nus-pbs`, `slurm-generic`, `local`; user profiles from explicit
  files. Cost: one package, one renderer, tests. Fe-O: run.sh bytes unchanged until a
  separately gated D-9 stage. Generality: a new site is one JSON file. Compatibility:
  default stays `nus-pbs`; flags and config keys are additive.
- **C. Profiles as verbatim text blocks** (each profile stores lines 2-7, 11-12, 31-44,
  52, 55 as raw text). Simplest identity proof, but the D-9 problems cannot be checked
  (modules and compiler paths stay unrelated strings), a profile can inject any shell
  into the header, and a Slurm profile repeats the block by hand. Rejected.
- **D. A template language** (jinja2 or `.sh.in` files). jinja2 is not a core
  dependency (NumPy only, AGENTS.md section 5); a shell template file trips the
  comment check (see Constraints) and makes the run logic editable per site, which
  invites copies of the safety code. Rejected.
- **E. Detect the site** from hostname, `qsub`/`sbatch` on PATH or `PBS_*`/`SLURM_*`
  variables. Violates "explicit beats inferred"; the script is written on one machine
  and run on another. Rejected.

## Decision

Adopt B, in the stages of the migration plan below. Nothing changes the bytes of any
`nus-pbs` script until stage S6, which is a separate AGENTS.md section 8 gate.

### 1. Where things live

- `lammpkeeper/sites/` (the ADR-0001 `sites` layer): `schema.py` (validation,
  `SiteError`, a `ValueError` subclass), `registry.py` (built-ins, user files, lookup),
  `builtin/nus-pbs.json`, `builtin/slurm-generic.json`, `builtin/local.json`, loaded with
  `importlib.resources` like `forcefields/builtin`. `pyproject.toml` gains the package
  and `"lammpkeeper.sites" = ["builtin/*.json"]`.
- `lammpkeeper/prep/jobscript.py`: `render_job_script(job, site)`, holding the run
  logic moved verbatim from `prep_templates.py:564-764`, with slots only where the table
  says **site**. `job` is a small frozen object: `input_name`, `required` (list),
  `lammps_vars`, `job_name`, `ncpus`, `memory_gb`, `walltime_hr`. The template stays a
  Python string (the comment check and the "one copy of the safety code" rule).
- `prep_templates.render_run_script` keeps its signature and output; it becomes an
  adapter that builds `job` from the state and calls `render_job_script` with the
  state's site profile. `generic_md.render_run_script` does the same and drops
  `_site_state`.

### 2. Profile data model (JSON, `schema_version` 1)

Closed key sets; duplicate keys and `NaN`/`Infinity` are rejected (same loader hooks as
the force-field registry, decision GEN-7 S1).

| Key | Meaning | `nus-pbs` value (today's bytes) |
|---|---|---|
| `schema_version` | `1` | `1` |
| `name` | `[a-z0-9][a-z0-9_-]*`; no shadowing of another loaded name | `nus-pbs` |
| `description` | text for `show hpc` | "NUS PBS site: gcc 9.2.0 and OpenMPI 4.1.2 modules, /hpctmp scratch" |
| `scheduler.kind` | `pbs`, `slurm` or `none`; fixes `directive` (`#PBS`, `#SBATCH`, none) | `pbs` |
| `scheduler.header` | list; each item a string or `{"text", "if"}`; every line must start with the kind's directive and a space; placeholders from a closed set `@job_name@ @queue@ @ncpus@ @memory_gb@ @walltime_hr@`, `@@` is a literal `@`, unknown placeholder = error; a line holds printable ASCII only, without backtick, backslash or `$`; `{"if": "queue"}` drops the line when the queue is null | `#PBS -N @job_name@`, `#PBS -q @queue@`, `#PBS -l select=1:ncpus=@ncpus@:mpiprocs=@ncpus@:mem=@memory_gb@gb`, `#PBS -l walltime=@walltime_hr@:00:00`, `#PBS -j oe`, `#PBS -o pbs_output.log` |
| `scheduler.submit_dir_var` | variable name or null; renders `CurrDir="${VAR:-$(pwd)}"` or `CurrDir="$(pwd)"` | `PBS_O_WORKDIR` |
| `scheduler.job_id_var` | variable name or null; renders `JOBID="${VAR:-local_$$}"` or `JOBID="local_$$"` | `PBS_JOBID` |
| `scheduler.nprocs` | closed form `{nodefile, count_var}`, both variable names `[A-Z_][A-Z0-9_]*`, `nodefile` may be null; renders `if [ -f "$NODEFILE" ]; then NPROCS=$(wc -l < "$NODEFILE"); else NPROCS=${COUNT_VAR:-@ncpus@}; fi`, or `NPROCS=${COUNT_VAR:-@ncpus@}` when `nodefile` is null; no free shell text | `{"nodefile": "PBS_NODEFILE", "count_var": "NCPUS"}` (renders today's line 52) |
| `queue` | string `[A-Za-z0-9._-]+` or null | `colo-chmlu` |
| `modules` | null, or `{init, purge, load, verify}`: `init` an absolute path `/[A-Za-z0-9_./+-]*` sourced quietly, `purge` bool, `load` list of names `[A-Za-z0-9_./+-]+`, `verify` bool (S6) | `{"init": "/etc/profile.d/modules.sh", "purge": true, "load": ["gcc/9.2.0", "openmpi/4.1.2"], "verify": true}` |
| `environment` | ordered list; each entry is `{name, value, quote}` rendered verbatim as `export NAME=VALUE` or `export NAME="VALUE"`, or `{name, prepend}` (a list of path entries) rendered `export NAME="E1:E2${NAME:+:${NAME}}"`, which leaves no empty entry when `NAME` is unset; `name` `[A-Z_][A-Z0-9_]*`; a value or path entry is made only of `[A-Za-z0-9_./:+=,@%-]` and variable references `$NAME` or `${NAME}`, so no quote, backslash, backtick, space, `;`, `|`, `&` or `$(` can appear, quoted or not; the renderer never rewrites `value` | `OMPI_CC`, `OMPI_CXX`, `OMPI_FC` (unquoted gcc-9.2.0 paths), `PATH` (quoted), `OMP_NUM_THREADS` `1` (unquoted), `LD_LIBRARY_PATH` (quoted `value` with today's text until S6; S6 changes this entry to `prepend`, section 5) |
| `lammps` | exactly one of `{"path": P}` (an executable path in the character set of `environment` values, may use `${HOME}`) or `{"command": C}` (a name `[A-Za-z0-9_.+-]+`, looked up with `command -v`, resolved path printed) | `{"path": "${HOME}/local/lammps/bin/lmp"}` |
| `launcher` | list of the words before `"$LAMMPS_EXECUTABLE"`, joined by one space; each word is `[A-Za-z0-9_./=:+-]+` or the literal `"$NPROCS"`; the first word is a program name | `["mpirun", "-np", "\"$NPROCS\""]` (renders `mpirun -np "$NPROCS"`) |
| `scratch_default` | text after `${LKPR_SCRATCH:-`, in the character set of `environment` values; must start with `/` or `$CurrDir/` (the run-time absolute check of HPC-1 stays) | `/hpctmp/$USER/$JOBID` |
| `checks` | `legacy` (today's quiet text, only for byte identity) or `strict` (D-9 text, section 5) | `legacy` until S6, then `strict` |
| `resource_fallbacks` | `{ncpus, memory_gb, walltime_hr}`, positive integers, used only when neither the user nor the force-field entry gives a value | `{24, 48, 72}` |

`slurm-generic`: `kind slurm`; header `--job-name=@job_name@`, `--partition=@queue@`
(`if queue`), `--nodes=1`, `--ntasks=@ncpus@`, `--mem=@memory_gb@G`,
`--time=@walltime_hr@:00:00`, `--output=slurm_output.log`; `SLURM_SUBMIT_DIR`,
`SLURM_JOB_ID`; `nprocs` `{null, SLURM_NTASKS}` (`NPROCS=${SLURM_NTASKS:-@ncpus@}`); `queue` null; `modules` null;
`environment` only `OMP_NUM_THREADS=1`; `lammps {"command": "lmp"}`; launcher
`mpirun -np "$NPROCS"`; scratch `$CurrDir/.lkpr-scratch/$JOBID`; `checks strict`;
fallbacks 1 core, 4 GB, 1 h.

`local`: `kind none`, empty header, both variables null, `nprocs` `{null, LKPR_NPROCS}`
(`NPROCS=${LKPR_NPROCS:-@ncpus@}`), otherwise as `slurm-generic`.

Every profile value is a closed form, a closed choice or a restricted character set,
so a profile can name programs, paths, modules and variables but cannot add a shell
command. *Inferred, not measured:* these closed forms render the same text as the
free-text slots the throwaway prototype used (section 4); S2's byte test proves it.

Precedence of resource values: explicit user value > the force-field entry's
`site_defaults` > the profile's `resource_fallbacks`. Explicit sources are, for the
fe_oxidation recipe only, the shell `set ncpus|walltime|memory`, the run-config
`parameters` `ncpus`, `walltime_hr` and `memory_gb`, and the Python API. The generic
recipe has no explicit resource source and GEN-6 adds none (its `set ncpus` stays
refused); it takes `site_defaults`, then the fallbacks. The force-field key keeps its
name and place (see open question 8); its schema note is updated to "job-size hints;
site profiles supply only fallbacks".

Precedence of `queue`, `modules` and `lammps_bin` (fe_oxidation recipe): explicit user
value (shell `set queue`; run-config `parameters` `queue`, `modules`, `lammps_bin`;
the Python API) > the selected profile. A config's `site` is applied before its
`parameters`, so a config that sets both keeps its own values. `use_scratch` stays
accepted from configs and the API and keeps having no effect on the script, as today.
What happens when an explicit `modules` or `lammps_bin` differs from the profile is
section 5.

### 3. How a profile is chosen: explicitly, never guessed

- CLI: `--site NAME` selects; `--site-file PATH` (repeatable) registers profile files.
  `--site-file` without `--site` is an argparse error ("name the profile with --site"),
  so a registered file is never selected by accident and never ignored silently.
- Environment: `LKPR_SITE_PATH` adds directories of profile files (registration only,
  never selection), mirroring `LKPR_FF_PATH`.
- Run config (`--config`): optional keys `site` (name) and `site_files` (paths relative
  to the config file), additive to schema version 1. Schema version 1 has a closed
  top-level key set, so `lammpkeeper/prep/config.py` `COMMON_KEYS` gains `site` and
  `site_files`; the loader keeps common keys out of `recipe_config` (`config.py:72`), so
  neither recipe's closed key set (`generic_md.CONFIG_KEYS`, the fe_oxidation
  `parameters` check) changes. `site_files` without `site` is a config error with the
  same message as the CLI. `--site` together with a config that names a different site
  is an error.
- Shell: `set site NAME`, `set site_file PATH`; `reset` keeps the site; `show hpc` prints
  the name, the source (`builtin:nus-pbs.json` or the file path) and the profile's
  SHA-256. `set site`, `set site_file` and `show hpc` work for stateless recipes too
  (`site` and `site_file` join `STATELESS_SET_KEYS`; for them `show hpc` prints the site
  part only). `set site_file` registers only; writing run.sh while a file registered
  this way was never followed by `set site` stops with the same "name the profile"
  error. `set site` re-initialises `queue`, `modules` and `lammps_bin` from the new
  profile and prints that it did, so an override made before it is replaced visibly,
  never silently kept or dropped.
- No choice made: `nus-pbs`, a fixed, documented default (today's behaviour), not an
  inference. Writing run.sh prints one line naming the profile and how to change it;
  the generic recipe's NUS warning (`prep/shell.py:641-646`) becomes that line, the
  writer's save message (`prep_writers.py:173`) names the site instead of `PBS`, and the
  shell help line (`shell.py:1082`) becomes "Write the site job script (run.sh) only".
- Never consulted: hostname, PATH contents, scheduler variables, `PBS_*`/`SLURM_*` at
  generation time.
- Name collisions between built-ins, `LKPR_SITE_PATH` files and `--site-file` files are
  errors (no shadowing), the same rule as ADR-0006 (a).

### 4. How `nus-pbs` stays byte-identical, and how it is proven

- The run-logic string is moved, not retyped: the move commit keeps the bytes of every
  run-logic line, including the bash comment lines inside the string (they are part of
  the generated file and of the frozen hashes; they are not Python comments).
- Every site slot renders to the exact text of the table in section 2. Values that
  were Python literals (`colo-chmlu`, modules, `lammps_bin`, 24/48/72) move into
  `nus-pbs.json` unchanged; `PreState.reset` initialises `queue`, `modules` and
  `lammps_bin` from the selected profile, so API readers see the same values.
- Proof: `tests/test_prep_baseline.py` `EXPECTED_HASHES` already freezes the six run.sh
  files (`runscript` entries of `('ace'|'reaxff2010'|'reaxff2015', 'A'|'B')`, mode
  0o755), rendered through `write_all`, with and without ASE. These hashes stay
  untouched through S0-S5. S0 adds frozen hashes for today's argon `generic_md` run.sh
  and for site-affecting overrides, rendered by the current code before any move:
  `queue`, `ncpus`, `walltime_hr`, `memory_gb`, `job_name`, `modules` (a one-module
  list and a three-module list) and `lammps_bin` (a path other than the default), each
  set once on the state and once through a run config's `parameters`. The `modules` and
  `lammps_bin` cases are needed because the six existing hashes use the default values
  and the stub harnesses would not notice an ignored `lammps_bin` (Constraints): only
  these hashes fail if S3 drops or replaces a user's modules or binary path. S2 adds a
  test that the new renderer with `nus-pbs` equals `render_run_script` byte for byte on
  all of these.
- *Measured (throwaway prototype outside the repository, not committed):* a renderer
  with the slots above, run-logic lines cut from the rendered ACE case A script, and
  the `nus-pbs` values of section 2 reproduced all six frozen run.sh files byte for
  byte. The prototype took the process-count line and the launcher as free text; the
  closed `nprocs` and `launcher` forms of section 2 were written after it and are not
  measured (S2 proves them).

### 5. D-9: what can be loud without new bytes, and which bytes must change

Without any byte change (S3/S4, generation time):
- Compiler paths and modules belong to one profile, so they cannot drift apart through
  the site layer.
- A user value still wins (section 2): `modules` and `lammps_bin` from a run config's
  `parameters` or the Python API, and `queue` from `set queue`, a config or the API, are
  rendered as given, through all of 1.x, with no error. When an explicit `modules` or
  `lammps_bin` differs from the selected profile, the writers and the shell (not
  `render_run_script` itself) print one visible notice naming the profile, saying that
  the profile's environment entries (the compiler paths) are kept, and that a profile
  file passed with `--site-file` is the way to change them together (open question 6).
  A differing `queue` is an ordinary per-job choice and gets no notice. Existing run
  configs that set these keys and the six stub harnesses, which set `state.lammps_bin`
  to a stub, keep working unchanged.
- Making a mismatch an error would break public API (`PreState` writes) and existing
  run configs inside 1.x, against SemVer (`CHANGELOG.md`) and AGENTS.md section 3; it is
  not part of GEN-6. If wanted, it is a separate breaking change with its own approval
  and CHANGELOG entry, at 2.0.0 at the earliest.

The run-time half of D-9 cannot be fixed without changing `nus-pbs` output: a failed
`module load`, a missing binary and a missing `mpirun` happen on the compute node.
Stage S6 switches `nus-pbs` to `checks: strict`. That is an AGENTS.md section 8 change
of a generated job script and needs the maintainer's approval of these exact bytes
(ACE case A line numbers; the other five files have the same lines):

1. Line 33
   `module load gcc/9.2.0 openmpi/4.1.2 2>/dev/null || echo "Warning: module load failed"`
   becomes
   `module load gcc/9.2.0 openmpi/4.1.2 || { echo "Error: module load failed: gcc/9.2.0 openmpi/4.1.2"; exit 1; }`
   (stderr of `module` is no longer discarded).
2. Six new lines after it (only when `modules.verify` is true):
   ```bash
   for lkpr_module in gcc/9.2.0 openmpi/4.1.2; do
       case ":${LOADEDMODULES:-}:" in
           *":$lkpr_module:"*|*":$lkpr_module/"*) ;;
           *) echo "Error: module not loaded: $lkpr_module"; exit 1 ;;
       esac
   done
   ```
   This is the check that catches the Modules 3.x "exit 0 on failure" case. *Inferred,
   not measured:* Environment Modules 3.2 and Lmod both export `LOADEDMODULES`; this
   must be confirmed on the NUS cluster before S6 merges (open question 4).
3. Line 39 `export LD_LIBRARY_PATH="/app1/centos7/gnu/gcc-9.2.0/lib64:/usr/lib64:${LD_LIBRARY_PATH}"`
   becomes
   `export LD_LIBRARY_PATH="/app1/centos7/gnu/gcc-9.2.0/lib64:/usr/lib64${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"`
   (no empty entry when unset). This comes from the data, not from `checks`: the S6
   commit changes the `nus-pbs.json` entry from
   `{"name": "LD_LIBRARY_PATH", "value": "...:/usr/lib64:${LD_LIBRARY_PATH}", "quote": true}`
   to `{"name": "LD_LIBRARY_PATH", "prepend": ["/app1/centos7/gnu/gcc-9.2.0/lib64", "/usr/lib64"]}`.
   The renderer never rewrites a `value`. The `PATH` entry (line 37, `...:$PATH`) keeps
   its verbatim `value`: `PATH` is never unset in a job shell, and changing it is not in
   this list of bytes.
4. Lines 41-44 (the `which lmp || which lmp_mpi` fallback) become one line
   `if [ ! -x "$LAMMPS_EXECUTABLE" ]; then echo "Error: LAMMPS executable not found or not executable: $LAMMPS_EXECUTABLE"; exit 1; fi`
   (open question 5).
5. One new line after it:
   `command -v mpirun >/dev/null 2>&1 || { echo "Error: mpirun not found on PATH"; exit 1; }`
   (the first word of `launcher`).

Lines 31, 32, 34-38, 40 and 52-199 do not change; the compiler paths keep their text and
move into data. *Measured with the prototype:* all six files grow by 276 bytes (ACE
7886 to 8162, ReaxFF 7887 to 8163, 199 to 203 lines; `bash -n` and
`shellcheck --severity=warning` pass). With `modules.verify` false the six-line loop is
absent. Every new check runs before scratch is created, so a failure costs no staged
data, only the queue slot. S6 rebaselines exactly these six run.sh hashes (and the argon
and override hashes of S0) in one dedicated commit,
`test(golden): rebaseline prep_baseline run.sh hashes — D-9 strict site checks (GEN-6)`,
with old and new hashes and sizes and this list in the message, as REV-PREP-18 did for
the ACE input.

Test changes S6 needs, counted in its gate: the three string-replacing harnesses keep
their replacements (lines 31 and 55 are unchanged). The six stub harnesses
(`test_job_script_safety`, `test_copyback_safety`, `test_audit_prep`,
`test_exclusive_claim`, `test_job_signals`, `test_runlog_link`) already provide a stub
`module`, `mpirun` and an executable stub `lmp` set through `state.lammps_bin`; that
path still renders, because no mismatch error exists (above), and passes the new `-x`
check. Each of the six gains `LOADEDMODULES=gcc/9.2.0:openmpi/4.1.2` in its environment
so the six-line loop passes. No other test edit is planned; any further one found
during S6 is listed in the S6 PR.

`slurm-generic` and `local` are new outputs and use `strict` from the start; with
`{"command": "lmp"}` they render
`LAMMPS_EXECUTABLE=$(command -v lmp) || { echo "Error: lmp not found on PATH"; exit 1; }`.

### 6. What is not decided here

Exit codes of the generated script and of the CLI stay as they are. The run manifest
`lkpr-run.json` is unchanged; the site is not recorded in it (open question 10). No
multi-node layouts, GPU options, array jobs or `srun` launcher in the built-ins (a user
profile can set `launcher`). No real HPC submission.

## Consequences

- Easier: a new cluster is one JSON file passed with `--site-file`; the generic recipe
  loses its `PreState` site holder and its NUS-only warning; tests can run the real
  rendered script with the `local` profile instead of editing its text.
- Harder: one more package and schema to keep stable. Profile values end up in a shell
  script, so every value is a closed form, a closed choice or a restricted character set
  (section 2) and a profile cannot add a shell command; the renderer must be the only
  place that assembles lines. A user profile is still trusted for which programs, paths
  and modules it names.
- Fe-O reproducibility: unaffected. run.sh does not enter any physics; the input, data,
  regions and xyz files are not touched by any stage.
- Compatibility: `PreState.queue`, `modules` and `lammps_bin` stay writable public
  attributes and run-config `parameters` through all of 1.x; the user value wins over
  the profile, with a notice for a differing `modules` or `lammps_bin` (section 5).
  Nothing in GEN-6 turns them into errors.
- Deprecated, later: `use_scratch` (accepted from configs and the API and shown by
  `show hpc` only, as today; replaced there by the profile's scratch default);
  `checks: legacy` (accepted in user files with a visible warning after S6, removed in
  2.0.0).

### Migration plan (strangler rule: add the new path, route callers, prove bytes, then delete)

No stage starts before the maintainer answers open question 1 (lift the GEN-6
deferral) and accepts this ADR. Both were answered on 2026-12-25 (stages S0 to S5).

| Stage | Change | Done when |
|---|---|---|
| S0 | Tests only: freeze today's argon `generic_md` run.sh hash and run.sh hashes for overrides of `queue`, `ncpus`, `walltime_hr`, `memory_gb`, `job_name`, `modules` (one-module and three-module lists) and `lammps_bin`, each set on the state and through a run config's `parameters`, rendered by the current code | New hashes recorded; the six existing run.sh hashes unchanged; no production file touched |
| S1 | `lammpkeeper/sites/` schema, loader, registry, three built-in JSON files, pyproject package and package-data entries; nothing calls it | Schema tests (closed keys, duplicate keys, NaN, unknown placeholder, header line without the directive, a value outside its character set or closed form, quoted or not, a `launcher` word or `nprocs` field outside its form, bad names, no shadowing, `--site-file` same real path loaded once); a wheel built from the tree contains the JSON; S0 hashes unchanged |
| S2 | `prep/jobscript.py` `render_job_script(job, site)` with the run logic moved verbatim; unused by the writers | For every S0 case the new path with `nus-pbs` equals `render_run_script` byte for byte; `slurm-generic` and `local` renders pass `bash -n` and, where installed, `shellcheck --severity=warning` |
| S3 | `render_run_script` (both recipes, legacy writers) becomes an adapter over `render_job_script`; `PreState` site attributes come from the profile; `generic_md._site_state` removed; precedence of section 2 (user `queue`, `modules`, `lammps_bin` and resources win); the mismatch notice of section 5 | **GEN-6 byte-identity done-when:** all frozen hashes of `test_prep_baseline.py` and S0 unchanged with and without ASE, the `modules` and `lammps_bin` override hashes included; a test that a differing `modules` or `lammps_bin` prints the notice and the default prints none; HPC-1, REV-PREP-1/5/8/9/10 job-script tests pass unchanged |
| S4 | Selection: `--site`, `--site-file`, `LKPR_SITE_PATH`, config `site`/`site_files` (`COMMON_KEYS`), shell `set site`, `set site_file` (also for stateless recipes), `show hpc` name/source/SHA-256 (also for stateless recipes), writer message and shell help line (`shell.py:1082`) name the site; CHANGELOG (Added) | CLI, config and shell tests including the "registered but not selected" error for `--site-file`, config `site_files` and shell `set site_file`, the config conflict, `set site` re-initialising `queue`/`modules`/`lammps_bin` with its message, and config `site` applied before `parameters`; default output unchanged (hashes) |
| S5 | Stubbed failure injection for `slurm-generic` and `local`: the HPC-1 harness rendered through each profile (no text replacement), plus missing `lmp`, missing `mpirun` and, for a test profile with modules, a failing `module load` | **GEN-6 done-when for the new profiles:** `bash -n` and the stub cases pass for both; scratch kept and nonzero exit on every injected copy failure; checks stop before scratch is created |
| S6 | **Gate (AGENTS.md section 8):** `nus-pbs` switches to `checks: strict` and its `LD_LIBRARY_PATH` entry to `prepend` (section 5 bytes); the six stub harnesses gain `LOADEDMODULES`; dedicated rebaseline commit | Maintainer approved the bytes; stub tests for each D-9 case fail before and pass after; the six stub harnesses pass with only the `LOADEDMODULES` addition. With the `LOADEDMODULES` behaviour confirmed on the NUS cluster (open question 4): AUDIT D-9 closed. With `verify` set false instead: AUDIT D-9 recorded as partly fixed, the Environment Modules 3.x "exit 0 on a failed load" case left open |
| S7 | Cleanup: delete the old f-string body from `prep_templates.py` (adapter only), update the `site_defaults` note in the force-field schema docs, BACKLOG and `docs/recipes/generic_md.md` | No caller of the old body (grep); all tests green; layer 3 on planck |

Each stage is one commit series on its own branch and one PR, based on the previous
stage. Layer 3 (`LKPR_SLOW=1`, NumPy and native, `/verify-lkpr full`) runs on planck
before S3, S6 and S7 are offered for merge.

## Open questions for the maintainer

1. **Answered 2026-12-25: yes.** Lift the GEN-6 deferral now? The 2026-12-18 GEN order (`docs/decisions.tsv:51`,
   delegated by the maintainer), BACKLOG (`:538`, `:463`, the GEN-6 heading) and
   `docs/waiting-for-user.md:160` (2026-12-24) say GEN-6 stays deferred; the November
   date passing does not lift it. Recommended: yes, for S0 to S5, which are tests-only
   or additive and keep every `nus-pbs` run.sh byte-identical, with S6 left behind its
   own gate (question 3); the Phase 2 path has no other unblocked item. If you keep the
   deferral, this ADR stays proposed and nothing starts.
2. **Answered 2026-12-25: yes.** Accept ADR-0007, including the new package `lammpkeeper/sites/` (the ADR-0001
   `sites` layer) and `lammpkeeper/prep/jobscript.py`, with the stages S0 to S7?
   Recommended: yes.
3. The run-time half of D-9 cannot be fixed without new bytes in every `nus-pbs` run.sh
   (section 5, +276 bytes, five places). Approve S6 as a separate gated PR inside GEN-6,
   after S3 has proven byte identity, with its own rebaseline commit? Recommended: yes;
   GEN-6 counts as done after S6, with identity proven at S3.
4. The module check relies on `LOADEDMODULES` (inferred for Modules 3.2 and Lmod, not
   measured on the NUS cluster). Will you run one short job on the NUS cluster that
   executes only the environment section of an S6 script (seconds, one core) before S6
   merges? Recommended: yes. If that cannot happen, S6 can ship with `modules.verify`
   false for `nus-pbs`: the six-line loop is absent and only the exit-status, library
   path, binary and `mpirun` changes apply. The trade-off: Environment Modules 3.x
   returns 0 on a failed load, so the new `|| { ...; exit 1; }` never fires there and
   the job carries on with only the now visible stderr message. D-9 is then recorded
   as partly fixed, with that case open, not closed.
5. A configured LAMMPS binary that is missing or not executable: stop with an error
   (recommended; the fallback can pick a build without PACE or REAXFF) or keep the
   PATH fallback with a visible warning?
6. An explicit `modules` or `lammps_bin`, from a run config's `parameters` or the
   Python API, that differs from the selected profile: render the user value with a
   visible notice through all of 1.x (recommended; matches SemVer and the rule that
   legacy behaviour is removed only at a major version, keeps existing run configs and
   the six stub harnesses working), or make it an error? An error is a breaking change
   of public API and of existing run configs: it would need its own approval, a
   CHANGELOG entry, and 2.0.0 at the earliest.
7. Default when no site is chosen: `nus-pbs` with a one-line notice through 1.x
   (recommended), revisiting at 2.0.0 whether `--site` becomes required?
8. Resource defaults: keep `site_defaults` in the force-field entries as job-size hints
   and give profiles only `resource_fallbacks` (recommended; this amends ADR-0006's note
   "moves to a site profile in GEN-6", because core counts and walltime follow the
   force field's cost more than the site), or move them into per-site, per-force-field
   tables?
9. `slurm-generic` and `local` defaults: scratch `$CurrDir/.lkpr-scratch/$JOBID`
   (recommended; no site filesystem is guessed, `LKPR_SCRATCH` or a profile file
   overrides it) and launcher `mpirun -np "$NPROCS"` (recommended; same stub harness as
   HPC-1), or `srun` and a required scratch root?
10. Record the site name and profile SHA-256 in `lkpr-run.json`? Recommended: no, not
    in GEN-6; the manifest stays as it is.
11. `slurm-generic` is checked by `bash -n`, shellcheck and stubs only, and is labelled
    "not run on a real Slurm cluster" in its description and the docs. Recommended: yes;
    a real Slurm run waits for a cluster you name.
12. Site names: the accepted ADR-0001 (2026-10-24) lists the sites layer as
    `nus_pbs, slurm, local`, while BACKLOG GEN-6 and `.cursor/rules/hpc-job-scripts.mdc`
    use `nus-pbs`, `slurm-generic`, `local`. Use the hyphenated names (pattern
    `[a-z0-9][a-z0-9_-]*`, unlike force-field names `[a-z0-9_]+`)? Recommended: yes;
    accepting ADR-0007 supersedes the ADR-0001 spelling for the profile names (ADR-0001
    itself is not edited; its layer list was illustrative).
