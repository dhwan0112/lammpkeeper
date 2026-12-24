# Later move into a planned parent repository

The maintainer plans a later move of LammpKeeper into a planned parent
repository (2026-12-18). Nothing moves now. Structural work picks the option
that eases the move.

## Decided (2026-12-18)

- **License:** `MIT OR Apache-2.0`, applied on branch
  `chore/license-mit-apache` (ADR-0001 question 4 closed).
- **Timing:** LammpKeeper keeps its own repository and is developed there.

## Rules for structural items

- Until then, structural items follow four rules:
  1. All code stays inside the `lammpkeeper/` package. There are no new
     top-level directories.
  2. Package code never assumes it sits at the repository root: no
     repo-root paths, no `git rev-parse`. Data is package data, read with
     `importlib.resources`.
  3. Generic analyses take explicit parameters with the unit in the name
     (`dt_fs`, `cutoff_A`) and plain NumPy arrays.
  4. No new dependencies. Data files are JSON, not TOML or YAML.
- These rules apply to GEN-4 (domain pack split) and to the GEN-7 ADR
  (registry as package data).

## Open points

- `tests/fixtures/ace_examples` comes from the ACE potential's example bundle;
  its license terms are not yet recorded.
