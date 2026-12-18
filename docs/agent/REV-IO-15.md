# REV-IO-15 to REV-IO-20: AUDIT-20261104 area A, P3 findings in the io/parsers layer

Source: `docs/agent/AUDIT-20261104.md` Appendix A, findings A-2, A-3, A-4, A-5, A-7, A-8. Branch `fix/audit-a-io-p3`. Tests: `tests/test_io_p3.py`, `tests/test_fs_conversion.py`.

## A-2 blank lines, stream versus LazyFrames (REV-IO-15)

`DumpReader.index()` ended each atom block at the next `ITEM: TIMESTEP` (or the preamble items before it), so blank lines after the last atom row stayed in the block and `_parse_block` rejected it; the streaming pass skips blank lines between frames. `index()` now trims trailing blank lines from every block (`_trim_blank_tail`). A blank row among the atom rows still fails on both paths (same "invalid atom lines" error). The native extension only parses an already cut atom block, so it needs no change; the tests compare both paths with the native backend on and, per reader, off (`reader._native = None`), and the module was also run with `LKPR_NO_NATIVE=1`.

## A-4 data-file header errors (REV-IO-16)

The `N atoms`, `N atom types` and `lo hi xlo xhi` header lines now raise `ValueError("<file>:<line>: invalid ...")` instead of the bare `int()`/`float()` message. The existing type is `ValueError` everywhere in `_parse_data_file`, so callers that catch it are unaffected.

## A-5 parse_dump docstring (REV-IO-17)

The `parse_dump` docstring misstated `max_frames` (0 means unlimited). It is removed per AGENTS.md section 5 and its corrected text is kept in the REV-IO-17 section at the end of this file.

## A-7 one fs conversion (REV-IO-18)

`lammpkeeper.io.metadata.fs_per_time_unit(units)` owns the metal/real table (`_FS_PER_TIME_UNIT` kept) and raises `ValueError` for any other style. `derive_dt_fs` keeps its `(None, reason)` contract by catching it; `parse_log` (dt_fs), `parse_input` (dt_fs) and `SessionState._legacy_timestep` (the inverse) call it. No value changes: `timestep * 1000.0` for metal, `timestep * 1.0` for real, as before.

## A-8 reaction_type (REV-IO-19)

Misclassification reproduced: `pair_coeff * * pot.yace Fe Os` gave "Fe-O interaction" (`'O' in 'Os'`); any element token containing `fe` also matched. The check now compares whole symbols, case-insensitively as before. The `oxid` stage-text substring is unchanged (no misclassification demonstrated, and tightening it would change labels such as "pre-oxidation"). Provenance: the label is already printed by the shell as "Reaction: ..." and is not used by analysis, so no new config key was added. All fixture inputs under `tests/fixtures` keep their classification (listing diffed before and after).

## A-3 mid-run timestep change: design note (REV-IO-20 is only the message)

What LAMMPS allows: `timestep` may be changed between `run` commands (including `run N pre no/post no` chains); each run uses the dt in force at its start, and `reset_timestep` restarts the step counter independently. Realistic scripts use a small dt for minimization or soft start and a larger one for production. The thermo `Step` column counts steps, not time, so `parse_log` cannot turn steps into one physical axis when dt changes; ADR-0005 therefore chose to reject, and so does `parse_input` for two different declared values.

What the time axis should be if supported: elapsed time per block, `t_block = t_start_of_block + (step - step0_of_block) * dt_block`, with `t_start_of_block` the accumulated time of earlier MD blocks (as `elapsed_md_steps` already skips unknown inter-block gaps). `dt_fs` would no longer be one float but a per-block value.

Options for the maintainer:
1. Keep rejecting (current); only the message improved (REV-IO-20: file, line, old and new value).
2. Per-block dt: `parse_log` returns `block_timesteps`/`block_dt_fs` next to the single `dt_fs`, which becomes None when blocks differ; consumers (`time_basis`, thermo plots) use the per-block array; `parse_input` records `timesteps` as a list of (line, value) and leaves `dt_fs` unresolved when they differ.
3. Resolve to the last or the longest-run value with a visible warning (rejected: a guess, contradicts ADR-0005).
Option 2 needs an ADR amendment and changes public result keys, so it was not implemented.


