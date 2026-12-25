# GEN-7: generic prep, architecture pass (devlog)

Branch `gen/gen-7-adr`, based on `ec244c2`. Documentation only: no code, test or
fixture changed. Decision record: `docs/adr/0006-generic-prep-registry-recipes.md`
(status `proposed`; AGENTS.md §9 says work stops here until the maintainer decides).
Labels: **measured** = read from the code or run on this checkout (ASE 3.30.0 in
`.venv`); **inferred** = read from code but not run; **guessed** = not checked.

## 1. Scope check

- GEN-7 target (BACKLOG): structure from an ASE builder, CIF or existing data file;
  optional placement of N user-given molecules in a region; FF registry entries are
  data; Fe slab + O2 becomes the `fe_oxidation` recipe.
- Done when: Fe-O recipe output byte-identical, and a non-Fe recipe (LJ argon box)
  gives a LAMMPS-valid input, checked with real LAMMPS by the maintainer.
- **HDNNP has no prep output today (measured).** `FF_PRESETS` has three keys
  (`state.py:26`: `ace`, `reaxff2010`, `reaxff2015`), `cli.py:34` offers the same three,
  and MIGRATION.md item 5 says "post's `hdnnp` detection is not a prep preset". So
  there is nothing HDNNP to compare byte for byte. The brief's "ACE/ReaxFF/HDNNP
  byte-identical" can only hold for ACE and the two ReaxFF versions. HDNNP is new
  data (open question 3 in the ADR).
- **`lammpkeeper/jobs.py` is not job-script rendering (measured).** It is the EXEC-2
  local job supervisor (`LocalJob`, `start_job`, process groups). It contains no Fe, O,
  FF, PBS or `/hpctmp` text. The job script is `templates.render_run_script`
  (`templates.py:455`). `jobs.py` is out of scope.

## 2. Measured baseline of today's output

Script run on this checkout (`.venv/bin/python`, ASE 3.30.0): `PreState` with
`nx,ny,nz = 4,4,8`, `n_o2 = 4`, other values default, `write_all` for each preset.

| preset | input | data | regions | run.sh | xyz |
|---|---|---|---|---|---|
| ace | `ace_oxidation.in` 6983 B | `lammps_ace.data` 8871 B | `regions_ace.inc` 289 B | `run.sh` 7886 B | `structure.xyz` 7396 B |
| reaxff2010 | `reaxff_oxidation.in` 4656 B | `lammps.data` 9400 B | `regions.inc` 297 B | 7887 B | 7396 B |
| reaxff2015 | `reaxff_oxidation.in` 4643 B | `lammps.data` 9400 B | `regions.inc` 297 B | 7887 B | 7396 B |

- The same run with `builders.HAS_ASE = False` gives byte-identical input, regions,
  run.sh and xyz (same SHA-256 prefixes) and a data file 9 bytes longer, because only
  the `# Builder:` line differs (measured). So a byte-identity test can freeze hashes
  of those four files without depending on the ASE version, and must normalise the
  `# Builder:` line (ASE version text) in the data file.
- Every generated file embeds `lammps-pre v{VERSION}` (`writers.py` headers,
  `templates.py:115,321`). A frozen-hash test must replace that token, or it fails at
  every version bump (inferred from the f-strings; not run).
- The three presets share the xyz hash (measured): coordinates are force-field
  independent (WALL_CUTOFF, `state.py:158`).
- No timestamp, hostname or random value is written by the renderers (inferred;
  two runs gave identical sizes).

## 3. Inventory of Fe / O / FF literals and assumptions in prep

Line numbers are for this checkout. "Domain" means it moves to
`fe_oxidation`; "registry" means it becomes FF registry data; "generic" means it can
serve any system once its inputs are explicit; "site" is GEN-6's.

### 3.1 `lammps_pre/builders.py` (399 lines)

| Lines | What | Owner after GEN-7 |
|---|---|---|
| 11-14 | optional `ase.build` imports `bcc100/bcc110/bcc111` | generic ASE source whitelists names; Fe-O recipe keeps bcc surfaces |
| 29-50 | `BuildResult`: fields `fe_positions`, `o2_positions` (Fe/O in field names), `regions`, `box` orthogonal tuple, `builder`, `geometry_signature` | generic `Structure`/`Build` with labels per atom; legacy class kept as adapter |
| 54-135 | `build_fe_slab`: Fe symbol, `a_fe`, Miller 100/110/111, even-`ny` rule for 110/111 (writer is orthogonal), manual bcc100 fallback (REV-PREP-3), bottom shifted to z=0 | domain (`fe_oxidation`) |
| 138-150 | `_detect_layers(z, tol=0.3)` | domain (slab concept); function itself is generic |
| 156-230 | `compute_regions`: four-zone slab model (fixed, lower NVT, NVE, upper NVT), midpoints between layers, `z_wall_lower = z_nve_top + rc + 0.9` (line 209), `rc = state.wall_cutoff` (line 184) | domain |
| 237-324 | `place_o2`: seeded `default_rng(seed)` (268), centers first then axes, x/y minimum image only, trial cap `1000*n` (277), bond/min separation checks, REV-PREP-6 endpoint check against `z_wall_lower` | placement algorithm generic; band `z_wall_lower+1 .. +vacuum-2` and the wall check domain |
| 327-399 | `build_all`: slab -> regions -> O2 -> box, `zhi = max(O z) + 5.0` (378) or `z_wall_lower + vacuum` (380); progress text says "Fe", "O2" | domain recipe `build` |

Already generic (measured by reading): the RNG order, the periodic-x/y distance test
and the cap logic in `place_o2`; `_detect_layers`; the stale-build signature idea
(`state.geometry_signature`, `state.py:200`).

### 3.2 `lammps_pre/state.py` (442 lines)

