# LammpKeeper — Claude Code instructions

@AGENTS.md

`AGENTS.md` is the shared rule set for every agent. This file adds the rules for
unattended Claude Code work and the table of how each rule is enforced. Where
the two disagree, the stricter rule wins.

- No comments in code: no comments or docstrings, doc comments and lint
  suppressions included, in any added or changed line of code, tests, tools,
  scripts or configuration. A shebang line is the only exception. Existing
  comments are not deleted in bulk. Reasons go in commit messages and
  `docs/decisions.tsv`; Markdown documents are welcome (AGENTS.md §5).
- Commits carry only the maintainer's identity, `Kim Donghwan
  <e1075536@u.nus.edu>`, with no co-author lines. This holds for subagents too.
- Local machine (kramers): light checks only, such as single test modules, the
  fast `tests/run.py` and `cargo test` of `lkpr-rs`. Heavy work (`LKPR_SLOW=1`,
  native and NumPy modes, `/verify-lkpr full`, LAMMPS runs, benchmarks) runs on
  `dirac` or `planck` (AGENTS.md §4): at most half the cores for the whole `kim`
  account, counting what already runs there, no `sudo`, work folders under the
  home directory only. Stop at any step that needs a password, such as an NSCC
  login.
- Python: use `.venv/bin/python` (created with `pip install -e .[all,dev]`).
- Before committing, run layer 1 yourself (`.venv/bin/python tools/check.py
  pre-commit`) and fix what it reports. Never use `--no-verify`.

## Verification layers

Install the hooks once per clone: `.venv/bin/python tools/check.py hooks-install`
(sets `core.hooksPath` to `.githooks`).

| Layer | When | What | Command |
|---|---|---|---|
| 1 | `pre-commit` hook | identity; no new comments in added or changed lines (a comment that only moved with whitespace does not count); staged Python compiles; ruff check (E9 and all of F) and `ruff format --check`; shell scripts executable; shellcheck (severity warning); `cargo fmt --check` and `clippy -D warnings` for each crate the commit touches | `tools/check.py pre-commit [--all-crates]` |
| 1 | `commit-msg` hook | identity; no co-author lines | `tools/check.py commit-msg <file>` |
| 2 | `pre-push` hook | the pushed tip is the checked-out `HEAD` with no modified tracked files; pushed commits carry only the maintainer's identity; fast `tests/run.py` with an isolated HOME; `cargo test` of `lkpr-rs`; `cargo build` of `native` | `tools/check.py pre-push` |
| 3 | before a branch is offered for merge | `LKPR_SLOW=1` suite in NumPy and native mode, `/verify-lkpr full`, on `dirac` or `planck` | records in the item's devlog and `docs/agent/BACKLOG.md` |

Merge commits made with `git merge` run `commit-msg` only; the commits they
bring in were checked on their own branches. `tools/check.py comments --range
A..B` checks a range by hand.

## Autonomous work

The maintainer has asked for development to run with as few interruptions as
possible.

1. When a step is done (layer 1 and the relevant tests green, committed to its
   local branch), move on to the next step of the agreed order without asking.
2. Settle reversible choices with the recommended option and record the reason in
   `docs/decisions.tsv`.
3. Everything that needs the maintainer's decision or data goes into
   `docs/waiting-for-user.md` as a question that says what is needed and what
   follows. That file also keeps the list of branches waiting for push and PR
   approval. Meanwhile keep working on what is not blocked.
4. Nothing leaves this machine without the maintainer's batch approval: no
   `git push`, no PR creation, no GitHub issues or comments. Never merge a PR,
   release, tag or handle credentials. The repository is public, so every push
   is a public push. Copying the checkout to dirac or planck for verification
   is allowed.
5. The human gates of AGENTS.md §8 stay in force: stop, record the question and
   continue elsewhere. Verification runs on dirac or planck within the limits
   above need no approval; production LAMMPS runs and anything on NSCC are
   reported with their expected cost first.

## Branches

Every item has its own branch and, later, its own PR (AGENTS.md §2). Until the
open PRs are merged on GitHub, new work starts from the local branch
`local/integration`, which merges the open PR branches and `chore/agent-rules`;
once those PRs are merged, each feature PR shows only its own commits.

## Rule-to-enforcement table

| Rule | Enforcement | Location |
|---|---|---|
| No comments or docstrings in added or changed lines; no lint suppressions | `tools/check.py` no-comments over the staged diff (Python, Rust, shell, TOML, YAML) | `tools/check.py`, `.githooks/pre-commit`, `tests/test_check_tool.py` |
| Commits carry only the maintainer's identity, no co-author lines | `commit-msg` hook; `pre-push` checks every pushed commit | `.githooks/commit-msg`, `.githooks/pre-push`, `tools/check.py` |
| Python syntax and undefined names | ruff `E9` and all of `F` | `pyproject.toml` `[tool.ruff]`, `tools/check.py` |
| Python layout | `ruff format --check` (quote style preserved, Markdown excluded) in pre-commit and in the fast suite; the one-time format commit is listed in `.git-blame-ignore-revs` | `pyproject.toml` `[tool.ruff.format]`, `tools/check.py`, `tests/test_check_tool.py` |
| Rust formatting and lints | `cargo fmt --check`, `cargo clippy -D warnings` per touched crate | `tools/check.py` |
| Shell scripts and hooks are executable and pass shellcheck | modes check (100755 in the index), `shellcheck --severity=warning` | `tools/check.py` |
| Build and fast tests pass before a push | `pre-push` hook | `.githooks/pre-push`, `tests/run.py` |
| Never `--no-verify` | instruction (git cannot forbid it) | this file |
| Heavy computation only on dirac or planck, at most half the cores | instruction | this file, AGENTS.md §4 |
