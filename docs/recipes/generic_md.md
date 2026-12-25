# Recipe `generic_md`

A generic molecular-dynamics recipe for `lammps-pre` / `lkpr prep` (ADR-0006 (d), GEN-7 S8).
It builds a structure from a source, optionally places molecules, binds the species to a
registry force field and writes a minimise, velocity-create, NVT/NVE input. It has no walls,
regions or Fe-O names.

```
lkpr prep --recipe generic_md --config docs/examples/argon_box.json --write OUTDIR
```

`--config` is required (the quick flags `--ff`, `--temp`, `--slab`, `--surface`, `--boundary`,
`--seed`, `--o2` and `--matrix` belong to `fe_oxidation` and are rejected). Add `--manifest` to
get `lkpr-run.json` (ADR-0006 (d)). In the shell: `set recipe generic_md`, `config PATH`, `build`,
`write all DIR`, `show recipe`.

## Files written

| Role | File | Content |
|---|---|---|
| data | `lammps.data` | box, masses with `# label` comments, atoms (`atomic` or `charge`); header comments name the builder and each placement request |
| input | `md.in` | units, atom_style, boundary, read_data, pair lines, timestep, thermo, optional dump, minimise, velocity, stages, `write_data final.data` |
| runscript | `run.sh` | the job script of the selected site profile, `nus-pbs` by default (see the limit below) |
| xyz | `structure.xyz` | positions with the force-field type labels |

No `regions` file is written. `write regions` is an error for this recipe.

## Config keys

The common keys are `schema_version` (1), `recipe`, `forcefield`, `ff_files` (relative to the
config file), `site` (a site profile name) and `site_files` (relative to the config file; only
with `site`). The recipe reads `structure`, `placement`, `protocol` and `boundary`; any other key
is an error.

- `structure` with `source`:
  - `ase`: `builder` (one of the allowlisted `ase.build` names), `symbol`, optional `size`
    (default `[1, 1, 1]`), `kwargs` (JSON values), `pbc`.
  - `cif`: `path` (local file, relative to the working directory), optional `repeat`, `pbc`.
  - `data`: `path`, `pbc` (required, a data file has none), optional `type_labels`
    (type number to label).
  - `pbc` (three booleans) replaces the periodic flags of an ASE or CIF source; the cell is not
    changed.
- `placement`: a list of requests with `species`, `template`, `count`, `region` (absolute
  coordinates), `min_distance`, `seed` and optionally `orientation`, `clearance`,
  `max_trials_per_molecule` (see `lammpkeeper.prep.placement`). Placed atoms follow the structure
  atoms. A failed placement is an error; the count is never reduced.
- `protocol`:
  - `temperature_K` (metal, real) or `temperature_reduced` (lj); the other spelling is an error.
  - `minimize`: `true` (default), `false`, or an object with `etol`, `ftol`, `maxiter`,
    `maxeval`. Missing values come from the force field's `protocol_defaults.minimize`, then
    from `1e-6`, `1e-8`, `1000`, `10000`.
  - `velocity`: default true when a temperature is given. `velocity create ${T} ${SEED}` runs
    after the minimisation. `velocity_seed` defaults to `12345`.
  - `stages`: list of `{"ensemble": "nvt" | "nve", "steps": N}`, lengths in steps. NVT needs a
    temperature. The thermostat damping comes from the force field (`thermostat_damping.expr`).
  - `thermo_interval` (default from the force field, else 100), `dump_interval` (default from
    the force field, else 1000; `0` writes no dump).
- `boundary`: any valid LAMMPS boundary words (`p`, `f`, `s`, `m`, pairs such as `pp`, `fs`).
  Omitted: `p` for periodic axes of the structure, `f` otherwise. A boundary whose periodic axes
  differ from the structure's is an error. For a non-periodic axis, every atom must lie inside
  the box.

Species labels of the structure and of the templates are bound to force-field types with the
entry's `element_labels` or an exact type label; an unknown label is an error that lists the
labels. The force-field families `ace`, `reaxff`, `hdnnp` and `generic` are accepted; the
`extra_lines` sections `after_atom_style`, `after_pair` and `before_run` are written, the
section `after_regions` raises. Atom styles are `atomic` and `charge`; the box must be
orthogonal.

## Limits

- **`run.sh` follows the selected site profile (GEN-6, ADR-0007).** Without `--site`, the
  config key `site` or the shell `set site`, it is the `nus-pbs` profile: PBS header, queue
  `colo-chmlu`, `module load gcc/9.2.0 openmpi/4.1.2`, `/hpctmp` scratch, and writing it prints
  a note naming that default. `--site slurm-generic` and `--site local` render a Slurm or a
  scheduler-free script; a site of your own is a profile file (`--site-file PATH --site NAME`,
  or `site_files` and `site` in the config). This recipe has no queue, module or binary
  setting of its own; they come from the profile. Without a matching profile, run the input
  directly, for example `lmp -var T 90 -var SEED 12345 -in md.in`.
- Resources come from the force field's `site_defaults`, else the profile's fallbacks
  (`nus-pbs`: 24 cores, 48 GB, 72 h).
- `lj` units are accepted (reduced temperature, steps only); no check of reduced-unit
  quantities is made.
- Relative `path` values in the config are relative to the working directory, not the config.
- A LAMMPS run is not part of the tests. The maintainer checks the argon example with a real
  LAMMPS (see `docs/agent/GEN-7.md`, S8).

## Argon example

`docs/examples/forcefields/lj_argon.json` (LJ argon in metal units: epsilon 0.0103 eV, sigma
3.405 A, cutoff 8.5 A, 5 fs, mass 39.948) and `docs/examples/argon_box.json` (6x6x6 fcc cube,
a = 5.26 A, 864 atoms, 31.56 A box, 90 K, minimise, 5000 steps NVT, 10000 steps NVE).

```
cd OUTDIR
lmp -in md.in
```
