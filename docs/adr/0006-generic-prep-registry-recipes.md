# ADR-0006: Generic prep: force-field registry, structure sources, molecule placement and recipes

- **Status:** accepted (2026-12-24, maintainer approval "둘 다 이대로 진행", 12:54 KST, to the
  question "GEN-7 설계(ADR-0006)를 승인하고, 나머지 질문은 권장안대로 합니다"; open
  questions 1 to 8 answered with the recommended option, see the end of this record)
- **Date:** 2026-12-18
- **Deciders:** 김동환 (maintainer). Agents may draft; only the maintainer accepts.
- **Backlog:** GEN-7 (touches GEN-6 boundary, GEN-4 and GEN-9 package moves, GEN-8 reuse)
- **Baseline:** main `ec244c2`
- **Evidence:** `docs/agent/GEN-7.md` (inventory with file:line, baseline output sizes,
  strangler plan)

## Context

Labels: *measured* = read in the code or run on this checkout; *inferred* = read, not
run.

- ADR-0001 (accepted) fixes the target layout (`forcefields/` registry "ace_feo,
  reaxff2010, reaxff2015, hdnnp, + user-defined from config"; `domains/fe_oxidation/`
  holding the slab+O2 recipe), prefers stdlib JSON for the optional manifest
  `lkpr-run.json`, and keeps units, atom_style, pair lines, timestep and masses in the
  LAMMPS files. ADR-0002 defines species labels and groups (ACE `Fe` =
  {Fe_up, Fe_down}); ADR-0003 the `Box` with `pbc`; ADR-0005 explicit run metadata and
  says the complete `forcefields/` registry is "a separately scoped change" (this one).
- Prep builds only an Fe slab plus O2 (*measured*): `build_fe_slab`
  (`builders.py:54`), `compute_regions` (156), `place_o2` (237); `build_all` (327) names
  Fe and O2 in its progress text and box rule (`zhi = max(O z) + 5.0`, line 378).
- FF facts are a Python dict `FF_PRESETS` with three keys (`state.py:26`). Protocol,
  site and FF data share one dict: units, pair lines, masses, dt next to `eq_ps`,
  `min_*`, `ncpus`, `walltime_hr` (`state.py:26-155`).
- Templates dispatch on FF name: `if ff == 'ace' ... elif ff in ('reaxff2010',
  'reaxff2015')` (`templates.py:76-81`); `units metal` / `atom_style atomic` are
  literals (159-160) as are `units real` / `atom_style charge` (354-355); type digits are
  literals (`group g_fe type 1 2`, 184; `type 3`, 185; writers `o_type = 3`, 112).
  `get_filenames` branches on `'ace'` (`writers.py:185`).
- ReaxFF's input ignores the preset `pair_coeff` and `T_damp` (`templates.py:340,361`);
  ACE uses both (143-144, 169-170). A byte-identical port has to keep this asymmetry.
- HDNNP is not a prep preset (*measured*; MIGRATION.md, "Additional prep presets");
  `mapping.FORCE_FIELDS['hdnnp']` exists for post.
- The job script mixes run logic (scratch claim, staging, TERM/INT, copyback; no Fe/O or
  FF names) with NUS site text (PBS header `templates.py:516-521`, `module load` 547,
  `/app1/centos7/gnu/gcc-9.2.0` 548-553, `/hpctmp` 569, queue `colo-chmlu` and modules in
  `state.py:259-264`) and an FF-name `if` chain for `-var` options (503-510). GEN-6
  (site profiles) is deferred.
- `lammpkeeper/jobs.py` is the EXEC-2 process supervisor, unrelated to job-script text
  (*measured*).
- CIF and data readers exist on the post side: `lammps_post.references.parse_cif`
  (`:573`, also accepts `cod:<id>` and downloads), `lammps_post.parsers.read_data_file`
  (`:1975`, labels from `Masses` comments per ADR-0002; triclinic raises).
- Baseline today (*measured*): the three presets write input, data, regions, run.sh and
  xyz; input/regions/run.sh/xyz are identical with and without ASE; the data file
  differs only in the `# Builder:` line. All files carry `lammps-pre v{VERSION}`.
- Constraint from the maintainer (2026-12-18): LammpKeeper may later move into a
  planned parent repository (`docs/agent/PARENT-REPOSITORY.md`). Where options are close,
  prefer the one that eases that move. Nothing is moved now.