| Lines | What | Owner |
|---|---|---|
| 17 | `ACE_ELEMENTS = element_order('ace')` -> `Fe Mn O` | registry (`slot` per type) |
| 26-155 | `FF_PRESETS`: per FF: label, reference, `unit_system`, `atom_style`, `pair_style`, `potential_file`, `pair_coeff`, `dt` (native) + `dt_display_fs`, `T_damp` + display, `rc`, `atom_types`, `masses`, `has_spin`, `has_qeq`, `thermo_*`, `dump_*`, `eq_ps/ox_ps/spin_ps`, `min_*`, `ncpus/memory_gb/walltime_hr/nproc_x/nproc_y` | split three ways: FF facts -> registry; protocol defaults (`eq/ox/spin`, `min_*`, intervals, thermo fields with `c_o_z_min`) -> recipe; HPC defaults -> stay beside the entry as `site_defaults` until GEN-6 |
| 158 | `WALL_CUTOFF = max(rc over presets)` = 7.0 | domain (fair-comparison rule of the Fe-O study) |
| 166-190 | `PreState` docstring/`_GEOMETRY_FIELDS`: surface, nx, ny, nz, a_fe, n_o2, o2_bond, o2_separation, vacuum, seed, layer counts | domain parameters; `PreState` stays the `fe_oxidation` parameter holder |
| 212-275 | `reset`: defaults `surface '100'`, 10x10x20, `n_o2 = 40`, `vacuum 35.0`, `seed 42`, `boundary 'p p f'` (244), default FF `reaxff2010` (275), HPC defaults `queue 'colo-chmlu'` (259), modules `gcc/9.2.0 openmpi/4.1.2` (263), `lammps_bin ${HOME}/local/lammps/bin/lmp` (264) | domain defaults; HPC lines are site (GEN-6) |
| 278-292 | `set_ff`: lowercases, looks up `FF_PRESETS`, shares the dict (no copy) | registry lookup |
| 299-336 | accessors `unit_system`, `atom_style`, `rc`, `dt_display_fs`, `has_spin`, `has_qeq` | registry fields; `has_spin`/`has_qeq` become `family` checks inside the recipe, not generic |
| 338-428 | `get_*` resolvers (preset default unless overridden); `get_processor_grid` (ACE grid 6x8); `get_job_name` uses `ff_short = {'ace','rx2010','rx2015'}` (426) | resolvers generic; `ff_short` -> registry `short_name` |
| 430-442 | `ps_to_steps`: `metal` divides by dt (ps), anything else assumes fs | generic with explicit unit check: raise for `lj` and other styles (AGENTS §6) |

### 3.3 `lammps_pre/templates.py` (714 lines)

| Lines | What | Owner |
|---|---|---|
| 24-53 | `check_boundary`: x,y must be `p`, z non-periodic (REV-PREP-2) | domain rule for the slab+wall recipe; generic recipes take any valid boundary |
| 56-81 | `render_input_script`: `if ff == 'ace'` ... `elif ff in ('reaxff2010','reaxff2015')` ... else raise | recipe dispatch on registry `family` |
| 84-296 | `_render_ace`: literals `units metal` (159), `atom_style atomic` (160), `set type 1 type/fraction 2 1.0 12345` (166), `group g_fe type 1 2` (184), `group g_o type 3` (185), `set group g_fe_mobile type/fraction 1 0.5 48271` (197), `atom/swap ... types 1 2` (208), wall fixes on `g_o` (200-201), `c_o_z*` computes (213-215), `dump_modify ... element {elements}` (227), spin stage 0, header text "Fe Slab + O2 Oxidation — ACE" (115), type-mapping comment (121-124) | domain protocol; types/groups derived from the species map instead of digits |
| 299-452 | `_render_reaxff`: `units real` (354), `atom_style charge` (355), `pair_coeff * * ${ffield} Fe O` (361: preset `pair_coeff` is not used here), `ffield` variable plus `if "${FF} == 2015"` (347-349), `qeq/reaxff 10 0.0 10.0 1.0e-6 reaxff` (363), `g_fe type 1` / `g_o type 2` (377-378), `T_damp equal 100.0*${dt}` (340: preset `T_damp` not used here) | domain protocol; FF data from registry |
| 455-710 | `render_run_script`: PBS header (516-521), `module load` (547), OMPI/PATH/LD_LIBRARY_PATH under `/app1/centos7/gnu/gcc-9.2.0` (548-553), `tdir=${LKPR_SCRATCH:-/hpctmp/$USER/$JOBID}` (569), `required_files` incl. `ff['potential_file']` (498), `lammps_vars` if-chain on FF name (503-510) | PBS/NUS/module/scratch lines: **site, GEN-6**. Run logic (staging, mpirun, signals, copyback): generic already (no Fe/O text). `required_files` and `lammps_vars`: registry + recipe |

Measured asymmetries that the byte-identity tests must preserve: ReaxFF's input
ignores the preset `pair_coeff` and `T_damp`; ACE's input uses both.

### 3.4 `lammps_pre/writers.py` (271 lines)

| Lines | What | Owner |
|---|---|---|
| 32-122 | `write_data_file`: header lines with `Surface: Fe(...)`, `Slab: nx x ny x nz layers (fixed/NVT/NVE)`, `# Builder:` (REV-PREP-3), `# Atoms: n Fe + n O` (64-77); `atom_style` branch `charge` vs `atomic` (95-113); ACE `o_type = 3` (112); Fe always type 1 (ACE note, 108); `Masses` with `# label` comments (88-92) | generic writer for `atomic`/`charge` driven by registry types; Fe-O header lines from the recipe |
| 125-153 | `write_regions_inc`: four z variables, header names `Surface: Fe(...)` | domain |
| 156-182 | `write_xyz`: `Fe ...` then `O  ...` (173,175), title "Fe slab + N O2" (170) | generic with per-atom labels; Fe-O title from the recipe |
| 185-207 | `get_filenames`: `if ff_name == 'ace'` -> `lammps_ace.data`, `regions_ace.inc`, `ace_oxidation.in`; else `lammps.data`, `regions.inc`, `reaxff_oxidation.in` | recipe `filenames` |
| 210-271 | `write_input_script`, `write_run_script` (chmod 755), `write_all` (validate first, then five files) | generic skeleton |

### 3.5 `shell.py`, `cli.py`, `__init__.py`

- `cli.py:34` `--ff` `choices=['ace','reaxff2010','reaxff2015']` (hardcoded FF names);
  `--o2`, `--slab`, `--surface` (36-39) are Fe-O parameters; `--matrix temps= o2=`
  (shell `do_matrix`, 832-923) iterates O2 counts and temperatures.
- `shell.py:129-340` `do_set`: keys `ff, slab, surface, o2, vacuum, lattice, a_fe,
  fixed_layers, nvt_layers, wall`; `set ff` lists `FF_PRESETS` (153, 204, completion 383);
  `shell.py:394-440` `do_load` is a header inspector, not a structure import, and
  prints "ReaxFF"/"ACE" hints from `atom_style` and type count (435-440);
  `shell.py:619-640` `_show_ff`, 640-692 `_show_regions` (Fe-O zone table);
  `shell.py:982` help text lists the three FF names.
- `__init__.py:25-28` constants `A_FE_BCC`, `O2_BOND_LENGTH`, `MASS_FE`, `MASS_O`
  (`MASS_FE`/`MASS_O` have no importer outside `__init__.py`; presets repeat 55.845 and
  15.999 — inferred by grep).
- `lammpkeeper/cli.py:100` and `lammpkeeper/shell.py:125` import prep lazily, so the
  recipe selector can live in `lammps_pre` first.

