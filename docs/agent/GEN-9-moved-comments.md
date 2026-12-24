# GEN-9 moved comments and docstrings

GEN-9 moved the modules of `lammps_post` to `lammpkeeper/post/` and the CLI and shell of `lammps_pre` to `lammpkeeper/prep/`. The no-comments rule (AGENTS.md section 5) applies to every line of a new file, so the comments and docstrings of the moved files were removed in the same commits and are kept here, grouped by file and by the definition that contains them. Text is verbatim except that docstrings are dedented. Line numbers are those of the old file. A comment is described by the code line it stood on or above.

## lammps_post/__init__.py (now lammpkeeper/post/__init__.py)

### module level

- Docstring or bare string at line 1:

```text
╔══════════════════════════════════════════════════════════════╗
║  LAMMPS Post-Processing Interactive CLI                      ║
║  Unified analysis for ReaxFF / ACE / HDNNP simulations       ║
╚══════════════════════════════════════════════════════════════╝

A modular, interactive command-line tool that consolidates all
post-processing tasks for LAMMPS molecular dynamics simulations of
iron oxidation systems. Supports three force field families:

  - ReaxFF  : Reactive force field with charge equilibration (QEq).
              Uses 'real' unit system (kcal/mol, Angstrom, fs).
  - ACE     : Atomic Cluster Expansion potential with magnetic spin
              tracking. Uses 'metal' unit system (eV, Angstrom, ps).
  - 4G-HDNNP: Fourth-generation High-Dimensional Neural Network
              Potential. Uses 'metal' unit system.

Package structure:
    lammps_post/
    ├── __init__.py       — Version, shared constants
    ├── __main__.py       — python -m lammps_post support
    ├── display.py        — Terminal output helpers (ANSI colors, tables)
    ├── parsers.py        — File parsers (dump, log, data)
    ├── analysis.py       — Pure analysis functions
    ├── plotting.py       — Plot generation functions
    ├── references.py     — Reference crystal structures and ideal RDFs
    │                       (built-in phases, CIF import)
    ├── state.py          — SessionState data container
    ├── shell.py          — Interactive cmd.Cmd shell
    └── cli.py            — Entry point, argparse, flag commands

Usage:
    python -m lammps_post                          # Interactive mode
    python -m lammps_post --dump traj.lammpstrj    # Pre-load dump
    python -m lammps_post --log log.lammps --plot thermo  # One-shot
    python -m lammps_post --batch commands.txt     # Batch mode

Dependencies:
    Required : numpy
    Optional : matplotlib (plots), rich (terminal formatting), pandas (CSV/LaTeX export),
               scipy (fast O2 dissociation via cKDTree),
                MDAnalysis (alternative MSD/RDF computation)

This legacy namespace remains the constants/import surface for post-processing.
The values below are unit conversions or Fe-O analysis defaults, not metadata
inferred from a particular run. Callers must still supply that run's native
units, timestep and species mapping.
```

- Comment at line 50, before `from lammpkeeper import VERSION  # noqa: F401`:

```text
Re-export the canonical version so legacy entry points agree with lkpr.
```

- Comment at line 51, on `from lammpkeeper import VERSION`:

```text
noqa: F401
```

- Comment at lines 53 to 57, before `_AMU_KG = 1.66053906660e-27  # CODATA 2018 atomic mass constant`:

```text
═══════════════════════════════════════════════════════════════
── Physical Constants & Unit Conversions ──
Density conversion: amu/A^3 -> g/cm^3
Factor = (1 amu in kg) * (1e3 g/kg) / (1 A^3 in cm^3)
       = 1.660539e-27 * 1e3 / 1e-24 = 1.660539
```

- Comment at line 58, on `_AMU_KG = 1.66053906660e-27`:

```text
CODATA 2018 atomic mass constant
```

- Comment at line 59, on `DENSITY_CONVERSION = (_AMU_KG * 1e3) / 1e-24`:

```text
amu/A^3 -> g/cm^3
```

- Comment at line 61, before `BAR_TO_GPA = 1e-4  # bar -> GPa (metal units)`:

```text
Pressure unit conversions (from LAMMPS native units)
```

- Comment at line 62, on `BAR_TO_GPA = 1e-4`:

```text
bar -> GPa (metal units)
```

- Comment at line 63, on `ATM_TO_GPA = 1.01325e-4`:

```text
atm -> GPa (real units)
```

- Comment at lines 72 to 74, before `WONG_PALETTE = [`:

```text
── Wong 2011 Color-Blind Friendly Palette ──
(Nature Methods 8, 441, 2011) — recommended for publication figures.
8 colors distinguishable by all common forms of color vision deficiency.
```

- Comment at line 76, on `'#000000',`:

```text
black
```

- Comment at line 77, on `'#E69F00',`:

```text
orange
```

- Comment at line 78, on `'#56B4E9',`:

```text
sky blue
```

- Comment at line 79, on `'#009E73',`:

```text
bluish green
```

- Comment at line 80, on `'#F0E442',`:

```text
yellow
```

- Comment at line 81, on `'#0072B2',`:

```text
blue
```

- Comment at line 82, on `'#D55E00',`:

```text
vermillion
```

- Comment at line 83, on `'#CC79A7',`:

```text
reddish purple
```

- Comment at line 86, before `CM_PER_INCH = 2.54`:

```text
── cm ↔ inch conversion for journal figure sizes ──
```

## lammps_post/__main__.py (now lammpkeeper/post/__main__.py)

### module level

- Docstring or bare string at line 2:

```text
Execute the legacy ``python -m lammps_post`` entry point.

Keep argument parsing and exit-status ownership in cli.main so module execution
and the external script shim use the same workflow. Importing this entry-point
module intentionally launches main; it is not a reusable helper module.
```

## lammps_post/analysis.py (now lammpkeeper/post/analysis.py)

## lammps_post/cli.py (now lammpkeeper/post/cli.py)

### module level

- Docstring or bare string at line 1:

```text
═══════════════════════════════════════════════════════════════
Section 7: Entry Point
═══════════════════════════════════════════════════════════════
Handles command-line argument parsing and launches either:
  - Interactive mode (default): enters the cmd.Cmd event loop
  - Batch mode (--batch): reads commands from a script file
  - One-shot mode (--analyze/--plot): run without entering interactive shell
  - Find mode (--find [dir]): search for LAMMPS files and exit

Files can be pre-loaded via --input, --dump, --log, --data flags to skip
the manual 'load' step. Example:
  python -m lammps_post --dump traj.lammpstrj --log log.lammps
  python -m lammps_post --log log.lammps --plot thermo --theme publication
═══════════════════════════════════════════════════════════════
```

### main

- Docstring or bare string at line 26:

```text
Main entry point: parse CLI arguments and start the interactive shell.

Supports five modes of operation:
1. Interactive (default): Launches the cmd.Cmd shell with a prompt.
   User types commands interactively with tab completion and history.
2. Pre-loaded: Use --input/--dump/--log/--data flags to automatically load
   files before entering the interactive prompt.
3. Batch: Use --batch <file> to execute a series of commands from
   a script file (one command per line, '#' for comments).
4. One-shot: Use --analyze and/or --plot with file flags to run
   analysis/plotting without entering the interactive shell.
5. Find: Use --find [dir] to search for LAMMPS files (default: the
   current directory) and exit; it takes precedence over preload,
   one-shot and batch, and an empty result is a failure.

``argv=None`` reads process arguments; success returns None. Preload,
one-shot and batch command failures raise SystemExit(1). The shell counts
failures independently of cmd.Cmd's truthy stop signal, allowing batch
scripts to continue after recoverable errors and still exit unsuccessfully.
```

- Comment at line 51, before `parser.add_argument(`:

```text
── File loading ──
```

- Comment at line 74, before `parser.add_argument(`:

```text
── One-shot commands (no interactive shell) ──
```

- Comment at line 97, before `parser.add_argument(`:

```text
── Style flags ──
```

- Comment at line 113, before `parser.add_argument(`:

```text
── Batch and meta ──
```

- Comment at line 122, before `parser.error('--batch cannot be combined with --analyze or --plot')`:

```text
One-shot mode would silently skip the script; ambiguous ordering, so refuse.
```

- Comment at line 128, before `from lammps_post.shell import LammpsPostShell`:

```text
Lazy import: only load the heavy shell module when needed
```

- Comment at line 131, before `shell = LammpsPostShell()`:

```text
Create the interactive shell instance
```

- Comment at lines 135 to 136, before `shell.noninteractive = one_shot or args.batch is not None or args.find is not None`:

```text
Missing values may use documented defaults in these modes, but must not
block on stdin. The shell also treats non-TTY input as noninteractive.
```

- Comment at lines 139 to 140, before `if args.theme:`:

```text
Apply style flags before any plotting
Routed through onecmd so a bad value is counted and reported, not a traceback.
```

- Comment at line 146, before `shell.onecmd(f'set dpi {args.dpi}')`:

```text
`is not None`: --dpi 0 must reach validation instead of being ignored.
```

- Comment at line 151, before `if args.find is not None:`:

```text
── File search mode ──
```

- Comment at lines 153 to 154, before `shell.require_find_match = True`:

```text
Search takes precedence over preload/analysis/batch. Through onecmd
so failures count; an empty result is a failure for this request.
```

- Comment at line 161, before `max_arg = f' --max {args.max_frames}' if args.max_frames is not None else ''`:

```text
── Pre-load files if specified ──
```

- Comment at lines 163 to 168, before `if args.input:`:

```text
The shell tokenizes command strings again: preserve each filename as one
token, including spaces and quotes, rather than interpolating raw paths.
The input goes first so explicit metadata is in place when the trajectory
loads and no transient heuristic state is shown. The final state is the
same for the opposite order because the shell re-applies the input
metadata after a later dump load.
```

- Comment at line 179, before `raise SystemExit(1)`:

```text
Failed preloads must not start analyses against a partial session.
```

- Comment at line 182, before `if args.analyze is not None:`:

```text
── One-shot mode: analyze and/or plot, then exit ──
```

- Comment at lines 184 to 185, before `shell.onecmd(f'analyze {args.analyze}')`:

```text
A plot may still run after an analysis error; cumulative status below
ensures that a later success cannot conceal the earlier failure.
```

- Comment at line 193, on `return`:

```text
Exit without entering interactive shell
```

- Comment at line 195, before `if args.batch:`:

```text
── Batch mode ──
```

- Comment at lines 204 to 205, before `break`:

```text
Only an explicit stop command ends the batch;
recoverable failures return False and are counted.
```

- Comment at line 208, before `print(C.err(f'  {exc}'))`:

```text
Opening/reading the script is owned here, not by shell.onecmd.
```

- Comment at line 215, before `try:`:

```text
── Interactive mode ──
```

- Comment at line 219, before `print(f"\n\n  {C.dim('Interrupted. Goodbye!')}\n")`:

```text
Interactive interruption is a normal departure, not a batch failure.
```

## lammps_post/display.py (now lammpkeeper/post/display.py)

### module level

- Docstring or bare string at line 1:

```text
Terminal display helpers.

Stage 2: the implementation moved to `lammpkeeper.common.display` (it was
byte-identical in lammps_pre and lammps_post). This module is kept as a
backward-compatible re-export so existing imports
(`from lammps_post.display import C, progress_msg, print_table, print_kv, HAS_RICH`)
and the `python -m lammps_post` / `lammps-post.py` entry points keep working
unchanged. The single source of truth now lives in
lammpkeeper/common/display.py.

These are the original shared objects, not wrappers: optional rich detection,
color policy and fallback table formatting remain owned by the common module.
```

- Comment at line 16, on `from lammpkeeper.common.display import (`:

```text
noqa: F401
```

- Comment at line 24, before `__all__ = ['C', 'HAS_RICH', 'print_table', 'print_kv', 'progress_msg']`:

```text
Preserve the legacy wildcard-import surface without duplicating formatting.
```

## lammps_post/parsers.py (now lammpkeeper/post/parsers.py)

### module level

- Docstring or bare string at line 1:

```text
═══════════════════════════════════════════════════════════════
Section 2: File Parsers
═══════════════════════════════════════════════════════════════
Core parsers for the main LAMMPS output file types:
  1. parse_dump()      — Trajectory files (.dump, .lammpstrj)
  2. parse_log()       — Log files (thermodynamic data)
  3. parse_data_file() — Data files (final structure snapshots)
Also: parse_input() (input scripts), read_data_file()/parse_data_species()
(typed data reads), parse_run_manifest() (JSON manifests),
classify_pair_style() and the boundary helpers (parse_boundary_flags,
parse_input_boundary, pbc_from_boundary).

Dump columns are header-driven; only 'element' is split out as text.
Data-file atom layouts use a supported atom-style table, and logs use
Step-headed numeric thermo tables. These are bounded format readers,
not interpreters for every LAMMPS output mode or input command.

Also includes detect_forcefield() for auto-detecting the force field
type (ReaxFF / ACE / HDNNP) from dump column layouts and atom data.
═══════════════════════════════════════════════════════════════
```

- Comment at lines 46 to 51, before `_native = None`:

```text
Legacy dump/data APIs are orthogonal only. The typed opt-in accepts restricted
triclinic cells, but does not convert scaled/unwrapped dump coordinate families.
Units and species provenance come from input/log metadata when available;
detect_forcefield retains a visibly warned, domain-specific legacy guess.
Optional Rust atom-block parser (native/build.sh); any non-empty LKPR_NO_NATIVE
value (e.g. LKPR_NO_NATIVE=1) disables it.
```

- Comment at line 82, before `STRING_COLUMNS = ('element',)`:

```text
Non-numeric dump columns, kept out of the numeric 'atoms' array.
```

- Comment at line 106, before `ANALYSIS_COLUMNS = ('id', 'type', 'element', 'x', 'y', 'z', 'q')`:

```text
Every column the analysis and plotting code reads, for DumpReader(columns=...).
```

- Comment at line 109, before `_INDEX_RELEASE_BYTES = 32 * 1024**2`:

```text
DumpReader.index() returns scanned mmap pages to the OS every this many bytes.
```

- Comment at lines 113 to 120, before `_SEPARATORS = ' \t\n\r\x0c'`:

```text
Whitespace the atom-row pre-check lets through (REV-IO-10): space and tab
separate columns; LF, CR and FF are the line breaks `str.splitlines` and the
row-count check handle. The native parser splits rows on exactly these five
ASCII characters, while `str.split()` and `np.loadtxt` split on Unicode
whitespace, which also covers VT, FS-US, NBSP and the Unicode spaces. A row
using one of those passed the shared width check and parsed differently per
backend, so it is rejected before either backend runs. LAMMPS itself writes
single spaces only.
```

- Comment at lines 122 to 124, before `_ODD_ASCII_SPACE = ''.join(`:

```text
`str.isspace` characters below U+0080 outside _SEPARATORS (VT, FS, GS, RS,
US): the all-ASCII fast path tests for these by substring; the regex matches
any `str.isspace` character outside _SEPARATORS on suspect blocks.
```

- Comment at line 150, before `_BOUNDARY_TOKEN = re.compile(r'^[pfsm]{2}$')`:

```text
One boundary token per axis in 'ITEM: BOX BOUNDS': a lo-face and a hi-face letter.
```

- Comment at line 152, before `_INPUT_BOUNDARY_WORD = re.compile(r'^[pfsm]{1,2}$')`:

```text
One word of an input-script 'boundary' command: one letter (both faces) or two.
```

- Comment at lines 257 to 261, before `_UNITS_ITEM = 'ITEM: UNITS'`:

```text
Optional header items LAMMPS writes before 'ITEM: TIMESTEP' when
`dump_modify units yes` / `time yes` are set (DumpCustom::header_item):
'ITEM: UNITS' + the unit style once per opened file (Dump::openfile resets
unit_count, so appended or concatenated output repeats it) and
'ITEM: TIME' + the elapsed time ({:.16} format) before every frame.
```

- Comment at line 1176, before `DEFAULT_CACHE_BYTES = 128 * 1024**2`:

```text
Default memory budget for LazyFrames' parsed-frame cache.
```

- Comment at line 1179, before `_INHERIT_READER_LIMIT = object()`:

```text
Distinguish omitted view limits from explicit overrides (including None/0).
```

- Comment at line 1401, before `class _Failure:`:

```text
Queue envelope preserves a producer exception for re-raising by each consumer.
```

- Comment at line 1411, before `class _Subscriber:`:

```text
One bounded delivery queue per active iterator provides producer backpressure.
```

- Comment at lines 2283 to 2289, before `_PAIR_STYLE_FAMILIES = {`:

```text
Exact first-token aliases of LAMMPS pair styles, grouped by family (ADR-0005).
Verified against docs.lammps.org (2026-11-01): pace, pace/extrapolation, their
/kk variants, the APIP-package variants pace/apip, pace/fast/apip and
pace/precise/apip; reaxff with /kk and /omp; hdnnp. The historical names
reax/c (/kk, /omp) are assumed aliases that the current manual no longer
lists. 'ace' and 'n2p2' are deliberately absent: neither is a LAMMPS pair
style name (n2p2 is the library behind hdnnp).
```

### _validate_frame_limits

- Docstring or bare string at line 87:

```text
Require integer frame limits rather than silently rounding/slicing floats.
```

### _foreign_separator

- Docstring or bare string at line 132:

```text
Return (row_number, char) of the first whitespace outside _SEPARATORS, else None.

Rows are numbered on `str.splitlines` boundaries, as the width check counts
them, so CR and CRLF line ends number like LF. `str.isascii` and substring
tests keep the common all-ASCII block on fast C paths; the regex runs only
on suspects.
```

- Comment at lines 144 to 145, before `row = len((text[: match.start()] + '.').splitlines())`:

```text
The sentinel makes the count the line holding the match whether or not
the prefix ends in a line break ('a\n' + '.' is two lines, 'a' + '.' one).
```

### _check_face_pair

- Docstring or bare string at line 157:

```text
Raise ValueError unless a face pair keeps 'p' on both faces or neither.
```

### parse_boundary_flags

- Docstring or bare string at line 165:

```text
Per-axis boundary flags from an 'ITEM: BOX BOUNDS ...' header line.

LAMMPS writes one two-letter token per axis (lo face, hi face; letters
p, f, s, m) after the keyword, preceded by 'xy xz yz' for triclinic boxes,
e.g. 'ITEM: BOX BOUNDS pp pp ff'.

Returns:
    tuple[str, str, str] — e.g. ('pp', 'pp', 'ff'), or None when the line
    carries no flags (dumps written by very old LAMMPS versions).

Raises:
    ValueError: flags are present but are not exactly three valid tokens
    (wrong count/length, unknown letters, or 'p' mixed with another face).
    Invalid flags must never become authoritative periodicity.
```

### parse_input_boundary

- Docstring or bare string at line 200:

```text
Validate the three style words of an input-script 'boundary' command.

Each word is one letter (both faces) or two (lo, hi) from p, f, s, m, and
'p' must be on both faces or neither ('p p f' and 'pp ff fs' are valid;
'pf', 'potato' and a wrong word count are rejected visibly).

Returns:
    list[str] — the words unchanged, so valid scripts keep their old form.
```

### pbc_from_boundary

- Docstring or bare string at line 228:

```text
(x, y, z) periodicity from dump boundary flags (parse_boundary_flags).

An axis is periodic only when both of its faces are 'p'. Returns None
when boundary is None, so callers can fall back to another source.
```

### _find_frame_marker

- Docstring or bare string at line 240:

```text
Return the offset of the next line that is exactly the frame marker, or -1.

Streaming accepts only a stripped line equal to the marker. A substring hit
inside an atom row (or a longer line) is skipped here so that the index
and streaming paths agree on frame boundaries.
```

### _line_before

- Docstring or bare string at line 268:

```text
Return (start, bytes) of the line that ends at offset `end`, or None at `floor`.

`end` must be a line start (offset 0 or just after b'\n'); the returned
slice includes its terminator. The line is cut at `floor` when no earlier
newline lies in [floor, end), so callers pass a line start as the floor.
```

### DumpReader

- Docstring or bare string at line 301:

```text
Lazy LAMMPS dump reader: iterating yields one frame dict at a time, so a
trajectory can be analyzed in memory proportional to one frame.

Frame dicts have the same keys as parse_dump's (timestep, natoms, box,
atoms, elements). The column layout is read from the first frame on
construction and exposed as `raw_columns` (file order, all columns),
`columns` (kept numeric columns) and `col_idx` (name -> atoms column).
The first frame's boundary flags are exposed as `boundary` (see
parse_boundary_flags; None if the header has none). `units` is the unit
style of an optional 'ITEM: UNITS' item (`dump_modify units yes`), else
None; a frame written with `dump_modify time yes` ('ITEM: TIME') carries
its elapsed time under the frame key 'time'. Header metadata is read
by the shared Python scanner, independently of the native/NumPy atom-block
backend. LazyFrames exposes the same metadata through its `reader`.
The read-only `type_ids` property snapshots raw numeric types observed while
consuming frames, including unlabelled types. `type_labels` additionally
snapshots explicit type/element pairs. Both ignore column projection and
legacy synthesized types; indexing headers alone does not populate either.

Args:
    filepath:   str — Path to the dump or lammpstrj file.
    columns:    iterable[str] or None — Keep only these columns (names not
                in the file are ignored). None keeps every column. Skipped
                property columns are never converted, which speeds parsing;
                raw numeric types are always validated for explicit metadata.
    dtype:      numpy dtype for the 'atoms' array. float32 halves memory;
                retained id/type values are checked individually for exact
                representation (all positive integers through 2**24 fit).
    stride:     int — Yield every Nth frame, starting with the first.
    max_frames: int or None — Stop after yielding this many frames
                (None or 0 = no limit).
    box_model:  bool — Add authoritative cell (Box) and tilt metadata to
                every frame; accept restricted-triclinic cells only with
                complete literal Cartesian x, y, z in the raw layout.

Raises ValueError on a malformed or truncated atom block, when a later
frame changes the column layout, or on an inconsistent UNITS/TIME
preamble (units that change or first appear after frame 0, a duplicate
item, a non-finite or non-numeric time, an item dangling at end of file).
Emits one RuntimeWarning per read when a timestep does not increase
(restart overlap or out-of-order frames); frames keep file order.
```

- Comment at lines 345 to 347, before `def __init__(`:

```text
Snapshot source identity and fix the retained column layout for this reader.
Selection follows file order, not the caller's requested order; unknown
requested names are ignored. Only float32/float64 use the native backend.
```

- Comment at lines 444 to 445, before `def _read_layout(self):`:

```text
Preflight the first frame without materializing atom rows; empty files have
no layout. Later headers must match this layout and the boundary metadata.
```

- Comment at line 629, before `def _check_source(self):`:

```text
Refuse stale offsets/cache entries instead of mixing trajectory revisions.
```

- Comment at lines 914 to 916, before `def __iter__(self):`:

```text
Reopen for each pass, apply stride to source-frame positions, and stop after
the requested number of yielded frames. None/0 means unlimited, not empty.
Skipped atom rows are advanced without numeric conversion or payload checks.
```

### DumpReader.__init__

- Docstring or bare string at line 358:

```text
Bind an unchanged source to fixed columns, dtype and validated limits.
```

- Comment at line 385, before `self._numeric_pos = [k for k, c in enumerate(kept) if c not in STRING_COLUMNS]`:

```text
Positions within `kept`, used to split the structured record array.
```

### DumpReader.type_ids

- Docstring or bare string at line 395:

```text
Return immutable raw numeric type IDs observed in successfully consumed frames.
```

### DumpReader.type_labels

- Docstring or bare string at line 401:

```text
Return a defensive snapshot of explicit type labels in consumed frames.
```

### DumpReader._observe_type_labels

- Docstring or bare string at line 406:

```text
Atomically validate raw numeric IDs and optional explicit labels after parsing.
```

### DumpReader._read_layout

- Docstring or bare string at line 447:

```text
Preflight the first header and boundary flags; return [] for an empty file.
```

- Comment at lines 448 to 449, before `self.boundary = None`:

```text
The first frame's 'ITEM: BOX BOUNDS' line also gives the boundary
flags; LAMMPS does not change them during a run.
```

- Comment at lines 452 to 453, before `with open(self.filepath, 'r', encoding='utf-8') as f:`:

```text
UTF-8 whatever the locale: read_frame decodes the same bytes as UTF-8,
and a C locale must not turn one path's row report into UnicodeDecodeError.
```

### DumpReader._read_preamble

- Docstring or bare string at line 468:

```text
Consume optional UNITS/TIME items; return (time, next stripped line).

`line` is the first non-blank line of a frame header (text or bytes).
Reading stops at the first line that is not one of the optional items
(blank lines between items are skipped as between frames); the caller
then requires that line to be 'ITEM: TIMESTEP'. `frame` is the 0-based
ordinal for messages. The unit style is checked against the file's
first declaration; the time is returned as a float, or None.
```

### DumpReader._read_preamble.text

- Docstring or bare string at line 479:

```text
Strip one line read from a text or binary stream.
```

### DumpReader._preamble_before

- Docstring or bare string at line 503:

```text
Parse the optional UNITS/TIME items that end at marker offset `pos`.

Walks back over key/value line pairs, skipping blank lines between
them as the streaming path does, never before `floor` (the current atom
block's start, or 0). Returns (offset where the items start, time or
None); `pos` itself when there are none. A repeated item raises as a
duplicate, and the unit style is checked as in the streaming path. A
blank line between an item and its value raises the same "invalid
value" error the streaming path gives.
```

- Comment at line 518, on `while True:`:

```text
blank lines between items
```

- Comment at lines 528 to 532, before `above = key`:

```text
A blank line between an item and its value: the streaming
path reads that blank line as the value and rejects it, so
raise the same error here rather than leaving the lines in
the previous frame's atom block (where they would fail only
when that frame is read).
```

### DumpReader._check_step_order

- Docstring or bare string at line 558:

```text
Warn once per pass when a frame's timestep does not increase; return the new state.

`previous` is None before the first frame, the last timestep while the
order holds, and False after the warning (so it is issued once). Time
axes are built from step numbers, so a repeated or decreasing step
(concatenated or restarted dumps) would make them repeat or run
backwards; frames are kept in file order and not dropped.
```

### DumpReader._accept_units

