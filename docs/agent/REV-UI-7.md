# REV-UI-7: exports carry reproduction metadata (AUDIT-20261104 C-2)

## Scope

AUDIT-20261104 C-2. CSV and LaTeX exports carried header lines only for the RDF
frame window and, since REV-ANALYSIS-10/11, the time basis and MSD convention.
Nothing recorded the code version, the loaded files, the species map, the
surface plane (and whether it was detected or set), the charge threshold, or
which cache key a prefix export picked. `export summary` printed the timestep
without saying whether it was explicit, guessed or manual. A table could not be
reproduced or audited from the file alone.

## Design

- `LammpsPostShell._provenance_lines(key)` returns, in this order:
  `lammpkeeper: <VERSION>`, `result: <cache key>` (exports only),
  `sources: input=…; data=…; dump=…; log=…; manifest=…` (loaded ones),
  `species: <type>=<label>, … (metadata | set types)`,
  `surface_z: <z> Å (auto | manual)` when known, and `q_threshold: <q> e`.
- CSV (`# `) and LaTeX (`% `) exports write the existing result header lines
  (frame window, r_complete, time basis, MSD convention) first and the
  provenance lines after them, so the first header line keeps its meaning.
- `export summary` prints `Timestep: <dt> fs [explicit|guessed|manual]` and a
  `Provenance:` block with the same lines.
- Session values are recorded at export time. They equal the values the cached
  results were computed with, because every setting listed above clears the
  result cache when it changes (`set surface_z`, `set types`, loads and unloads
  through `_invalidate_metadata`); `q_threshold` has no setter.

## Decisions and rejected alternatives

- One provenance block for every export, not per analysis: the cost is a few
  lines and the reader does not need to know which setting an analysis reads.
- Rejected: a sidecar metadata file (two files to keep together); storing a
  provenance snapshot in every cached result (duplicates state that cache
  invalidation already keeps consistent); a git commit id (an installed
  package has none; the version is always known).
- Not in scope: overwriting existing export files without notice (also listed
  under C-2); it changes file-handling behaviour and stays a separate item.

## Verification

New `tests/test_export_provenance.py` (4 tests: CSV header with version,
result key, input and dump paths, species origin, manual surface 12.5 Å,
q_threshold and time basis; auto surface labelled auto; prefix export
`export csv msd` names `msd_O`, LaTeX too; summary marks `[guessed]` and
`[explicit]` and lists the provenance). 0 of 4 pass before, 4 of 4 after.
Two existing assertions that the CSV column header is the second line
(`test_dt_provenance`, `test_audit_workflow`) now take the first non-comment
line; the first-line assertions are unchanged. Export-related modules
(`test_export_provenance`, `test_dt_provenance`, `test_output_failures`,
`test_audit_workflow`, `test_rdf_cutoff`, `test_msd_comoving`): 57 passed.
