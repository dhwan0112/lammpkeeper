# Waiting for the maintainer

The one place for questions only the maintainer can answer (`CLAUDE.md`,
"Autonomous work", rule 3). Work continues on everything else meanwhile.
Updated 2026-12-17 (second session of the day).

## Waiting for your merges

Pushed and ready; merging is your action. Suggested order:

| PR | Branch | Tip | Note |
|---|---|---|---|
| #101 | `docs/no-comment-policy` | `22915a7` | strict no-comment rule; dirac/planck compute rule |
| #102 | `fix/rev-test-5-tmp-root` | `0615046` | unchanged |
| #67 | `fix/rev-ops-1-history-bounds` | `90a7be3` | docstrings/comments it added are removed |
| #103 | `chore/agent-rules` | `e4839fa` | stacked on #101 and contains a merge of #102; shrinks to its own commits once those are merged |

## Branches waiting to be pushed (after the merges above)

One linear local stack on `local/integration`. Once the four PRs are merged,
each branch is rebased onto the new `main` (never pushed before, so no
force-push) and pushed with its own PR, as approved on 2026-12-17.

| # | Branch | Tip | Item |
|---|---|---|---|
| 5 | `fix/rev-pkg-1-latex-jinja2` | `032e057` | REV-PKG-1, jinja2 for `export latex` |
| 6 | `fix/rev-analysis-10-dt-provenance` | `1fd8d7a` | REV-ANALYSIS-10, AUDIT B-2 |
| 7 | `fix/rev-analysis-11-msd-comoving` | `f603894` | REV-ANALYSIS-11, AUDIT B-1 |
| 8 | `fix/rev-io-13-type-mass-mismatch` | `fd4401b` | REV-IO-13, issue draft 4 |
| 9 | `fix/rev-test-6-same-tick-rewrite` | `e635213` | REV-TEST-6, same-tick dump rewrites |
| 10 | `fix/rev-analysis-12-log-timestep` | `c220680` | REV-ANALYSIS-12, log timestep as session dt |
| 11 | `fix/rev-lint-1-ruff-f` | `f5ea4fa` | REV-LINT-1 and the `_export_summary` dead branch |
| 12 | `docs/waiting-20261217` | this file | BACKLOG checkpoint, roadmap header, this list |

Layer 3 on planck (Python 3.12, 4 cores of 96):

| Tip | NumPy `LKPR_SLOW=1` | native `LKPR_SLOW=1` | `/verify-lkpr full` | REV-TEST-6 loop (200×) |
|---|---|---|---|---|
| `bff98cb` (items 5–8) | 857 / 1 failed / 13 skipped | 871 / 0 / 0 | tests 870 / 1 failed, post PASS, prep PASS | native: 87 of 200 failed |
| `e635213` (+ item 9) | 864 / 0 / 13 | 877 / 0 / 0 | all PASS (877 / 0 / 0) | native and NumPy: 200 of 200 pass |
| `c220680` (+ item 10) | 876 / 0 / 13 | 889 / 0 / 0 | all PASS (889 / 0 / 0) | native and NumPy: 200 of 200 pass |

The 13 NumPy-mode skips are native-only parity tests. The slow RDF/MSD goldens
and the RDF oracle pass in both modes.

## Questions

1. **Merge the four PRs above?** Follows: rebase and push items 5–12 with one PR each.
2. **REV-ANALYSIS-12 behaviour change, please confirm.** Following ADR-0005's
   candidate resolution, an input and a log that declare different timesteps or
   unit styles now reject the second load (before: both loaded and the conflict
   appeared only when a thermo plot was drawn). `test_session_metadata` was
   changed to expect this. Recommended: keep. If you prefer a warning, the
   change is local to `SessionState.effective_metadata`.
3. **Interactive `analyze msd` prompt (REV-ANALYSIS-11).** Should the prompt ask
   for `--frame comoving` and `--remove-com`? Recommended: no; keep them as
   command options so the interactive default stays the lab frame. The first-frame
   reference length and data-file-only masses stand as recommended.
4. **Human-gated backlog items (AGENTS.md §8).** REV-PREP-2, -3, -5, -6, -8 and
   AUDIT-20261104 D-1 (a symlink in the submit dir turns a successful run into a
   failure) and D-2 (no walltime/SIGTERM handling in job scripts) change generated
   inputs, structures or job scripts. Recommended first: D-1 and D-2, because they
   decide whether finished HPC runs are kept. Which may proceed?
5. **Open design decisions.** REV-UI-5 (should batch plots save and use
   recipes?), REV-REF-5 (CIF case and seam scope), the REV-IO-12 policy (warn or
   raise on non-increasing dump timesteps), GEN-8 (which non-Fe reference system;
   needs a fixture, also a §8 gate).
6. **`Claude outputs/lkpr-issue-drafts-20261031.md`** (untracked). All four drafts
   are done. Recommended: delete it.

Closed on 2026-12-17: NSCC verification (replaced by planck, results above), log
timestep as session dt (done, item 10), prep-side mass override (not added).

## Not blocked, next in line

- AUDIT-20261104 C-2: exports carry no reproduction metadata (code version, input
  files, options).
- REV-TEST-1: finite oracle bounds.
- The one-time `ruff format` commit, after the open PRs are merged.
