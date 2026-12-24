# Waiting for the maintainer

The one place for questions only the maintainer can answer (`CLAUDE.md`,
"Autonomous work", rule 3). Work continues on everything else meanwhile.
Updated 2026-12-24. Earlier versions of this file (2026-12-17 to 2026-12-19)
are in git history; their decisions are in `docs/decisions.tsv`.

## Done on 2026-12-24 (answer "둘 다 이대로 진행", 12:54 KST)

The question was: push the 27 waiting branches as PRs, accept the GEN-7 design
(ADR-0006), and take the recommended answer to the remaining questions. Merging
was not part of it; nothing was merged.

- Before pushing, all 73 commits of items 1 to 27 (patches, including content
  added and later removed, and messages) were checked for passwords, tokens,
  keys, personal data, lab-server access data and research data that should not
  be public. Nothing of that kind was found in items 1 to 13. Host names
  (dirac, planck, pauli, kramers, NSCC) and the maintainer's e-mail address were
  already public on `main`.
- Items 1 to 13 are open as PRs #114 to #126, each based on the branch below it
  (table below). Items 14 to 27 are held: question 1.
- ADR-0006 is accepted with the recommended answers to its questions 1 to 8.
- GEN-7 steps S0 to S8 and GEN-9 are implemented on local branches; the
  recommended answers to the remaining questions are implemented where they
  needed code (D-11 option (b), D-13, B-5, B-6, E-8 items 3 and 4) or recorded
  (D-9, D-12, D-R5, A-3, comma splitting).

## Open PRs, merge in this order

Pushed and checked by the pre-push hook (fast suite and Rust, 0 failed on every
push). Each PR from #114 on is based on the branch of the PR above it, so it
shows only its own commits. The repository does not delete branches on merge:
after merging one, delete its branch (GitHub then retargets the next PR) or set
the next PR's base to `main`.

| PR | Branch | Item |
|---|---|---|
| #104 to #113 | (2026-12-18 stack) | unchanged, see their descriptions |
| #114 | `fix/rev-prep-9-staged-input-links` | 1, REV-PREP-9 |
| #115 | `fix/rev-prep-10-signal-copyback` | 2, REV-PREP-10 |
| #116 | `fix/rev-test-1-oracle-bounds` | 3, REV-TEST-1 |
| #117 | `fix/rev-ui-7-export-provenance` | 4, REV-UI-7 |
| #118 | `docs/answers-20261218` | 5 |
| #119 | `fix/rev-prep-5-runlog-symlink` | 6, REV-PREP-5 |
| #120 | `fix/rev-prep-8-exclusive-claim` | 7, REV-PREP-8 |
| #121 | `fix/rev-prep-2-boundary-protocol` | 8, REV-PREP-2 |
| #122 | `fix/rev-prep-6-o2-endpoints` | 9, REV-PREP-6 |
| #123 | `fix/rev-prep-3-builder-parity` | 10, REV-PREP-3 |
| #124 | `fix/rev-ref-5-cif-case-seam` | 11, REV-REF-5 |
| #125 | `fix/rev-ui-5-batch-recipes` | 12, REV-UI-5 |
| #126 | `docs/waiting-20261218` | 13 |

## Local branches, not pushed

One linear stack on top of item 13, in this order. Items 14 to 27 are listed in
the 2026-12-19 version of this file.

