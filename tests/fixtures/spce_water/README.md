# SPC/E water reference system (GEN-8, reference system #2)

Small rigid-water box that is not Fe-O: different elements (O, H), a
non-ACE force field (generic `lj/cut/coul/long` plus PPPM), molecular topology
(exact molecule counts) and well-known literature numbers. It is the second
reference system of AGENTS.md section 7. Adding this directory was approved by
the maintainer decision of 2026-12-18 (`docs/decisions.tsv`, GEN-8).

## System and model

- 216 molecules, 648 atoms, cubic periodic box 18.644 A (density 0.9971 g/cm3,
  6 x 6 x 6 simple-cubic placement of randomly oriented molecules).
- SPC/E: H. J. C. Berendsen, J. R. Grigera, T. P. Straatsma, J. Phys. Chem. 91,
  6269 (1987), doi:10.1021/j100308a038. Charges O -0.8476, H +0.4238; O-H 1.0 A;
  H-O-H 109.47 degrees; Lennard-Jones on O only, epsilon 0.1553 kcal/mol,
  sigma 3.166 A (H has no LJ site).
- LAMMPS: `units real`, `atom_style full`, `pair_style lj/cut/coul/long 10.0`,
  `kspace_style pppm 1.0e-5`, `special_bonds lj/coul 0.0 0.0 0.0`, harmonic
  bond and angle styles (their constants only serve the minimisation),
  `fix shake 1.0e-6 20 0 b 1 a 1` (rigid water), `fix nvt` 300 K with a 100 fs
  damping time, timestep 2.0 fs.
- Protocol: minimise (flexible, 163 iterations), `velocity create 300 90210`,
  50000 steps (100 ps) equilibration with no dump, then 20000 steps (40 ps)
  production dumped every 250 steps (0.5 ps), 81 frames from step 50000 to
  70000. Seeds: `create_atoms` 48611, `velocity` 90210.

## Files

| File | Role |
|---|---|
| `in.spce` | generator input (no comment lines; explanations are here) |
| `spce_box.data` | empty box with the two atom types; Masses carry the element comments `# O` and `# H` |
| `spce_mol.txt` | SPC/E molecule template for `create_atoms ... mol` |
| `annotate_masses.py` | called by `in.spce` through `shell`; LAMMPS `write_data` drops the element comments, this adds `# O` and `# H` back to the Masses lines of `data.spce` |
| `data.spce` | final configuration (`write_data ... nocoeff`, atom_style full) |
| `traj.dump` | production trajectory, columns `id mol type element x y z`, wrapped coordinates, `ITEM: UNITS real`, `ITEM: TIME` |
| `log.lammps` | LAMMPS log of the committed run |

Sizes (measured): `traj.dump` 1.6 MB, `data.spce` 106 kB, `log.lammps` 32 kB,
everything else under 1 kB each; about 1.8 MB in total.

## Reproduce

```bash
cd tests/fixtures/spce_water
env -i HOME=$HOME PATH=/usr/bin:/bin lmp -in in.spce -log log.lammps
```

`env -i` was needed on planck because the LAMMPS binary there only works with a
clean environment. `in.spce` calls `python3` through the LAMMPS `shell` command.

## Provenance of the committed run

- LAMMPS 29 Aug 2024 Update 4, `~/lammps/bin/lmp` on planck (lab machine).
- Serial: 1 MPI task, 1 OpenMP thread, 1 core (the limit for this job was 4).
- Measured wall time 308 s by `date` around the run (LAMMPS reports 0:05:07):
  50000 equilibration steps 217 s, 20000 production steps 88 s, about 230
  timesteps/s.
- Thermo of the production phase (measured, 80 samples): mean temperature
  298.2 K, mean potential energy -2399 kcal/mol (-11.1 kcal/mol per molecule,
  in line with the published SPC/E value without the polarisation correction).

## Why the trajectory looks like this

- Coordinates are wrapped (no `ix iy iz`): `lammps_post` unwraps by the minimum
  image between consecutive frames, which is valid because a molecule moves
  about 1 A in 0.5 ps, far less than half the 18.644 A box.
- 40 ps at 0.5 ps spacing is enough to see the diffusive regime of the oxygen
  MSD (fit window 5 to 40 ps) while keeping the committed dump under 2 MB.
- Coordinates are printed with three decimals to keep the dump small; this is
  far below the thermal width of every checked peak.

## Tests using it

`tests/test_spce_water_reference.py`:

- loads input, data and dump through the shell with explicit metadata (species
  O and H from the data Masses comments and the dump `element` column, units
  real, dt 2 fs from the input, pair style classified generic);
- molecule count 216 from the dump `mol` column, each with one O and two H;
- rigid geometry (O-H 1.0 A, H-O-H 109.47 degrees) from the dump;
- O-O RDF first peak within 2.70-2.85 A (literature SPC/E about 2.75 A) and
  first minimum within 3.20-3.50 A;
- O-H RDF intramolecular peak at 1.0 A (0.90-1.10 A);
- oxygen MSD: log-log slope near 1 (diffusive) and self-diffusion coefficient
  within 1.5e-5 to 3.5e-5 cm2/s (SPC/E literature about 2.5e-5 cm2/s at
  300 K; finite-size correction of this 216-molecule box lowers the periodic-box
  value by roughly 0.4e-5 cm2/s, and the single-time-origin MSD of 216
  molecules has a statistical error of about 10 %; both are inferred
  estimates, not measurements).

Measured with `lammps_post` on the committed trajectory (RDF bin width 0.05 A,
values are bin centres): O-O first peak 2.725 A with g = 3.08, first minimum
3.375 A with g = 0.76; O-H intramolecular peak 0.975 A; oxygen D = 2.3e-5 cm2/s
(fit 5-40 ps; 2.2e-5 to 2.3e-5 for other fit windows), MSD(40 ps) = 56.4 A2,
log-log slope 0.98.

The RDF and MSD tests need `LKPR_SLOW=1`. Not covered here: a molecule count
through a generic molecule-tracking analysis (GEN-5) and `/verify-lkpr full`.