## REV-IO-17: parse_dump docstring (AUDIT-20261104 A-5)

The `parse_dump` docstring said `max_frames` "stops reading after this many frames" and did not mention that 0 means unlimited. AGENTS.md section 5 requires removing, not editing, a docstring when a change touches a line inside it, so the docstring was removed from `lammps_post/parsers.py` (no behaviour change). The text below is the old docstring verbatim except the corrected `max_frames` line ("None or 0 reads every frame").

Behaviour is pinned by `tests/test_dump_reader.py`: `test_stride_and_max_frames` (`max_frames=0` yields all 10 frames, `max_frames=2` with stride 3 yields two) and the equal-results case with `max_frames` 4 and 5.

```text
    Universal LAMMPS dump / lammpstrj trajectory file parser.

    Reads the standard LAMMPS dump format, which consists of repeated
    blocks of the form:
        ITEM: UNITS          (optional, `dump_modify units yes`: once per file)
        <unit style>
        ITEM: TIME           (optional, `dump_modify time yes`: every frame)
        <elapsed time in the unit style's time unit>
        ITEM: TIMESTEP
        <timestep number>
        ITEM: NUMBER OF ATOMS
        <N>
        ITEM: BOX BOUNDS ...
        <xlo xhi>
        <ylo yhi>
        <zlo zhi>
        ITEM: ATOMS <col1> <col2> ...
        <atom data lines x N>

    Column names come from the first 'ITEM: ATOMS' header and must stay
    unchanged in later frames. Retained columns other than 'element' must
    be numeric; arbitrary labels in 'element' are stored separately, not
    interpreted as chemical identities. Coordinates are returned as stored,
    without scaled/unwrapped conversion or image-flag reconstruction.

    Both .dump and .lammpstrj files use this identical format — file
    extension does not matter.

    Args:
        filepath:   str — Path to the dump or lammpstrj file.
        max_frames: int or None — Stop reading after this many frames; None or 0 reads every frame.
                    Useful for quick previews of large trajectories.
        stride:     int — Read every Nth frame (default: 1 = all frames).
                    stride=10 reads frames 1, 11, 21, ... to reduce
                    memory usage for long trajectories.
        columns:    iterable[str] or None — Keep only these columns
                    (e.g. ANALYSIS_COLUMNS). None keeps every column.
        dtype:      numpy dtype of the 'atoms' arrays (float32 halves memory).
                    Retained id/type values must round-trip exactly in it.
        box_model:  bool — Opt into per-frame Box metadata and restricted tilt.
                    Tilted frames require literal Cartesian x, y, z columns.

    All frames are held in memory; iterate a DumpReader instead to process
    one frame at a time. The unit style of an 'ITEM: UNITS' item is not
    returned here; it is `DumpReader(filepath).units`. UNITS/TIME errors and
    the non-increasing-timestep RuntimeWarning are DumpReader's.

    Returns:
        frames:  list[dict] — One dict per frame with keys:
                   'timestep' (int)     — MD step number
                   'time'     (float)   — Elapsed MD time of an 'ITEM: TIME'
                                          item, in the unit style's time unit
                                          (ps for metal, fs for real); present
                                          only for frames that carry the item
                   'natoms'   (int)     — Number of atoms in this frame
                   'box'      (ndarray) — Physical bounds, shape (3, 2); in
                                          Box-aware mode, 'cell' and 'tilt'
                                          retain the complete restricted cell
                   'atoms'    (ndarray) — Shape (N, n_cols): all numeric atom data
                   'elements' (ndarray[str] or None) — Element symbols if 'element' column exists
        columns: list[str]  — Names of numeric columns in order (e.g., ['id','type','x','y','z','q'])
        col_idx: dict[str, int] — Mapping from column name to index in the atoms array.
                   Example: col_idx['z'] = 4 means atoms[:, 4] gives z-coordinates.
```
