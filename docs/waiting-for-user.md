# Waiting for the maintainer

The one place for questions only the maintainer can answer (`CLAUDE.md`,
"Autonomous work", rule 3). Work continues on everything else meanwhile.
Updated 2026-12-17.

## Branches waiting for push and PR approval

Nothing has been pushed. The repository is public, so each push is public.
Suggested order; every branch passed the pre-commit and commit-msg hooks, and
the fast suite passed on the tip of each feature branch on kramers.

| # | Branch | Tip | State | Action asked |
|---|---|---|---|---|
| 1 | `docs/no-comment-policy` | `4ac4c4c` | PR #101 + 1 local commit (strict rule, doc cleanup) | fast-forward push, then merge #101 |
| 2 | `fix/rev-test-5-tmp-root` | `0615046` | PR #102, unchanged | merge #102 |
| 3 | `fix/rev-ops-1-history-bounds` | `90a7be3` | PR #67 + 1 local commit (comments removed) | fast-forward push, then merge #67 |
| 4 | `chore/agent-rules` | `ef412ef` | new, stacked on #101 | push, open PR |
| 5 | `fix/rev-pkg-1-latex-jinja2` | `032e057` | new (REV-PKG-1) | push, open PR |
| 6 | `fix/rev-analysis-10-dt-provenance` | `1fd8d7a` | new (B-2) | push, open PR |
| 7 | `fix/rev-analysis-11-msd-comoving` | `f603894` | new (B-1) | push, open PR |
| 8 | `fix/rev-io-13-type-mass-mismatch` | `fd4401b` | new (issue draft 4) | push, open PR |
| 9 | `docs/waiting-20261217` | this file | new | push, open PR |

Branches 5–9 form one linear stack on `local/integration` (= 4 + merges of 2
and 3). `local/integration` itself is not meant for GitHub. Recommended: merge
1–4 first; then rebase 5–9 onto the new `main` before their first push (no
force-push is needed because they were never pushed), so each PR shows only
its own commits.

## Questions

1. **Push and PR batch.** May the branches above be pushed and the PRs opened
   or updated in that order? Merging stays your action or an explicit request.
   Follows: push 1–4, wait for merges, rebase and push 5–9.
2. **NSCC verification (layer 3).** May the stack be verified on NSCC through
   PBS (`-P 11004127`): `LKPR_SLOW=1 tests/run.py` in NumPy and native mode, and
   `/verify-lkpr full`? Expected cost (guessed; no earlier NSCC timing is
   recorded): the fast suite takes 6.5 min on one kramers core, so roughly
   four 1-core jobs of under 1 h each, a few core-hours in total. Follows: the
   job script is prepared on request, results go into BACKLOG and the devlogs.
   Covers the RDF fingerprint and the oracle, which were not run on kramers.
3. **Log timestep into the session dt (B-2 follow-up).** When a log is loaded
   without an input, should its `timestep` become the session `dt_fs`
   (explicit evidence, with a warning on conflict with the dump heuristic)?
   Recommended: yes, as a new item under ADR-0005. It changes the time axis for
   users who load log + dump today.
4. **MSD comoving conventions (REV-ANALYSIS-11).** (a) Is the first analysed
   frame's box length the right reference for converting fractional
   displacements to Å? (b) Is the data file the only acceptable mass source for
   `--remove-com`? (c) Should the interactive `analyze msd` prompt offer the
   two options? Current choices are recorded in `docs/decisions.tsv` and stay
   in force until changed.
5. **Prep-side mass override (REV-IO-13 follow-up, AGENTS.md §8).** Should
   `lkpr prep` offer to replace data-file masses with the force-field preset
   for externally generated data files? Recommended: no; the warning is enough.
6. **Human-gated backlog items (AGENTS.md §8).** REV-PREP-2, -3, -5, -6, -8 and
   AUDIT-20261104 D-1, D-2 change generated inputs, structures or job scripts.
   Which may proceed?
7. **Open design decisions in the backlog.** REV-UI-5 (should batch plots save
   and use recipes?), REV-REF-5 (CIF case and seam scope), the REV-IO-12 policy
   (warn or raise on non-increasing dump timesteps), GEN-8 (which non-Fe
   reference system).
8. **`Claude outputs/lkpr-issue-drafts-20261031.md`** (untracked). Its four
   drafts are done or in the BACKLOG now. Delete it?

## Not blocked, next in line

- ruff `F` findings (26: 19 F541, 3 F401, 3 F841, 1 F601). F601 is a repeated
  dict key and may be a real bug; fix them and widen the rule set.
- REV-TEST-6 (native stale dump detection flaky on NSCC), REV-TEST-1,
  AUDIT-20261104 C-2 (exports carry no reproduction metadata), the unreachable
  `elif` in `shell.py` `_export_summary`.
- Stale INTERFACE-ROADMAP header (`96df725`) and the "49 done" count.
- The one-time `ruff format` commit, after the open PRs are merged.
