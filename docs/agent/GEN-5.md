# GEN-5: generic pair and molecule tracking; O2 detection becomes a preset

Status: done on local branch `gen/gen-5-molecules` (base `1d39316`, the GEN-4 tip); no push, no PR.
ADR-0001 already names `analysis/molecules`, so no new ADR is needed. No number changes on Fe-O.

## API (`lammpkeeper/analysis/molecules.py`, re-exported by `lammpkeeper.analysis`)

Frames are the existing frame dicts (`atoms` array, `box` or typed `cell`, `timestep`); `col_idx` maps
`type`, `x`, `y`, `z` and optionally `id`. Species are sets of type IDs; labels are the caller's.

| Function | Input | Output |
|---|---|---|
| `find_pairs(frame, col_idx, species_a, species_b, cutoff_A, pbc)` | one frame | `pair_rows` (n,2 rows of `atoms`), `pair_ids` (n,2, or `None` without an ID column), `distance_A`, `n_pairs`, `n_selected`, `n_unpaired` |
| `analyze_pairs(frames, col_idx, species_a, species_b, cutoff_A, dt_fs, pbc)` | frames | `time` (ps), `n_pairs`, `n_unpaired`, `n_selected`, `n_a`, `n_b`, `frac_paired`, `frac_unpaired`, `pair_rows`, `pair_ids` (per frame lists) |
| `find_molecules(frame, col_idx, species, bonds_A, pbc)` | one frame; `species` is `{label: type IDs}` (or a `SpeciesMap`), `bonds_A` is `{(label, label): cutoff_A}` | `atom_rows`, `atom_ids`, `molecule` (index per atom), `n_molecules`, `sizes`, `compositions` (per molecule, `(('A', 1), ('X', 2))` sorted by label), `size_histogram`, `composition_histogram`, `molecule_by_id` |
| `analyze_molecules(frames, col_idx, species, bonds_A, dt_fs, pbc)` | frames | `time`, `n_molecules`, `n_atoms`, per-frame `size_histogram`, `composition_histogram`, `molecule_by_id`, and `composition_counts` (one array per composition over frames) |

Semantics:

- Distances are strictly below the cutoff, with the periodic minimum image per axis of `pbc`.
- Pairing is the PHYS-3/PHYS-5 rule for any A-B: edges between an A atom and a B atom (the sets may
  overlap or be equal) are sorted by distance, then by the lower and higher sorted position, and accepted
  greedily when both atoms are free. Sorted position is the atom ID, or without IDs the canonical wrapped
  coordinates (x, then y, then z). Each atom is in at most one pair. This is not a maximum matching.
- Molecules are the connected components of the graph whose edge between two labelled atoms exists when their
  distance is below the cutoff of their label pair. Atoms of no label are ignored; a labelled atom with no
  bond is a molecule of size 1. Molecule indices follow the smallest sorted position of their atoms, so they do
  not depend on input row order.
- Labels must not share a type ID; a bond key naming an unknown label, a pair given twice (in either order),
  or a cutoff that is not finite and positive raises `ValueError`. So do bad `pbc`, `dt_fs`, duplicate or
  nonpositive IDs and nonfinite selected positions.
- Triclinic frames raise `ValueError` through `_orthogonal_box`, and an explicit `pbc` that disagrees with the
  frame `Box` raises, exactly as the O2 detector did. No exact triclinic MIC was added.
- Candidate search: `_rdf_candidate_pairs` called through the module attribute (AGENTS section 6) for more than
  20 selected atoms, the brute-force image loop otherwise or when SciPy is missing. Both give the same edges.
- Only NumPy; no shell or session object; names with units use `_A` (`cutoff_A`, `bonds_A`, `distance_A`).

## The O2 preset

`lammpkeeper.domains.fe_oxidation.o2.detect_o2_dissociation` keeps its name, signature and six return keys. It
validates `o_type` and calls `analyze_pairs(frames, col_idx, O, O, cutoff_A=bond_cutoff, ...)`, mapping
`n_pairs`, `n_unpaired`, `n_selected`, `frac_paired`, `frac_unpaired` to `n_o2`, `n_dissociated`, `n_total_o`,
`frac_in_o2`, `frac_dissociated`. The old body (with its docstring recorded in
`GEN-4-moved-docstrings.md`) lives on only as `tests/_o2_legacy.py`, the oracle of the equivalence test.

