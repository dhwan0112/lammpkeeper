# Waiting for the maintainer

The one place for questions only the maintainer can answer (`CLAUDE.md`,
"Autonomous work", rule 3). Work continues on everything else meanwhile.
Updated 2026-12-25 afternoon. Earlier versions of this file are in git history;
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
3. #127 to #161 for the branches below, in this order: items 14 to 39 are
   #127 to #152 (opened 2026-12-24 evening), items 40 to 48 are #153 to #161
   (opened 2026-12-25 morning, after the push loop's pre-push runs were moved
   off a shell that ignored SIGINT, see REV-TEST-8).
4. #162, REV-PREP-19 (question 7), based on item 48 (#161).
5. #163 to #171 for items 49 to 58 (opened 2026-12-25; table "Pushed on
   2026-12-25" below). Items 49, 50, 52, 53 and 55 are each based on item 48;
   item 51 on 49; 54 on 50; 56 on 54, 57 on 56 and 58 on 57.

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

## Pushed on 2026-12-25 (answers 3, 4 and 8)

Each was reviewed by independent reviewers and the confirmed findings fixed
before its push; layer 1 green on every commit. One PR each, none merged.

| # | Branch | Based on | PR | Item |
|---|---|---|---|---|
| 49 | `feat/agent-2-mcp-adapter` | item 48 | #163 | AGENT-2: dependency-free local stdio MCP adapter, `python -m lammpkeeper.mcp_server`; 17 new tests |
| 50 | `docs/adr-0007-site-profiles` | item 48 | #164 | GEN-6 design step: ADR-0007, devlog `docs/agent/GEN-6.md`; documents only |
| 51 | `docs/waiting-20261224b` | item 49 | this PR | this file, the BACKLOG checkpoint, the roadmap and AGENT-2 status lines |
| 52 | `fix/rev-test-7-load-tolerant-timing` | item 48 | #165 | REV-TEST-8: timing-sensitive tests no longer depend on an inherited SIGINT disposition, a fresh matplotlib font cache or an executable written in the test process; tests and docs only |
| 53 | `docs/open-questions-20261225` | item 48 | #166 | evidence and recommendations for the open questions, `docs/agent/OPEN-QUESTIONS-20261225.md`; documents only |
| 54 | `gen/gen-6-s0-s2-site-profiles` | item 50 | #167 | GEN-6 S0 to S2: frozen run.sh hashes, `lammpkeeper/sites/` profiles and loader, `prep/jobscript.py`; ADR-0007 accepted for S0 to S5; additive |
| 55 | `docs/rev-prep-18-junction-claim` | item 48 | #168 | correction of "every default ACE run had one repeated frame" (answer 2); documents only |
| 56 | `gen/gen-6-s3-adapter` | item 54 | #169 | GEN-6 S3: the run.sh writers render through the `nus-pbs` profile; every `nus-pbs` run.sh byte-identical |
| 57 | `gen/gen-6-s4-site-selection` | item 56 | #170 | GEN-6 S4: `--site`, `--site-file`, config `site`, shell `set site`; default output byte-identical |
| 58 | `gen/gen-6-s5-failure-injection` | item 57 | #171 | GEN-6 S5: HPC-1 failure injection through `slurm-generic` and `local`; one renderer fix for those two profiles only |

Items 49, 50, 52, 53 and 55 are based on item 48 and not on each other.
Items 49, 51, 52, 54 to 58 and #162 each append to `CHANGELOG.md` and
`docs/decisions.tsv`, and items 51 and 54 to 58 edit this file; whichever is
merged later needs those files rebased. No item from 49 on changes a golden,
a fixture or a generated LAMMPS input or structure. Items 56 to 58 keep every
`nus-pbs` run.sh byte-identical; items 57 and 58 add CLI flags, config keys
and shell commands under the ADR-0007 acceptance, and their choices for ADR
questions 5 to 12 are the recommended options, provisional until answered.

Layer 3 on planck for item 49 (`5c1f6f2`; Python 3.12.16, NumPy 2.5.5,
tarball, 1 thread per run, about 2 of 96 cores): NumPy `LKPR_SLOW=1`
1252 / 0 / 15, native 1265 / 0 / 2 (each +17, the new MCP tests),
`/verify-lkpr full` PASS on both reference systems. Item 50 has no code.
Layer 3 for item 52 (`22a28e4`): NumPy 1235 / 0 / 15, native 1248 / 0 / 2, the
same as item 48, `/verify-lkpr full` PASS. Its tip `4f8f836` adds one more
test-only fix found in item 44's pre-push run (the `lkpr-rs` CLI tests' fake
interpreter failed once with "Text file busy"); `lkpr-rs` `cargo test` on planck
passed once in full and `--test cli` 30 of 30; layer 3 was not rerun for it. Item 53 has no code. Layer 3 for
item 54 (`a91add9`, run with default signal dispositions): NumPy 1281 / 0 / 16,
native 1294 / 0 / 3, `/verify-lkpr full` PASS; details in `docs/agent/GEN-6.md`
on that branch.

Layer 3 for item 56 (`340bb3d`): NumPy 1295 / 0 / 16, native 1308 / 0 / 3,
`/verify-lkpr full` PASS. Item 57 (`b736c23`): NumPy 1316 / 0 / 16, native
1329 / 0 / 3, PASS. Item 58 (`2a0fab6`): NumPy 1351 / 0 / 17, native
1364 / 0 / 4, PASS. Details in `docs/agent/GEN-6.md` on those branches.

## Argon check (answer 3 of the afternoon list, yours)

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

