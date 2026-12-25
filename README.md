# LammpKeeper (`lkpr`)

A unified command-line tool for **pre- and post-processing LAMMPS simulations**
of iron oxidation/reduction with machine-learned and reactive force fields
(ACE, ReaxFF, 4G-HDNNP).

One entry point, two subcommands:

```
lkpr prep …    # build slabs + O2, generate LAMMPS input scripts
lkpr post …    # analyze & plot trajectories (RDF, MSD, charge, O2 dissociation, spin…)
```

The design goal is **multi-force-field format consistency**: every force field
starts from *identical coordinates* and differs only in file format, so a
comparison across force fields is fair by construction. The type↔element
convention (including the ACE spin encoding — type 1 = Fe↑, type 2 = Fe↓ via the
`Mn` slot, type 3 = O; Bienvenu et al., *npj Comput. Mater.* **11**, 81, 2025)
lives in a single shared module so prep and post can never disagree.

## Install

```bash
pip install -e .            # core (numpy)
pip install -e .[prep]      # + ASE (structure generation)
pip install -e .[post]      # + matplotlib, scipy, pandas, MDAnalysis (analysis)
pip install -e .[all]       # everything, incl. rich
pip install -e .[dev]       # + pytest
```

Requires Python ≥ 3.9. After install the `lkpr` command is on your PATH; you can
also run it without installing via `python -m lammpkeeper`.

## Usage

```bash
# Pre-processing: build a slab + O2 and write LAMMPS inputs
lkpr prep --ff ace --temp 800 --o2 4 --slab 4x4x8 --write ./run/

# Interactive mode (tab completion, live preview)
lkpr prep

# Post-processing: analyze a trajectory and make publication plots
lkpr post --dump traj.lammpstrj --log log.lammps --analyze all --plot all --theme publication
```

Run `lkpr prep -h` / `lkpr post -h` for the full option list. The new module
entry points are `python -m lammpkeeper.prep` and `python -m lammpkeeper.post`.
The legacy entry points (`python -m lammps_pre`, `python -m lammps_post`, and the
`lammps-pre.py` / `lammps-post.py` wrapper scripts) still work unchanged.

### HPC site of the job script

`run.sh` is rendered from a site profile (ADR-0007). Without a choice it is the
`nus-pbs` profile, as before, and writing run.sh prints a note saying so. This
default, and rendering a `modules` or `lammps_bin` of yours that differs from the
profile with a notice rather than an error, are provisional until the maintainer
answers ADR-0007 questions 7 and 6. A `modules` list of yours on a profile without
a modules section (`slurm-generic`, `local`) is an error for now (same question 6).
Choose another profile explicitly; nothing is detected from the machine:

```bash
lkpr prep --site slurm-generic --ff ace --slab 4x4x8 --o2 4 --write ./run/
lkpr prep --site-file mysite.json --site mysite --config run.json --write ./run/
```

`--site-file` (repeatable) and `LKPR_SITE_PATH` (directories) only register
profile files; `--site` selects one. In a run config use `"site"` and
`"site_files"`; in the shell use `set site NAME`, `set site_file PATH` and
`show hpc` (name, source and SHA-256 of the profile). Built-in profiles are
`nus-pbs`, `slurm-generic` and `local`; the last two were checked only with
`bash -n`, shellcheck and stubbed failure-injection runs (stub `lmp`, `mpirun`,
`module`, `cp`, `mkdir`, `rm`), not run on a real cluster.

### Optional Rust CLI (`lkpr-rs`)

A separate, optional Rust front end drives the same Python backend. It does not
replace `lkpr`, and Python-only installs do not need Rust. Build it from source
(Linux tested):

```bash
cargo install --locked --path rust/lkpr-rs     # installs lkpr-rs into ~/.cargo/bin
lkpr-rs doctor --python /path/to/env/bin/python
lkpr-rs thermo-summary --python /path/to/env/bin/python --log log.lammps [--json]
lkpr-rs tui --python /path/to/env/bin/python [--log log.lammps] [--timeout 60]
```

The Python environment must have `lammpkeeper` installed; select it with
`--python` or `LKPR_PYTHON`. See [`docs/agent/UI-1.md`](docs/agent/UI-1.md).
`lkpr-rs tui` runs the same check and operation on an interactive screen
(needs a real terminal; exit 0 on quit, 130 on Ctrl-C, 2 without a terminal);
see [`docs/agent/UI-2.md`](docs/agent/UI-2.md).

## Explicit species and groups

Species selections are system-owned; they need not have a force-field name:

```python
from lammpkeeper.core import SpeciesMap

species = SpeciesMap.from_atom_types({2: 'A', 7: 'A', 9: 'B'},
                                     groups={'X': [2, 9]})
assert species.resolve('A') == frozenset({2, 7})
assert species.resolve('X') == frozenset({2, 9})
```