| # | Branch | Tip | Item |
|---|---|---|---|
| 14 to 27 | `docs/handoff-20261218b` ... `docs/waiting-20261219` | `2cc4772` | held, question 1 |
| 28 | `docs/adr-0006-accepted` | `0e90c91` | ADR-0006 accepted, 2026-12-24 decisions |
| 29 | `fix/rev-prep-17-seeds-from-seed` | `fa803e5` | REV-PREP-17 = D-13: ACE seeds derived from SEED (changes every ACE input) |
| 30 | `gen/gen-7-s0-baseline` | `e0c0779` | GEN-7 S0: byte-identity proof of today's prep output |
| 31 | `gen/gen-7-s1-registry` | `6ff46f8` | S1: JSON force-field registry `lammpkeeper.forcefields` |
| 32 | `gen/gen-7-s2-presets-view` | `9cd7a54` | S2: `FF_PRESETS` derived from the registry |
| 33 | `gen/gen-7-s3-templates-registry` | `1192007` | S3: templates and writers read the registry entry |
| 34 | `gen/gen-7-s4-structure-placement` | `dfcceb2` | S4: structure sources and `place_molecules` |
| 35 | `gen/gen-7-s5-fe-oxidation-recipe` | `8b10da3` | S5: recipe interface; Fe-O prep in `domains/fe_oxidation` |
| 36 | `gen/gen-7-s6-cli-recipe` | `6cb79a4` | S6: `--recipe`, `--config`, `--ff-file`, shell commands |
| 37 | `gen/gen-7-s7-manifest` | `6316bd2` | S7: optional `lkpr-run.json` behind `--manifest` |
| 38 | `gen/gen-7-s8-generic-md` | `684190e` | S8: `generic_md` recipe, LJ argon example |
| 39 | `gen/gen-9-package-layout` | `b2b428e` | GEN-9: `lammpkeeper.prep` / `lammpkeeper.post`, deprecated `lammps_pre` / `lammps_post` shims |
| 40 | `fix/rev-prep-15-child-path` | `5c198c7` | REV-PREP-15 = D-11 option (b) |
| 41 | `fix/rev-geom-2-wrap-nonperiodic` | `73a97bd` | REV-GEOM-2 = B-5 |
| 42 | `fix/rev-analysis-15-empty-mask` | `2886cb3` | REV-ANALYSIS-15 = B-6 |
| 43 | `fix/rev-verify-7-native-doctor` | `876ff66` | REV-VERIFY-7 = E-8 items 3 and 4, plus the GEN-9 path follow-up |
| 44 | `docs/waiting-20261224` | this commit | this file and the BACKLOG checkpoint |

Items 40 to 43 were written in parallel on item 28 and restacked on item 39
(union merge of `CHANGELOG.md`, `docs/decisions.tsv` and `tests/run.py`; the B-6
export filter re-applied to the moved `lammpkeeper/post/shell.py`).

Checks on these branches:

- Byte identity (GEN-7 S0, `tests/test_prep_baseline.py`, never edited): 36
  SHA-256 hashes of the Fe-O output (ACE, ReaxFF-2010, ReaxFF-2015; input,
  run.sh, regions, xyz, data) pass unchanged on every step from S1 to GEN-9, with
  and without ASE, and through the CLI and a `--config` file. Measured.
- Fast suite on kramers: 1198 passed, 0 failed, 5 skipped on item 38; 1194
  passed, 0 failed, 18 skipped on item 39 (13 native-only tests skipped
  because that worktree had no native build at the new location).
- Layer 3 on planck for the tip `876ff66`: see the table below.
- AUDIT D-13 seeds: LAMMPS 29 Aug 2024 on planck evaluated the derived-seed
  formula for SEED 1, 12345, 2147483646 and 2147483647 to the values frozen in
  `tests/test_ace_seeds.py`. Measured.
- GEN-7 S8 smoke run (agent, planck, 1 core, 12 s): the generated argon input
  (`--recipe generic_md --config docs/examples/argon_box.json`) ran with LAMMPS
  29 Aug 2024 without errors or warnings; 864 atoms, minimise (converged at
  once on the perfect lattice), 5000 NVT and 10000 NVE steps at 5 fs; NVE total
  energy -52.1319 to -52.1363 eV over 50 ps, mean temperature 90.4 K. Measured.
  This is evidence only; question 3 keeps the real check with you.

Layer 3 on planck for the tip `876ff66` (items 28 to 43; tarball of the tip,
so no git checkout and no installed package; 1 thread per run, 5 runs at once):

| Tip | NumPy `LKPR_SLOW=1` | native `LKPR_SLOW=1` | `/verify-lkpr full` | REV-TEST-6 loop (200x) |
|---|---|---|---|---|
| `876ff66` | 1217 / 0 / 15 | 1230 / 0 / 2 | all PASS, both reference systems (tests 1230 / 0 / 2) | 200 of 200 both modes |

