# REV-GEOM-2: wrap_positions copies non-periodic components verbatim

Branch: `fix/rev-geom-2-wrap-nonperiodic` from `docs/adr-0006-accepted`. AUDIT-20261104 B-5, answer accepted 2026-12-24.

## Problem (measured)

`core.geometry.wrap_positions` rebuilt every component through fractional coordinates, so a non-periodic axis could differ from the input (9.1e-13 absolute on coordinates near 1e3 in a cell with lo (2, -3, 4), PBC (False, False, True)). The function has no production caller.

## Change

- Orthogonal cells: after the periodic fix-up, every non-periodic component is copied from the input unchanged (bit equal).
- Tilted cells: unchanged. A lattice shift along a periodic tilted axis moves the other Cartesian components by the tilt, so those components are not copied.
- Already-wrapped points still return the input unchanged.

## Tests

`tests/test_wrap_nonperiodic.py` (registered in `tests/run.py`): bit equality on non-periodic axes over three orthogonal cells and every PBC subset; periodic axes in [0, 1), lattice-vector shifts only, idempotent; tilted cell equals the fractional reference. Before the fix the bit-equality test failed with a 9.09e-13 difference; the other two passed. After: `test_wrap_nonperiodic`, `test_wrap_face`, `test_box_geometry` all pass (24 checks).

## Open

Full runner and slow goldens are run by the orchestrator.