Post uses explicit input/data/dump labels and can load optional JSON groups with
`load manifest "lkpr-run.json"` in its shell or batch commands. Contradictory
explicit labels fail visibly; unresolved group references cannot drive analysis.
Manifests do not override LAMMPS units or force-field settings and are not written
or discovered automatically. Existing ACE spin presets and legacy mapping APIs
remain compatible. The existing `set types` command remains a warned manual
analysis-label override; input/data/dump load/unload expires it visibly, whereas
manifest/log changes retain it. Dump-only FF classification still has warned
heuristics (the warned ADR-0005 fallback that GEN-2 kept), so generic selection is
not complete FF generality.
See [`docs/agent/GEN-1.md`](docs/agent/GEN-1.md) for schema, commands and limits.

## Restricted-triclinic geometry

The post shell supports restricted LAMMPS `xy/xz/yz` cells with Cartesian
`x,y,z` coordinates for **RDF** and **constant-cell MSD**. PBC must come from dump
flags or explicit input boundaries; tilted cells do not infer it from a surface.
Unsupported tilted slab/O₂ analyses and plots fail visibly, so use individual
`analyze rdf` / `analyze msd` commands rather than `analyze all` for these cells.

Python callers can opt into `parse_dump(..., box_model=True)` or use
`read_data_file(...)` from `lammpkeeper.post.parsers`. Frames carry an immutable
`lammpkeeper.io.Box` in `frame['cell']`; compatibility bounds alone are not the
cell geometry. Legacy reader defaults remain orthogonal-only. General rotated
cells, scaled/unwrapped conversion, image reconstruction and deforming-cell
triclinic MSD are not supported. See [`docs/agent/GEN-3.md`](docs/agent/GEN-3.md)
for numerical limits, sampling assumptions and the approved API.

## Tests

```bash
HOME="$(mktemp -d)" pytest                       # if pytest is installed
HOME="$(mktemp -d)" python tests/run.py          # no pytest required; NumPy core
HOME="$(mktemp -d)" LKPR_SLOW=1 python tests/run.py # RDF/MSD goldens and oracle
```

The numeric regression uses the ACE example trajectory shipped in
`tests/fixtures/ace_examples/`. The latest whole-source review, English annotation
inventory, known open findings and verification limits are recorded in
[`docs/agent/REVIEW-20261028.md`](docs/agent/REVIEW-20261028.md), with the later
whole-code audits in [`docs/agent/AUDIT-20261101.md`](docs/agent/AUDIT-20261101.md) and
[`docs/agent/AUDIT-20261104.md`](docs/agent/AUDIT-20261104.md); fix status is tracked in
[`docs/agent/BACKLOG.md`](docs/agent/BACKLOG.md). Passing regressions
are not a claim that every scientific input or optional path is validated.

## Layout

```
lammpkeeper/            unified CLI (lkpr), router and hosted shell
  core/ io/ analysis/   generic species, geometry, readers and analyses
  forcefields/          force-field registry (JSON data)
  domains/              Fe-O domain pack (labels, constants, prep builders)
  common/               shared display, mapping, hosted-shell and legacy helpers
  prep/                 lammps-pre: cli.py, shell.py, recipes/, structure sources
  post/                 lammps-post: cli.py, shell.py, parsers.py, plotting.py ...
lammps_pre/             deprecated shim for lammpkeeper.prep
lammps_post/            deprecated shim for lammpkeeper.post
rust/lkpr-rs/           optional Rust CLI front end (drives the Python backend)
tests/                  regression suite + fixtures
MIGRATION.md            how the two originally-separate CLIs were unified (design record)
```

### Deprecated import paths

`lammps_pre` and `lammps_post` are compatibility shims until the next major
version. Importing either package emits one `DeprecationWarning` that names the
new package (`lammpkeeper.prep`, `lammpkeeper.post`). Every old module path
(`lammps_post.parsers`, `lammps_pre.shell`, `lammps_pre.state`, and so on) still
imports and is the same module object as the new one, so existing code and
monkeypatching through the old path keep working. Package constants such as
`lammps_post.VERSION` or `lammps_pre.A_FE_BCC` forward reads and writes to the
new location. The `python -m lammps_pre`, `python -m lammps_post`,
`lammps-pre.py` and `lammps-post.py` entry points are unchanged. New code should
import from `lammpkeeper.prep` and `lammpkeeper.post`; inside the repository,
nothing imports the legacy packages, so `python -W error::DeprecationWarning`
runs the new paths cleanly.

The optional native dump parser is now installed by `native/build.sh` into
`lammpkeeper/post/`; rebuild it after updating, since an object built into
`lammps_post/` is no longer loaded.

See [`MIGRATION.md`](MIGRATION.md) for the integration history and the
behavior-preservation decisions behind it.

## License

Licensed under either of the MIT license ([`LICENSE-MIT`](LICENSE-MIT)) or the
Apache License, Version 2.0 ([`LICENSE-APACHE`](LICENSE-APACHE)), at your option
(`MIT OR Apache-2.0`). The fixture files under
`tests/fixtures/ace_examples/` come from the ACE Fe-O potential's example bundle;
their own terms are not yet recorded (`docs/agent/PARENT-REPOSITORY.md`).
