# GEN-8 — reference system #2: SPC/E water

Status: part a done on local branch `gen/gen-8-water-reference` (based on
`ec244c2`); part b open. System chosen by the maintainer on 2026-12-18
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
tests: 5 run in the fast suite (fixture completeness and size, no comment lines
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

## Part b: open

- Generic molecule count through the GEN-5 molecule-tracking analysis (does not
  exist yet); replace or complement the `mol` column count then.
- `/verify-lkpr full` on both reference systems (AGENTS.md section 9, layer 3),
  to run on dirac or planck.
