# Changelog

All notable changes to LammpKeeper (`lkpr`) are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Changes since the last tagged state, grouped by migration stage
(see `MIGRATION.md`). The next release is 1.3.0 (`lammpkeeper.VERSION`); it is
not tagged or released yet, so this section keeps its heading. No version has
been released from this section yet;
REL-0 tagged the historical thesis baseline `cdf5c38` as `v1.2.0-thesis`
on 2026-10-26; that tag predates the unreleased fixes below.

### Stub failure tests for the slurm-generic and local job scripts (GEN-6 S5)

- **Fixed (new profiles only):** with `slurm-generic`, `local` or a profile file whose binary is given as `{"command": ...}`, run.sh now also stops before creating scratch when the `lmp` found on PATH is not executable ("Error: LAMMPS executable not found or not executable: ..."). Before, `command -v` accepted such a file when it was the only `lmp` on PATH (measured with bash 5.0 and 5.3), so the job could fail only at launch, after staging. These scripts grow by that one line; `nus-pbs` run.sh files are unchanged (same frozen hashes). Stopping on a missing or non-executable binary without a PATH fallback is provisional until the maintainer answers ADR-0007 question 5.
- **Changed (text only):** the `slurm-generic` description says it was checked with `bash -n`, shellcheck and stubs only and not run on a real Slurm cluster (provisional, question 11); `show hpc` therefore prints a new SHA-256 for it.
- **Tests:** the HPC-1 copy, staging, scratch and cleanup failure cases, plus a missing or non-executable `lmp`, a missing `mpirun` and a failing `module load`, now run against the unedited `slurm-generic` and `local` scripts with stub commands. No real Slurm or local MPI run was made.

### Choosing the HPC site profile (GEN-6 S4)

- **Added:** `lkpr prep --site NAME` selects the site profile that run.sh is rendered with (`nus-pbs`, `slurm-generic`, `local`, or a registered file). `--site-file PATH` (repeatable) registers a profile file and `LKPR_SITE_PATH` adds directories of profile files; both only register, and `--site-file` without `--site` is an error ("name the profile with --site"). A name already loaded cannot be reused (no shadowing).
- **Added:** run-config keys `site` (a profile name) and `site_files` (paths relative to the config file), common to every recipe and still schema version 1. `site_files` without `site` is an error, and `--site` together with a config that names another site is an error; `--site` may repeat the config's own site, also one that only the config's `site_files` register. A config's `site` (or a `--site` given with a config that names none) is applied before its `parameters`, so a config that sets both keeps its own `queue`, `modules` and `lammps_bin`. One exception: a `modules` list in `parameters`, an empty one included, on a profile without a modules section (`slurm-generic`, `local`) stops prep with an error ("profile '...' has no modules section") instead of being rendered; this is provisional until the maintainer answers ADR-0007 question 6.
- **Added:** shell commands `set site NAME` and `set site_file PATH`, for every recipe. `set site` re-initialises `queue`, `modules` and `lammps_bin` from the new profile and prints that it did, naming any value of yours it replaced. `set site_file` only registers; writing run.sh (`write all`, `write runscript`, `matrix`) after it without a `set site` stops with an error. `reset` keeps the site. `show hpc` prints the profile name (marked "default, none chosen" when no site was chosen), description, source (`builtin:nus-pbs.json` or the file path), SHA-256 and the registered files, also for recipes without parameter state (for them only this site part).
- **Changed (messages only, same files):** with no site chosen, run.sh is still rendered with `nus-pbs`, and writing it prints one line, `Note: no site profile chosen, so run.sh uses the default 'nus-pbs' (...)`, saying how to choose another; this line replaces the `generic_md` warning that run.sh targets the NUS PBS site. The Fe-O save message reads `(site nus-pbs, 48 cores, 120 hr)` instead of `(PBS, ...)`, the `generic_md` one `(runscript, site nus-pbs)`, the shell help line reads "Write the site job script (run.sh) only", and the notice for a differing `modules` or `lammps_bin` now names `--site-file` and `--site`. The `nus-pbs` default and this note, and keeping a differing `modules` or `lammps_bin` a notice rather than an error, are provisional until the maintainer answers ADR-0007 questions 7 and 6. The `fe_oxidation` error for an unknown config key now lists `site` and `site_files` among the accepted common keys. Every frozen run.sh (the six Fe-O files, the argon example and the queue, resource, job-name, modules and binary overrides) keeps its bytes (tests).
- **Changed (library):** `lammpkeeper.sites.build_registry`, `get`, `names` and `describe` read `LKPR_SITE_PATH` when `directories` is not given (as the force-field registry does with `LKPR_FF_PATH`) and take an optional `environ`; `PreState()` itself never reads it. The `generic_md` recipe's `render_run_script`, `render_all` and `write` take an optional `site` profile (default `nus-pbs`). A profile without a queue, modules or binary path (`slurm-generic`, `local`) renders without them instead of printing `None`; a `None` set on a `nus-pbs` state renders as before.

### run.sh rendered from the `nus-pbs` site profile (GEN-6 S3)

- **Changed (internal, same bytes):** `render_run_script` (legacy writers, the `fe_oxidation` recipe and the shell) and the `generic_md` recipe now render run.sh with `lammpkeeper.prep.jobscript.render_job_script` and the `nus-pbs` site profile, the only profile until profile selection exists. `PreState.queue`, `modules` and `lammps_bin` start from the profile (same values as before) and stay writable; a value you set wins over the profile. Resources still come from your value, then the force field's `site_defaults`, then the profile's fallbacks (24 cores, 48 GB, 72 h, as before). Every frozen run.sh (the six Fe-O files, the argon example and the queue, resource, job-name, modules and binary overrides) keeps its bytes, with and without ASE (tests). Signatures, CLI flags, config keys and shell commands are unchanged.
- **Added (visible notice):** writing run.sh (`write all`, `write runscript`, `--write`, `--config`, `matrix`) prints one `Notice: run.sh uses your modules ... and your LAMMPS binary ...` line when `modules` or `lammps_bin` differs from the site profile, saying that the profile's compiler-path environment entries are kept. The script is written with your values as before; nothing became an error. A differing queue gets no notice. `render_run_script` itself prints nothing.

### Site profile package and job-script renderer, draft (GEN-6 S1, S2)

- **Added (additive, draft pending ADR-0007):** `lammpkeeper.sites`, HPC site profiles as JSON data (ADR-0007, status proposed). Built-in profiles `nus-pbs`, `slurm-generic` and `local` ship as package data (`builtin/*.json`, read with `importlib.resources`). `get(name)`, `names()`, `describe(name)` (SHA-256 over canonical JSON), `load_file(path)` and `build_registry(site_files, directories)` are library functions; every profile value is a closed form, a closed choice or a restricted character set, a user profile may not reuse a loaded name (no shadowing), and every malformed profile raises `SiteError` (a `ValueError`) naming the file and field. `nus-pbs` holds today's site values (queue `colo-chmlu`, modules `gcc/9.2.0 openmpi/4.1.2`, `${HOME}/local/lammps/bin/lmp`, `/hpctmp/$USER/$JOBID`, fallbacks 24 cores, 48 GB, 72 h).
- **Added (additive, draft):** `lammpkeeper.prep.jobscript` with `Job` (a frozen job description: input name, required files, `-var` options, job name, resources, and optional user `queue`, `modules` and `lammps_bin` rendered as given) and `render_job_script(job, site)`, which holds a copy of the run logic of `render_run_script` with the site lines filled from the profile. With `nus-pbs` it gives the same bytes as `render_run_script` for the six frozen Fe-O run.sh files, the argon `generic_md` example and the queue, resource, job-name, modules and binary overrides (tests); the ACE case A renders through `slurm-generic` and `local` pass `bash -n` and `shellcheck --severity=warning` (measured for that job only: by hand, and by the test functions on one machine with shellcheck 0.11.0; the shellcheck test skips where shellcheck is not installed); neither profile was run on a real cluster or with stubs.
- Nothing in prep, post or the CLI reads the profiles or calls the renderer yet: generated files are unchanged, and no CLI flag, config key or shell command was added. The package may change or be dropped depending on the maintainer's answers to ADR-0007.

### ACE oxidation trajectory no longer repeats the junction frame (REV-PREP-18)

- **Changed generated input (ACE only):** the stage 3b dump line is now `dump_modify traj_ox2 ... delay $(step+(step%<dense interval>==0)) append yes` (default `delay $(step+(step%500==0))`). The dense dump of stage 3a already writes the junction timestep when it is a multiple of the dense interval, and the new dump wrote it again at its setup; with the default ACE settings the junction (step 680000) is a multiple of both intervals (500 and 2000), so every default ACE run had one repeated frame in `traj_oxidation_*.lammpstrj` (measured with LAMMPS 29 Aug 2024 on an LJ box with the same dump sequence). The new line skips the junction step exactly when the dense dump wrote it and writes it otherwise, so no frame is repeated or lost for any interval pair. ACE trajectories made before this change keep the repeated frame (post warns that timesteps are not strictly increasing and keeps both). ReaxFF inputs are unchanged: they have no second oxidation dump. Details: `docs/agent/REV-PREP-18.md`.

### Run labels of generic inputs (REV-IO-21)

- `parse_input` and `parse_log` no longer name the runs of any input `equilibrate` and `oxidation` because a print says `Stage 2` or `Stage 3`; the name now needs the words minimize, equilibrate, oxidation or spin equilibration in the marker. Runs after a print without such a word are labelled `run1`, `run2`, ... by run order, `config['label_notes']` records that the labels were guessed, a `RuntimeWarning` repeats it and the post shell prints it. In `parse_log` the stage of such lines stays as it was (thermo rows `md`). Labels of the Fe-O fixtures and of the generated ACE and ReaxFF inputs are unchanged.

### Deprecated: lammps_pre and lammps_post (GEN-9)

- **Deprecated:** the packages `lammps_pre` and `lammps_post`. Importing either emits one `DeprecationWarning` naming `lammpkeeper.prep` or `lammpkeeper.post` and saying that the legacy package is removed in 2.0.0; both stay through the 1.x releases and are removed in 2.0.0. `python -m lammps_pre` and `python -m lammps_post` also print one line to stderr, for example `lammps_pre is deprecated and will be removed in 2.0.0; use python -m lammpkeeper.prep`, because Python's default filter hides the `DeprecationWarning` there; stdout and exit codes are unchanged. `python -m lammpkeeper.prep`, `python -m lammpkeeper.post`, `lammps-pre.py`, `lammps-post.py` and the `lkpr` commands print no notice. Every old module path keeps importing and is the same module object as the new one (`sys.modules` shims, as in GEN-4 and GEN-7 S5), package constants forward reads and writes, and no CLI flag or public function changed.
- **Moved:** the post modules (`analysis`, `cli`, `display`, `parsers`, `plotting`, `references`, `shell`, `state`, `__main__` and the package constants) to `lammpkeeper/post/`; the prep `cli`, `shell`, `display` and `__main__` to `lammpkeeper/prep/`; the Fe-O constants `A_FE_BCC`, `O2_BOND_LENGTH`, `MASS_FE`, `MASS_O` to `lammpkeeper/domains/fe_oxidation/constants.py`. `python -m lammpkeeper.prep` and `python -m lammpkeeper.post` are new aliases of the legacy entry points, which keep working together with `lammps-pre.py`, `lammps-post.py` and `lkpr`.
- **Build note:** `native/build.sh` installs `_dumpparse.abi3.so` into `lammpkeeper/post/`; a copy built into `lammps_post/` is no longer loaded (the parser falls back to the NumPy path), so rebuild after updating.
- **Internal:** moved files lost their comments and docstrings under the no-comments rule; the text is kept in `docs/agent/GEN-9-moved-comments.md`. `lammpkeeper.VERSION` is 1.3.0 (maintainer decision 2026-12-24); the Rust crates `lkpr-rs` and `lkpr_native` keep their own 0.1.0.

