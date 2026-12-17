# REV-ANALYSIS-11: opt-in comoving frame and COM removal for MSD

Status: implemented on branch `fix/rev-analysis-11-msd-comoving`, not committed or pushed.
Source: AUDIT-20261104 finding B-1; issue draft 2 of 2026-10-31 (option b plus a COM option).

## Scope

`analyze_msd` accumulates lab-frame displacements of wrapped positions. Under a barostat an atom fixed in fractional coordinates still moves by s*(L'-L), so a static lattice with box 10 -> 10.2 -> 10.4 A shows MSD growing as the squared box change although nothing moves. Both fixes are options; the defaults stay lab frame without COM removal (changing a default is a human gate), so values, goldens and the verify skill's `variable_box_msd` expectation stay valid.

Out of scope: deforming triclinic cells (still rejected), multiple time origins, diffusion fits.

## Design

- `analyze_msd(..., frame='lab'|'comoving', remove_com=False, masses=None)`. Invalid `frame` or non-bool `remove_com` raise ValueError before any frame is read.
- comoving, orthogonal cells: on each periodic axis the step is `ds = s_cur - s_prev` with `s=(x-lo)/L` per frame, MIC by `ds -= round(ds)`, converted with the first frame's length on that axis. Non-periodic axes keep the lab displacement. If the box on an axis equals the first frame's in both the previous and current frame, the historical arithmetic is used, so constant boxes are bitwise equal to lab.
- comoving, constant triclinic cell: equals lab (the cell is constant, so there is no affine motion); the existing check still rejects deforming cells.
- remove_com: all atoms present in the first frame are tracked by ID through the same unwrapping; each frame the mass-weighted mean displacement is subtracted before the selected cohort is averaged. Mass of an atom is by its type in the first frame (the cohort rule), so type swaps do not change weights. `masses` is a dict type -> mass; the shell passes `state.data_masses` (the data-file Masses). A missing dict, a type without mass or a nonpositive mass raises, naming the types. A missing atom raises even if unselected, since COM needs the whole system.
- Result key `msd_convention` = `{'frame', 'remove_com', 'reference_lengths'}` (reference lengths only for comoving, None on non-periodic axes). `describe_msd_convention` renders it for the export header (`# ` csv, `% ` latex, summary) and `plot_msd` appends "(comoving frame, COM removed)" to the title only when non-default.
- Shell: `analyze msd [--species X] [--frame lab|comoving] [--remove-com]` via `_parse_msd_options`; repeated or unknown options still raise after invalidating the requested cache key.

## Decisions

| Choice | Rejected alternative |
| --- | --- |
| First frame's box length for the Angstrom conversion | Mean or current length: not tied to the displacement reference; a first-frame length makes the result the displacement in the initial cell |
| `msd_convention` always in the result | Only when non-default: exports of default runs would silently omit the convention; costs one schema key in two tests |
| Same cache key `msd_<label>` | Suffixed keys: plot/export prefix matching would need changes; the convention is on the result |
| COM of all atoms, first-frame types | COM of the selection only (hides collective drift of the rest); current-frame types (type swaps change weights) |
| Raise on missing masses | Equal weights fallback (forbidden by the design) |
| Triclinic comoving = lab | Reject: harmless and consistent, the cell is constant |
| Golden slow test hashes `time` and `msd` | Re-baselining: hashes stay identical to the committed ones |

## Verification (measured)

- `tests/test_msd_comoving.py`: 1 of 18 pass before the change (the bad-input rejection test), 18 of 18 after. Analytic cases: static lattice lab MSD = mean(sum s^2)*(dL)^2 and comoving 0; constant box with boundary crossings comoving == lab; scaling box with a known fractional step across the boundary; uniform translation with and without COM removal; hand-computed mass-weighted COM correction with a subset; non-periodic z; ID tracking with type swaps; missing masses; shell options, exports and plot title.
- Modules with 0 failures: test_msd 29, test_analysis_params 11, test_triclinic_analysis 16, test_triclinic_session 19, test_audit_analysis 18, test_audit_workflow 14, test_output_failures 7, test_dt_provenance 8, test_species_selection 37, test_spin_species 8, test_periodicity 8, test_session_metadata 27, test_slab_reference 10, test_species_plot_labels 4, test_stale_cache 8. test_regression_numeric: 1 pass, 1 named skip (LKPR_SLOW).
- Existing tests touched: test_species_selection's return-key schema learns `msd_convention`; the slow golden test hashes `time` and `msd` only.

- Orchestrator check on kramers (light, 7 s, MSD part only, RDF not run): on the ACE fixture (350 frames, `pbc=(True, True, True)`), the default `analyze_msd` of the new code is bitwise equal to the previous commit's for O and Fe_up and matches `GOLDEN_SLOW['msd_O']` and `GOLDEN_SLOW['msd_FeUp']`. With `frame='comoving'` the end MSD is 0.04990 Å² for O (lab 0.04991) and 0.04199 Å² for Fe_up (lab 0.07462): on this NPT fixture the affine box scaling is about 44 % of the lab Fe_up value (measured).

## Limits

- The full slow golden (`LKPR_SLOW=1`, including the RDF fingerprint) was not run; it is NSCC-only.
- Reference length is the first analysed frame; a trajectory started after strong compression reports displacements in that cell.
- Deforming triclinic cells remain unsupported.
- `remove_com` under `frame='lab'` and a variable box removes only the mean of the affine drift, not the scaling of individual atoms; combine with `comoving` for solids under NPT.
- COM removal needs data-file masses; a dump-only session has none and the shell says so.
- The docstring of `analyze_msd`, the docstring of its `box_lengths` helper were deleted (the former described the removed limitation); usage is in this file and the CHANGELOG.