- Docstring or bare string at line 582:

```text
Record the first 'ITEM: UNITS' style; every later item must repeat it.
```

### DumpReader._parse_time

- Docstring or bare string at line 601:

```text
Return the finite float of an 'ITEM: TIME' value line.
```

### DumpReader._check_source

- Docstring or bare string at line 631:

```text
Raise if source metadata no longer matches this reader's snapshot.
```

### DumpReader._index_contract

- Docstring or bare string at line 638:

```text
Snapshot header interpretation, excluding atom projection and view limits.
```

### DumpReader._check_index

- Docstring or bare string at line 643:

```text
Reject unbound, foreign/stale or incompatible indexes before atom parsing.
```

### DumpReader._read_header

- Docstring or bare string at line 662:

```text
Shared structural/geometry preflight for streaming and indexed paths.
```

- Comment at line 664, before `def line():`:

```text
Adapt both text streams and binary mmap streams to stripped header text.
```

- Comment at lines 681 to 682, before `tokens = bounds_header.split()[3:]`:

```text
Recognize only LAMMPS restricted tilt in its exact xy/xz/yz order.
General vectors and partial markers must not become orthogonal bounds.
```

### DumpReader._read_header.line

- Docstring or bare string at line 666:

```text
Read one stripped header line from either text or binary streams.
```

### DumpReader.index

- Docstring or bare string at line 780:

```text
Scan the file once for frame headers without parsing atom data.

The search for each next 'ITEM: TIMESTEP' runs inside mmap.find (C
speed), so indexing costs about one sequential read of the file.
Returns a DumpIndex with per-frame timestep, natoms, box, elapsed time
('ITEM: TIME', NaN when absent) and the byte span of the atom block,
which read_frame() uses for random access.
The index is bound to this unchanged source and header interpretation;
compatible readers may share it despite different projections/dtypes.
UNITS/TIME preamble errors raise ValueError exactly as iteration does,
and a non-increasing timestep emits the same single RuntimeWarning.
```

- Comment at lines 793 to 795, before `self._check_source()`:

```text
Index every source frame; stride/max_frames belong to the later view.
This validates headers, not atom payloads: malformed rows fail on load.
Only offsets/metadata survive the mmap context; no borrowed mmap views do.
```

- Comment at lines 817 to 818, before `if can_release and pos - released >= _INDEX_RELEASE_BYTES:`:

```text
Scanned pages count toward RSS until dropped; release them in
page-aligned steps so indexing a multi-GB dump stays small.
```

- Comment at line 824, on `mm.readline()`:

```text
ITEM: TIMESTEP
```

- Comment at lines 829 to 830, before `if pos == -1:`:

```text
The next frame's optional UNITS/TIME items precede its marker,
so this frame's atom block ends where they begin.
```

- Comment at line 832, before `tail, _ = self._preamble_before(mm, start, size, k + 1)`:

```text
Items after the last frame would fail the stream path.
```

### DumpReader.read_frame

- Docstring or bare string at line 852:

```text
Load frame k from an index of the same source and header contract.

Indexes from compatible readers of the unchanged source are accepted;
dtype, column projection, native backend and view limits may differ.
Unbound, foreign, stale or incompatible indexes fail before atom parsing.
```

- Comment at lines 858 to 859, before `self._check_source()`:

```text
Require the same source/interpretation. Copy compatibility bounds so
mutating a returned frame cannot change the index's geometry.
```

### DumpReader.frame_nbytes

- Docstring or bare string at line 894:

```text
Estimated memory of one parsed frame (atoms + 2-letter elements).
```

- Comment at lines 895 to 896, before `per_atom = len(self.columns) * self.dtype.itemsize + (`:

```text
Excludes dict/box overhead and underestimates longer element strings;
cache insertion below also measures the actual parsed array sizes.
```

### DumpReader._check_stream_source

- Docstring or bare string at line 903:

```text
Raise if the source changed (or vanished) while a streaming pass is active.
```

### DumpReader.__iter__

- Docstring or bare string at line 918:

```text
Reopen and source-check at entry, then stream selected frames in file order.
```

- Comment at lines 919 to 923, before `self._check_source()`:

```text
One os.stat per frame boundary guards the pass (append, truncate,
replace, touch). The check runs after the block is read and before it
is parsed, because parsing publishes type IDs/labels. It is not a lock:
a same-size, same-mtime/ctime rewrite is not detected. Frames already
yielded are unaffected. Not a tailer: an appended frame is an error.
```

- Comment at line 927, on `previous = None`:

```text
timestep order check (every frame, stride or not)
```

- Comment at line 928, on `with open(self.filepath, 'r', encoding='utf-8') as f:`:

```text
UTF-8 as _read_layout
```

- Comment at lines 933 to 934, before `self._check_stream_source()`:

```text
A truncation at a frame boundary would otherwise end the
pass silently and look like a complete trajectory.
```

- Comment at line 959, before `if 'source changed' in str(exc):`:

```text
A mutated file often fails parsing first; report the cause.
```

### DumpReader._parse_block

- Docstring or bare string at line 986:

```text
Validate an exactly natoms-line byte payload, then parse retained fields.
```

- Comment at lines 987 to 988, before `n_numeric = len(self._numeric_pos)`:

```text
Validate the complete supplied block before either backend: blank,
missing or surplus rows are errors, not silently skipped observations.
```

- Comment at lines 1012 to 1014, before `for number, width in enumerate(widths, 1):`:

```text
Raw width is checked before any projection (REV-IO-3): the backends read
only the selected fields and would accept a short or long row silently.
One shared check keeps the native and NumPy decisions identical.
```

- Comment at line 1022, before `for name in ('id', 'type'):`:

```text
Integer identity must survive the homogeneous numeric array exactly.
```

- Comment at lines 1043 to 1046, before `if self._native is not None:`:

```text
Selected identity columns must round-trip exactly through the requested
homogeneous dtype; float32 therefore cannot represent every large ID.
Unselected property columns need not be numeric and are not converted;
raw types remain exact integer metadata regardless of numeric projection.
```

- Comment at lines 1059 to 1060, before `atoms = np.frombuffer(values, dtype=self.dtype).reshape(`:

```text
NumPy retains the returned bytearray as backing storage; it does
not borrow the temporary input block or copy numeric values here.
```

- Comment at lines 1069 to 1070, before `try:`:

```text
Reference path after native ValueError or a mismatched native row count.
Other backend exceptions are not swallowed as successful fallback.
```

- Comment at line 1076, before `atoms = np.loadtxt(`:

```text
comments=None: '#' is ordinary text in dump atom rows (REV-IO-4).
```

- Comment at lines 1105 to 1106, before `width = max(1, int(np.char.str_len(elements).max()))`:

```text
Fixed-width str array: ~8 bytes/atom for 2-letter symbols,
and elements still compare/hash like Python str.
```

### DumpIndex

- Docstring or bare string at line 1127:

```text
Per-frame metadata bound to the source/header contract of DumpReader.index().

Arrays have length n_frames; `times` holds the 'ITEM: TIME' value of each
frame and NaN for frames without one. A manually built index is unbound by default
and cannot be read through DumpReader.read_frame; use reader.index() for
validated source provenance. Reader compatibility excludes atom projections,
dtypes, parsing backends and frame-selection limits.
```

- Comment at line 1136, before `def __init__(self, *, source_signature=None, header_contract=None):`:

```text
Accumulate scan results before converting them to compact typed arrays.
```

- Comment at line 1143, before `def add(`:

```text
Append one frame's metadata and half-open atom-payload byte interval.
```

- Comment at lines 1150 to 1151, before `def finalize(self):`:

```text
Seal the builder once, releasing row tuples; consumers treat the public
arrays as read-only even though NumPy write protection is not enforced.
```

- Comment at line 1170, before `def __len__(self):`:

```text
Frame count is available after finalization, including for an empty file.
```

### DumpIndex.__init__

- Docstring or bare string at line 1138:

```text
Create a metadata builder, optionally bound by the scanning reader.
```

### DumpIndex.add

- Docstring or bare string at line 1147:

```text
Append source metadata and the half-open byte span of one atom block.
```

### DumpIndex.finalize

- Docstring or bare string at line 1153:

```text
Convert accumulated rows to typed arrays once and return this index.
```

- Comment at line 1160, before `self.cells = (`:

```text
Retain the authoritative cell, never reconstruct it from bare bounds.
```

### DumpIndex.__len__

- Docstring or bare string at line 1172:

```text
Return the frame count of a finalized index.
```

### _FrameStore

- Docstring or bare string at line 1184:

```text
Parsed-frame cache shared by a LazyFrames and all of its slices.

LazyFrames disables caching (`keep`) when its estimated frame storage
exceeds the budget. The estimate assumes two-character labels; longer
labels can exceed it, in which case insertion's actual-size check can
leave only part of the view cached. Object/geometry overhead is excluded.
```

- Comment at line 1193, before `def __init__(self, reader, index, cache_bytes, transform):`:

```text
Own the reader/index/cache once; slices reuse this same store and transform.
```

- Comment at lines 1205 to 1207, before `def get(self, k):`:

```text
Check source freshness even on cache hits, then load/transform on misses.
Returned frame dicts/arrays are shared references, not defensive copies.
The lock protects insertion/accounting; concurrent misses may both parse.
```

- Comment at lines 1230 to 1231, before `def clear(self):`:

```text
Invalidate transformed frames across all views; budget/policy are unchanged.
Transform changes and clearing are intended outside an active shared pass.
```

### _FrameStore.__init__

- Docstring or bare string at line 1195:

```text
Create the cache, budget and optional load transform shared by all views.
```

### _FrameStore.get

- Docstring or bare string at line 1209:

```text
Return a source-checked frame, transforming misses and caching if allowed.
```

### _FrameStore.clear

- Docstring or bare string at line 1233:

```text
Release cached frames for every view without changing the cache policy.
```

### LazyFrames

- Docstring or bare string at line 1239:

```text
Read-only list of dump frames that parses each frame from disk on access.

Drop-in for parse_dump's frame list: supports len(), integer (incl.
negative) indexing, slicing (returns another LazyFrames), iteration and
truthiness. A view estimated to exceed `cache_bytes` streams without a
cache; otherwise loaded frames are retained while their actual array
sizes fit. Concurrent misses may parse the same frame independently.

Frame dicts are shared with the cache and must be treated as read-only;
use set_transform() to derive per-frame data (e.g. a synthesized type
column) so it survives cache eviction.

Args:
    reader:      DumpReader — decides columns, dtype and default frame limits.
    index:       DumpIndex or None — from reader.index() (scanned if None).
    cache_bytes: int — Parsed-frame cache budget (0 = always stream).
    stride:      int — Keep every Nth frame, starting with the first;
                 omitted inherits reader.stride.
    max_frames:  int or None — Keep at most this many frames; omitted
                 inherits reader.max_frames. Explicit None/0 means all.
```

- Comment at lines 1262 to 1263, before `def __init__(`:

```text
Root views choose source positions and all-or-nothing cache policy. Slices
inherit the store rather than allocating a second budget or reindexing.
```

- Comment at line 1294, before `def __len__(self):`:

```text
Length reflects the selected view, not the complete source index.
```

- Comment at lines 1299 to 1300, before `def __getitem__(self, i):`:

```text
Range indexing supplies negative-index/bounds behavior; slicing stays lazy
and shares cached frame objects with its parent view.
```

- Comment at lines 1307 to 1308, before `def __iter__(self):`:

```text
Only this view's active context redirects iteration to shared delivery;
random access and independently constructed slices continue loading normally.
```

- Comment at line 1316, before `def _iter_range(self, begin, end):`:

```text
Yield a half-open interval in view coordinates through the shared store.
```

- Comment at line 1357, before `def reader(self):`:

```text
Expose the source reader/layout without triggering atom parsing.
```

- Comment at line 1363, before `def timesteps(self):`:

```text
Return selected source step labels, not elapsed time or inferred MD duration.
```

- Comment at line 1385, before `def cache_bytes(self):`:

```text
Report the shared store's configured array-memory budget in bytes.
```

- Comment at lines 1391 to 1392, before `def fits_in_cache(self):`:

```text
Estimate whether this view fits; root construction fixes the store policy.
A smaller slice does not retroactively enable its parent's disabled cache.
```

### LazyFrames.__init__

- Docstring or bare string at line 1275:

```text
Build a limited root view or reuse an existing store for a lazy slice.
```

### LazyFrames.__len__

- Docstring or bare string at line 1296:

```text
Return the number of source positions selected by this view.
```

### LazyFrames.__getitem__

- Docstring or bare string at line 1302:

```text
Load an indexed frame or return a lazy slice sharing the same cache.
```

### LazyFrames.__iter__

- Docstring or bare string at line 1310:

```text
Iterate in view order, subscribing to its shared producer when active.
```

### LazyFrames._iter_range

- Docstring or bare string at line 1318:

```text
Load a half-open interval in view coordinates without shared delivery.
```

### LazyFrames.shared_pass

- Docstring or bare string at line 1325:

```text
While active, every iteration over this view (from any thread) is fed
by one producer that loads each shared position and hands the same
frame object to all subscribers registered for that position.

An iterator opened after the producer has moved on reads the frames it
missed on its own, then joins; each completed iterator still sees every
frame in order. Replays can therefore add reads beyond the producer's
count. At most `depth` deliveries queue per iterator, in addition to
the cache and frames currently held by producers/consumers.
Random access and slices are unaffected.
```

- Comment at lines 1337 to 1339, before `if depth < 1:`:

```text
Context exit disables new subscriptions and requests producer shutdown.
Consumers should finish/close their iterators while the context is live;
this context does not turn cancellation into a synthetic successful EOF.
```

### LazyFrames.set_transform

- Docstring or bare string at line 1351:

```text
Apply transform(frame) -> frame to every frame on load; clears the cache.
```

- Comment at line 1352, before `self._store.transform = transform`:

```text
Transform replacement affects slices too because they share the store.
```

### LazyFrames.reader

- Docstring or bare string at line 1359:

```text
Expose the shared source reader without loading atom payloads.
```

### LazyFrames.timesteps

- Docstring or bare string at line 1365:

```text
Return selected source step labels, not inferred elapsed MD time.
```

### LazyFrames.boxes

- Docstring or bare string at line 1370:

```text
(n_frames, 3, 2) box bounds, from the index (no atom parsing).
```

### LazyFrames.times

- Docstring or bare string at line 1375:

```text
Elapsed MD time per selected frame from 'ITEM: TIME' (NaN where absent).
```

### LazyFrames.estimated_bytes

- Docstring or bare string at line 1380:

```text
Estimate array bytes for this view, assuming two-character element labels.
```

### LazyFrames.cache_bytes

- Docstring or bare string at line 1387:

```text
Return the array-memory budget shared by this view and its slices.
```

### LazyFrames.fits_in_cache

- Docstring or bare string at line 1394:

```text
Report whether this view's estimated array storage fits the shared budget.
```

### _Failure

- Docstring or bare string at line 1403:

```text
Carry a producer exception through subscriber queues for re-raising.
```

- Comment at line 1405, before `def __init__(self, exc):`:

```text
Keep the original exception rather than replacing it with a success marker.
```

### _Failure.__init__

- Docstring or bare string at line 1407:

```text
Retain the original exception rather than a successful end marker.
```

### _Subscriber

- Docstring or bare string at line 1413:

```text
Bound one iterator's queued frames and expose cooperative cancellation.
```

- Comment at line 1415, before `def __init__(self, depth):`:

```text
Closed is a cancellation signal checked during timed producer queue writes.
```

- Comment at lines 1421 to 1422, before `def put(self, item, stop):`:

```text
Retry full queues until delivery, explicit iterator closure or global stop.
A still-open slow consumer intentionally throttles the shared producer.
```

- Comment at lines 1434 to 1435, before `def close(self):`:

```text
Cancel this subscription and release queued frame references; other
subscribers remain active and their queues are not drained here.
```

### _Subscriber.__init__

- Docstring or bare string at line 1417:

```text
Create an open subscription with at most depth queued deliveries.
```

### _Subscriber.put

- Docstring or bare string at line 1424:

```text
Deliver with backpressure until accepted, closed or globally cancelled.
```

- Comment at lines 1425 to 1426, before `while not self.closed and not stop.is_set():`:

```text
Poll so explicit subscription closure or global shutdown can interrupt
backpressure; a paused but still-open consumer can still throttle us.
```

### _Subscriber.close

- Docstring or bare string at line 1437:

```text
Cancel this subscription and release its queued frame references.
```

### _SharedPass

- Docstring or bare string at line 1447:

```text
Producer/subscriber state behind LazyFrames.shared_pass().
```

- Comment at lines 1449 to 1450, before `def __init__(self, view, depth):`:

```text
Own producer progress, subscription membership and a cooperative stop event.
The membership/progress lock is not held while parsing or blocking on queues.
```

- Comment at line 1462, before `def subscribe(self):`:

```text
Defer actual registration until the iterator is advanced, not merely made.
```

- Comment at lines 1469 to 1470, before `def _subscribe_started(self):`:

```text
Atomically join at the next producer position; late arrivals replay earlier
frames independently, or the whole view if production has already finished.
```

- Comment at lines 1488 to 1489, before `def _consume(self, sub, start):`:

```text
Replay the missed prefix, consume shared frames in order, and always cancel
on exhaustion/error/explicit generator close. Failure envelopes re-raise.
```

- Comment at lines 1505 to 1507, before `def _produce(self):`:

```text
Parse once per shared position and fan out the same read-only-by-contract
frame object. Completion and failures are distinct queue messages; if all
subscribers close, a future subscriber may restart at the saved position.
```

- Comment at lines 1541 to 1542, before `def shutdown(self):`:

```text
Request cancellation and wait at most five seconds; this is cooperative,
not forced thread termination, and cannot interrupt an in-progress file read.
```

### _SharedPass.__init__

- Docstring or bare string at line 1452:

```text
Initialize cooperative producer state for one view and bounded consumers.
```

- Comment at line 1457, on `self._next = 0`:

```text
position the producer parses next
```

### _SharedPass.subscribe

- Docstring or bare string at line 1464:

```text
Yield every frame, deferring subscription registration until first advance.
```

- Comment at lines 1465 to 1466, before `yield from self._subscribe_started()`:

```text
Register only on first next(). Closing an unstarted generator otherwise
never enters _consume's finally and leaves a permanently full queue.
```

### _SharedPass._subscribe_started

- Docstring or bare string at line 1472:

```text
Register at current producer progress or return an independent replay.
```

### _SharedPass._consume

- Docstring or bare string at line 1491:

```text
Replay missed frames, consume deliveries and always close the subscription.
```

- Comment at line 1493, before `yield from self._view._iter_range(0, start)`:

```text
Frames parsed before this iterator joined are read independently.
```

### _SharedPass._produce

- Docstring or bare string at line 1509:

```text
Fan out parsed frames, completion or failures to currently open consumers.
```

- Comment at line 1519, on `self._producer = None`:

```text
a later subscriber restarts from _next
```

- Comment at lines 1527 to 1528, before `self._next = i + 1`:

```text
Advancing _next and snapshotting under one lock: a subscriber
either joined in time to receive frame i here, or starts at i+1.
```

### _SharedPass.shutdown

- Docstring or bare string at line 1544:

```text
Request cooperative stop and wait up to five seconds for the producer.
```

### parse_log

- Comment at lines 1552 to 1554, before `NORM = {`:

```text
Column name normalization map: LAMMPS uses different names depending
on thermo_style settings and unit system. This maps all variants to
consistent short keys used throughout the analysis functions.
```

- Comment at line 1559, on `'c_temp_mobile': 'temp',`:

```text
Custom compute for mobile atoms (NVT)
```

- Comment at line 1570, on `'pzz': 'pzz',`:

```text
Stress tensor components
```

- Comment at lines 1578 to 1579, before `def _as_block(headers, rows, stages):`:

```text
Freeze a completed table and append its captured MD/minimization identity
in the same order as raw_blocks, independently of printable stage labels.
```

- Comment at line 1586, on `blocks = []`:

```text
Accumulated thermo blocks: [(headers, ndarray, stages), ...]
```

- Comment at line 1587, on `current_headers = None`:

```text
Column names for the current thermo block
```

- Comment at line 1588, on `current_data = []`:

```text
Rows of numeric data for the current block
```

- Comment at line 1589, on `current_stages = []`:

```text
Stage label for each row in the current block
```

- Comment at line 1590, on `reading = False`:

```text
True when inside a thermo data block
```

- Comment at line 1591, on `stage = "init"`:

```text
Current simulation stage label
```

- Comment at line 1592, on `stage_times = {}`:

```text
Accumulated wall time per stage (seconds)
```

- Comment at lines 1599 to 1601, before `with open(filepath, 'r') as fh:`:

```text
Only explicit echoed units/timestep commands establish time provenance.
A later unresolved timestep invalidates dt_fs until a numeric echo resolves
it; mixed units or changing numeric dt cannot share this single timeline.
```

- Comment at line 1621, before `unresolved_timestep = True`:

```text
LAMMPS may echo the substituted numeric command next.
```

- Comment at lines 1636 to 1637, before `if line.startswith('WARNING'):`:

```text
Warnings may be interleaved with a running thermo table. They are
diagnostics, not a table terminator or a simulation-stage marker.
```

- Comment at lines 1641 to 1645, before `if reading and current_headers and line:`:

```text
A numeric first token identifies a candidate thermo record only
within an active Step-headed table. Validate before keyword-based
stage/terminator detection so a corrupt cell such as 'minimize'
cannot disguise a data row as a command. Invalid numeric-leading
records cannot escape checks by later MD-block selection.
```

- Comment at line 1651, on `pass`:

```text
Text diagnostics retain the legacy handling below.
```

- Comment at lines 1666 to 1669, before `step = values[0]  # a thermo header always starts with Step`:

```text
Rows are float64; from 2**53 on, adjacent signed-64-bit
counters collapse to one value and elapsed steps become
wrong. Same rule as the execution layer (application._steps):
finite, integral, abs < 2**53, or reject (REV-IO-5).
```

- Comment at line 1670, on `step = values[0]`:

```text
a thermo header always starts with Step
```

- Comment at lines 1685 to 1687, before `if (`:

```text
--- Stage detection ---
LAMMPS input scripts often print stage markers via 'print' commands.
We look for keywords to classify the current simulation phase.
```

- Comment at line 1703, on `stage = 'spin_eq'`:

```text
MC spin equilibration phase
```

- Comment at line 1705, on `stage = 'minimize'`:

```text
Energy minimization (CG, FIRE, etc.)
```

- Comment at line 1707, on `stage = 'equilibrate'`:

```text
NVT/NPT equilibration
```

- Comment at line 1709, on `stage = 'oxidation'`:

```text
Production oxidation run
```

- Comment at lines 1711 to 1713, before `if line.startswith('Loop time of'):`:

```text
--- Loop time extraction ---
After each 'run' command, LAMMPS prints: "Loop time of X.XX on N procs..."
This gives the wall-clock time for that run segment.
```

- Comment at line 1717, on `loop_time = float(parts[3])`:

```text
Wall time in seconds
```

- Comment at lines 1722 to 1724, before `if line.split() and line.split()[0] == 'Step' and len(line.split()) > 1:`:

```text
--- Thermo header detection ---
A thermo header line begins with 'Step' (pressure-only is valid).
When found, we start reading numeric data rows.
```

- Comment at line 1727, before `blocks.append(`:

```text
Save the previous thermo block before starting a new one
```

- Comment at line 1731, before `current_headers = line.split()`:

```text
Start a new thermo block with the detected column headers
```

- Comment at lines 1739 to 1741, before `if reading and (`:

```text
--- End of thermo block ---
Thermo blocks end when LAMMPS prints a summary line, error,
or starts a new command (minimize, etc.).
```

- Comment at lines 1756 to 1758, before `if (`:

```text
Numeric-leading rows were consumed or rejected above. Preserve
the legacy same-width text terminator; other text/blank lines are
not assumed to be thermo observations or new supported formats.
```

- Comment at line 1771, before `if reading and current_data:`:

```text
Capture the last thermo block if the file ends during data reading
```

- Comment at line 1776, on `return None`:

```text
No thermo data found in the entire log file
```

- Comment at lines 1778 to 1782, before `md_blocks = [(i, b) for i, b in enumerate(blocks) if block_kinds[i] == 'md']`:

```text
Keep raw blocks exactly as written. Optimizer iterations are not physical
MD time even when their thermo_style happens to match the MD layout.
Source block IDs remain stable after filtering; compatible headers are
chosen from the longest MD table (or optimizer tables only if no MD exists).
elapsed_md_steps sums within-MD-block deltas, not unknown inter-block gaps.
```

- Comment at lines 1790 to 1791, before `timeline_valid = False`:

```text
Even after optimizer rows are excluded, the absolute Step counter can
contain optimizer iterations. Only elapsed_md_steps removes that gap.
```

- Comment at line 1812, before `start = 0`:

```text
Only identical adjacent boundary records can be safely coalesced.
```

- Comment at line 1842, before `result = {`:

```text
Build the result dict with normalized column keys
```

- Comment at lines 1870 to 1871, before `owners = {}`:

```text
Two columns sharing one normalized key would overwrite each other and the
last would win silently. Raising keeps every valid log's keys unchanged.
```

- Comment at line 1874, before `key = NORM.get(h.lower(), h.lower())`:

```text
Normalize: 'PotEng' -> 'pe', 'TotEng' -> 'etotal', etc.
```

### parse_log._as_block

- Docstring or bare string at line 1581:

```text
Materialize one table and record its captured MD/minimization identity.
```

- Comment at line 1582, before `block_kinds.append(block_kind)`:

```text
Nested float lists cost ~32 bytes/value; keep finished blocks as ndarrays.
```

### parse_data_file

- Docstring or bare string at line 1889:

```text
Parse a LAMMPS data file to extract atom positions, types, and masses.

LAMMPS data files describe a static configuration and contain sections
like 'Masses', 'Atoms', 'Velocities', 'Bonds', etc. This parser
extracts the 'Masses' and 'Atoms' sections plus the simulation box
dimensions from the header.

Supports the 'atomic' atom style where each atom line is:
    atom_id  atom_type  x  y  z
Also supports charge, full, molecular, bond and angle styles when labelled
in the Atoms section comment, plus optional integer image flags. Only id,
type and xyz are returned. Unlabelled 5/8-field rows are atomic; ambiguous
6/9-field rows retain the legacy charge interpretation with a warning.
Triclinic cells, malformed rows and declared-count mismatches raise.

Args:
    filepath: str — Path to the LAMMPS data file.

Returns:
    atoms:  np.array shape (N, 5) — [id, type, x, y, z] for each atom.
            Returns empty array (0, 5) if no atoms found.
    box:    np.array shape (3, 2) — [[xlo, xhi], [ylo, yhi], [zlo, zhi]].
            Returns empty array if no box bounds found.
    masses: dict[int, float] — Atom type ID -> mass as stored; this reader
                              does not establish the run's unit style.
```

### read_data_file

- Docstring or bare string at line 1921:

```text
Read stored Cartesian atoms, physical Box, masses and explicit species.

Restricted ``xy xz yz`` tilt is supported. Data-file bounds are already
physical, unlike enclosing dump bounds; image flags are validated but do
not unwrap coordinates. PBC remains unknown unless explicitly supplied.
```

### _parse_data_file

- Docstring or bare string at line 1934:

```text
Share structural validation while preserving the legacy geometry contract.
```

- Comment at lines 1935 to 1938, before `atoms, bounds, masses = [], {}, {}`:

```text
This is a structural subset reader: topology/velocities are not returned,
charge/molecule/image fields are validated but not used to unwrap positions.
Box bounds carry no PBC flags or unit style; callers must obtain those from
run metadata rather than infer them from lengths or numeric mass values.
```

- Comment at line 1945, before `styles = {`:

```text
style -> (required fields, type column, xyz start)
```

- Comment at line 1955, on `next(f, None)`:

```text
LAMMPS always reserves the first line for a title.
```

- Comment at lines 2042 to 2043, before `if re.fullmatch(`:

```text
Every section header ends the previous section, including
coefficient/topology sections that this API does not return.
```

- Comment at line 2110, before `if atom_style == 'charge':`:

```text
Validate fields intentionally not returned (charge/molecule).
```

### _mass_species_label

- Docstring or bare string at line 2156:

```text
Extract only an exact single label or species= label, warning on ambiguity.
```

### parse_data_species

- Docstring or bare string at line 2179:

```text
Extract exact Masses comment labels after validating the data structure.

Only ``# A`` and ``# species=A`` assign labels. Missing comments are
unresolved; ambiguous comments warn rather than guessing from chemical mass.
Sparse numeric IDs and the existing ``parse_data_file`` return stay intact.
```

### parse_run_manifest

- Docstring or bare string at line 2190:

```text
Read schema-1 groups/provenance and verify explicitly referenced SHA-256s.

No manifest is discovered or written automatically. LAMMPS identity/physics
fields are not allowed top-level metadata. Relative hash paths resolve from
the manifest directory, including explicit parent-directory references.
```

### parse_run_manifest.unique_object

- Docstring or bare string at line 2199:

```text
Reject duplicate JSON keys at any nesting depth instead of overwriting.
```

### parse_run_manifest.reject_constant

- Docstring or bare string at line 2208:

```text
Reject non-JSON NaN/infinity constants accepted by Python's decoder.
```

### classify_pair_style

- Docstring or bare string at line 2318:

```text
Classify a pair_style command's arguments by its FIRST token only.

The token must equal an enumerated alias exactly (case-sensitive, as in
LAMMPS); substrings of later arguments or filenames never count. hybrid,
hybrid/overlay, hybrid/scaled and every unlisted style are 'generic'.

Returns:
    'ace', 'reaxff', 'hdnnp' or 'generic'; None when text is empty or
    None (no evidence, which is not the same as generic).
```

### parse_input

- Docstring or bare string at line 2336:

```text
Parse a LAMMPS input (.in) file to extract simulation configuration.

Extracts units, boundary conditions, pair_style/pair_coeff (force field
type and element-to-type mapping), timestep, group definitions, stages,
dump/output files, thermo settings, temperature, and z-region variables.

Handles line continuations (&) and include directives (resolved
relative to the input file directory). This is static extraction, not
control-flow execution; returned configuration is not a run history.

Args:
    filepath: str — Path to the LAMMPS input script.

Returns:
    dict with keys:
        'units'        : str or None  — 'real', 'metal', etc.
        'atom_style'   : str or None  — 'charge', 'atomic', etc.
        'boundary'     : list[str]    — ['p', 'p', 'f'] or similar
        'pair_style'   : str or None  — Full pair_style string
        'pair_coeff'   : dict or None — {'potential_file': str, 'elements': list[str]}
        'element_map'  : dict         — {1: 'Fe', 2: 'O', ...} from pair_coeff
        'forcefield'   : str          — 'reaxff', 'ace', 'hdnnp', 'generic' (any other
                         or hybrid pair_style) or 'unknown' (no pair_style)
        'timestep'     : float or None
        'dt_fs'        : float or None — Timestep in femtoseconds
        'read_data'    : str or None  — Data file path
        'groups'       : dict         — {name: definition_string}
        'type_groups'  : dict         — {name: [type_ints]} for groups defined by type
        'variables'    : dict         — {name: value_string}
        'fixes'        : list[str]    — Fix definition strings
        'dumps'        : list[dict]   — [{'name', 'group', 'style', 'every', 'file', 'columns'}]
        'log_file'     : str or None
        'write_data'   : str or None
        'write_restart': str or None
        'thermo_style' : list[str]    — Thermo column names
        'thermo_every' : int or None
        'temperature'  : float or None — From velocity create command
        'stages'       : list[str]    — Stage marker strings from print commands
        'runs'         : list[dict]   — [{'steps': int, 'stage': str}]
        'reaction_type': str          — Inferred reaction description
        'z_variables'  : dict         — {name: float} for z-coordinate variables
        'metadata'     : RunMetadata  — Immutable explicit pair_style/family/units/
                         timestep/dt_fs with per-field provenance (ADR-0005)

Raises ValueError for conflicting repeats of `units`, `boundary`,
`timestep`, `pair_style` or `atom_style` (equal repeats are accepted), for
unsupported units styles, a non-positive timestep, and for unresolvable
includes, substitutions, expressions or `pair_coeff` species maps.
```

- Comment at lines 2386 to 2389, before `config = {`:

```text
Static extraction is deliberately not a LAMMPS interpreter: no loops,
jumps, functions or simulation-dependent equal-variable evaluation run.
Some descriptive fields retain unresolved tokens; values required for
includes, species mapping and timestep use the strict resolvers below.
```

- Comment at lines 2418 to 2421, before `def _read_lines(fpath, parents=()):`:

```text
Includes are expanded lazily so definitions before an include can resolve
its filename. Missing files, include cycles and lexical errors propagate.
Yield tokenized logical commands, preserving quoted comment/continuation
characters; canonical include paths guard cycles with a 64-level ceiling.
```

- Comment at line 2480, before `arithmetic = {`:

```text
LAMMPS `%` is C fmod (sign of the dividend), not Python's floor modulo.
```

- Comment at lines 2497 to 2498, before `math_functions = {`:

```text
Scalar LAMMPS math functions (docs.lammps.org/variable.html) with their
arity; `round` is LAMMPS MYROUND (half up), not Python's half-even.
```

- Comment at line 2507, on `'ternary': (3, None),`:

```text
evaluated lazily below, as LAMMPS does
```

- Comment at lines 2509 to 2510, before `special_functions = ('sum', 'min', 'max', 'ave', 'trap', 'slope', 'sort', 'rsort')`:

```text
LAMMPS special functions reduce ONE global vector (c_ID, f_ID, v_name);
they are not scalar math and cannot be evaluated from an input script.
```

- Comment at lines 2513 to 2514, before `def _variable(name, stack):`:

```text
Resolve supported static equal/string/single-value index variables only;
reject unknown names, dependency cycles and excessive recursive references.
```

- Comment at lines 2534 to 2535, before `def _resolve_string(value, stack=()):`:

```text
Substitute ${name}/single-character $X via the callback's current dependency
stack. Leftover dollar syntax (including runtime substitutions) is rejected.
```

- Comment at lines 2669 to 2671, before `if cmd in ('units', 'atom_style', 'pair_style'):`:

```text
Style declarations become explicit metadata (ADR-0005), so `${var}`
must expand to the real style or raise; a raw '${ff}' would otherwise
classify as an explicit 'generic' family.
```

- Comment at lines 2686 to 2687, before `if config['atom_style'] is not None and config['atom_style'] != parts[1]:`:

```text
A contradictory repeat would make one trajectory-wide atom style a
guess (ADR-0005); equal repeats are harmless.
```

- Comment at line 2705, before `if config['pair_style'] is not None and config['pair_style'] != declared:`:

```text
Same rule as timestep/atom_style: one input, one pair style.
```

- Comment at line 2716, before `if len(parts) >= 4 and parts[1] == '*' and parts[2] == '*':`:

```text
pair_coeff * * <potential_file> <elem1> <elem2> ...
```

- Comment at lines 2725 to 2728, before `if _PAIR_STYLE_ALIASES.get(substyle.split(':')[0]) is None:`:

```text
Only sub-styles whose exact LAMMPS name is in the ADR-0005
alias table carry a species map; a substring such as
'ace' in 'mypace' is not evidence (REV-IO-9). ':N' is a
sub-style instance number, not part of the name.
```

- Comment at line 2730, before `continue`:

```text
Numeric pair coefficients do not encode species maps.
```

- Comment at line 2739, before `continue`:

```text
Ordinary numeric pair coefficients carry no species map.
```

- Comment at lines 2741 to 2743, before `if _PAIR_STYLE_ALIASES.get(substyle.split(':')[0]) == 'hdnnp':`:

```text
hdnnp reads its weights from the pair_style directory, so its
pair_coeff lists elements only; every other style is
`file elements` (exact name, REV-IO-9).
```

- Comment at lines 2778 to 2779, before `if config['timestep'] is not None and step != config['timestep']:`:

```text
Differing repeats would make one trajectory-wide interval a guess
(ADR-0005); equal repeats are harmless.
```

- Comment at line 2793, before `if 'type' in parts[2:]:`:

```text
Extract type numbers from "type N" or "type N1 N2 N3"
```

- Comment at lines 2817 to 2819, before `definition = _resolve_string(' '.join(parts[3:]))`:

```text
${name}/$X are immediate substitutions, unlike dynamic v_name
references in equal expressions. Resolve before replacing the old
definition so `variable dt equal ${dt}*2` reads the previous value.
```

- Comment at line 2883, before `if 'spin' in msg_low and ('eq' in msg_low or 'stage 0' in msg_low):`:

```text
Update current stage label
```

- Comment at lines 2893 to 2894, before `config['z_variables'].clear()`:

```text
Refresh dynamic equal expressions after all redefinitions. Never expose
a stale cached value when a dependency changed or became unresolvable.
```

- Comment at lines 2903 to 2905, before `config['forcefield'] = classify_pair_style(config['pair_style']) or 'unknown'`:

```text
Legacy key derived from the exact-token classifier (ADR-0005): 'unknown'
only when the input has no pair_style; an unrecognized or hybrid style is
'generic' rather than a substring guess at an Fe-O family.
```

- Comment at line 2908, before `if config['timestep'] is not None:`:

```text
Compute dt_fs from units + timestep
```

- Comment at lines 2918 to 2920, before `config['metadata'] = RunMetadata.from_explicit(`:

```text
Additive explicit-evidence record. Only commands the input declared fill
fields; dt_fs is derived only when both `units` and `timestep` are
explicit (the legacy dt_fs key above follows the same rule).
```

### parse_input._read_lines

- Docstring or bare string at line 2423:

```text
Yield lexed commands with relative includes expanded and cycles rejected.
```

- Comment at lines 2430 to 2431, before `quote, escaped, clean = None, False, []`:

```text
Strip comments without losing the distinction between quoted
filenames/strings and LAMMPS continuation characters.
```

### parse_input._variable

- Docstring or bare string at line 2516:

```text
Resolve supported static variable styles, rejecting cycles and unknowns.
```

### parse_input._resolve_string

- Docstring or bare string at line 2537:

```text
Expand named static substitutions and reject remaining dollar syntax.
```

### parse_input._resolve_numeric

- Docstring or bare string at line 2548:

```text
Bounded static LAMMPS arithmetic: no eval, attributes or runtime data.

Supports numbers, v_name references, + - * / % ^, comparisons and the
scalar math functions round/floor/ceil/abs/ternary with LAMMPS
semantics (REV-IO-7). Forms that Python and LAMMPS parse differently
(unparenthesized -a^b, a^b^c, chained comparisons) raise instead of
guessing, as do special functions such as two-argument min()/max().
```

- Comment at lines 2556 to 2557, before `value = _resolve_string(value, stack)`:

```text
Length/node/exponent/result limits bound static arithmetic; these are
supported-expression limits, not an attempt to emulate all LAMMPS math.
```

- Comment at lines 2573 to 2574, before `def calculate(node):`:

```text
Recursively evaluate only numeric constants, v_name references and
whitelisted operators; every intermediate must stay finite/bounded.
```

### parse_input._resolve_numeric.parenthesized

- Docstring or bare string at line 2568:

```text
True if `node` starts right after '(' in the source text.
```

- Comment at lines 2569 to 2570, before `return source[: node.col_offset].rstrip().endswith('(')`:

```text
ast drops parentheses; a parenthesized subexpression starts
just after its '(' (single-line source, so col offsets suffice).
```

### parse_input._resolve_numeric.calculate

- Docstring or bare string at line 2576:

```text
Evaluate a whitelisted AST node with finite intermediate results.
```

- Comment at line 2584, before `if (`:

```text
LAMMPS binds unary minus tighter than ^, Python looser.
```

- Comment at line 2597, before `if (`:

```text
LAMMPS evaluates ^ left to right, Python right to left.
```

- Comment at lines 2612 to 2613, before `if len(node.ops) != 1:`:

```text
Python chains a<b<c; LAMMPS evaluates pairwise with ==/!=
below </>. Accept a single comparison only.
```

- Comment at lines 2643 to 2644, before `condition = calculate(node.args[0])`:

```text
Only the selected branch is evaluated, so the other
may be invalid (e.g. ternary(v_n>0,1/v_n,0) with n=0).
```

### detect_forcefield

- Docstring or bare string at line 2944:

```text
Auto-detect the force field type from dump file column layout and atom data.

This is a legacy heuristic, not authoritative metadata. Every inference
warns with the assumed force field, units, timestep and species labels.
Explicit dump labels override species guesses outside the established ACE
proxy-label convention. Use input/run metadata to confirm the assumptions.

Detection logic (applied in order of priority):

1. If the dump has a 'q' (charge) column → assume ReaxFF
   Charge is not unique to that force field and does not establish units.
   The compatibility guess supplies real units and dt_fs=0.25.

2. If explicit labels fit a registry proxy-element set → assume its FF
   The canonical ACE preset uses Mn as a spin-down Fe proxy, but Mn alone
   is not physical proof of ACE. Numeric slots must match for species
   display aliases to replace raw labels; FF classification is still guessed.

3. If the first frame's maximum numeric type is ≥ 3 → assume ACE
   This tests the maximum ID, not the number of observed types. Exactly
   three observed types select the canonical preset; other populations
   use the legacy count heuristic. Sparse IDs do not establish spin.

4. Otherwise → HDNNP (default)
   This fallback also covers absent/empty type data; it is not evidence
   that n2p2 or any particular potential produced the trajectory.

Args:
    columns: list[str]       — Dump file column names (from parse_dump)
    col_idx: dict[str, int]  — Column name to array index mapping
    frames:  list[dict]      — Parsed trajectory frames; only the first is
             inspected. An empty list disables rules 2 and 3; a missing
             'type' column disables rule 3 only, so a charge column (rule
             1) or a registry proxy-element label set (rule 2) still
             decides before the HDNNP default.

Returns:
    dict with keys:
        'forcefield'   : str  — 'reaxff', 'ace', or 'hdnnp'
        'unit_system'  : str  — 'real' (ReaxFF) or 'metal' (ACE/HDNNP)
        'dt_fs'        : float — Default timestep in femtoseconds
        'has_charge'   : bool — Whether charge data is available
        'has_velocity' : bool — Whether velocity columns (vx,vy,vz) exist
        'has_element'  : bool — Whether element column exists
        'atom_types'   : dict — Type ID -> human-readable name mapping
```

- Comment at lines 3006 to 3007, before `def _metadata(info):`:

```text
Finalize each heuristic branch: preserve authoritative explicit labels
unless canonical proxy slots match, and warn about all inferred metadata.
```

- Comment at line 3040, before `if 'q' in cols_set:`:

```text
--- Detection Rule 1: Charge column → ReaxFF ---
```

- Comment at line 3042, before `if frames and 'type' in col_idx:`:

```text
Build atom type mapping from the first frame's unique type values
```

- Comment at line 3047, before `type_map = {unique_types[0]: 'Fe', unique_types[1]: 'O'}`:

```text
Standard Fe-O system: type 1 = Fe, type 2 = O
```

- Comment at line 3050, before `type_map = {`:

```text
Fe-Cr-O system (e.g., stainless steel oxidation)
```

- Comment at line 3059, on `type_map = type_to_label('reaxff')`:

```text
Fallback default: {1:'Fe', 2:'O'}
```

- Comment at line 3064, on `'unit_system': 'real',`:

```text
kcal/mol, Angstrom, fs
```

- Comment at line 3065, on `'dt_fs': 0.25,`:

```text
Typical ReaxFF timestep: 0.25 fs
```

- Comment at line 3073, before `if has_element:`:

```text
--- Detection Rule 2: registry proxy elements imply an alias convention ---
```

- Comment at lines 3082 to 3088, before `return _metadata(`:

```text
Element-only dumps may infer the historical slot convention;
explicit numeric slots must agree before aliases can be applied.
atom_types is keyed by type NUMBER, like every other rule: callers
(state._guess_o_type, state._guess_surface_z, shell's type labels)
index it with the numeric type column. Element-keyed entries used to
slip past their `isinstance(t, int)` guards and silently degrade to
a "Fe is type 1 only" fallback, which drops Fe_down.
```

- Comment at line 3092, on `'unit_system': 'metal',`:

```text
eV, Angstrom, ps
```

- Comment at line 3093, on `'dt_fs': 0.25,`:

```text
ACE Fe-O potential uses 0.00025 ps = 0.25 fs
```

- Comment at line 3101, before `if frames and 'type' in col_idx:`:

```text
--- Detection Rule 3: maximum numeric type >= 3 -> assume ACE ---
```

- Comment at lines 3110 to 3127, before `type_map = type_to_label('ace')`:

```text
The ACE type order is fixed by the potential:
  pair_coeff * * ACE_Fe-O.yace Fe Mn O  ->  1=Fe_up, 2=Fe_down, 3=O
so read it from the shared convention rather than guessing.

Assumes observed types are the canonical 1/2/3 slots. Sparse
IDs or another chargeless force field can reach this branch;
only explicit labels in _metadata can override this guessed map.

This used to guess O as "the rarest type, if it has < 20% of the
most common". That premise ("O is far fewer than Fe") holds for a
slab + O2 gas, but is false for the bulk magnetite these ACE runs
actually target — Fe3O4 is Fe:O = 3:4, so O is the MOST abundant
species. Combined with ferromagnetic spin ordering (the MC swap is
semi-grand with mu=0, so the minority spin population can get
small), the rarest type becomes the minority Fe rather than O, and
the guess silently relabelled Fe_up as O — corrupting every
O-based analysis. Explicit labels, when present, are reconciled
by _metadata even when this classification branch is reached.
```

- Comment at lines 3130 to 3131, before `type_counts = {int(t): int(np.sum(types == t)) for t in unique_types}`:

```text
A non-three-type population with max ID >= 3 also gets here
(including one/two sparse types); retain the count heuristic.
```

- Comment at lines 3133 to 3134, before `sorted_by_count = sorted(type_counts.items(), key=lambda x: x[1])`:

```text
The key callback ranks populations, not type IDs; ties retain
sorted type order. This remains a guess, not species evidence.
```

- Comment at line 3160, on `'dt_fs': 0.25,`:

```text
ACE Fe-O potential uses 0.00025 ps = 0.25 fs
```

- Comment at lines 3168 to 3169, before `return _metadata(`:

```text
--- Detection Rule 4: Default → HDNNP ---
Two types without charge = 4G-HDNNP (or any simple 2-type potential)
```

### detect_forcefield._metadata

- Docstring or bare string at line 3009:

```text
Preserve explicit species labels where applicable and warn about guesses.
```

- Comment at lines 3010 to 3012, before `canonical = FORCE_FIELDS.get(info['forcefield'], {})`:

```text
Registry aliases apply only when explicit type -> element assignments
agree with their canonical slots. The same element set in another
order (or under different type IDs) is authoritative, not a proxy map.
```

## lammps_post/plotting.py (now lammpkeeper/post/plotting.py)

### module level

- Docstring or bare string at line 1:

```text
═══════════════════════════════════════════════════════════════
Section 4: Plotting Functions
═══════════════════════════════════════════════════════════════
Each analysis type has a corresponding plot function that:
  1. Takes a result dict (from analysis functions)
  2. Creates matplotlib figures with consistent styling
  3. Saves to the output directory as PNG/PDF/SVG files
  4. Supports optional normalize and z_focus parameters

Requested plots require matplotlib and fail visibly when it is unavailable;
missing analysis data generally returns without writing a figure. Importing
this module selects a headless backend and applies global style defaults when
matplotlib is present. Each successful plot writes through _save_fig and closes
its figure; analysis dictionaries are read as supplied, except the thermo and
pressure views may add a missing scalar pressure from diagonal components.

Shared arguments: output_dir is the destination directory, dpi controls raster
resolution, and figsize overrides dimensions in inches. normalize selects
existing population fractions (usually shown as percent), not new scientific
normalization of the underlying analysis. z_focus crops display limits; it
does not recompute analyses. The penetration-profile plot additionally uses
that chosen z range for its display histograms. Times are already in ps in
analysis dictionaries; thermo plots reconstruct them through _thermo_time.
Plot labels and heuristic guides are not independent physical validation.
Except for snapshot frames and explicit pressure-slab metadata, these functions
receive reduced arrays, not cells: geometry eligibility must be established by
the caller before reduction. In particular, accepting a curve dictionary does
not imply support for a tilted slab or a correct slab-coordinate conversion.

Dependencies:
  Required : numpy; matplotlib is optional at import but required for plotting
  Uses     : WONG_PALETTE, BAR_TO_GPA, ATM_TO_GPA, DENSITY_CONVERSION,
             Q_OXIDIZED_E from __init__; FORCE_FIELDS from
             lammpkeeper.common.mapping; progress_msg, C from display
═══════════════════════════════════════════════════════════════
```

- Comment at lines 78 to 80, before `CLR = {`:

```text
── Semantic color aliases from Wong palette ──
Maps physical meanings to color-blind-safe colors.
WONG_PALETTE: [black, orange, sky blue, bluish green, yellow, blue, vermillion, reddish purple]
```

- Comment at line 83, on `'avg': WONG_PALETTE[5],`:

```text
blue — running average / primary line
```

- Comment at line 84, on `'smooth': WONG_PALETTE[0],`:

```text
black — smoothed overlay
```

- Comment at line 85, on `'temp': WONG_PALETTE[6],`:

```text
vermillion — temperature
```

- Comment at line 86, on `'pe': WONG_PALETTE[5],`:

```text
blue — potential energy
```

- Comment at line 87, on `'etotal': WONG_PALETTE[3],`:

```text
bluish green — total energy
```

- Comment at line 88, on `'press': WONG_PALETTE[7],`:

```text
reddish purple — pressure
```

- Comment at line 89, on `'vol': WONG_PALETTE[2],`:

```text
sky blue — volume
```

- Comment at line 90, on `'density': WONG_PALETTE[1],`:

```text
orange — density avg
```

- Comment at line 91, on `'oar': WONG_PALETTE[3],`:

```text
bluish green — absorption
```

- Comment at line 92, on `'ads': WONG_PALETTE[6],`:

```text
vermillion — adsorbed
```

- Comment at line 93, on `'near': WONG_PALETTE[3],`:

```text
bluish green — near surface
```

- Comment at line 94, on `'frac': WONG_PALETTE[7],`:

```text
reddish purple — fraction
```

- Comment at line 95, on `'o2': WONG_PALETTE[3],`:

```text
bluish green — O2 molecules
```

- Comment at line 96, on `'diss': WONG_PALETTE[6],`:

```text
vermillion — dissociated
```

- Comment at line 97, on `'up': WONG_PALETTE[5],`:

```text
blue — spin up
```

- Comment at line 98, on `'down': WONG_PALETTE[6],`:

```text
vermillion — spin down
```

- Comment at line 99, on `'max': WONG_PALETTE[1],`:

```text
orange — maximum charge
```

- Comment at line 100, on `'oxidized': WONG_PALETTE[3],`:

```text
bluish green — oxidized count
```

- Comment at lines 103 to 105, before `try:`:

```text
── Lazy matplotlib import ──
Uses the non-interactive 'Agg' backend so plots are saved to files
without needing a display server (important for SSH/headless usage).
```

- Comment at lines 197 to 198, before `_SAVE_FORMAT = 'png'`:

```text
Module-level default save format. Updated by SessionState.apply_plot_style()
when the user changes `set save_format` or `set theme`.
```

### _setup_plot_style

- Docstring or bare string at line 118:

```text
Set global matplotlib rcParams for consistent plot appearance.
Called once at module load time if matplotlib is available.
These defaults can be partially overridden via 'set' commands
(e.g., set dpi, set linewidth, set theme) at runtime.

Themes:
    'default'      — Grid on, standard font sizes, good for interactive QC.
    'publication'  — No grid, bold axis labels, black borders, 10pt base font.
                     A publication-oriented preset, not journal compliance.
    'presentation' — Larger fonts, thicker lines, good for slides.
```

- Comment at line 130, before `base = {`:

```text
Common base settings
```

- Comment at line 182, on `else:`:

```text
default
```

### _save_fig

- Docstring or bare string at line 203:

```text
Save a matplotlib figure to disk and close it to free memory.
Creates the output directory if it doesn't exist.

Supports multiple output formats including vector (PDF/SVG) for
publication-quality figures.

Format selection may replace outpath's extension; the legacy 'both' mode
writes PNG, PDF and SVG despite its name. An unrecognized format retains
the supplied path. Figure closing follows successful saves; write failures
propagate rather than reporting success or swallowing filesystem errors.

Args:
    fig:         matplotlib.Figure — The figure to save
    outpath:     str — Full file path (e.g., './output/rdf_Fe_O.png')
    dpi:         int — Resolution in dots per inch (default: 150)
    save_format: str or None — 'png', 'pdf', 'svg', or 'both' (png+pdf+svg).
                 None uses the module-level _SAVE_FORMAT default.
```

### _require_matplotlib

- Docstring or bare string at line 259:

```text
Fail explicitly when a requested plot cannot use the optional backend.

Most plot entry points call this before missing-data checks, so lack of
plotting support is not silently disguised as an empty analysis result.
Snapshot plotting instead returns for an empty frame collection and checks
selected-frame geometry before reaching the backend requirement.
```

### resolve_plot_species

- Docstring or bare string at line 277:

```text
Resolve the O and Fe type IDs that the legacy domain plots highlight.

``species`` is a ``{name: type IDs}`` selection snapshot such as
``SessionState.species_map.type_sets()``; an explicit ``'O'``/``'Fe'``
selection there (user groups, the ACE spin union) wins outright. Otherwise
only exact preset labels count (``O``; ``Fe``/``Fe_up``/``Fe_down``).
Nothing is inferred from label substrings (``Co``, ``NO``) or from the
largest type ID: an unresolved species is an empty tuple and callers must
show it as absent rather than draw another type in its place.
String-keyed element maps keep the legacy sorted-element synthesized type
ordering; there the element symbol itself (``O``, ``Fe``, the ``Mn`` proxy)
is an exact identity as well.
Returns ``(o_types, fe_types, labels)``: two sorted int tuples and the
``{type ID: label}`` map used for legend text.
```

### resolve_plot_species.pick

- Docstring or bare string at line 300:

```text
Resolve one species name to a sorted type tuple: the explicit species
map wins; otherwise rows whose label or element matches exactly.
```

### _thermo_time

- Docstring or bare string at line 320:

```text
Return a finite row-aligned, nondecreasing MD timeline in ps.

Prefer parser-provided time_ps, otherwise convert elapsed_md_steps with
dt_fs. Legacy step fallback is allowed only without explicit ambiguity;
optimizer-only rows are rejected rather than interpreted as elapsed MD.
A missing dt_fs warns before assuming 1 fs. Duplicate times are allowed,
as at adjacent run boundaries, but decreasing times are not.
```

### _pressure_scale

- Docstring or bare string at line 367:

```text
Return the native-to-display pressure scale and the display unit string
('bar' or 'GPa').

LAMMPS metal pressure is bar and real pressure is atm; both can be shown
in bar or GPa. Reject unsupported styles/displays rather than applying a
conversion associated with a different unit system.
```

### _slab_volume_scale

- Docstring or bare string at line 387:

```text
Return per-sample Lz/thickness for an explicitly z-aligned slab.

Equal box/slab cross-sections cancel from the volume ratio. Validate any
supplied lengths/volume for consistency, but never infer Lz from volume.
Invalid requested bounds raise; missing/inconsistent per-sample geometry
instead warns and returns None so a caller can label uncorrected box P.
A valid ratio verifies geometry only, not the physical assumption that all
box stress belongs to the selected slab.
This helper has no tilt check of its own; plot_pressure checks retained tilt
metadata, and the shell checks loaded cells before calling that entry point.
```

- Comment at lines 414 to 415, before `for key in ('lx', 'ly', 'vol'):`:

```text
If supplied, other lengths/volume must agree. Lz alone is sufficient
for this explicitly z-aligned, same-cross-section volume convention.
```

### plot_thermo

- Docstring or bare string at line 454:

```text
Plot thermodynamic properties from parsed log data.

Layout adapts based on available data:
- Base 4 panels (2x2): Temperature, PE, Total Energy, Pressure
- +1 panel if Pxx/Pyy/Pzz available: Stress tensor components
- +1 panel if 'vol' in log data: Volume timeseries
- +1 panel if volume + total_mass_amu: Density (g/cm^3) timeseries
- Layout: 2x2 (4 panels), 2x3 (5-6 panels), 3x3 (7-9 panels)

Each property is shown as a raw time series with a running average
overlay for smoothing high-frequency fluctuations.

Running means weight samples, not elapsed intervals; they are visual
summaries rather than equilibrium tests. Mass/box-volume density includes
vacuum in slab cells. All pressure here is uncorrected box pressure; an
explicit slab range adds a title note only when a volume series is
present. Missing scalar pressure is synthesized
in the supplied dictionary when all diagonal components are available.

Args:
    log_data:        dict — Parsed log data from parse_log()
    output_dir:      str  — Output directory for saved plot
    dpi:             int  — Plot resolution
    dt_fs:           float or None — Timestep in fs for time axis;
                     if None, uses log_data['time_ps'] when present,
                     otherwise 1.0 fs with a RuntimeWarning; an invalid
                     timeline raises ValueError
    pressure_unit:   str  — 'bar' or 'gpa'; controls pressure axis label/scale
    total_mass_amu:  float or None — Total system mass for density calculation
    figsize:         tuple or None — (width, height); None uses adaptive default
    unit_system:     str — Native LAMMPS units ('metal': bar, 'real': atm)
    slab_z_range:    tuple or None — Explicit z bounds for a box-pressure note

Output: thermo.png
```

- Comment at line 499, before `t = _thermo_time(d, dt_fs)`:

```text
Parser MD increments exclude optimizer iterations and preserve resets.
```

- Comment at line 502, before `has_vol = 'vol' in d and len(d['vol']) == len(step)`:

```text
── Determine layout based on available data ──
```

- Comment at line 507, before `if 'press' not in d and has_stress:`:

```text
Synthesize 'press' from stress tensor components if missing (e.g. ACE logs)
```

- Comment at line 524, on `axes_flat = list(axes.flat)`:

```text
Convert to list; numpy flatiter is consumed by zip
```

- Comment at line 526, before `press_scale, punit = _pressure_scale(unit_system, pressure_unit)`:

```text
Native pressure is bar in metal units, but atm in real units.
```

- Comment at line 538, before `for ax, (key, ylabel, color) in zip(axes_flat, specs):`:

```text
── Plot base 4 panels ──
```

- Comment at line 543, before `w = max(10, len(data) // 100)`:

```text
Running average
```

- Comment at line 552, before `if key == 'press' and slab_z_range is not None and has_vol:`:

```text
Explicitly label this overview as uncorrected box pressure.
```

- Comment at lines 555 to 556, before `ax.set_title(`:

```text
This overview deliberately retains box pressure; the pressure
analysis plot separately offers a conditional volume rescale.
```

- Comment at line 567, before `if has_stress:`:

```text
── Panel: Stress tensor components (Pxx, Pyy, Pzz) ──
```

- Comment at line 573, on `p_in = (pxx + pyy) / 2`:

```text
In-plane pressure
```

- Comment at line 579, before `w = max(10, len(p_in) // 100)`:

```text
In-plane average with running mean
```

- Comment at line 597, before `if has_vol:`:

```text
── Panel 5: Volume ──
```

- Comment at line 611, before `if has_density:`:

```text
── Panel 6: Density (g/cm^3) ──
```

- Comment at line 626, before `for idx in range(panel_idx, nrows * ncols):`:

```text
── Hide unused panels ──
```

### plot_thermostat_summary

- Docstring or bare string at line 643:

```text
Plot a compact thermostat QC summary with dual y-axes (twinx).
Temperature on the left axis (red), Pressure on the right axis (blue).
Useful for slides and papers where a single figure is preferred.

A temperature series is required; the secondary pressure axis is optional
and uses native-unit conversion without slab-volume rescaling. The two
independent axis scales do not imply a quantitative temperature-pressure
correlation. Time validation is shared with the full thermo overview.

Args:
    log_data:       dict — Parsed log data
    output_dir:     str  — Output directory
    dpi:            int  — Plot resolution
    dt_fs:          float or None — Timestep in fs
    pressure_unit:  str  — 'bar' or 'gpa'
    figsize:        tuple or None — (width, height)
    unit_system:    str — Native LAMMPS units ('metal': bar, 'real': atm)

Output: thermostat_summary.png
```

- Comment at line 681, before `ax1.set_xlabel(xlabel)`:

```text
Left axis: Temperature
```

- Comment at line 687, before `if 'press' in d:`:

```text
Right axis: Pressure
```

### plot_pressure

- Docstring or bare string at line 712:

```text
Detailed pressure analysis plot for slab geometries.

For slab simulations (p p f boundary), the total box pressure is
vacuum-diluted because the virial is normalized by the full box volume.
In-plane averaging alone does not remove that dilution. This plot shows:

Panel (a): Raw pressure components Pxx, Pyy, Pzz
Panel (b): In-plane P_in = (Pxx + Pyy) / 2 vs normal pressure,
           with running averages
Panel (c): Conditional volume-rescaled in-plane pressure, if slab_z_range
           and finite per-sample log_data['lz'] are provided:
           P_eff = P_in * (Lz / slab_thickness).
           Assumes a z-aligned slab of this thickness occupying the full
           box cross-section and ALL relevant box stress belonging to it.
           This is not a local/material pressure or surface-stress estimator.
           Missing/invalid geometry warns and displays uncorrected box P.

Without an explicit slab range, show box pressure with descriptive running
statistics. No boundary flags are read here to classify slab versus bulk.
Supplying a slab range alone is not evidence that volume rescaling has a
physical material-pressure interpretation. If diagonal components are
absent, a scalar trace cannot establish the in-plane pressure and is left
uncorrected with a warning. A missing scalar pressure may be added to the
input dictionary from its diagonal components.
The direct-call guard can reject only retained cell/tilt metadata; lengths
alone cannot establish orthogonality. Callers must not strip that evidence.

Args:
    log_data:      dict  — Parsed log data from parse_log()
    output_dir:    str   — Output directory
    dpi:           int   — Plot resolution
    dt_fs:         float — Timestep in fs
    pressure_unit: str   — 'bar' or 'gpa'
    slab_z_range:  tuple — (z_lo, z_hi) of slab region in A, or None
    figsize:       tuple — (width, height)
    unit_system:   str — Native LAMMPS units ('metal': bar, 'real': atm)

Output: pressure_analysis.png
```

- Comment at line 774, before `if 'press' not in d and has_stress:`:

```text
Synthesize 'press' from stress tensor components if missing (e.g. ACE logs)
```

- Comment at line 781, before `t = _thermo_time(d, dt_fs)`:

```text
Time axis
```

- Comment at line 784, before `pscale, punit = _pressure_scale(unit_system, pressure_unit)`:

```text
Pressure scaling
```

- Comment at lines 792 to 793, before `n_cols = 3 if slab_z_range is not None else 2`:

```text
── Stress-tensor layout: panels (a) and (b); a third panel (c) only
when slab_z_range is given ──
```

- Comment at line 804, before `ax = axes[0]`:

```text
Panel (a): All components
```

- Comment at line 824, before `ax = axes[1]`:

```text
Panel (b): In-plane vs normal
```

- Comment at line 838, before `ax.axhline(np.mean(sm_in), color=CLR['avg'], ls=':', alpha=0.5)`:

```text
Statistics annotation
```

- Comment at line 848, before `if slab_z_range is not None and n_cols == 3:`:

```text
Panel (c): Explicit, physically conditional volume convention.
```

- Comment at line 887, before `n_cols = 2 if slab_z_range is not None else 1`:

```text
── No stress tensor: show total pressure with statistics ──
```

### plot_charge_evolution

- Docstring or bare string at line 956:

```text
Plot Fe charge evolution over time (ReaxFF only).
Left panel: average and max Fe charge vs time.
Right panel: oxidized Fe count or fraction (if normalize=True).
Charges remain in elementary-charge units; normalization affects only the
population panel, using the analysis denominator. None produces no file.
The population panel labels the cutoff the analysis recorded (``q_thr``);
results cached before that key existed fall back to the default 0.3 e text.
Output: charge_evolution.png
```

### plot_charge_z

- Docstring or bare string at line 1009:

```text
Plot z-direction charge distribution (ReaxFF only).
Shows Fe charge (scatter, left y-axis) and O counts (fill, right y-axis)
vs z-coordinate. The z_focus parameter crops the view to the relevant region.
Suppress empty-metal-bin zero charges using fe_count. Normalized oxygen
values sum to 100% over all supplied bins (or remain zero when empty),
not over just the cropped view; they are not volume-normalized densities.
Output: charge_z_distribution.png
```

### _rdf_md_label

- Docstring or bare string at line 1057:

```text
Legend text for the MD curve: the averaged frame window when known.

Results carrying compute_rdf's frame_window read 'MD, last 20 frames
(steps 3400–3587)'; older cached results keep 'MD (20 frames)'.
```

### _mark_rdf_incomplete

- Docstring or bare string at line 1071:

```text
Shade r beyond r_complete, where nearest-image g(r) is undercounted.

Draws nothing when the count is complete (REV-ANALYSIS-7).
```

### plot_rdf

- Docstring or bare string at line 1091:

```text
Plot radial distribution function g(r).

When reference RDFs are provided, uses a vertically stacked layout
inspired by EELS/XRD comparison figures: each curve is offset vertically
so peaks don't overlap, with phase labels placed directly next to each
curve. The MD result is plotted at the top with the boldest line.

Without references, shows the MD g(r) with vertical reference lines
at known oxide bond lengths.

Stacking divides each curve by its own maximum and adds arbitrary offsets:
peak positions/shapes remain comparable, but absolute g(r) amplitudes do
not. The simple view preserves g(r) and its ideal-gas baseline. Fe/O guide
markers are label-triggered heuristics, not phase identification. A display
label may change the title while the original pair label keeps filenames
stable. None produces no file.

Args:
    data:     dict — RDF data from compute_rdf()
    output_dir: str — Output directory
    dpi:      int — Plot resolution
    figsize:  tuple — (width, height)
    ref_rdfs: list[dict] or None — Reference RDF curves to overlay.

Output: rdf_<pair>.png
```

- Comment at lines 1126 to 1129, before `n_curves = 1 + len(ref_rdfs)`:

```text
── Stacked overlay style (like EELS comparison figures) ──
Finite nonnegative curves are peak-scaled to [0, 1] and offset.
This display path does not validate/repair negative or NaN input RDFs.
MD on top, references below in order.
```

- Comment at line 1140, on `offset_step = 1.2`:

```text
vertical spacing between curves
```

- Comment at line 1142, before `all_curves = list(ref_rdfs) + [data]  # references first, MD last (= top)`:

```text
Plot references from bottom to top, then MD on top
```

- Comment at line 1143, on `all_curves = list(ref_rdfs) + [data]`:

```text
references first, MD last (= top)
```

- Comment at line 1149, before `g_max = np.max(g) if np.max(g) > 0 else 1.0`:

```text
Divide by a positive maximum; an all-zero curve stays at its offset.
```

- Comment at lines 1167 to 1168, before `label_y = offset + 0.5  # middle of the normalized curve`:

```text
Place label text directly to the right of the curve
Find position at r_max edge
```

- Comment at line 1169, on `label_y = offset + 0.5`:

```text
middle of the normalized curve
```

- Comment at line 1196, before `ax.set_yticks([])`:

```text
Remove y-axis ticks (offsets are arbitrary)
```

- Comment at line 1204, before `fig, ax = plt.subplots(figsize=figsize or (8, 5))`:

```text
── Simple single-curve plot with vertical reference lines ──
```

### plot_oar

- Docstring or bare string at line 1228:

```text
Plot Oxygen Absorption Rate (OAR) over time.
Left: OAR percentage. Right: absorbed O count or fraction.
Use the supplied instantaneous below-surface fraction; despite the legacy
"rate" name this is not a derivative. Normalizing the right panel repeats
that percentage rather than changing the left panel or its denominator.
Output: oar.png
```

### plot_or

- Docstring or bare string at line 1266:

```text
Plot Fe oxidation rate over time (ReaxFF only).
Shows the supplied fraction on a 0-to-1 scale, without differentiation or
conversion to percent. The title states the cutoff the analysis recorded
(``q_thr``); results cached before that key existed show the default 0.3 e.
Partial-charge classification does not by itself establish oxidation
states or phases.
Output: oxidation_rate.png
```

### plot_penetration

- Docstring or bare string at line 1292:

```text
Plot oxygen penetration analysis (3-panel layout).
(a) Maximum penetration depth vs time.
(b) Adsorbed O count/fraction (below surface + near surface).
(c) Penetration fraction (adsorbed / (adsorbed + near-surface)).
Panel (a) subtracts the deepest stored coordinate from the fixed surface;
negative depths remain visible if all atoms are above it, and NaNs form
gaps. In (b), normalized fractions use all selected oxygen; in (c), only
atoms in the two analysis bands enter the denominator. The deeper band
uses the analysis offset, not simply z < surface_z.
An empty band denominator displays zero (not an observed zero-probability
event); NumPy evaluates the unused division too and may warn for 0/0.
Output: penetration.png
```

### plot_density

- Docstring or bare string at line 1374:

```text
Plot z-direction density profiles for one or more species.
Each species (e.g., Fe, O, Fe_up, Fe_down) is drawn as a separate
colored line. z_focus crops the view to the relevant surface region.
Values are already frame-averaged number densities in atoms/Å³; no mass
conversion, curve rescaling or bin reweighting occurs here. Each profile
retains its own supplied z grid. An empty collection produces no file.
Output: density_profile.png
```

### plot_dissociation

- Docstring or bare string at line 1408:

```text
Plot O₂ dissociation tracking over time.
Shows O₂ molecule count and dissociated O atom count (or fractions
if normalize=True). These are instantaneous distance-pair assignments,
not identity-resolved bond-breaking events or reaction-rate estimates.
Counts compare molecules against atoms; normalized values instead compare
atoms in pairs against unpaired atoms with the same oxygen denominator.
Output: o2_dissociation.png
```

### plot_spin

- Docstring or bare string at line 1464:

```text
Plot magnetic species evolution over time (ACE only).
Top: Fe_up, Fe_down, O populations (counts or fractions).
Bottom: spin-up fraction with conditional 1:2, reversed 2:1 and equal
population guides. Counts/fractions alone establish neither magnetic order
nor an oxide phase. In the normalized top panel Fe spin fractions use all
recognized Fe, while the O fraction uses all recognized atoms; the curves
therefore do not form one partition summing to 100%.
Output: spin_evolution.png
```

### plot_msd

- Docstring or bare string at line 1553:

```text
Plot Mean Square Displacement vs time for a given species.
Values describe the analysis's fixed initial ID cohort, even after type
changes; species_name is an initial-selection label, not an instantaneous
spin channel. Display_label may clarify that distinction without renaming
the saved file. Interpreting slopes as diffusion requires a diffusive
regime and the correct dimensional factor; this routine fits neither.
Output: msd_<species>.png (e.g., msd_Fe.png)
```

### plot_performance

- Docstring or bare string at line 1584:

```text
Plot stage-wise wall time breakdown as a bar chart.
Left: absolute time per stage (hours). Right: the same stage bars in
hours, annotated with each stage's percentage of the total wall time.
Useful for identifying computational bottlenecks.
Parser stage times are seconds, converted to hours only for display. The
second panel is drawn for multiple stages, and percentages use their total
wall time, not aggregate CPU time. Input timings are assumed nonnegative
with a positive total when percentages are requested.
Output: performance.png
```

- Comment at line 1604, on `colors = WONG_PALETTE[1:6]`:

```text
Wong palette (orange, sky blue, green, yellow, blue)
```

### plot_structure

- Docstring or bare string at line 1651:

```text
Plot the final structure analysis from a LAMMPS data file.
Left: z-resolved atom type distribution (horizontal bar chart, binned
by BCC lattice constant 2.87 A). Right: O atom z-histogram with the
Fe surface position marked.
Expects [id, type, x, y, z] rows. Bins are aligned to multiples of the
lattice constant from z=0 and extend below zero when atoms sit there, so
every atom enters the left histogram. O and Fe come from
resolve_plot_species: ``species`` (normally the session species snapshot)
or exact preset labels, never substrings or the largest type ID. Without
an O species the right panel says so instead of drawing another type; the
'Fe surface' guide is the highest resolved-Fe z, or the supplied z_surface
as a plain 'Surface guide' when no Fe species exists. z_fixed/z_surface are
optional left-panel guides. Overlaid type bars are not stacked totals. A
guide at exactly z=0 is omitted by the legacy truth-value checks. No
periodic wrapping or volume normalization is applied. No cell accompanies
this array-only API: the shell guards tilted source geometry, but direct
callers must do so themselves.
Output: structure.png
```

- Comment at line 1682, before `bin_size = 2.87  # BCC lattice constant`:

```text
(a) z-resolved type distribution
```

- Comment at line 1683, on `bin_size = 2.87`:

```text
BCC lattice constant
```

- Comment at line 1684, before `k_lo = min(0, int(np.floor(z.min() / bin_size)))`:

```text
Lattice-aligned edges; the first edge drops below zero only for negative z.
```

- Comment at line 1720, before `if o_types:`:

```text
(b) O atom z-histogram
```

### plot_snapshot

- Docstring or bare string at line 1776:

```text
Plot side-view (z-x plane) snapshots at selected trajectory frames.
Fe atoms are shown in blue, O atoms in red. Default: 5 evenly-spaced
frames across the trajectory. z_focus crops the vertical axis.
The x-z projection uses stored positions without unwrapping or depth
filtering. Selected frames are checked for orthogonal geometry before any
figure is created; this is rejection, not tilted-cell rendering support.
Fe and O come from resolve_plot_species (``species`` or exact preset
labels; string-key element maps keep the legacy sorted-element synthesized
type ordering). Atoms of every other type are drawn in grey under an
'other: ...' legend entry, and an unresolved Fe or O species is simply not
drawn: no type-1/type-2 guess stands in for it. These display groups are
not a scientific species assignment. Explicit indices are used as supplied.
Output: snapshots.png (N panels side by side)
```

- Comment at lines 1810 to 1811, before `o_types, fe_types, type_names = resolve_plot_species(atom_types, species)`:

```text
Fe/O come from the species snapshot or exact preset labels only; the
atoms array carries int type IDs that match the resolved tuples.
```

### plot_penetration_profile

- Docstring or bare string at line 1879:

```text
Comprehensive O penetration profiling — generates 6 plots from
analyze_penetration_profile() output:

1. o_trajectories.png       — Spaghetti plot of individual O atom z(t)
2. o_kymograph.png          — 2D heatmap (time x z) of O density
3. o_zdist_evolution.png    — Ridge/waterfall of z-histograms over time
4. o_adsorption_timeline.png — Cumulative O surface crossing count
5. o_penetration_3d.png     — 3D surface plot (time x z x O count per bin)
6. o_penetration_metrics.png — 4 quantitative trend lines:
   (a) Mean O z-position with std band
   (b) Adsorption ratio (% below surface)
   (c) O distribution width (sigma_z)
   (d) Max penetration depth with a median d/sqrt(t) scaling guide

Input columns are ID-union trajectories with NaNs for absence/type exit;
trajectory lines preserve those gaps. Histograms/position statistics use
only finite present samples, and an empty frame retains NaN position metrics.
Histogram colors/heights are counts per bin, not volume-normalized number
densities, despite the historical density titles. z_focus sets histogram
edges as well as display bounds, without restricting the metric reductions.

The cumulative timeline and t50 refer to the initial population when its
size is supplied; later-arriving IDs do not inflate that cohort's kinetics.
First-below observations include initially absorbed atoms and do not
interpolate missing crossings. The per-frame surface can itself move across
an atom; a first-below observation need not be a physical trajectory crossing
or lasting adsorption. Initial IDs remain eligible after absence/type exit
and return. Without n_initial_o, the legacy path trusts cross_times/n_o and
cannot recover initial-cohort membership from those values alone.
The optional square-root curve is a visual
heuristic, not a diffusion coefficient, uncertainty estimate or mechanism
identification. None produces no files.

Args:
    data:        dict — Output from analyze_penetration_profile()
    output_dir:  str  — Output directory
    dpi:         int  — Plot resolution
    figsize:     tuple — (width, height) for individual plots
    z_focus:     tuple — (z_lo, z_hi) to crop z-range, or None for auto
    n_snapshots: int  — Number of time snapshots for ridge plot
```

- Comment at line 1926, on `o_z = np.asarray(data['o_z_traj'])`:

```text
(n_frames, ID-union size); absent IDs are NaN
```

- Comment at lines 1932 to 1933, before `timeline_population = data.get('n_initial_o', n_o)`:

```text
New ID-union analysis results distinguish the initial cohort from atoms
that enter later. Kinetics of that cohort must not count later arrivals.
```

- Comment at line 1944, before `if z_focus is None:`:

```text
Auto z_focus
```

- Comment at lines 1960 to 1962, before `fig, ax = plt.subplots(figsize=figsize or (12, 6))`:

```text
── 1. Spaghetti plot: individual O trajectories ──
Matplotlib breaks lines at NaNs: never connect observations across a
missing ID/type-selection sample as if its intermediate path were known.
```

- Comment at line 1978, before `n_zbins = 100`:

```text
── 2. Kymograph (heatmap) ──
```

- Comment at lines 1984 to 1985, before `for i in range(n_frames):`:

```text
A changing present population changes count intensity. Do not divide by
union size or label the counts as atoms per unit volume.
```

- Comment at line 2001, before `snap_indices = np.linspace(0, n_frames - 1, n_snapshots, dtype=int)`:

```text
── 3. Ridge / waterfall plot ──
```

- Comment at line 2029, before `finite_surface = np.asarray(surface)[np.isfinite(surface)]`:

```text
Surface marker
```

- Comment at line 2052, before `fig, ax = plt.subplots(figsize=figsize or (10, 5))`:

```text
── 4. Adsorption timeline ──
```

- Comment at lines 2057 to 2058, before `half_count = int(np.ceil(timeline_population / 2))`:

```text
t50 refers to the INITIAL cohort, not the eventually crossed subset.
ceil(N/2) crossings are required; the corresponding index is count-1.
```

- Comment at line 2095, before `from mpl_toolkits.mplot3d import Axes3D  # noqa: F401  (registers '3d' on matplotlib < 3.2)`:

```text
── 5. 3D surface plot ──
```

- Comment at line 2096, on `from mpl_toolkits.mplot3d import Axes3D`:

```text
noqa: F401  (registers '3d' on matplotlib < 3.2)
```

- Comment at line 2101, before `t_step = max(1, n_frames // 60)`:

```text
Downsample time for cleaner 3D mesh
```

- Comment at line 2105, on `D_grid = heatmap[t_idx].T`:

```text
(n_zbins, n_time_samples)
```

- Comment at line 2119, before `ax.plot(`:

```text
Surface line on the floor
```

- Comment at line 2137, before `fig, axes = plt.subplots(2, 2, figsize=figsize or (12, 9))`:

```text
── 6. Quantitative penetration metrics vs time ──
```

- Comment at line 2141, before `w = max(5, n_frames // 40)`:

```text
Smoothing window
```

- Comment at lines 2157 to 2159, before `present = np.isfinite(o_z)`:

```text
(a) Mean O z-position + std band
Reduce over finite present IDs, not the eventual union denominator. The
population standard deviation is a spatial spread, not a mean uncertainty.
```

- Comment at line 2188, before `below_count = np.sum(present & (o_z < np.asarray(surface)[:, None]), axis=1)`:

```text
(b) Fraction of O below surface (adsorption ratio)
```

- Comment at line 2209, before `ax = axes[1, 0]`:

```text
(c) O z-spread (std) — measures how dispersed O is
```

- Comment at lines 2219 to 2222, before `depth = np.maximum(surface - min_z, 0)`:

```text
(d) Penetration depth (surface - deepest O), zero-clipped, with a
d/sqrt(t) scaling guide
Unlike plot_penetration's signed depth, this display clips above-surface
samples to zero. Missing minima/surfaces stay NaN, not zero-depth evidence.
```

- Comment at lines 2229 to 2230, before `onset_mask = depth > 1.0`:

```text
Show a median d/sqrt(t) scaling guide after the first >1 Å sample. This
is not a least-squares fit or proof of parabolic/diffusion-controlled growth.
```

### plot_penetration_profile._smooth

- Docstring or bare string at line 2145:

```text
Return valid-window sample means with centered original time labels.

Short series remain raw; long series lose edge samples. NaNs propagate
through windows instead of being interpolated or counted as zero.
Unequal time spacing does not change the equal-sample kernel.
```

### plot_penetration_trend

- Docstring or bare string at line 2259:

```text
Plot smoothed O penetration trend lines — focused, clean visualization.

Three vertically stacked subplots sharing x-axis (time):
  (a) Adsorption ratio (% O below surface) — primary oxidation metric
  (b) Mean O z-position with ±σ band — bulk O movement
  (c) Max penetration depth — deepest O trajectory

Each subplot shows a faint raw trace with a bold smoothed overlay.
Consume precomputed metrics without another smoothing pass. The shaded
±sigma band is instantaneous population spread, not a confidence interval;
NaNs remain gaps. Surface_z is the fixed reference supplied to the trend
analysis, unlike the per-frame percentile surface in profile plots.
The displayed maximum depth is the analysis's zero-clipped depth, unlike
the signed depth in plot_penetration. The adsorption denominator is the
instantaneous selected population, not the initial-ID timeline cohort.
Output: penetration_trend.png
```

- Comment at line 2287, before `ax = axes[0]`:

```text
── (a) Adsorption ratio ──
```

- Comment at line 2302, before `ax = axes[1]`:

```text
── (b) Mean O z-position ──
```

- Comment at line 2323, before `ax = axes[2]`:

```text
── (c) Max penetration depth ──
```

## lammps_post/references.py (now lammpkeeper/post/references.py)

## lammps_post/shell.py (now lammpkeeper/post/shell.py)

### module level

- Docstring or bare string at line 1:

```text
═══════════════════════════════════════════════════════════════
Section 6: Interactive Shell (cmd.Cmd subclass)
═══════════════════════════════════════════════════════════════
The main interactive CLI built on Python's cmd.Cmd framework.
Each 'do_<name>' method implements a user command (e.g., do_load).
Each 'complete_<name>' method provides tab completion for that command.
The shell provides:
  - File I/O commands (load, unload, info)
  - Inspection commands (show thermo/columns/types/frames/box/composition)
  - Settings commands (set output/surface_z/dt/forcefield/types/dpi/...)
  - Analysis commands (analyze charge/rdf/oar/penetration/density/...)
  - Plot commands (plot <type> or plot all)
  - Export commands (export csv/latex/summary)
  - Navigation (pwd, ls, cd, files, find)
  - Interactive prompting when required data is missing
═══════════════════════════════════════════════════════════════
```

- Comment at line 29, on `import readline`:

```text
noqa: F401  (line editing for input())
```

- Comment at lines 105 to 107, before `_Z_NUM = r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?'`:

```text
── Optional dependency detection (for banner and export commands) ──
find_spec only locates the package; importing pandas/scipy/MDAnalysis here
would keep hundreds of MB resident for a banner line. Import at point of use.
```

- Comment at lines 109 to 110, before `_Z_RANGE_RE = re.compile(rf'^\s*({_Z_NUM})(?:\s+|\s*[:,]\s*|\s*-\s*)({_Z_NUM})\s*$')`:

```text
Separator order matters: whitespace first so "0 -5" reads as (0, -5), then
':' / ',' and finally a hyphen, so "-5-80" and "-5.0--1.0" keep their signs.
```

- Comment at line 184, before `if HAS_MPL:`:

```text
Lazy import: only need plt if HAS_MPL is True
```

### _parse_z_range

- Docstring or bare string at line 115:

```text
Parse an interactive z-range answer into a finite ``(lo, hi)`` with lo < hi.

Accepts ``lo:hi``, ``lo,hi``, ``lo hi`` and ``lo-hi`` with signed numbers
(``-5-80`` is (-5, 80)). Anything else raises ValueError naming the prompt,
so a typo can never silently drop a slab correction or z-focus crop.
```

### _fmt_z_range

- Docstring or bare string at line 134:

```text
Format a z range as a prompt default that `_parse_z_range` reads back.

``:g`` keeps small and signed bounds distinct; fixed one-decimal rounding
could turn a narrow range into ``0.0:0.0``, which the parser rejects.
```

### _has_module

- Docstring or bare string at line 143:

```text
Probe optional-package presence without importing its heavy dependency tree.

Invalid or partially initialized import specs count as unavailable; a True
result is only a discovery hint, not proof that importing will succeed.
```

### _PerThreadStdout

- Docstring or bare string at line 160:

```text
sys.stdout stand-in that sends each thread's writes to its own buffer.
```

### _PerThreadStdout.__init__

- Docstring or bare string at line 163:

```text
Retain the actual stream and give each worker its own redirect slot.
```

### _PerThreadStdout.redirect

- Docstring or bare string at line 168:

```text
Route subsequent writes from this thread to its supplied text buffer.
```

### _PerThreadStdout.write

- Docstring or bare string at line 172:

```text
Write text to this thread's buffer or the original fallback stream.
```

### _PerThreadStdout.flush

- Docstring or bare string at line 176:

```text
Flush the destination selected for the calling thread.
```

### _PerThreadStdout.__getattr__

- Docstring or bare string at line 180:

```text
Delegate stream capabilities such as isatty to the original stdout.
```

### LammpsPostShell

- Docstring or bare string at line 212:

```text
Coordinate legacy post commands, session transitions and user interaction.

Numerical kernels remain in analysis modules. This layer resolves species
groups and metadata, owns result-cache keys, and turns raised command errors
into recoverable shell failures that cli.main can report as a failing exit.
```

- Comment at lines 219 to 221, before `prompt = f"\x01{C.BLUE}\x02lammps-post>\x01{C.RESET}\x02 "`:

```text
Wrap ANSI escape codes in \x01..\x02 so readline correctly computes
the visible prompt length. Without this, history navigation (up/down)
corrupts the displayed line because readline miscounts cursor position.
```

- Comment at line 291, before `def _ask(self, prompt, default=None):`:

```text
─── Interactive prompt helper ───
```

- Comment at line 323, before `def _publish_metadata(self):`:

```text
─── Run-metadata publication ───
```

- Comment at line 421, before `def _suggest_output_dir(self, loaded_path):`:

```text
─── Output directory suggestion after first load ───
```

- Comment at line 472, before `def _require_dump(self):`:

```text
─── Requirement checks with interactive fallback ───
```

- Comment at line 654, before `def do_load(self, arg):`:

```text
─── FILE I/O ───
```

- Comment at line 1336, before `def do_info(self, arg):`:

```text
─── INFO / SHOW ───
```

- Comment at line 1597, before `def _set_manual_dt(self, value):`:

```text
─── SETTINGS ───
```

- Comment at line 1974, before `def _get_available_analyses(self):`:

```text
─── ANALYZE ───
```

- Comment at line 2976, before `def _get_available_plots(self):`:

```text
─── PLOT ───
```

- Comment at lines 3332 to 3337, before `def _iplot_common_opts(self, plot_name, edit_mode=False, *, spatial=True):`:

```text
── Per-type interactive plot methods ──
Each method: (1) ensures data exists (auto-analyze if missing; the
log-based thermo/thermostat/pressure handlers only check that a log is
loaded), (2) asks user about plot-specific options when called
interactively, (3) generates the plot. The _batch parameter suppresses
prompts when called from _plot_all, `plot redo`, or noninteractive mode.
```

- Comment at lines 3443 to 3446, before `_RECIPE_KEYS = {`:

```text
Plot dispatch name -> stored recipe keys. Stored keys are unchanged so
earlier sessions keep working; this table only lets 'plot redo/edit'
accept the name the user typed for 'plot <name>'. Names equal to their
key (thermo, rdf, ...) need no entry.
```

- Comment at line 4659, before `def do_export(self, arg):`:

```text
─── EXPORT ───
```

- Comment at line 4919, before `def do_files(self, arg):`:

```text
─── UTILITY ───
```

- Comment at line 5173, before `def do_help(self, arg):`:

```text
─── HELP ───
```

- Comment at line 5270, before `def _complete_path(self, text):`:

```text
─── Path completion helper ───
```

### LammpsPostShell.__init__

- Docstring or bare string at line 227:

```text
Create an unloaded session and initialize command status and history.
```

### LammpsPostShell._no_prompt

- Docstring or bare string at line 237:

```text
Forbid input prompts in explicit batch modes or when stdin is not a TTY.
```

### LammpsPostShell.onecmd

- Docstring or bare string at line 241:

```text
Execute one command, counting exceptions without stopping cmd.Cmd.

Return the command's stop signal on success, or False on a recoverable
Exception. last_command_ok describes only this call; command_failures
is cumulative so a later success cannot mask a batch failure. Keyboard
interrupts and SystemExit are not swallowed here.

Each command runs inside `warnings.catch_warnings()`. Entering it
invalidates Python's once-per-location warning registry without
changing any filter, so a provenance warning (heuristic dump metadata,
non-increasing timesteps, ...) is shown again when the same file is
reloaded later in the session instead of being suppressed as already
seen. Caller filters ('error', 'ignore', -W) still apply.
```

### LammpsPostShell._invalidate_metadata

- Docstring or bare string at line 270:

```text
Drop results/focus and recompute only automatically owned surfaces.

A manual surface survives species/force-field metadata changes. A full
dump unload resets that choice separately because its geometry is gone.
```

- Comment at lines 284 to 285, before `s.dump_frames.set_transform(s.dump_frames._store.transform)`:

```text
Same transform, cleared frame cache: frames are re-validated
lazily under the new metadata.
```

### LammpsPostShell._ask

- Docstring or bare string at line 293:

```text
Return stripped input/default, or None on interactive cancellation.

Noninteractive calls return an available default without reading stdin;
missing defaults raise ValueError instead of hanging or guessing values.
```

### LammpsPostShell._ask_yn

- Docstring or bare string at line 315:

```text
Resolve a yes/no prompt through _ask; cancellation is False.

The default also governs noninteractive auto-analysis consent, so those
paths can compute missing data without opening an input prompt.
```

### LammpsPostShell._publish_metadata

- Docstring or bare string at line 326:

```text
Recompute effective run metadata and publish it into the legacy ff_info view.

Resolution (explicit input, labelled guess, manual overrides) is owned
by SessionState.effective_metadata; this only stores the result so
existing readers of ff_info/ff/dt_fs keep working. An unresolved
timestep becomes None, which makes SessionState.dt_fs raise for
time-dependent consumers. Callers decide when cached results are stale.
```

### LammpsPostShell._expire_manual_overrides

- Docstring or bare string at line 377:

```text
Drop `set dt`/`set forcefield` records because typed evidence is changing.

Rebinds rather than mutates so a failed load/unload transaction restores
the previous records. The visible warning is issued by the transaction
wrapper after success, mirroring the manual species override.
```

### LammpsPostShell._apply_input_config

- Docstring or bare string at line 386:

```text
Apply parsed input file configuration to enhance/override ff_info.
Called after 'load input' and also after 'load dump' if input is already loaded.

Explicit units, timestep and element slots outrank dump heuristics. A
complete preset slot match restores analysis labels (including ACE spin
channels); an arbitrary explicit map remains authoritative as written.
Derived geometry must be invalidated only after the new species land.
```

- Comment at lines 400 to 402, before `self._publish_metadata()`:

```text
Publish resolved metadata (explicit input evidence, then the labelled
legacy guess) before species, since the force-field family decides
which preset labels may apply.
```

### LammpsPostShell._suggest_output_dir

- Docstring or bare string at line 424:

```text
After loading the first file, suggest an output directory based on
the loaded file's location and ask the user to confirm or change it.
Only asks once per session (skips if output_dir was already changed
from the default).
```

- Comment at line 433, before `if s.output_dir != './lammps-post_output':`:

```text
Only suggest if still using the default output directory
```

- Comment at line 436, before `n_loaded = sum(`:

```text
Only suggest on the very first load
```

- Comment at lines 452 to 453, before `choice = self._ask("Choose output directory (1/2/3)", '1')`:

```text
Default to the working directory: data folders may be shared or
synced (e.g. Dropbox) and should not collect plots by accident.
```

- Comment at line 467, before `s.output_dir = choice`:

```text
Treat any other input as a custom path
```

### LammpsPostShell._require_dump

- Docstring or bare string at line 474:

```text
Require trajectory data, offering an interactive load or raising in batch.
```

### LammpsPostShell._require_log

- Docstring or bare string at line 489:

```text
Require thermo data, offering an interactive load or raising in batch.
```

### LammpsPostShell._require_charge

- Docstring or bare string at line 504:

```text
Gate charge-dependent work on dump capability, not force-field name alone.
```

### LammpsPostShell._finite_value

- Docstring or bare string at line 522:

```text
Parse a physical setting; reject NaN/inf (and non-positive when required).

Raises ValueError before any caller publishes state or invalidates caches.
```

### LammpsPostShell._positive_int

- Docstring or bare string at line 535:

```text
Parse a presentation setting that must be an integer >= 1.

Raises ValueError before any caller changes state. Fractions, NaN and
inf are rejected rather than truncated.
```

### LammpsPostShell._require_surface_z

- Docstring or bare string at line 551:

```text
Require an Angstrom surface plane, preserving automatic/manual ownership.

Existing values are accepted; interactive input can request automatic
detection or set a manual plane. No noninteractive default is invented.
```

- Comment at line 571, before `self.state.surface_z = self._finite_value('surface_z', val)`:

```text
Validate before publishing so a rejected prompt value changes nothing.
```

### LammpsPostShell._periodicity

- Docstring or bare string at line 581:

```text
(x, y, z) periodicity for RDF and MSD, and where it came from.

Prefers dump BOX BOUNDS flags, then the explicit input boundary. Unknown
triclinic flags raise rather than infer a slab from surface_z. The visible
surface heuristic remains only for legacy orthogonal trajectories.
```

- Comment at line 589, before `reader = getattr(s.dump_frames, 'reader', None)`:

```text
dump_frames is None until a dump is loaded, then a LazyFrames.
```

### LammpsPostShell._guard_geometry

- Docstring or bare string at line 600:

```text
Fail before cache reuse or domain prompts for unsupported tilted geometry.
```

- Comment at lines 606 to 607, before `from lammps_post.analysis import _orthogonal_box`:

```text
Older embedding clients may provide only frame dictionaries,
not SessionState methods. Validate their geometry explicitly.
```

### LammpsPostShell._require_data

- Docstring or bare string at line 638:

```text
Require nonempty static atoms, with interactive loading via _ask.

Without a default path, _ask raises in noninteractive mode; an
interactive cancellation or unsuccessful load returns False.
```

### LammpsPostShell.do_load

- Docstring or bare string at line 657:

```text
Load dump|log|data|input|manifest <path> atomically per source.

Dump options: --max N, --stride N, --lite, --all-columns, --cache-mb N.
A manifest explicitly adds species groups/provenance; unresolved group
IDs remain pending until typed sources arrive. No sidecar is discovered
automatically. Comma-separated loads commit one source at a time.
A failing source (for example dump ITEM: UNITS that contradict the
input's `units`) restores the state from before that source.
```

- Comment at lines 673 to 677, before `s.ff_info = dict(s.ff_info, atom_types=dict(s.atom_types))`:

```text
Stage mutable publication dictionaries separately from the old state.
This is not a deep copy of readers, frame stores or callback closures.
set_transform below mutates the shared frame store, which a rollback
does not undo; that is safe because it re-applies the store's own
transform and only clears parsed frames, which re-parse on demand.
```

- Comment at lines 704 to 705, before `s.dump_frames.set_transform(s.dump_frames._store.transform)`:

```text
Frames parsed for load-time inspection must be checked again
under the committed identity map before numerical analysis.
```

### LammpsPostShell._load_source

- Comment at line 717, before `if len(parts) == 1 and os.path.exists(parts[0]):`:

```text
── Auto-detect type from extension if only a path is given ──
```

- Comment at line 735, before `if len(parts) < 1:`:

```text
Ask for file type if missing
```

- Comment at line 749, before `if len(parts) < 2:`:

```text
Ask for file path if missing
```

- Comment at line 760, before `max_frames = None`:

```text
Parse optional args
```

- Comment at line 830, on `]`:

```text
parse the last frame now so a truncated dump fails at load
```

- Comment at lines 837 to 839, before `if (`:

```text
If the dump has 'element' column but no 'type' column,
synthesize a numeric 'type' column from element labels.
This ensures all analysis functions can use col_idx['type'].
```

- Comment at lines 846 to 851, before `elem_to_type = None`:

```text
Prefer the canonical element -> type numbering of whichever force
field owns these elements. Numbering them alphabetically instead
only works when every element is present in frame 0: a spin-
equilibration run that starts fully polarized has no 'Fe' yet, so
Mn and O would be numbered 1 and 2, and O (really type 3) would be
read as Fe_down by every type-based analysis.
```

- Comment at line 854, on `None`:

```text
full mapping, so elements absent from frame 0 still resolve
```

- Comment at line 856, before `explicit_generic = (self.state.input_config or {}).get(`:

```text
An explicit generic pair style gets no Fe-O preset numbering.
```

- Comment at line 907, before `ff_info = detect_forcefield(columns, col_idx, frames, warn=False)`:

```text
Auto-detect force field
```

- Comment at lines 918 to 919, before `self.state._dump_units = reader.units`:

```text
Explicit 'ITEM: UNITS' evidence; a conflict with explicit input
units raises in _publish_metadata and rolls the load back.
```

- Comment at lines 922 to 923, before `self._publish_metadata()`:

```text
Resolve metadata (input evidence, else the labelled heuristic)
before species so the family decides which presets may apply.
```

- Comment at lines 926 to 927, before `if self.state.input_config:`:

```text
Authoritative species must precede surface detection in both
load orders, not merely overwrite labels after deriving geometry.
```

- Comment at lines 1022 to 1023, before `progress_msg(f"Loading log: {fpath} ...")`:

```text
Keep log-owned unit/time provenance in log_data: a separately
loaded trajectory may describe an entirely different run.
```

- Comment at lines 1051 to 1052, before `progress_msg(f"Loading data file: {fpath} ...")`:

```text
Static structure mass belongs to this file's counts and Masses;
incomplete masses must not leave an old total available.
```

- Comment at line 1072, before `if masses and len(atoms) > 0:`:

```text
Compute total system mass from type counts and masses
```

- Comment at lines 1094 to 1095, before `progress_msg(f"Loading input: {fpath} ...")`:

```text
Re-seed from the current dump/defaults before overlaying the new
input, preventing metadata from an older input from leaking in.
```

- Comment at line 1103, before `progress_msg(f"Units: {C.info(config.get('units') or 'unknown')}")`:

```text
Report extracted configuration
```

- Comment at line 1140, before `self._apply_input_config()`:

```text
Apply input config to override/enhance ff_info if dump is loaded
```

- Comment at line 1158, before `self._suggest_output_dir(fpath)`:

```text
── After first load: suggest output directory ──
```

### LammpsPostShell._load_source.resolve_cell_pbc

- Docstring or bare string at line 813:

```text
Resolve unknown flags from the shell's current input on each read.

The raw index retains source-owned PBC. Shared frame-store
invalidation makes existing slices reapply this callback
after managed input changes instead of caching its old mask.
```

### LammpsPostShell._load_source.add_type_column

- Docstring or bare string at line 874:

```text
Attach numeric types lazily, rejecting unmapped later species.

Capture the load-time lookup so each subsequently parsed
frame follows the same identity convention as frame zero.
```

### LammpsPostShell._load_source.typed_frame

- Docstring or bare string at line 894:

```text
Compose cell resolution with stable synthetic identity adaptation.
```

### LammpsPostShell._load_source.validate_species_frame

- Docstring or bare string at line 938:

```text
Validate consumed identities while this reader owns the active dump.

A retained old view can still transform frames after replacement,
but must not publish its evidence into the replacement session.
During a load transaction, identities may expand before commit;
ordinary streaming expansion instead asks analysis to retry.
```

- Comment at line 956, before `s.species_map`:

```text
The accessor validates conflicts and updates the raw ledger.
```

### LammpsPostShell.complete_load

- Docstring or bare string at line 1172:

```text
Complete source kinds first, then filesystem paths for load arguments.
```

### LammpsPostShell.do_unload

- Docstring or bare string at line 1187:

```text
Unload dump|log|data|input|manifest|all with per-source validation.

Like comma-separated loads, all is a sequence of source transactions,
not a single rollback boundary around every requested removal.
```

- Comment at lines 1195 to 1196, before `self.state.manual_overrides = {}`:

```text
Each typed unload already expires the records; clear again so
'all' is unconditional even if the session shape changes.
```

- Comment at line 1228, before `s.dump_frames.set_transform(s.dump_frames._store.transform)`:

```text
Shared-store mutation survives rollback; safe as in do_load.
```

### LammpsPostShell._unload_source

- Docstring or bare string at line 1238:

```text
Unload one of dump|log|data|input|manifest and invalidate dependent
state (do_unload expands `all` into one call per loaded source).

Dump removal resets its geometry and manual surface flag, then restores
any still-loaded input metadata. Input removal instead re-detects from
the retained dump. Log/data removal leaves unrelated sources loaded;
plot recipes survive all branches as session preferences.
```

- Comment at lines 1263 to 1265, before `self.state.ff_info = {`:

```text
Mirrors SessionState().ff_info. forcefield, unit_system and dt_fs
are placeholders: _publish_metadata below overwrites them from the
remaining evidence.
```

### LammpsPostShell.complete_unload

- Docstring or bare string at line 1329:

```text
Complete unloadable source kinds, including the all-sources action.
```

### LammpsPostShell.do_info

- Docstring or bare string at line 1339:

```text
Display loaded-source inventory and current analysis/presentation settings.

Values summarize mutable session state; the displayed auto label is not
a complete provenance record for later input or manual overrides.
```

- Comment at line 1365, before `for index, line in enumerate(s.describe_metadata()):`:

```text
Evidence status/source for every metadata field, then manual overrides.
```

### LammpsPostShell.do_show

- Docstring or bare string at line 1453:

```text
Inspect thermo|columns|types|frames|box|composition|stages without caching.

Box dimensions come from dump frame zero, else from the loaded data
file's cell; composition defaults to the last
frame and reports individual type channels, not merged species groups.
Thermo statistics retain native log units; stage times are wall seconds.
```

### LammpsPostShell.complete_show

- Docstring or bare string at line 1593:

```text
Complete inspection subcommands rather than requiring loaded sources.
```

### LammpsPostShell._set_manual_dt

- Docstring or bare string at line 1600:

```text
Store a validated `set dt` override (fs) separately from source evidence.

Rejected before any state change when the resolved units are known and
unsupported (e.g. lj): no conversion is invented for them. A value that
differs from resolved evidence is accepted with a warning; the record
shows as manual in status and expires on typed source changes.
```

- Comment at lines 1633 to 1634, before `s.manual_overrides = previous`:

```text
Same rollback as `set forcefield`: a failed publication must not
leave an override recorded against stale published values.
```

- Comment at lines 1639 to 1640, before `s.clear_cache()`:

```text
run_metadata holds evidence only, so it needs no invalidation here;
only cached time-dependent results change with the timestep.
```

### LammpsPostShell._set_manual_forcefield

- Docstring or bare string at line 1645:

```text
Store a `set forcefield` override separately, rolling back if labels reject it.

The family decides which preset labels apply, so species are rebuilt
under it; a validation failure restores the previous override record,
labels and published metadata before re-raising.
```

- Comment at lines 1666 to 1668, before `s._validate_species(s.atom_types, allow_pending=True)`:

```text
Legacy check: the new family must not contradict existing labels
or manifest unions. Labels are rebuilt only when generic is
entered or left, because only that changes which presets apply.
```

- Comment at lines 1673 to 1674, before `s.manual_overrides = previous`:

```text
Restore the exact earlier published values (not a recomputation),
so hand-set or legacy ff_info content survives a rejected change.
```

