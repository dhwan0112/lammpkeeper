# Open questions of 2026-12-24/25: evidence, options and recommendations

Research item, documents only. No code, test, fixture, golden or generated file is
changed. Base commit `c627bed` (`docs/answers-20261224` as pushed). Line numbers are at
`c627bed` unless a commit is named. Labels: *measured* (a command was run and its output
is quoted), *read* (from code or documentation), *inferred*, *guessed*.

Where things ran:

- kramers (Linux, Python 3.14 venv): only single-module checks and one-file probes, with
  `nice -n 10` and an isolated HOME. The one-minute load was 14 to 19 from other jobs on
  the machine during this work, so every heavier check went to planck.
- planck (Fedora 33, Python 3.12 in `~/lkpr-verify/env`, LAMMPS 29 Aug 2024 Update 4 in
  `~/lammps/bin/lmp`): one core, `nice -n 10`, work folder `~/lkpr-l3/oq-20261225/`. The
  tree was copied with `git archive c627bed`. LAMMPS needs
  `LD_LIBRARY_PATH=/usr/lib64/openmpi/lib OMPI_MCA_btl=self,vader` there: with the login
  environment the binary picks up a different `libmpi.so.40` and stops with
  `symbol lookup error ... ompi_mpi_errors_throw_exceptions` (*measured*).
- Kept on planck for inspection: `junction/` (dump runs of question b), `argon/` (real
  argon log of question a), `ldpath/` (question d3), `run.out` (test results of
  question e), `run.sh`, `mod_runner.py`, `b1.py`. The copied trees were deleted after the
  run; nothing keeps running.

Summary of recommendations:

| # | Question | Recommendation |
|---|---|---|
| a | `parse_log` stage names from echoed comments | Keep as is (no note); the names only label wall time |
| b | Older ACE trajectories with a repeated junction frame | Keep the warning, no reader-side dedup now; correct the "every default ACE run" statement |
| c | Short command for the MCP server | Neither for now; if one is wanted, `lkpr mcp`, not `lkpr-mcp` |
| d | ADR-0007 questions 1 to 12 | All twelve recommendations hold; question 4 and question 9 get refinements |
| e | "Untriaged" AUDIT P2 findings and the `_export_summary` `elif` | All six are already fixed at the base; close the "untriaged" note; one optional new row (B-1 notice) |

---

## (a) `parse_log` stage names from echoed comments (question 1, REV-IO-21 follow-up)

### Evidence

Code (*read*), `lammpkeeper/post/parsers.py`:

- `parse_log` starts with `stage = "init"` (`:1166`). Every log line that is not a
  thermo row and not a `WARNING` line goes through two tests:
  - `:1245-1256`: an echoed `minimize ...` or `Setting up ... minimization` sets
    `kind, stage = 'minimize', 'minimize'`; an echoed `run ...` or `Setting up ... run`
    sets `kind = 'md'` and turns a `minimize` stage into `md`.
  - `:1257-1264`: any line containing `spin` with `equil` or `stage` gives `spin_eq`,
    else `minimiz` gives `minimize`, else `equilibrat` gives `equilibrate`, else `oxidat`
    gives `oxidation`. The line may be a comment, an echoed command or printed text.
- `:1266-1272`: each `Loop time of T` adds `T` to `stage_times[stage]`; `:1242` labels
  each thermo row with the current stage. Both are returned at `:1376-1377`.

