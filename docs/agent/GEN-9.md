# GEN-9: package layout and deprecation shims (devlog)

Branch `gen/gen-9-package-layout`, based on `gen/gen-7-s8-generic-md` (684190e). Date 2026-12-24. Layout from accepted ADR-0001; rules 1 to 4 of `docs/agent/PARENT-REPOSITORY.md` kept (all code inside `lammpkeeper/`, no repo-root paths, no new dependency, no new data format). Status: done on the local branch, pending layer 3 on planck. The version is not bumped (open question 1).

## 1. What moved

| Old | New |
|---|---|
| `lammps_post/__init__.py` (constants, docstring) | `lammpkeeper/post/__init__.py` |
| `lammps_post/{analysis,cli,display,parsers,plotting,references,shell,state,__main__}.py` | `lammpkeeper/post/<same name>.py` |
| `lammps_pre/cli.py`, `shell.py`, `display.py`, `__main__.py` | `lammpkeeper/prep/cli.py`, `shell.py`, `display.py`, `__main__.py` |
| `lammps_pre/__init__.py` constants `A_FE_BCC`, `O2_BOND_LENGTH`, `MASS_FE`, `MASS_O` | `lammpkeeper/domains/fe_oxidation/constants.py` |
| `lammps_pre/{builders,state,templates,writers}.py` | unchanged: already `sys.modules` shims since GEN-7 S5 |

`lammpkeeper/post/analysis.py` and `references.py` were already re-export or `sys.modules` modules (GEN-4); they moved as they were. Nothing was split. The prep names do not clash with `recipe`, `config`, `structure`, `placement`, `manifest` or `recipes/`; the names `cli.py`, `shell.py` and `display.py` in `lammpkeeper/prep/` are distinct from `lammpkeeper/cli.py` (the `lkpr` router) and `lammpkeeper/shell.py` (hosted shell) by package. Internal imports now point at the Fe-O domain modules directly (`lammpkeeper.domains.fe_oxidation.prep_state` and so on) instead of through `lammps_pre`.

## 2. Shim mechanism

- One file per old module in `lammps_pre/` and `lammps_post/`: `from lammpkeeper.<pkg> import <name> as _implementation; sys.modules[__name__] = _implementation` (the S5 and GEN-4 pattern). The legacy name and the new name are the same module object, so `monkeypatch.setattr` through either path acts on one namespace.
- The two packages call `lammpkeeper.common.legacy.deprecate_package` from `__init__`. It emits one `DeprecationWarning` ("... use lammpkeeper.prep instead", `stacklevel=3`, so the warning points at the importing line) and swaps the module class so that a fixed list of package constants (`VERSION`, `WONG_PALETTE`, `A_FE_BCC`, ...) forwards reads and writes to the new owner. The legacy package stays a real package with its own `__path__`, so the per-module shim files are found. Forwarding is limited to named constants: a generic `__getattr__` onto `lammpkeeper` would answer `from lammps_pre import cli` with the router `lammpkeeper.cli`.
- `lammps_pre/__main__.py`, `lammps_post/__main__.py`, `lammps-pre.py` and `lammps-post.py` call `lammpkeeper.{prep,post}.cli.main`. `python -m lammps_pre` still warns once (it imports the legacy package) but the default filter hides it unless `-W` is given; the scripts and `python -m lammpkeeper.prep` / `.post` do not warn.
- Internal code (`lammpkeeper.*`, the verify skill script) imports only new paths: `python -W error::DeprecationWarning -c "import ..."` over 18 internal modules succeeds and `sys.modules` holds no `lammps_pre*` or `lammps_post*` afterwards (`tests/test_gen9_layout.py`).

## 3. Persisted module paths

Searched `lammpkeeper/` and `rust/lkpr-rs/src` for `pickle`, `marshal`, `shelve`, `copyreg`, `__module__` and class-name serialisation: no hits. The JSON the tools write (run manifest, job events and snapshots, registry hashes) carries no class or module names, and the shell history file holds typed commands. No old file therefore needs a loader. The one artifact tied to a package directory is the optional native parser `_dumpparse.abi3.so`: `native/build.sh` installs it into `lammpkeeper/post/` when that directory exists beside `native/` and into `lammps_post/` otherwise (the fallback keeps `tests/test_native_build_script.py` valid unedited). An object built earlier into `lammps_post/` is not loaded; the parser falls back to the NumPy path until `native/build.sh` is run again. No native object exists in this worktree, so the native path was not exercised (two native tests skip).

## 4. Moved comments

Comments and docstrings of the moved files were removed (no-comments check treats a moved file as added lines) with a one-off script that records each one by file and enclosing definition; text is in `docs/agent/GEN-9-moved-comments.md`. `# noqa` marks were replaced by redundant-alias imports (`from lammpkeeper import VERSION as VERSION`, `import readline as readline`, `import Axes3D as Axes3D`), which keep the same behaviour without a suppression.

## 5. Follow-up debt (not done, outside the approved scope)

- `lammpkeeper/post/parsers.py` (3180 lines) should split into `io` readers and domain classification; `references.py` shim should become domain data; `plotting.py` (2300 lines) and `shell.py` (5300 lines) are single modules. The same holds for `lammpkeeper/prep/shell.py` (1300 lines).
- The Fe-O prep modules keep the names `prep_state`, `prep_builders`, `prep_templates`, `prep_writers` from GEN-7 S5; renaming is a later cleanup.
- Docstrings and comments that still name `lammps_pre` / `lammps_post` (`lammpkeeper/__init__.py`, `cli.py`, `common/mapping.py` (a protected file), `io/metadata.py`), `.claude/skills/verify/features/*.md` and the verify reference JSON `source` strings were left, since editing them would add changed comment lines and the shims keep them accurate. `MIGRATION.md` is a design record and is unchanged.
- The legacy wrapper scripts keep their old docstrings.
- Removal of `lammps_pre` / `lammps_post` at the next major version, with the shim tests deleted or turned into "import fails" tests.

## 6. Checks

- `tools/check.py pre-commit` passed before each of the commits (identity, no-comments, python-compile, ruff, modes, shellcheck, rust fmt+clippy).
- Post and session modules after the post move: 118 passed (nine modules). Prep modules after the prep move: 165 passed (19 modules, including `test_prep_baseline` unedited). `tests/test_gen9_layout.py`: 9 passed.
- Full fast suite (`tests/run.py`, no `LKPR_SLOW`): `1194 passed, 0 failed, 18 skipped`. Skips: 5 opt-in LKPR_SLOW tests (`test_regression_numeric` rdf/msd slow, `test_audit_rdf_oracle` fixture rdf, three in `test_spce_water_reference`) and 13 native-parser tests (no `_dumpparse` built here: `test_dump_reader`, `test_periodicity`, `test_slab_reference`, `test_species_metadata` x2, `test_triclinic_io`, `test_dump_comment_tokens` x3, `test_row_width` x2, `test_dump_whitespace` x2).

## 7. Open questions for the maintainer

1. Version: BACKLOG said "version bump"; the number was left at 1.2.0 (release decision). A deprecation notice usually goes with a minor release (1.3.0), removal with 2.0.0.
2. Is "the next major version" the right removal point for the shims, and should the warning text name a version once one is chosen?
3. Should `python -m lammps_pre` / `lammps_post` stay silent for users (default filter hides the warning) or print a visible notice to stderr? The task asked for the import warning only.
4. Layer 3 (planck, `/verify-lkpr full`) is still to run: the done-when of the backlog item mentions only tests and README, but the move touches every post import.