### 3.6 `lammpkeeper/common/mapping.py` (146 lines)

- `FORCE_FIELDS` (line 31) holds `ace`, `reaxff`, `hdnnp`: type -> (slot element,
  label). This is the post-side preset table and the source of `ACE_ELEMENTS`. It is
  family-keyed (`reaxff`), not version-keyed. AGENTS.md §8 treats a change of this
  convention as a human gate, so GEN-7 only adds a consistency test and does not edit
  it (ADR-0006 decision (a)).
- `_SPECIES_GROUPS = {"ace": {"Fe": {1, 2}}}` (line 71) is the ACE spin group; the
  registry carries the same group as data.

### 3.7 What is generic already

- Run-logic part of the job script (scratch claim, staging, signals, copyback).
- `ps_to_steps`'s `metal` branch, the resolver pattern `get_*` (override else default).
- Placement: RNG order, MIC on periodic axes, trial cap.
- `SpeciesMap`, `Box` (`lammpkeeper/io/box.py`) and `RunMetadata` exist and are not yet
  used by prep (measured: no import of them in `lammps_pre/`).
- Post side: `lammps_post.references.parse_cif` (CIF reader, returns
  `{'name','cell','atoms'}`; it accepts `cod:<id>` and downloads, so prep must not use
  that form), `lammps_post.parsers.read_data_file` / `_parse_data_file(collect_species=True)`
  (data reader with `Masses` label comments, ADR-0002), `parse_input` (input reader).

## 4. What changed in prep in REV-PREP-2/3/6/9/10 (2026-12-18) and what it means here

These rows changed generated structures or scripts, so a byte-identity baseline taken
before them would be wrong. The baseline in section 2 is on a tree that already
includes them (decisions.tsv rows 31, 32, 45, 46, 47).

- REV-PREP-2: `check_boundary` rejects anything but `p p <non-p>`. Recipe `fe_oxidation`
  keeps it; generic recipes must not inherit it.
- REV-PREP-3: manual bcc100 = ASE layout; data header `# Builder: ... | seed ... | O2
  bond ..., separation ..., vacuum ...`. Registry/placement records follow this style.
- REV-PREP-6: `place_o2` raises when an O is at or below `z_wall_lower`. Stays in the
  recipe (it depends on the wall).
- REV-PREP-9/10: job script staging skip (`cmp -s`), TERM/INT traps, restart files every
  `RESTART_INTERVAL_PS = 10`; both input templates write alternating restarts. The run
  script text above line 516 is site text; the rest is run logic and must stay byte-
  identical.

## 5. Target modules and what each owns

```
lammpkeeper/forcefields/   registry loader, schema validation, built-in JSON entries
lammpkeeper/prep/          Structure value object, structure sources (ase, cif, data),
                           placement, generic data/xyz writers, recipe interface,
                           optional manifest writer, generic_md recipe
lammpkeeper/domains/fe_oxidation/   slab builder, regions, wall/O2 band, ACE and ReaxFF
                           protocol renderers, Fe-O filenames and headers
lammps_pre/                shims: PreState, FF_PRESETS (derived view), build_all,
                           render_*, writers re-export the new code until GEN-9
```
`sites/` is not created in GEN-7. `lammpkeeper/domains/` and `lammpkeeper/forcefields/`
do not exist yet (measured: `ls lammpkeeper` shows `common core io` only); GEN-4 will
also create `domains/fe_oxidation/` for analysis code, so the two items must share
the package marker file and avoid editing each other's modules.

## 6. Strangler plan

Each step is its own branch `gen/gen-7-sN-<slug>`, its own commit series and PR
(AGENTS.md §2). "BI" = the byte-identity test of step S0 must still pass unchanged.
The sizes and hashes in section 2 are examples; the test freezes its own values.