### LammpsPostShell.do_set

- Docstring or bare string at line 1690:

```text
Set a parameter. Configures analysis, output, and plot style settings.

Geometry/species/time edits invalidate numerical caches; style-only
edits affect subsequent rendering. Manual surface ownership survives
metadata refreshes until the dump is unloaded. Type labels are validated
as groups before publication, including repeated labels and ACE channels.

Usage:
    set output <dir>                    — Output directory for plots/exports
    set surface_z <float>               — Fe surface z-coordinate (Angstroms)
    set dt <float>                      — Override timestep (femtoseconds)
    set forcefield reaxff|ace|hdnnp|generic — Manual force-field override
    set types 1=Fe 2=O 3=Cr             — Override atom type name mapping
    set dpi <int>                       — Plot resolution (dots per inch)
    set normalize on|off                — Show ratios instead of raw counts
    set z_focus auto|off|<zlo> <zhi>    — Focus z-range for plots
    set pressure_unit bar|gpa           — Pressure display unit
    set mass <float>                    — Override total system mass (amu)
    set linewidth <float>               — Plot line width (default: 1.5)
    set markersize <float>              — Scatter plot marker size (default: 3)
    set fontsize <int>                  — Base font size for plots (default: 11)
    set grid on|off                     — Toggle grid lines on plots
    set grid_alpha <float>              — Grid transparency 0-1 (default: 0.3)
    set figsize <W> <H>|single_col|double_col|1.5col|slide16x9|slide4x3|a4|reset  — Figure size or preset
    set theme default|publication|presentation  — Plot theme preset
    set save_format png|pdf|svg|both    — Output file format
```

- Comment at line 1741, on `s.clear_cache()`:

```text
Penetration and OAR depend on surface_z
```

- Comment at line 1754, before `type_map = {}`:

```text
Parse "1=Fe 2=O 3=Cr" format from remaining arguments
```

- Comment at line 1764, on `species_type_sets(type_map, ff=s.ff)`:

```text
Validate before changing state.
```

- Comment at line 1810, before `lo = self._finite_value('z_focus lo', parts[1])`:

```text
Validate both bounds before publishing the window.
```

- Comment at line 1821, before `elif key == 'linewidth' or key == 'lw':`:

```text
── Plot style settings ──
```

- Comment at line 1853, before `presets = {`:

```text
Presets in inches. Journal widths converted from cm via / CM_PER_INCH.
```

- Comment at line 1858, on `'single_col': (8.3 / CM_PER_INCH, 6.0 / CM_PER_INCH),`:

```text
~3.27 x 2.36 in
```

- Comment at line 1862, on `),`:

```text
~6.73 x 3.15 in
```

- Comment at line 1863, on `'1.5col': (12.0 / CM_PER_INCH, 7.0 / CM_PER_INCH),`:

```text
~4.72 x 2.76 in
```

- Comment at line 1865, on `'none': None,`:

```text
accepted alias of 'reset'; help/usage list only 'reset'
```

- Comment at line 1882, before `width = self._finite_value('figsize width', parts[1], positive=True)`:

```text
Both sizes are validated before either is stored.
```

- Comment at line 1909, before `if s.theme == 'publication':`:

```text
Theme changes some settings to sensible defaults
```

### LammpsPostShell.complete_set

- Docstring or bare string at line 1951:

```text
Tab completion for the 'set' command — lists all configurable settings.
```

### LammpsPostShell._get_available_analyses

- Docstring or bare string at line 1977:

```text
Return a list of (name, description) tuples for analyses that are
applicable to the current session state (loaded data + force field).
Used by the interactive analyze prompt and tab completion.
```

- Comment at line 1985, before `if s.dump_frames:`:

```text
Dump-dependent analyses
```

- Comment at lines 2003 to 2005, before `available.append(('rdf', 'Radial distribution function'))`:

```text
Without a dump, offer a short list of ungated analyses; each
prompts to load a dump when run. `oar` and `penetration_trend`
are ungated too but are listed only once a dump is loaded.
```

- Comment at line 2012, before `available.append(('performance', 'Stage-wise wall time'))`:

```text
Log-dependent analyses
```

- Comment at line 2015, before `available.append(('structure', 'Final structure z-profile'))`:

```text
Data-dependent analyses
```

### LammpsPostShell.do_analyze

- Docstring or bare string at line 2022:

```text
Run an analysis. If no argument is provided, interactively shows
available analyses and prompts the user to choose one.

Usage:
    analyze                              — Interactive selection
    analyze <type> [options]             — Direct invocation
    analyze all                          — Run all applicable

Types: charge, charge_z, rdf, oar, or, penetration, penetration_trend,
       density, dissociation, spin, msd, performance, structure, all
```

- Comment at line 2036, before `if not parts:`:

```text
── Interactive mode: no arguments provided ──
```

- Comment at line 2041, before `cached = ''`:

```text
Mark analyses that are already cached
```

- Comment at line 2056, before `choice = choice.strip()`:

```text
Accept number or name
```

### LammpsPostShell._analyze_all

- Docstring or bare string at line 2120:

```text
Run all applicable analyses. If nothing at all is loaded, prompts
for a dump path. If surface_z is not set, auto-detects it (no prompt)
before the surface-dependent analyses, or skips them with a notice
when detection fails.

This remains an Fe-O convenience workflow: defaults include Fe-O RDF
and Fe MSD, not arbitrary user chemistry. Shared-pass failures clear
partial caches and propagate to onecmd; sequential failures propagate
immediately and may leave earlier successful analyses cached.
```

- Comment at line 2134, before `if (`:

```text
If nothing is loaded at all, prompt the user
```

- Comment at lines 2146 to 2151, before `shared = (`:

```text
A trajectory larger than the frame cache would be re-read from disk
by every analysis; run them concurrently over one shared read instead.
Needs surface_z up front: when neither the dump nor the input file
has boundary flags, the RDF z_pbc default depends on whether it was
known before the auto-detect below. The gate does not look at the
flags, so that case stays sequential even when they are present.
```

- Comment at lines 2160 to 2161, before `if s.has_charge:`:

```text
Zero-argument closures defer computation until the sequential or
shared runner executes them; _batch=True fixes prompt-free choices.
```

### LammpsPostShell._dump_jobs_after_rdf

- Docstring or bare string at line 2187:

```text
Remaining dump analyses of 'analyze all', in order, as callables.
Building the list runs the surface auto-detect, which must happen
after the RDF job when running sequentially.
```

- Comment at line 2199, before `jobs.append(lambda: self._analyze_oar([]))`:

```text
Defer all surface consumers so they see the plane resolved above.
```

- Comment at line 2204, before `jobs.append(`:

```text
Keep the skip notice in job order even with thread-local output.
```

- Comment at lines 2214 to 2215, before `jobs.append(lambda: self._density_one(None, 'all'))`:

```text
One job per profile, so each joins the shared read instead of
three profiles reading the trajectory one after another.
```

- Comment at line 2218, before `jobs.append(lambda n=name, t=type_id: self._density_one(t, n))`:

```text
Bind loop values now; late binding would repeat the last group.
```

- Comment at line 2221, before `jobs.append(lambda: self._analyze_density([], _batch=True))`:

```text
The unsplit job intentionally performs profiles one after another.
```

- Comment at line 2223, before `jobs.append(lambda: self._analyze_dissociation([]))`:

```text
These closures likewise delay whole-trajectory work until the runner.
```

- Comment at lines 2226 to 2227, before `mismatch = self._spin_channel_mismatch()`:

```text
'analyze all' runs optional analyses that apply; an explicit
'analyze spin' still fails. Skip visibly, like the surface skip.
```

### LammpsPostShell._run_jobs_shared

- Docstring or bare string at line 2237:

```text
Run analysis jobs in threads over one shared trajectory read.

Each job's output is buffered and printed afterwards in job order, so
the transcript reads the same as a sequential run.

Worker exceptions are collected rather than raised inside a thread.
After joining every worker, restore stdout, report failures, discard all
partial results and raise once so CLI failure accounting sees the error.
```

- Comment at lines 2278 to 2279, before `sys.stdout = saved`:

```text
Restore process-global stdout even if shared-pass setup or joining
fails, so later interactive commands are not left redirected.
```

### LammpsPostShell._run_jobs_shared.run

- Docstring or bare string at line 2256:

```text
Run one indexed job, retaining its transcript and exception for joining.
```

- Comment at lines 2261 to 2262, before `errors[i] = traceback.format_exc()`:

```text
The joining caller owns reporting and cache rollback; letting
this escape the thread would not fail the shell command.
```

### LammpsPostShell._density_species

- Docstring or bare string at line 2296:

```text
Resolve profile labels to type unions, preserving ACE group semantics.
```

### LammpsPostShell._density_one

- Docstring or bare string at line 2300:

```text
Cache one z-density profile for a type set, or all atoms when None.

Separate jobs let every species profile participate in a shared frame
pass; the requested label determines the density_<label> cache key.
```

### LammpsPostShell._analyze_charge

- Docstring or bare string at line 2331:

```text
Cache Fe-group charge/oxidized counts using the session fs step and e cutoff.
```

### LammpsPostShell._analyze_charge_z

- Docstring or bare string at line 2351:

```text
Compute z-direction charge distribution for a single frame.
Interactive: if no frame index is given and _batch=False, asks
the user to choose. In batch mode, defaults to the last frame.

Resolve all Fe and O type channels explicitly; charge_z holds only the
most recently selected frame, not a frame-indexed cache family.
```

- Comment at line 2367, on `frame_idx = -1`:

```text
Default to last frame in batch mode
```

### LammpsPostShell._analyze_rdf

- Docstring or bare string at line 2389:

```text
Compute RDF g(r) for a specified atom pair.
Interactive: if no pair is given and _batch=False, shows available
species and asks the user to choose. The frame-count prompt appears
only when no arguments at all are given; otherwise `--frames`
(default 20) applies. When _batch=True (called from _analyze_all),
uses defaults without prompting.

Species labels resolve to type sets, while the exact requested pair
remains the cache key and a separate display_label identifies grouped
or spin-resolved curves. The requested key is removed before validation
and computation so a failed retry cannot expose an older result.
```

- Comment at lines 2410 to 2412, before `pair_candidates = []`:

```text
Parse before computing; malformed flags must not become pair names or
silently select default types. Defer count validation until the target
cache key is known, so an invalid attempt cannot leave a stale curve.
```

- Comment at lines 2437 to 2439, before `unique_pairs = list(dict.fromkeys(pair_candidates))`:

```text
Continue scanning after bad options: a later explicit pair still
identifies which old curve must be invalidated. Never erase an
unrelated default curve, or guess between distinct requested pairs.
```

- Comment at line 2451, before `print(f"  Available species: {', '.join(species_names)}")`:

```text
Interactive: show available species and common pairs
```

- Comment at line 2464, on `pair_str = 'Fe-O'`:

```text
Default for batch mode
```

- Comment at line 2489, before `if not _batch and '--frames' not in ' '.join(opts) and not opts:`:

```text
Optionally ask for number of frames if not specified (skip in batch mode)
```

- Comment at lines 2506 to 2507, before `pbc, pbc_src = self._periodicity()`:

```text
Each periodic axis comes from the dump, input, or visible legacy
surface heuristic, in that order (see _periodicity).
```

- Comment at line 2530, before `if result['g'].max() > 0:`:

```text
Report peak position
```

### LammpsPostShell._analyze_oar

- Docstring or bare string at line 2540:

```text
Cache oxygen absorption relative to the current Angstrom surface plane.
```

### LammpsPostShell._analyze_or

- Docstring or bare string at line 2559:

```text
Cache the oxidized Fe-group fraction using the partial-charge threshold in e.
```

### LammpsPostShell._analyze_penetration

- Docstring or bare string at line 2578:

```text
Cache O z-extrema/counts against the current surface, with fs-derived time.
```

### LammpsPostShell._analyze_penetration_trend

- Docstring or bare string at line 2598:

```text
Cache smoothed surface-relative O trends and report their frame-window size.
```

### LammpsPostShell._analyze_density

- Docstring or bare string at line 2618:

```text
Compute z-direction density profile.
Interactive: if no --species flag is given and _batch=False,
asks whether to run for all species or a specific one.
In batch mode, defaults to all species.

'all' produces a combined profile plus one per resolved species group.
A specific request uses its original label in the density_<label> key;
invalid requests remove that key before failing rather than reuse it.
```

- Comment at line 2655, before `if species_name is None and not opts and not _batch:`:

```text
Interactive: ask whether to run for a specific species or all
```

- Comment at line 2667, before `if species_name is not None and species_name.lower() == 'all':`:

```text
Treat 'all' as no specific species (run all)
```

- Comment at line 2672, before `s.cache.pop(f'density_{species_name}', None)`:

```text
Single species requested
```

- Comment at line 2684, before `progress_msg("Computing density profiles for each species...")`:

```text
Auto-run for each species separately + all combined
```

### LammpsPostShell._analyze_dissociation

- Docstring or bare string at line 2703:

```text
Replace O2 tracking using resolved oxygen types and per-axis PBC provenance.
```

### LammpsPostShell._spin_channel_mismatch

- Docstring or bare string at line 2724:

```text
Describe why active species cannot use the spin kernel, or return None.

The kernel reads fixed canonical ACE type channels (Fe_up and Fe_down
slots). A manual override, input/data labels or groups that select other
types (or no such labels) would put those counts under wrong labels.
```

### LammpsPostShell._spin_channel_mismatch.fmt

- Docstring or bare string at line 2740:

```text
Render one selection for the diagnostic.
```

### LammpsPostShell._analyze_spin

- Docstring or bare string at line 2755:

```text
Cache ACE-specific type-channel spin evolution; reject other force fields.
```

- Comment at line 2763, before `s.cache.pop('spin', None)`:

```text
A failed or rejected retry must not leave an older spin curve plottable.
```

- Comment at line 2765, before `mismatch = self._spin_channel_mismatch()`:

```text
Refuse rather than relabel counts when the active map is not canonical.
```

### LammpsPostShell._analyze_msd

- Docstring or bare string at line 2806:

```text
Compute mean square displacement.
Interactive: if no --species flag is given and _batch=False,
shows available species and asks the user to choose.
In batch mode, defaults to 'Fe'.

Resolve the requested label to a type group for the ID-tracking kernel,
but retain the request in the msd_<label> key and attach a descriptive
display label separately. Unwrapping uses only resolved periodic axes.
Failed validation/computation must not leave that key's old curve.
```

- Comment at line 2840, before `if species_name is None and not opts and not _batch:`:

```text
Interactive: ask for species (skip in batch mode)
```

- Comment at lines 2852 to 2853, before `s.cache.pop(cache_key, None)`:

```text
Validate after invalidation, so neither an unknown label nor a failed
computation leaves an older curve available under the requested name.
```

- Comment at lines 2862 to 2864, before `pbc, pbc_src = self._periodicity()`:

```text
Orthogonal masks unwrap Cartesian axes; triclinic masks select lattice
vectors, whose image translations can couple Cartesian components.
In either case the kernel measures all three displacement components.
```

### LammpsPostShell._analyze_performance

- Docstring or bare string at line 2889:

```text
Cache stage wall-clock seconds from the log, not simulated trajectory time.
```

### LammpsPostShell._analyze_structure

- Docstring or bare string at line 2901:

```text
Cache static per-type structure statistics and the matching plotting atoms.

Prefer the loaded data file; otherwise adapt the final dump frame to
[id, type, x, y, z]. Missing dump IDs are synthesized only for this static
snapshot, not for atom-tracked time-series analyses.
```

- Comment at line 2910, before `if s.data_atoms is not None and len(s.data_atoms) > 0:`:

```text
Prefer data file if loaded; otherwise use last dump frame
```

- Comment at line 2920, before `id_col = (`:

```text
Build [id, type, x, y, z] array to match data file format
```

- Comment at line 2938, before `s._structure_atoms = atoms_array`:

```text
Also store for plot_structure
```

### LammpsPostShell.complete_analyze

- Docstring or bare string at line 2949:

```text
Suggest analysis names filtered by legacy force-field applicability.

Completion is advisory; actual handlers separately validate loaded
capabilities, which need not agree with a manually overridden FF label.
```

### LammpsPostShell._get_available_plots

- Docstring or bare string at line 2979:

```text
Return a list of (name, description, ready) tuples for plot types
applicable to the current session state.
'ready' is True if the required data is already cached or loaded.
Used by the interactive plot prompt.

This menu is a readiness hint, not a promise that every selected plot
will succeed: handlers still validate required sources and metadata.
```

- Comment at line 2991, before `available.append(`:

```text
Log-dependent plots
```

- Comment at line 3010, before `if s.dump_frames and s.has_charge:`:

```text
Dump-dependent plots: charge-related (ReaxFF only)
```

- Comment at line 3025, before `if s.dump_frames or any(k.startswith('rdf_') for k in s.cache):`:

```text
Dump-dependent plots: general
```

- Comment at line 3070, before `available.append(`:

```text
Log-dependent
```

- Comment at line 3075, before `if s.data_atoms is not None:`:

```text
Data-dependent
```

- Comment at line 3079, before `if s.dump_frames:`:

```text
Dump-dependent: snapshots
```

### LammpsPostShell.do_plot

- Docstring or bare string at line 3087:

```text
Generate a plot. If no argument is provided, interactively shows
available plot types and prompts the user to choose one.

Usage:
    plot                                 — Interactive selection
    plot <type> [options]                — Direct invocation
    plot all                            — Generate all applicable plots
    plot redo <type>                    — Regenerate using saved settings (no prompts)
    plot edit <type>                    — Show saved settings, modify, regenerate
    plot recipes                        — List all saved plot recipes
    plot save_defaults <type>           — Save recipe as session defaults

Types: thermo, thermostat, pressure, charge, charge_z, rdf, oar, or,
       penetration, penetration_trend, penetration_profile, density,
       dissociation, spin, msd, performance, structure, snapshot, all

Recipes are session-local settings, not frozen numerical results. Redo
suppresses prompts and reuses settings where the selected handler reads
them; it does not reload original sources or replay every global style.
Direct noninteractive selections may auto-analyze; plot-all intentionally
limits cache-dependent plots to available results.
```

- Comment at line 3112, before `if not (parts and parts[0] in ('recipes', 'save_defaults')):`:

```text
Direct cache-hit plot paths bypass _ensure_cache; check the source once here.
```

- Comment at line 3116, before `if parts and parts[0] == 'recipes':`:

```text
── plot recipes: show saved recipes ──
```

- Comment at line 3134, before `if len(parts) >= 2 and parts[0] == 'save_defaults':`:

```text
── plot save_defaults <type>: save recipe as session defaults ──
```

- Comment at lines 3136 to 3137, before `recipe_key, recipe = self._resolve_recipe_name(parts[1])`:

```text
Only the shared preference subset is promoted. Hidden provenance
fields and plot-specific options do not become global defaults.
```

- Comment at line 3155, before `if len(parts) >= 2 and parts[0] == 'redo':`:

```text
── plot redo <type>: regenerate with saved recipe ──
```

- Comment at lines 3157 to 3158, before `redo_type, recipe = self._resolve_recipe_name(parts[1])`:

```text
Rewrite the selection, not the saved data: downstream handlers
render current caches and selectively consult their recipe keys.
```

- Comment at line 3170, before `_edit_mode = False`:

```text
Fall through to normal dispatch with _batch=True (uses recipe defaults)
```

- Comment at line 3172, before `_edit_mode = False`:

```text
── plot edit <type>: edit saved recipe and regenerate ──
```

- Comment at line 3187, before `if not parts:`:

```text
── Interactive mode: no arguments provided ──
```

- Comment at line 3230, before `if what in (`:

```text
── Confirm output directory before plotting ──
```

- Comment at lines 3291 to 3292, before `current = s.output_dir or './lammps-post_output'`:

```text
Shows current path and lets user change it (Enter to keep).
Only prompt if stdin is interactive (skip in batch/one-shot mode).
```

- Comment at line 3306, before `s.apply_plot_style()`:

```text
Apply current plot style settings before generating any plots
```

- Comment at line 3314, before `is_redo = (`:

```text
Determine mode: redo (silent with saved recipe) or edit (interactive with saved defaults)
```

- Comment at lines 3320 to 3322, before `if self._no_prompt and what in ('rdf', 'density', 'msd'):`:

```text
A direct noninteractive request must never silently skip because
no analysis has been cached yet. Plot-all still skips inapplicable
data, but a requested plot either computes its data or fails.
```

### LammpsPostShell._iplot_common_opts

- Docstring or bare string at line 3340:

```text
Ask common plot options shared by most plot types.
Returns dict with: normalize, z_focus, lw, figsize.
Returns None if user cancels.

If a previous recipe exists for this plot_name, uses those values
as defaults. In edit_mode, shows the saved settings and only asks
for changes.

Recipe keys normalize spaces/hyphens to underscores. z_focus is in
Angstrom and figsize in inches; the actual line-width key is ``lw``.
Invalid optional numeric edits retain their previous values; the
z-focus range is parsed by `_parse_z_range` and a malformed answer
prints a warning before keeping the current crop. Saving
these preferences does not invalidate any numerical analysis cache.
Nonspatial time curves neither compute nor offer a z-focus selection.
```

- Comment at line 3360, before `prev = s.plot_recipes.get(recipe_key, {})`:

```text
Load previous recipe as defaults if available
```

- Comment at line 3381, before `cur = 'ON' if opts['normalize'] else 'OFF'`:

```text
Normalize
```

- Comment at lines 3406 to 3407, before `print(C.warn(f"  {exc}; keeping the current z-focus"))`:

```text
Optional display edits retain the existing crop on malformed
input (this is not scientific-data validation), but say so.
```

- Comment at line 3410, before `ans = self._ask("Line width", str(opts['lw']))`:

```text
Line width
```

- Comment at line 3419, before `s.plot_recipes[recipe_key] = opts.copy()`:

```text
Save recipe
```

### LammpsPostShell._resolve_recipe_name

- Docstring or bare string at line 3458:

```text
Map a typed plot or stored recipe name to (dispatch name, recipe).

Accepts the dispatch name ('charge') or a stored key
('charge_evolution'). Returns (dispatch_name, recipe_dict), or
(dispatch_name, None) when nothing is saved. Unknown names pass through
unchanged so the dispatcher can reject them.
```

### LammpsPostShell._save_recipe

- Docstring or bare string at line 3479:

```text
Merge options into a normalized recipe and record hidden output metadata.

_output_dir/_dpi document the last save but are not automatically replayed
into global settings. Recipes may hold in-memory reference RDF arrays
(`rdf` stores `_ref_rdfs` as `{cache_key: [reference dicts] | None}` or
None); they are not a serialized or source-independent reproducibility
record.
```

- Comment at line 3492, before `recipe['_output_dir'] = s.output_dir`:

```text
Always save output_dir and dpi used
```

### LammpsPostShell._ensure_cache

- Docstring or bare string at line 3498:

```text
Check a result family, optionally run its analyzer, then report key presence.

Exact keys or '<key>_' prefixes count as available, even if their value
is None; the renderer owns result usability. _ask_yn's default permits
noninteractive computation, and signature inspection avoids passing an
unsupported _batch argument. Analyzer errors propagate to onecmd.
```

- Comment at line 3506, before `s.verify_trajectory_source()`:

```text
Key presence alone must not make a result current: verify the source.
```

- Comment at line 3521, before `if any(k.startswith(f'{key}_') for k in s.cache):`:

```text
Check prefix-style keys (rdf_, density_, msd_)
```

- Comment at line 3527, before `import inspect`:

```text
Only pass _batch if the analyzer accepts it
```

### LammpsPostShell._thermo_plot_metadata

- Docstring or bare string at line 3539:

```text
Return (native unit-system name, timestep in fs) for thermo rendering.

Prefer log-owned units/time, then explicit input metadata. Conflicting
explicit log/input values raise; trajectory/session fallbacks warn
because independently loaded files need not describe the same run.
Missing units without either explicit input or a trajectory raise.
```

- Comment at lines 3548 to 3549, before `md, _ = s.effective_metadata()`:

```text
Resolve fresh: programmatic input_config changes need not have been
published, and this consumer must see the explicit evidence itself.
```

- Comment at line 3555, before `origin = (`:

```text
Explicit units come from the input or from a dump 'ITEM: UNITS'.
```

- Comment at line 3579, before `raise ValueError(`:

```text
Explicit input metadata without `units`: do not fall back to metal.
```

- Comment at lines 3621 to 3625, before `if 'dt' in s.manual_overrides:`:

```text
Precedence without a log-declared dt: a manual `set dt` override
(explicit user intent for this session, already warned about when
it differs from evidence), then the explicit input, then the
session value. A log that declares its own dt keeps it: it is
evidence about that log, which an override must not rewrite.
```

### LammpsPostShell._iplot_thermo

- Docstring or bare string at line 3640:

```text
Render native-log thermo with resolved time/units and optional mass density.

Session pressure units and mass in amu are display inputs, not inferred
log provenance; no per-plot prompts or common recipe options are used.
```

### LammpsPostShell._iplot_thermostat

- Docstring or bare string at line 3663:

```text
Render temperature/pressure QC on paired axes using log-owned time/units.

The pressure-unit preference is recorded, while current session style
and figure size remain the rendering inputs even for redo.
```

### LammpsPostShell._iplot_pressure

- Docstring or bare string at line 3685:

```text
Render pressure/stress, optionally correcting a user-selected slab volume.

The slab interval is in Angstrom and comes from a prompt or saved recipe.
Prefer log Lz; supplement missing heights only when dump and thermo steps
uniquely match. Never substitute the final box for an entire history.
The plotting layer owns validation of correction geometry and native
pressure conversion; absent stress components permit a scalar plot.
```

- Comment at line 3698, before `d = s.log_data`:

```text
Check if stress tensor components are available
```

- Comment at lines 3702 to 3703, before `if _optional:`:

```text
Nothing to draw. A direct request fails (REV-UI-3); `plot all`
(_optional) skips this plot deliberately and says so.
```

- Comment at line 3724, before `slab_z = None`:

```text
Ask about slab z-range if not in batch mode
```

- Comment at lines 3733 to 3734, before `default = _fmt_z_range(0, s.surface_z)`:

