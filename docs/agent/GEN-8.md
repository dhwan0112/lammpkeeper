# GEN-8 — reference system #2: SPC/E water

Status: parts a and b done on local branch `gen/gen-8-water-reference` (layer 3
pending, run by the orchestrator on planck). System chosen by the maintainer on 2026-12-18
(`docs/decisions.tsv`, GEN-8); the section 8 fixture gate is covered by that
decision.

## Part a: fixture and behaviour tests

What was generated (`tests/fixtures/spce_water/`, details in its `README.md`):
216 rigid SPC/E molecules (648 atoms), 18.644 A cubic box, `units real`,
`atom_style full`, `lj/cut/coul/long 10.0`, PPPM 1e-5, SHAKE, NVT 300 K,
dt 2 fs; 100 ps equilibration not dumped, 40 ps production dumped every 0.5 ps
(81 frames, `id mol type element x y z`). Model source: Berendsen, Grigera,
Straatsma, J. Phys. Chem. 91, 6269 (1987), doi:10.1021/j100308a038. The repo
has no bibliography file, so the citation lives in the fixture README and here.

How: `in.spce` builds the box with `create_atoms ... mol` from `spce_mol.txt` on a
simple-cubic lattice (seeds 48611 and 90210), minimises, equilibrates and
produces, then writes `data.spce`; `annotate_masses.py` (called through the
LAMMPS `shell` command) restores the `# O` and `# H` comments on the Masses
lines because `write_data` of LAMMPS 29 Aug 2024 Update 4 drops them.

Measured cost (planck, `~/lammps/bin/lmp` 29 Aug 2024 Update 4, clean `env -i`
environment, folder `~/lkpr-verify/gen8-water/`): a 3000-step timing run took
15 s serial (234 steps/s), predicting about 300 s for the 70163 steps. The full
run used 1 MPI task, 1 core, and took 308 s wall (LAMMPS: 0:05:07). Nothing else
of the `kim` account was running (checked with `ps -u kim` first). MPI was not
needed, so the lgff `mpirun` question did not arise.

Fixture size (measured): `traj.dump` 1.6 MB, `data.spce` 106 kB, `log.lammps`
32 kB, the rest under 1 kB each.

Measured through `lammps_post` (load order input, data, dump `--all-columns`):

| Quantity | Measured | Test window |
|---|---|---|
| O-O g(r) first peak (bin 0.05 A) | 2.725 A, g = 3.08 | 2.70-2.85 A |
| O-O g(r) first minimum | 3.375 A, g = 0.76 | 3.20-3.50 A |
| O-H intramolecular peak | 0.975 A | 0.90-1.10 A |
| O self-diffusion D (MSD fit 5-40 ps) | 2.3e-5 cm2/s | 1.5e-5 to 3.5e-5 |
| MSD(40 ps), log-log slope 5-40 ps | 56.4 A2, 0.98 | 0.85-1.15 |
| molecules in dump `mol` column | 216, each 1 O + 2 H | exact |
| O-H length, H-O-H angle (last frame) | 1.0 A, 109.47 deg (SHAKE) | 1.0 +- 0.005, 109.47 +- 0.1 |

Thermo of the production phase (measured): mean T 298.2 K, mean potential energy
-2399 kcal/mol, which is -11.1 kcal/mol per molecule.

Tests: `tests/test_spce_water_reference.py` (registered in `tests/run.py`), 8
tests at the end of part a (11 after part b): 5 run in the fast suite (fixture completeness and size, no comment lines
in the generator files, explicit-metadata load, molecule count, rigid
geometry); the O-O RDF, O-H RDF and MSD tests need `LKPR_SLOW=1` (about 3 s
together). With `LKPR_SLOW=1`: 8 passed. The MSD and RDF assertions are
behaviour checks against literature scale and exact counts, not goldens; no
golden hash was added.

### Findings about lkpr on this system

lkpr loaded and analysed the system without any workaround: the `atom_style full`
data file, real units, the `lj/cut/coul/long` pair style (classified generic,
explicit), the `element` column and the type species from `Masses` comments all
work. Observations, none fixed in this part:

1. `detect_forcefield` warns "Dump forcefield/units/timestep are heuristic
   guesses: hdnnp, metal, dt_fs=1.0" while loading the dump even when input
   metadata was loaded first and overrides the guess (the load banner then says
   `GENERIC [explicit] (real units [explicit], dt=2.0 fs [explicit])`). The
   warning is misleading in that case. Not changed: it is a shell/parser warning
   policy question outside this item.
2. The `mol` column is dropped from a normal dump load ("Not loaded (unused by
   analyses): mol"); it needs `--all-columns`. This is documented behaviour, but
   a generic molecule-count analysis (GEN-5) will have to request it.
3. The LAMMPS `write_data` of the used build drops element comments in Masses;
   the helper script covers this for the fixture.

## Part b: generic molecule count and the verifier on both systems