### New recipe `generic_md` (GEN-7 S8)

- **Added (additive):** `lammps-pre --recipe generic_md --config FILE` builds any structure source (ASE builder, CIF file or LAMMPS data file), optionally places molecules, binds the species to a registry force field and writes `lammps.data`, `md.in`, `run.sh` and `structure.xyz` for a protocol of minimise, optional `velocity create` and NVT or NVE stages with lengths in steps. It has no walls, regions or Fe-O names, takes any LAMMPS-valid `boundary`, and supports the `atomic` and `charge` atom styles and orthogonal boxes. Config keys: `structure`, `placement`, `protocol`, `boundary` (see `docs/recipes/generic_md.md`). Examples: `docs/examples/forcefields/lj_argon.json` and `docs/examples/argon_box.json` (LJ argon, 864 atoms).
- **Limits:** its `run.sh` is the existing job script and so targets the NUS PBS site only until site profiles (GEN-6) exist; writing it prints a warning. The Fe-O quick flags `--temp`, `--slab`, `--surface`, `--boundary`, `--seed`, `--o2` and `--matrix` are rejected for it (they belong to `fe_oxidation`). Not yet checked with a real LAMMPS run (maintainer's check pending).
- **Internal:** recipes gain `uses_state`; `render_run_script` accepts optional `names`, `required`, `lammps_vars` and `job_name` (defaults give the old bytes).

### Optional run manifest `lkpr-run.json` (GEN-7 S7)

- **Added (additive, off by default):** `lammps-pre --manifest` (shell: `set manifest on|off`) writes `lkpr-run.json` next to the files of `--write` / `write all`. It carries `schema_version`, `species_groups` (the force field's `groups`), `domain`, `system` (recipe, builder, seed, placement list, recipe parameters) and `provenance` (lkpr version, commit and tree state when available, force-field name, family and entry SHA-256, seeds, SHA-256 of every generated file). No unit, boundary, pair or timestep value is copied into it. Post loads it with `load manifest`; a changed generated file is reported as a hash mismatch. Without the flag the output file set is unchanged, and `--manifest` cannot be combined with `--matrix`.

### Force-field registry package (GEN-7 S1)

- **Added:** `lammpkeeper.forcefields`, a registry of force fields as JSON data (ADR-0006 (a)). Built-in entries `ace_feo` (alias `ace`), `reaxff2010` and `reaxff2015` ship as package data (`builtin/*.json`, read with `importlib.resources`). `get(name)`, `names()`, `describe(name)` (SHA-256 over canonical JSON), `load_file(path)`, `build_registry(ff_files, ...)` and the `LKPR_FF_PATH` directory list are library functions; a user entry may not reuse a built-in or other user name or alias (no shadowing, no implicit scan of the current or home directory), and every malformed entry raises `ForceFieldError` naming the file and field.
- Prep reads the built-in entries: `lammps_pre.state.FF_PRESETS` is derived from them, `PreState.set_ff` also stores the entry (`PreState.ff_entry`, new `set_ff_entry`), and the Fe-O input templates and data writer take units, atom_style, pair lines, element order, type numbers, charges, masses and potential file names from it (GEN-7 S2, S3). Generated files are byte-identical for `ace`, `reaxff2010` and `reaxff2015` (frozen SHA-256 test); `--ff` still offers the same three names and no CLI flag changed.

### New package lammpkeeper.prep: structure sources and molecule placement (GEN-7 S4)

- **Added (additive):** `lammpkeeper.prep` with `Structure`, `AseSource` (fixed `ase.build` allowlist), `CifSource` (local files only, repeat supercell), `DataFileSource` (explicit `pbc` and labels), and `place_molecules` with `PlacementRequest`, `Placement` and `PlacementError`. Boxes must be orthogonal; triclinic sources raise `StructureError`.
- **Internal:** `lammps_pre.builders.place_o2` now calls `place_molecules` with a diatomic template. Coordinates are bit-identical to the previous implementation (tested for 6 seeds and 3 vacuum values); a failed placement now raises `PlacementError`, a `ValueError` subclass with the same leading text. No generated file changes.

### Registry-driven prep CLI (GEN-7 S5, S6)

- **Added (additive, no flag renamed or removed):** `lammps-pre` / `lkpr prep` accept `--ff-file PATH` (repeatable) and the `LKPR_FF_PATH` directory list to register force-field JSON entries, `--recipe NAME` (default and only recipe so far: `fe_oxidation`) and `--config FILE` (JSON run configuration: `schema_version`, `recipe`, `forcefield`, `ff_files`, `parameters`). `--ff` now takes any registry name instead of the fixed list `ace`, `reaxff2010`, `reaxff2015`; those names and the alias `ace_feo` work as before. `--config` cannot be combined with `--ff`, `--temp`, `--o2`, `--slab`, `--surface`, `--boundary`, `--seed` or `--matrix`.
- **Shell:** `set recipe NAME`, `config PATH`, `show recipe`, `load ff PATH`; `reset ff` also works for user entries. A force field whose family the recipe does not support (`fe_oxidation` takes `ace` and `reaxff`) is refused with `UnsupportedForceField`.
- **Internal:** the Fe-O prep code now lives in `lammpkeeper.domains.fe_oxidation` (`prep_builders`, `prep_state`, `prep_writers`, `prep_templates`, `prep_recipe`); `lammps_pre.builders`, `state`, `writers` and `templates` are aliases of those modules, so imports and monkeypatching keep working. Generated files are byte-identical (frozen SHA-256 test, also through the CLI).

### ACE protocol seeds follow SEED (REV-PREP-17)

- **Changed generated input:** the ACE spin initialisation, mobile-spin reset, MC atom/swap and Stage 0 velocity seeds (fixed 12345, 48271, 482793, 98765 until now) are derived from the `SEED` variable, so `set velocity_seed` and `-var SEED` change every random stream of an ACE run. ACE runs made before this change cannot be repeated with a current input; use the `v1.2.0-thesis` tag for the thesis inputs. ReaxFF inputs are unchanged.

### Job child no longer imports from the run directory (REV-PREP-15)

- The `lkpr` job child (EXEC-2) used to put its working directory first on `sys.path`, so a `json.py` or `numpy/` in the run directory replaced the library module. When the child runs the parent's own interpreter (`sys.executable`), the job now sets `PYTHONSAFEPATH=1` and puts the parent's package root first on the child's `PYTHONPATH` (existing entries follow), so the child still imports the `lammpkeeper` of the parent, also from an uninstalled checkout. On Python 3.9 and 3.10, which ignore `PYTHONSAFEPATH`, `python -m lammpkeeper` drops the working-directory entry when that variable is set. A different interpreter (explicit `python=` or `LKPR_PYTHON`) keeps its environment unchanged. No result changes.

### Verifier records the native parser and fails on a missing fixture (REV-VERIFY-7)

- The verify skill's doctor (`verify_refs.py --doctor`, and `doctor.txt` in the evidence directory) prints a `native parser:` line: loaded (with the extension path), not built, or disabled by `LKPR_NO_NATIVE`, and which path atom blocks use. The script still does not force the NumPy path. `verify.sh` now records `FAIL post` and exits 1 when the ACE fixture is missing; it used to record `SKIP post` and exit 0. No analysis result changes.

### Empty selections are flagged in charge, OR, OAR and penetration results (REV-ANALYSIS-15)

- `analyze_charge_evolution`, `compute_or`, `compute_oar` and `analyze_penetration` return an extra boolean array `empty` (True for frames whose Fe or O selection was empty). Existing keys and values are unchanged: charge, OR and OAR still give 0.0 and `o_min_z` still gives NaN for such frames. `export csv`, `export latex` and `export summary` do not include the new key, so exported files are identical.

### wrap_positions leaves non-periodic coordinates untouched (REV-GEOM-2)

- `core.geometry.wrap_positions` copies the components of non-periodic axes verbatim in orthogonal cells (they were re-derived through fractional coordinates and could change at the 1e-15 relative level). Periodic axes and tilted cells wrap as before. The function has no production caller, so no analysis output changes.

### Prep input validation and warnings (REV-PREP-11 to REV-PREP-14, REV-PREP-16)

- `set velocity_seed` rejects seeds LAMMPS refuses (outside 1 to 2147483647) and is listed in the `set` usage and completion; `lammps_pre --batch` with `--build`, `--write`, `--preview` or `--matrix` is a usage error; `load` warns when data-file masses differ from the preset by more than 0.05 amu; writing one ReaxFF version into a directory holding the other warns; the `set vacuum` help describes the gas band depth. No generated file changes.

### Test runner counts BaseException failures (REV-TEST-7)

- `tests/run.py` no longer ends with status 0 when a test lets `SystemExit(0)` escape; it counts the test as failed and continues, and `KeyboardInterrupt` stops the run with status 130.

### Importing lammpkeeper.__main__ does not run the CLI (REV-EXEC-4)

- `python -m lammpkeeper` is unchanged; importing the module (doctest or import-walk tools) no longer exits.

### lkpr exec input errors (REV-EXEC-5, REV-EXEC-6)

- A symlink loop in the log path is an `io_error` on Python before 3.13, device, socket and directory log inputs are refused before any read, and a Ctrl-C during parsing stays an interrupt even when the log also changed.

### Native parser install is atomic (REV-OPS-2)

- `native/build.sh` writes the shared object to a temporary name and renames it over `_dumpparse.abi3.so` instead of overwriting a possibly mapped file.

### Verify tooling evidence (REV-VERIFY-4, REV-VERIFY-5, REV-VERIFY-6)

- `verify_refs.py` gives every run its own evidence directory and names the exception in `summary.txt`; the verify skill's launch block keeps the evidence directory outside the throwaway HOME.

### Shell failure status, plot validation and help (REV-UI-9 to REV-UI-15)

- `load` with an undetectable type, `plot redo|edit|save_defaults` without a recipe, `plot penetration_profile` without O atoms and `cd` to a missing directory now count as command failures, so batch and one-shot runs exit 1; `--batch ""` is a usage error; `plot` validates its type and sources before creating the output directory; a zero surface z is shown; `help` lists the newer commands; a manual `set dt` that differs from the log timestep warns in thermo plots; dump-only `load` options on other sources and extra values after `set z_focus off` are rejected.

### Charge z profile, CIF element labels and SpeciesMap hashing (REV-ANALYSIS-13, REV-REF-6, REV-ANALYSIS-14)

- `analyze_charge_z` warns with the number of selected atoms outside `[zlo, zhi)`, accepts cell-only frames and raises a ValueError naming the missing bounds; `parse_cif` takes the element from the leading symbol of a site label (`Fe1A` is Fe) and rejects labels without one; `SpeciesMap` is hashable and picklable. Values for atoms inside the box and all built-in crystals are unchanged.

### Dump, data-file, log and input reader fixes (REV-IO-15, REV-IO-16, REV-IO-18, REV-IO-19, REV-IO-20)

- `LazyFrames` now accepts dumps with blank lines between or after frames, as the streaming reader always did; data-file header errors and the changing-timestep log error name file and line; the metal/real to fs factor lives in one function (`lammpkeeper.io.metadata.fs_per_time_unit`); `parse_input` no longer labels `Fe Os` as an Fe-O run.

### License: MIT OR Apache-2.0

- LammpKeeper is now licensed under `MIT OR Apache-2.0`: `LICENSE-MIT` and `LICENSE-APACHE` are added, and `pyproject.toml` (`license`, `license-files`; build requirement `setuptools>=77` for the SPDX expression), `rust/lkpr-rs/Cargo.toml` and `native/Cargo.toml` declare it. Before, the repository had no license. Closes ADR-0001 question 4.

### Dump load warns only about fields it really guessed (REV-IO-14)

- Loading a dump no longer reports forcefield, units and timestep as heuristic guesses when explicit input metadata already resolves them (for example `units real`, `timestep 2.0`, `pair_style lj/cut`). The warning now lists only the fields the session takes from the dump heuristic; with no input loaded it is unchanged. Resolved values and analysis results are unchanged.

### Second reference system, SPC/E water (GEN-8)

- `tests/fixtures/spce_water/` holds a 216-molecule SPC/E water box with the LAMMPS script that produced it, and `tests/test_spce_water_reference.py` checks it against literature scale values (O-O RDF peak near 2.75 A, diffusive O MSD, rigid geometry) and, through the generic `analyze_molecules` and `analyze_pairs`, 216 molecules of 1 O + 2 H on every frame matching the dump `mol` column. `/verify-lkpr full` now also loads and analyses the water system (RDF O-O, MSD O, plots, exports, molecule count), reports the Fe-O domain analyses as skipped for it, and writes `systems.txt` with a status per system. Quick mode and the Fe-O checks are unchanged.

### Generic pair and molecule tracking (GEN-5)

- New `lammpkeeper.analysis.molecules` finds A-B pairs (global shortest-first greedy pairing, ties by atom ID, each atom in at most one pair) and molecules (connected components of a per-species-pair cutoff graph) in periodic orthogonal frames, for any species sets of type IDs. `detect_o2_dissociation` is now a preset over it and returns the same values as before; no shell command or flag changed. Its error messages for a bad cutoff or time step now name the generic wording.

### Generic analyses and the Fe-O domain pack (GEN-4)

- Generic RDF, MSD, density profile, structure and stage-time helpers now live in `lammpkeeper.analysis`; OAR, OR, penetration, charge, spin, O2 pair detection, the Fe-O thresholds, the reference structures and the Fe-O plot labels live in `lammpkeeper.domains.fe_oxidation`. `lammps_post.analysis`, `lammps_post.references` and the `lammps_post` constants keep every old name. No result changes. The generic `compute_rdf` labels a pair from its type IDs when no labels are given; the `lammps_post` function keeps `Fe-O`.

### Batch plots save and use recipes (REV-UI-5)

- Noninteractive and batch runs of the charge, charge_z, oar, penetration, penetration_trend, dissociation and spin plots now save a recipe with the options they used, so `plot redo <name>` works after them, and they draw with a saved recipe's normalization, line width and z focus like the interactive path. Before, oar, penetration, penetration_trend, dissociation and spin used the session defaults in batch mode even when a recipe existed.

### CIF symmetry loops in any case; sites deduplicated by distance (REV-REF-5)

- `parse_cif` reads symmetry-operation loops whatever the case of `loop_` and the tag names. Symmetry-generated sites of one element now count as the same site when they are less than 0.01 Å apart (minimum image), so duplicates across the cell boundary no longer survive; two sites between 0.01 and 0.5 Å apart raise an error naming both instead of being kept or merged by rounding. Built-in reference crystals are unchanged.

### Builds without ASE match ASE, and data files record how they were built (REV-PREP-3)

- Without ASE, the Fe(100) slab is now laid out exactly like ASE's `bcc100` (same lateral origin, atom order and cell), so one seed gives one structure whichever path built it; structures built with ASE are unchanged. Generated data files carry a new comment line naming the builder (ASE version or the manual path), the structure seed and the O2 bond, separation and vacuum.

### Gas O below the lower O wall is rejected (REV-PREP-6)

- Building a structure now fails visibly when an O atom of the placed O2 lies at or below the lower O wall, which can happen with a non-default O2 bond longer than 2 Å; before, such an O sat under the reflecting wall and outside every thermostat group. Default and other valid builds keep their coordinates.

### Incompatible boundaries are rejected (REV-PREP-2)

- `set boundary` (and `--boundary`) now requires three LAMMPS boundary fields with periodic x and y and a non-periodic z, because the slab placement assumes periodic x/y and the reflecting z walls need a non-periodic z. Anything else, such as `p p p` or two fields, fails the command and keeps the previous value; rendering an input with such a state raises. The default `p p f` is unchanged.

### Scratch and failure archives are claimed exclusively (REV-PREP-8)

- Generated job scripts claim their scratch directory and `failed_<JOBID>` archive with a `.lkpr-claim` marker created under bash noclobber after `mkdir`, so a `mkdir` that is not exclusive (uutils coreutils, measured) cannot give one directory to two jobs. A lost scratch claim stops the job before staging; a lost archive claim keeps scratch. The archive keeps its marker; the scratch marker is not copied back.

### The job log no longer writes through a run.log symlink (REV-PREP-5)

- If `run.log` in the submit directory is a symlink or not a regular file, generated job scripts no longer append the job log to it (which wrote into the link's target); they log to `run_<JOBID>.log` and say so, and stop before staging if that file already exists. A regular `run.log` is appended to as before.

### Exports record how they were made (REV-UI-7)

- CSV and LaTeX exports now end their comment header with the LammpKeeper version, the cache key that was exported, the loaded input, data, dump, log and manifest paths, the species map and its origin, the surface plane with auto/manual, and the charge threshold. Every CSV and LaTeX export therefore starts with `# ` or `% ` lines; readers that do not skip comment lines need to. `export summary` marks the timestep as explicit, guessed or manual and lists the same information under `Provenance:`.

### Replaced files are announced (REV-UI-8)

- Plot saves and `export csv`, `export latex` and `export summary` still replace an existing file of the same name, but now print `Overwrote existing file: <path>` after the write succeeded (for each of the png, pdf and svg files of a plot). Output names, flags and exit codes are unchanged.

### Walltime and qdel no longer strand a run in scratch (REV-PREP-10)

- Generated job scripts catch SIGTERM and SIGINT (walltime, `qdel`, Ctrl-C), stop LAMMPS with SIGTERM, wait for it and then copy the results back like any failed run, to `failed_<JOBID>` in the submit directory, exiting with LAMMPS's status. `run.log` keeps the lines written after the signal. Before, the script died at once and everything stayed in scratch with no message.
- Generated LAMMPS inputs (ACE, ReaxFF 2010 and 2015) now write alternating restart files `restart_<label>.a` and `.b` every 10 ps of simulated time, so a killed run can be resumed. The final `write_restart` is unchanged.

### A symlinked input no longer fails a successful job (REV-PREP-9)

- Generated job scripts no longer copy back staged inputs that the run left unchanged. A run directory whose potential, data, regions or input file is a symlink (for example one shared potential linked into every run of a matrix) used to end with "failed to copy results", exit 1 and the results left in scratch although LAMMPS succeeded; such runs now copy their results and exit 0, and the link is left as it is. A staged input that the run modified is still copied back, so a symlink at that name still stops the copy visibly. The failure archive is unchanged.

### Log timestep supplies the session dt_fs (REV-ANALYSIS-12)

- After `load log`, a log that echoes supported units and one numeric timestep now sets the session `dt_fs` as explicit evidence when no input script gives one. Time axes of dump analyses (spin, charge, MSD and the other time-dependent results) therefore use the log's timestep instead of the dump heuristic (for example 1 fs instead of the guessed 0.25 fs for the ACE examples); `time_basis` reports source `explicit` with the log path, units and timestep. If a loaded input (or input plus dump units) declares a different timestep or different units, the load that creates the conflict is rejected with a message naming both sources and the previous session is kept; equal values are accepted in any load order. Logs with variable, unresolved or missing timestep or units add nothing, and the shell says why. `set dt` still wins and is labelled manual; unloading the log restores the input value or the legacy guess. Results cached under the old dt are cleared on load and unload.

### Detect same-tick in-place dump rewrites (REV-TEST-6)

- `DumpReader` no longer accepts an index or snapshot of the old content after a same-size in-place rewrite that keeps size, mtime and ctime unchanged (coarse kernel timestamps). A source signature taken within 2 s of the file modification time now also holds a blake2b content digest that every freshness check re-verifies; older files are not hashed. No parsed value changes; a racy source is read in full by each check until the first check made more than 2 s after its mtime, which verifies it once and then falls back to stat-only checks.

### Warn when types of one species have different data-file masses (REV-IO-13)

- Loading a data file, input, dump or manifest now warns once (RuntimeWarning and a shell line) when the resolved species map groups several atom types under one label and their data-file Masses differ by more than 0.5 amu. The warning names the label, types and masses; for the ACE spin encoding it says Fe_down in the Mn slot should carry the Fe mass. No mass, species or analysis value changes; positional analyses are unaffected.

### Optional comoving MSD frame and COM removal (REV-ANALYSIS-11)

- `analyze_msd` accepts `frame='lab'|'comoving'`, `remove_com` and `masses`.
  `comoving` removes affine scaling of an orthogonal variable box by taking
  displacements in fractional coordinates; `remove_com` subtracts the
  mass-weighted drift of all atoms using per-type masses and refuses to guess
  missing ones. The shell exposes `analyze msd --frame comoving --remove-com`
  (masses come from a loaded data file). Results carry `msd_convention`,
  written as a header line by `export csv`, `latex` and `summary` and shown in
  the plot title when not the default. Defaults stay the lab frame without COM
  removal, so existing values and goldens are unchanged; the result dict gains
  the `msd_convention` key.

### Time-axis provenance for guessed dt_fs (REV-ANALYSIS-10)

- Cached time-dependent results (charge, OAR, OR, penetration, penetration
  trend and profile, O2 dissociation, spin, MSD) now carry `time_basis`
  (`dt_fs`, `source` explicit/guessed/manual, `note`). `export csv`, `latex`
  and `summary` record it, as for the RDF frame window. When dt_fs is a
  dump-heuristic guess the shell prints a warning and plots mark the time axis
  as guessed. Values and the analysis function signatures are unchanged;
  CSV and LaTeX exports of these results gain a leading comment line.

### Packaging (REV-PKG-1)

- The `post` and `all` extras now install `jinja2`, which pandas needs for
  `export latex`. Without it the export failed with an ImportError.

### Bounded and per-instance shell history (REV-OPS-1)

- Shell history: history files are now loaded bounded to the newest 2000
  entries (before, the whole file was loaded; only writes were bounded).
  Each standalone shell instance saves only its own history, its exit hook is
  registered once, and an unexpected error in one exit save prints a one-line
  warning instead of stopping the other saves. Limits: readline still reads the
  file once; a write `OSError` at exit stays silent, as before; multi-line
  entries cannot round-trip through GNU readline history files.

### Review of the 2026-11-04 fixes (AUDIT-20261104-REVIEW)

- Dump step-order and heuristic-metadata warnings are shown on every shell
  command that triggers them, not only the first time in a Python session
  (reloading the same dump warns again). Caller warning filters still apply.
- The z-focus prompt of the other spatial interactive plots (`charge_z`,
  `oar`, `penetration`, `penetration_trend`, `dissociation`) accepts the
  same signed range forms as REV-UI-6; a malformed answer keeps the current
  focus and says so.
- A blank line between `ITEM: UNITS`/`ITEM: TIME` and its value raises on the
  indexed and lazy paths as it already did on the streaming path.
- `help` lists the z-range forms and every `set figsize` preset; docstrings
  describe the UNITS/TIME errors and the step-order warning.
- Two intermittent `lkpr-rs` unit-test failures fixed (pipe fds inherited by
  parallel tests; "Text file busy" on the fake backend).

### z-range prompts parse signed ranges and reject typos (REV-UI-6)

- The `plot pressure` slab prompt and the `plot density|structure|snapshot`
  z-focus prompts accept `lo:hi`, `lo,hi`, `lo hi` and `lo-hi` with negative
  bounds (`-5-80` is -5 to 80 Å). Before, a negative lower bound, `0:80` or
  `0 80` was dropped without a message: pressure fell back to the
  uncorrected box pressure and saved `slab_z_range None`.
- A malformed, reversed or nonfinite range now fails the plot command with a
  message naming the accepted forms; nothing is plotted and the saved recipe
  is kept. Defaults are shown as `lo:hi` without rounding, so a saved
  negative or narrow range is offered in a form that parses back; the
  pressure prompt offers `none` when the detected surface is at or below
  z = 0. AUDIT-20261104 C-1.

### Non-increasing dump timesteps warn (REV-IO-12)

- Loading a dump whose timesteps repeat or go backwards (restart overlap, concatenated runs) issues one `RuntimeWarning` per pass naming the first offending step, on the streaming and indexed paths and in `load dump`. Frames keep file order. Before, such dumps loaded silently and time axes repeated or ran backwards. Tests: `tests/test_dump_step_order.py`.

### Dumps with `ITEM: UNITS` / `ITEM: TIME` load (REV-IO-11)

- `DumpReader` accepts the optional header items LAMMPS writes with `dump_modify units yes` / `time yes` instead of failing with `invalid dump header`, on the streaming, indexed and lazy paths alike. `reader.units` holds the unit style; frames that carry `ITEM: TIME` get a `time` key, other frames keep the old keys; `DumpIndex.times` and `LazyFrames.times` give the per-frame time (NaN where absent).
- A unit style that changes or first appears after the first frame, a duplicate item and a non-finite time raise `ValueError`.
- In a session the dump's unit style is explicit evidence: it replaces guessed units, explicit input units that differ make the load fail and roll back, an explicit input timestep becomes an explicit dt, and a guessed dt is dropped when the dump's units contradict the heuristic's guess. The load summary shows the units status. Tests: `tests/test_dump_units_time.py`.

### Comment and roadmap audit (AUDIT-20261104-DOCS)

- Documentation only, no behaviour change: docstrings and comments in `lammps_post/` that no longer described the code were corrected (CLI modes and preload order, `parse_cif`/`parse_input`/`_lattice_image_offsets` error contracts, result keys of the density profile and penetration analyses, `ff_info` fields, `plot`/`analyze` type lists and prompting rules, plot panel descriptions). The 33 undocumented test helpers and the 51 Rust `fn`s added since the 2026-11-01 audit (`lkpr-rs tui`, `main.rs` report) have English docstrings/comments; scans: 119 Python files, 0 missing; 197 Rust `fn`s, 0 missing (`docs/agent/COMMENT_COVERAGE.md`).
- Two user-visible strings changed: the penetration-trend panel (d) legend reads `√t guide: d=A√t` instead of `√t fit` (the dotted line is a median d/√t scaling guide, not a fit), and `help` lists `plot <type>`, `plot all`, `plot redo|edit <type>` and `plot recipes` with what each does.
- `MIGRATION.md`, `README.md`, `docs/agent/INTERFACE-ROADMAP.md`, `docs/agent/BACKLOG.md` (REV-PLOT-2 row format, a blank line inside the review table, 2026-11-04 checkpoint) and `docs/agent/COMMENT_COVERAGE.md` now describe main `faf078a`: UI-2 merged, review table 49 done / 9 open, the untriaged P2 findings of `AUDIT-20261104.md` listed. Devlog `docs/agent/AUDIT-20261104-DOCS.md`.

### Invalid reference cells are rejected instead of clipped (REV-REF-4)

- `_cell_from_params` raises `ValueError` naming the offending parameter for non-numeric, non-finite or non-positive lengths, angles outside (0, 180) degrees and angle triples with no positive volume; the former `max(residual, 0)` clip that turned e.g. 170/170/170 into a flat zero-volume cell is gone. Valid cells are built exactly as before.
- `parse_cif` raises for a cell tag that is present but not a number (`?`, `.`, text) and for an invalid cell (`CIF cell parameters are invalid: ...`); `_cell_angle_* 0` no longer becomes 90 degrees. Absent lengths still return `None` and absent angles still default to 90 degrees. The shell's CIF import already reports a `parse_cif` error as a failed command that publishes nothing.
- The skew-reference MIC half of REV-REF-4 is resolved by REV-REF-2's exact image enumeration; no minimum-image convention remains. Tests: `tests/test_cell_validation.py`.

### Reference RDFs enumerate every periodic image inside the cutoff (REV-REF-2)

- `compute_reference_rdf` no longer builds a fixed 4×4×4 supercell and applies
  a componentwise minimum-image convention; it pairs each site of the unit cell
  with every lattice image of each partner site closer than `r_max`, with the
  image box derived exactly from the cell's perpendicular widths. Shells near
  the cutoff are now complete for any cutoff and any cell shape (including
  hexagonal and triclinic cells): alpha-Fe Fe-Fe at 2a = 5.733 Å reports 6
  neighbours instead of 3.
- The `supercell` parameter is removed. A singular or non-finite cell and a
  non-positive `r_max` raise `ValueError` instead of producing a wrong curve.
- `tests/test_reference_images.py` checks every built-in phase and pair per bin
  against an independent brute-force image enumeration, plus bcc and simple
  cubic shell tables and an oblique cell.

### CIF symmetry operators are validated by a complete grammar (REV-REF-3)

- `_apply_symop` summed whatever tokens it recognized and ignored the rest:
  `garbage,y,z` applied as `0,y,z`, `x/2` as `x`, a two-component operator
  gained a zero third component, and singular operators such as `x,x,z` were
  applied. The CIF symmetry loop also skipped any row without a comma. One
  parser (`_parse_symop`) now accepts exactly three components of signed
  x/y/z terms (optional integer coefficient) and signed numeric or fractional
  translations, rejects anything else naming the operator, component and
  offending text, and requires a unimodular rotation part. `_expand_symmetry`
  and `parse_cif` reject a bad operator before generating any site (`CIF
  symmetry loop (<tag>) row '<row>' is not a valid operator: ...`). Built-in
  crystals and declared-P1 files are unchanged.

### Structure and snapshot plots resolve species exactly; charge plots label the real threshold (REV-PLOT-2)

- `plot structure` binned z from 0 upward, so atoms below z = 0 were dropped
  from both histograms; bins now start at the lattice-aligned bin that
  contains the lowest atom (non-negative data keep the exact old edges). The
  O panel and the "Fe surface" guide chose types by substring (`Co`, `NO`
  counted as oxygen) with a largest-type fallback, and `plot snapshot`
  coloured by substring or by "type 1 = Fe, type 2 = O" and dropped other
  types. Both plots now use the session species map (the same Fe/O
  selections the analyses use, including the ACE spin union) or, without
  one, exact preset labels; absent species are shown as absent (empty O
  panel with a note, no Fe-surface claim, a dashed surface guide when one
  was supplied) and leftover types are drawn in grey with their labels.
  `plot charge` and `plot or` label the `q_thr` the analysis recorded instead
  of a fixed `q > 0.3`; caches written before this change keep the 0.3 text.

### Interactive RDF reference overlays use each curve's own pair (REV-PLOT-1)

- `plot rdf` derived the reference element pair by splitting the first
  selected cache key on `_`; cached keys are hyphenated (`rdf_O-O`), so the
  overlay always fell back to Fe-O references and every selected curve shared
  that one list, also on `plot redo rdf`. The pair is now read per curve from
  its species label, its pair label or the key, with no default: curves whose
  pair cannot be read warn and get no overlay. One reference menu lists the
  built-in phases that contain any selected pair (tagged with the pairs they
  serve when several are selected) or says that none does; a CIF/COD crystal
  serves every pair. References are computed per curve for its own pair and
  saved per cache key, so a redo replays the right references on each curve.
  No change to the computed RDF data or output file names.

### Stale-cache export test skips without pandas (REV-TEST-4)

- `tests/test_stale_cache.py`: the unchanged-source scenario is now two tests.
  The export half requires pandas through the new `tests/_util.have_module`
  probe and skips visibly (`pandas not installed (csv export)`) instead of
  failing on `export csv needs pandas`; the plot half requires matplotlib the
  same way and no longer sits behind the export half. The behaviour under test
  is unchanged; every tabular export format (`csv`, `latex`) needs pandas, so
  there is no pandas-free export to switch to. With both libraries missing the
  full runner now reports no failure in either backend mode.

### `lkpr-rs tui`: interactive terminal front end (UI-2)

- New subcommand `lkpr-rs tui [--python PATH] [--log FILE] [--timeout SECONDS]`:
  Setup → Check → Confirm → Running → Result/Error on one screen, driving the
  same `exec --capabilities` and `run --events` backend commands as `doctor`
  and `thermo-summary`. Each run sends a complete request with a fresh UUID
  `request_id` and the Result screen shows only the snapshot that answers it
  (a mismatch is `stale_snapshot`); lifecycle events from the backend's stderr
  are listed with elapsed seconds (no percentage), other stderr lines are kept
  as a bounded tail with control characters escaped. `c` or Ctrl-C cancels
  through the backend (SIGINT) and shows the backend's own final state; `s`
  writes the raw snapshot (and `<name>.stderr.txt` for the tail) to a new file
  only. The Result report is the `thermo-summary` text; `--json` is rejected.
- Without an interactive terminal on stdin and stdout, or with `TERM` unset or
  `dumb`, `tui` exits 2 with a message pointing to `thermo-summary`. Raw mode
  and the alternate screen are restored on quit (0), Ctrl-C (130), SIGTERM or
  SIGHUP (1), a terminal that hung up (1, `terminal_error: the terminal hung
  up`; detected with `poll(2)` before crossterm reads the dead tty, which would
  spin forever) and panic; whatever is still in flight is cancelled through the
  backend and waited for before the process leaves. `doctor` and
  `thermo-summary` are unchanged (stderr inherited).
- Confirm, Result and Error scroll with Up/Down and PgUp/PgDn; backend stderr
  lines longer than the body are clipped; the event list (64) and the stderr
  tail (200 lines) are bounded; a worker thread that panics is shown as
  `internal_error` instead of hanging the screen; `s` refuses before writing
  anything when `<name>.stderr.txt` already exists. Below 80x24 the notice
  names Ctrl-C as the way out.
- Dependencies added: `ratatui` 0.30.2, `crossterm` 0.29.0 (`rust-version`
  stays 1.98). See `docs/agent/UI-2.md`.

### `lkpr-rs` stops stragglers that keep the backend's stdout open (REV-RS-3)

- When the Python backend exits but a process in its group still holds the
  stdout pipe, `lkpr-rs` now stops that process group (SIGTERM, 2 s grace,
  SIGKILL) after the existing 5 s wait instead of leaving it running. The run
  still fails with `backend_stdout_held_open` (exit 1); the message now says
  the process group was signalled. A straggler also held the inherited stderr
  open, which blocked any pipeline reading `lkpr-rs` output until it exited.

### `lkpr-rs` human mode survives closed pipes and escapes control characters (REV-RS-2)

- `lkpr-rs` without `--json` now reports a stdout write failure (closed pipe,
  full disk) as `output_write_failed` with exit 1, as `--json` already did,
  instead of panicking with exit 101 after the job ran; `--help` and
  `--version` behave the same, and an error line that cannot be written to
  stderr keeps the exit status 1 or 2.
- Strings from the backend (error messages, warnings, captured stderr, paths,
  column names) are shown with control characters escaped (`\u{1b}`, `\r`,
  `\n`), so a crafted log cannot inject terminal escape sequences or table
  rows. `--json` output is unchanged.

### `lkpr-rs` reports non-UTF-8 arguments as usage errors (REV-RS-1)

- `lkpr-rs` exits 2 with a message naming the argument when a command-line
  argument (for example a `--log` path) is not valid UTF-8; before it
  panicked with exit 101. A non-UTF-8 `LKPR_PYTHON` is reported as such, with
  the remedy, instead of "no Python environment selected", and an empty path
  from `--python` or `LKPR_PYTHON` is the same usage error (exit 2).

### Dump atom rows reject non-standard separators (REV-IO-10)

- `DumpReader` raises `ValueError` (file, step, row, code point) when an atom
  row uses a whitespace character other than space or tab as a separator, for
  example a no-break space or a vertical tab. Before, such a row passed the
  width check and the native parser and the NumPy fallback returned different
  columns without warning. CR or FF inside a row keeps raising the existing
  row-count error. Dumps written by LAMMPS are unaffected.
- Follow-up (PR #85): the streaming reader opens the dump as UTF-8 whatever
  the locale, as `read_frame` already decoded it, so a C locale no longer turns
  the report into `UnicodeDecodeError`; the row number counts CR and CRLF line
  ends like LF.

### Concurrent verifier runs keep separate evidence (REV-VERIFY-2)

- Two `verify.sh` runs in the same second for the same commit and mode no
  longer share and overwrite one evidence directory; the second gets
  `<stamp>-2-<sha>-<mode>`. Existing evidence is never reused or deleted.

### Wrapped positions are half-open and idempotent (REV-GEOM-1)

- `lammpkeeper.core.geometry.wrap_positions` never returns a point on the
  upper periodic face, and wrapping its result again changes nothing (before:
  -1e-17 became 1.0, then 0.0). Already-wrapped points keep their exact values.
  Tilted cells allow a small documented rounding tolerance when the result is
  converted back to fractions.

### Prep reads Masses in conventional data files (REV-PREP-4)

- The prep data-file inspector now reads a `Masses` section followed by a
  blank line, as LAMMPS and prep's own writer lay it out. Before, it reported
  no masses for such files. Generated structures are unchanged.

### Plot redo/edit accept the plot names users type (REV-UI-2)

- `plot redo charge` (and `spin`, `oar`, `penetration`, `dissociation`,
  `charge_z`) now finds the recipe saved by `plot charge`; the stored key
  names (`charge_evolution`, …) keep working and saved defaults stay readable.

### Far-unwrapped RDF coordinates are exact or rejected (REV-ANALYSIS-6)

- `compute_rdf` rejects periodic coordinates more than 2^45 box lengths from
  the box origin, on both pair backends alike. Below that, the SciPy path now
  finds every pair the fallback path counts; before, far-unwrapped coordinates
  could lose pairs on the SciPy path only. Ordinary results are unchanged.

### pair_coeff species maps use exact style names (REV-IO-9)

- In hybrid inputs, only sub-styles with an exact LAMMPS name from the
  ADR-0005 table (pace, pace/kk, reaxff, reax/c, hdnnp, ...) provide a species
  map. Names that only contain such a word (`ace`, `n2p2`, `mypace`) no
  longer do. Real LAMMPS inputs and prep inputs map as before.

### Thermo steps beyond 2^53 are rejected (REV-IO-5)

- `parse_log` rejects a thermo Step that is not a whole number below 2^53 in
  absolute value. Larger counters cannot be stored exactly as float64:
  2^53 and 2^53+1 used to become the same value with zero elapsed steps and
  no warning. Ordinary logs are unchanged.

### Short or long dump rows are rejected (REV-IO-3)

- Every atom row must have exactly the header's number of columns, on the
  native and NumPy readers alike, even when only some columns are requested.
  Before, a short row could pass when only its first columns were read.

### Dump changes during reading are detected (REV-IO-2)

- A dump file that is appended to, truncated, replaced or deleted while it is
  being read now stops the read with an error, before any changed frame or new
  atom type is used. Before, an appended frame could add a new atom type
  silently. Unchanged files read exactly as before.

### CLI flag and display-setting failures are reported (REV-UI-4)

- `lammps_post --dpi/--theme/--save-format` with a bad value now exits 1 with
  a one-line error instead of a traceback; `--dpi 0` is rejected, not ignored.
- An explicit `--find` that finds nothing exits 1 (interactive `find` is
  unchanged).
- `--batch` together with `--analyze` or `--plot` is now a usage error
  (exit 2); before, the batch script was silently skipped.
- `set dpi|fontsize|linewidth|markersize|grid_alpha|figsize|z_focus` reject
  nonfinite, non-positive, out-of-range or reversed values without changing
  the session.

### Parser edge cases fail or work visibly (REV-IO-8)

- `parse_log` rejects a thermo header pair that maps to the same quantity
  (for example `Temp` with `c_temp_mobile`, or `Press` with `Pressure`) and
  names both columns; before, the last column silently replaced the first.
- Density profiles accept frames that carry only a typed cell, and warn when
  an explicit z range meets an empty trajectory.
- The indexed dump reader recognises a frame only at an exact `ITEM: TIMESTEP`
  line, as the streaming reader does.

### Menu history kept across inline commands (REV-OPS-1)

- `lkpr` menu: running an inline `prep <cmd>` or `post <cmd>` no longer
  replaces the menu's in-memory command history with the child shell's
  history (which `postloop` then saved into the menu history file). The menu
  buffer is snapshotted before the child is built and restored afterwards,
  also when the child raises.

### Empty and ragged tables (REV-UI-1)

- `print_table`: an empty `rows` list now renders the header (and rule on the
  plain path) instead of raising `TypeError` on the plain path. Rows whose
  length differs from the headers now raise `ValueError` before anything is
  printed, on both the Rich and plain paths; Rich used to pad them silently.
  All in-repo callers build rows matching their headers.

### Verifier fails when evidence cannot be retained (REV-VERIFY-3)

- `verify-lkpr` (`verify.sh`): failures to retain required evidence
  (`post-summary.txt` copy, `outputs.txt`, `doctor.txt`, final `summary.txt`)
  now record `FAIL evidence` and exit nonzero; a post step that leaves no
  `summary.txt` also fails. The exit status is decided from the in-memory
  results instead of re-reading `summary.txt`. Before, a denied evidence copy
  still exited 0.

### Verifier stops when temporary directories cannot be created (REV-VERIFY-1)

- `verify-lkpr` (`verify.sh`): if a temporary HOME or work directory cannot be
  created, the verifier now stops with `FAIL setup` and exit 2 before any work.
  Before, a failed `mktemp` left `HOME` empty and paths such as `$WORK/post.commands`
  resolved to `/`.

### Clearer execution diagnostics (REV-EXEC-3)

- `lammpkeeper exec`: when the log changes while a parse fails, the
  `input_changed` message now also names the original error; a failed run no
  longer reports a validated `unit_source`; above 64 warnings the last entry
  states how many were omitted instead of replacing a real warning.
- `lkpr run` reads a finished backend's output to the end (up to 2 s), so a
  large valid response is no longer cut off and misreported as invalid JSON.
  A stdout still held open by an escaped process fails with a message saying so.

### Failed exports and pressure plots fail the command (REV-UI-3)

- `export csv|latex` with no cached data, no pandas, no exportable columns, an
  unknown format or bad usage now fails the command, so `--batch` and one-shot
  runs exit 1. Nothing is created when an export fails.
- `export summary [filename]` follows its help text: no name writes
  `summary.txt` in the output directory, a name is used as given. Before, a
  name not ending in `.txt` was silently replaced by `summary.txt`.
- `plot pressure` on a log without Press or Pxx/Pyy/Pzz fails; `plot all`
  skips that plot with a notice.
- Follow-up: `export summary <path>` again creates the output directory on a
  fresh session, as before (a REV-UI-3 regression found by REV-VERIFY-3).

### Analysis parameters are validated (REV-ANALYSIS-8)

- Charge evolution, oxidation rate, OAR, penetration (summary, trend and
  profile), O2 detection, spin evolution, MSD and the charge-z profile now
  reject invalid parameters with a ValueError naming the parameter, before
  reading any frame: nonfinite or non-positive `dt_fs`, nonfinite surface
  heights or charge thresholds, reversed or nonfinite `z_range`, and
  non-positive or non-integer `z_bins`/`window`. Before, several of these
  returned zeros or NaN without an error. Valid results are unchanged.

### `lkpr run` cancels its job when it fails after start (REV-EXEC-2)

- An error inside `lkpr run` after the job had started (for example a failing
  `--events` write) was reported as a request that never started, while the
  job and its children kept running until the timeout. The job is now
  cancelled and cleaned up, its real state is reported, and the exit code is 1.

### RDF no longer overrides a dump's periodic z (REV-ANALYSIS-9)

- `compute_rdf(..., pbc=None)` applied the legacy `z_pbc=False` default even to
  frames whose Box declares periodic z (for example a `pp pp pp` dump), so
  direct API callers silently got slab geometry. It now raises and asks for an
  explicit `pbc=`. The shell already passed the dump's flags and is unchanged.
  ADR-0003 is amended accordingly.

### Reference checks cannot pass by omission (VERIFY-REF-2)

- `.claude/skills/verify/scripts/verify_refs.py` reports a missing reference
  file, a malformed or empty reference, an unknown or invalid tolerance entry,
  and a measured value the reference does not list as a named ERROR (exit 1).
  Before, a missing file silently disabled its check and an empty reference
  passed.

### RDF reports where its count is complete (REV-ANALYSIS-7)

- `compute_rdf` results gain `r_max` and `r_complete`. `r_complete` is half the
  shortest periodic lattice vector; beyond it the nearest-image count misses
  pairs and g(r) is too low (measured 15–38 % low in a 10 Å cube at 6 Å). A
  cutoff above it now warns; RDF plots shade that range and CSV/LaTeX exports
  add an `r_complete` header line. g values are unchanged.
- New `lammpkeeper.core.geometry.unique_image_radius(cell)`.

### Backend error codes cannot fake a cleanup failure (REV-EXEC-1)

- `lkpr run` reported a cleanup failure, and dropped the backend response,
  whenever the backend's own error code was `cleanup_failed`. Cleanup status
  now comes only from the supervisor's own cleanup step.

### Post loads prep-written inputs (REV-IO-7)

- `parse_input()` evaluates the LAMMPS math functions `round` (half up, as in
  LAMMPS), `floor`, `ceil`, `abs` and `ternary`, comparisons and `%` (C
  `fmod`) in equal-style variables, so `load input` / `--input` accepts prep's
  ACE and ReaxFF inputs. Formulas that Python and LAMMPS would read
  differently (`-a^b`, `a^b^c`, `a<b<c`) and LAMMPS special functions such as
  two-argument `min`/`max` raise with a reason instead of being guessed.

### Generated ACE input runs in LAMMPS again (REV-PREP-7)

- Since 2026-10-27 the ACE input clamped the dense oxidation stage with
  two-argument `min()`/`max()`, which LAMMPS rejects while reading the input,
  so generated ACE jobs aborted before MD. The clamp now uses `ternary()`, with
  the same step counts (checked in LAMMPS 22Jul2025). `-var OX_PS`/`DENSE_PS`
  overrides still recompute the stages. ReaxFF inputs are unchanged.

### Whole-code audit fixes (AUDIT-20261101)

- Thermo plots without a log-declared timestep now use a manual `set dt` before
  the input's timestep, like every other time axis. A log that declares its own
  timestep keeps it.
- `parse_input()` expands `${var}` in `units`, `atom_style` and `pair_style`;
  an unresolvable substitution raises. Before, `pair_style ${ff}` was recorded
  as an explicit `generic` force field.
- `lkpr-rs` reports `output_too_large` even when the backend exits in the poll
  in which it overflowed (it was reported as invalid output), stores nothing
  after the first dropped chunk, exits 1 with `output_write_failed` when `--json`
  output cannot be written, and `doctor` exits 130 after Ctrl-C.
- `/verify-lkpr` full mode records a named SKIP for plots when matplotlib is
  missing (they were omitted silently).
- `tests/test_rust_cli.py` finds the binary through cargo, so a custom
  `CARGO_TARGET_DIR` works.
- The `lkpr run` Ctrl-C test no longer fails when the test runner was started
  as a background job, which ignores SIGINT (REV-TEST-3).

### Session uses explicit run metadata (GEN-2b; ADR-0005)

- An explicit `pair_style` replaces the dump force-field guess. EAM, LJ, hybrid
  and unrecognized styles are `generic`: no Fe/O labels, no spin analysis, no
  force-field timestep default. The legacy `parse_input()['forcefield']` key now
  uses the same exact-token classifier (hybrid/EAM inputs report `generic`).
- When an input declares only part of `pair_style`/`units`/`timestep`, the
  timestep stays unresolved: time-dependent analyses fail with an actionable
  error and `set dt <fs>` resolves it. Time-independent analyses still run.
  Units the input does not declare are shown as unresolved (or guessed from a
  loaded dump), never silently assumed `metal`.
- `set dt` and `set forcefield` (now also `generic`) are manual overrides shown
  in `info`; they expire with a warning on input/data/dump load or unload and are
  cleared by `unload all`. `info` lists each metadata field as explicit, guessed
  or unresolved with its source.
- `lammps_post --input PATH` preloads a LAMMPS input before other files.
- `parse_input()` rejects contradictory repeated `pair_style` or `atom_style`.
  Log/input unit and timestep conflicts name both sources and values.
- Fe-O sessions from prep-style ACE/ReaxFF inputs and the committed fixture give
  identical metadata and analysis numbers to before; no golden changed.

### Explicit run metadata model (GEN-2a; ADR-0005)

- Add `lammpkeeper.io.RunMetadata`/`MetadataField`: pair style, force-field
  family, atom style, units, native timestep and femtosecond step, each marked
  explicit, guessed or unresolved with its source. `dt_fs` is derived only from
  explicit `metal`/`real` units plus an explicit timestep; no scale is invented.
- Add `lammps_post.parsers.classify_pair_style`: exact first-token matching
  against enumerated LAMMPS pair styles; hybrid and unknown styles are
  `generic`. `parse_input()` returns a new `metadata` key; existing keys keep
  their values (the shell switches to the new model in GEN-2b).
- `parse_input()` now raises when one input declares `timestep` more than once
  with different values (previously the last value silently won).

### Optional Rust CLI `lkpr-rs` (UI-1)

- Add `rust/lkpr-rs`, a separate binary that drives the Python backend through
  `python -m lammpkeeper exec --capabilities` (`doctor`) and `lkpr run`
  (`thermo-summary`). It prints a readable table or, with `--json`, the backend
  snapshot byte-for-byte. Python environment must be explicit (`--python` or
  `LKPR_PYTHON`). Ctrl-C is forwarded once as a cancellation (exit 130); an
  unresponsive backend is stopped and reported as `supervisor_unresponsive`,
  never as cancelled. The Python `lkpr` command and Python-only installs are
  unchanged; Rust is not required. Linux only, as tested.

### Stale cached results (REV-SESSION-3)

- `plot` and `export` no longer publish cached results after the loaded dump
  file was modified or deleted. The session cache is discarded and the command
  fails with a reload message, so batch and one-shot runs exit nonzero. An
  unchanged source costs one `os.stat`. Log/data-derived results are not
  covered by this check.

### Boundary flag validation (REV-IO-6)

- Invalid dump `BOX BOUNDS` flags (single letters, mixed `p` faces, unknown
  letters, wrong count) and invalid input-script `boundary` words now raise a
  `ValueError` naming the file and token. Previously `p p f` in a dump became
  fully nonperiodic and `pf` became nonperiodic without warning.
- Input `boundary` lines with fewer than three words, or with unresolved
  variables, are no longer silently ignored or stored verbatim; they raise.
  Valid single-letter input (`boundary p p f`) and flag-less old dumps are
  unchanged.

### Dump '#' tokens (REV-IO-4)

- The NumPy dump fallback no longer treats `#` in atom rows as a comment. A
  corrupted numeric token such as `3#CORRUPTED` now raises on every path instead
  of being read as `3`, and element labels containing `#` parse the same on the
  native and NumPy readers. Data, log and input file comments are unchanged.

### RDF float32 backend parity (REV-ANALYSIS-4)

- `compute_rdf` evaluates selected positions in float64 at their represented
  values, so the SciPy candidate path and the row-wise fallback agree at the
  cutoff edge for float32 input. Previously the fallback could count a pair
  beyond `r_max`. Float64 results are unchanged (byte-identical).

### Spin analysis species guard (REV-SESSION-2)

- `analyze spin` (and `plot spin` through its cache path) fails with an error
  naming the active and canonical selections when the active Fe_up/Fe_down
  differ from the canonical ACE type channels (Fe_up = type 1, Fe_down = type 2),
  for example after `set types 1=Fe_down 2=Fe_up`. Previously it counted fixed
  type channels under the overridden labels. `analyze all` skips spin with a
  visible notice in that case. Canonical results are unchanged.

### Physical shell settings validation (REV-SESSION-1)

- `set surface_z` rejects NaN/Inf; `set dt` and `set mass` reject NaN/Inf and
  values ≤ 0. A rejected value keeps the previous setting and cached results,
  counts as a command failure, and makes batch and one-shot runs exit nonzero.
  Previously `set surface_z nan` or `set dt -1` produced successful OAR/MSD
  results with meaningless planes or time axes.

### Nonfinite selected coordinates (REV-ANALYSIS-5)

- OAR, penetration summary/trend, density profiles, charge-z profiles and
  z-restricted charge evolution/OR raise `ValueError` naming the analysis,
  timestep and count when a selected atom has NaN/Inf z. Previously such atoms
  were silently counted as unabsorbed, outside the range or dropped. Unrelated
  species, empty selections and finite results are unchanged.

### Density option validation (REV-ANALYSIS-3)

- `compute_density_profile` raises `ValueError` for equal, reversed or nonfinite
  `z_range` endpoints and for non-integer, boolean, zero, negative or nonfinite
  `n_bins`, before reading frames. Previously it could return NaN/inf densities
  with NumPy warnings. An empty trajectory with no `z_range` now raises
  `ValueError` instead of `TypeError`. Valid profiles are unchanged.

### Reference-value verification and RDF frame window (VERIFY-REF-1, RDF-PROV-1)

- Add `.claude/skills/verify`: real-code reference checks with per-key kinds
  (`analytic`, `external`, `fixture`, `snapshot`) and stated tolerances. Snapshot
  passes are regression checks against `a974563`, not correctness proofs.
- `compute_rdf` also returns `frame_window` (first/last step, frame count,
  `last`/`all` selection); `describe_frame_window()` renders it. g(r) and the
  default last-20-frame average are unchanged.
- RDF plot legends name the averaged steps. RDF `export csv`/`latex`/`summary`
  record the window; CSV/LaTeX gain one leading comment line (`#`/`%`) and are
  written as UTF-8. CSV readers must skip `#` comments.
- The slow RDF golden test hashes only numeric fields; its stored fingerprint is
  unchanged (not a re-baseline).

### Load-tolerant job timeout test (REV-TEST-2)

- The overall-timeout lifecycle test no longer assumes two Python startups fit in
  0.3 s. Budgets leave over a second for startup, a missing phase sentinel reports
  the budget instead of `FileNotFoundError`, and the execution case now also
  rejects a per-phase deadline. Test-only; `lammpkeeper/jobs.py` is unchanged.

### Portable agent workflow (AGENT-1)

- Add a canonical LammpKeeper Skill for capability discovery, explicit Python
  selection, structured thermo summaries and retained execution/cleanup evidence.
- Link Claude project discovery to the same instructions; document Codex and
  OpenCode setup with measured host checks distinguished from untested support.
- Add three paired evaluation cases for native units, unresolved units and
  malformed input; retain graders and development evidence.

### Process-owned local execution (EXEC-2)

- Add a local Python supervisor and additive `lkpr run` entry point for explicit
  environment selection, capability handshake, state events and bounded
  timeout/cancellation cleanup. Reuse the existing structured scientific backend.
- Preserve interpreter symlinks and reject incompatible backends without silently
  switching environments. Local status belongs to the owning Python process;
  this is not a persistent daemon or remote scheduler.
- Record the native-only skip audit and the maintainer's standing requirement
  for English intent comments, execution diagnostics and development logs.

### Structured thermo-summary execution (EXEC-1)

- Add a shared Python application operation for existing thermo-summary
  statistics, reused by `show thermo` and an additive `lkpr exec` JSON interface.
- Provide versioned capability discovery and bounded strict-JSON requests with
  explicit outcomes, diagnostics, native-unit metadata and source provenance.
- Reject invalid summary data and ambiguous supported headers rather than
  publishing nonfinite or overwritten statistics. Parsed Step precision remains
  bounded; this does not resolve general source-token precision in REV-IO-5.
- Record ADR-0004 acceptance and the first vertical slice of the Python/Rust/
  agent roadmap. Job lifecycle, Rust frontends, skills and MCP remain separate
  implementation stages.

### Selected charge integrity (REV-ANALYSIS-1)

- Charge evolution, charge profiles and oxidation fractions reject selected
  NaN/Inf charges with a diagnostic instead of publishing invalid statistics
  or silently treating bad charges as unoxidized atoms.
- Validate only charges contributing to the requested species/region/profile;
  preserve unrelated species, count-only oxygen, empty selections and finite
  results. Unrestricted evolution/OR still need no spatial columns or box.
- A failed shell retry clears only the attempted charge result, and one-shot
  CLI analyses return failure for invalid selected charge input.

### Explicit charge-region integrity (REV-ANALYSIS-2)

- Charge evolution and oxidation fraction reject an explicit `z_range` without
  a `z` column before iterating frames, checking geometry or returning for
  absent charge data. A requested region no longer silently becomes global.
- Unrestricted scalar calculations still need neither z nor a box; valid
  inclusive regions, type unions, threshold comparisons and empty selections
  retain their previous results.

### Job result copyback safety (REV-PREP-1)

- Preflight every matching result path before any `cp -a` copyback; refuse
  colliding destination symlinks, including hidden/nested and dangling links,
  without removing links or writing their targets through copyback.
- Reject the named destination-root symlink even with trailing `/` or `/.`;
  preserve source symlinks as artifacts, normal overwrites/merges, destination
  root modes and exclusive failure archives. Failure keeps complete scratch,
  reports the unsafe path and preserves a nonzero solver status.
- This is copyback-only protection on trusted, stable path ancestors, not atomic
  copying, a sandbox or protection against races, hardlinks/mount aliases, or the
  existing earlier `run.log` logging symlink hazard. No actual HPC run is implied.

### CIF site occupancy integrity (REV-REF-1)

- Reject explicit non-unit/unknown/invalid CIF occupancy and unsupported coded
  disorder before site filtering or symmetry expansion. Use exact decimal
  nominal-one checks, not float rounding or tolerance; no partial-site weighting,
  uncertainty propagation or disorder-alternative selection is added.
- Guard mixed-case/reordered site headers, duplicate or ambiguous declarations,
  scalar/orphan constraints, malformed guarded row shapes and quoted/commented
  fields. Guarded labels beginning with `loop` cannot silently bypass validation.
- Preserve absent-occupancy unit-site compatibility, unweighted return schema,
  ordinary full-occupancy CIFs, built-in reference calculations and existing
  goldens. Disorder fields support only the unquoted not-applicable `.` marker;
  other codes are unsupported, not declared physically invalid. Other CIF/reference
  geometry, symmetry and shell-completeness findings remain separate.

### Thermo row integrity (REV-IO-1)

- Reject malformed numeric-leading records in any active Step-headed thermo
  table instead of silently dropping short/long rows or ending a table on a
  nonnumeric data cell. Errors identify source path, one-based line, active
  header/expected width and offending row; no partial history is returned.
- Check records before stage/terminator keyword matching and before excluding
  minimization/incompatible blocks. Failed shell/CLI loads preserve prior state
  and surface failure. Valid logs, result keys, metadata/timelines and Fe-O
  goldens are unchanged; this is bounded format validation, not finite-value or
  physical validation and not a repair of other review findings.

### Whole-source re-review and annotation refresh (REVIEW-20261028)

- Re-review all 78 Python/Rust/Shell/TOML source/build files after GEN-3;
  preserve English documentation for all 73 Python modules and 978 definitions.
  Strengthen annotations in 56 files and retain adequate documentation in 22.
- Clarify units/PBC, provenance/transactions, cache/reader lifetime, supported
  formats, reference/plot interpretation, seed ownership and test-oracle limits.
  Executable AST/noncomment code, settings, generated strings, fixtures, mappings
  and goldens are unchanged; this is not a runtime bug-fix or physics certification.
- Record pre-existing reproduced defects and separate follow-ups, notably silent
  thermo-row loss, unsupported CIF occupancy and destination-symlink copyback.
  See `docs/agent/REVIEW-20261028.md` and the open backlog; regression passes do
  not imply these newly identified gaps have been fixed.

### Restricted-triclinic geometry (GEN-3; ADR-0003)

- Add immutable `lammpkeeper.io.Box` with physical bounds, restricted tilts and
  explicit/unresolved lattice-vector PBC; add NumPy coordinate transforms,
  wrapping, exact nearest images and constant-cell step unwrapping in core.
- Add opt-in `box_model=True` dump reading and structured `read_data_file` while
  preserving legacy reader defaults and data tuples. Indexed cells retain their
  source/header contract; foreign/stale/incompatible indices reject before parsing.
- Support restricted-triclinic Cartesian RDF and constant-origin/matrix/PBC MSD.
  Closest-image selection uses complete bounded QR search, protected objective
  comparisons and exact-rational fallback, not component-wise fractional rounding.
  Unsupported conditioning, numeric scales or search work raise visibly.
- Route post sessions through typed cells, preserve PBC ownership across input
  changes/cache eviction and reject unsupported tilted slab/O₂/plot consumers.
  Geometry-independent charge/spin quantities remain separate. General rotated
  cells, scaled/unwrapped conversion, image reconstruction and deforming-cell
  triclinic MSD remain unsupported.
- Preserve orthogonal Fe-O goldens and the legacy RDF `z_pbc` override when no
  three-axis mask is given. No fixture, prep output, FF mapping or thesis tag
  change; synthetic checks do not constitute LAMMPS/HPC or material validation.
  Additive APIs require no legacy API removal or deprecation.

### System-owned species selections (GEN-1; ADR-0002)

- Add immutable `lammpkeeper.core.SpeciesMap` for explicit labels, repeated-label
  unions and validated type-ID groups, independent of any force-field name.
  Existing mapping conversion helpers and canonical presets remain compatible;
  legacy species-selection helpers delegate to the generic model.
- Add explicit Masses-comment labels, lazy dump type-label consistency and
  optional schema-1 JSON manifest groups/provenance. Manifest loading is explicit;
  no prep output or automatic discovery is added.
- Resolve typed metadata from input, data comments and dump without renumbering
  sparse IDs. Contradictory explicit labels warn and reject application. Managed
  source/group changes invalidate cached results; unresolved manifest references
  remain pending and cannot produce an active species map. Only explicit numeric
  type evidence, not inferred/synthesized table keys, establishes group members.
- Preserve `set types` as an explicit warned manual analysis-label override,
  separately from automatic user fallback. Typed-source load/unload expires it
  visibly; manifest/log changes retain it and failed transactions roll back.
- Keep FF classification separate (GEN-2), preserve output keys/filenames and
  require existing Fe-O goldens to remain unchanged. No fixture or thesis tag
  modification, new force-field convention or LAMMPS/HPC validation is included.

### Documentation status cleanup (DOC-2)

- Distinguish current migration status from historical dispatcher, mapping and
  LAMMPS verification records; remove completed work from pending descriptions.
- Correct the four-space convention, document remaining warned metadata
  heuristics and clarify supported geometry/RDF semantics without claiming new
  physics or HPC validation. Update mapping and top-level CLI docstrings.
- Executable code, tests, fixtures, numeric goldens and accepted ADRs are unchanged.

### Serialized synthetic slab reference (TEST-3)

- Add a deterministic stdlib generator for a 16-atom, six-frame `pp pp ff` toy
  reference, generated in temporary directories rather than changing fixtures.
- Collected analytic checks cover x/y boundary pairs, nonperiodic z, ID-tracked
  MSD, RDF normalization, absorption/penetration counts and initial-cohort uptake.
- Exercise serialized readers, native/NumPy access paths, real SciPy RDF versus
  fallback, both shell load orders, cached/shared work and real CLI dispatch.
  Optional real PNG tests inspect curves and reject a false t50 annotation.
- The wall-jump probe is deliberately nonphysical, not a dynamics/chemistry or
  GEN-8 reference. Production code, mapping conventions and goldens are unchanged.

### Complete English source annotations (DOC-ALL)

- Add or clarify maintenance documentation in every tracked Python, Rust, Shell
  and TOML source/build file: 63 files, including tests and compatibility shims.
- Document all 58 Python modules and all 713 function/class definitions, including
  private/nested helpers; explain major logic, units, assumptions and failure paths.
- Preserve executable Python AST, Rust/Shell noncomment code and parsed TOML
  values. Generated templates, fixture snippets, mappings and goldens are unchanged.
- `docs/agent/COMMENT_COVERAGE.md` lists every file, coverage counts, scope and
  verification limits. Help/introspection docstrings intentionally become clearer;
  scientific algorithms, command semantics and output data do not change.

### Whole-code audit corrections (AUDIT-20261027)

- Input loading preserves canonical ACE analysis identities and invalidates
  dependent times, surfaces and cached results. Replacement/unload cannot retain
  another source's structure, performance, mass or box. Density, oxygen and
  charge analyses consistently honor explicit species unions.
- One-shot/batch failures return nonzero, batch quit stops execution, spaced paths
  load correctly, and noninteractive plots use explicit defaults without prompts.
  A requested plot without matplotlib fails instead of reporting empty success.
- RDF respects all PBC axes, removes the extra same-species division by two, and
  averages per-frame normalized curves rather than using the last frame's N/V.
  The separately approved RDF-only golden update is independently checked by
  full pair matrices; MSD goldens and fixtures remain unchanged.
- Penetration profiles align the union of atom IDs with explicit NaN gaps,
  retain population-changing/empty samples and honor the surface percentile.
- Prep refuses unsupported odd-width (110)/(111) slabs instead of dropping
  lateral tilt. Fixed/NVT layer counts must be positive; zero-layer operation
  is not supported by the current region templates.
- Geometry changes invalidate previous builds, including direct Python state
  changes. Failed or incomplete O₂ placement cannot become a writable build.
- Random O₂ bond axes now sample uniform solid angle. This intentionally changes
  seeded gas coordinates; seeds remain reproducible and all force fields still
  share identical starting coordinates. No committed fixture was regenerated.
- ACE CPU overrides use compatible explicit or automatic processor grids. The
  configured dense dump stage is clamped to the requested oxidation duration;
  remaining run steps cannot be negative.
- Failed-job archives require exclusive directory creation. Existing archives
  and destination symlinks are preserved; failed archival retains scratch.
  Copyback preserves the destination directory's access mode.
- Dump/data readers reject unsupported triclinic cells instead of dropping
  tilt. Trajectory boundary changes, malformed structures, lossy numeric IDs
  and changed indexed/cached sources fail visibly; native/NumPy paths preserve
  long labels. Lazy views inherit reader limits unless explicitly overridden.
- Log parsing retains source blocks and reset-step histories, continues through
  warnings, and separates MD from optimizer iterations. New block identity and
  elapsed-MD-step metadata avoid treating minimization counters as physical time.
  Thermo plots consume those reconstructed MD increments, reject optimizer-only
  time axes, and use explicit log units/timestep even with an unrelated dump.
  Conflicting explicit log/input metadata or unconfirmed log-only units fail
  visibly. Repeated step counters cannot supply ambiguous slab box heights.
  The old fixture test requiring optimizer rows was replaced with source-block
  checks and a separate genuine-MD merge test, with the physical reason recorded.
- Input metadata handles quoted/commented/nested includes, safe consumed-variable
  arithmetic, redefinitions and hybrid/NULL species mappings. Missing includes,
  unresolved consumed metadata and unsupported units raise rather than guessing.
  Dump-only force-field/unit/timestep guesses are now explicitly warned.
- Correct the built-in magnetite reference to 24 Fe/32 O with eight tetrahedral
  and sixteen octahedral Fe sites. CIFs without explicit symmetry operations
  must establish P1; unsupported symmetry interpretation raises visibly.
- Pressure plots convert real-unit atm and metal-unit bar correctly. Optional
  slab scaling uses explicit per-sample Lz/thickness and states its stress
  allocation assumptions; absent/inconsistent geometry is visibly uncorrected.
- Adsorption t50 requires half the initial oxygen cohort to cross the surface,
  not half the eventually crossed subset. ID-union profile gaps remain gaps.
  Spin-fraction legends explicitly identify their different denominators.
- The local verifier refuses empty test runs, absent requested plot output,
  missing prep artifacts and logged prep errors even when process exit is zero.

### Species-group selection (PHYS-4)

- Post-processing resolves explicit species labels to sets of atom types.
  The canonical ACE `Fe` selection includes both spin channels; `Fe_up` and
  `Fe_down` remain individually selectable. Existing type/element mapping tables
  and legacy conversion functions are unchanged.
- Unknown MSD species, unknown RDF pair members and malformed selection options
  now raise errors listing valid choices instead of silently analyzing all atoms
  or substituting default types. Failed target selections do not leave stale
  cached curves available for plotting.
- RDF accepts integer type IDs or type sets. Singleton selections preserve the
  existing numeric results; no golden values or fixtures are re-baselined.
- Human-readable labels distinguish all-spin from spin-resolved results while
  retaining the existing cache keys and output file names.

### Periodic O₂ detection and consistent pairing (PHYS-3, PHYS-5)

- O₂ candidate search and minimum-image distances honor explicit per-axis PBC.
  The shell passes dump/input boundary metadata; direct calls keep the legacy
  slab default `(True, True, False)`. Candidate search reuses the periodic RDF
  helper; existing RDF callers and numeric goldens retain their behavior.
- Both accelerated and fallback O₂ paths use global shortest-first greedy
  pairing, with deterministic ID/coordinate tie-breaking. Adding distant atoms
  or changing backend no longer changes how a local group is paired. This is
  a distance-cutoff heuristic, not maximum matching or chemical bond order.
- The atom-type selector accepts an integer or a set of types. Invalid supplied
  bounds, PBC, cutoff, selected positions or selected IDs fail visibly; parsed
  triclinic geometry remains an existing separate limitation (GEN-3).
- Frames with no selected atoms now retain their time point with zero counts
  and zero fractions instead of silently disappearing. Output keys and file
  names are unchanged, and failed recomputation invalidates its target cache.

### MSD atom identity and bulk regression (PHYS-2, PHYS-1)

- MSD selects an initial cohort by atom type (an integer, a set of type IDs, or
  all initial atoms), then follows those atom IDs despite type changes and row
  reordering. Type changes no longer substitute atoms or silently drop frames.
- An absent `id` column, invalid/duplicate IDs or a missing tracked atom now
  raises a visible error. Skipping a missing sample can lose periodic crossings,
  so an apparently valid partial trajectory is not returned. Newly added atoms
  are reported and excluded from the fixed initial cohort. Failed recomputation
  invalidates the target MSD cache entry so an older curve is not plotted as
  the result of a failed attempt.
- The public `pbc` argument and slab default are unchanged; the shell already
  passes per-axis periodicity from dump/input metadata. Bulk fixture regressions
  now explicitly use the dump's `pp pp pp` flags rather than the slab default.
- Maintainer-approved golden rebaseline (2026-10-27): final Fe_up MSD changes
  from 17.4725703688831 to 0.074623992827988 Å² after removing false z-boundary
  jumps. O MSD and all other golden values are unchanged. Independent periodic
  image enumeration and analytic vibration/crossing tests support the correction.
  The final frame includes structural minimization, not equilibrium thermal
  motion. Time-axis inference and separation of MD/minimization remain separate
  issues; no fixtures or thesis-baseline tags were changed.

### HPC job-script safety (HPC-1)

- Generated PBS scripts check scratch creation, input staging and directory
  changes before launching LAMMPS.
- `LKPR_SCRATCH` optionally selects an absolute scratch path (the existing
  `/hpctmp/$USER/$JOBID` default is unchanged). Scratch must be a fresh directory;
  an existing directory or symlink is refused without modifying its contents.
- Results (including hidden files) must copy successfully before scratch is
  removed. Copy/archive failures report the retained scratch path and return a
  nonzero exit status rather than printing success.
- A failed LAMMPS run still returns its original failure status after a successful
  archive. LAMMPS inputs, structures and site configuration are unchanged.

### Dump boundary metadata verification (PARSE-1)

- Regression tests cover slab, fully periodic, mixed nonperiodic and absent
  boundary flags through streaming, indexed and cached readers. Boundary
  metadata remains on `DumpReader` / `LazyFrames.reader`; frame keys and analysis
  behavior are unchanged.
- Native/NumPy parity checks require successful native atom-block calls, rather
  than silently accepting the NumPy fallback as native coverage.

### Local/remote integration (PARSE-1, OPS-1, TEST-1)

- Dump readers expose `BOX BOUNDS` boundary flags. The post shell uses dump
  flags before input-script boundary settings and the surface heuristic when
  choosing MSD unwrap axes and RDF z periodicity. Fully periodic shell MSD
  results can therefore differ from the old slab-only unwrap behavior; atom-ID
  tracking and the approved golden rebaseline remain open (PHYS-1/2).
- Standalone shells clear shared readline history before loading their own
  file, alongside the 2,000-line limit and `LKPR_NO_HISTORY=1` support.
- The dependency-free runner includes both periodicity and remote history/skip
  tests; periodicity tests report missing NumPy as a skip.

### Stage 1 — unified entry point

#### Added

- `lkpr` top-level CLI (`lammpkeeper/cli.py`, `lammpkeeper/__main__.py`):
  `lkpr prep ...` and `lkpr post ...` forward arguments verbatim to the
  existing `lammps_pre` / `lammps_post` CLIs. `lkpr -h` and
  `lkpr --version` are owned by the top-level parser; subcommand flags,
  help text and exit behaviour are unchanged.
- Packaging in `pyproject.toml`: console script `lkpr`, extras
  `[prep]` / `[post]` / `[all]` / `[dev]`.

#### Changed

- `lammps_pre.cli.main` and `lammps_post.cli.main` accept an optional
  `argv` argument (default `None`, i.e. `sys.argv` as before).

### Stage 2 — shared modules, deterministic types, regression suite

#### Added

- Regression suite under `tests/` (`tests/run.py`, pytest-compatible):
  mapping, display, CLI dispatch, fair-comparison and numeric golden
  tests on the ACE reference fixture.
- End-to-end verification record against a real LAMMPS run
  (prep → LAMMPS → post) in `MIGRATION.md`.

#### Changed

- Display helpers deduplicated into `lammpkeeper/common/display.py`;
  `lammps_pre.display` and `lammps_post.display` are re-export shims
  (same objects, byte-identical rendering).
- Type ↔ element ↔ label convention deduplicated into
  `lammpkeeper/common/mapping.py` (Stage 2 Step B).
- Deterministic ACE type resolution (Stage 2 Step C):
  - prep writes the element convention into trajectories
    (`dump_modify ... element Fe Mn O`), so post no longer reverse-maps
    ACE types from atom counts for the 3-type case;
  - post `atom_types` are type-keyed in every detection rule;
  - element-only dumps are numbered by the canonical element→type map,
    not alphabetically.
- prep places the O₂ wall at a shared (force-field-independent) cutoff,
  so ReaxFF and ACE builds start from identical coordinates.

#### Fixed

- ACE reverse-map heuristic could relabel Fe_up as O under spin
  imbalance (O is the majority species in Fe₃O₄); replaced by the fixed
  ACE type order (heuristic retained only for 4+ types).

### Post-processing performance and memory (parser-streaming)

#### Added

- Streaming dump reader (`DumpReader`, `LazyFrames`): frames are parsed
  from disk on access with a bounded cache; `analyze all` shares one
  read across all analyses when the trajectory does not fit the cache.
- Optional Rust (PyO3) atom-block parser under `native/`
  (`native/build.sh`); identical results to the NumPy `loadtxt` path,
  which remains the fallback and reference. Disable with
  `LKPR_NO_NATIVE=1`.
- `load dump` options `--cache-mb N` and `--all-columns`; unified
  interactive session (`lkpr` / `lkpr shell`) to enter and switch
  between prep and post without losing state.

#### Changed

- `load dump` keeps only the columns analyses read
  (`id type element x y z q`, float64) by default; `--all-columns`
  keeps the rest. The parsed-frame cache defaults to 128 MB and is
  all-or-nothing (larger trajectories stream).
- RDF candidate pairs use a periodic KD-tree; binned histograms are
  identical to the previous brute-force path.
- First-load output-directory prompt defaults to `./lammps-post_output`
  in the working directory instead of next to the data file.
- Single version source: `lammpkeeper.VERSION` (1.2.0), read by
  `lammps_pre`, `lammps_post` and `pyproject.toml`.
- Oxidation-analysis thresholds named in `lammps_post`
  (`Q_OXIDIZED_E`, `SURFACE_OFFSET_A`, `NEAR_SURFACE_A`,
  `O2_BOND_CUTOFF_A`); values unchanged.
- Terminal boxes (banners, panels, tables) measure visible width
  (ANSI codes = 0, wide CJK = 2), so right borders align.
- Indentation unified to 4 spaces (whitespace only).

#### Fixed

- Removed unused imports in the post shell, plotting and prep
  builders/writers.

## [1.2.0] — unreleased baseline

The pre-unification `lammps-post` version number, adopted as the single
project version. No tagged release exists yet; REL-0 will create the
first tag (`docs/reproducibility.md`).