```text
Suggest slab range based on detected surface; a surface at or
below z = 0 gives no valid 0..surface slab, so offer bulk.
```

- Comment at lines 3752 to 3753, before `heights = {`:

```text
Never apply the last structure's height to an unrelated thermo
history. Only supplement missing lengths at matching timesteps.
```

### LammpsPostShell._iplot_charge

- Docstring or bare string at line 3786:

```text
Render Fe charge evolution, optionally replacing counts with fractions.

Ensure analysis exists first. Batch/redo reads charge_evolution recipe
normalization/line width; interactive options are stored under that key.
```

### LammpsPostShell._iplot_charge_z

- Docstring or bare string at line 3807:

```text
Render the cached single-frame charge profile with an Angstrom z focus.

Batch/redo reuses charge_z_distribution preferences when available;
choosing display options does not change the analyzed frame.
```

### LammpsPostShell._rdf_reference_pair

- Docstring or bare string at line 3830:

```text
Element pair a cached RDF curve is compared against, or None.

Reads the curve's display label (resolved species names), then its
requested label, then the cache key itself (legacy ``rdf_X_Y`` keys
join the pair with an underscore). A pair is accepted only when the
text splits into exactly two non-empty names. There is no default
pair: a curve whose pair cannot be read gets no reference overlay
(REV-PLOT-1: every curve was compared against Fe-O before).
```

### LammpsPostShell._rdf_recipe_references

- Docstring or bare string at line 3854:

```text
Reference curves a saved RDF recipe holds for one cache key, or None.

`_ref_rdfs` maps each cache key to the references computed for that
curve's own pair. Any other shape cannot be attributed to a curve and
yields no overlay rather than a wrong-pair one.
```

### LammpsPostShell._iplot_rdf

- Docstring or bare string at line 3868:

```text
Render requested/cached RDF pairs and optionally overlay crystal references.

An explicit pair targets its exact requested cache label and can trigger
analysis. Otherwise interactive selection chooses cached curves and
built-in/CIF references, computed per curve for that curve's own pair
(`_rdf_reference_pair`); batch renders all cached pairs using the
per-key reference arrays stored in the recipe. Those arrays are reused,
not recomputed on redo.
```

- Comment at line 3880, before `pair_str = opts[0] if opts else None`:

```text
If a pair is specified via command args, use it directly
```

- Comment at line 3899, before `if not rdf_keys:`:

```text
No cached data at all — run analysis first or skip in batch
```

- Comment at line 3910, before `recipe = s.plot_recipes.get('rdf', {})`:

```text
Use the saved recipe's per-key reference overlays
```

- Comment at line 3930, before `print(f"\n  {C.bold('Cached RDF pairs:')}")`:

```text
Interactive: show available pairs and let user pick
```

- Comment at lines 3955 to 3957, before `ref_by_key = None`:

```text
── Ask about reference RDF overlays ──
Each selected curve is compared against references computed for its
own pair; one phase/CIF selection serves every curve it contains.
```

- Comment at line 3981, before `for k in selected:`:

```text
Generate plots
```

### LammpsPostShell._rdf_select_references

- Docstring or bare string at line 3993:

```text
Prompt for reference phases once and compute them per cached curve.

`pairs` maps cache keys to their element pair (or None); `distinct`
lists the readable pairs in selection order. Built-in phases are
offered when they contain at least one of those pairs and are tagged
with the pairs they serve; a CIF is offered for every pair. Returns a
dict mapping each cache key to its reference list (None when a curve
has no reference), or None when nothing could be computed. A CIF that
parse_cif rejects (ValueError) aborts the command; a None return from
parse_cif only warns.
```

- Comment at line 4017, before `builtin = sorted(`:

```text
Menu order follows the phase database, not the curve selection order.
```

- Comment at line 4041, before `sources = []`:

```text
(source, pairs it serves or None for any pair)
```

- Comment at line 4065, on `computed = {}`:

```text
(source index, pair) -> reference or None; curves sharing a pair share the work
```

### LammpsPostShell._iplot_or

- Docstring or bare string at line 4118:

```text
Render the charge-threshold Fe oxidation fraction after ensuring its cache.

Only interactive mode asks for line width; invalid input retains the
session width, and this handler does not save a dedicated recipe.
```

### LammpsPostShell._iplot_penetration_profile

- Docstring or bare string at line 4173:

```text
Lazily cache atom-resolved O profiling and generate its five plot views.

Oxygen/Fe groups and the fs timestep belong to the analysis; z_focus
only crops rendering. No-O results are reported without caching None,
and neither batch nor interactive calls ask additional plot questions.
```

- Comment at line 4185, before `if 'penetration_profile' not in s.cache:`:

```text
Run analysis if not cached
```

### LammpsPostShell._iplot_density

- Docstring or bare string at line 4216:

```text
Overlay cached species-group density profiles with an Angstrom z crop.

Interactive mode can run missing analyses and select profile subsets;
batch skips an empty family and otherwise overlays every cached profile.
Selection/crop choices here are not persisted as a dedicated recipe.
```

- Comment at line 4227, on `return`:

```text
Skip silently in batch mode
```

- Comment at line 4245, before `print(f"\n  {C.bold('Cached density profiles:')}")`:

```text
Interactive: show cached species, let user pick
```

- Comment at line 4270, before `zf = s.compute_z_focus()`:

```text
z_focus
```

### LammpsPostShell._iplot_msd

- Docstring or bare string at line 4321:

```text
Render a requested species-group MSD or select among cached MSD curves.

Exact requested labels select cache keys; display labels live in result
metadata. An explicit missing selection can auto-analyze, whereas an
empty family in the batch helper is skipped. No recipe is saved here.
```

- Comment at line 4330, before `sp = opts[0] if opts else None`:

```text
Explicit species from command args
```

- Comment at line 4351, on `return`:

```text
Skip silently in batch mode
```

- Comment at line 4369, before `print(f"\n  {C.bold('Cached MSD species:')}")`:

```text
Interactive: show cached species
```

### LammpsPostShell._iplot_performance

- Docstring or bare string at line 4404:

```text
Render cached stage wall-time shares, computing log analysis if consented.
```

### LammpsPostShell._plot_species

- Docstring or bare string at line 4413:

```text
Return the session species snapshot for plot highlighting, or None.

Structure/snapshot plots resolve Fe and O from this snapshot (preset
spin unions, user groups) instead of label substrings. If the map
cannot be built, the plot falls back to exact preset labels after a
visible notice rather than failing.
```

### LammpsPostShell._iplot_structure

- Docstring or bare string at line 4431:

```text
Render structure atoms from analysis, then data file, then final dump.

Cache invalidation clears the adapted structure array to prevent stale
source reuse. Interactive mode can change the Angstrom z crop; batch
uses computed focus and the global figure-size override.
```

- Comment at line 4439, before `atoms = getattr(s, '_structure_atoms', None)`:

```text
Prefer _structure_atoms if analyze structure was run; else data_atoms; else last dump
```

- Comment at line 4444, before `if s.dump_frames and s.dump_col_idx:`:

```text
Try last dump frame
```

### LammpsPostShell._iplot_snapshot

- Docstring or bare string at line 4489:

```text
Render z-x atom snapshots from explicit indices or representative frames.

Explicit arguments must parse as integers. Interactive input filters
indices to the trajectory and falls back on representative frames for
invalid numbers; the z-focus crop is a display-only Angstrom interval.
```

- Comment at line 4500, before `if opts:`:

```text
Explicit indices from command args
```

- Comment at line 4550, before `zf = s.compute_z_focus()`:

```text
z_focus
```

### LammpsPostShell._plot_all

- Docstring or bare string at line 4576:

```text
Render available log/structure/snapshot data and cached analysis families.

_batch=True suppresses plot-option prompts, but this is not analyze-all:
absent RDF/density/MSD caches are skipped. Multi-key families are rendered
once per family below rather than once for each cache entry.
```

- Comment at line 4593, before `self._iplot_thermo([], _batch=True)`:

```text
Log-dependent
```

- Comment at line 4598, before `for key in list(s.cache.keys()):`:

```text
Cache-dependent: iterate over all cached analysis results
```

- Comment at line 4621, before `self._iplot_rdf([], _batch=True)`:

```text
Multi-key types: RDF, density, MSD
```

- Comment at line 4626, before `self._iplot_structure([], _batch=True)`:

```text
Structure (cached analysis atoms, else data file, else final dump frame)
```

- Comment at line 4629, before `if s.dump_frames:`:

```text
Snapshots
```

### LammpsPostShell.complete_plot

- Docstring or bare string at line 4636:

```text
Suggest legacy plot names; actual dispatch owns capability validation.
```

### LammpsPostShell.do_export

- Docstring or bare string at line 4662:

```text
Dispatch export csv|latex <analysis> [filename] | export summary [filename].

Preserve cache-key case for grouped/spin labels. Every explicit export
request either writes its file or raises, so batch and one-shot runs
exit nonzero instead of reporting success without an artifact
(REV-UI-3). Checks run before any directory or file is created.
```

- Comment at line 4682, before `self._export_summary(parts[1] if len(parts) > 1 else None)`:

```text
As in the help text: an optional filename, used as given.
```

- Comment at line 4687, on `what = parts[1]`:

```text
keep original case for cache key matching
```

### LammpsPostShell._require_pandas

- Docstring or bare string at line 4697:

```text
Raise when the pandas-based tabular export is unavailable.
```

### LammpsPostShell._export_columns

- Docstring or bare string at line 4706:

```text
Return the 1-D array columns of a cached result, or raise if there are none.
```

### LammpsPostShell._export_csv

- Docstring or bare string at line 4715:

```text
Export one cached result's 1-D arrays through pandas, without an index.

Prefer an exact cache key, otherwise the first insertion-order prefix
match; this is not a multi-result export or an ambiguity resolver. Only
1-D ndarray fields are included, so scalars/metadata/nested arrays are
omitted and unequal column lengths may raise from pandas. Explicit
filenames are used as given; defaults live under output_dir.
```

- Comment at line 4726, before `data = s.cache.get(what)`:

```text
Find data
```

- Comment at line 4729, before `matches = [k for k in s.cache if k.startswith(what)]`:

```text
Check partial matches
```

- Comment at lines 4738 to 4739, before `import pandas as pd`:

```text
Do not flatten atom histories or nested results: their axes cannot be
represented safely as columns without an analysis-specific schema.
```

- Comment at lines 4743 to 4744, before `text = ''.join(f'# {line}\n' for line in self._export_lines(what, data))`:

```text
Build the complete text before touching the filesystem, so a failure
cannot leave an empty directory or a truncated file behind.
```

### LammpsPostShell._export_latex

- Docstring or bare string at line 4816:

```text
Write exact-key cached 1-D arrays as a four-decimal pandas LaTeX table.

Unlike CSV, no prefix lookup is attempted. Metadata/scalars and nested
arrays are omitted; columns must have compatible lengths. Missing
pandas, missing data or no exportable columns raise before any write.
```

- Comment at line 4834, before `text = ''.join(f'% {line}\n' for line in self._export_lines(what, data))`:

```text
Complete text first; only then create the directory and the file.
```

### LammpsPostShell._export_summary

- Docstring or bare string at line 4846:

```text
Write session metadata and numeric cache summaries, not full raw results.

``fname`` is used as given; None selects output_dir/summary.txt (the
help text's `export summary [filename]`). Before REV-UI-3 a name not
ending in .txt was silently replaced by the default. Array
min/max/mean reductions assume nonempty numeric data; unsupported
cache layouts are not normalized here.
```

- Comment at lines 4901 to 4903, before `os.makedirs(s.output_dir, exist_ok=True)`:

```text
Built in full above; only now create the output directory, as before
REV-UI-3, whatever name was given (a name inside output_dir must work
on a fresh session). Other parent directories are not created.
```

### LammpsPostShell.complete_export

- Docstring or bare string at line 4911:

```text
Complete export formats, case-sensitive cache keys, then output paths.
```

### LammpsPostShell.do_files

- Docstring or bare string at line 4922:

```text
List files [path] [pattern], or expand a glob when path is not a directory.

Sizes use decimal B/KB/MB/GB display units; this command only inspects
files and does not load them into session state.
```

- Comment at line 4932, before `matches = sorted(globmod.glob(arg or '*'))`:

```text
Treat as glob pattern
```

### LammpsPostShell.do_find

- Docstring or bare string at line 4957:

```text
Search for LAMMPS files recursively.

Deduplicate by absolute path, group by filename conventions and offer
interactive loading. The conservative load-all gate avoids obvious
competing runs but cannot prove that files share run provenance. This
handler still reaches a required _ask when matches exist, so calling it
with noninteractive mode does not provide an automatic load selection.

Usage:
    find                    — Search for all dump/log/data files from cwd
    find <directory>        — Search in a specific directory
    find dump               — Search for dump/lammpstrj files only
    find log                — Search for log files only
    find data               — Search for data files only
    find <glob_pattern>     — Custom glob pattern (e.g. "*.xyz")
```

- Comment at line 4976, before `presets = {`:

```text
Predefined patterns for common LAMMPS file types
```

- Comment at line 4994, before `if not patterns:`:

```text
Default: search all types
```

- Comment at line 4999, before `found = {}`:

```text
Collect and deduplicate results
```

- Comment at line 5008, before `raise ValueError('find: no LAMMPS files found')`:

```text
Explicit --find request: automation must see "no match" as failure.
```

- Comment at line 5012, before `groups = {'dump': [], 'log': [], 'data': [], 'other': []}`:

```text
Group by type
```

- Comment at lines 5051 to 5052, before `parent_dirs = set(os.path.dirname(os.path.abspath(f)) for f in results)`:

```text
── Check if "load all" is safe ──
Count unique parent directories of found files
```

- Comment at line 5057, on `total = len(results) - len(groups['other'])`:

```text
exclude 'other'
```

- Comment at line 5061, on `and total <= 5`:

```text
not too many files
```

- Comment at line 5063, on `and n_log <= 1`:

```text
at most one of each type
```

- Comment at line 5065, on `and len(parent_dirs) <= 3`:

```text
not scattered across many dirs
```

- Comment at line 5068, before `print()`:

```text
Offer to load
```

- Comment at line 5102, before `for ftype in ['dump', 'log', 'data']:`:

```text
Load all: one of each type (skip 'other')
```

- Comment at line 5108, before `nums = []`:

```text
Parse comma/space-separated numbers
```

### LammpsPostShell.complete_find

- Docstring or bare string at line 5121:

```text
Tab completion for find — file types and directories.
```

- Comment at line 5123, before `dirs = [d + '/' for d in globmod.glob(text + '*') if os.path.isdir(d)]`:

```text
Also complete directory names
```

### LammpsPostShell.do_pwd

- Docstring or bare string at line 5128:

```text
Print the process working directory used to resolve relative paths.
```

### LammpsPostShell.do_ls

- Docstring or bare string at line 5132:

```text
Provide the ls alias using the same path/glob rules as files.
```

### LammpsPostShell.do_cd

- Docstring or bare string at line 5136:

```text
Change the process working directory, defaulting to the user's home.

Existing relative source/output paths are not rebased. Missing paths
are reported locally; other chdir errors propagate to command handling.
```

### LammpsPostShell.do_clear

- Docstring or bare string at line 5152:

```text
Request platform terminal clearing without modifying session results.
```

### LammpsPostShell.do_quit

- Docstring or bare string at line 5156:

```text
Set the hosted-shell quit destination and return cmd.Cmd's stop signal.

A truthy return means stop, not failure; batch exit status is derived
separately from accumulated command_failures.
```

### LammpsPostShell.do_EOF

- Docstring or bare string at line 5169:

```text
Translate Ctrl+D/EOF to the same hosted quit transition as quit.
```

### LammpsPostShell.do_help

- Docstring or bare string at line 5176:

```text
Show command docstrings for a topic, or legacy plus hosted command help.
```

### LammpsPostShell._complete_path

- Docstring or bare string at line 5273:

```text
Return prefix-matching paths with trailing slashes for directories.

An unreadable parent yields no suggestions rather than interrupting the
command line; completion does not open or validate candidate data files.
```

### LammpsPostShell.default

- Docstring or bare string at line 5297:

```text
Raise for an unknown command so onecmd records a visible batch failure.
```

### LammpsPostShell.emptyline

- Docstring or bare string at line 5303:

```text
Ignore blank input instead of cmd.Cmd's default replay of the last command.
```

## lammps_post/state.py (now lammpkeeper/post/state.py)

### module level

- Docstring or bare string at line 1:

```text
═══════════════════════════════════════════════════════════════
Section 5: Session State
═══════════════════════════════════════════════════════════════
Central data store for the interactive session. Holds:
  - Loaded file data (dump frames, log data, data file atoms)
  - Auto-detected force field properties
  - User-configurable analysis/plot parameters
  - Cached analysis results (to avoid recomputation)

Design philosophy:
  - All loaded data is stored here (not in the shell class)
  - Numerical kernels receive source data and parameters; the shell stores results
  - Managed source/metadata edits invalidate caches; direct legacy mutation may not
  - Settings have sensible defaults that can be overridden via 'set' commands
═══════════════════════════════════════════════════════════════
```

### SessionState

- Docstring or bare string at line 29:

```text
Own raw inputs, mutable metadata, display settings and derived results.

The shell owns atomic load/unload transitions. Raw typed identities are
retained separately for input, data and consumed dump frames; inferred
force-field metadata and legacy mutable ``ff_info`` remain compatibility
views. Log-specific units stay attached to their own thermo source.

Design philosophy:
- All loaded data is stored here (not in the shell class)
- Numerical kernels do not own session transitions or result publication
- Managed source/metadata edits clear caches; arbitrary legacy edits may not
- Settings have sensible defaults that can be overridden via 'set' commands
```

- Comment at line 153, before `@property`:

```text
── Convenience properties for frequently accessed ff_info fields ──
```

### SessionState.__init__

- Docstring or bare string at line 45:

```text
Start an unloaded session with legacy Fe-O and plotting defaults.
```

- Comment at lines 46 to 47, before `self.dump_path = None  # Path to the loaded dump/lammpstrj file`:

```text
── Loaded raw data ──
These are populated by do_load() and cleared by do_unload().
```

- Comment at line 48, on `self.dump_path = None`:

```text
Path to the loaded dump/lammpstrj file
```

- Comment at line 49, on `self.dump_frames = None`:

```text
LazyFrames sequence of parsed frame dictionaries
```

- Comment at line 50, on `self.dump_columns = None`:

```text
list[str]: numeric column names
```

- Comment at line 51, on `self.dump_col_idx = None`:

```text
dict[str, int]: column name -> array index
```

- Comment at line 53, on `self.log_path = None`:

```text
Path to the loaded LAMMPS log file
```

- Comment at line 54, on `self.log_data = None`:

```text
dict: parsed thermodynamic data
```

- Comment at line 56, on `self.data_path = None`:

```text
Path to the loaded LAMMPS data file
```

- Comment at line 57, on `self.data_atoms = None`:

```text
np.array (N, 5): [id, type, x, y, z]
```

- Comment at line 58, on `self.data_box = None`:

```text
np.array (3, 2): [[xlo, xhi], ...]
```

- Comment at line 59, on `self.data_cell = None`:

```text
Immutable physical cell; PBC may be unresolved
```

- Comment at line 60, on `self.data_masses = None`:

```text
dict[int, float]: type -> mass
```

- Comment at line 63, on `self.input_path = None`:

```text
Path to the loaded LAMMPS input (.in) file
```

- Comment at line 65, on `None`:

```text
dict from parse_input(): units, boundary, type_map, etc.
```

- Comment at line 69, before `self.species_sources = {}`:

```text
Raw identities remain source-owned, before preset display adaptation.
```

- Comment at line 72, on `self._dump_units = None`:

```text
DumpReader.units: 'ITEM: UNITS' style or None
```

- Comment at lines 78 to 79, before `self.run_metadata = None`:

```text
Evidence-only RunMetadata for the trajectory (ADR-0005), set by the
shell's metadata publication step; None until something is published.
```

- Comment at lines 81 to 83, before `self.manual_overrides = {}`:

```text
Manual `set dt` / `set forcefield` records, kept apart from source
evidence. Treated as immutable: replaced, never mutated, so a failed
load transaction can restore the old mapping by rebinding it.
```

- Comment at lines 86 to 88, before `self.ff_info = {`:

```text
── Auto-detected force field properties ──
Detection supplies initial values, not authoritative run metadata;
loading input or setting values may replace them afterwards.
```

- Comment at line 90, on `'forcefield': 'unknown',`:

```text
'reaxff', 'ace', 'hdnnp', 'generic' or 'unknown'
```

- Comment at line 91, on `'unit_system': 'metal',`:

```text
'real'/'metal'; None when the input declares other
```

- Comment at lines 92 to 93, before `'dt_fs': 1.0,  # Timestep in fs; None when unresolved (see dt_fs property)`:

```text
fields but not units and no dump heuristic
supplies one (ADR-0005)
```

- Comment at line 94, on `'dt_fs': 1.0,`:

```text
Timestep in fs; None when unresolved (see dt_fs property)
```

- Comment at line 95, on `'has_charge': False,`:

```text
True if 'q' column exists
```

- Comment at line 96, on `'has_velocity': False,`:

```text
True if 'vx','vy','vz' columns exist
```

- Comment at line 97, on `'has_element': False,`:

```text
True if 'element' column exists
```

- Comment at line 98, on `'atom_types': {},`:

```text
Type ID -> name mapping
```

- Comment at line 101, before `self.surface_z = None  # Fe surface z-coordinate (A), auto-detected or manual`:

```text
── User-settable analysis parameters ──
```

- Comment at line 102, on `self.surface_z = None`:

```text
Fe surface z-coordinate (A), auto-detected or manual
```

- Comment at lines 104 to 105, before `self.q_threshold = Q_OXIDIZED_E  # Charge threshold for "oxidized" Fe (e)`:

```text
Metadata changes may recompute an automatic plane but preserve a
manual one; unloading the dump deliberately resets both fields.
```

- Comment at line 106, on `self.q_threshold = Q_OXIDIZED_E`:

```text
Charge threshold for "oxidized" Fe (e)
```

- Comment at line 108, on `False`:

```text
If True, plots show ratios/fractions instead of raw counts
```

- Comment at line 110, on `self.z_focus = None`:

```text
(zlo, zhi) tuple or None for full z-range in plots
```

- Comment at lines 112 to 117, before `self.cache = {}`:

```text
── Cached analysis results ──
Keys are analysis names (e.g., 'charge', 'rdf_Fe-O', 'density_Fe').
Values are the dicts returned by analysis functions.
Keys retain requested species labels, which may denote type unions.
The shell clears results on load/unload and analysis-relevant edits;
presentation-only settings do not invalidate numerical results.
```

- Comment at line 120, before `self.total_mass_amu = (`:

```text
── Derived quantities ──
```

- Comment at line 122, on `None`:

```text
amu; data-file atom counts/masses or a manual override
```

- Comment at line 124, on `self.pressure_unit = 'bar'`:

```text
Pressure display unit: 'bar' or 'gpa'
```

- Comment at line 126, before `self.output_dir = (`:

```text
── Output and plot settings ──
```

- Comment at line 128, on `'./lammps-post_output'`:

```text
Directory for saved plots and exports
```

- Comment at line 130, on `self.dpi = 150`:

```text
Plot resolution (dots per inch)
```

- Comment at line 131, on `self.linewidth = 1.5`:

```text
Default line width for plot curves
```

- Comment at line 132, on `self.marker_size = 3`:

```text
Default scatter plot marker size
```

- Comment at line 133, on `self.font_size = 11`:

```text
Base font size for plot text
```

- Comment at line 134, on `self.grid = True`:

```text
Whether to show grid lines on plots
```

- Comment at line 135, on `self.grid_alpha = 0.3`:

```text
Grid line transparency (0=invisible, 1=opaque)
```

- Comment at line 136, on `self.fig_width = 12`:

```text
Default figure width in inches
```

- Comment at line 137, on `self.fig_height = 6`:

```text
Default figure height in inches
```

- Comment at line 139, on `None`:

```text
(w, h) tuple or None; overrides per-function defaults
```

- Comment at line 141, on `self.theme = 'default'`:

```text
Plot theme: 'default', 'publication', 'presentation'
```

- Comment at line 143, on `'png'`:

```text
Output format: 'png', 'pdf', 'svg', 'both' (PNG/PDF/SVG)
```

- Comment at lines 146 to 150, before `self.plot_recipes = {}`:

```text
── Plot recipes: saved settings per plot type for redo/edit ──
Keys are plot type names (e.g., 'rdf', 'density').
Values are dicts of the parameters used to generate the plot.
Recipes are session-local preferences, not cached scientific data or
durable run records; clear_cache() intentionally leaves them intact.
```

### SessionState.ff

- Docstring or bare string at line 157:

```text
Return the current force-field label, including explicit overrides.
```

### SessionState.dt_fs

- Docstring or bare string at line 162:

```text
Return the session timestep in fs, not the raw native LAMMPS time unit.

Raises ValueError when the timestep is unresolved (ADR-0005). Every
time-dependent consumer reads this property, so an unresolved value
cannot silently become a number; time-independent analyses never read
it. Use ``dt_fs_or_none`` for display.
```

### SessionState.dt_fs_or_none

- Docstring or bare string at line 185:

```text
Return the session timestep in fs, or None when unresolved (display only).
```

### SessionState.effective_metadata

- Comment at lines 245 to 246, before `pair = config.get('pair_style') or None`:

```text
Programmatic/legacy config dicts without a metadata record:
rebuild from the commands they do carry.
```

- Comment at line 258, on `none = RunMetadata.from_explicit('none')`:

```text
all-unresolved template
```

- Comment at line 332, before `dt_fs = MetadataField(`:

```text
The heuristic dt belongs to a unit guess the dump contradicts.
```

- Comment at lines 385 to 387, before `'unit_system': units.value,`:

```text
None when the input declares other fields but not units and
no dump heuristic supplies a guess: consumers must report
it, never assume metal (ADR-0005).
```

### SessionState.effective_metadata.session_default

- Docstring or bare string at line 266:

```text
Guessed field for the legacy no-trajectory session default.
```