### Molecule count through the generic analysis

Three tests were added to `tests/test_spce_water_reference.py` (11 tests in the
module now; with `LKPR_SLOW=1`: 11 passed in 7.4 s, of which the one-time load
is about 5 s; the new tests take 0.55 s, 0.3 s and under 0.3 s, so none is
marked slow and all run in the fast suite):

- `test_spce_generic_molecule_count_matches_mol_column`: runs
  `lammpkeeper.analysis.molecules.analyze_molecules` over all 81 frames with
  species `{name: {type}}` built from `state.atom_types` (the metadata gives
  `{1: 'O', 2: 'H'}`; the test asserts the names, so no type number is written
  in it), bonds `{('O', 'H'): 1.2}`, `pbc=state.pbc` (resolved from the dump
  boundary, `(True, True, True)`) and `dt_fs=state.dt_fs`. Measured on every
  frame: 216 molecules, 648 atoms, composition `(('H', 2), ('O', 1))` for all
  216, size histogram `{3: 216}`, and the atom to molecule map equals the dump
  `mol` column up to relabelling (a bijection between 216 found labels and 216
  `mol` values).
- `test_spce_generic_molecule_cutoff_has_margin`: on the last frame cutoffs 1.1
  and 1.5 A give the same 216 molecules (each found molecule holds one `mol`
  value) and 2.2 A merges molecules (fewer than 216), so 1.2 A is not a tuned
  edge value.
- `test_spce_generic_oh_pairs_follow_molecules`: `analyze_pairs` O-H at 1.2 A
  gives 216 pairs, 216 O, 432 H and 216 unpaired H on every frame, every atom
  in at most one pair, and on frames 0, 40 and 80 both atoms of every pair share
  a `mol` value. It adds a check of the pairing rule on a case with a known
  answer (each O has two equivalent H at 1.0 A, one stays unpaired), so it was
  kept.

Cutoff 1.2 A: the rigid SPC/E O-H bond is 1.0 A (SHAKE, measured 1.0 +- 0.005 in
part a), the O-H RDF has no weight between 1.2 and 1.5 A (part a assertion
`g < 0.01`), and the nearest intermolecular O...H contact (hydrogen bond) peaks
near 1.8 A. The cutoff lies in the empty gap, 0.2 A above the bond and 0.6 A
below the first hydrogen-bond contacts.

Part a note 2 (the `mol` column needs `--all-columns`) is still true and is used
here only as the independent reference; the generic analysis itself needs just
id, type and positions. The element names `O` and `H` appear only in the test
and in the verifier helper; the generic code stays element-free.

### Verifier

Two verifiers exist and are different programs: `/verify-lkpr`
(`.cursor/skills/verify-lkpr/scripts/verify.sh`, the one the BACKLOG row and
AGENTS.md section 9 name) and `.claude/skills/verify` (`verify_refs.py` with JSON
reference values, no shared code). Only the first was changed; see
`docs/decisions.tsv`.

`verify.sh full` now, after the unchanged Fe-O drive and prep smoke, also:

1. loads `in.spce`, `data.spce` and `traj.dump --all-columns` in one batch,
   runs `analyze rdf O-O` and `analyze msd --species O`, plots `rdf O-O`,
   `msd O`, `snapshot` and `structure` (needs matplotlib), exports both results
   to CSV (needs pandas) and the session summary; it requires the summary to
   hold `--- rdf_O-O ---` and `--- msd_O ---` and the four PNGs and two CSVs to be
   non-empty; missing matplotlib or pandas gives a named SKIP;
2. runs `scripts/water_molecules.py`, the same molecule check as the test, over
   all frames;
3. records `PASS|FAIL water-post` and `PASS|FAIL water-molecules`, plus an
   explicit `SKIP water-domain-analyses` line saying OAR, penetration, charge,
   spin and O2 dissociation are Fe-O domain analyses and not applicable to the
   generic system (`analyze all` itself fails on water with "Unknown species
   'Fe'", which is why the water drive names its analyses);
4. writes `systems.txt` into the evidence directory with one status line per
   system (`fe_oxidation ...`, `spce_water ...`) and keeps `water-post.log`,
   `water-molecules.log` and `water-summary.txt` there.

Quick mode is unchanged except for one extra line, `SKIP water ... full mode
only`. The Fe-O record names and checks are untouched. Locally checked (not the
full mode, which is layer 3): shellcheck at severity warning is clean, the water
block extracted from the script and run with stubs gives PASS for both water
records and FAIL for `water-post` when the RDF species is made wrong, and the
quick mode result is in the report of the commit.

### Still open

- Layer 3: LKPR_SLOW in NumPy and native mode and `/verify-lkpr full` on
  planck (orchestrator).
- Optional later: a water entry in the `.claude/skills/verify` reference runner
  with committed values, and a shell command for the molecule count (the count
  runs through the library only).
