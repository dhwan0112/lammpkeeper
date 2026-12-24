# REV-E-TOOLING-P3: AUDIT-20261104 area E P3 findings (tooling and exec)

Branch `fix/audit-e-tooling-p3`. Each item has a failing-first test; no comments or docstrings were added to code.

## Items

- REV-TEST-7 (E-9): `tests/run.py` catches `BaseException` per test and counts it as a failure; `KeyboardInterrupt` prints the summary and returns 130.
- REV-EXEC-4 (E-10): `lammpkeeper/__main__.py` runs `sys.exit(main())` only under `__main__`. The module docstring was left untouched because the comment checker flags any edited docstring.
- REV-EXEC-5 (E-5): `application._fingerprint` converts the pre-3.13 `RuntimeError` of `resolve(strict=True)` into `OSError(ELOOP)` and refuses inputs that are neither regular files nor FIFOs (`/dev/zero`, devices, sockets, directories) with `OSError(EINVAL, 'input log is not a regular file or pipe')`. FIFOs stay readable: `tests/test_rust_cli.py` blocks the backend on a FIFO log in its timeout, cancel and signal tests, and the brief forbids changing existing fixtures. A FIFO in direct `lkpr exec` therefore still blocks until a writer appears. Both reach the existing `io_error` mapping. The Python 3.14 host raises `OSError` for a real loop already, so the RuntimeError path is tested by patching `Path.resolve`.
- REV-EXEC-6 (E-6): the identity check in the `finally` of `summarize_thermo_file` runs only when `failure` is `None` or an `Exception`.
- REV-OPS-2 (E-R7): `native/build.sh` copies to `$dest.tmp.$$` and `mv -f`s over the target; an EXIT trap removes the temp file.
- REV-VERIFY-4 (E-R9): `verify_refs.py` uses `os.mkdir` with a `-<n>` suffix; same naming scheme as `verify.sh`.
- REV-VERIFY-5 (E-R10): SKILL.md Launch exports `LKPR_VERIFY_DIR` before the throwaway HOME; Evidence and Cleanup text updated; the statement that the runner starts no processes was false and is corrected. The cursor skill `verify.sh` already computes its evidence root before swapping HOME, so it needed no change.
- REV-VERIFY-6 (E-8 item 1): summary and header lines show the last traceback line for exception ERRORs.

## Verification

New modules: `test_runner_baseexception`, `test_main_import_guard`, `test_exec_input_guards`, `test_native_build_script`, `test_verify_evidence_dirs`, all registered in `tests/run.py`. Failing output before each fix is quoted in the commit bodies and the final report.

## Open

- E-5(b) FIFO half: needs either a different blocking mechanism in the test_rust_cli tests or a decision to keep FIFOs.

## Open (E-8, not done)

- Item 3: `verify_refs.py` doctor and `results.json` do not record whether the native dump parser is loaded; SKILL.md says "NumPy-only core" but the script does not set `LKPR_NO_NATIVE`. Needs a decision on the intended meaning.
- Item 4: `verify.sh` records `SKIP post - fixture missing` and exits 0 while `verify_refs.py` exits 2. Making it fail changes gating.
- The evidence-directory SHA has no dirty-tree marker.
- `tests/run.py` still does not check that executed modules equal `len(MODULES)`.

## Layer 3 follow-up (2026-12-19)

Planck layer 3 on the restacked tip `415af56` failed
`test_same_second_runs_get_distinct_evidence_directories` in NumPy, native and
`/verify-lkpr full`. planck runs from a `git archive` tarball, so
`git rev-parse --short HEAD` prints nothing and `verify_refs.py` named the
directory `20261219T024428--refs`. Commit `b0e46e6` uses the SHA only when it
is 4 to 40 lowercase hex digits and `nogit` otherwise, the placeholder
`verify.sh` writes. New test `test_evidence_directory_outside_git_is_named_nogit`
failed first with `['20261218T120000--refs', '20261218T120000-2--refs']`.
Layer 3 on `b0e46e6`: NumPy 1020 / 0 / 14, native 1033 / 0 / 1, all of
`/verify-lkpr full` PASS.
