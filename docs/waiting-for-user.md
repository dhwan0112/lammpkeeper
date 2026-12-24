# Waiting for the maintainer

The one place for questions only the maintainer can answer (`CLAUDE.md`,
"Autonomous work", rule 3). Work continues on everything else meanwhile.
Updated 2026-12-19.

## Done on 2026-12-18 (answer "권장안으로 전부 진행", 04:25 KST)

- PRs #101, #102, #67 and #103 merged in that order after the merged tree
  passed layer 1 and the fast suite (838 / 0 / 2); `main` is `1a55908`.
- The eight local branches were rebased onto `main` and pushed with one PR
  each, plus the one-time `ruff format` branch (table below).
- Pushing from a worktree showed that the pre-push hook passed git's
  `GIT_DIR` to the tests, which made two verifier tests fail; fixed first
  (PR #104), so every later PR sits on it.
- Decisions recorded in `docs/decisions.tsv` (2026-12-18 rows): REV-ANALYSIS-12
  rejection kept; no new `analyze msd` prompt options; §8 gate order D-1, D-2,
  then REV-PREP-2/3/5/6/8; REV-UI-5, REV-REF-5, REV-IO-12 (warn only) and
  GEN-8 (SPC/E water) as recommended. The previous session had left no
  recommendation for the last four, so this session made and recorded one.
- `Claude outputs/lkpr-issue-drafts-20261031.md` deleted.

## Waiting for your merges

Pushed and checked by the pre-push hook (fast suite and Rust). Merge in this
order; each PR targets `main` and shrinks to its own commits once the ones
below it are merged.

| PR | Branch | Item |
|---|---|---|
| #104 | `fix/tools-hook-test-env` | pre-push tests without the hook's `GIT_` variables; `.gitignore` matches a `.venv` symlink |
| #105 | `fix/rev-pkg-1-latex-jinja2` | REV-PKG-1 |
| #106 | `fix/rev-analysis-10-dt-provenance` | REV-ANALYSIS-10 (AUDIT B-2) |
| #107 | `fix/rev-analysis-11-msd-comoving` | REV-ANALYSIS-11 (AUDIT B-1) |
| #108 | `fix/rev-io-13-type-mass-mismatch` | REV-IO-13 |
| #109 | `fix/rev-test-6-same-tick-rewrite` | REV-TEST-6 |
| #110 | `fix/rev-analysis-12-log-timestep` | REV-ANALYSIS-12 |
| #111 | `fix/rev-lint-1-ruff-f` | REV-LINT-1 |
| #112 | `docs/waiting-20261217` | 2026-12-17 checkpoint |
| #113 | `chore/ruff-format` | moved-comment rule, one-time `ruff format`, format check in layer 1 |

## Branches waiting for push approval (new work, 2026-12-18)

Committed locally on top of `chore/ruff-format`, one item each, layer 1 and the
touched test modules green. CLAUDE.md rule 4 keeps new pushes to batches you
approve.

| # | Branch | Item |
|---|---|---|
| 1 | `fix/rev-prep-9-staged-input-links` | REV-PREP-9 = AUDIT D-1: a symlinked input no longer fails a successful run |
| 2 | `fix/rev-prep-10-signal-copyback` | REV-PREP-10 = AUDIT D-2: SIGTERM/SIGINT copy results back; restart files every 10 ps |
| 3 | `fix/rev-test-1-oracle-bounds` | REV-TEST-1: proven image ranges for the test oracles |
| 4 | `fix/rev-ui-7-export-provenance` | REV-UI-7 = AUDIT C-2: exports record version, sources, species, surface, threshold |
| 5 | `docs/answers-20261218` | the answers and delegated decisions above |
| 6 | `fix/rev-prep-5-runlog-symlink` | REV-PREP-5: no job-log append through a `run.log` symlink |
| 7 | `fix/rev-prep-8-exclusive-claim` | REV-PREP-8: noclobber claim of scratch and failure archive |
| 8 | `fix/rev-prep-2-boundary-protocol` | REV-PREP-2: incompatible boundaries rejected |
| 9 | `fix/rev-prep-6-o2-endpoints` | REV-PREP-6: O below the lower O wall rejected |
| 10 | `fix/rev-prep-3-builder-parity` | REV-PREP-3: no-ASE slab equals ASE; data files record the builder (also AUDIT D-6) |
| 11 | `fix/rev-ref-5-cif-case-seam` | REV-REF-5: case-insensitive CIF symmetry loops; sites merged by distance |
| 12 | `fix/rev-ui-5-batch-recipes` | REV-UI-5: batch plots save and use recipes |
| 13 | `docs/waiting-20261218` | this file and the BACKLOG checkpoint |

Items 1, 2, 6, 7, 8, 9 and 10 change generated job scripts, inputs or
structures under the §8 approval of 2026-12-18. Default structures and inputs
are unchanged except the job-script hardening (items 1, 2, 6, 7), the restart
lines (item 2) and the new comment line in data files (item 10).

Layer 3 on planck (Python 3.12, NumPy 2.5.5, 1 thread per run):

| Tip | NumPy `LKPR_SLOW=1` | native `LKPR_SLOW=1` | `/verify-lkpr full` | REV-TEST-6 loop (200×) |
|---|---|---|---|---|
| `2342d84` (items 1–10) | 919 / 2 failed / 14 skipped | 932 / 2 / 1 | tests 932 / 2 failed, post PASS, prep PASS | 200 of 200 both modes |
| `cc159d8` (items 1–12, after two test fixes) | 932 / 0 / 14 | 945 / 0 / 1 | all PASS (945 / 0 / 1) | 200 of 200 both modes |

The two failures on `2342d84` were test problems, fixed on their own branches
before anything was pushed: a NumPy-tolerance assertion in the new
`test_image_bounds` (planck's BLAS differs by 1.3e-8 Å on a 1e8 Å vector) and a
writer stub in `test_species_session` without the fields REV-PREP-3 records.
Skips: 13 native-only parity tests in NumPy mode, and the ruff format check
because planck's environment has no ruff.

## Branches waiting for push approval (new work, 2026-12-18 evening and 2026-12-19)

Committed locally as one linear stack on top of item 13, one item or one
audit area per branch, layer 1 green on every commit. Nothing is pushed.

| # | Branch | Tip | Item |
|---|---|---|---|
| 14 | `docs/handoff-20261218b` | `e6d41f0` | GEN-8 before GEN-7; later move into a planned parent repository (`docs/agent/PARENT-REPOSITORY.md`) |
| 15 | `chore/license-mit-apache` | `43d4ad7` | `MIT OR Apache-2.0` |
| 16 | `fix/rev-ui-8-overwrite-notice` | `c6039c7` | REV-UI-8 = C-2 remainder: plots and exports say when they replace a file |
| 17 | `fix/rev-io-14-guess-warning` | `8f90c18` | REV-IO-14: warn only about dump fields really guessed |
| 18 | `gen/gen-4-fe-oxidation-pack` | `5969b5b` | GEN-4: generic analyses vs the `fe_oxidation` domain pack |
| 19 | `gen/gen-5-molecules` | `1714237` | GEN-5: generic pair and molecule detection; O2 dissociation is a preset |
| 20 | `gen/gen-8-water-reference` | `6dc2cc2` | GEN-8: SPC/E water reference system, two-system `/verify-lkpr full` |
| 21 | `gen/gen-7-adr` | `d4f122e` | ADR-0006 proposed (documentation only; question 2) |
| 22 | `fix/audit-a-io-p3` | `e9aad69` | AUDIT-20261104 area A P3: REV-IO-15 to REV-IO-20 |
| 23 | `fix/audit-b-analysis-p3` | `e27a3df` | area B P3: REV-ANALYSIS-13, REV-REF-6, REV-ANALYSIS-14, REV-REF-7 |
| 24 | `fix/audit-c-shell-p3` | `4e87b2d` | area C P3: REV-UI-9 to REV-UI-15 |
| 25 | `fix/audit-e-tooling-p3` | `b0e46e6` | area E P3: REV-TEST-7, REV-EXEC-4 to 6, REV-OPS-2, REV-VERIFY-4 to 6 |
| 26 | `fix/audit-d-prep-p3` | `16a1852` | area D P3: REV-PREP-11 to 14, REV-PREP-16 (REV-PREP-15 open, question 4) |
| 27 | `docs/waiting-20261219` | this commit | this file and the 2026-12-19 BACKLOG checkpoint |

The four audit branches A, B, C and E were written in parallel on `d4f122e`
and restacked on 2026-12-19 as A, B, C, E (union merge of `CHANGELOG.md`,
`docs/decisions.tsv`, `BACKLOG.md` and `tests/run.py`; no code conflicts),
then D on top. No branch from item 14 on changes a golden, a fixture, a
generated LAMMPS input, structure or job script, a CLI flag name or a public
function name.

Layer 3 on planck for this stack (Python 3.12, NumPy 2.5.5, 1 thread per run,
tarball of the tip, so no git checkout and no installed package):

| Tip | NumPy `LKPR_SLOW=1` | native `LKPR_SLOW=1` | `/verify-lkpr full` | REV-TEST-6 loop (200x) |
|---|---|---|---|---|
| `d4f122e` (items 14 to 21) | 974 / 0 / 14 | 987 / 0 / 1 | all PASS, both reference systems | 200 of 200 both modes |
| `415af56` (+ A, B, C, E) | 1018 / 1 / 14 | 1031 / 1 / 1 | tests 1 failed; post, prep, water PASS | 200 of 200 both modes |
| `b0e46e6` (+ fix of that failure) | 1020 / 0 / 14 | 1033 / 0 / 1 | all PASS | 200 of 200 both modes |
| `8579293` (+ D with D-11) | 1030 / 5 / 14 | 1043 / 5 / 1 | all PASS | 200 of 200 both modes |
| `16a1852` (+ D without D-11) | 1032 / 0 / 14 | 1045 / 0 / 1 | all PASS, both reference systems | 200 of 200 both modes |

- The `415af56` failure was `test_same_second_runs_get_distinct_evidence_directories`
  (REV-VERIFY-4): outside a git checkout `verify_refs.py` named its evidence
  directory `<stamp>--refs`. Fixed by `b0e46e6` (`nogit`, as `verify.sh`).
- The `8579293` failures were the D-11 fix (question 4); that commit was
  dropped from the unpushed branch.
- Skips: 13 native-only parity tests in NumPy mode, and the ruff format check
  because planck's environment has no ruff.

## Questions

1. **Push items 1 to 27 above, one PR each?** Follows: the same procedure as
   on 2026-12-18 (pre-push hook, one PR per branch, merge in the listed order).
   Item 21 would be a documentation-only PR with ADR-0006 in status `proposed`.
2. **ADR-0006 (GEN-7, generic prep: JSON force-field registry, structure
   sources, molecule placement, recipes).** Needed: accept, change or reject
   `docs/adr/0006-generic-prep-registry-recipes.md` (its own open questions
   1 to 5 are listed there). Follows: GEN-7 implementation, then GEN-9. Until
   then Phase 2 is blocked: GEN-6 stays deferred and GEN-9 comes last.

### Items that would change goldens, generated inputs, job scripts or structures (AGENTS.md section 8)

Not implemented. Each needs your yes before work starts; details in the
devlogs named.

3. **AUDIT D-9** (run.sh hard-codes gcc-9.2.0 paths; quiet module and binary
   fallbacks). Recommended: fold into GEN-6 site profiles, leave run.sh until
   then. `docs/agent/REV-PREP-D-P3.md`.
4. **AUDIT D-11 / REV-PREP-15** (the `lkpr` job child puts its cwd first on
   `sys.path`, so a `json.py` in the run directory shadows the stdlib). The
   simple fix broke every job started from an uninstalled checkout, because
   the child finds `lammpkeeper` through that same cwd. Options: (a) put the
   parent's package root on the child's `PYTHONPATH` and set
   `PYTHONSAFEPATH=1`; (b) the same, only when the child uses the parent's own
   interpreter; (c) keep and document. Recommended: (b). Follows: an EXEC-2 /
   ADR-0004 child-environment change and new `test_jobs` expectations.
5. **AUDIT D-10** (ACE oxidation dump may write the junction frame twice).
   Recommended: confirm with a tiny run on dirac (a few minutes on 1 core,
   estimated), then either move the stage 3b dump start or let post drop the
   repeated frame with a warning (post today only warns that timesteps are not
   increasing).
6. **AUDIT D-12, structural part** (`vacuum` is the gas band depth, not the
   vacuum thickness; the help text is corrected on item 26). Making it a true
   thickness changes box height and gas density of every structure.
   Recommended: keep the builder; revisit with the GEN-7 builders.
7. **AUDIT D-13** (ACE MC and spin seeds 12345, 48271, 482793, 98765 do not
   follow SEED; thermostat damping differs between ACE and ReaxFF; static
   groups). Recommended: derive the MC/spin seeds from SEED in one announced
   change; leave damping and groups as protocol choices.
8. **AUDIT D-R5** (intermolecular O-O can start at about 1.79 A because the
   3.0 A minimum is centre to centre). Recommended: keep until a protocol
   review.
9. **AUDIT B-6** (empty selections give 0.0 in charge evolution, OAR and OR
   but NaN in penetration). Options: keep and document; NaN everywhere
   (changes test expectations, exports and plots); keep 0 and add an `empty`
   mask. Recommended: the mask (adds a key only). `docs/agent/AUDIT-B-P3.md`.

### Other design questions

10. **AUDIT A-3** (a mid-run `timestep` change makes the log unparseable; only
    the message was improved, REV-IO-20). Options: keep rejecting; per-block
    dt with an ADR-0005 amendment and new result keys. Recommended: keep
    rejecting until a real run needs it. `docs/agent/REV-IO-15.md`.
11. **AUDIT B-5** (`core.geometry.wrap_positions` changes non-periodic
    coordinates at the 1e-15 A level and has no production caller). Options:
    keep and document; copy non-periodic components verbatim; remove (§8
    deletion). Recommended: copy verbatim.
12. **Comma splitting in `load a, b`** breaks quoted paths with commas.
    Quote-aware (`shlex`) splitting would change how existing scripts with
    commas in names behave. Recommended: keep. `docs/agent/REV-UI-9-15.md`.
13. **`--batch ""`** exits 2 (usage error, like other argparse errors); say
    if you prefer 1.
14. **AUDIT E-8 items 3 and 4**: whether `verify_refs.py` should record or
    force the NumPy-only path, and whether `verify.sh` should fail (not SKIP)
    when the fixture is missing. Recommended: record the native state in
    `doctor.txt`; fail on a missing fixture. `docs/agent/REV-E-TOOLING-P3.md`.

## Not blocked, next in line

- Nothing on the Phase 2 path: GEN-7 waits for question 2, GEN-9 follows
  GEN-7, GEN-6 is deferred. Every AUDIT-20261104 finding now has a row or a
  question above.
