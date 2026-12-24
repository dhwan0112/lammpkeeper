# REV-ANALYSIS-15: `empty` mask for empty selections

Branch: `fix/rev-analysis-15-empty-mask` on `fix/rev-geom-2-wrap-nonperiodic`. AUDIT-20261104 B-6, option (c) accepted 2026-12-24.

## Problem

An empty selection gives 0.0 in charge evolution (avg, max), OAR and OR, but NaN in `analyze_penetration` (`o_min_z`). A reader of the arrays cannot tell an empty frame from a real zero.

## Change

- `analyze_charge_evolution` (`empty = n_total_fe == 0`), `compute_or` (no Fe selected), `compute_oar` and `analyze_penetration` (`n_total == 0`) add `empty`, a boolean array with one entry per frame. No other key or value changes.
- Consumers checked: plots read named keys only; the cache is in memory only; `lkpr exec` JSON protocol does not carry analysis results; `_export_columns` (CSV, LaTeX) and the summary iterate every 1-D array of a cached result, so they now skip the key `empty`. Without that skip a bool column would appear in CSV and LaTeX files and the summary would gain a line. Exported files are unchanged.
- Penetration trend and profile results are not touched.

## Tests

`tests/test_empty_mask.py` (registered in `tests/run.py`), 7 checks. Before: 6 fail with `KeyError: 'empty'`; the export check passed trivially. With the shell filter removed, the export check fails (`AssertionError: charge`), so it guards the filter. After: all 7 pass, plus 170 checks in related modules (charge, OAR, penetration, exports, recipes, slab and triclinic reference) pass.

## Open

Full runner and slow goldens are run by the orchestrator. Value changes (NaN everywhere) were not chosen.