## HDNNP reference input (answer 4 of the afternoon list, yours)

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

Questions 1 to 6 were answered on 2026-12-25, each with the recommended option.

1. **parse_log stage names from echoed comments** (REV-IO-21 follow-up).
   **Answered 2026-12-25: keep as is.** The log parser keeps naming a stage
   from an echoed line with a keyword; no note is printed.
2. **Older ACE trajectories** with the repeated junction frame (REV-PREP-18).
   **Answered 2026-12-25: keep** post's "timesteps are not strictly
   increasing" warning and both frames. The sentence "every default ACE run
   had one repeated frame" is to be corrected in `CHANGELOG.md`,
   `docs/agent/GEN-7.md` and `docs/agent/REV-PREP-18.md`, without code
   changes: done locally on item 55 (question 8). The repeat happened only
   when the stage 1 minimization ended on a multiple of the 3b interval
   (`docs/agent/OPEN-QUESTIONS-20261225.md`, section (b)).
3. **Push items 49 to 53, one PR each.** **Answered 2026-12-25: approved.**
   Item 49 is #163, 50 is #164, 51 is this checkpoint, 52 is #165, 53 is #166.
4. **ADR-0007 (GEN-6 site profiles).** **Answered 2026-12-25: ADR questions
   1 and 2 approved:** the GEN-6 deferral is lifted, stages S0 to S5 start,
   the design with `lammpkeeper/sites/` and `lammpkeeper/prep/jobscript.py`
   is accepted, and every `nus-pbs` run.sh must stay byte-identical. Item 54
   (S0 to S2) is pushed as #167 with the ADR's status set to accepted for S0
   to S5. S3 to S5 are being built on local branches (question 8). ADR
   questions 3 to 12 and stage S6 are not answered; where S3 to S5 need one
   of questions 5 to 12 they take its recommended option, marked provisional
   in `docs/agent/GEN-6.md`.
5. **AGENT-2 real-host checks.** **Answered 2026-12-25:** Claude Code is the
   first supported host; AGENT-2 is marked done after item 49 is merged.
   OpenCode is recorded as "connects, tools not offered" and moves to a
   separate follow-up (BACKLOG AGENT-3).
6. **A short command for the MCP server.** **Answered 2026-12-25: not now.**
   `python -m lammpkeeper.mcp_server` stays the only entry point.

7. **Job script hang after SIGTERM (REV-PREP-19). Answered 2026-12-25:**
   approved, including the changed bytes of every generated `run.sh` and the
   rebaselined test hashes; the meaning of the exit codes stays as it is;
   any file under `tests/fixtures/` that would have to change is left
   unchanged and listed instead; push and one PR approved, merge not
   approved. REV-TEST-8 found the hang: the generated `run.sh` could block
   for ever in its last `wait "$SOLVER_PID"` when the solver exited while
   the TERM trap ran (5 hangs in 200 runs on bash 5.3.9). The PR is based on
   item 48, not on item 52, because item 52 has no push approval yet.
   Done on `fix/rev-prep-19-job-script-wait` (`b5704e1`): `mpirun` runs under a
   launcher that ignores TERM, INT and QUIT and writes `mpirun`'s pid and real
   exit status to scratch, so the script never waits on bash's job table
   after a signal and every exit code keeps its meaning (a first draft that
   reported a clean exit at the signal as 143 was rejected). Six `run.sh`
   hashes rebaselined in a dedicated commit; no fixture needed a change.
   Standalone repro: 0 hangs and 0 wrong statuses in 600 runs each on kramers
   and under planck stress (base: 50 and 279 hangs). Layer 3 on planck:
   NumPy 1240 / 0 / 15, native 1253 / 0 / 2, `/verify-lkpr full` PASS. PR: #162.

8. **Push the 2026-12-25 local branches.** **Answered 2026-12-25: approved.**
   Item 55, `docs/rev-prep-18-junction-claim` (based on item 48, documents
   only, the correction of answer 2), is pushed as #168. GEN-6 S3, S4 and S5
   (`gen/gen-6-s3-adapter`, `gen/gen-6-s4-site-selection`,
   `gen/gen-6-s5-failure-injection`) were pushed in stage order on item 54
   after each was built, reviewed and verified (layer 3 at S3, S4 and S5):
   #169, #170 and #171. Their state is in `docs/agent/GEN-6.md` on those
   branches. Merging, S6 and ADR questions 3 to 12 are not part of this
   answer.
10. **GEN-6 questions found while building S4 and S5**, written out with
   options in `docs/waiting-for-user.md` on the S5 branch (#171):
   (a) whether S6 should also check `mpirun` for executability (a
   non-executable `mpirun` on PATH passes `command -v` and the job fails at
   launch after staging; measured); (b) a `modules` list of yours on a
   profile without a modules section is an error for now (ADR question 6
   extended); (c) S5 renders one more line than ADR-0007 section 5 gives
   for a command-form binary, so a non-executable `lmp` found on PATH stops
   before scratch. Each has a recommended option in place, provisional.
9. **Item 53, section (e), the untriaged audit findings:** not answered yet;
   nothing was changed for them.

## Not blocked, next in line

- After item 49 is merged: AGENT-2 done. OpenCode follow-up: BACKLOG AGENT-3.
- After your approval of S6 (ADR-0007 question 3): GEN-6 S6, then S7.
- After your argon run: GEN-7 done, then the S9 proposal.
- After the HDNNP input: `hdnnp.json`, its renderer and test.
- At 2.0.0: delete `lammps_pre` / `lammps_post` and their shim tests
  (`docs/agent/GEN-9.md` section 8).
