# AUDIT-20261104 area B, P3 findings (B-3, B-4, B-7, B-8; B-5 and B-6 open)

## Done

- B-3 (REV-ANALYSIS-13): `analyze_charge_z` counts selected atoms outside the half-open `[zlo, zhi)` and warns once per frame; cell-only frames use `cell.bounds`; no bounds at all raises a ValueError naming `box`/`cell`. In-box values and result keys are unchanged.
- B-4 (REV-REF-6): `parse_cif` without `_atom_site_type_symbol` uses the leading element symbol of the label, validated against a built-in periodic table.
- B-7 (REV-ANALYSIS-14): `SpeciesMap.__hash__` and `__reduce__`.
- B-8 (REV-REF-7): already fixed on this HEAD. The references module no longer mentions 2.87; `plotting.py` keeps 2.87 as a plot bin size.

## Questions for the maintainer

1. B-5: `core.geometry.wrap_positions` re-derives non-periodic components through fractional coordinates (ulp-level change, about 1e-15 A) and has no production caller (only `tests/test_box_geometry.py`, `tests/test_wrap_face.py`, ADR-0003 and REV-GEOM-1 refer to it; `analyze_msd` has its own step). Options: (a) keep as is and document the ulp contract; (b) change it to copy non-periodic components verbatim (behaviour change of a public function, wrap tests to re-check); (c) remove it (needs the AGENTS.md §8 deletion decision and test edits). Follows: (b) or (c) are small but touch ADR-0003 text.
2. B-6: empty selections give 0.0 in charge evolution (avg/max), OAR and OR but NaN in penetration. Options: (a) keep and document; (b) NaN everywhere (plots then show gaps, which is the honest picture); (c) keep 0 and add a boolean `empty` mask per frame. Follows: (b) changes `test_valid_region_empty_population_keeps_zero_results` and related expectations, shell exports and plots (NaN handling in csv/latex), and possibly the meaning of saved recipes; (c) adds a key only.
