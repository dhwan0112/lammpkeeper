# Waiting for the maintainer

The one place for questions only the maintainer can answer (`CLAUDE.md`,
"Autonomous work", rule 3). Work continues on everything else meanwhile.
Updated 2026-12-24 evening; GEN-6 entries 2026-12-25. Earlier versions of this file are in git history;
their decisions are in `docs/decisions.tsv`.

## Answers of 2026-12-24 16:20 KST ("lammpkeeper전부 승인", "권고안대로")

| # | Question | Answer | Done |
|---|---|---|---|
| 1 | Passages about a planned parent repository in items 14 to 27 | (b): name it only as "a planned parent repository" and push | Every unpushed commit from item 14 on was rewritten (contents and messages); `docs/agent/PARENT-REPOSITORY.md` keeps only the four structural rules. The original local branches are kept as `backup/20261224/<branch>` and are never pushed |
| 2 | AUDIT D-10, repeated junction frame | (a): stage 3b dump starts later | REV-PREP-18: `dump_modify traj_ox2 ... delay $(step+(step%<dense interval>==0))`; ACE input hashes of the S0 proof rebaselined in a dedicated commit |
| 3 | Real-LAMMPS argon check | the maintainer runs it | command and pass criteria below |
| 4 | HDNNP built-in entry | the maintainer supplies the reference input | the files needed are listed below |
| 5 | GEN-9 version | 1.3.0; legacy packages removed in 2.0.0; no tag, no release | `lammpkeeper.VERSION` 1.3.0; warning and a one-line stderr notice name 2.0.0 |
| 6 | `--batch ""` exit status | keep 2 | unchanged |
| 7 | Manifest commit lookup | keep `git -C <package dir> rev-parse` | unchanged |

Also fixed on request: REV-IO-21, `parse_input` no longer names the runs of a
generic input `equilibrate` and `oxidation`.

Merging was not approved. Nothing is merged.

## Open PRs, merge in this order

Every PR from #114 on is based on the branch of the PR above it and shows only
its own commits. The repository does not delete branches on merge: after
merging one, delete its branch (GitHub then retargets the next PR) or set the
next PR's base to `main`. The PR descriptions name their position.

1. #104 to #113 (2026-12-18 stack).
2. #114 to #126 (items 1 to 13).
3. The PRs opened on 2026-12-24 evening for the branches below, in this order.

| # | Branch | Item |
|---|---|---|
| 14 | `docs/handoff-20261218b` | GEN-8 before GEN-7; a later move into a planned parent repository |
| 15 | `chore/license-mit-apache` | `MIT OR Apache-2.0` |
| 16 | `fix/rev-ui-8-overwrite-notice` | REV-UI-8 |
| 17 | `fix/rev-io-14-guess-warning` | REV-IO-14 |
| 18 | `gen/gen-4-fe-oxidation-pack` | GEN-4 |
| 19 | `gen/gen-5-molecules` | GEN-5 |
| 20 | `gen/gen-8-water-reference` | GEN-8 |
| 21 | `gen/gen-7-adr` | ADR-0006 proposed |
| 22 | `fix/audit-a-io-p3` | AUDIT area A P3 |
| 23 | `fix/audit-b-analysis-p3` | area B P3 |
| 24 | `fix/audit-c-shell-p3` | area C P3 |
| 25 | `fix/audit-e-tooling-p3` | area E P3 |
| 26 | `fix/audit-d-prep-p3` | area D P3 |
| 27 | `docs/waiting-20261219` | 2026-12-19 checkpoint |
| 28 | `docs/adr-0006-accepted` | ADR-0006 accepted |
| 29 | `fix/rev-prep-17-seeds-from-seed` | REV-PREP-17 = D-13 (changes every ACE input) |
| 30 | `gen/gen-7-s0-baseline` | GEN-7 S0 |
| 31 | `gen/gen-7-s1-registry` | S1 |
| 32 | `gen/gen-7-s2-presets-view` | S2 |
| 33 | `gen/gen-7-s3-templates-registry` | S3 |
| 34 | `gen/gen-7-s4-structure-placement` | S4 |
| 35 | `gen/gen-7-s5-fe-oxidation-recipe` | S5 |
| 36 | `gen/gen-7-s6-cli-recipe` | S6 |
| 37 | `gen/gen-7-s7-manifest` | S7 |
| 38 | `gen/gen-7-s8-generic-md` | S8 |
| 39 | `gen/gen-9-package-layout` | GEN-9 |
| 40 | `fix/rev-prep-15-child-path` | REV-PREP-15 = D-11 (b) |
| 41 | `fix/rev-geom-2-wrap-nonperiodic` | REV-GEOM-2 = B-5 |
| 42 | `fix/rev-analysis-15-empty-mask` | REV-ANALYSIS-15 = B-6 |
| 43 | `fix/rev-verify-7-native-doctor` | REV-VERIFY-7 = E-8 |
| 44 | `docs/waiting-20261224` | 2026-12-24 afternoon checkpoint |
| 45 | `fix/rev-prep-18-dump-junction` | REV-PREP-18 = D-10 (changes the ACE input; S0 hashes rebaselined) |
| 46 | `gen/gen-9b-version-1-3-0` | version 1.3.0, 2.0.0 removal notice |
| 47 | `fix/rev-io-21-run-labels` | REV-IO-21 |
| 48 | `docs/answers-20261224` | this file and the checkpoint |

