# REV-UI-5: batch plots save and use recipes

## Scope

Found during REV-UI-2: noninteractive and batch runs of the common-option plots
(charge, charge_z, oar, penetration, penetration_trend, dissociation, spin)
saved no recipe, so `plot redo charge` after a batch `plot charge` reported
none; batch oar, penetration, penetration_trend, dissociation and spin also
ignored saved recipe values and drew with session defaults, while batch charge
and charge_z read them. Decided on 2026-12-18 (maintainer accepted the
recommendation): batch plots record what they used and read recipes the same
way for all seven.

## Design

- `_batch_common_opts(plot_name, spatial)` builds the option dict exactly as
  `_iplot_common_opts` builds its defaults (saved recipe first, then session
  normalization, z focus for spatial plots, line width and figure size), saves
  it under the same normalized recipe key and returns it without prompting.
- `_common_opts(plot_name, batch, edit_mode, spatial)` picks the batch or the
  interactive helper. All seven handlers call it and then render the same way
  in both modes, so batch, `plot redo` and noninteractive runs use identical
  values for identical recipes.
- Recipe keys are unchanged (`charge_evolution`, `oxygen_absorption_rate`,
  ...), so `plot redo/edit` and existing sessions keep working.
- The docstrings of five handlers described the old batch behaviour and are
  removed.

## Verification

New `tests/test_batch_recipes.py` (4 tests, plotting functions replaced by
recorders): every batch plot saves a recipe with the line width and
normalization it used; every batch plot reads a saved `normalize`/`lw`
recipe; `plot <name>` then `plot redo <name>` finds the recipe for all seven;
charge_z batch keeps the recipe z focus. 3 of 4 fail before (the charge and
charge_z read paths already worked), 4 of 4 after. `test_recipe_alias`,
`test_species_plot_labels`, `test_audit_workflow`, `test_output_failures` and
`test_z_range_prompt` pass (44 with the new module).
