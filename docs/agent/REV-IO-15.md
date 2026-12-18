# REV-IO-15 to REV-IO-20: AUDIT-20261104 area A, P3 findings in the io/parsers layer

Source: `docs/agent/AUDIT-20261104.md` Appendix A, findings A-2, A-3, A-4, A-5, A-7, A-8. Branch `fix/audit-a-io-p3`. Tests: `tests/test_io_p3.py`, `tests/test_fs_conversion.py`.

## A-2 blank lines, stream versus LazyFrames (REV-IO-15)

`DumpReader.index()` ended each atom block at the next `ITEM: TIMESTEP` (or the preamble items before it), so blank lines after the last atom row stayed in the block and `_parse_block` rejected it; the streaming pass skips blank lines between frames. `index()` now trims trailing blank lines from every block (`_trim_blank_tail`). A blank row among the atom rows still fails on both paths (same "invalid atom lines" error). The native extension only parses an already cut atom block, so it needs no change; the tests compare both paths with the native backend on and, per reader, off (`reader._native = None`), and the module was also run with `LKPR_NO_NATIVE=1`.

## A-4 data-file header errors (REV-IO-16)

The `N atoms`, `N atom types` and `lo hi xlo xhi` header lines now raise `ValueError("<file>:<line>: invalid ...")` instead of the bare `int()`/`float()` message. The existing type is `ValueError` everywhere in `_parse_data_file`, so callers that catch it are unaffected.

## A-5 parse_dump docstring (not committed)

Line 100 of `lammps_post/parsers.py` ("max_frames ... Stop reading after this many frames") ignores that 0 means unlimited. The `tools/check.py` no-comments hook rejects any staged change that touches a line inside a docstring ("docstring or bare string statement"), and AGENTS.md section 5 says to remove the whole docstring in that case. Removing the public `parse_dump` docstring would delete documentation, which the audit brief forbids, so the edit was not committed. The behaviour (0 and None read every frame) is already pinned by `tests/test_dump_reader.py`. The wording belongs in `docs/code-reference` style Markdown or needs a maintainer decision on the hook; see the question in the report.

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
