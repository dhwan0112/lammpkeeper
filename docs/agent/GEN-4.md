# GEN-4: generic analyses and the `fe_oxidation` domain pack

Status: done on local branch `gen/gen-4-fe-oxidation-pack` (base `ec244c2`); no push, no PR.
Placement follows accepted ADR-0001, so no new ADR is needed. Nothing here changes a number:
every GEN item is value-preserving on Fe-O.

## Design pass

### Inventory: what moves where

| Old place (`lammps_post/`) | New place | Re-exported at the old path |
|---|---|---|
| `analysis.py`: `_type_ids`, `_typed_cell`, `_cell_periodic`, `_guard_slab_frame`, `_orthogonal_box`, `_require_finite_*`, `_is_real`, `_finite_param`, `_dt_param`, `_range_param`, `_count_param` | `lammpkeeper/analysis/validation.py` | yes, private names included |
| `compute_rdf` (generic body), `_rdf_candidate_pairs`, `_check_rdf_image_range`, `_RDF_MAX_IMAGE`, `rdf_incomplete_from` | `lammpkeeper/analysis/rdf.py` | yes, except `compute_rdf` (see below) |
| `compute_density_profile`, `_density_options` | `lammpkeeper/analysis/density.py` | yes |
| `analyze_msd`, `MSD_FRAMES`, `describe_msd_convention`, `_msd_atom_masses` | `lammpkeeper/analysis/msd.py` | yes |
| `describe_frame_window`, `describe_time_basis` | `lammpkeeper/analysis/describe.py` | yes |
| `analyze_structure`, `analyze_stage_performance` | `lammpkeeper/analysis/structure.py`, `thermo.py` | yes |
| `analyze_charge_evolution`, `analyze_charge_z`, `compute_or` | `lammpkeeper/domains/fe_oxidation/charge.py` | yes |
| `compute_oar`, `analyze_penetration`, `_trend`, `_profile` | `.../fe_oxidation/penetration.py` | yes |
| `analyze_spin_evolution` | `.../fe_oxidation/spin.py` | yes |
| `detect_o2_dissociation` | `.../fe_oxidation/o2.py` | yes |
| `compute_rdf` with the Fe/O label defaults | `.../fe_oxidation/rdf.py` | `lammps_post.analysis.compute_rdf` is this wrapper |
| `__init__.py`: `Q_OXIDIZED_E`, `SURFACE_OFFSET_A`, `NEAR_SURFACE_A`, `O2_BOND_CUTOFF_A` | `.../fe_oxidation/constants.py` | `lammps_post.<name>` re-imports them |
| `references.py` (whole file, `git mv`) | `.../fe_oxidation/references.py` | `lammps_post.references` is a `sys.modules` alias of the new module |
| `plotting.py`: preset label sets and element tuples of `resolve_plot_species`, `CLR` Fe/O palette slots, oxide bond markers, Fe-specific titles and legends | `.../fe_oxidation/labels.py` | `plotting.py` imports them; nothing was renamed |

The plot functions themselves (`plot_charge_evolution`, ...) stay in `lammps_post/plotting.py`:
moving 2300 lines of plotting is outside the GEN-4 text ("plot labels") and belongs with GEN-9.

### How domain constants reach generic code

They do not. `lammpkeeper/analysis` and `lammpkeeper/core` import no domain module and no
`lammps_post` module (test-enforced). The generic code takes explicit parameters
(`type_a`/`type_b`/`species_type` selections, `pbc`, `dt_fs`, `z_range`, `r_max`). Domain defaults
live in the pack: the domain functions import `Q_OXIDIZED_E` and friends and use them as defaults of
their own parameters (`q_thr=Q_OXIDIZED_E`, `bond_cutoff=O2_BOND_CUTOFF_A`).

The one generic function with domain defaults was `compute_rdf` (`label_a='Fe'`, `label_b='O'`).
The generic function now defaults both labels to `None` and then derives them from the type selection
(`'1-2'`, `'1+2-3'`). `lammpkeeper.domains.fe_oxidation.rdf.compute_rdf` has the old signature with the
old `Fe`/`O` defaults and delegates; `lammps_post.analysis.compute_rdf` is that wrapper, so every legacy
caller sees the old label.

### Choices made (reversible, also in `docs/decisions.tsv`)

- `detect_o2_dissociation` goes to the domain pack: its name, its `O2_BOND_CUTOFF_A` default and ADR-0001
  ("O2 presets") make it domain code. GEN-5 will add the generic pair/molecule tracking and turn this into a preset.
- `_rdf_candidate_pairs` stays beside `compute_rdf` and the O2 detection calls it through the module
  attribute, so one patch target (`lammpkeeper.analysis.rdf._rdf_candidate_pairs`) covers both.
- `lammps_post.references` is a module alias (not a star re-export) so private helpers, attribute patching
  and `parse_cif` stay one object. `parse_cif` (generic CIF reading) moved with the file; splitting it out
  is left for a later item.
- Moved code lost docstrings and comments; they are kept in `docs/agent/GEN-4-moved-docstrings.md`.
  An AST comparison of the references file (docstrings removed) shows no code change.
- 11 test files patched `_rdf_candidate_pairs` on `lammps_post.analysis`; they now patch the module that
  owns it (string targets, so the tests still import without NumPy). Expected values are unchanged.
  Side effect: `test_species_selection` now exercises the cKDTree-versus-fallback comparison it was meant to
  (34 passed + 3 skipped before; 37 passed after), because the old patch no longer reached the code.
- `pyproject.toml` lists the new packages `lammpkeeper.analysis`, `lammpkeeper.domains`,
  `lammpkeeper.domains.fe_oxidation`.

### Choices that make a later move into a planned parent repository easy

1. All new code is inside `lammpkeeper/`; no new top-level directory, no data folder.
2. Domain data (thresholds, labels, bond markers, crystal database) is Python source; nothing reads
   a path relative to the repository root. The new package code uses no repository-root assumption.
3. The generic analyses take plain NumPy arrays and dicts of frames and explicit parameters, with units in
   the names where the parameter is new (`threshold_e`, `z_A` in `labels.py`); public parameters were not renamed.
   No analysis imports a shell or session object.
4. No new dependency.

## Result

- `grep -n "Fe\|'O'" lammpkeeper/analysis lammpkeeper/core` is empty (`tests/test_gen4_domain_pack.py` checks it).
- `tests/test_gen4_domain_pack.py` (registered in `tests/run.py`): identity of every moved name under the old
  and new path, analytic RDF/MSD/density results on a synthetic `A`/`B` system, the Fe/O label wrapper, and the
  grep rule plus "no import of `lammps_post` or the domain pack" in the generic layers.
- Not changed: fixtures, goldens, CLI flags, public function names and signatures.

## Open questions

None that block GEN-4. For the maintainer, later: whether the plot functions themselves should move into the
pack under GEN-9, and whether `parse_cif` should become a generic `io` reader.
