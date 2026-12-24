# REV-VERIFY-7: native parser state in doctor.txt, verify.sh fails on a missing fixture

Branch: `fix/rev-verify-7-native-doctor` on `fix/rev-analysis-15-empty-mask`. AUDIT E-8 items 3 and 4, answers accepted 2026-12-24.

## Item 3: native parser state

`verify_refs.py` never said whether the optional Rust dump parser was loaded, and SKILL.md claimed a "NumPy-only core" that the script does not enforce. `doctor()` now adds one line, which is also written to `doctor.txt`:

- `native parser: available (loaded from <path>; atom blocks use the native path)`
- `native parser: not available (extension not built or not importable; atom blocks use the NumPy path)`
- `native parser: not available (disabled by LKPR_NO_NATIVE; atom blocks use the NumPy path)`
- `native parser: unknown (...)` if `lammps_post.parsers` cannot be imported.

The line reads `lammps_post.parsers._native`, the module the checks use. SKILL.md no longer promises a NumPy-only core and mentions the line.

## Item 4: missing fixture

`verify.sh` recorded `SKIP post - fixture missing` and exited 0. It now records `FAIL post - fixture missing: <path>; the Fe-O post drive did not run`, sets the Fe-O status to FAIL, prints the message on stderr and exits 1. Gating changes only in checkouts without `tests/fixtures/ace_examples/regular_MD/traj.dump`. The missing water fixture stays a named SKIP (not part of this decision).

## Tests

`tests/test_verify_native_doctor.py` (registered): doctor line for available, not built and disabled; `doctor.txt` content; `verify.sh quick` with and without the fixture in the fake checkout. `_run_verifier` in `tests/test_audit_verifier.py` gained a `with_fixture` argument. Before: 5 of 6 fail (the 6th, fixture present, guards the pass path); after: 6 pass. Related modules `test_verify_refs`, `test_verify_evidence_dirs`, `test_audit_verifier` pass.

## Open

Dirty-tree marker in the evidence SHA and the runner module-count check (E-8 other items) stay open. The full runner is run by the orchestrator.
