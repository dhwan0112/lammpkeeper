# REV-IO-14: guess warning for fields the input already resolves

## Scope

Found while loading the SPC/E water reference: `load dump` after `load input` (units real, pair_style lj/cut, timestep 2.0) printed "Dump forcefield/units/timestep are heuristic guesses: hdnnp, metal, dt_fs=1.0" although the session banner showed the run as explicit. The warning was raised inside `detect_forcefield`, before `_publish_metadata` knew which fields the explicit input covers. The ACE fixture input (`tests/fixtures/ace_examples/regular_MD/run_md.lammps`) showed the same.

## Design

- `detect_forcefield(columns, col_idx, frames, warn=True)`: direct callers keep the warning; `do_load` passes `warn=False`.
- `LammpsPostShell._warn_dump_guesses()` runs at the end of the metadata/species step of `do_load` and reads `state.run_metadata`. Fields with status `guessed` (ff_family, units, dt_fs) are named as forcefield/units/timestep. All three guessed: the old text verbatim. A subset: the same sentence with only those names and `name=value` pairs. None: no warning.
- Numeric results, resolution order, CLI flags and generated inputs are untouched.

## Decisions and rejected alternatives

- Warn from the published provenance, not from a second resolution: one source of truth (ADR-0005).
- Input loaded after the dump does not re-warn; the warning already appeared at dump load.
- Rejected: silencing the warning whenever any input is loaded (a partial input still leaves guessed fields).

## Verification

`tests/test_guess_warning.py` (5 tests): explicit input then dump silent; dump then input warns once with the full text; dump only exact old text; pair_style-only input names units alone; ACE fixture input then dump silent. Before the fix 3 failed and 2 passed; after, 5 pass. `test_session_metadata`, `test_dump_step_order`, `test_type_mass_mismatch`, `test_dump_units_time`, `test_species_session`, `test_audit_parsers`, `test_dt_provenance` and `test_log_timestep` pass.

## Limits

- The "atom labels" part of the sentence is kept as before whenever the warning is printed; it is not dropped when only labels are heuristic.