Skips: 13 native-only parity tests in NumPy mode; the ruff format check (no
ruff in planck's environment); `test_prep_manifest`'s commit test, which needs a
git checkout. Items 14 to 27 passed layer 3 on 2026-12-19 (`16a1852`).

## Questions

1. **Items 14 to 27 contain passages about a planned parent repository**
   that were not meant to be public. Needed: whether they may become public.
   Options: (a) push them as they are; (b) rewrite the unpushed branches so
   that the parent repository appears only as "a planned parent repository",
   then push; (c) keep everything from item 14 local. Recommended: (b).
   Follows: a restack of items 14 to 44, the pre-push hook on each, and one
   PR per branch as for items 1 to 13.
2. **AUDIT D-10 is confirmed** (measured on planck, 1 core, seconds: the
   template's dump sequence, reproduced with an LJ box, writes the junction
   step twice, `... 48 50 50 55 ...`). With the default ACE settings the
   junction (step 680000) is a multiple of both dump intervals (500 and
   2000), so every default ACE run has one repeated frame in
   `traj_oxidation_*.lammpstrj`; post warns that timesteps are not increasing
   and keeps both. Needed: the fix. Options: (a) the stage 3b dump starts one
   interval later (`dump_modify traj_ox2 ... delay` or a first-step offset), a
   change of the generated ACE input; (b) post drops a frame that repeats the
   previous timestep with identical coordinates, with a warning. Not part of
   the recommendation you accepted; my recommendation: (a), so the file is
   right for every reader, and keep post's warning.
3. **GEN-7 S8: the real-LAMMPS check of the argon input is yours** (ADR-0006
   answer 8). Command on planck or dirac (1 core, about 15 s measured):
   `python -m lammps_pre --recipe generic_md --config docs/examples/argon_box.json --manifest --write DIR`
   then `cd DIR && lmp -in md.in`. Follows: GEN-7 is marked done, and S9 (the
   deletion of code paths made redundant, an AGENTS.md section 8 gate) can be
   proposed.
4. **HDNNP built-in entry** (ADR-0006 question 3, answer "wait"). Needed: your
   n2p2 reference input (`pair_style hdnnp` arguments, unit factors, potential
   directory, whether 4G charges need extra lines). Follows: `hdnnp.json`, an
   HDNNP protocol renderer and its own test.
5. **GEN-9 version and removal.** The version stays 1.2.0; the BACKLOG row said
   "version bump", which is a release decision. Needed: the number for the
   release that carries the deprecation, when `lammps_pre` / `lammps_post` are
   removed, and whether `python -m lammps_pre` should print a visible notice
   (the DeprecationWarning is hidden by Python's default filter there).
   Recommended: 1.3.0 for the deprecation, removal in 2.0.0, a one-line
   stderr notice for the two legacy `-m` entry points.
6. **`--batch ""` exit status** (REV-UI-10). It exits 2, as other argparse usage
   errors do. The earlier list asked whether you prefer 1 and gave no
   recommendation, so nothing changed. Recommended: keep 2.
7. **Manifest commit lookup** (GEN-7 S7). `lkpr-run.json` takes the commit from
   `LKPR_COMMIT`, else from `git -C <package directory> rev-parse HEAD`, and
   writes null outside git. PARENT-REPOSITORY.md rule 2 says package code uses
   no `git rev-parse`; the lookup does not assume the repository root and fails
   soft. Recommended: keep it; say if you want `LKPR_COMMIT` only.

## Found, not fixed

- `parse_input` labels the two runs of the argon input `equilibrate` and
  `oxidation` (`lammpkeeper/post/parsers.py`), an Fe-O assumption on the post
  side found by GEN-7 S8. Candidate backlog row for the next session.
- After GEN-9, older devlogs, `.cursor/rules/hpc-job-scripts.mdc` and the
  package docstring of `lammps_pre/__init__.py` still name the old module
  paths. Documentation only; the code paths all work.
- E-8 leftovers (`docs/agent/REV-VERIFY-7.md`): a dirty-tree marker in the
  evidence SHA and a check that `tests/run.py` executed every module in
  `MODULES`.

## Not blocked, next in line

- After question 1: push items 14 to 44.
- After question 3: GEN-7 S9 proposal.
- GEN-6 (site profiles, now also AUDIT D-9) stays deferred.