## Options

Each contract has A (do nothing / minimal), B and, where useful, C. (a)/(b)/(c)/(d)/(e)
follow the letters of the brief. Effects: **Fe-O** = reproducibility of published
Fe-O output, **gen** = generality, **compat** = backward compatibility.

### (a) Force-field registry

- **A. Do nothing.** Keep `FF_PRESETS`; a new FF means editing `state.py`, `templates.py`,
  `writers.py` and `cli.py` choices. Fe-O: safe. gen: none (fails GEN-7 "new FF needs no
  code"). compat: unchanged.
- **B. Data entries in JSON, loaded by a small validator; built-ins as package data,
  user entries from explicit paths (chosen).** Cost: schema, loader, ~12 validation
  errors, tests. Risk: float rendering of dt/mass (checked by byte tests). Fe-O: kept
  by routing `FF_PRESETS` through the registry as a derived view. gen: new FF =
  one JSON file. compat: `FF_PRESETS`, `set ff`, `--ff` keep working. JSON is stdlib
  in Python and trivially parsed in Rust.
- **C. Entries as Python modules / classes registered by decorator.** Flexible, no
  schema work. A new FF then needs code (violates the target) and cannot be read by a Rust
  crate. Rejected.
- **D. TOML or YAML entries.** Comments would be natural for users, but `tomllib` needs
  Python >= 3.11 (ADR-0001 floor is 3.9) and YAML needs a dependency. Rejected.

### (b) Structure sources

- **A. Do nothing.** Only the Fe slab builder; `load` stays a header inspector.
  Fails the target.
- **B. One `Structure` value object and three source adapters: ASE builder, CIF file,
  LAMMPS data file (chosen).** Each adapter returns positions, per-atom labels, a `Box`
  and provenance. Cost: three adapters, each tested with a made-up label. Fe-O: slab
  builder moves into the recipe unchanged. gen: any bulk or slab ASE can build, any CIF,
  any existing data file. compat: additive.
- **C. Use ASE `Atoms` as the interchange type everywhere.** Less code, but makes ASE
  mandatory (core stays NumPy-only, AGENTS §5) and the manual no-ASE Fe(100) path
  (REV-PREP-3) would need a fake `Atoms`. Rejected.

### (c) Molecule placement

- **A. Do nothing.** O2 only, inside `place_o2`. Fails the target.
- **B. One `place_molecules(request, box, existing) -> Placement` that reproduces the
  legacy O2 algorithm for diatomics and generalises it (chosen).** Cost: one module and
  property tests. Fe-O: the diatomic path keeps the same RNG draws and arithmetic.
  gen: any species and geometry template, any region. compat: `place_o2` remains as a
  thin caller.
- **C. External packer (packmol-style, or ASE random insertion).** Better packing, but a
  new dependency and a different random stream; Fe-O coordinates would change.
  Rejected for GEN-7.

### (d) Recipe

- **A. Do nothing.** `PreState` plus `--ff` implies Fe-O oxidation. Fails the target.
- **B. A recipe is a small Python object registered under a name by a domain pack,
  parameterised by a JSON config (chosen).** `fe_oxidation` is the first; `generic_md`
  is the generic one. Cost: interface plus moving code. Fe-O: bytes unchanged (tests).
  gen: new domains add a pack, not edits to core. compat: no recipe flag means
  `fe_oxidation`, so existing command lines mean the same.
- **C. Purely declarative recipes (JSON that describes the whole protocol).** The Fe-O
  protocol has conditionals (ACE spin stage, ReaxFF `ffield` selection, dense dump
  clamp); a template language would need jinja2 (extra, not core) or a new mini language.
  Rejected for now; the interface in B does not preclude it.

### (e) Job script: run logic versus site text

- **A. Do nothing.** Job script stays one f-string with FF-name chains and NUS text.
  GEN-7's non-Fe recipe would then need a code edit for its `-var` options.
- **B. GEN-7 moves only FF- and recipe-dependent pieces (`required_files`, `-var` options,
  input file name, job name) to registry/recipe data and leaves every site line exactly
  as is (chosen).** The NUS block becomes visibly one block for GEN-6 to replace but is
  not rewritten. Fe-O: byte-identical. gen: non-Fe recipes can reuse the script (on a
  PBS/NUS-like site only). compat: unchanged.
- **C. Do GEN-6 inside GEN-7 (site profiles).** Larger, mixes two deferred decisions
  and changes the script more than the byte-identity proof can contain. Rejected.

## Decision

Adopt B for every contract. All new generated names, flags and file formats are
additive; nothing existing is renamed or removed.

### (a) Force-field registry

**Where it lives.** New package `lammpkeeper/forcefields/` (ADR-0001 layout):
`registry.py` (loader, validation, lookup), `schema.py` (field table), and built-in
entries as package data `lammpkeeper/forcefields/builtin/<name>.json` read with
`importlib.resources`. No path relative to the repository root. `pyproject.toml` lists the
package and `package-data` for `builtin/*.json`. `lammps_pre.state.FF_PRESETS` becomes a
derived view built from the registry in the old dict shape (S2), so existing imports
work.

**File format.** One JSON object per file, UTF-8, `schema_version: 1`. JSON has no
comments; free text goes in the `reference` and `notes` string fields. Unknown keys are
errors (no silent ignore).

**Fields.** Required unless marked optional.

| Field | Type / meaning |
|---|---|
| `schema_version` | `1` |
| `name` | registry key, `[a-z0-9_]+` (e.g. `ace_feo`, `reaxff2010`) |
| `aliases` | optional list of extra names (`["ace"]`); also `[a-z0-9_]+`; unique across the registry |
| `family` | `ace`, `reaxff`, `hdnnp` or `generic` (ADR-0005 vocabulary; ties to `mapping.FORCE_FIELDS` keys and to post classification) |
| `label`, `reference`, `short_name` | display label, citation text, short job-name token (`rx2010`) |
| `units` | LAMMPS unit style, string. Writers/renderers accept `metal`, `real`, `lj`; any other value is an error |
| `atom_style` | `atomic` or `charge` in GEN-7; `full`, `molecular`, `bond` etc. raise "not supported by prep yet" (open question 4) |
| `types` | list, ids `1..n` contiguous and unique; each `{type, label, slot, mass_amu, charge_e?}`. `label` is the ADR-0002 species label (`Fe_up`, `Fe_down`, `O`); `slot` is the token used in `pair_coeff` and `dump_modify element` (`Fe`, `Mn`, `O`; ACE's second Fe slot is `Mn` and still carries `mass_amu` 55.845). `charge_e` defaults to `0.0` (written to the data file for `charge`, rejected if given for `atomic`). For `units lj` write `mass_reduced` instead of `mass_amu` (exactly one of the two, matching `units`) |
| `groups` | optional map group label -> list of type ids (ADR-0002 species groups; ACE: `{"Fe": [1, 2]}`). Validated through `SpeciesMap.from_atom_types(..., groups=...)`, so unknown ids, empty groups or label clashes raise |
| `element_labels` | optional map from a structure atom symbol to the type label used when the atom comes from a source structure (ACE: `{"Fe": "Fe_up", "O": "O"}`). Without an entry, the symbol must equal a type label, else error. This keeps the "all initial ACE Fe are Fe_up" rule (`writers.py:108`) as data |
| `potential_files` | optional map key -> `{name, kind}`; `kind` is `file` or `dir` (n2p2 uses a directory). `name` is a file name or relative path, never absolute |
| `pair_style` | the LAMMPS argument text after `pair_style` |
| `pair_coeff` | list of strings, each the arguments after `pair_coeff`. Placeholders, the only ones allowed: `@slots@` (slot tokens in type order, space separated), `@files.<key>@` (a `potential_files` name), `@ntypes@`. `@@` is a literal `@`. LAMMPS `${var}` is passed through untouched. Unknown placeholder = error |
| `extra_lines` | optional map section -> list of command lines. Sections: `after_atom_style`, `after_pair`, `after_regions`, `before_run`. Used for QEq (`fix qeq all qeq/reaxff ...`), `kspace_style`, `pair_modify`, `special_bonds`. Lines are verbatim; the recipe decides whether it emits each section. Unknown section = error |
| `timestep_fs` | femtoseconds (metal/real). The rendered native value is `timestep_fs / 1000` for `metal` (ps) and `timestep_fs` for `real`, printed with Python `repr`; if this differs from today's literal, use `timestep_native` (string, verbatim) instead. For `lj` give only `timestep_native`. Exactly one of the two |
| `thermostat_damping` | `{expr, fs}`: `expr` is the text written after `T_damp equal` (`0.1` for ACE, `100.0*${dt}` for ReaxFF), `fs` the display value |
| `cutoff_angstrom` | interaction cutoff (informational; today `rc`) |
| `output` | `{dump_fields, thermo_fields_extra?, dump_element: bool}`; `dump_element` true adds `element <slots>` to `dump_modify` (ACE) |
| `protocol_defaults` | optional map of recipe-owned defaults used when the user gave none: `eq_ps`, `ox_ps`, `spin_ps`, `minimize{etol,ftol,maxiter,maxeval}`, `thermo_interval`, `dump_interval`. Today's `FF_PRESETS` values for these keys move here unchanged; a recipe may ignore any |
| `site_defaults` | optional map `ncpus, memory_gb, walltime_hr, nproc_x, nproc_y`. Marked in the schema as "moves to a site profile in GEN-6"; only the existing PBS renderer reads it |

Every number carries its unit in the field name (`timestep_fs`, `mass_amu`,
`cutoff_angstrom`, `charge_e`, `*_ps`), so no unit has to be guessed.

**Examples.** Fragment of `ace_feo.json` (values are today's, *measured*):

```json
{
  "schema_version": 1,
  "name": "ace_feo",
  "aliases": ["ace"],
  "family": "ace",
  "label": "ACE",
  "short_name": "ace",
  "units": "metal",
  "atom_style": "atomic",
  "types": [
    {"type": 1, "label": "Fe_up",   "slot": "Fe", "mass_amu": 55.845},
    {"type": 2, "label": "Fe_down", "slot": "Mn", "mass_amu": 55.845},
    {"type": 3, "label": "O",       "slot": "O",  "mass_amu": 15.999}
  ],
  "groups": {"Fe": [1, 2]},
  "element_labels": {"Fe": "Fe_up", "O": "O"},
  "potential_files": {"main": {"name": "ACE_Fe-O.yace", "kind": "file"}},
  "pair_style": "pace product",
  "pair_coeff": ["* * @files.main@ @slots@"],
  "timestep_fs": 0.25,
  "thermostat_damping": {"expr": "0.1", "fs": 100.0},
  "cutoff_angstrom": 7.0,
  "output": {"dump_fields": "id type element x y z vx vy vz", "dump_element": true}
}
```

User entry for LJ argon in metal units (documentation example, not built in):

```json
{
  "schema_version": 1,
  "name": "lj_argon",
  "family": "generic",
  "label": "LJ argon",
  "short_name": "ar",
  "units": "metal",
  "atom_style": "atomic",
  "types": [{"type": 1, "label": "Ar", "slot": "Ar", "mass_amu": 39.948}],
  "pair_style": "lj/cut 8.5",
  "pair_coeff": ["1 1 0.0103 3.405"],
  "timestep_fs": 5.0,
  "thermostat_damping": {"expr": "100.0*${dt}", "fs": 500.0},
  "cutoff_angstrom": 8.5
}
```

**ACE spin channels.** `Fe_up` and `Fe_down` are two types with distinct labels; the
group `Fe` is their union (ADR-0002). The registry stores the group; the recipe resolves
type sets through `SpeciesMap`, never by digits. `slot` `Mn` for type 2 is the potential's
proxy slot; the registry records it as data, and the validator checks that the entry
equals `mapping.FORCE_FIELDS['ace']` for built-ins (test). `common/mapping.py` is not
edited in GEN-7 (AGENTS §8: mapping conventions).

**Lookup and conflicts.**
1. Built-ins: the package data directory.
2. User entries only from explicit sources: each `--ff-file PATH` (repeatable; shell
   `load ff PATH`), and every `*.json` directly inside each directory listed in the
   environment variable `LKPR_FF_PATH` (`os.pathsep`-separated). No scan of the current
   directory or home directory (no implicit discovery).
3. Names and aliases share one namespace, case-insensitive for lookup, stored lower case.
   A user entry whose name or alias already exists (built-in or other user file) is an
   error naming both files. There is no shadowing and no precedence rule; to change a
   built-in, copy it under a new name.
4. Lookup of an unknown name raises `ForceFieldError` listing known names.

**Validation errors** (all `ForceFieldError`, message names the file and field):
unknown key; wrong `schema_version`; bad `name`; `units` or `atom_style` outside the
supported set; non-contiguous or duplicate type ids; both or neither of
`timestep_fs`/`timestep_native`; `mass_*` not matching `units`; non-finite or non-positive
mass, timestep or cutoff; `charge_e` with `atomic`; group member not a type id; empty group;
`element_labels` target not a type label; absolute or `..` potential path; unknown
placeholder or unknown `@files.key@`; `pair_coeff` lines absent for a style that needs
them is not validated (LAMMPS decides), but an empty `pair_style` is an error.

**Potential file path resolution.** `potential_files` names are relative to the output
directory (as today: `required_files` are staged from the submit directory,
`templates.py:498`, and the potential must already exist there). Prep does not copy
potentials; it lists them in the job script's required files and prints a warning
"potential not found next to the output" when absent at write time (message only; the
file check at run time stays in the script, unchanged).

**Hash and provenance.** `registry.describe(name)` returns the entry's SHA-256 over
canonical JSON; the manifest records it (S7).

**HDNNP.** The schema can express it (`kind: dir`, `family: hdnnp`,
`pair_style "hdnnp <cutoff> dir <dir> ..."`, `extra_lines`), but no built-in `hdnnp.json`
ships until the maintainer supplies a reference input (open question 3). Nothing in
GEN-7 claims byte identity for HDNNP.

### (b) Structure sources

New package `lammpkeeper/prep/` with `structure.py`:

```python
@dataclass(frozen=True)
class Structure:
    positions: numpy.ndarray   # (N,3) float64, run length unit (Angstrom for metal/real)
    labels: tuple              # N species labels (ADR-0002 strings, e.g. "Fe", "Ar")
    box: Box                   # lammpkeeper.io.Box; lo, hi, tilt, pbc all resolved
    provenance: dict           # JSON-able: source kind, builder string, parameters

class StructureSource(Protocol):
    def load(self) -> Structure
```

Rules common to all sources:
- `box.pbc` must be three booleans, never `None` (ADR-0003). ASE: from `atoms.pbc`.
  CIF: all periodic (a crystal cell). Data file: the file has no PBC, so the caller must
  pass `pbc` (recipe default or `--boundary`); else `StructureError`.
- Tilt: GEN-7 writes orthogonal boxes only. A source that returns nonzero tilt raises
  `StructureError("triclinic cell not supported by prep writers yet (ADR-0003)")`;
  today's even-`ny` rule for Fe(110)/(111) is the same restriction (open question 5).
- Labels are free strings. The FF binding step maps each label to a type with
  `element_labels` or an exact type label; an unmatched label raises and lists the FF's
  labels. No guessing from atomic mass or element prefix.
- `provenance` is written to the data-file comment and, with `--manifest`, to
  `lkpr-run.json`.

Sources:
- `AseSource(builder, symbol, size, kwargs)`: `builder` must be a name in a fixed
  allowlist of `ase.build` callables (`bulk`, `bcc100`, `bcc110`, `bcc111`, `fcc100`,
  `fcc110`, `fcc111`, `hcp0001`, `diamond100`, `diamond111`; extended by editing the
  list, never by `eval`/`getattr` on user text). `kwargs` JSON values only. ASE missing
  -> error naming `pip install ase`. The recipe-owned manual Fe(100) fallback (REV-PREP-3)
  stays inside `fe_oxidation`. Provenance: `ASE <version> <builder>`.
- `CifSource(path, repeat)`: calls `lammps_post.references.parse_cif(path)` (existing
  reader; imported lazily; layering debt for GEN-9). Only local paths: a `cod:` source
  raises (no network in prep). `repeat` is `(nx, ny, nz)` supercell. Cell vectors must
  already be lower-triangular after `Box` conversion (a along x, b in the xy plane); other
  orientations raise (they would need a rotation, which is not a silent operation).
  `parse_cif`'s own errors (symmetry, occupancy) propagate unchanged. Labels are the CIF
  element symbols.
- `DataFileSource(path, type_labels, pbc)`: reads with the existing data reader
  (`read_data_file`). Label order of preference: explicit `type_labels` (map type ->
  label) > `Masses` comments (`# A` or `# species=A`, ADR-0002) > error. The FF entry's
  `types` are *not* used to label atoms, so a mismatch cannot be hidden. Velocity and
  topology sections are ignored with a warning naming them (prep writes positions only);
  `atom_style` other than `atomic`/`charge` raises.

### (c) Molecule placement

New `lammpkeeper/prep/placement.py`:

```python
@dataclass(frozen=True)
class PlacementRequest:
    species: str               # name used in records, e.g. "O2", "Ar", "N2"
    template: tuple            # ((label, (x, y, z)), ...) centred, Angstrom; or diatomic spec
    count: int                 # >= 0
    region: tuple              # ((xlo,xhi),(ylo,yhi),(zlo,zhi)) for molecule centres
    min_distance: float        # centre-to-centre, > 0
    seed: int
    orientation: str = "random"    # "random" (isotropic) or "fixed"
    clearance: float = None    # optional atom-atom minimum to existing atoms
    max_trials_per_molecule: int = 1000

place_molecules(request, box, existing) -> Placement   # positions (M,3), labels (M,), centres (n,3)
```

- Template: either `{"kind": "diatomic", "labels": ["O", "O"], "bond": 1.21}` or an
  explicit list of atoms with coordinates relative to the centre.
- Algorithm (matches today's `place_o2`, `builders.py:268-319`): `numpy.random.default_rng(seed)`;
  draw all centres first, each as `(uniform x, uniform y, uniform z)` in this order over
  `region`; reject a centre closer than `min_distance` to an accepted one using the
  minimum image on axes with `box.pbc[axis]` true and no wrapping on other axes
  (orthogonal box); total trials capped at `count * max_trials_per_molecule`.
  Then, per molecule, `cos_theta = uniform(-1, 1)`, `phi = uniform(0, 2*pi)` and for a
  diatomic the atoms are `c + d*bond/2` then `c - d*bond/2` (same arithmetic as today).
  A non-diatomic template draws one extra `uniform(0, 2*pi)` spin angle after the two
  and is rotated with a rotation taking the template z axis to `d`. Diatomic output
  is the legacy O2 result exactly (tested against the old function).
- `orientation = "fixed"`: no orientation draws; template as given.
- Optional `clearance` checks each new atom against `existing` with the box minimum
  image; default off so the legacy placement is unchanged.
- Failure: `PlacementError` (a `ValueError`) with the number placed, requested, region
  and trial cap. Region outside the box on a non-periodic axis, non-finite values,
  negative count, or a non-positive distance also raise. The count is never reduced
  silently. `count = 0` returns an empty `(0, 3)` array.
- Multiple requests use their own explicit `seed`; there is no implicit seed derivation.
- Record: one data-file comment line per request, in the style of REV-PREP-3:
  `# Placement: <species> x<count> | region x[..] y[..] z[..] | min distance <d> A | seed <s> | orientation <o>`;
  the Fe-O `# Builder:` line is unchanged. With `--manifest`, `system.placement` is a
  list of the same fields as JSON.
- Fe-O: `place_o2` keeps its band (`z_wall_lower + 1.0 .. z_wall_lower + vacuum - 2.0`,
  x/y over the slab cell), its checks and the REV-PREP-6 wall check, and calls
  `place_molecules` with a diatomic template.

### (d) Recipes

New `lammpkeeper/prep/recipe.py` with the interface and a registry of recipes by name:

```python
class Recipe(Protocol):
    name: str
    families: tuple                    # FF families it supports; others raise
    def parameters(self, config) -> object
    def build(self, params, ff) -> Build   # Structure + regions + groups + header lines
    def filenames(self, ff) -> dict        # data, regions, input, runscript, xyz
    def render_input(self, build, params, ff) -> str
    def render_run_script(self, build, params, ff) -> str
```

- `lammpkeeper/domains/fe_oxidation/` holds the Fe-O recipe: slab builder, regions,
  the O2 band, the ACE and ReaxFF protocols, `check_boundary`, file names, headers and
  the ReaxFF `ffield` selection (`-var FF`; the recipe lists `reaxff2010`/`reaxff2015` as
  alternates of one input, because the registry entries stay plain). `PreState` stays the
  parameter holder for this recipe. It supports families `ace` and `reaxff`; `--recipe
  fe_oxidation --ff <other>` raises `UnsupportedForceField` (loud failure).
- `lammpkeeper/prep/recipes/generic_md.py` is the generic recipe: structure source +
  optional placements + registry FF + a protocol of minimise, optional velocity create,
  NVT or NVE segments, lengths in steps (not ps) for units other than metal/real; no
  walls, regions or Fe-O names. It accepts any `boundary` valid in LAMMPS.
- Config file (JSON, `--config FILE`, shell `config PATH`):

```json
{
  "schema_version": 1,
  "recipe": "generic_md",
  "forcefield": "lj_argon",
  "structure": {"source": "ase", "builder": "bulk", "symbol": "Ar",
                "kwargs": {"crystalstructure": "fcc", "a": 5.26, "cubic": true},
                "size": [6, 6, 6], "pbc": [true, true, true]},
  "placement": [],
  "protocol": {"temperature_K": 90, "minimize": true, "stages": [
      {"ensemble": "nvt", "steps": 5000}, {"ensemble": "nve", "steps": 10000}]},
  "boundary": "p p p"
}
```

- Selection and compatibility: `--recipe NAME` (default `fe_oxidation`), `--config FILE`,
  `--ff-file PATH` are new options; `--ff`, `--temp`, `--o2`, `--slab`, `--surface`,
  `--boundary`, `--seed`, `--build`, `--write`, `--preview`, `--batch`, `--matrix` keep
  their meaning. `--ff choices` is widened from the fixed list to the registry names
  (adding values is not a rename). `--config` and the Fe-O quick flags cannot be mixed
  (error). In the shell: `set recipe NAME`, `config PATH`, `show recipe`; `load` stays the
  data-file inspector. `--matrix` and `--o2` apply to `fe_oxidation` only; other recipes
  reject them with a message.
- Optional manifest: `--manifest` writes `lkpr-run.json` (schema from ADR-0002/0001:
  `schema_version`, `species_groups` from the FF `groups`, `domain`, `system`
  including `placement` and recipe parameters, `provenance` with lkpr version/commit,
  seeds, FF entry SHA-256, SHA-256 of each generated file). Off by default so the
  existing output file set is unchanged (open question 6). No unit, boundary, pair or
  timestep value is duplicated into it (ADR-0001 answer).

### (e) Job script: run logic versus site text

GEN-7 does:
- Replace the FF-name chains `lammps_vars` (`templates.py:503-510`), `required_files`
  (498), file names and job short names (`state.py:426`) by recipe/registry data
  (`recipe.lammps_vars()`, registry `potential_files` and `short_name`).
- Keep the PBS/NUS text byte-for-byte in one clearly bounded block (lines 516-521 header,
  546-553 modules/compilers, 569 scratch path, `state.py:259-264` defaults) so GEN-6
  can lift it out.
- Make the generic recipe reuse the existing script unchanged. Its limit is stated in the
  generated recipe documentation: it targets the PBS/NUS-like site until GEN-6.

GEN-7 does not: add site profiles, change queue/module/scratch behaviour, edit copyback,
signal or staging logic, or remove NUS paths. Any GEN-6 profile later takes the same
text block as its `nus-pbs` default and must reproduce it byte for byte (GEN-6 Done when).

## Consequences

- Easier: a new force field is one JSON file; a non-Fe system is one config file;
  Fe-O stays selectable with the same command lines; CIF/data inputs become possible;
  placement is reusable for GEN-8 (e.g. waters, once bonded styles exist).
- Harder: more modules (`forcefields`, `prep`, `domains/fe_oxidation`); `lammps_pre`
  shims until GEN-9; the schema must be kept in step with `mapping.FORCE_FIELDS` (a test
  enforces equality for built-ins).
- Migration order (details and proofs in `docs/agent/GEN-7.md` section 6): S0 baseline
  test, S1 registry (unused), S2 `FF_PRESETS` via registry, S3 templates/writers from
  registry, S4 structure sources and placement, S5 Fe-O recipe move, S6 CLI/shell,
  S7 manifest, S8 `generic_md` and the argon check, S9 cleanup. Each step proves
  byte-identical Fe-O output (ACE, ReaxFF-2010, ReaxFF-2015: input, data with the
  Builder line normalised, regions, run.sh, xyz) with a test that renders today's output
  and compares.
- Gates (AGENTS §8): this ADR needs acceptance; S1/S5 add packages inside the
  ADR-0001 layout; S6 touches CLI flags additively (CHANGELOG entry); S7 adds a generated
  file (default off); S8 is a new generated LAMMPS input and needs the maintainer's
  real-LAMMPS run; S9 deletes code.
- Deprecated, later: `FF_PRESETS` direct use, `lammps_pre.builders/templates/state/writers`
  as primary locations (shims until GEN-9).
- Not decided here: bonded atom styles (`full`) for water (GEN-8), triclinic writing,
  site profiles (GEN-6), moving the CIF/data readers into `io` (GEN-9), Rust frontends.
- HDNNP: no byte-identity claim (no baseline exists).

### Later move into a planned parent repository

Nothing moves now. Choices made to ease a later move (`docs/agent/PARENT-REPOSITORY.md`):
- Built-in registry entries and recipes are package data inside `lammpkeeper/`
  (`importlib.resources`); no repository-root path appears in code or data.
- Registry files are JSON, not TOML or YAML: stdlib in Python and readable from
  other languages. Comment-like text lives in string fields.
- No new dependency: JSON, NumPy, optional ASE only (already an extra); no jinja2.
- Fields carry units in their names (`timestep_fs`, `mass_amu`, `cutoff_angstrom`,
  `charge_e`, `*_ps`).
- The schema is flat JSON with a `schema_version`, so a Rust reader can use serde without
  Python semantics; placeholders are plain text (`@slots@`).

## Open questions for the maintainer

Answered on 2026-12-24 with the recommended option for each (section "Answers" below).

1. Accept ADR-0006, including creating `lammpkeeper/forcefields/`, `lammpkeeper/prep/`
   and `lammpkeeper/domains/fe_oxidation/` during GEN-7 (with `lammps_pre` shims)?
   Recommended: yes; coordinate the shared `domains/` package marker with GEN-4.
2. No-shadowing rule and lookup (`--ff-file`, `LKPR_FF_PATH`, no implicit scan)?
   Recommended: as written.
3. HDNNP: ship a built-in entry now, or wait? Needs your n2p2 reference input
   (`pair_style hdnnp` arguments, unit factors, potential directory, whether 4G charges
   need extra lines). Recommended: wait; GEN-7 is done without it.
4. Atom styles: only `atomic` and `charge` in GEN-7, `full` for water in GEN-8?
   Recommended: yes.
5. Triclinic output: keep orthogonal-only writers in GEN-7 (as today)? Recommended: yes.
6. Manifest `lkpr-run.json`: written only with `--manifest` (recommended), or by default?
7. Argon check system: LJ argon in `metal` units (recommended: post can read it; 6x6x6
   fcc = 864 atoms, ε 0.0103 eV, σ 3.405 Å) or `lj` reduced units?
8. Who runs the real-LAMMPS check of the argon input and where? Recommended: you, on
   planck or dirac, `lmp -in` for a few thousand steps (seconds, one core).

## Answers (2026-12-24)

The maintainer accepted this ADR and the recommended answer to each question.

| # | Answer | What follows |
|---|---|---|
| 1 | Accepted, including `lammpkeeper/forcefields/`, `lammpkeeper/prep/` and `lammpkeeper/domains/fe_oxidation/` with `lammps_pre` shims | GEN-7 steps S0 to S8 (`docs/agent/GEN-7.md` section 6); `domains/` is shared with GEN-4, which landed first |
| 2 | Lookup and no-shadowing as written (`--ff-file`, `LKPR_FF_PATH`, no implicit scan) | S1 and S6 |
| 3 | HDNNP waits; GEN-7 is done without it | Stays open: needs the maintainer's n2p2 reference input (`docs/waiting-for-user.md`) |
| 4 | Only `atomic` and `charge` atom styles in GEN-7 | Other styles raise "not supported by prep yet" |
| 5 | Orthogonal-only writers in GEN-7 | Triclinic sources raise `StructureError` |
| 6 | `lkpr-run.json` only with `--manifest` | S7, off by default; the default output file set is unchanged |
| 7 | LJ argon in `metal` units, 6x6x6 fcc (864 atoms), epsilon 0.0103 eV, sigma 3.405 A | S8 example and tests |
| 8 | The maintainer runs the real-LAMMPS check of the argon input on planck or dirac | GEN-7 is not marked done until that run is reported; an agent smoke run on planck is evidence only |
