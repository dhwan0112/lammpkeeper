# Waiting for the maintainer

The one place for questions only the maintainer can answer (`CLAUDE.md`,
"Autonomous work", rule 3). Work continues on everything else meanwhile.
Updated 2026-12-24 night. Earlier versions of this file are in git history;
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

## New branches, waiting for push approval (2026-12-24 night)

Committed locally, not pushed. CLAUDE.md rule 4 keeps new pushes to batches
you approve. Layer 1 green on every commit; each branch was reviewed by
independent reviewers and the confirmed findings fixed before this list.

| # | Branch | Based on | Item |
|---|---|---|---|
| 49 | `feat/agent-2-mcp-adapter` | `docs/answers-20261224` (item 48) | AGENT-2: dependency-free local stdio MCP adapter, `python -m lammpkeeper.mcp_server`; 17 new tests |
| 50 | `docs/adr-0007-site-profiles` | `docs/answers-20261224` (item 48) | GEN-6 design step: ADR-0007 proposed, devlog `docs/agent/GEN-6.md`; documents only |
| 51 | `docs/waiting-20261224b` | item 49 | this file, the BACKLOG checkpoint, the roadmap and AGENT-2 status lines |
| 52 | `fix/rev-test-7-load-tolerant-timing` | `docs/answers-20261224` (item 48) | REV-TEST-8: the timing-sensitive tests no longer depend on an inherited SIGINT disposition or a fresh matplotlib font cache; tests and docs only, devlog `docs/agent/REV-TEST-8.md` |
| 53 | `docs/open-questions-20261225` | `docs/answers-20261224` (item 48) | evidence and recommendations for the open questions, the ADR-0007 questions and the untriaged audit findings, `docs/agent/OPEN-QUESTIONS-20261225.md`; documents only |
| 54 | `gen/gen-6-s0-s2-site-profiles` | item 50 | GEN-6 stages S0 to S2 drafted ahead of the ADR-0007 answers: frozen run.sh hashes, `lammpkeeper/sites/` profiles and loader, `prep/jobscript.py`; additive, nothing calls it, no generated byte changed. Not to be pushed before ADR-0007 questions 1 and 2 are answered |

Items 49, 50 and 52 are not stacked on each other; any of them can be merged
first after item 48. Items 49, 51 and 52 each append to `CHANGELOG.md` and
`docs/decisions.tsv`, so the second and third to merge need those two
append-only files rebased; no other file is shared. Nothing in them changes a golden, a
fixture, a generated LAMMPS input, structure or job script, a CLI flag or a
public function.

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

For questions 1 and 2 below and for the ADR-0007 questions, item 53 collects the
evidence; its recommendations are the ones given here, except that it also
proposes correcting the sentence "every default ACE run had one repeated frame"
(REV-PREP-18 devlog, GEN-7 devlog, CHANGELOG): `minimize` advances the step
counter, so the old input repeated a frame only when the minimisation took a
multiple of 2000 steps (measured with LJ runs on planck).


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

3. **Push items 49 to 53, one PR each?** (Item 54 waits for question 4.) Follows: the same procedure as items
   40 to 48 (pre-push hook, one PR per branch, merge after item 48).
4. **ADR-0007 (GEN-6 site profiles).** Its twelve open questions, each with a
   recommendation, are at the end of `docs/adr/0007-hpc-site-profiles.md`. The
   first two decide whether anything starts: lift the GEN-6 deferral for
   stages S0 to S5, which keep every `nus-pbs` run.sh byte-identical
   (recommended: yes), and accept the ADR (recommended: yes). Stage S6, the
   run-time half of AUDIT D-9, adds bytes to every `nus-pbs` run.sh and is its
   own section 8 gate (question 3 of the ADR). Follows: S0 to S5 as separate
   branches; until then nothing is implemented.
5. **AGENT-2 real-host checks.** Done on 2026-12-25 for Claude Code 2.1.358
   (connection, discovery, one `thermo.summary` run equal to `lkpr exec`, one
   rejected request), headless with a temporary configuration, no settings
   changed. OpenCode 2.2.5 connected but its model never saw the tools; the
   cause was not found. Claude Desktop and Codex CLI need your desktop or
   account. Recommended: count Claude Code as the first supported host and
   mark AGENT-2 done after item 49 is merged; leave OpenCode as "connects,
   tools not offered" until an OpenCode release or setting is found that
   shows them. Follows: AGENT-2 done; OpenCode as a separate follow-up.
6. **A short command for the MCP server** (`lkpr mcp` or an `lkpr-mcp` console
   script, both without dependencies). Recommended: wait for the first host
   check to show whether it is needed.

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

## Not blocked, next in line

- After your answers to ADR-0007: GEN-6 stages S0 to S5.
- After a host check: AGENT-2 done.
- After your argon run: GEN-7 done, then the S9 proposal.
- After the HDNNP input: `hdnnp.json`, its renderer and test.
- GEN-6 (site profiles, also AUDIT D-9) stays deferred.
- At 2.0.0: delete `lammps_pre` / `lammps_post` and their shim tests
  (`docs/agent/GEN-9.md` section 8).