Commit hashes quoted in documents written before the 2026-12-24 rewrite (for
example the tips in the 2026-12-19 version of this file) refer to the
pre-rewrite commits, which exist only in the local backup refs.

Items 29 and 45 change generated ACE inputs under the section 8 approvals of
2026-12-24. Nothing else from item 14 on changes a golden, a fixture, a
generated LAMMPS input, structure or job script, a CLI flag name or a public
function name; the S0 proof (`tests/test_prep_baseline.py`) shows the other 34
hashes unchanged.

## Argon check (question 3, yours)

On planck or dirac, in a checkout of `gen/gen-7-s8-generic-md` or any later
branch of the stack (later branches print no deprecation notice with the
command below):

```bash
python -m lammpkeeper.prep --recipe generic_md --config docs/examples/argon_box.json --manifest --write ~/argon-check
```

```bash
cd ~/argon-check && lmp -in md.in -log log.lammps
```

Expected cost: 864 atoms, 1 core, about 15 s (measured once on planck with
LAMMPS 29 Aug 2024).

Pass when all of these hold:

1. `lmp` exits 0, and `grep -E '^(ERROR|WARNING)' log.lammps` prints nothing.
2. `log.lammps` reports 864 atoms and three `Loop time` lines (minimise, 5000
   NVT steps, 10000 NVE steps).
3. The NVT stage ends near 90 K: the mean temperature of its last 1000 steps
   lies between 80 and 100 K.
4. NVE conserves energy: `etotal` at the last NVE row minus `etotal` at the
   first NVE row is smaller than 0.05 eV in magnitude (measured 0.0043 eV), and
   no row departs from the first by more than 0.1 eV (measured 0.05 eV).
5. `final.data`, `final.restart` and `traj.lammpstrj` (17 frames) exist.
6. In `python -m lammpkeeper.post`, `load manifest ~/argon-check/lkpr-run.json`
   loads without a hash warning.

Report the LAMMPS version and any deviation. GEN-7 is then marked done and S9
(deleting code paths made redundant, a section 8 gate) can be proposed.

## HDNNP reference input (question 4, yours)

For a built-in `hdnnp` registry entry and its protocol renderer, the following
are needed. The potential's weight files are research data: the entry only
names files, so nothing below is committed unless you say so.

1. The LAMMPS input lines of one working HDNNP run, verbatim: `units`,
   `atom_style`, `pair_style hdnnp ...` with every keyword you use (cutoff,
   `dir`, `showew`, `showewsum`, `resetew`, `maxew`, `cflength`, `cfenergy`,
   `emap` if any), the `pair_coeff` line, `timestep`, the thermostat lines and,
   for the 4G (charge-equilibration) model, every additional `fix`,
   `kspace_style` or `pair_style` line the run needs.
2. A listing of the potential directory (`ls -l`), so the entry can name the
   files: for n2p2 normally `input.nn`, `scaling.data` and one
   `weights.<ZZZ>.data` per element (`weights.026.data` for Fe,
   `weights.008.data` for O); for a 4G model also the charge-network weight
   files and the hardness files your directory holds.
3. The unit factors used in training (whether `cflength` and `cfenergy` convert
   from Bohr and Hartree) and the element order of the LAMMPS types.
4. A small check case: a data file of a few hundred atoms and the
   `log.lammps` of `run 10` with thermo every step, made with the lines from
   item 1. That gives the renderer a real-LAMMPS comparison like the ACE and
   ReaxFF ones.
5. Whether the file names in item 2 may appear in the public repository.

## Questions