### SessionState._legacy_timestep

- Docstring or bare string at line 398:

```text
Native timestep of a metadata-less config dict, honoring its legacy dt_fs key.
```

### SessionState.describe_metadata

- Docstring or bare string at line 411:

```text
Return status lines for each metadata field plus active manual overrides.
```

### SessionState.atom_types

- Docstring or bare string at line 429:

```text
Expose type-ID labels; repeated labels and spin channels form groups.
```

### SessionState.species_groups

- Docstring or bare string at line 434:

```text
Return manifest-owned unions without turning pending IDs into types.
```

### SessionState._combined_species

- Docstring or bare string at line 438:

```text
Merge input/data/dump identities, rejecting disagreements with provenance.

Earlier sources fill each slot first, but priority is not permission to
ignore a contradictory explicit label. User fallback fills only holes;
the temporary manual analysis override is applied separately.
```

### SessionState._preset_identities

- Docstring or bare string at line 467:

```text
Compare established matching proxy slots without rewriting raw evidence.
```

### SessionState._analysis_species

- Docstring or bare string at line 484:

```text
Adapt only established matching preset slots, preserving raw evidence.
```

- Comment at lines 487 to 489, before `ff = self.ff`:

```text
The effective label already carries explicit input evidence and any
manual override, so a generic/overridden family never reuses a stale
preset from the parsed input.
```

### SessionState._known_species_ids

- Docstring or bare string at line 513:

```text
Return declared or consumed raw numeric IDs, never inferred preset keys.
```

- Comment at lines 521 to 522, before `known.update(atom_types)`:

```text
Programmatic legacy maps without a heuristic reader are user
metadata, unlike synthesized element-only trajectory slots.
```

### SessionState._validate_species

- Docstring or bare string at line 533:

```text
Reject proven group conflicts; retain undetermined references as pending.
```

- Comment at lines 564 to 565, before `other_labels = (`:

```text
Unknown additions alone do not prove a redefinition. A known
excluded member or a differently labelled known extra does.
```

- Comment at lines 591 to 593, before `baseline.update(`:

```text
The constructor accepts explicit selections whose numeric IDs have
already been validated above. No fake chemical labels are needed for
raw numeric dump IDs whose species identity remains unspecified.
```

### SessionState.refresh_species

- Docstring or bare string at line 635:

```text
Rebuild managed labels from surviving raw sources and validate groups.
```

- Comment at lines 637 to 638, before `heuristic = (`:

```text
A generic force field gets no preset labels: the heuristic's Fe/O
atom_types are a domain guess, so only explicit labels may name types.
```

### SessionState._invalidate_species_geometry

- Docstring or bare string at line 655:

```text
Drop results and automatic geometry without recursively reading a frame.
```

### SessionState.species_display_name

- Docstring or bare string at line 662:

```text
Keep preset display names while supporting unions of unlabelled raw IDs.
```

### SessionState.species_map

- Docstring or bare string at line 675:

```text
Build a fresh selection snapshot, including mutable legacy metadata.

Access can publish newly consumed reader evidence and clear dependent
results/focus. This is not a side-effect-free property. List-backed
compatibility states are rescanned only when their recorded container
identity, length or column-map identity changes.
```

- Comment at lines 707 to 708, before `evidence = {}`:

```text
List-based legacy callers have no reader ledger. Inspect explicit
numeric evidence only; element-only synthetic types stay inferred.
```

### SessionState.has_charge

- Docstring or bare string at line 750:

```text
Whether the dump file contains per-atom charge data.
```

### SessionState.clear_cache

- Docstring or bare string at line 754:

```text
Drop numerical results and structure arrays, retaining plot recipes.
```

### SessionState.verify_trajectory_source

- Docstring or bare string at line 759:

```text
Refuse to publish cached results whose dump file changed or vanished.

The loaded reader keeps a stat snapshot (device, inode, size, mtime,
ctime); re-checking it costs one os.stat and never reads the file.
Sessions with no cache, no reader (in-memory frame lists) or an
unchanged source pass untouched. On a mismatch every cached result is
dropped (all families derive from the trajectory or from settings tied
to it) and ValueError asks for a reload, so nothing stale is written.
Log/data-derived results have no stored source snapshot and are out of
scope (REV-SESSION-3).
```

- Comment at line 779, before `self.clear_cache()`:

```text
OSError covers a deleted/unreadable source; same remedy as a rewrite.
```

### SessionState.input_pbc

- Docstring or bare string at line 789:

```text
Resolve only an explicitly parsed input boundary, never LAMMPS defaults.
```

### SessionState.pbc

- Docstring or bare string at line 807:

```text
Resolve lattice-vector PBC from dump, input, then orthogonal legacy fallback.

Unknown triclinic flags raise. The orthogonal fallback assumes periodic
x/y and nonperiodic z only when a surface is known; provenance is exposed
by shell._periodicity. Input-derived cells never own the source flags.
```

### SessionState.has_triclinic_dump

- Docstring or bare string at line 830:

```text
Inspect authoritative cells without interpreting physical bounds as AABBs.
```

- Comment at line 839, on `return False`:

```text
The legacy reader itself rejects retained tilted cells.
```

### SessionState.require_orthogonal

- Docstring or bare string at line 851:

```text
Reject unsupported slab/geometry interpretation, including manual planes.
```

### SessionState.apply_plot_style

- Docstring or bare string at line 863:

```text
Apply the current plot style settings to matplotlib rcParams.
Called before generating plots so that user-modified settings
(linewidth, font_size, grid, theme, save_format, etc.) take effect.
First applies theme defaults, then overlays per-setting overrides.
Also updates the module-level _SAVE_FORMAT in plotting for _save_fig().
```

- Comment at line 870, before `import lammps_post.plotting as _plotting`:

```text
Lazy import to avoid circular dependency (state ↔ plotting)
```

- Comment at line 878, before `_plotting.plt.rcParams.update(`:

```text
Overlay user-specific overrides on top of theme
```

### SessionState._guess_surface_z

- Docstring or bare string at line 895:

```text
Auto-detect the Fe surface z-coordinate from the dump data.
Uses the maximum Fe z minus SURFACE_OFFSET_A (about half a BCC
lattice constant, 1.4 Å) as the surface plane. This domain convention
counts O below that plane as absorbed; it is not an independent chemical
adsorption criterion or a fitted instantaneous interface.

Previous: 95th percentile — too conservative, misses O atoms
interstitially absorbed between the top 2-3 Fe layers.

Handles dumps with or without the 'type' column, using the first frame.
Explicit non-Fe type metadata stops detection rather than reinterpreting
unrelated species. Element-only legacy dumps may use Fe/Mn slots, then
the maximum of all atoms as a last fallback. This method does not check
the manual flag: its caller must decide whether recomputation is allowed.
```

- Comment at line 922, before `if 'type' in self.dump_col_idx:`:

```text
Strategy 1: use 'type' column if available
```

- Comment at lines 929 to 930, before `return`:

```text
Explicit labels without the domain species cannot define an
oxidation surface; do not guess from unrelated atom types.
```

- Comment at line 938, before `if fr.get('elements') is not None:`:

```text
Strategy 2: use 'element' column if available
```

- Comment at line 947, before `self.surface_z = float(np.max(atoms[:, zi])) - SURFACE_OFFSET_A`:

```text
Strategy 3: fallback — use max z of any atom
```

### SessionState._guess_fe_types

- Docstring or bare string at line 951:

```text
Return all integer type IDs whose labels contain Fe, including spins.

This is a legacy domain selector, not a generic element resolver. Missing
surface labels raise so an unrelated system cannot acquire an Fe plane.
```

### SessionState._guess_o_type

- Docstring or bare string at line 969:

```text
Return the oxygen type, or a frozen union for repeated labels.
Explicit labels are authoritative; only a missing map permits a
visibly reported legacy highest-type guess.
```

- Comment at line 981, before `if self.dump_frames and self.dump_col_idx and 'type' in self.dump_col_idx:`:

```text
Default: highest type number from dump data
```

### SessionState.compute_z_focus

- Docstring or bare string at line 994:

```text
Auto-compute a z-range of interest that focuses on the oxidation zone.

Determines the relevant z-range by finding:
- The deepest O atom penetration (minimum O z-coordinate)
- The highest O atom position (maximum O z-coordinate)
- The current surface plane, or the 95th percentile of Fe z-coordinates

Adds a margin (default 10 A) on both sides for context.
Uses the last frame and clamps to its simulation box boundaries. After
the orthogonal-geometry guard, explicit z_focus is returned unchanged;
otherwise this computes a suggestion without storing it or altering
the surface plane.

This is used by the 'set z_focus auto' command and by plotting
functions to automatically crop plots to the interesting region,
avoiding large empty gas-phase regions above the slab.

Args:
    margin: float — Extra padding in Angstroms on each side.

Returns:
    (zlo, zhi) tuple, or None if auto-detection fails.
```

- Comment at line 1032, before `o_z = np.array([])`:

```text
Identify O and Fe atoms (handles both type-based and element-based dumps)
```

- Comment at line 1042, on `return None`:

```text
A domain-specific focus is unavailable for this system.
```

- Comment at lines 1061 to 1062, before `sz = (`:

```text
Focus range: from deepest O penetration - margin to highest O + margin
Also include Fe surface region
```

- Comment at line 1074, before `box_zlo = self.dump_frames[-1]['box'][2][0]`:

```text
Clamp to box
```

## lammps_pre/__init__.py (now lammps_pre/__init__.py shim and lammpkeeper/domains/fe_oxidation/constants.py)

### module level

- Docstring or bare string at line 1:

```text
LAMMPS-PRE: Pre-Processing Interactive CLI
Unified simulation setup for ReaxFF / ACE iron oxidation systems.

These constants are Fe/O domain defaults, not a general species registry.
Geometry uses Angstrom throughout; preset-specific time units are handled in
``state.py`` rather than by rescaling these lengths or masses.

Package structure:
    lammps_pre/
    ├── __init__.py       — Version, physical constants
    ├── __main__.py       — python -m lammps_pre support
    ├── display.py        — Terminal output helpers (shared with lammps_post)
    ├── state.py          — PreState data container & FF_PRESETS
    ├── builders.py       — Fe slab, O2 placement, region computation
    ├── writers.py        — LAMMPS data/regions.inc file writers
    ├── templates.py      — Force-field-specific input script renderers
    ├── shell.py          — Interactive cmd.Cmd shell
    └── cli.py            — Entry point, argparse
```

- Comment at line 22, on `from lammpkeeper import VERSION`:

```text
noqa: F401
```

- Comment at line 24, before `A_FE_BCC = 2.87  # BCC Fe lattice constant (Angstrom)`:

```text
── Physical Constants ──
```

- Comment at line 25, on `A_FE_BCC = 2.87`:

```text
BCC Fe lattice constant (Angstrom)
```

- Comment at line 26, on `O2_BOND_LENGTH = 1.21`:

```text
O-O equilibrium bond length (Angstrom)
```

- Comment at line 27, on `MASS_FE = 55.845`:

```text
Fe atomic mass (amu)
```

- Comment at line 28, on `MASS_O = 15.999`:

```text
O atomic mass (amu)
```

## lammps_pre/cli.py (now lammpkeeper/prep/cli.py)

### module level

- Docstring or bare string at line 1:

```text
Entry point for lammps-pre.

Supports four modes:
  1. Interactive (default): cmd.Cmd shell with tab completion
  2. One-shot: --build/--write/--preview flags
  3. Batch: --batch <script> executes commands from file
  4. Pre-configured: --ff/--temp/--o2 etc. set state before shell
```

### main

- Docstring or bare string at line 19:

```text
Apply CLI settings, then choose matrix, one-shot, batch, or shell mode.

Matrix takes precedence over one-shot actions, which precede batch input.
Commands share shell validation; failures raise SystemExit(1), including
through legacy launchers that ignore return values. Paths and compound
boundary values are shell-quoted before passing through shlex again.
Batch quit/EOF stops command consumption rather than executing later lines.
```

- Comment at line 31, before `parser.add_argument(`:

```text
── Quick setup flags ──
```

- Comment at line 66, before `parser.add_argument(`:

```text
── Action flags ──
```

- Comment at line 81, before `parser.add_argument('--batch', help='Execute commands from script file')`:

```text
── Batch & Matrix ──
```

- Comment at line 88, before `parser.add_argument('--version', action='version', version=f'lammps-pre {VERSION}')`:

```text
── Meta ──
```

- Comment at line 168, before `from lammps_pre.shell import LammpsPreShell`:

```text
Lazy import
```

- Comment at line 193, before `if args.manifest:`:

```text
── Apply quick setup flags ──
```

- Comment at line 217, before `if args.matrix:`:

```text
── Matrix mode ──
```

- Comment at line 219, before `matrix_args = args.matrix`:

```text
Parse: "temps=300,500,800 o2=40,100,200"
```

- Comment at line 226, before `one_shot = args.build or args.write is not None or args.preview`:

```text
── One-shot mode ──
```

- Comment at line 242, before `if args.batch:`:

```text
── Batch mode ──
```

- Comment at line 257, before `try:`:

```text
── Interactive mode ──
```

### main.run

- Docstring or bare string at line 181:

```text
Execute one shell command, preserving stop signals and failing fast.

A truthy result means quit, not failure; the separate failure flag is
what makes malformed setup and generation fail noninteractive callers.
```

- Comment at lines 188 to 189, before `raise SystemExit(1)`:

```text
Legacy entrypoints call main() without sys.exit(main()), so errors
must raise rather than merely return an ignored numeric status.
```

## lammps_pre/shell.py (now lammpkeeper/prep/shell.py)

### module level

- Docstring or bare string at line 1:

```text
Interactive cmd.Cmd shell for lammps-pre.

Provides set/build/preview/write/show commands with tab completion,
persistent command history, and colored terminal output.
```

### LammpsPreShell

- Docstring or bare string at line 50:

```text
Command dispatcher shared by standalone, hosted, and batch prep clients.

A truthy command result means leave the shell; last_command_failed carries
validation/I/O failure separately so batch callers can stop with an error
while an interactive session remains usable.
```

- Comment at line 133, before `def _ask(self, prompt, default=None):`:

```text
── Helper: interactive prompt ──
```

- Comment at line 151, before `def _complete_path(self, text):`:

```text
── Path completion helper ──
```

- Comment at lines 178 to 180, before `def do_set(self, arg):`:

```text
═══════════════════════════════════════════════════════════
set
═══════════════════════════════════════════════════════════
```

- Comment at lines 479 to 481, before `def do_load(self, arg):`:

```text
═══════════════════════════════════════════════════════════
load
═══════════════════════════════════════════════════════════
```

- Comment at lines 673 to 675, before `def do_build(self, arg):`:

```text
═══════════════════════════════════════════════════════════
build
═══════════════════════════════════════════════════════════
```

- Comment at lines 763 to 765, before `def do_preview(self, arg):`:

```text
═══════════════════════════════════════════════════════════
preview / show
═══════════════════════════════════════════════════════════
```

- Comment at lines 994 to 996, before `def do_write(self, arg):`:

```text
═══════════════════════════════════════════════════════════
write
═══════════════════════════════════════════════════════════
```

- Comment at lines 1096 to 1098, before `def do_matrix(self, arg):`:

```text
═══════════════════════════════════════════════════════════
matrix
═══════════════════════════════════════════════════════════
```

- Comment at lines 1191 to 1193, before `def do_reset(self, arg):`:

```text
═══════════════════════════════════════════════════════════
reset
═══════════════════════════════════════════════════════════
```

- Comment at lines 1212 to 1214, before `def do_quit(self, arg):`:

```text
═══════════════════════════════════════════════════════════
Exit / misc
═══════════════════════════════════════════════════════════
```

### LammpsPreShell.__init__

- Docstring or bare string at line 62:

```text
Start with default state and shared history, without building structures.
```

### LammpsPreShell._fail

- Docstring or bare string at line 115:

```text
Record a command failure and show its diagnostic without quitting.
```

### LammpsPreShell.onecmd

- Docstring or bare string at line 120:

```text
Keep expected errors interactive, but observable by batch callers.

Reset the flag for each command and translate common validation/I/O
exceptions to diagnostics. Do not turn the command's quit signal into
an error or swallow unrelated exception types.
```

### LammpsPreShell._ask

- Docstring or bare string at line 136:

```text
Prompt interactively, using a blank answer's default or None on cancel.

EOF/interrupt cancels this prompt rather than terminating the dispatcher.
Noninteractive command paths must avoid requesting user input.
```

### LammpsPreShell._complete_path

- Docstring or bare string at line 154:

```text
Suggest literal filesystem prefixes, marking directories with a slash.

An unreadable directory gives no suggestions, not a failed command.
Results are not shell-quoted, so completion is not a replacement for
quoting paths with spaces when submitting a command.
```

### LammpsPreShell.do_set

- Docstring or bare string at line 183:

```text
Set a parameter: set <key> <value>

Structure:  ff, temperature, slab, surface, o2, vacuum, lattice, seed
Simulation: boundary, dt, eq_time, ox_time, spin_time
Regions:    fixed_layers, nvt_layers, wall
Output:     thermo, dump, output
HPC:        job_name, queue, ncpus, walltime, memory

shlex preserves quoted paths/compound values. Validate recognized numeric
ranges before assignment; geometry edits invalidate the current build
through PreState. Durations are ps, lengths Angstrom, temperature K, and
output intervals steps. dt and wall are informational branches rather
than writable parameters. The boundary text is stored as supplied; it
does not change the slab builder's lateral-periodic placement algorithm.
```

- Comment at line 204, before `if parts[0] == 'ff':`:

```text
special case: 'set ff' with no value
```

- Comment at lines 225 to 226, before `positive_ints = {`:

```text
Zero thermostat/fixed layers are unsupported by region indexing;
zero gas molecules and zero-duration stages are supported cases.
```

- Comment at lines 284 to 285, before `if len(parts) == 4:`:

```text
nx/ny are in-plane repeats; nz is atomic layers. The builder
subsequently checks orientation-dependent even-ny constraints.
```

- Comment at lines 327 to 328, before `progress_msg(`:

```text
Deliberately informational: preset dt stays in native units;
there is no assignment or implicit conversion from this value.
```

### LammpsPreShell.complete_set

- Docstring or bare string at line 425:

```text
Complete setting names and selected preset/surface/path values.

This lightweight token split is for suggestions only; do_set owns the
quote-aware parsing and actual validation.
```

- Comment at line 463, before `if len(tokens) >= 3:`:

```text
Value completion for specific keys
```

### LammpsPreShell.do_load

- Docstring or bare string at line 484:

```text
Load an existing LAMMPS data file: load <filepath>

Inspect header atom/type counts, box bounds, available masses, and the
Atoms style comment. Quoted paths are supported. This is not a structure
import: coordinates, selected preset, and build_result are unchanged.
Reported style-based force-field detection is informational, not proof
that the file contains the Fe/O species or a compatible potential.
```

- Comment at line 536, before `if info.get('atom_style') == 'charge':`:

```text
Report a workflow-specific hint, not a species mapping or state change.
```

### LammpsPreShell._parse_data_file

- Docstring or bare string at line 596:

```text
Scan header metadata only, stopping at Atoms rather than reading atoms.

This lightweight inspector is not a validating data reader: missing or
malformed count fields can retain zero defaults, and tilt/PBC is not
interpreted. The Masses section may have blank lines before its entries
(the LAMMPS convention, and prep's own writer). A blank line after at
least one entry, a comment line or the next section keyword ends it.
Inline `# label` text is ignored. Never use this result to reconstruct
coordinates or prove box support.
```

- Comment at line 632, before `in_masses = False`:

```text
A keyword or malformed line ends the section; fall through.
```

- Comment at line 661, before `if '# charge' in line:`:

```text
Detect atom_style from comment
```

- Comment at line 666, on `break`:

```text
Stop reading after Atoms header
```

### LammpsPreShell.complete_load

- Docstring or bare string at line 670:

```text
Suggest data-file paths without opening or interpreting the files.
```

### LammpsPreShell.do_build

- Docstring or bare string at line 678:

```text
Build the complete slab/regions/gas pipeline from current settings.

``arg`` is presently ignored; this does not perform partial rebuilds.
Invalidate any prior result before checking that a reaction layer and
preset exist, then expose builder failure through the command flag.
```

- Comment at line 690, before `n_nve = s.nz - s.n_fixed_layers - s.n_thermostat_layers`:

```text
Validate before building
```

### LammpsPreShell.do_preview

- Docstring or bare string at line 768:

```text
Alias show without building or writing: preview [ff|regions|hpc|output|files].
```

### LammpsPreShell.do_show

- Docstring or bare string at line 772:

```text
Display a settings category; empty or unrecognized selectors show all.

Views resolve preset defaults but do not validate a runnable simulation
or regenerate coordinates. Built region values are shown when available.
```

### LammpsPreShell._show_all

- Docstring or bare string at line 821:

```text
Summarize configured counts and ps/step timing, plus any built regions.

Pre-build atom totals are estimates from layer repeats, not measurements
from a generated data file.
```

### LammpsPreShell._show_ff

- Docstring or bare string at line 858:

```text
Expose preset provenance, native units, species/spin labels, and outputs.
```

### LammpsPreShell._show_regions

- Docstring or bare string at line 879:

```text
Show planned layer counts or built Angstrom boundaries and atom counts.

Upper-zone counts refer to gas O atoms, not O2 molecules; displayed walls
describe the initial protocol before the lower wall is removed.
```

### LammpsPreShell._show_hpc

- Docstring or bare string at line 933:

```text
Display configured PBS resources without submitting or probing a cluster.

The scratch row reflects state only; the current run template always
stages through scratch regardless of that flag.
```

### LammpsPreShell._show_output

- Docstring or bare string at line 952:

```text
Show effective step cadences and ACE's requested dense-dump ps window.

The rendered protocol clamps that window to oxidation duration; this
configuration view intentionally displays the requested value.
```

### LammpsPreShell._show_files

- Docstring or bare string at line 975:

```text
List preset-specific output paths and existence, not content validity.
```

### LammpsPreShell.complete_show

- Docstring or bare string at line 988:

```text
Offer view selectors shared by show and its preview completion alias.
```

### LammpsPreShell.do_write

- Docstring or bare string at line 999:

```text
Write [all|data|regions|input|runscript|xyz] [quoted directory].

Reject unknown targets before creating directories. Interactive callers
may approve a missing build; batch callers fail rather than prompt.
Writers validate signed geometry (except standalone XYZ), and existing
output files may be overwritten. This command generates but never runs
LAMMPS inputs or PBS jobs.
```

### LammpsPreShell.complete_write

- Docstring or bare string at line 1085:

```text
Complete output targets first, then literal destination path prefixes.
```

### LammpsPreShell.do_matrix

- Docstring or bare string at line 1101:

```text
Generate a temperature/O2 matrix of simulations.

Usage:
  matrix temps=300,500,800 o2=40,100,200
  matrix temps=300,500,800 o2=40,100,200 output=./atlas/ace
  matrix temps=300,800 o2=100     (single O2 count is fine)

Creates directory structure:
  <output>/o2_40/300K/  (data + input + regions + run.sh + xyz)
  <output>/o2_40/500K/
  ...

Parse quoted key=value tokens, then stop on the first invalid combination
or failed build/write instead of claiming a complete matrix. The same
structure seed is reused for each build; temperature alone does not
change initial coordinates. Changing O2 count moves the start of axis
sampling in the random stream, so full molecular coordinates need not
form nested gas configurations even when accepted centers share a prefix.
State is intentionally left at the last attempted combination; completed
directories are not rolled back if later generation fails.
```

- Comment at line 1124, before `self._require_matrix_recipe('matrix')`:

```text
Parse key=value pairs
```

- Comment at line 1173, before `s.n_o2 = n_o2`:

```text
Update state for this combination
```

- Comment at line 1178, before `result = build_all(s)`:

```text
Build
```

- Comment at line 1184, before `write_all(result, s, subdir)`:

```text
Write
```

### LammpsPreShell.do_reset

- Docstring or bare string at line 1196:

```text
Reset settings to defaults; reset ff only reselects the current preset.

Reselecting a preset does not clear separate timing/resource overrides;
a full reset does clear overrides and the built structure.
```

### LammpsPreShell.do_quit

- Docstring or bare string at line 1217:

```text
Return the cmd stop signal and mark hosted navigation as quit.

Batch callers honor the same signal, so later commands are not executed.
No generation, scheduler submission, or output cleanup happens on exit.
```

### LammpsPreShell.do_EOF

- Docstring or bare string at line 1230:

```text
Translate Ctrl+D to the same quit signal used by explicit exit aliases.
```

### LammpsPreShell.emptyline

- Docstring or bare string at line 1235:

```text
Ignore blank input rather than cmd.Cmd's default repeat-last behavior.
```

### LammpsPreShell.default

- Docstring or bare string at line 1239:

```text
Flag unknown commands so batch automation cannot silently continue.
```

### LammpsPreShell.do_help

- Docstring or bare string at line 1243:

```text
Use command docstrings for topics, or show the grouped command overview.

Append hosted navigation help supplied by the shared mixin; the overview
is display text only and never interpreted as shell commands.
```

## lammps_pre/display.py (now lammpkeeper/prep/display.py)

### module level

- Docstring or bare string at line 1:

```text
Terminal display helpers.

Stage 2: the implementation moved to `lammpkeeper.common.display` (it was
byte-identical in lammps_pre and lammps_post). This module is kept as a
backward-compatible re-export so existing imports
(`from lammps_pre.display import C, progress_msg, print_table, print_kv`)
and the `python -m lammps_pre` / `lammps-pre.py` entry points keep working
unchanged. The single source of truth now lives in
lammpkeeper/common/display.py.

Re-export the original objects rather than wrappers, preserving their terminal
color handling and optional Rich behavior for legacy prep callers.
```

- Comment at line 16, on `from lammpkeeper.common.display import (`:

```text
noqa: F401
```

## lammps_pre/__main__.py (now lammpkeeper/prep/__main__.py)

### module level

- Docstring or bare string at line 1:

```text
Run ``python -m lammps_pre`` through the same CLI as the legacy launcher.

The CLI raises SystemExit on noninteractive command failure, so this entry
point does not need to translate a returned status code.
```

