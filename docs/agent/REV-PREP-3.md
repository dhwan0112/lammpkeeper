# REV-PREP-3: the no-ASE Fe(100) slab matches ASE, and data files record the builder

## Scope

Review finding F-PREP-1: the same seeded 2×2×8 build with and without ASE
gave different Fe coordinates (first site `[1.435, 1.435, 0]` with ASE,
`[0, 0, 0]` without), while O and the box matched. The structure seed was not
enough to reproduce a starting structure, and no generated file said which
path built it (also AUDIT-20261104 D-6: seed and placement parameters recorded
nowhere). Approved under the AGENTS.md §8 gate for generated structures on
2026-12-18.

## Design

- The manual Fe(100) path now follows ASE's `bcc100` layout, read off ASE
  3.30.0: the top layer sits at the lateral origin and layers alternate
  downwards (layer `iz` is shifted by `a/2` when `nz - 1 - iz` is odd), atoms
  are ordered by layer, then y, then x, and the slab cell z length is
  `(nz - 1) a/2`. The ASE path is unchanged, so every structure built with ASE
  (the documented install) keeps its coordinates.
- `build_fe_slab` returns `builder` (`ASE <version> bcc<hkl>` or
  `manual bcc100 (ASE layout)`), carried by `BuildResult.builder`.
- `write_data_file` adds one comment line after the existing header:
  `# Builder: <builder> | seed <seed> | O2 bond <b> A, separation <s> A, vacuum <v> A`.

## Decisions and rejected alternatives

- Match the manual path to ASE, not the other way round: ASE structures are the
  ones published results were built from.
- Parity is within 1e-12 Å (ASE builds from fractional coordinates, so a few
  coordinates differ in the last bits); the written data files, which print
  8 decimals, are identical apart from the builder line.
- Rejected: recording the path only (leaves two different structures for one
  seed); making ASE mandatory (core installs stay NumPy-only).

## Verification

New `tests/test_builder_parity.py` (4 tests): literal bottom-layer and top
coordinates and the cell of the manual path without ASE; manual and ASE slabs
agree atom for atom within 1e-12 Å for sizes (2,2,8), (3,2,5), (4,3,1), (1,1,2)
and (10,10,12); ACE and ReaxFF data files from both paths differ only in the
builder line; the builder line records seed, bond, separation and vacuum.
0 of 4 before (the module needs `builder`), 4 of 4 after. The writer stub in
`test_prep_masses` gains the recorded fields. `test_audit_prep`,
`test_fair_comparison`, `test_o2_endpoints`, `test_prep_masses` and
`test_cli_flags` pass (41 with the new module).