Consumers of the names (*read*, `git grep` over `lammpkeeper/`): the "Stages:" line after
`load log` (`post/shell.py:808-812`), `show stages` (`post/shell.py:1296-1310`),
`analysis/thermo.py:1-7` `analyze_stage_performance`, and `post/plotting.py:1197-1206`
`plot_performance` (bar labels), and `export summary`: `_analyze_performance`
(`post/shell.py:2392-2397`, also run by `analyze all` at `:1793-1794`) stores
`analyze_stage_performance(log_data)`, which is `log_data['stage_times']` itself, as the
`performance` cache entry, and `_export_summary` (`:4055-4066`) writes every cache entry,
so `summary.txt` gets a `--- performance ---` block with one `<stage>: <seconds>` line per
stage (for the ACE fixture log `equilibrate: 55.09...`, a name taken from a `#` comment).
`export csv` and `export latex` of `performance` raise `ValueError` ("has no 1-D array
data to export", `_export_columns`, `:3903-3911`), so they write no stage name. `log_data['stages']` (row labels) has no consumer in
the package, only tests. `summarize_thermo` / `lkpr exec` (`application.py:210-260`)
does not read either key. So a stage name labels wall time in the shell, the
performance plot and the summary export, and no number depends on it.

LAMMPS echoes the input to the log by default: "The default is `echo log`"
(<https://docs.lammps.org/echo.html>, *read*). The page does not say whether comment
lines are echoed; the fixture logs show that they are
(`tests/fixtures/ace_examples/regular_MD/log.lammps:94-96`, the block
`## Equilibrate temperature ##`, *read*).

Measured on kramers with the base code (`parse_log` on the fixture logs, and on the same
files with every line starting with `#` removed):

| Log | `stage_times` (s) | Row labels | Without `#` lines |
|---|---|---|---|
| `spce_water/log.lammps` | init 1.736, minimize 305.307 | init 2, minimize 182 | unchanged |
| `ace_examples/regular_MD/log.lammps` | init 0.0, equilibrate 55.092, minimize 60.785 | equilibrate 201 | init 55.092, minimize 60.785; rows init 201 |
| `ace_examples/spin_equilibration_MD/log.lammps` | init 0.0, equilibrate 564.171, minimize 60.246 | equilibrate 201 | init 564.171, minimize 60.246; rows init 201 |

Thermo values are identical with and without the comment lines (*measured*, every
column compared). So the only Fe-O output that depends on comment matching is the name
`equilibrate` on the two ACE fixture logs.

Generated inputs (*measured*: `python -m lammpkeeper.prep --ff ace|reaxff2015 --slab
4x4x8 --o2 4 --write ...`, then `grep`): every stage of the ACE and ReaxFF inputs carries
its keyword both in a `#` comment (`# Stage 2: Equilibration (${EQ_PS} ps)`) and in the
`print` marker that follows it. The file headers say `# Fe Slab + O2 Oxidation — ACE`
(line 2), which sets `oxidation` before the first command, but no `run` or `minimize`
comes before `# Stage 0: Spin Equilibration` (ACE) or `# Stage 1: Energy Minimization`
(ReaxFF), so no wall time is booked under that name (*inferred from the rendered text*;
no Fe-O LAMMPS log of a generated input was run).

Argon (`generic_md`, `docs/examples/argon_box.json`), real LAMMPS on planck (*measured*,
`lmp -in md.in`, rc 0): `stage_times` `{'minimize': 0.004, 'md': 10.376}`, rows `md` 153.
The header comments (`# LJ argon - generic MD (generic_md)`) contain no keyword. The NVT
(3.274 s) and NVE (7.102 s) runs are booked together under `md`: after REV-IO-21 a run
with no keyword marker has no name of its own in the log parser.

What comment matching can do wrong (*measured*, the synthetic argon log of
`tests/test_run_labels.py` with one added line):

| Added line | `stage_times` |
|---|---|
| none | minimize 1.5, md 6.0 |
| `# production NVE after equilibration, no thermostat` before the stage 3 print | minimize 1.5, md 2.5, **equilibrate 3.5** |
| `# velocities from the minimized structure` before `run 5000` | minimize 1.5, md 6.0 (the `run` line resets `minimize` to `md`) |
| `# oxidation is not modelled here` after `run 10000` | minimize 1.5, md 2.5, **oxidation 3.5** |

So a word used in passing in a comment renames the wall time of the following run.

### Options

1. **Keep as is** (no note). Fe-O output unchanged; a generic input whose comments use
   the words gets those names, silently.
2. **Note comment-derived names**: collect `(line number, text)` of every line that set
   a stage name without being a `print` marker or a `minimize`/`run` command, return
   them as `log_data['label_notes']` and print them after `load log`. The two ACE fixture
   logs then print one more line; the generated Fe-O inputs would also print notes,
   because their `#` comments come before their markers, unless notes are suppressed
   when a following `print` gives the same name (more logic).
3. **Ignore `#` lines** for stage names. The ACE fixture logs change from `equilibrate`
   to `init` (measured above); `tests/test_run_labels.py`
   `test_feo_fixture_logs_keep_their_stage_names` pins the current names and would have
   to change (an expected-value change, AGENTS.md section 7, only with the maintainer's
   approval). Generated Fe-O inputs keep their names (their markers carry the keyword).
4. **Name runs by order** (`run1`, `run2`, ...) when no marker names them, as
   `parse_input` does since REV-IO-21. Fixes the argon `md` merge and changes the
   generic `stage_times` keys (`md` becomes `run1`, `run2`). Like option 3 it changes
   pinned expected values (AGENTS.md section 7, only with the maintainer's approval;
   *read*, not run):
   - `tests/test_log_integrity.py:238` pins `stages == ['init', 'init', 'md', 'md']` for
     a log whose later runs follow a minimize and have no marker;
   - `tests/test_log_integrity.py:178` (`stages == ['init', 'init', 'init']`) and `:204`
     (`stage_times == {'init': 3}`) pin `init` for unnamed runs before any named stage;
   - `tests/test_run_labels.py` `test_feo_fixture_logs_keep_their_stage_names` pins
     `init` for the ACE fixture's `run 0`, which has no marker.

   A narrowed form keeps `init` for runs before the first named stage and renames only
   what is `md` today. It leaves `:178`, `:204` and the fixture pins (and so the Fe-O
   names) unchanged, but still changes `:238`.

### Recommendation and what follows

Option 1, as recommended in `docs/waiting-for-user.md`. The names only label wall time
(in the shell, the performance plot and `summary.txt`); no analysis value, exec result
or other number depends on them (read above). A note (option 2) costs one more line in
the Fe-O output for a cosmetic risk.

- Answer 1 (keep): nothing changes; the open point stays recorded in
  `docs/agent/REV-IO-21.md`.
- Answer 2: one new row (proposed `REV-IO-22`, P3), done when a log whose stage name came
  from a comment carries `label_notes` and prints them, the generated Fe-O inputs print
  none (needs the "same name from the following print" rule), and the fixture logs keep
  their names.
- Answer 3: needs the maintainer's approval of the changed expected names in
  `test_run_labels.py`.
- Answer 4: can be combined with 1; needs the maintainer's approval of the changed
  expected values listed under option 4 (`tests/test_log_integrity.py:238` in either
  form; also `:178`, `:204` and the fixture pins of `test_run_labels.py` unless the
  narrowed form is chosen). One row (`REV-IO-22`), done when the argon log books NVT
  and NVE under two names, every Fe-O name stays as measured above, and the approved
  expected values are changed with their justification.

Not checked: logs written with `echo none` or `echo screen` (no echoed commands at all;
then only printed text and LAMMPS's own `Setting up ...` lines name stages), and real
Fe-O logs of generated inputs.

---

## (b) Older ACE trajectories with the repeated junction frame (question 2, REV-PREP-18)

### Correction found: the repeat is not in every default ACE run

`docs/agent/REV-PREP-18.md:14-15`, `docs/agent/GEN-7.md:277` and `CHANGELOG.md:19` say
the default junction is step 680000, a multiple of 500 and 2000, so "every default ACE
run had one repeated frame"; `docs/agent/REV-PREP-18.md:64` repeats it in the test list
("the default junction 680000 is written once"). That count leaves out stage 1:

- The ACE input runs `run ${spin_steps}` (80000 steps by default), then
  `minimize 1e-06 1e-08 5000 50000` (`prep_templates.py:347`), then
  `run ${eq_steps}` (400000), then the dense `run ${ox_dense}` (200000).
- A minimization advances the timestep counter: "During a minimization, the outer
  iteration count is treated as a timestep" (<https://docs.lammps.org/minimize.html>,
  *read*). The fixture log shows it: the minimization starts at step 2100 and ends at
  3587 after "Iterations, force evaluations = 1487 2379"
  (`tests/fixtures/ace_examples/regular_MD/log.lammps:416-576`, *read*).
- So the junction is `680000 + m`, where `m` is the stage 1 CG iteration count (at most
  5000). The old input repeated the frame only when the junction was a multiple of the
  3b interval (2000), that is `m` in {0, 2000, 4000} (*inferred*).

Measured on planck, LJ box (256 atoms), the template's sequence with a minimization in
the middle: `run 40`, `minimize 0 0 M 100000`, `run 20`, dump every 2 for `run 10`,
`undump`, dump every 5 with `append yes` for `run 20` (`junction/j_*.in`):

| M (iterations, from the log) | Junction | Old line (no delay) | New line (`delay $(step+(step%2==0))`) |
|---|---|---|---|
| 7 | 77 | 68 70 72 74 76 80 85 90 95 | identical |
| 10 | 80 | 70 72 74 76 78 80 **80** 85 90 95 100 | 70 72 74 76 78 80 85 90 95 100 |
| 13 | 83 | 74 76 78 80 82 85 90 95 100 | identical |

So older default ACE trajectories carry the repeat only when their stage 1 minimization
took a multiple of 2000 iterations (*inferred*; how often that happened is not known,
*guessed* to be rare). The REV-PREP-18 change is still correct for every case (no frame
repeated or lost in the table, and the 2592-case model of
`tests/test_ace_dump_junction.py`). Only the "every default ACE run" sentences are wrong.

### How many existing outputs are affected

Searched by file name (`traj_oxidation_*`, `ace_oxidation.in`, `reaxff_oxidation.in`)
under the home directories of kramers, planck and dirac: **none found** (*measured*).
NSCC and the NUS cluster were not searched (a login needs the maintainer's password), so
the number of affected production files is unknown. A file can be checked without post:

```bash
grep -A1 '^ITEM: TIMESTEP' traj_oxidation_ace_300K.lammpstrj | grep -v -e ITEM -e -- | uniq -d
```

prints the repeated step, or nothing. With a log at hand, `m` from
`Iterations, force evaluations` answers it too (repeat iff `m % 2000 == 0` with default
intervals).

### What reading such a file does today

Code (*read*): `DumpReader._check_step_order` (`parsers.py:368-382`, called at `:600`
and `:694`) warns once per file with "dump timesteps are not strictly increasing: step
80 follows step 80 (frame 6); time axes built from step numbers will repeat or run
backwards. Remove duplicated or overlapping frames ... before time-dependent analyses"
and keeps every frame. `tests/test_dump_step_order.py` pins this (5 of 5 pass on
planck).

Measured on kramers with `junction/traj_sorted_10.lammpstrj` (the M = 10 case with
`sort id` and `format float %12.6f`, like the ACE dump): 11 frames are read, one
warning; `analyze_msd` (`pbc` all periodic) gives a time axis with `0.05` twice and the
MSD value at the junction twice; without the repeated frame the other values are
identical. Frame-averaged results (RDF, profiles, counts) weight the junction frame
twice: in a default 500 ps ACE run (about 400 dense and 900 stage 3b frames,
*inferred* from the intervals) that is one extra frame in about 1300.

### Is a reader-side dedup safe

The two frames of one step are **not byte-identical** (*measured*): the second is
written at the setup of the next run, after LAMMPS has wrapped atoms back into the
periodic box. With `sort id` 5 of 256 atoms differ, each by exactly one box length in
one coordinate (for example atom 4, x `-0.000314` then `6.718071` in a box of 6.71838).
The LAMMPS dump page says coordinates "may be slightly outside the simulation box"
because periodic boundaries are applied only on reneighboring steps
(<https://docs.lammps.org/dump.html>, *read*).

So:

- a dedup by byte equality would miss every repeat that crosses a reneighboring;
- a dedup by step number alone would also drop frames that only share a step number,
  such as overlapping segments after a restart from an older restart file (REV-PREP-10
  writes alternating restarts), which describe a different trajectory; that is the
  silent data loss AGENTS.md section 2 forbids;
- a safe rule exists: drop a frame only if it directly follows a frame with the same
  step, the same atom count, IDs, types and box, and positions equal modulo the box
  vectors on periodic axes (velocities, when present, exactly equal), and say so in a
  visible message naming the step. This was not implemented or tested here.

### Options

1. **Keep** the warning and both frames (recommended in `docs/waiting-for-user.md`).
2. **Opt-in dedup** in post (a load option), using the safe rule above, with a message.
3. **Automatic dedup** using the safe rule, with a message.
4. A **standalone check** in the docs (the `grep ... | uniq -d` line above) and no code.

### Recommendation and what follows

Option 1 plus option 4, and a correction of the overstated sentences.

- No affected file was found on the machines that can be searched, the repeat needs
  `m % 2000 == 0`, and its effect is one duplicated point (measured above).
- Follows from answer 1: no code. A small docs commit (proposed with the next checkpoint,
  not a new row) corrects `docs/agent/REV-PREP-18.md:14-15`, `docs/agent/GEN-7.md:277`
  and the `CHANGELOG.md` 1.3.0 entry to "when the stage 1 minimization ends on a
  multiple of the 3b interval", citing the planck table above, and
  `docs/agent/REV-PREP-18.md:64` to say that the test checks step 680000 as the case
  `m = 0`, not as "the default junction". The assertions of
  `tests/test_ace_dump_junction.py:180` and `:185` are right for that case; only the
  test's name, `test_default_ace_junction_is_a_multiple_of_both_intervals`, carries the
  same wording (a rename changes nothing the test checks). `CHANGELOG.md` is a
  public file, so this is the maintainer's call; the `docs/decisions.tsv` rows of
  2026-12-24 stay as written (append-only) and the correction gets a new row then.
- Answer 2 or 3: one row (proposed `REV-IO-23`, P3), done when a file with a junction
  repeat that differs only by periodic wrapping loads with one frame per step and a
  message naming the step, a same-step frame that differs physically is kept with the
  existing warning, and the fast path and lazy path give the same frames.

---

## (c) A short command for the MCP server (question 6 of the newer list)

### Evidence

The server (branch `feat/agent-2-mcp-adapter`, commit `5c1f6f2`, *read*):
`lammpkeeper/mcp_server.py:1032-1062` `main(argv)` takes `--help` or `--python PATH`
only, moves descriptor 1 to stderr before serving, and is started as
`python -m lammpkeeper.mcp_server` (`:1065-1066`, usage text `:1013-1018`).
`docs/agent/AGENT-2.md` ("Entry point and installation") chose no console script and no
`lkpr` subcommand. Backend interpreter precedence: `--python`, then `LKPR_PYTHON`, then
the server's own `sys.executable`.

Measured on kramers with a `git archive 5c1f6f2` copy (no bytecode written): `--help`
exits 0; a host-like client sending `initialize`, `notifications/initialized` and
`tools/list` gets two JSON-RPC lines (protocol 2025-06-18, six tools `lkpr_capabilities`,
`lkpr_run`, `lkpr_status`, `lkpr_result`, `lkpr_cancel`, `lkpr_list_jobs`), logs on
stderr only, exit 0. The same exchange with `lammpkeeper.cli` imported first (what an
`lkpr mcp` route would do) also gives two lines, all valid JSON-RPC: importing the
router writes nothing to stdout. Start-up of either form took 0.1 to 0.4 s on the
loaded machine (not a benchmark).

The existing entry point (*read*): `pyproject.toml:34-35` declares one console script,
`lkpr = "lammpkeeper.cli:main"`. `lammpkeeper/cli.py:71-112` routes `exec`, `run`,
`shell`, `prep`, `post` by the first word and imports the target lazily; `:28-68` lists
them for `lkpr -h`. The Rust frontend is a separate binary `lkpr-rs`
(`rust/lkpr-rs/Cargo.toml:14-16`), so neither new name collides. The installed wrapper
`.venv/bin/lkpr` is `#!<venv>/bin/python`, then `from lammpkeeper.cli import main`,
`sys.exit(main())` (*measured*, `cat`). The editable install's metadata in that venv is
still `lammpkeeper-1.2.0.dist-info` with only `lkpr` in `entry_points.txt`, although the
code is 1.3.0 (*measured*): entry points are written at install time, so a new console
script appears only after `pip install -e .` is run again. That difference between the
two short forms holds only for editable (development) installs, where a changed
`cli.py` takes effect at once. A regular wheel or sdist install has `cli.py` as an
installed file, so a new `lkpr mcp` route also arrives only with `pip install -U`, and
that upgrade writes the new console script as well (*inferred*; no regular install was
tried).

The Python entry-point specification says installers create wrappers for
`console_scripts` in the scripts directory but do not have to put that directory on
`PATH` (<https://packaging.python.org/en/latest/specifications/entry-points/>, *read*).

What hosts expect (*read*, 2026-12-25):

| Host | Configuration | Source |
|---|---|---|
| MCP specification | the client launches the server as a subprocess; newline-delimited JSON-RPC on stdin/stdout; stderr for logs | <https://modelcontextprotocol.io/specification/2025-06-18/basic/transports> |
| Claude Code | `claude mcp add [options] <name> -- <command> [args...]`, or `.mcp.json` `mcpServers.<name>` with `command`, `args`, `env` | <https://code.claude.com/docs/en/mcp> |
| Claude Desktop | `claude_desktop_config.json` `mcpServers.<name>` with `command`, `args`, `env`; troubleshooting asks for absolute paths | <https://modelcontextprotocol.io/docs/develop/connect-local-servers> |
| Codex CLI | `config.toml` `[mcp_servers.<name>]` with `command`, `args`, `env`; `codex mcp add <name> -- <command>` | <https://learn.chatgpt.com/docs/extend/mcp?surface=cli> |
| OpenCode | `type: "local"`, `command` as an array (program first, then arguments), `environment` | <https://opencode.ai/docs/mcp-servers/> |

Every host takes a program plus an argument list. None requires a single-word command,
and none activates a conda or venv environment, so the program is in practice an
absolute path into the chosen environment either way:
`/env/bin/python -m lammpkeeper.mcp_server`, `/env/bin/lkpr mcp` or
`/env/bin/lkpr-mcp` (*inferred* from the table). No host was exercised.

### Options and cost

| Option | Code | Users | Risks |
|---|---|---|---|
| Neither (today) | none | `command` = the environment's `python`, `args` = `-m lammpkeeper.mcp_server` | longest line; works in every install that has the module |
| `lkpr mcp` | one route in `cli.py:main` (forward `rest` to `mcp_server.main`), one `add_parser` entry for `lkpr -h`, a test, CHANGELOG "Added" | `command` = `/env/bin/lkpr`, `args` = `["mcp"]`; works at once in existing editable installs; regular installs need the same upgrade as for `lkpr-mcp` | `cli.py` is shared with other branches (small conflict risk); the usage text names `python -m ...` and needs a second form |
| `lkpr-mcp` console script | one `pyproject.toml` line, a test that the entry point resolves, CHANGELOG "Added" | `command` = `/env/bin/lkpr-mcp`; editable installs need `pip install -e .` again (measured: the venv's entry points are from 1.2.0); regular installs need the upgrade either way | a second name on PATH; on Windows a second `.exe` wrapper; the server's job supervision is POSIX-only anyway |

### Recommendation and what follows

Neither now; wait for the first real host check (question 5 of the same list), as
`docs/agent/AGENT-2.md` recommends. The evidence adds a reason: no host needs a short
name, and each needs an absolute path anyway. If a short command is wanted later,
`lkpr mcp`: it reuses the one name users already have and matches `lkpr exec` /
`lkpr run`; in editable installs it also needs no reinstall (regular installs need the
same upgrade for either form).

- Answer "neither": nothing changes; the host matrix records `python -m`.
- Answer `lkpr mcp`: one row (proposed `AGENT-2b`, P3), done when `lkpr mcp --help` and
  `lkpr mcp` behave exactly like `python -m lammpkeeper.mcp_server` (same usage on
  stdout and exit 0, exit 2 on other arguments, a JSON-RPC exchange with nothing else on
  stdout), `lkpr -h` lists it, and the AGENT-2 test client passes through both forms.
  It must wait until `feat/agent-2-mcp-adapter` is merged (the module exists only there).
- Answer `lkpr-mcp`: the same row with the `pyproject.toml` entry instead of the route,
  plus a note in the install docs that existing editable installs need `pip install -e .`
  again (regular installs get it with the upgrade that brings the module).

---

## (d) ADR-0007 open questions (branch `docs/adr-0007-site-profiles`, `093d5f7`)

The ADR cites code only. Below is the external evidence it lacks, and what was measured
here. Code references of the ADR were spot-checked at `c627bed`
(`prep_templates.py:535` `render_run_script`, `:595-608` the module, environment and
binary lines quoted in its table; `docs/adr/0001-general-purpose-architecture.md:54`
`nus_pbs, slurm, local`; `.cursor/rules/hpc-job-scripts.mdc:26` and
`docs/agent/BACKLOG.md:1111` `nus-pbs`, `slurm-generic`, `local`): all as the ADR says.

Scheduler documentation read:

- Slurm `sbatch` (<https://slurm.schedmd.com/sbatch.html>): `#SBATCH` lines are read
  until "the first non-comment, non-whitespace line"; the job runs in the submitting
  directory unless `--chdir` is given; `--mem` default unit is MiB, suffixes `K|M|G|T`;
  `--time` accepts `hours:minutes:seconds` among other forms; default output
  `slurm-%j.out`; `--export` defaults to the whole user environment; `SLURM_SUBMIT_DIR`
  is the directory of `sbatch`, `SLURM_JOB_ID` the job ID, `SLURM_NTASKS` is set from
  `--ntasks` "if specified".
- Slurm MPI guide (<https://slurm.schedmd.com/mpi_guide.html>): its introduction names,
  among the launch modes, one where Slurm creates the allocation and `mpirun` launches
  the tasks through Slurm's infrastructure (`srun`). Its Open MPI section is about
  `srun`: an Open MPI configured `--with-pmi` against Slurm's PMI libraries can be
  launched directly with `srun`, "the preferred mode of operation" because Slurm's
  accounting and affinity then apply. The Open MPI section does not mention `mpirun`
  (*read*, the page text searched for `mpirun`; it appears only in the introduction and
  the Intel MPI, MPICH and MVAPICH2 sections).
- PBS Professional: the PBS Professional quick reference published by NSCC
  (<https://help.nscc.sg/wp-content/uploads/2024/05/PBS_Professional_Quick_Reference_31Jan2023.pdf>)
  lists `PBS_JOBID`, `PBS_NODEFILE` ("list of vnodes assigned to the job"),
  `PBS_O_WORKDIR` ("absolute path to directory where qsub is run"), `TMPDIR` ("pathname
  of job's scratch directory"), `NCPUS` ("number of threads, defaulting to number of
  CPUs (cores), on the vnode") and `OMP_NUM_THREADS`, and `-j oe`. The NVIDIA Base
  Command Manager PBS chapter
  (<https://docs.nvidia.com/base-command-manager/product-manuals/10/user/pbspro>) says a
  job starts in the home directory and "directive lines beyond the first executable
  line are ignored". Neither source says that `PBS_NODEFILE` has one line per
  `mpiprocs`; that stays unverified from documentation (today's line 52 relies on it and
  is unchanged by S0 to S5).

Module systems:

- Environment Modules changes page (<https://modules.readthedocs.io/en/latest/changes.html>,
  *read*), section "Modules 4, New features, Module Sub-Commands": "All module
  sub-commands will return a non-zero exit code in case of error"; the 3.2-compatible
  version does not. The same page describes how 3.2 and 4 order a swapped module in
  `LOADEDMODULES`, so both keep that variable.
- Lmod: the documentation pages read (configuration page, openSUSE `lmod(1)`) do not
  state the exit status of a failed `module load`. Measured instead on planck, Lmod
  8.4.1 (`module --version`): `module load lkpr-no-such-module/1.0` prints "Lmod has
  detected the following error: The following module(s) are unknown" and returns **1**;
  `module load mpi/openmpi-x86_64` returns 0 and sets
  `LOADEDMODULES=mpi/openmpi-x86_64`; `module load mpi/openmpi-x86_64
  lkpr-no-such-module/1.0` returns 1 and loads **nothing** (`LOADEDMODULES` empty); the
  template's current form `module load ... 2>/dev/null || echo "Warning: module load
  failed"` prints the warning and carries on; the S6 form `|| { ...; exit 1; }` takes the
  error branch. dirac and kramers have no `module` command (exit 127).
- Environment Modules 3.2 itself was not run here (not installed on any machine reached;
  installing it was not attempted).

Dynamic loader, measured on planck (`ldpath/`): a program linked against a library that
exists only in the current directory fails to start with `LD_LIBRARY_PATH` unset or set
to `/usr/lib64` (rc 127) and **starts** (rc 0) with `LD_LIBRARY_PATH=/usr/lib64:`, the
value today's line 39 produces when the variable is unset. With the S6 form
`"/usr/lib64${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"` it renders `/usr/lib64` and fails
to start again (rc 127). In run.sh the current directory at `mpirun` is the scratch
directory holding the staged inputs, so the empty entry lets a file there be loaded as a
shared library.

Per question:

1. **Lift the GEN-6 deferral for S0 to S5.** No new evidence; S0 to S5 keep every
   `nus-pbs` byte. The recommendation (yes) holds.
2. **Accept ADR-0007.** Holds. The Slurm header of section 2 matches the documented
   forms (`--mem=@memory_gb@G`, `--time=H:00:00`, `--output=...`, directives first);
   `--ntasks` in the header is what makes `SLURM_NTASKS` defined for the `nprocs` form.
3. **S6 as a separate gate.** Holds, and gains a measured reason for the
   `LD_LIBRARY_PATH` change (the empty entry loads from the current directory, measured
   above).
4. **`LOADEDMODULES` check before S6 merges.** Holds, refined:
   - On Lmod (measured 8.4.1) and Environment Modules 4 and later (documented) a failed
     load already returns nonzero, so the S6 `|| { ...; exit 1; }` alone stops the job;
     the six-line loop matters only for Environment Modules 3.2, where both the exit
     status (documented) and `LOADEDMODULES` (documented to exist) apply.
   - The loop's pattern `*":$m:"*|*":$m/"*` matches a module named in full
     (`gcc/9.2.0`) or by family (`gcc` loading `gcc/9.2.0`). It would reject a symbolic
     name that resolves to a different string, such as `gcc/default` or an alias
     (*inferred*); S6 should either forbid such names in `modules.load` when
     `verify` is true or say so in the profile docs.
   - The NUS cluster check is still needed, and it should first answer which module
     system NUS runs (`module --version`); if it is Lmod or Modules 4+, `verify: false`
     loses nothing there and D-9 can be closed without the loop.
5. **Missing configured LAMMPS binary: stop.** Holds. Measured illustration on planck:
   the `lmp` found on the login `PATH` (`~/lammps/bin/lmp`) does not even start with
   the login library path (the `symbol lookup error` above), so a PATH fallback can pick
   a binary that fails or one built without the needed packages.
6. **Explicit `modules`/`lammps_bin` differing from the profile: render with a
   notice.** No new evidence; holds.
7. **Default `nus-pbs` with a one-line notice.** Holds. PBS starts jobs in the home
   directory (read above), which is why today's `${PBS_O_WORKDIR:-$(pwd)}` matters;
   nothing here argues for changing the default inside 1.x.
8. **`site_defaults` stay in the force-field entries.** No new evidence; holds.
9. **`slurm-generic`/`local` scratch `$CurrDir/.lkpr-scratch/$JOBID` and launcher
   `mpirun -np "$NPROCS"`.** Holds for the built-ins, with two notes:
   - The Slurm guide prefers `srun` for an Open MPI built against Slurm's PMI
     (documented above). That `mpirun` also works inside a Slurm allocation with such an
     Open MPI is *inferred* from the guide's general mpirun-through-srun mode; the guide
     does not say it for Open MPI, and Open MPI's own documentation was not read here.
     `mpirun` keeps one stub harness for all profiles. The profile docs should say that
     a site profile may set `launcher` to `srun`.
   - The `scratch_default` form (must start with `/` or `$CurrDir/`) excludes the
     per-job `TMPDIR` that PBS Professional provides (documented above). That is fine
     for the built-ins, but a user profile cannot use it; allowing a `$TMPDIR/` prefix
     (with HPC-1's run-time absolute-path check) is a possible later extension, not part
     of GEN-6.
10. **Site name and SHA-256 not in `lkpr-run.json`.** No new evidence; holds.
11. **`slurm-generic` labelled "not run on a real Slurm cluster".** Holds; no Slurm
    cluster was reachable here either (kramers, planck and dirac have neither `sbatch`
    nor `qsub` on `PATH`, *measured* with `command -v`).
12. **Hyphenated names.** Holds; the ADR-0001 spelling is in an illustrative layer list
    (`docs/adr/0001-general-purpose-architecture.md:54`).

Not checked: a real PBS or Slurm submission, Environment Modules 3.2 and 4/5 runs, the
`PBS_NODEFILE` line count per `mpiprocs`, the module system of the NUS cluster.

---

## (e) The "untriaged" AUDIT-20261104 P2 findings and the `_export_summary` branch

The "Untriaged, no rows yet" lines (`docs/agent/BACKLOG.md:443` and `:452`) belong to
the 2026-11-04 checkpoints. Later checkpoints in the same file give every one of them a
row: `:480` (2026-12-17, "B-1 and B-2 now have rows") and `:474` (2026-12-18, REV-PREP-9
for D-1, REV-PREP-10 for D-2, REV-UI-7 for C-2), and the rows exist at `:232-233`,
`:249-252`. The `_export_summary` branch was removed by `cbe2f50` (2026-12-17,
"refactor(post): drop the unreachable branch in _export_summary"), an ancestor of
`c627bed`.

Measured on planck (`run.out`): each regression module at `c627bed`, and the same
module copied from `c627bed` into the parent of its fix commit, with NumPy only
(`LKPR_NO_NATIVE=1`) and an isolated HOME:

| Finding | Row and fix commit | At `c627bed` | Before the fix | Status |
|---|---|---|---|---|
| B-1 MSD includes affine box scaling | REV-ANALYSIS-11, `7db0f20` | `test_msd_comoving` 18 / 0 / 0 | 1 passed, 17 failed (`analyze_msd() got an unexpected keyword argument 'frame'`) | fixed as an opt-in |
| B-2 guessed `dt_fs` carries no provenance | REV-ANALYSIS-10, `7edd20e` (and REV-ANALYSIS-12) | `test_dt_provenance` 8 / 0 / 0 | 0 passed, 8 failed (`KeyError: 'time_basis'`) | fixed |
| C-2 exports carry no reproduction metadata | REV-UI-7, `a3afc56`; remainder REV-UI-8, `a45dd89` | `test_export_provenance` 4 / 0 / 0; `test_overwrite_notice` 5 / 0 / 0 | 0 of 4; 0 of 5 | fixed |
| D-1 symlinked staged input fails a successful run | REV-PREP-9, `8d1d2ba` | `test_staged_input_links` 4 / 0 / 0 | 2 passed, 2 failed (the two symlink cases) | fixed (section 8 approval 2026-12-18) |
| D-2 no walltime/SIGTERM handling | REV-PREP-10, `8647106` | `test_job_signals` 5 / 0 / 0 | not reproduced this way: the base test imports `RESTART_INTERVAL_PS`, which the parent lacks (ImportError); the devlog records 0 of 5 before | fixed (section 8 approval 2026-12-18); REV-PREP-19 (hang after TERM) is a later follow-up with its own approval |
| `_export_summary` unreachable `elif isinstance(data, dict)` | `cbe2f50` | `post/shell.py:4055-4073` has one `if isinstance(data, dict)` and no second test of `data` | (`git log -S`) | fixed |

B-1 at the base, the audit's static-lattice box sequence 10 → 10.2 → 10.4 with fractions
chosen here, (0.1, 0.2, 0.3), (0.5, 0.5, 0.5), (0.9, 0.1, 0.7) (`b1.py`, *measured*):
default `frame='lab'` gives MSD `[0.0, 0.0293, 0.1173]` with `msd_convention`
`{'frame': 'lab', ...}`, `frame='comoving'` gives `[0.0, 0.0, 0.0]`. The audit gives no
fractions, and its two reported values differ from these and from each other
(`AUDIT-20261104.md:28` `0, 0.0222, 0.0888`; `:163` `[0, 0.0338, 0.1352]`): the lab-frame
value is the mean squared fraction times `0.2²` and `0.4²` (here 0.733, *inferred* from
the numbers; 0.733 is the mean over the three atoms of the sum of their squared
fractions), so it depends on the fractions. The default keeps
the affine scaling by design (REV-ANALYSIS-11 kept defaults and goldens; the
2026-12-18 decision added no prompt options), and `analysis/msd.py` emits no warning
when the box changes under the default (the only warning in the loop, `:202-206`, is
about new atom IDs).

Other modules run at `c627bed` in the same batch, all without failure or skip:
`test_run_labels` 8, `test_dump_step_order` 5, `test_ace_dump_junction` 6,
`test_parse_log_merge` 2, `test_log_integrity` 12, `test_prep_baseline` 4.

### Proposals

- B-2, C-2, D-1, D-2, the `_export_summary` branch: **close**; no new row. The
  next BACKLOG checkpoint should say they are not untriaged (the old lines are historical
  checkpoint text and stay as written). D-1 and D-2 are only described here.
- B-1: **close** as REV-ANALYSIS-11, or, if wanted, one optional row:

  | ID | Priority | Item | Done when |
  |---|---|---|---|
  | REV-ANALYSIS-16 | P3 | Default lab-frame MSD on a changing orthogonal box gives no notice | `analyze_msd` with `frame='lab'` on a trajectory whose box lengths change prints one visible notice naming `--frame comoving` (shell) / emits one `RuntimeWarning` (API); a constant box prints none; values, `msd_convention` and the slow MSD goldens unchanged; tests fail before and pass after |

  Before picking it, check whether the slow MSD golden fixture has a changing box (the
  audit says the ACE fixture box changes by 2.3 %), because the notice would then appear
  in the golden run; that changes no value but adds output.

---

## Not done here

- No code, test, golden, fixture or generated file changed; no BACKLOG,
  `docs/waiting-for-user.md` or roadmap edit; no `docs/decisions.tsv` row (no reversible
  choice was settled by this item).
- No real HPC submission, no Fe-O LAMMPS run, no MCP host session, no NSCC or NUS login.
