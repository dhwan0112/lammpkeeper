# REV-UI-9 to REV-UI-15: session UX P3 findings (AUDIT-20261104 C-3 to C-9)

## Scope

`lammps_post/shell.py` and `lammps_post/cli.py`; tests in `tests/test_shell_exit_status.py` (13 tests). Before the changes 10 of the first 11 drafted tests failed (failure status stayed True, `--batch ""` exited 0 into the interactive loop, `plot nonsense` created the output directory, `info` showed `not set` for 0.0, no warning for manual vs log dt, help lacked plot redo and others); all pass after.

## Items

- C-4 / REV-UI-9: `_mark_command_failed` sets `last_command_ok = False` and increments `command_failures`, as `onecmd` does for exceptions. Used at the five print-and-return sites. Output wording is unchanged.
- C-6 / REV-UI-10: `parser.error` for a blank `--batch`, exit 2 like the existing combination error.
- C-7 / REV-UI-11: the dispatch table and the type/option/source checks of `do_plot` moved before the output-directory block; messages unchanged.
- C-8 / REV-UI-12: `is not None` in `info` and the dump-load message. `_iplot_pressure` keeps `surface_z > 0` on purpose (a slab 0..surface needs a positive surface). Recipe z_focus: REV-UI-5 (cc159d8) made batch plots save and use recipes; reuse by `plot redo` is the documented behaviour, and a later `set z_focus` is applied by non-recipe paths. No change.
- C-9 / REV-UI-13: help text and a help test. The audit mentions `set theme` aliases; the code has none.
- C-3 / REV-UI-14: ADR-0005 keeps a log-declared dt as evidence over an override for thermo plots, and `set dt` already warns when it differs from evidence that includes the log dt. The remaining gap (log loaded after `set dt`) now warns from `_thermo_plot_metadata`. The resolution order is unchanged.
- C-5 / REV-UI-15: no existing test relies on the silent acceptance. Comma splitting in `do_load` is left alone.

## Questions for the maintainer

- Quoted paths containing commas in `load a, b`: splitting on commas breaks them. Quoting-aware splitting would change how existing scripts with commas in names behave; do you want it (a `shlex`-based split that honours quotes)?
- Should `--batch ""` exit 1 rather than argparse's 2? Exit 2 was chosen to match the other usage error.
