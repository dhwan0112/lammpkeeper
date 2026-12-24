# REV-REF-5: CIF case and symmetry-site deduplication by distance

## Scope

Review notes (REVIEW-20261028): uppercase CIF loop headers failed visibly,
and symmetry-generated sites were deduplicated by rounding each wrapped
fractional coordinate to three decimals, so seam-adjacent duplicates
(0.0004 and 0.9996) survived while distinct interior sites closer than the
rounding could merge, neither measured in Å. The maintainer accepted the
recommended scope on 2026-12-18 (decisions.tsv).

## Design

- The symmetry-operation loop is matched case-insensitively (`LOOP_`,
  `_SPACE_GROUP_SYMOP_OPERATION_XYZ`, and an uppercase tag after the rows
  ends the loop), as the atom-site loop, scalar tags and site declarations
  already were. CIF 1.1 data names are case-insensitive.
- `_expand_symmetry(asym_atoms, symops, cell)` now needs the cell. A generated
  site of an element is a duplicate of an earlier one of the same element when
  their minimum-image Cartesian distance is below `DUPLICATE_SITE_A = 0.01 Å`
  (nearest of the 27 neighbouring images of the rounded fractional difference).
  A pair closer than `MIN_SITE_SEPARATION_A = 0.5 Å` that is not a duplicate
  raises `ValueError` naming both sites and the distance (disorder or
  inconsistent coordinates). Different elements are never merged.
- The first generated representative is kept, in the same traversal order.

## Decisions and rejected alternatives

- 0.01 Å is far above the rounding of published coordinates and far below any
  real separation; 0.5 Å is below every bonded distance of the supported
  chemistry. Anything in between is reported, not guessed.
- Rejected: keeping three-decimal rounding; a single tolerance without the
  rejection band (would merge or keep near-collisions silently).

## Verification

New `tests/test_cif_case_seam.py` (7 tests): uppercase and mixed-case symmetry
loops; an uppercase tag ends the symmetry rows; a seam pair 0.004 Å apart
merges into one site; a pair 0.08 Å apart raises; 0.6 Å apart is kept;
different elements on one site stay separate; built-in crystals keep their
site counts (2, 8, 30, 56). 4 of 7 fail before, 7 of 7 after. The built-in
crystals are identical before and after (all coordinates compared), and the
hematite digest in `test_symop_grammar` is unchanged; that module's direct
calls now pass a cell. `test_audit_references_plots`, `test_cell_validation`,
`test_symop_grammar`, `test_reference_images` and `test_verify_refs` pass
(46 with the new module).
