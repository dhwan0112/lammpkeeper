# REV-IO-13: type masses that disagree within one species

## Scope

Issue draft 4 of 2026-10-31. External converters (phonopy, ASE, pymatgen) fill Masses from element symbols. The two fixture files `tests/fixtures/ace_examples/*/POSCAR_Fe3O4_FeM.lmp` give type 2 (Fe_down, Mn slot) the Mn mass 54.938045 while types 1 and 2 are both Fe in the ACE spin encoding (preset masses 55.845 for both). Dynamics run with such a file move Fe_down with a mass ratio of 0.984, about 0.8 % in vibrational frequency. Positional analyses (RDF, MSD, density, spin counts) do not read masses and are unaffected. Only a warning was in scope; fixtures, prep and mapping conventions are untouched.

## Design

- `SessionState.type_mass_mismatches()` takes `species_map.type_sets()` and `data_masses`. For every label with two or more types that have a mass, a spread above `TYPE_MASS_MISMATCH_AMU` (0.5, module constant in `lammps_post/state.py`) yields a message and a key (label, types, masses).
- `LammpsPostShell._warn_type_mass_mismatch()` runs at the end of every `do_load`, so data before or after input, dump or manifest gives the same result. It issues a RuntimeWarning and a `C.warn` line for keys not yet reported; the reported set resets when a data file is loaded or unloaded, so a load warns once and later loads of other sources do not repeat it.
- The ACE hint comes from `species_mass_hint` in `lammpkeeper/common/mapping.py`, built from `FORCE_FIELDS` and `_SPECIES_GROUPS` only when the group equals the preset group; generic code holds no element or force-field literal.
- A species map that cannot be built (pending manifest groups, conflicts) skips the check; the same error surfaces where the map is used.

## Decisions and rejected alternatives

- Warning, never an error and never a mass rewrite: masses are the user's data (AGENTS.md section 2).
- Compare types the species map already groups, rather than element symbols from Masses comments or numeric mass tables: no new literals, and ADR-0002 says masses are not used to infer species.
- Threshold 0.5 amu: larger than rounding differences between mass tables, far smaller than any real element gap (orchestrator decision).
- Rejected: check inside `read_data_file` (no species map there, order dependent); a prep-side mass override (generated inputs are a human gate).

## Verification

`tests/test_type_mass_mismatch.py` (7 tests): fixture warns with types 1 and 2 and both masses; equal masses silent; synthetic labels A/B warn; gap 0.4 silent and 0.6 warns; all 6 orders of data/input/dump warn exactly once; data alone silent; `read_data_file` masses, `data_masses`, total mass and species map unchanged. Before the change 6 of 7 failed (no warning, missing constant); after, all pass together with the related modules.

## Limits

- Only files with a species map that groups types are checked; a data file loaded alone, without input or dump evidence for ACE, is not.
- Types missing from Masses are not compared.
- Prep-side option to take preset masses for external data files is left to the maintainer.
