# Waiting for the maintainer

The one place for questions only the maintainer can answer (`CLAUDE.md`,
"Autonomous work", rule 3). Work continues on everything else meanwhile.
Updated 2026-12-18.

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

## Questions

1. **Push items 1–13 above, one PR each?** Follows: the same procedure as
   today (pre-push hook, PR per branch, merge order as listed).
2. **GEN-8 fixture run.** The SPC/E water reference system needs one LAMMPS
   run to produce its committed fixture (a few minutes on 4 planck cores,
   estimated, not measured). It follows GEN-7 in the Phase 2 order, so it is
   not started; say if it should go first.

## Not blocked, next in line

- C-2 remainder: plots and exports overwrite existing files without notice.
- GEN order (Phase 2) and the remaining P3 rows in `docs/agent/BACKLOG.md`.