| Step | Change | Proof | Gate |
|---|---|---|---|
| S0 | Add `tests/test_prep_baseline.py`: for `ace`, `reaxff2010`, `reaxff2015` render input, run.sh, regions, xyz and data (state 4x4x8, 4 O2, plus a second state with `boundary 'p p fs'`, `ncpus 12`, `ox_time 0.5`, `temperature 800`) and compare SHA-256 against hashes frozen in the test file after normalising `v{VERSION}` and the `# Builder:` line. Also freeze `FF_PRESETS` as a literal dict copy and the `get_filenames` and `get_job_name` results. No production change. | passes on `ec244c2`; fails if any generated byte changes | none (a new test; values come from today's code, not edited expectations) |
| S1 | Add `lammpkeeper/forcefields/` (loader, validation, `importlib.resources` built-ins `ace_feo`, `reaxff2010`, `reaxff2015`), not yet used by prep. Add the package and its data to `pyproject.toml`. | schema tests (every error in ADR section (a)); built-in entries equal `FF_PRESETS` field by field after the documented mapping; slots/labels equal `mapping.FORCE_FIELDS`; no-shadowing test | ADR-0006 accepted; package list change is in the accepted ADR-0001 layout |
| S2 | `FF_PRESETS` and `PreState.set_ff` read the registry; `FF_PRESETS` stays as a derived view with the old dict shape. | BI; frozen-dict equality from S0 | none if BI holds |
| S3 | `templates.py` and `writers.py` take units, atom_style, pair/pair_coeff lines, element order, type digits (`g_fe type 1 2`, `g_o type 3`, `set type 1 ...`, `o_type = 3`), masses and potential file names from the registry entry. Remaining literal: protocol text. | BI plus a test that renders with a registry entry whose type labels are made-up (`A`, `B`) and checks no `Fe`/`O` tokens remain in the FF part of the output | none if BI holds |
| S4 | Add `lammpkeeper/prep/structure.py` (`Structure`, ASE/data/CIF sources) and `placement.py`; `place_o2` calls `place_molecules` with the legacy diatomic path. | BI; coordinates of `place_o2` equal old results for 6 seeds and 3 vacuum values (old function kept in the test as oracle until S9); placement property tests with species `A2`, `X3` (no overlaps, inside region, failure raises, seed reproducible); CIF/data/ASE source tests with a made-up label | none for Fe-O; the new sources are additive |
| S5 | Add the recipe interface and move the Fe-O code to `lammpkeeper/domains/fe_oxidation/` (slab, regions, protocols, filenames, headers); `lammps_pre.builders/templates/state/writers` re-export. | BI; `tests/test_builder_parity`, `test_fair_comparison`, `test_o2_endpoints`, `test_boundary_protocol` pass unmodified; legacy import test | module layout (AGENTS §8): inside the ADR-0001 layout, approved with ADR-0006 |
| S6 | Registry-driven CLI: `--ff` accepts any registry name (built-ins plus `--ff-file`), `--recipe` (default `fe_oxidation`), `--config FILE`; shell `set recipe`, `config`, `show recipe`; `get_filenames`, `ff_short`, `lammps_vars` come from registry/recipe. No flag renamed or removed. | BI via CLI (`python -m lammps_pre --ff ace --write DIR` output equals S0); `test_cli_flags`, `test_lkpr_cli` unchanged | renaming/removal gate not crossed (additive); CHANGELOG entry required (AGENTS §5) |
| S7 | Optional manifest `lkpr-run.json` writer behind `--manifest` (off by default); records recipe, species groups, placement, builder, seed, hashes of generated files. | default output file set unchanged (BI); with the flag, the manifest loads in post through the existing `load manifest` and a hash mismatch warns | new generated file (additive, off by default): ask in the same approval as the ADR |
| S8 | `generic_md` recipe (structure from source, optional placement, registry FF, minimize + NVT/NVE protocol in steps), docs example `docs/examples/forcefields/lj_argon.json` and `argon_box.json`; test renders the argon input and checks it with the existing input parser (`parse_input`) and a structural LAMMPS-command check (units, atom_style, read_data, pair_style/pair_coeff arity, `run` N). | BI; static checks only | **new generated LAMMPS input beyond safety fixes (AGENTS §8)** and **real-LAMMPS check by the maintainer** (Done when). Not marked done until the maintainer reports the run on dirac or planck |
| S9 | Delete the old duplicated code paths (the oracle `place_o2` copy in tests stays frozen as numbers), shims remain. | BI; full verifier on dirac/planck (`LKPR_SLOW=1`, layer 3) | deleting files (AGENTS §8) needs approval; not before maintainer confirms S8 |

Order is strict: S0 first (nothing is proven without it), S1 and S4 can proceed in
parallel branches after S0 because neither routes callers.

HDNNP: no step claims byte identity for it. After the maintainer supplies a reference
input (question 3), an extra step adds `hdnnp.json`, a protocol renderer for family
`hdnnp` in the Fe-O recipe and its own test.

## 7. Steps that cannot be finished without the maintainer

- Before anything lands: acceptance of ADR-0006 (§8 first bullet), including the new
  packages and the open questions in the ADR.
- S8: real LAMMPS run of the argon input (expected cost: a few thousand atoms or fewer,
  1000-5000 steps, seconds on one core, planck/dirac, `lmp -in in.argon`).
- S7 default (manifest off or on), S9 deletions.
- HDNNP reference input.

## 8. Risks recorded

- Float repr: registry `timestep_fs` 0.25 must render the native `0.00025` (metal, ps)
  exactly as today (`state.py:36`). `0.25/1000` is checked in S1; if any entry's
  conversion differs from the literal in the last bit, the schema's optional
  `timestep_native` string is used for that entry (ADR (a)).
- The 4 O2 / 4x4x8 sample is small. S0 also covers a bigger state (10x10x20, 40 O2) for
  the data and xyz files only.
- GEN-4 and GEN-7 both touch `domains/fe_oxidation/`; sequence the first one that lands.
- `lammps_post.references.parse_cif` lives in the post package; prep importing it is a
  layering debt for GEN-9, recorded rather than moved (moving is outside GEN-7).

## 9. Implementation log

### S0: freeze today's prep output (branch `gen/gen-7-s0-baseline`)

Based on `fix/rev-prep-17-seeds-from-seed` (ACE seeds as derived variables), so the
frozen ACE input already contains the REV-PREP-17 seed variables. Test-only step: no
production code, fixture or golden changed; no CHANGELOG entry.

Frozen in `tests/test_prep_baseline.py` (helper `tests/_prep_baseline.py`):

- 36 SHA-256 literals: presets `ace`, `reaxff2010`, `reaxff2015` times case A
  (4x4x8, 4 O2, defaults: input, run.sh, regions, xyz, data), case B (same geometry,
  `boundary 'p p fs'`, `ncpus 12`, `ox_ps 0.5`, `temperature 800`: all five files) and
  case C (10x10x20, 40 O2: xyz and data only). The oxidation-time attribute is `ox_ps`
  (there is no `ox_time`).
- `FF_PRESETS` as a literal dict (equality per preset and as a whole), the
  `get_filenames` result per preset and `get_job_name` per preset for cases A and B.
- Files are rendered with `write_all` into a temporary directory and read back from
  disk; run.sh must be mode 0o755 and the other four files must carry no execute bit
  (their exact mode depends on the umask and is not frozen).
- Normalisation: `lammps-pre v<VERSION>` becomes a placeholder; in the data file only
  the builder name before the first `|` of the `# Builder:` line is replaced, so seed,
  O2 bond, separation and vacuum stay under the hash.

Measured sizes in bytes (A; B differs by 0 to 1 byte in the input; C in brackets):

| preset | input | run.sh | regions | xyz | data |
|---|---|---|---|---|---|
| ace | 7370 | 7886 | 289 | 7396 (112374) | 8871 (129407) |
| reaxff2010 | 4656 | 7887 | 297 | 7396 (112374) | 9400 (137712) |
| reaxff2015 | 4643 | 7887 | 297 | 7396 (112374) | 9400 (137712) |

The ACE input is 7370 B here against 6983 B in section 2 because the seed variables
of REV-PREP-17 are now part of it.

No-ASE path: with `builders.HAS_ASE = False` all 36 normalised hashes are identical to
the ASE run (test `test_prep_output_hashes_without_ase`); only the raw data file is 9
bytes longer (ACE case A 8880 against 8871). Two runs, each in a fresh HOME and a fresh
temporary directory, gave the same hashes. Later steps reuse the set with
`_prep_baseline.render(preset, case)` (returns role -> name, normalised sha256, raw
size, mode) or `render_all()`, and must keep this test unchanged.

### REV-PREP-18 rebaseline of the ACE input hashes (branch `fix/rev-prep-18-dump-junction`)

The ACE input hashes of S0 (`ace` cases A and B, role `input`) were rebaselined by
REV-PREP-18 (AUDIT D-10). The stage 3b dump line gained
`delay $(step+(step%500==0))` because the stage 3a dump already wrote the junction
timestep and the stage 3b dump wrote it again (a default ACE run had one repeated frame
when its stage 1 minimization ended on a multiple of the 3b interval, see
`docs/agent/REV-PREP-18.md`). Case A: `9055645b...f783` (7370 B) became `44449958...28c4d9` (7398 B); case B:
`85a69c6a...ecaff` (7371 B) became `63c0fc86...834cc` (7399 B); both grow by 28 bytes.
The other 34 hashes did not change, and the ReaxFF inputs are untouched. Full values
and the physical reason are in `docs/agent/REV-PREP-18.md` and in the commit
`test(golden): rebaseline prep_baseline ACE input hashes`.

### S1: force-field registry package (branch `gen/gen-7-s1-registry`)

Based on `gen/gen-7-s0-baseline` (`e0c0779`). New code is not used by prep, post or
the CLI, so BI is unaffected by construction (still run, see the commit message).

Package `lammpkeeper/forcefields/`:

- `schema.py`: field tables, `ForceFieldError(ValueError)` and `validate(data, source)`.
  Every message starts with `<file>: <field>: ...`. Checked: unknown keys (also inside
  `types`, `output`, `thermostat_damping`, `protocol_defaults`, `minimize`,
  `site_defaults`), missing keys, `schema_version`, name/alias/short_name patterns,
  `family`, `units`, `atom_style` (anything but `atomic` and `charge` is "not supported
  by prep yet"), type ids 1..n, mass field versus units, positive finite numbers,
  `charge_e` versus `atomic`, groups through `SpeciesMap.from_atom_types`,
  `element_labels` targets, relative potential paths without `..`, placeholders
  (`@slots@`, `@ntypes@`, `@files.<key>@`, `@@`), empty `pair_style`, `extra_lines`
  sections, exactly one of `timestep_fs` and `timestep_native`.
- `registry.py`: `ForceField` (validated, copy-on-read accessors), `Registry`,
  `builtin_registry()`, `build_registry(ff_files=(), directories=None, environ=None)`,
  `get`, `names`, `describe`, `load_file`, `load_text`, `env_directories`,
  `canonical_json`. Built-ins are read with `importlib.resources.files(...)`.
- `builtin/ace_feo.json`, `reaxff2010.json`, `reaxff2015.json`: today's `FF_PRESETS`
  facts. Mapping used by the S1 test and to be used by the S2 view:

| FF_PRESETS key | registry source |
|---|---|
| `label`, `reference` | `label`, `reference` |
| `unit_system`, `atom_style`, `pair_style`, `rc` | `units`, `atom_style`, `pair_style`, `cutoff_angstrom` |
| `potential_file` | `potential_files.main.name` |
| `pair_coeff` | `pair_coeff_lines()[0]` (placeholders resolved) |
| `dt`, `dt_display_fs` | `timestep_native()`, `timestep_fs` |
| `T_damp`, `T_damp_display_fs` | `damping_native()`, `thermostat_damping.fs` |
| `atom_types`, `masses` | `type_labels()`, `masses()` |
| `has_spin`, `has_qeq` | `family == 'ace'`, `family == 'reaxff'` |
| `dump_fields` | `output.dump_fields` |
| `thermo_fields`, `thermo_interval`, `dump_interval`, `eq_ps`, `ox_ps`, `spin_ps` | `protocol_defaults.<same>` |
| `min_etol`, `min_ftol`, `min_maxiter`, `min_maxeval` | `protocol_defaults.minimize.etol/ftol/maxiter/maxeval` |
| `ncpus`, `memory_gb`, `walltime_hr`, `nproc_x`, `nproc_y` | `site_defaults.<same>`; a missing key is `None` |

Other entry methods for S3 and later: `slots()`, `group_type_ids(symbol)` (a group or
label named `symbol`, else the `element_labels` target), `type_of_element(symbol)`
(single type of the `element_labels` target or of a label equal to the symbol),
`species_map()`, `charges_e()`, `extra_lines`, `potential_files`, `sha256()`.

Measured: `0.25/1000 == 0.00025` and `100.0/1000 == 0.1` exactly, so no entry needs
`timestep_native`; the ReaxFF damping is 25.0 fs (100 dt, display value). The ADR's argon
example has no `reference` and no `output`, so both are optional (decisions.tsv).
Shipping proof: a wheel built with the system setuptools 78.1.1 lists
`lammpkeeper/forcefields/builtin/*.json`; the unzipped wheel on `sys.path` with
`python -I` finds the entries and gives the same hash as the tree
(`f7e3f1556330...` for `ace`); the test also copies the tree to a temporary directory,
loads from there, then deletes `builtin/` and expects `ForceFieldError`.

### S2: FF_PRESETS and set_ff read the registry (branch `gen/gen-7-s2-presets-view`)

Based on S1. `lammps_pre/state.py` no longer holds the preset literal:
`FF_ENTRIES = {name: builtin_registry().get(name)}` and `FF_PRESETS = {name:
_preset_from_entry(entry)}` for `LEGACY_PRESET_NAMES = ('ace', 'reaxff2010',
'reaxff2015')`, in the old key order and with the old value types (the frozen literal
in `test_prep_baseline` still passes unchanged, including `type(...)` checks in the new
test). The mapping is the table in the S1 entry above.

What callers rely on (grep of `lammps_pre`, `lammpkeeper`, `tests`): reads only.
`PreState.ff` is the shared preset dict; `shell.py` and `writers.py` read keys;
`test_species_session` and `test_prep_masses` read `FF_PRESETS[...]`; nobody mutates
a preset or compares identity, but identity is kept anyway (`state.ff is FF_PRESETS[n]`,
shared by all states), because the old docstring promised it. `set_ff` also stores the
registry entry (`state.ff_entry`, `FF_ENTRIES`) for S3. The old `set_ff` docstring is
removed with the lines it described; its content was: "Select a case-insensitive preset
without changing geometry or overrides. Return False for unknown names without changing
the active preset. The selected dictionary is shared with FF_PRESETS rather than
deep-copied." Comments removed together with the replaced literal: (1) "This is the
current Fe/O protocol table, including site resource defaults. Masses are amu for both
supported unit styles. ACE's type-2 Mn potential slot is a second Fe spin state (same
mass), while charge-style presets use Fe/O." (2) `dt` 0.00025 is ps (metal) = 0.25 fs;
ReaxFF `dt` 0.25 and `T_damp` 25.0 are fs (T_damp = 100 dt); ACE `T_damp` 0.1 is ps =
100 fs. (3) "'element' makes the trajectory self-describing: paired with `dump_modify ...
element Fe Mn O` it records the spin convention in the file itself, so post reads the
types back deterministically instead of inferring them from atom counts." (4) group
headers "Simulation time defaults (ps)", "Minimization", "HPC defaults". All of this now
lives in the entries' `reference`/ADR text and the schema, not in code.

`set_ff` accepts only the three legacy keys: `set_ff('ace_feo')` is False as before,
because the templates still dispatch on the legacy key (S6 widens `--ff`). The module
constant `ACE_ELEMENTS` stays (unused by this module now; kept for importers).
Checks: BI unchanged and passing; see the commit message for the module run.

### S3: templates and writers read the registry entry (branch `gen/gen-7-s3-templates-registry`)

Based on S2. `lammps_pre/templates.py` and `writers.py` take these from
`state.ff_entry` instead of literals or preset strings:

| Output text | Source |
|---|---|
| `units`, `atom_style` | `entry.units`, `entry.atom_style` |
| `pair_style`, `pair_coeff` lines (ACE) | `entry.pair_style`, `entry.pair_coeff_lines()` |
| `pair_coeff * * ${ffield} <slots>` (ReaxFF) | `entry.slots()` |
| `dump_modify ... element <slots>` | `entry.slots()` when `output.dump_element` |
| `group g_fe type ...`, `group g_o type ...` | `entry.role_type_ids('Fe')`, `entry.type_of_element('O')` |
| ACE `set type U type/fraction D`, `type/fraction U 0.5`, `atom/swap types U D`, header type mapping | up/down from `type_of_element('Fe')` and the rest of the Fe group |
| data file: type column, charge column, Masses, `N atom types` | `type_of_element`, `charges_e()`, `masses()`, `type_labels()` |
| QEq fix line | `extra_lines.after_pair` |
| ReaxFF `ffield` variable and its 2015 switch | `potential_files.main` of the entries `reaxff2010` and `reaxff2015` |
| `dt`, `T_damp` (ACE), reference text | `timestep_native()`, `thermostat_damping.expr`, `reference` |
| run script: required files, `-var` options, job name | `potential_files`, family and alternate version, `short_name` |

`PreState.set_ff_entry(entry)` installs any entry (name, derived preset dict, entry);
`set_ff` still accepts only the legacy keys. Dispatch is on `entry.family`.

Literals that remain, all protocol text: the stage layout, group names `g_fe`/`g_o`,
walls and diagnostics, the header words "Fe Slab + O2 Oxidation", the recipe's element
symbols `Fe` and `O` (the roles it asks the entry to bind through `element_labels` or
equal labels), the xyz writer's Fe/O symbols, `T_damp equal 100.0*${dt}` and
`pair_coeff * * ${ffield}` in the ReaxFF input, and the thermo/dump/minimize values
read from `state.ff`. The old inline comments in `write_data_file` ("O is type 3 in
ACE", "All Fe start as type 1 (Fe_up); spin assignment is done in input script",
"atom_style atomic (ACE)") and in `_render_reaxff` ("Determine FF version number for
label"), plus the `_render_ace` comment on the element order ("Same element order as
pair_coeff, straight from the shared mapping. Written into every dump so the
Fe_up/Fe_down/O convention travels with the file") were removed with the lines they
described; the first two facts now live in the entries (`element_labels`, ACE types).

S5/S6 notes: the Fe-O recipe asks `type_of_element('Fe')`, `type_of_element('O')`,
`role_type_ids('Fe')`; an entry for another recipe needs its own roles. The
non-alternate ReaxFF path (a reaxff-family entry with another name) renders without a
`FF` variable; S6 may widen that. `get_filenames`, `get_job_name` and the run-script
`-var` chain no longer compare names (planned for S6 in section 6).

Byte identity: `test_prep_baseline` passes unchanged after the edit (all 36 hashes, the
no-ASE run, the frozen presets, file names and job names). New tests render ReaxFF-like
and ACE-like entries with labels `A`, `B` (and `A_up`, `A_down`), also with the type
ids permuted, and check that no `Fe`/`O` token appears on any non-comment, non-`print`
line of the input and in the Masses and Atoms sections of the data file; a mutation
check (hard-coding `fe_type = 1` and `g_o type 2`) made two of them fail.

Legacy-shaped states: `test_prep_masses` and `test_species_session` hand
`write_data_file` a `SimpleNamespace` with only `ff=FF_PRESETS[...]`. The first S3 run
failed on them (`no attribute 'ff_entry'`); `state.entry_of(state)` now resolves the
entry from `ff_entry` or from the built-in preset the dictionary belongs to, and
`family_of` returns None otherwise (old fallback names, old "No template" error). Those
two tests are unchanged.

### S4: structure sources and molecule placement (branch `gen/gen-7-s4-structure-placement`)

Based on `gen/gen-7-s0-baseline` (e0c0779). Additive package `lammpkeeper/prep/` plus one routing change: `lammps_pre.builders.place_o2` calls `place_molecules`. BI (`test_prep_baseline`) passes unchanged.

Code:

- `lammpkeeper/prep/structure.py`: `Structure` (frozen, `eq=False`, read-only float64 positions copy, labels without whitespace, `Box` with resolved pbc, orthogonal only), `StructureError` (a `ValueError`), `AseSource`, `CifSource`, `DataFileSource` as in ADR-0006 (b). `AseSource` resolves the builder through an explicit name table; `kwargs` are checked to be JSON values; `bulk` is repeated with `.repeat(size)`, the surface builders get `size=`. `CifSource` imports `parse_cif` inside `load`; `cod:` raises; cell off-diagonals up to 1e-9 of the largest edge are treated as zero (the cosine of 90 degrees is not exactly 0 in `parse_cif`'s cell); anything larger raises "triclinic", an upper-triangular part raises "not lower-triangular". `DataFileSource` scans section headers itself to name the ignored ones and to read the `Atoms # style` comment (only `atomic`, `charge`); labels per type: explicit entry, else Masses comment, else error listing the types; an explicit label that differs from a Masses comment warns.
- `lammpkeeper/prep/placement.py`: `place_molecules(request, box, existing=None)` with the draw order of ADR (c). The orthogonal minimum image is applied on axes with `box.pbc` true, using Python `round` as the old code did (this keeps bit identity on half-integer ties). `np.random.default_rng` is looked up as a module attribute at call time because `test_audit_prep` patches `builders.np.random.default_rng`. A diatomic with `orientation='fixed'` lies along +z. An explicit template is rotated by Rz(phi) Ry(theta) Rz(spin), which takes template z to d. `clearance` is checked after placement and raises (no retries, so the RNG order is untouched). Seed must be an int >= 0.
- `lammps_pre/builders.py`: `place_o2` keeps count, vacuum, band, bond and separation checks and the REV-PREP-6 wall check; it builds a `Box((0, 0, min(0, z_lo)), (Lx, Ly, z_hi), pbc=(True, True, False))`. A `PlacementError` gets `; increase vacuum or reduce count/separation` appended.
- Comments removed from `place_o2` because the lines they sat on were replaced: "This is a center-to-center exclusion, not an O-atom pair cutoff. Sample all centers before axes so orientation draws cannot alter center acceptance." and "Uniform solid angle: cos(theta), not theta, must be uniform." (the second now describes `place_molecules`: `cos_theta` is drawn uniform on [-1, 1]).

Tests (all in `tests/run.py`): `test_prep_o2_oracle` (5), `test_prep_placement` (12), `test_prep_structure` (16). The oracle is `tests/_o2_place_oracle.py`, the old `place_o2` without comments and docstring; it stays frozen until S9. The 18 comparisons (6 seeds x vacuum 12, 25, 60 on a 37.3 x 29.1 cell) compare bytes. The made-up labels are `A`, `B`, `X`, `Y`, `A2`, `X3` (ASE has no symbol `A`, so ASE tests use ASE's dummy symbol `X`).

For S5: `lammps_pre.builders` now imports `lammpkeeper.io.box` and `lammpkeeper.prep.placement` at module top; keep these imports when the code moves to `domains/fe_oxidation`. `pyproject.toml` lists `lammpkeeper.prep` explicitly.

### S5: recipe interface and the Fe-O recipe in `domains/fe_oxidation` (branch `gen/gen-7-s5-fe-oxidation-recipe`)

Based on S4 (`dfcceb2`). Moves (details and reasons in decisions.tsv):

| Old | New |
|---|---|
| `lammps_pre/builders.py` | `lammpkeeper/domains/fe_oxidation/prep_builders.py` (slab, regions, O2 band, `build_all`, S4 imports kept at the top) |
| `lammps_pre/state.py` | `.../prep_state.py` (`PreState`, `FF_PRESETS`, `FF_ENTRIES`, `entry_of`) |
| `lammps_pre/writers.py` | `.../prep_writers.py` (data, regions, xyz, `filenames_for_family`, `get_filenames`) |
| `lammps_pre/templates.py` | `.../prep_templates.py` (ACE and ReaxFF renderers, `check_boundary`, run script) |
| new | `.../prep_recipe.py` (`FeOxidationRecipe`, registered as `fe_oxidation`) and `lammpkeeper/prep/recipe.py` (interface, registry, `UnsupportedForceField`) |

The old module paths are one-line shims: `sys.modules[__name__] = <moved module>`. Every
test that patches a `lammps_pre` module attribute was checked (grep of `patch`,
`monkeypatch`, attribute assignment): only `builders.HAS_ASE` (patch.object in
`test_builder_parity`, assignment in `test_prep_baseline`) and `builders.np.random.default_rng`
(`test_audit_prep`) exist, and both reach the moved code because the legacy name is the
same module object. `placement.py` still looks up `np.random.default_rng` at call time and
keeps Python `round` (S4 notes). The S4 imports (`lammpkeeper.io.box`,
`lammpkeeper.prep.placement`) stay at the top of `prep_builders.py`.

Layering debt kept on purpose: the moved modules still import `lammps_pre.display`
and the constants `A_FE_BCC`, `O2_BOND_LENGTH` from `lammps_pre/__init__.py`
(`VERSION` now comes from `lammpkeeper`); GEN-9 moves them. The package docstring in
`lammps_pre/__init__.py` still lists the four files as modules; it was not touched
(editing a line of a docstring would remove it). Old path references in older
devlogs, `docs/agent/*.md` and `.cursor/rules/hpc-job-scripts.mdc` are historical.

Comments: all Python comments and docstrings of the four moved files were removed and
are kept in `docs/agent/GEN-7-moved-comments.md`.

Proof: BI (`test_prep_baseline`) unchanged and passing; `test_builder_parity`,
`test_fair_comparison`, `test_o2_endpoints`, `test_boundary_protocol`,
`test_prep_o2_oracle`, `test_prep_placement`, `test_prep_structure`, `test_ace_seeds`,
`test_audit_prep`, `test_prep_audit_p3`, `test_prep_masses`, `test_species_session`,
`test_history`, `test_copyback_safety`, `test_lkpr_cli`, `test_exclusive_claim`,
`test_job_signals`, `test_input_math`, `test_session_metadata`, `test_display`,
`test_cli_flags`, `test_job_script_safety` pass unmodified. New `test_prep_recipe` (8):
legacy import forms in both import orders (subprocess), patch points, registry,
`UnsupportedForceField` for families `generic` and `hdnnp`, recipe output equal to the
legacy state path for the three built-ins, and a user entry of a supported family.

### S6: registry-driven CLI and shell (branch `gen/gen-7-s6-cli-recipe`)

Based on S5. Additive only; decisions in decisions.tsv.

- `lammpkeeper/prep/config.py`: `load_config(path)` (JSON object, `schema_version` 1,
  `recipe` default `fe_oxidation`, `forcefield`, `ff_files` relative to the file, the
  rest is `recipe_config`; duplicate keys and NaN rejected; errors are `RecipeError`).
- `Recipe` gains `supports_matrix` and `config_parameters(recipe_config)`;
  `FeOxidationRecipe` adds `apply(params, mapping)` with type and range checks.
- `lammps_pre/cli.py`: `--ff` (any registry name), `--ff-file`, `--recipe`, `--config`;
  validation order: mixing check, ff files, recipe, config (and recipe match), `--ff`
  name, then the shell runs `load ff`, `set recipe`, `config`, `set ff` and the old
  quick flags. Argparse errors exit 2 as before; refusals by the shell (unsupported
  family) exit 1.
- `lammps_pre/shell.py`: `set recipe`, `config`, `show recipe`, `load ff`, registry
  lookup in `set ff` (with the old "Unknown FF. Available:" text, now listing names and
  aliases), `reset ff` through `set_ff_entry`, completion for `recipe`, and the
  `supports_matrix` guard on `set o2` and `matrix`. The help overview lists the new
  commands; the docstrings of the existing commands were left alone (they do not mention
  recipe, config or `load ff`).
- Not done on purpose: only `fe_oxidation` exists, so `--recipe`, `--config` and `set
  recipe` can name nothing else (unknown names list the known recipes). The tests
  register a dummy recipe to prove the `--o2` and `--matrix` rejection. `generic_md`
  and its config keys (`structure`, `placement`, `protocol`) come with S8.

Proof: `--ff ace|reaxff2010|reaxff2015 --slab 4x4x8 --o2 4 --write DIR` through
`main()` and through `python -m lammps_pre`, and the same runs from a `--config` file,
give the S0 case-A hashes for all five files (`test_prep_cli_recipe`, 11 tests);
`test_cli_flags` and `test_lkpr_cli` pass unmodified.


### S7: optional run manifest (branch `gen/gen-7-s7-manifest`)

Based on S6 (`6cb79a4`). Additive; the default output file set is unchanged and
`test_prep_baseline` was not edited.

- `lammpkeeper/prep/manifest.py`: `build_manifest`, `write_manifest`, `source_commit`,
  `file_sha256`, `MANIFEST_NAME = 'lkpr-run.json'`. JSON is written with sorted keys,
  two-space indent and a final newline; NaN is refused.
- `--manifest` (CLI) and `set manifest on|off` (shell, listed in `help`, completion and
  `show recipe`). The file is written by `write all` only. For any other write target
  with the flag on, the shell prints a warning and writes nothing. `--manifest` with
  `--matrix` is an argparse error.
- Schema (what post accepts, see `lammps_post.parsers.parse_run_manifest`):
  `schema_version` 1, `species_groups` (FF `groups`, `{}` when none), `domain`,
  `system`, `provenance`. `system`: `recipe`, `builder`, `seed` (the structure or
  placement seed; `null` when a recipe has none), `placement` (list of `species`,
  `template`, `count`, `region`, `min_distance`, `seed`, `orientation`), `parameters`
  (recipe parameters, no boundary, units, queue, modules or paths). `provenance`:
  `lkpr_version`, `lkpr_commit`, `lkpr_tree_dirty`, `forcefield` (`name`, `family`,
  `sha256` of the canonical entry JSON), `seeds`, `file_hashes` (file name to SHA-256,
  each name relative to the manifest, the manifest itself is not hashed).
- Fe-O `system.parameters`: surface, nx, ny, nz, a_fe, n_o2, o2_bond, o2_separation,
  vacuum, fixed and thermostat layers, temperature, mc_every, mc_n and the resolved
  eq_ps, ox_ps, spin_ps. The O2 region is x and y over the slab cell and z from
  `o2_band`.
- Documented varying fields: `lkpr_version`, `lkpr_commit`, `lkpr_tree_dirty` and the
  ASE version inside `system.builder`. There is no timestamp. `LKPR_COMMIT` overrides
  the commit (then `lkpr_tree_dirty` is `null`).
- Proof (see the commit message for counts): BI passes unchanged; the manifest loads
  through `load manifest` without warnings; appending one byte to the data file makes
  the loader emit a `RuntimeWarning` and raise `ValueError` naming the file, leaving
  no manifest loaded; a mutation that blanks `species_groups` fails three tests.

### S8: the `generic_md` recipe and the argon example (branch `gen/gen-7-s8-generic-md`)

Based on S7. Not marked done: the real-LAMMPS check of the argon input is the maintainer's
(ADR-0006 answer 8, section 6 row S8). No LAMMPS was run in this step, by an agent or in a
test. The orchestrator runs a smoke check on a lab machine as evidence only.

Code and docs:

- `lammpkeeper/prep/recipes/generic_md.py` (package `lammpkeeper.prep.recipes`, added to
  `pyproject.toml`), registered in `BUILTIN_MODULES` of `lammpkeeper/prep/recipe.py`. Recipe
  documentation: `docs/recipes/generic_md.md` (config keys, files, limits).
- Examples: `docs/examples/forcefields/lj_argon.json` (the ADR entry plus `output` with
  velocities and the element column, and `site_defaults` 1 core, 4 GB, 1 h) and
  `docs/examples/argon_box.json` (`ff_files` relative to the config).
- `uses_state`: `False` for `generic_md`. The shell keeps `recipe_params` (parsed config) and
  `recipe_build`; `build`, `write`, `show`, `set` and `reset` dispatch on it. `getattr(recipe,
  'uses_state', True)` keeps recipes without the attribute on the Fe-O path.
- `render_run_script(build, state, names=None, required=None, lammps_vars=None,
  job_name=None)`: the new arguments default to the old derivation, so `run.sh` of Fe-O is
  byte-identical (BI). The generic recipe passes its own names, `lammps.data` plus potential
  files, `-var T` and `-var SEED` when used, and job name `<short_name>_md_<atoms>`.
- `tests/test_prep_recipe.py` line 118 changed from `['fe_oxidation']` to
  `['fe_oxidation', 'generic_md']`: the expected list of built-in recipes grows by the recipe
  this step adds. No other existing test was edited.

Behaviour (decisions in `decisions.tsv`): config only, no Fe-O quick flags; explicit force
field required; `structure.pbc` and `boundary` must agree; stages in steps; the manifest
(S7) works with the recipe (`domain` `generic`, `n_atoms`, `structure` provenance, placements).
`parse_input` labels the two runs of the argon input `equilibrate` and `oxidation`: that
is post's own heuristic on fix styles (`lammps_post/parsers.py` near lines 1707 and 2889), an
Fe-O assumption on the post side that is not changed here.

PBS/NUS-only limit: `run.sh` is the Fe-O job script (PBS header, queue `colo-chmlu`, `module
load gcc/9.2.0 openmpi/4.1.2`, `/hpctmp` scratch). It is stated in `docs/recipes/generic_md.md`
and printed as a warning whenever the recipe writes it. On other machines run `md.in`
directly.

Static proof (no LAMMPS): `tests/test_prep_generic_md.py` renders the argon input and data
file from the docs example through the CLI and checks, with `parse_input`, `read_data_file`
and a small command splitter, `units metal`, `atom_style atomic`, `boundary p p p`,
`read_data lammps.data`, `pair_style lj/cut 8.5`, one `pair_coeff 1 1 0.0103 3.405`
(arity 5 for lj/cut), masses `{1: 39.948}`, `timestep 0.005` (5 fs), `run 5000` and `run
10000`, 864 atoms of one type, box 6 x 5.26 = 31.56 A, 12 nearest neighbours at 5.26/sqrt(2)
A. A made-up CIF system with types `A`, `B` (and an ASE system with a placed `B2` molecule)
has no `Fe` or `O` token in the input, data, xyz, run script or manifest. Mutations
(data-file label `Fe`, `run steps + 1`, boundary mismatch check removed) failed 4, 2 and 1
tests.

#### The real check (maintainer) and the orchestrator's smoke check

Write the files, then run LAMMPS in that directory (no PBS, no MPI needed):

```
.venv/bin/python -m lammps_pre --recipe generic_md --config docs/examples/argon_box.json \
    --manifest --write OUTDIR
cd OUTDIR && lmp -in md.in
```

The input defaults `T` to 90 and `SEED` to 12345, so no `-var` is needed
(`lmp -var T 90 -var SEED 12345 -in md.in` is the same run). Expected cost (inferred, not
measured): 864 atoms, 1 minimisation (at most 1000 iterations) plus 15000 MD steps (5000 NVT,
10000 NVE), cutoff 8.5 A, one core. At a few microseconds per atom-step this is tens of
seconds up to a few minutes on one core; `traj.lammpstrj` gets a frame every 1000 steps. Success
means: LAMMPS reads 864 atoms in a 31.56 A cube, no lost atoms or errors, the minimisation
converges, the NVT stage holds 90 K on average, total energy stays flat in the NVE stage,
`final.data` and `final.restart` exist. `lkpr-run.json` loads with `load manifest` in post.
A shorter smoke run: edit `5000` and `10000` in `md.in` (for example to 500 and 1000).