1. **parse_log stage names from echoed comments** (REV-IO-21 follow-up). The
   log parser still names a stage from any echoed line with a keyword; the
   Fe-O fixture logs get `equilibrate` from the comment `## Equilibrate
   temperature ##` without a visible note. A note there would change the Fe-O
   log output (one more printed line). Recommended: keep as is, since the
   name comes from the input's own words.
2. **Older ACE trajectories** with the repeated junction frame (REV-PREP-18):
   post keeps its "timesteps are not strictly increasing" warning and keeps
   both frames. Recommended: keep; dropping frames silently is what AGENTS.md
   section 2 forbids, and the new inputs no longer write the repeat.
3. **GEN-6: ADR-0007 questions 3 to 12** are still open (the answer of
   2026-12-25 covered questions 1 and 2 only). S3 and S4 follow the
   recommended option of each of questions 5 to 12 as a provisional choice,
   listed in `docs/agent/GEN-6.md` ("ADR open questions the code assumed").
   Two of them are now visible to users through S4's `--site`, config `site`
   and `set site`: question 7 (no choice gives `nus-pbs` and one
   "Note: no site profile chosen" line per run.sh write) and question 6 (a
   `modules` or `lammps_bin` of yours that differs from the profile is
   rendered with a notice). S6 (question 3) waits for its own approval.
   One point for the S6 bytes, found in S5: the proposed line
   `command -v mpirun >/dev/null 2>&1 || { ...; exit 1; }` passes when the
   only `mpirun` on PATH is not executable (bash returns it; measured for
   both: with a mode-0644 `mpirun` the `slurm-generic` and `local` scripts
   exit 126 at launch after staging, and the inputs are archived to
   `failed_<JOBID>`), so such a job fails at launch after staging instead
   of before scratch. The S5 done-when is met except for this case. S5 fixed the same gap for a binary
   found on PATH by adding the existing `-x` line, which does not touch the
   S6 bytes; for `mpirun` it would. Needed: whether S6 should check
   `mpirun` for executability too. What follows: yes adds one line to every
   strict script (the S6 `nus-pbs` proposal and the two new profiles); no
   keeps the line as proposed.
4. **GEN-6, question 6 extended: your `modules` on a profile without a
   modules section.** On `slurm-generic`, `local` or a profile file with
   `"modules": null`, a run config's `parameters` `modules` (also `[]`) stops
   prep with "profile '...' has no modules section, so the modules [...]
   cannot be loaded" and writes no file. ADR-0007 sections 2 and 5 say a
   value of yours is rendered as given. Options: (a) keep the error
   (current, provisional); (b) render `module load <your list>` without an
   init or purge line, plus the notice; (c) treat `[]` as "no modules" and
   keep the error for a nonempty list. Needed: your choice. What follows:
   (a) nothing changes; (b) or (c) is a small change in
   `lammpkeeper/prep/jobscript.py` with tests, on the S5 branch or later,
   and new bytes only for the new profiles (no `nus-pbs` byte changes).
5. **GEN-6: the command-form binary check differs from ADR-0007 section
   5.** Since S5 (`eaf5bf3`), a profile with `{"command": "lmp"}` under
   `checks: strict` renders the `command -v lmp` line and then the path
   form's existing `-x` line, so a non-executable `lmp` found on PATH stops
   before scratch (bash returns such a file from `command -v`; measured).
   The ADR's section 5 still gives only the first line. Measured effect: +131
   bytes, one line, in the `slurm-generic` and `local` renders only;
   `nus-pbs` is unchanged (same frozen hashes). Options: (a) keep the line
   and amend the ADR text at its next edit (current, provisional; it follows
   question 5's recommended option); (b) revert to the ADR text, so such a
   job fails only at launch after staging. Needed: your choice. What
   follows: (a) one sentence in ADR-0007 section 5; (b) one commit removing
   the line and its test from the S5 branch.

## Not blocked, next in line

- After your argon run: GEN-7 done, then the S9 proposal.
- After the HDNNP input: `hdnnp.json`, its renderer and test.
- GEN-6 (site profiles, also AUDIT D-9): deferral lifted on 2026-12-25 for
  stages S0 to S5 (ADR-0007 questions 1 and 2). S0 to S2 on
  `gen/gen-6-s0-s2-site-profiles`, S3 on `gen/gen-6-s3-adapter`, S4 on
  `gen/gen-6-s4-site-selection`, S5 on `gen/gen-6-s5-failure-injection`,
  each based on the one before. Questions 3 to 12 and S6 are open
  (questions 3, 4 and 5 above); S7 follows S6.
- At 2.0.0: delete `lammps_pre` / `lammps_post` and their shim tests
  (`docs/agent/GEN-9.md` section 8).
