# REV-ANALYSIS-10: time axes record the dt_fs they were built with

Status: implemented on branch `fix/rev-analysis-10-dt-provenance`, not committed or pushed.
Source: AUDIT-20261104 finding B-2; ADR-0005 "Units and time".

## Scope

Every time-dependent shell analysis (charge, OAR, OR, penetration, penetration trend, penetration profile, O2 dissociation, spin, MSD) multiplies steps by the session `dt_fs`. Dump-only loads use the 0.25 fs heuristic, so the ACE fixture (true dt 1 fs) gets times and rates that are 4x off. Only a load-time RuntimeWarning said so; results, plots and exports did not.

No numeric change: values, goldens, defaults and analysis function signatures are untouched. Out of scope: promoting the log timestep into the session dt, B-1 (MSD affine/COM).

## Design

- `SessionState.time_basis()` returns `{'dt_fs', 'source', 'note'}`. `source` is `manual` for `set dt`, otherwise the metadata status (`explicit`, `guessed`). No metadata published at all gives `guessed` (legacy session default). It reads `dt_fs`, so an unresolved timestep still raises as before.
- `LammpsPostShell._annotate_time_basis(result)` attaches it to non-empty result dicts at the nine cache sites. For `guessed` it prints one warning line: the guessed value, why, and how to supply the real timestep (load an input with units and timestep, or `set dt <fs>`).
- `analysis.describe_time_basis` renders the basis; used by `_export_header_lines` (csv `# `, latex `% `) and the summary.
- `plotting._time_label(data)` returns `Time (ps)` or `Time (ps; guessed dt_fs=X fs)`; used by all result plotters after `plot_charge_evolution`. Thermo plots (log-owned time) are unchanged.

## Decisions

| Choice | Rejected alternative |
| --- | --- |
| Shell attaches `time_basis` after the call | New optional `time_basis` parameter on nine analysis functions: more signature churn, and direct callers and goldens would see a changed dict |
| Annotate only non-empty dicts | Always attach: an empty `{}` result would turn truthy and break `if result:` guards |
| Axis-label suffix for plots | Legend text: most of these plots have no legend entry that spans the time axis |
| Warn on guess in the shell, not in analysis | Raise on guessed dt: ADR-0005 forbids silent heuristics but a block would break existing dump-only workflows (a default change) |
| `manual` is its own source and not a guess | Treat `set dt` as guessed: it is explicit user intent |

## Verification (measured)

- `tests/test_dt_provenance.py`: 0 of 8 pass before the change (KeyError `time_basis`, missing `describe_time_basis`, `Time (ps)` label), 8 of 8 after.
- Related modules, run through their `test_*` callables: test_analysis_params 11, test_msd 29, test_audit_analysis 18, test_audit_workflow 14, test_output_failures 7, test_stale_cache 8, test_session_metadata 27, test_run_metadata 24, test_species_plot_labels 4, test_species_selection 37, test_audit_references_plots 11, test_spin_species 8, test_species_session 25, test_session_overrides 6; all pass, 0 failures. test_regression_numeric: 1 pass, 1 named skip (LKPR_SLOW golden, not run).
- The slow goldens call the analysis functions directly, so their hashes cannot see the new key.

## Limits

- `tests/test_output_failures.py` asserted the CSV's first line is `time,msd`; with a guessed basis the first line is now a `# time_basis:` comment, so it filters comment lines.
- CSV/LaTeX consumers of time-dependent exports now see one leading comment line (same as RDF).
- Results cached before an upgrade have no `time_basis`; plots and exports treat them as before.
- The `_export_header_lines` docstring still describes only RDF; not edited under the no-comment rule.
- Cached results are not re-annotated when `set dt` changes later; `set dt` already invalidates time-dependent caches (see test_stale_cache).
- Thermo/log plots already warn separately; not changed.
