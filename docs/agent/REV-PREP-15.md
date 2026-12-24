# REV-PREP-15: job child no longer imports from the run directory

Branch `fix/rev-prep-15-child-path`, based on `docs/adr-0006-accepted`. AUDIT-20261104 D-11.

## What and why

The EXEC-2 child is started as `python -m lammpkeeper exec` with the job's cwd, so `sys.path[0]` is that directory and a `json.py` or `numpy/` in a run directory replaced the library module. The first fix (`PYTHONSAFEPATH=1`, cwd entry dropped in `__main__.py`) was dropped on 2026-12-19: the child had found `lammpkeeper` only through the cwd, so every job from an uninstalled checkout failed (see `REV-PREP-D-P3.md`, five failures on planck).

Option (b), chosen by the maintainer on 2026-12-24: when the child runs the parent's own interpreter, `LocalJob` sets `PYTHONSAFEPATH=1` and puts the directory that contains the parent's `lammpkeeper` package first on the child's `PYTHONPATH`; existing `PYTHONPATH` entries follow. Any other interpreter (explicit `python=` or `LKPR_PYTHON` naming another path) gets the environment as before, so a foreign interpreter never imports source it may not support. Rejected: (a), which would also push the parent's source into foreign interpreters, and (c), which leaves the shadowing.

"Parent's own interpreter" means the selected launch path (abspath, symlinks preserved, as EXEC-2 requires) equals `os.path.abspath(sys.executable)`. The package root is derived from `jobs.py`'s own location, so it is the package the parent imported, editable install or not.

## Python 3.9 and 3.10

`PYTHONSAFEPATH` exists from 3.11; older interpreters ignore it and `-m` still puts the cwd first. With the package root now explicit on `PYTHONPATH`, dropping the cwd entry is safe, so `lammpkeeper/__main__.py` removes `''` and `os.getcwd()` from `sys.path` before importing `lammpkeeper.cli`, only on Python below 3.11 and only when `PYTHONSAFEPATH` is set. Plain `python -m lammpkeeper` by a user (variable unset) keeps its behaviour, which matters for people running from a checkout. `lammpkeeper/__init__.py` imports nothing, so no cwd module is loaded before the drop; the interpreter's own startup imports (runpy) happen earlier and are not covered (inferred).

## Tests

`tests/test_jobs_child_path.py` (registered in `tests/run.py`):

- `test_stdlib_is_not_shadowed_by_the_run_directory`: a `json.py` that raises in the run directory; the job on the parent interpreter succeeds.
- `test_child_imports_the_package_of_an_uninstalled_tree`: copies `lammpkeeper`, `lammps_pre`, `lammps_post` to a temp tree, creates a bare venv (no editable install, `--without-pip`), puts only NumPy's site directory on `PYTHONPATH`, and asserts that the package imports from the tree cwd and does not import from the run directory, so the editable install is provably not visible. The parent runs from the tree and starts the job with cwd in another directory; the job must succeed.
- `test_parent_interpreter_gets_package_root_first_and_safe_path` and `test_other_interpreter_environment_is_unchanged`: Popen is patched to capture the child environment.

No existing expectation in `tests/test_jobs.py` changed.

## Results

- Measured (kramers, Python 3.14.4, `.venv` with editable install, isolated HOME), new module with production code stashed: 1 passed (other interpreter), 3 failed (shadowing, package root and safe path, uninstalled tree). With the change: 4 passed.
- Measured: `tests/test_jobs.py` 36 passed, 0 failed with the change.
- Not run: 3.9 and 3.10 (no such interpreter on kramers), so the `__main__.py` branch is inferred; layer 3 on planck and the full suite are for the orchestrator.
