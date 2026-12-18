# REV-UI-8: say when a plot or export replaces a file (AUDIT-20261104 C-2, remainder)

## Scope

AUDIT-20261104 C-2 listed "plots/exports overwrite existing files without
notice"; REV-UI-7 left it out because it touches file handling. Plot saves
(`_save_fig`), `export csv`, `export latex` and `export summary` replaced an
existing file and printed only `Saved:` or `Exported:`, the same line as for a
new file. AGENTS.md section 2 forbids silent behaviour. No other writer of
user-visible output files exists in `lammps_post` (checked with a search for
`savefig(` and `open(..., 'w')`).

## Design

- `lammpkeeper.common.display.announce_overwrite(path)` is a context manager:
  it records whether `path` exists, runs the write, and only after the write
  succeeded prints `Overwrote existing file: <path>` through `progress_msg`.
  A failed write therefore never claims a replacement.
- Every site goes through it: the four `savefig` calls of `_save_fig` (png, pdf,
  svg and the three files of the legacy `both` mode, each path checked on its
  own, so a rerun that replaces only the png says so for the png), the CSV,
  LaTeX and summary writers in `shell.py`.
- The path is printed plain, without colour codes, so it can be searched and
  tested. File names, flags, exit codes and generated LAMMPS inputs are
  unchanged; the file is still replaced.

## Rejected alternatives

- Refusing to overwrite: breaks batch scripts that rerun the same command, and
  output names are public API.
- A `--force` flag or an interactive prompt: new CLI surface and a hang in
  non-interactive runs; the notice gives the audit trail without either.
- Numbered or time-stamped file names: changes public output names and leaves
  stale files behind.
- A notice only in the shell layer: plots are saved in `plotting.py`, so the
  rule would not be uniform.

## Verification

New `tests/test_overwrite_notice.py`, 5 tests: CSV, LaTeX, summary and PNG plot
save, each with no notice on the first write and the notice with the exact path
on the second; and a pre-existing file is really replaced with the new content
while the notice is printed. Before the change 0 of 5 passed (output showed only
`Exported:` or `Saved:`); after it 5 of 5 passed. Touched and neighbouring
modules passed: test_export_provenance 4, test_dt_provenance 8,
test_audit_workflow 14, test_audit_references_plots 11,
test_plot_species_threshold 9, test_species_plot_labels 4, test_rdf_cutoff 6,
test_check_tool 16. Fast suite: 948 passed, 1 failed, 2 skipped (the two skips are the opt-in LKPR_SLOW goldens). The one failure, test_job_signals.test_interrupt_stops_the_solver_with_term, is a timing test unrelated to this change; it passed 5 of 5 twice when rerun alone (other agents were loading the machine).