Differences visible to a caller, none of them in a result: error messages for a bad cutoff now read
`Pair detection: cutoff_A must be finite and positive`, a bad `dt_fs` names `Pair detection` instead of
`O2 detection`, and `o_type` is validated before `dt_fs`/`pbc`/the cutoff (all raise `ValueError` either way).

## Equivalence evidence

The generic code is a transcription of the old loop: same selection and ordering of atoms (ID argsort or
canonical-coordinate lexsort), same candidate search and radius `(1 + 1e-6) * cutoff + 1e-6`, same
`distance < cutoff` filter, same `np.lexsort((ib, ia, dists))` greedy order, same count arrays built from
Python lists. Role filtering is a no-op when A equals B.

`test_o2_preset_equals_legacy_implementation_on_random_periodic_frames` compares the frozen legacy function, the
preset and a mapped `analyze_pairs` call with `assert_array_equal` and dtype equality on all six keys over 1008
configurations: 1, 2, 7, 15, 21, 33 and 48 atoms; with and without an ID column; four `pbc` tuples; `o_type` as
int, set and list; cutoffs 1.0, 1.8 and 3.0 (on a 0.5 A grid, so equal-distance ties are common); IDs
shuffled against positions; coordinates displaced by several boxes; tree and forced fallback. A second test covers
default arguments and an empty frame list. All 13 existing O2 pairing, periodicity and endpoint tests and the
triclinic analysis tests pass unchanged.

## Tests (`tests/test_molecules.py`, registered in `tests/run.py`)

- A-B diatomic with known pairs across a periodic boundary, strict cutoff, ID tie order, global shortest-first
  against maximum cardinality, `pbc` per axis.
- X-A-X triatomics across x and z boundaries plus an X-A-B molecule, singletons, an unlabelled type, known
  size and composition histograms, ID-to-molecule assignment and numbering, the same frame with `pbc` off,
  and a three-frame series with an empty frame.
- Brute-force image oracles (images -1, 0, 1 enumerated independently of the production helper): 192 pair
  comparisons (A/B disjoint, equal, overlapping; four `pbc` tuples; 6 to 24 atoms) and 72 molecule comparisons.
- Fast equals slow: real `cKDTree` calls proven by a wrapping patch, then the helper patched to return `None`;
  pairs and molecules identical. Skipped without SciPy.
- Row-order invariance, no-ID canonical order, and loud failures (bad labels, bonds, `pbc`, `dt_fs`, IDs, NaN,
  triclinic, Box/PBC disagreement).

## Limits and later items

- Pair candidates are found over all selected atoms (union of A and B), then filtered by role; a very large B
  with a tiny A pays for B-B candidates. A cross-species tree query can replace it when a core neighbour module
  exists.
- The union-find and the greedy loop are Python loops over edges, as the O2 loop was.
- No shell command was added; exposing `analyze molecules` is left to a later item (new commands need a CHANGELOG
  entry). The dissociation command needs no routing: it still calls `detect_o2_dissociation`.
- Bond order, angles and lifetimes are not tracked; a molecule is purely a distance graph.
- Triclinic cells stay rejected (GEN-3 policy for these analyses).

## Measured results

- `tests/test_molecules.py`: 13 tests passed (pytest, about 13 s).
- Existing O2 and neighbour modules, unchanged: `test_o2_pairing` 13, `test_o2_periodicity` 15, `test_o2_endpoints` 4,
  `test_triclinic_analysis` 16, `test_gen4_domain_pack` 8, all passed.
- Fast suite `tests/run.py` on this branch: 965 passed, 0 failed, 2 skipped (the 2 skips are the opt-in `LKPR_SLOW=1` RDF/MSD
  checks). `LKPR_SLOW` and native runs are left for planck.
