"""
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
"""

import ast
import hashlib
import json
import math
import mmap
import operator
import os
import queue
import re
import shlex
import threading
import time
import warnings
from collections.abc import Sequence
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from lammpkeeper.common.mapping import FORCE_FIELDS, type_to_label
from lammpkeeper.io.metadata import RunMetadata

# Legacy dump/data APIs are orthogonal only. The typed opt-in accepts restricted
# triclinic cells, but does not convert scaled/unwrapped dump coordinate families.
# Units and species provenance come from input/log metadata when available;
# detect_forcefield retains a visibly warned, domain-specific legacy guess.
# Optional Rust atom-block parser (native/build.sh); any non-empty LKPR_NO_NATIVE
# value (e.g. LKPR_NO_NATIVE=1) disables it.
_native = None
if not os.environ.get('LKPR_NO_NATIVE'):
    try:
        from . import _dumpparse as _native
    except ImportError:
        pass


def parse_dump(
    filepath,
    max_frames=None,
    stride=1,
    columns=None,
    dtype=np.float64,
    *,
    box_model=False,
):
    """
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
        max_frames: int or None — Stop reading after this many frames.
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
    """
    reader = DumpReader(
        filepath,
        columns=columns,
        dtype=dtype,
        stride=stride,
        max_frames=max_frames,
        box_model=box_model,
    )
    frames = list(reader)
    col_idx = dict(reader.col_idx) if reader.raw_columns else None
    return frames, list(reader.columns), col_idx


# Non-numeric dump columns, kept out of the numeric 'atoms' array.
STRING_COLUMNS = ('element',)


def _validate_frame_limits(stride, max_frames):
    """Require integer frame limits rather than silently rounding/slicing floats."""
    try:
        stride = operator.index(stride)
    except TypeError:
        raise ValueError(f"stride must be an integer >= 1, got {stride!r}") from None
    if stride < 1:
        raise ValueError(f"stride must be >= 1, got {stride}")
    if max_frames is not None:
        try:
            max_frames = operator.index(max_frames)
        except TypeError:
            raise ValueError(
                f"max_frames must be an integer >= 0 or None, got {max_frames!r}"
            ) from None
        if max_frames < 0:
            raise ValueError(f"max_frames must be >= 0, got {max_frames}")
    return stride, max_frames


# Every column the analysis and plotting code reads, for DumpReader(columns=...).
ANALYSIS_COLUMNS = ('id', 'type', 'element', 'x', 'y', 'z', 'q')

# DumpReader.index() returns scanned mmap pages to the OS every this many bytes.
_INDEX_RELEASE_BYTES = 32 * 1024**2


# Whitespace the atom-row pre-check lets through (REV-IO-10): space and tab
# separate columns; LF, CR and FF are the line breaks `str.splitlines` and the
# row-count check handle. The native parser splits rows on exactly these five
# ASCII characters, while `str.split()` and `np.loadtxt` split on Unicode
# whitespace, which also covers VT, FS-US, NBSP and the Unicode spaces. A row
# using one of those passed the shared width check and parsed differently per
# backend, so it is rejected before either backend runs. LAMMPS itself writes
# single spaces only.
_SEPARATORS = ' \t\n\r\x0c'
# `str.isspace` characters below U+0080 outside _SEPARATORS (VT, FS, GS, RS,
# US): the all-ASCII fast path tests for these by substring; the regex matches
# any `str.isspace` character outside _SEPARATORS on suspect blocks.
_ODD_ASCII_SPACE = ''.join(
    chr(c) for c in range(128) if chr(c).isspace() and chr(c) not in _SEPARATORS
)
_FOREIGN_SPACE = re.compile('[^\\S%s]' % re.escape(_SEPARATORS))


def _foreign_separator(text):
    """Return (row_number, char) of the first whitespace outside _SEPARATORS, else None.

    Rows are numbered on `str.splitlines` boundaries, as the width check counts
    them, so CR and CRLF line ends number like LF. `str.isascii` and substring
    tests keep the common all-ASCII block on fast C paths; the regex runs only
    on suspects.
    """
    if text.isascii() and not any(ch in text for ch in _ODD_ASCII_SPACE):
        return None
    match = _FOREIGN_SPACE.search(text)
    if match is None:
        return None
    # The sentinel makes the count the line holding the match whether or not
    # the prefix ends in a line break ('a\n' + '.' is two lines, 'a' + '.' one).
    row = len((text[: match.start()] + '.').splitlines())
    return row, match.group()


# One boundary token per axis in 'ITEM: BOX BOUNDS': a lo-face and a hi-face letter.
_BOUNDARY_TOKEN = re.compile(r'^[pfsm]{2}$')
# One word of an input-script 'boundary' command: one letter (both faces) or two.
_INPUT_BOUNDARY_WORD = re.compile(r'^[pfsm]{1,2}$')


def _check_face_pair(token, what):
    """Raise ValueError unless a face pair keeps 'p' on both faces or neither."""
    if ('p' in token) and token != 'pp' and token != 'p':
        raise ValueError(
            f"{what} {token!r}: periodic 'p' cannot be mixed with a non-periodic face"
        )


def parse_boundary_flags(line):
    """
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
    """
    tokens = line.split()[3:]
    if tokens[:3] == ['xy', 'xz', 'yz']:
        tokens = tokens[3:]
    if not tokens:
        return None
    if len(tokens) != 3:
        raise ValueError(
            f"invalid BOX BOUNDS boundary flags {tokens!r}: expected three tokens"
        )
    for t in tokens:
        if not _BOUNDARY_TOKEN.match(t):
            raise ValueError(
                f"invalid BOX BOUNDS boundary token {t!r}: expected two letters from p, f, s, m"
            )
        _check_face_pair(t, "invalid BOX BOUNDS boundary token")
    return tuple(tokens)


def parse_input_boundary(words, where='boundary'):
    """
    Validate the three style words of an input-script 'boundary' command.

    Each word is one letter (both faces) or two (lo, hi) from p, f, s, m, and
    'p' must be on both faces or neither ('p p f' and 'pp ff fs' are valid;
    'pf', 'potato' and a wrong word count are rejected visibly).

    Returns:
        list[str] — the words unchanged, so valid scripts keep their old form.
    """
    words = list(words)
    if len(words) != 3:
        raise ValueError(
            f"{where}: boundary needs exactly three style words, got {words!r}"
        )
    for w in words:
        if not _INPUT_BOUNDARY_WORD.match(w):
            raise ValueError(
                f"{where}: invalid boundary word {w!r}: expected p, f, s, m or a two-letter pair"
            )
        try:
            _check_face_pair(w, "boundary word")
        except ValueError as exc:
            raise ValueError(f"{where}: {exc}") from None
    return words


def pbc_from_boundary(boundary):
    """
    (x, y, z) periodicity from dump boundary flags (parse_boundary_flags).

    An axis is periodic only when both of its faces are 'p'. Returns None
    when boundary is None, so callers can fall back to another source.
    """
    if boundary is None:
        return None
    return tuple(flag == 'pp' for flag in boundary)


def _find_frame_marker(mm, marker, start):
    """Return the offset of the next line that is exactly the frame marker, or -1.

    Streaming accepts only a stripped line equal to the marker. A substring hit
    inside an atom row (or a longer line) is skipped here so that the index
    and streaming paths agree on frame boundaries.
    """
    pos = mm.find(marker, start)
    while pos != -1:
        if pos == 0 or mm[pos - 1 : pos] == b'\n':
            end = mm.find(b'\n', pos)
            line = mm[pos : end if end != -1 else mm.size()]
            if line.strip() == marker:
                return pos
        pos = mm.find(marker, pos + 1)
    return -1


# Optional header items LAMMPS writes before 'ITEM: TIMESTEP' when
# `dump_modify units yes` / `time yes` are set (DumpCustom::header_item):
# 'ITEM: UNITS' + the unit style once per opened file (Dump::openfile resets
# unit_count, so appended or concatenated output repeats it) and
# 'ITEM: TIME' + the elapsed time ({:.16} format) before every frame.
_UNITS_ITEM = 'ITEM: UNITS'
_TIME_ITEM = 'ITEM: TIME'
_PREAMBLE_ITEMS = (_UNITS_ITEM, _TIME_ITEM)


def _line_before(mm, floor, end):
    """Return (start, bytes) of the line that ends at offset `end`, or None at `floor`.

    `end` must be a line start (offset 0 or just after b'\\n'); the returned
    slice includes its terminator. The line is cut at `floor` when no earlier
    newline lies in [floor, end), so callers pass a line start as the floor.
    """
    if end <= floor:
        return None
    newline = mm.rfind(b'\n', floor, end - 1)
    start = floor if newline == -1 else newline + 1
    return start, mm[start:end]


def _trim_blank_tail(mm, floor, end):
    while True:
        line = _line_before(mm, floor, end)
        if line is None or line[1].strip():
            return end
        end = line[0]


_RACY_MARGIN_NS = 2_000_000_000


def _content_digest(path):
    digest = hashlib.blake2b()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.digest()


class DumpReader:
    """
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
    """

    # Snapshot source identity and fix the retained column layout for this reader.
    # Selection follows file order, not the caller's requested order; unknown
    # requested names are ignored. Only float32/float64 use the native backend.
    def __init__(
        self,
        filepath,
        columns=None,
        dtype=np.float64,
        stride=1,
        max_frames=None,
        *,
        box_model=False,
    ):
        """Bind an unchanged source to fixed columns, dtype and validated limits."""
        stride, max_frames = _validate_frame_limits(stride, max_frames)
        self.filepath = filepath
        self._source_signature = self._signature()
        self._racy_signature = (
            self._source_signature if self._source_signature[-1] is not None else None
        )
        self.dtype = np.dtype(dtype)
        self.stride = stride
        self.max_frames = max_frames
        self.box_model = bool(box_model)
        self.raw_columns = self._read_layout()
        self._type_ids = set()
        self._type_labels = {}
        self._type_labels_lock = threading.Lock()
        self._has_type_ids = 'type' in self.raw_columns
        self._has_type_labels = self._has_type_ids and 'element' in self.raw_columns

        keep = None if columns is None else set(columns)
        self._usecols = [
            i for i, c in enumerate(self.raw_columns) if keep is None or c in keep
        ]
        kept = [self.raw_columns[i] for i in self._usecols]
        self.columns = [c for c in kept if c not in STRING_COLUMNS]
        self.col_idx = {c: i for i, c in enumerate(self.columns)}
        self.has_elements = 'element' in kept

        # Positions within `kept`, used to split the structured record array.
        self._numeric_pos = [k for k, c in enumerate(kept) if c not in STRING_COLUMNS]
        self._element_pos = kept.index('element') if self.has_elements else None
        self._element_col = (
            self._usecols[self._element_pos] if self.has_elements else None
        )
        self._native = _native if self.dtype in (np.float64, np.float32) else None

    @property
    def type_ids(self):
        """Return immutable raw numeric type IDs observed in successfully consumed frames."""
        with self._type_labels_lock:
            return frozenset(self._type_ids)

    @property
    def type_labels(self):
        """Return a defensive snapshot of explicit type labels in consumed frames."""
        with self._type_labels_lock:
            return dict(self._type_labels)

    def _observe_type_labels(self, fields, timestep):
        """Atomically validate raw numeric IDs and optional explicit labels after parsing."""
        if not self._has_type_ids:
            return
        type_col = self.raw_columns.index('type')
        element_col = (
            self.raw_columns.index('element') if self._has_type_labels else None
        )
        pending_ids = set()
        pending = {}
        with self._type_labels_lock:
            for row in fields:
                try:
                    tid = int(row[type_col])
                except ValueError:
                    raise ValueError(
                        f"{self.filepath}: invalid explicit type at step {timestep}: "
                        f"{row[type_col]!r}"
                    ) from None
                if tid <= 0:
                    raise ValueError(
                        f"{self.filepath}: explicit type must be positive at step {timestep}: {tid}"
                    )
                pending_ids.add(tid)
                if not self._has_type_labels:
                    continue
                label = row[element_col]
                previous = pending.get(tid, self._type_labels.get(tid))
                if previous is not None and previous != label:
                    message = (
                        f"{self.filepath}: inconsistent explicit label for type {tid} at step "
                        f"{timestep}: {previous!r} != {label!r}"
                    )
                    warnings.warn(message, RuntimeWarning, stacklevel=3)
                    raise ValueError(message)
                pending[tid] = label
            self._type_ids.update(pending_ids)
            self._type_labels.update(pending)

    # Preflight the first frame without materializing atom rows; empty files have
    # no layout. Later headers must match this layout and the boundary metadata.
    def _read_layout(self):
        """Preflight the first header and boundary flags; return [] for an empty file."""
        # The first frame's 'ITEM: BOX BOUNDS' line also gives the boundary
        # flags; LAMMPS does not change them during a run.
        self.boundary = None
        self.units = None
        # UTF-8 whatever the locale: read_frame decodes the same bytes as UTF-8,
        # and a C locale must not turn one path's row report into UnicodeDecodeError.
        with open(self.filepath, 'r', encoding='utf-8') as f:
            for line in f:
                if not line.strip():
                    continue
                _, key = self._read_preamble(f, line, 0)
                if key != 'ITEM: TIMESTEP':
                    raise ValueError(
                        f"{self.filepath}: invalid dump header: {key or 'end of file'}"
                    )
                _, _, _, header, _ = self._read_header(f, first=True)
                return header
        return []

    def _read_preamble(self, stream, line, frame):
        """Consume optional UNITS/TIME items; return (time, next stripped line).

        `line` is the first non-blank line of a frame header (text or bytes).
        Reading stops at the first line that is not one of the optional items
        (blank lines between items are skipped as between frames); the caller
        then requires that line to be 'ITEM: TIMESTEP'. `frame` is the 0-based
        ordinal for messages. The unit style is checked against the file's
        first declaration; the time is returned as a float, or None.
        """

        def text(value):
            """Strip one line read from a text or binary stream."""
            return value.decode().strip() if isinstance(value, bytes) else value.strip()

        time = None
        seen = set()
        while True:
            key = text(line)
            if key not in _PREAMBLE_ITEMS:
                return time, key
            if key in seen:
                raise ValueError(
                    f"{self.filepath}: duplicate {key} item before frame {frame}"
                )
            seen.add(key)
            value = text(stream.readline())
            if key == _UNITS_ITEM:
                self._accept_units(value, frame)
            else:
                time = self._parse_time(value, frame)
            line = stream.readline()
            while line and not line.strip():
                line = stream.readline()

    def _preamble_before(self, mm, floor, pos, frame):
        """Parse the optional UNITS/TIME items that end at marker offset `pos`.

        Walks back over key/value line pairs, skipping blank lines between
        them as the streaming path does, never before `floor` (the current atom
        block's start, or 0). Returns (offset where the items start, time or
        None); `pos` itself when there are none. A repeated item raises as a
        duplicate, and the unit style is checked as in the streaming path. A
        blank line between an item and its value raises the same "invalid
        value" error the streaming path gives.
        """
        end = pos
        time = None
        seen = set()
        while True:
            probe = end
            while True:  # blank lines between items
                line = _line_before(mm, floor, probe)
                if line is None or line[1].strip():
                    break
                probe = line[0]
            value = _line_before(mm, floor, probe)
            key = None if value is None else _line_before(mm, floor, value[0])
            if key is None:
                break
            if not key[1].strip():
                # A blank line between an item and its value: the streaming
                # path reads that blank line as the value and rejects it, so
                # raise the same error here rather than leaving the lines in
                # the previous frame's atom block (where they would fail only
                # when that frame is read).
                above = key
                while above is not None and not above[1].strip():
                    above = _line_before(mm, floor, above[0])
                name = None if above is None else above[1].decode().strip()
                if name == _UNITS_ITEM:
                    self._accept_units('', frame)
                elif name == _TIME_ITEM:
                    self._parse_time('', frame)
                break
            name = key[1].decode().strip()
            if name not in _PREAMBLE_ITEMS:
                break
            if name in seen:
                raise ValueError(
                    f"{self.filepath}: duplicate {name} item before frame {frame}"
                )
            seen.add(name)
            if name == _UNITS_ITEM:
                self._accept_units(value[1].decode().strip(), frame)
            else:
                time = self._parse_time(value[1].decode().strip(), frame)
            end = key[0]
        return end, time

    def _check_step_order(self, previous, timestep, frame):
        """Warn once per pass when a frame's timestep does not increase; return the new state.

        `previous` is None before the first frame, the last timestep while the
        order holds, and False after the warning (so it is issued once). Time
        axes are built from step numbers, so a repeated or decreasing step
        (concatenated or restarted dumps) would make them repeat or run
        backwards; frames are kept in file order and not dropped.
        """
        if previous is False:
            return False
        if previous is not None and timestep <= previous:
            warnings.warn(
                f"{self.filepath}: dump timesteps are not strictly increasing: "
                f"step {timestep} follows step {previous} (frame {frame}); "
                "time axes built from step numbers will repeat or run backwards. "
                "Remove duplicated or overlapping frames (e.g. from restarts) "
                "before time-dependent analyses",
                RuntimeWarning,
                stacklevel=3,
            )
            return False
        return timestep

    def _accept_units(self, value, frame):
        """Record the first 'ITEM: UNITS' style; every later item must repeat it."""
        if not value or len(value.split()) != 1:
            raise ValueError(
                f"{self.filepath}: invalid ITEM: UNITS value {value!r} before frame {frame}"
            )
        if self.units is None:
            if frame:
                raise ValueError(
                    f"{self.filepath}: ITEM: UNITS {value!r} declared before frame {frame} "
                    "but not before the first frame"
                )
            self.units = value
        elif value != self.units:
            raise ValueError(
                f"{self.filepath}: ITEM: UNITS changes before frame {frame}: "
                f"{value!r} != {self.units!r}"
            )

    def _parse_time(self, value, frame):
        """Return the finite float of an 'ITEM: TIME' value line."""
        try:
            time = float(value)
        except ValueError:
            time = math.nan
        if not math.isfinite(time):
            raise ValueError(
                f"{self.filepath}: invalid ITEM: TIME value {value!r} before frame {frame}"
            )
        return time

    def _signature(self, stored=None):
        st = os.stat(self.filepath)
        base = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        if stored is None:
            racy = st.st_mtime_ns >= time.time_ns() - _RACY_MARGIN_NS
        else:
            racy = stored[-1] is not None and tuple(stored[:5]) == base
        return base + ((_content_digest(self.filepath) if racy else None),)

    def _source_changed(self):
        stored = self._source_signature
        if self._signature(stored) != stored:
            return True
        if stored[-1] is not None and time.time_ns() > stored[3] + _RACY_MARGIN_NS:
            self._source_signature = stored[:-1] + (None,)
        return False

    # Refuse stale offsets/cache entries instead of mixing trajectory revisions.
    def _check_source(self):
        """Raise if source metadata no longer matches this reader's snapshot."""
        if self._source_changed():
            raise ValueError(
                f"{self.filepath}: dump source changed; create a new DumpReader/index/cache"
            )

    def _index_contract(self):
        """Snapshot header interpretation, excluding atom projection and view limits."""
        boundary = None if self.boundary is None else tuple(self.boundary)
        return self.box_model, tuple(self.raw_columns), boundary

    def _check_index(self, index):
        """Reject unbound, foreign/stale or incompatible indexes before atom parsing."""
        source = getattr(index, '_source_signature', None)
        contract = getattr(index, '_header_contract', None)
        if source is None or contract is None:
            raise ValueError(
                f"{self.filepath}: unbound index; create an index with DumpReader.index()"
            )
        if source != self._source_signature and source != self._racy_signature:
            raise ValueError(
                f"{self.filepath}: dump index source does not match this reader "
                "(foreign or stale index); create a new index"
            )
        if contract != self._index_contract():
            raise ValueError(
                f"{self.filepath}: dump index contract does not match this reader's "
                "box_model, raw column layout or boundary flags; create a compatible index"
            )

    def _read_header(self, stream, first=False):
        """Shared structural/geometry preflight for streaming and indexed paths."""

        # Adapt both text streams and binary mmap streams to stripped header text.
        def line():
            """Read one stripped header line from either text or binary streams."""
            value = stream.readline()
            return value.decode().strip() if isinstance(value, bytes) else value.strip()

        timestep = int(line())
        if line() != 'ITEM: NUMBER OF ATOMS':
            raise ValueError(
                f"{self.filepath}: invalid atom-count header at step {timestep}"
            )
        natoms = int(line())
        if natoms < 0:
            raise ValueError(f"{self.filepath}: negative atom count at step {timestep}")
        bounds_header = line()
        if bounds_header.split()[:3] != ['ITEM:', 'BOX', 'BOUNDS']:
            raise ValueError(f"{self.filepath}: invalid box header at step {timestep}")
        # Recognize only LAMMPS restricted tilt in its exact xy/xz/yz order.
        # General vectors and partial markers must not become orthogonal bounds.
        tokens = bounds_header.split()[3:]
        restricted = tokens[:3] == ['xy', 'xz', 'yz']
        if any(t in tokens for t in ('abc', 'origin', 'avec', 'bvec', 'cvec')):
            raise ValueError(
                f"{self.filepath}: triclinic dump boxes are not supported (step {timestep})"
            )
        if any(t in tokens for t in ('xy', 'xz', 'yz')) and (
            not self.box_model or not restricted
        ):
            raise ValueError(
                f"{self.filepath}: triclinic dump boxes require box_model=True and "
                f"the complete xy xz yz header (step {timestep})"
            )
        flag_tokens = tokens[3:] if restricted else tokens
        try:
            boundary = parse_boundary_flags(bounds_header)
        except ValueError as exc:
            raise ValueError(
                f"{self.filepath}: malformed boundary flags at step {timestep}: {exc}"
            ) from None
        if flag_tokens and boundary is None:
            raise ValueError(
                f"{self.filepath}: malformed boundary flags at step {timestep}"
            )
        if first:
            self.boundary = boundary
        elif boundary != self.boundary:
            raise ValueError(
                f"{self.filepath}: boundary flags change at step {timestep}: "
                f"{boundary} != {self.boundary}"
            )
        box = []
        tilt = []
        for _ in range(3):
            parts = line().split()
            expected = 3 if restricted else 2
            if len(parts) > expected:
                raise ValueError(
                    f"{self.filepath}: triclinic/extra box values at step {timestep}"
                )
            if len(parts) != expected:
                raise ValueError(
                    f"{self.filepath}: malformed box bounds at step {timestep}"
                )
            try:
                values = list(map(float, parts))
            except ValueError:
                raise ValueError(
                    f"{self.filepath}: invalid box bounds at step {timestep}"
                ) from None
            lo, hi = values[:2]
            if not np.isfinite(values).all() or hi <= lo:
                raise ValueError(
                    f"{self.filepath}: invalid box bounds at step {timestep}"
                )
            box.append([lo, hi])
            tilt.append(values[2] if restricted else 0.0)
        cell = None
        if self.box_model:
            from lammpkeeper.io import Box

            try:
                cell = Box.from_dump_bounds(
                    box, tilt=tilt, pbc=pbc_from_boundary(boundary)
                )
            except ValueError as exc:
                raise ValueError(
                    f"{self.filepath}: invalid box at step {timestep}: {exc}"
                ) from None
            box = cell.bounds
        header = line().split()
        if header[:2] != ['ITEM:', 'ATOMS'] or len(header) < 3:
            raise ValueError(
                f"{self.filepath}: invalid ATOMS header at step {timestep}"
            )
        header = header[2:]
        if len(set(header)) != len(header):
            raise ValueError(
                f"{self.filepath}: duplicate atom column header at step {timestep}"
            )
        if (
            cell is not None
            and not cell.is_orthogonal
            and not {'x', 'y', 'z'}.issubset(header)
        ):
            raise ValueError(
                f"{self.filepath}: nonorthogonal box requires literal Cartesian x, y, z "
                f"columns; scaled/unwrapped/image reconstruction is unsupported (step {timestep})"
            )
        if not first and header != self.raw_columns:
            raise ValueError(
                f"{self.filepath}: column layout changes at step {timestep}: "
                f"{header} != {self.raw_columns}"
            )
        return timestep, natoms, np.array(box), header, cell

    def index(self):
        """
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
        """
        # Index every source frame; stride/max_frames belong to the later view.
        # This validates headers, not atom payloads: malformed rows fail on load.
        # Only offsets/metadata survive the mmap context; no borrowed mmap views do.
        self._check_source()
        idx = DumpIndex(
            source_signature=self._source_signature,
            header_contract=self._index_contract(),
        )
        if os.path.getsize(self.filepath) == 0:
            self._check_source()
            return idx.finalize()
        marker = b'ITEM: TIMESTEP'
        can_release = hasattr(mmap, 'MADV_DONTNEED')
        with (
            open(self.filepath, 'rb') as f,
            mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm,
        ):
            size = mm.size()
            released = 0
            pos = _find_frame_marker(mm, marker, 0)
            time = None if pos == -1 else self._preamble_before(mm, 0, pos, 0)[1]
            k = 0
            previous = None
            while pos != -1:
                # Scanned pages count toward RSS until dropped; release them in
                # page-aligned steps so indexing a multi-GB dump stays small.
                if can_release and pos - released >= _INDEX_RELEASE_BYTES:
                    upto = pos - pos % mmap.PAGESIZE
                    mm.madvise(mmap.MADV_DONTNEED, released, upto - released)
                    released = upto
                mm.seek(pos)
                mm.readline()  # ITEM: TIMESTEP
                timestep, natoms, box, _, cell = self._read_header(mm)
                previous = self._check_step_order(previous, timestep, k)
                start = mm.tell()
                pos = _find_frame_marker(mm, marker, start)
                # The next frame's optional UNITS/TIME items precede its marker,
                # so this frame's atom block ends where they begin.
                if pos == -1:
                    # Items after the last frame would fail the stream path.
                    tail, _ = self._preamble_before(mm, start, size, k + 1)
                    if tail != size:
                        raise ValueError(
                            f"{self.filepath}: unexpected atom lines or frame header: "
                            "end of file"
                        )
                end, next_time = (
                    (size, None)
                    if pos == -1
                    else self._preamble_before(mm, start, pos, k + 1)
                )
                end = _trim_blank_tail(mm, start, end)
                idx.add(timestep, natoms, box, start, end, cell=cell, time=time)
                time = next_time
                k += 1
        self._check_source()
        return idx.finalize()

    def read_frame(self, index, k):
        """Load frame k from an index of the same source and header contract.

        Indexes from compatible readers of the unchanged source are accepted;
        dtype, column projection, native backend and view limits may differ.
        Unbound, foreign, stale or incompatible indexes fail before atom parsing.
        """
        # Require the same source/interpretation. Copy compatibility bounds so
        # mutating a returned frame cannot change the index's geometry.
        self._check_source()
        self._check_index(index)
        start, end = int(index.block_start[k]), int(index.block_end[k])
        natoms, timestep = int(index.natoms[k]), int(index.timesteps[k])
        box = index.boxes[k].copy()
        cell = None
        if self.box_model:
            cell = index.cells[k] if index.cells is not None else None
            if cell is None or not np.array_equal(box, cell.bounds):
                raise ValueError(
                    f"{self.filepath}: indexed box/cell metadata disagree at step {timestep}; "
                    "create a Box-aware index with this reader"
                )
        with open(self.filepath, 'rb') as f:
            f.seek(start)
            block = f.read(end - start)
        self._check_source()
        atoms, elements = self._parse_block(block, natoms, timestep)
        frame = {
            'timestep': timestep,
            'natoms': natoms,
            'box': box,
            'atoms': atoms,
            'elements': elements,
        }
        time = float(index.times[k])
        if not math.isnan(time):
            frame['time'] = time
        if self.box_model:
            frame['cell'] = cell
            frame['tilt'] = cell.tilt
        return frame

    def frame_nbytes(self, natoms):
        """Estimated memory of one parsed frame (atoms + 2-letter elements)."""
        # Excludes dict/box overhead and underestimates longer element strings;
        # cache insertion below also measures the actual parsed array sizes.
        per_atom = len(self.columns) * self.dtype.itemsize + (
            8 if self.has_elements else 0
        )
        return natoms * per_atom

    def _check_stream_source(self):
        """Raise if the source changed (or vanished) while a streaming pass is active."""
        try:
            changed = self._source_changed()
        except OSError:
            changed = True
        if changed:
            raise ValueError(
                f"{self.filepath}: dump source changed during reading; "
                "create a new DumpReader/index/cache"
            )

    # Reopen for each pass, apply stride to source-frame positions, and stop after
    # the requested number of yielded frames. None/0 means unlimited, not empty.
    # Skipped atom rows are advanced without numeric conversion or payload checks.
    def __iter__(self):
        """Reopen and source-check at entry, then stream selected frames in file order."""
        # One os.stat per frame boundary guards the pass (append, truncate,
        # replace, touch). The check runs after the block is read and before it
        # is parsed, because parsing publishes type IDs/labels. It is not a lock:
        # a same-size, same-mtime/ctime rewrite is not detected. Frames already
        # yielded are unaffected. Not a tailer: an appended frame is an error.
        self._check_source()
        n_seen = 0
        n_yielded = 0
        previous = None  # timestep order check (every frame, stride or not)
        with open(self.filepath, 'r', encoding='utf-8') as f:  # UTF-8 as _read_layout
            while True:
                try:
                    line = f.readline()
                    if not line:
                        # A truncation at a frame boundary would otherwise end the
                        # pass silently and look like a complete trajectory.
                        self._check_stream_source()
                        return
                    if not line.strip():
                        continue
                    time, key = self._read_preamble(f, line, n_seen)
                    if key != 'ITEM: TIMESTEP':
                        raise ValueError(
                            f"{self.filepath}: unexpected atom lines or frame header: "
                            f"{key or 'end of file'}"
                        )
                    timestep, natoms, box, _, cell = self._read_header(f)
                    previous = self._check_step_order(previous, timestep, n_seen)

                    n_seen += 1
                    if (n_seen - 1) % self.stride:
                        for _ in range(natoms):
                            f.readline()
                        self._check_stream_source()
                        continue

                    block = ''.join([f.readline() for _ in range(natoms)]).encode()
                    self._check_stream_source()
                    atoms, elements = self._parse_block(block, natoms, timestep)
                except ValueError as exc:
                    # A mutated file often fails parsing first; report the cause.
                    if 'source changed' in str(exc):
                        raise
                    try:
                        self._check_stream_source()
                    except ValueError as changed:
                        raise changed from exc
                    raise
                frame = {
                    'timestep': timestep,
                    'natoms': natoms,
                    'box': box,
                    'atoms': atoms,
                    'elements': elements,
                }
                if time is not None:
                    frame['time'] = time
                if self.box_model:
                    frame['cell'] = cell
                    frame['tilt'] = cell.tilt
                yield frame

                n_yielded += 1
                if self.max_frames and n_yielded >= self.max_frames:
                    return

    def _parse_block(self, block, natoms, timestep):
        """Validate an exactly natoms-line byte payload, then parse retained fields."""
        # Validate the complete supplied block before either backend: blank,
        # missing or surplus rows are errors, not silently skipped observations.
        n_numeric = len(self._numeric_pos)
        text = block.decode()
        foreign = _foreign_separator(text)
        if foreign is not None:
            number, char = foreign
            raise ValueError(
                f"{self.filepath}: malformed atom block at step {timestep}: "
                f"row {number} contains U+{ord(char):04X} as a separator; dump "
                f"columns are separated by spaces or tabs only"
            )
        lines = text.splitlines()
        if len(lines) != natoms or any(not row.strip() for row in lines):
            raise ValueError(
                f"{self.filepath}: frame at step {timestep} has invalid atom lines, "
                f"expected {natoms} (truncated or surplus dump?)"
            )
        fields = None
        n_raw = len(self.raw_columns)
        if self._has_type_ids or self.has_elements or 'id' in self.col_idx:
            fields = [row.split() for row in lines]
            widths = map(len, fields)
        else:
            widths = (len(row.split()) for row in lines)
        # Raw width is checked before any projection (REV-IO-3): the backends read
        # only the selected fields and would accept a short or long row silently.
        # One shared check keeps the native and NumPy decisions identical.
        for number, width in enumerate(widths, 1):
            if width != n_raw:
                raise ValueError(
                    f"{self.filepath}: malformed atom block at step {timestep}: "
                    f"row {number} has {width} columns, expected {n_raw}"
                )
        if fields is not None:
            # Integer identity must survive the homogeneous numeric array exactly.
            for name in ('id', 'type'):
                if name not in self.col_idx:
                    continue
                col = self.raw_columns.index(name)
                for row in fields:
                    try:
                        value = int(row[col])
                        converted = self.dtype.type(value)
                        exact = np.isfinite(converted) and int(converted) == value
                    except (ValueError, OverflowError):
                        exact = False
                    if not exact:
                        raise ValueError(
                            f"{self.filepath}: {name} precision/integer error "
                            f"at step {timestep}: {row[col]} cannot be stored as {self.dtype}"
                        )
        if natoms == 0:
            empty_elements = np.empty(0, dtype='U1') if self.has_elements else None
            return np.empty((0, n_numeric), dtype=self.dtype), empty_elements

        # Selected identity columns must round-trip exactly through the requested
        # homogeneous dtype; float32 therefore cannot represent every large ID.
        # Unselected property columns need not be numeric and are not converted;
        # raw types remain exact integer metadata regardless of numeric projection.
        if self._native is not None:
            try:
                values, elements, rows = self._native.parse_block(
                    block,
                    natoms,
                    self._usecols,
                    self._element_col,
                    self.dtype == np.float32,
                )
            except ValueError:
                rows = -1
            if rows == natoms:
                # NumPy retains the returned bytearray as backing storage; it does
                # not borrow the temporary input block or copy numeric values here.
                atoms = np.frombuffer(values, dtype=self.dtype).reshape(
                    natoms, n_numeric
                )
                if elements is not None:
                    elements = np.array(elements)
                self._observe_type_labels(fields, timestep)
                return atoms, elements

        # Reference path after native ValueError or a mismatched native row count.
        # Other backend exceptions are not swallowed as successful fallback.
        try:
            if not self._usecols:
                atoms = np.empty((natoms, 0), dtype=self.dtype)
                elements = None
            elif not self.has_elements:
                # comments=None: '#' is ordinary text in dump atom rows (REV-IO-4).
                atoms = np.loadtxt(
                    lines,
                    dtype=self.dtype,
                    usecols=self._usecols,
                    ndmin=2,
                    comments=None,
                )
                elements = None
            else:
                width = max(1, max(len(row[self._element_col]) for row in fields))
                row_dtype = [
                    (
                        f'c{k}',
                        f'U{width}'
                        if self.raw_columns[i] in STRING_COLUMNS
                        else self.dtype,
                    )
                    for k, i in enumerate(self._usecols)
                ]
                rec = np.loadtxt(
                    lines,
                    dtype=row_dtype,
                    usecols=self._usecols,
                    ndmin=1,
                    comments=None,
                )
                names = rec.dtype.names
                elements = rec[names[self._element_pos]]
                # Fixed-width str array: ~8 bytes/atom for 2-letter symbols,
                # and elements still compare/hash like Python str.
                width = max(1, int(np.char.str_len(elements).max()))
                elements = elements.astype(f'U{width}')
                atoms = np.empty((len(rec), n_numeric), dtype=self.dtype)
                for j, k in enumerate(self._numeric_pos):
                    atoms[:, j] = rec[names[k]]
        except ValueError as e:
            raise ValueError(
                f"{self.filepath}: malformed atom block at step {timestep}: {e}"
            ) from None

        if len(atoms) != natoms:
            raise ValueError(
                f"{self.filepath}: frame at step {timestep} has {len(atoms)} atom lines, "
                f"expected {natoms} (truncated dump?)"
            )
        self._observe_type_labels(fields, timestep)
        return atoms, elements


class DumpIndex:
    """Per-frame metadata bound to the source/header contract of DumpReader.index().

    Arrays have length n_frames; `times` holds the 'ITEM: TIME' value of each
    frame and NaN for frames without one. A manually built index is unbound by default
    and cannot be read through DumpReader.read_frame; use reader.index() for
    validated source provenance. Reader compatibility excludes atom projections,
    dtypes, parsing backends and frame-selection limits.
    """

    # Accumulate scan results before converting them to compact typed arrays.
    def __init__(self, *, source_signature=None, header_contract=None):
        """Create a metadata builder, optionally bound by the scanning reader."""
        self._rows = []
        self._source_signature = source_signature
        self._header_contract = header_contract

    # Append one frame's metadata and half-open atom-payload byte interval.
    def add(
        self, timestep, natoms, box, block_start, block_end, *, cell=None, time=None
    ):
        """Append source metadata and the half-open byte span of one atom block."""
        self._rows.append((timestep, natoms, box, block_start, block_end, cell, time))

    # Seal the builder once, releasing row tuples; consumers treat the public
    # arrays as read-only even though NumPy write protection is not enforced.
    def finalize(self):
        """Convert accumulated rows to typed arrays once and return this index."""
        rows = self._rows
        self.timesteps = np.array([r[0] for r in rows], dtype=np.int64)
        self.natoms = np.array([r[1] for r in rows], dtype=np.int64)
        self.boxes = np.array([r[2] for r in rows], dtype=np.float64).reshape(-1, 3, 2)
        self.block_start = np.array([r[3] for r in rows], dtype=np.int64)
        self.block_end = np.array([r[4] for r in rows], dtype=np.int64)
        # Retain the authoritative cell, never reconstruct it from bare bounds.
        self.cells = (
            tuple(r[5] for r in rows) if rows and rows[0][5] is not None else None
        )
        self.times = np.array(
            [np.nan if r[6] is None else r[6] for r in rows], dtype=np.float64
        )
        del self._rows
        return self

    # Frame count is available after finalization, including for an empty file.
    def __len__(self):
        """Return the frame count of a finalized index."""
        return len(self.timesteps)


# Default memory budget for LazyFrames' parsed-frame cache.
DEFAULT_CACHE_BYTES = 128 * 1024**2

# Distinguish omitted view limits from explicit overrides (including None/0).
_INHERIT_READER_LIMIT = object()


class _FrameStore:
    """
    Parsed-frame cache shared by a LazyFrames and all of its slices.

    LazyFrames disables caching (`keep`) when its estimated frame storage
    exceeds the budget. The estimate assumes two-character labels; longer
    labels can exceed it, in which case insertion's actual-size check can
    leave only part of the view cached. Object/geometry overhead is excluded.
    """

    # Own the reader/index/cache once; slices reuse this same store and transform.
    def __init__(self, reader, index, cache_bytes, transform):
        """Create the cache, budget and optional load transform shared by all views."""
        self.reader = reader
        self.index = index
        self.cache_bytes = cache_bytes
        self.keep = True
        self.transform = transform
        self.cache = {}
        self.cached_bytes = 0
        self._lock = threading.Lock()

    # Check source freshness even on cache hits, then load/transform on misses.
    # Returned frame dicts/arrays are shared references, not defensive copies.
    # The lock protects insertion/accounting; concurrent misses may both parse.
    def get(self, k):
        """Return a source-checked frame, transforming misses and caching if allowed."""
        self.reader._check_source()
        fr = self.cache.get(k)
        if fr is not None:
            return fr
        fr = self.reader.read_frame(self.index, k)
        if self.transform is not None:
            fr = self.transform(fr)
        nbytes = fr['atoms'].nbytes + (
            fr['elements'].nbytes if fr['elements'] is not None else 0
        )
        with self._lock:
            if (
                self.keep
                and k not in self.cache
                and self.cached_bytes + nbytes <= self.cache_bytes
            ):
                self.cache[k] = fr
                self.cached_bytes += nbytes
        return fr

    # Invalidate transformed frames across all views; budget/policy are unchanged.
    # Transform changes and clearing are intended outside an active shared pass.
    def clear(self):
        """Release cached frames for every view without changing the cache policy."""
        self.cache.clear()
        self.cached_bytes = 0


class LazyFrames(Sequence):
    """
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
    """

    # Root views choose source positions and all-or-nothing cache policy. Slices
    # inherit the store rather than allocating a second budget or reindexing.
    def __init__(
        self,
        reader,
        index=None,
        cache_bytes=DEFAULT_CACHE_BYTES,
        stride=_INHERIT_READER_LIMIT,
        max_frames=_INHERIT_READER_LIMIT,
        transform=None,
        _store=None,
        _positions=None,
    ):
        """Build a limited root view or reuse an existing store for a lazy slice."""
        new_store = _store is None
        if new_store:
            if stride is _INHERIT_READER_LIMIT:
                stride = reader.stride
            if max_frames is _INHERIT_READER_LIMIT:
                max_frames = reader.max_frames
            stride, max_frames = _validate_frame_limits(stride, max_frames)
            index = reader.index() if index is None else index
            _store = _FrameStore(reader, index, cache_bytes, transform)
            _positions = range(0, len(index), stride)
            if max_frames:
                _positions = _positions[:max_frames]
        self._store = _store
        self._positions = _positions
        self._shared = None
        if new_store:
            _store.keep = self.fits_in_cache

    # Length reflects the selected view, not the complete source index.
    def __len__(self):
        """Return the number of source positions selected by this view."""
        return len(self._positions)

    # Range indexing supplies negative-index/bounds behavior; slicing stays lazy
    # and shares cached frame objects with its parent view.
    def __getitem__(self, i):
        """Load an indexed frame or return a lazy slice sharing the same cache."""
        if isinstance(i, slice):
            return LazyFrames(None, _store=self._store, _positions=self._positions[i])
        return self._store.get(self._positions[i])

    # Only this view's active context redirects iteration to shared delivery;
    # random access and independently constructed slices continue loading normally.
    def __iter__(self):
        """Iterate in view order, subscribing to its shared producer when active."""
        shared = self._shared
        if shared is not None:
            return shared.subscribe()
        return self._iter_range(0, len(self._positions))

    # Yield a half-open interval in view coordinates through the shared store.
    def _iter_range(self, begin, end):
        """Load a half-open interval in view coordinates without shared delivery."""
        get = self._store.get
        for k in self._positions[begin:end]:
            yield get(k)

    @contextmanager
    def shared_pass(self, depth=4):
        """
        While active, every iteration over this view (from any thread) is fed
        by one producer that loads each shared position and hands the same
        frame object to all subscribers registered for that position.

        An iterator opened after the producer has moved on reads the frames it
        missed on its own, then joins; each completed iterator still sees every
        frame in order. Replays can therefore add reads beyond the producer's
        count. At most `depth` deliveries queue per iterator, in addition to
        the cache and frames currently held by producers/consumers.
        Random access and slices are unaffected.
        """
        # Context exit disables new subscriptions and requests producer shutdown.
        # Consumers should finish/close their iterators while the context is live;
        # this context does not turn cancellation into a synthetic successful EOF.
        if depth < 1:
            raise ValueError('shared_pass depth must be >= 1')
        shared = _SharedPass(self, depth)
        self._shared = shared
        try:
            yield shared
        finally:
            self._shared = None
            shared.shutdown()

    def set_transform(self, transform):
        """Apply transform(frame) -> frame to every frame on load; clears the cache."""
        # Transform replacement affects slices too because they share the store.
        self._store.transform = transform
        self._store.clear()

    @property
    # Expose the source reader/layout without triggering atom parsing.
    def reader(self):
        """Expose the shared source reader without loading atom payloads."""
        return self._store.reader

    @property
    # Return selected source step labels, not elapsed time or inferred MD duration.
    def timesteps(self):
        """Return selected source step labels, not inferred elapsed MD time."""
        return self._store.index.timesteps[list(self._positions)]

    @property
    def boxes(self):
        """(n_frames, 3, 2) box bounds, from the index (no atom parsing)."""
        return self._store.index.boxes[list(self._positions)]

    @property
    def times(self):
        """Elapsed MD time per selected frame from 'ITEM: TIME' (NaN where absent)."""
        return self._store.index.times[list(self._positions)]

    @property
    def estimated_bytes(self):
        """Estimate array bytes for this view, assuming two-character element labels."""
        natoms = self._store.index.natoms[list(self._positions)]
        return int(self._store.reader.frame_nbytes(int(natoms.sum())))

    @property
    # Report the shared store's configured array-memory budget in bytes.
    def cache_bytes(self):
        """Return the array-memory budget shared by this view and its slices."""
        return self._store.cache_bytes

    @property
    # Estimate whether this view fits; root construction fixes the store policy.
    # A smaller slice does not retroactively enable its parent's disabled cache.
    def fits_in_cache(self):
        """Report whether this view's estimated array storage fits the shared budget."""
        return self.estimated_bytes <= self._store.cache_bytes


_END = object()


# Queue envelope preserves a producer exception for re-raising by each consumer.
class _Failure:
    """Carry a producer exception through subscriber queues for re-raising."""

    # Keep the original exception rather than replacing it with a success marker.
    def __init__(self, exc):
        """Retain the original exception rather than a successful end marker."""
        self.exc = exc


# One bounded delivery queue per active iterator provides producer backpressure.
class _Subscriber:
    """Bound one iterator's queued frames and expose cooperative cancellation."""

    # Closed is a cancellation signal checked during timed producer queue writes.
    def __init__(self, depth):
        """Create an open subscription with at most depth queued deliveries."""
        self.queue = queue.Queue(maxsize=depth)
        self.closed = False

    # Retry full queues until delivery, explicit iterator closure or global stop.
    # A still-open slow consumer intentionally throttles the shared producer.
    def put(self, item, stop):
        """Deliver with backpressure until accepted, closed or globally cancelled."""
        # Poll so explicit subscription closure or global shutdown can interrupt
        # backpressure; a paused but still-open consumer can still throttle us.
        while not self.closed and not stop.is_set():
            try:
                self.queue.put(item, timeout=0.05)
                return
            except queue.Full:
                continue

    # Cancel this subscription and release queued frame references; other
    # subscribers remain active and their queues are not drained here.
    def close(self):
        """Cancel this subscription and release its queued frame references."""
        self.closed = True
        try:
            while True:
                self.queue.get_nowait()
        except queue.Empty:
            pass


class _SharedPass:
    """Producer/subscriber state behind LazyFrames.shared_pass()."""

    # Own producer progress, subscription membership and a cooperative stop event.
    # The membership/progress lock is not held while parsing or blocking on queues.
    def __init__(self, view, depth):
        """Initialize cooperative producer state for one view and bounded consumers."""
        self._view = view
        self._depth = depth
        self._lock = threading.Lock()
        self._subs = []
        self._next = 0  # position the producer parses next
        self._producer = None
        self._stop = threading.Event()
        self.frames_parsed = 0

    # Defer actual registration until the iterator is advanced, not merely made.
    def subscribe(self):
        """Yield every frame, deferring subscription registration until first advance."""
        # Register only on first next(). Closing an unstarted generator otherwise
        # never enters _consume's finally and leaves a permanently full queue.
        yield from self._subscribe_started()

    # Atomically join at the next producer position; late arrivals replay earlier
    # frames independently, or the whole view if production has already finished.
    def _subscribe_started(self):
        """Register at current producer progress or return an independent replay."""
        n = len(self._view)
        with self._lock:
            start = self._next
            if start >= n or self._stop.is_set():
                sub = None
            else:
                sub = _Subscriber(self._depth)
                self._subs.append(sub)
                if self._producer is None:
                    self._producer = threading.Thread(target=self._produce, daemon=True)
                    self._producer.start()
        if sub is None:
            return self._view._iter_range(0, n)
        return self._consume(sub, start)

    # Replay the missed prefix, consume shared frames in order, and always cancel
    # on exhaustion/error/explicit generator close. Failure envelopes re-raise.
    def _consume(self, sub, start):
        """Replay missed frames, consume deliveries and always close the subscription."""
        try:
            # Frames parsed before this iterator joined are read independently.
            yield from self._view._iter_range(0, start)
            while True:
                item = sub.queue.get()
                if item is _END:
                    return
                if isinstance(item, _Failure):
                    raise item.exc
                yield item
        finally:
            sub.close()

    # Parse once per shared position and fan out the same read-only-by-contract
    # frame object. Completion and failures are distinct queue messages; if all
    # subscribers close, a future subscriber may restart at the saved position.
    def _produce(self):
        """Fan out parsed frames, completion or failures to currently open consumers."""
        get = self._view._store.get
        positions = self._view._positions
        n = len(positions)
        try:
            while True:
                with self._lock:
                    self._subs = [s for s in self._subs if not s.closed]
                    i = self._next
                    if self._stop.is_set() or not self._subs:
                        self._producer = None  # a later subscriber restarts from _next
                        return
                    if i >= n:
                        finished, self._subs, self._producer = self._subs, [], None
                        break
                fr = get(positions[i])
                self.frames_parsed += 1
                with self._lock:
                    # Advancing _next and snapshotting under one lock: a subscriber
                    # either joined in time to receive frame i here, or starts at i+1.
                    self._next = i + 1
                    targets = [s for s in self._subs if not s.closed]
                for s in targets:
                    s.put(fr, self._stop)
            for s in finished:
                s.put(_END, self._stop)
        except BaseException as e:
            with self._lock:
                failed, self._subs, self._producer = self._subs, [], None
            for s in failed:
                s.put(_Failure(e), self._stop)

    # Request cancellation and wait at most five seconds; this is cooperative,
    # not forced thread termination, and cannot interrupt an in-progress file read.
    def shutdown(self):
        """Request cooperative stop and wait up to five seconds for the producer."""
        self._stop.set()
        producer = self._producer
        if producer is not None:
            producer.join(timeout=5)


def parse_log(filepath):
    # Column name normalization map: LAMMPS uses different names depending
    # on thermo_style settings and unit system. This maps all variants to
    # consistent short keys used throughout the analysis functions.
    NORM = {
        'step': 'step',
        'temp': 'temp',
        'temperature': 'temp',
        'c_temp_mobile': 'temp',  # Custom compute for mobile atoms (NVT)
        'poteng': 'pe',
        'pe': 'pe',
        'kineng': 'ke',
        'ke': 'ke',
        'toteng': 'etotal',
        'etotal': 'etotal',
        'press': 'press',
        'pressure': 'press',
        'pxx': 'pxx',
        'pyy': 'pyy',
        'pzz': 'pzz',  # Stress tensor components
        'volume': 'vol',
        'vol': 'vol',
        'density': 'density',
    }

    block_kinds = []

    # Freeze a completed table and append its captured MD/minimization identity
    # in the same order as raw_blocks, independently of printable stage labels.
    def _as_block(headers, rows, stages):
        """Materialize one table and record its captured MD/minimization identity."""
        # Nested float lists cost ~32 bytes/value; keep finished blocks as ndarrays.
        block_kinds.append(block_kind)
        return (headers, np.array(rows, dtype=np.float64), stages)

    blocks = []  # Accumulated thermo blocks: [(headers, ndarray, stages), ...]
    current_headers = None  # Column names for the current thermo block
    current_data = []  # Rows of numeric data for the current block
    current_stages = []  # Stage label for each row in the current block
    reading = False  # True when inside a thermo data block
    stage = "init"  # Current simulation stage label
    stage_times = {}  # Accumulated wall time per stage (seconds)
    kind = 'md'
    block_kind = 'md'
    unit_system = None
    timestep = None
    unresolved_timestep = False

    # Only explicit echoed units/timestep commands establish time provenance.
    # A later unresolved timestep invalidates dt_fs until a numeric echo resolves
    # it; mixed units or changing numeric dt cannot share this single timeline.
    with open(filepath, 'r') as fh:
        for lineno, raw in enumerate(fh, 1):
            line = raw.strip()
            low = line.lower()
            if low.startswith('units '):
                unit = line.split()[1]
                if unit not in ('metal', 'real'):
                    raise ValueError(
                        f"{filepath}: unsupported units style {unit!r}; supported: metal, real"
                    )
                if unit_system is not None and unit_system != unit:
                    raise ValueError(
                        f"{filepath}: mixed units styles require separate thermo histories"
                    )
                unit_system = unit
            if low.startswith('timestep '):
                try:
                    value = float(line.split()[1])
                except ValueError:
                    # LAMMPS may echo the substituted numeric command next.
                    unresolved_timestep = True
                else:
                    if not np.isfinite(value) or value <= 0:
                        raise ValueError(
                            f"{filepath}: timestep must be finite and positive"
                        )
                    if timestep is not None and timestep != value:
                        raise ValueError(
                            f"{filepath}: changing timestep requires separate thermo timelines"
                        )
                    timestep = value
                    unresolved_timestep = False

            # Warnings may be interleaved with a running thermo table. They are
            # diagnostics, not a table terminator or a simulation-stage marker.
            if line.startswith('WARNING'):
                continue

            # A numeric first token identifies a candidate thermo record only
            # within an active Step-headed table. Validate before keyword-based
            # stage/terminator detection so a corrupt cell such as 'minimize'
            # cannot disguise a data row as a command. Invalid numeric-leading
            # records cannot escape checks by later MD-block selection.
            if reading and current_headers and line:
                fields = line.split()
                try:
                    float(fields[0])
                except ValueError:
                    pass  # Text diagnostics retain the legacy handling below.
                else:
                    context = (
                        f"{filepath}:{lineno}: malformed thermo row for header "
                        f"{' '.join(current_headers)!r}; expected "
                        f"{len(current_headers)} numeric columns"
                    )
                    if len(fields) != len(current_headers):
                        raise ValueError(f"{context}, got {len(fields)}; row={line!r}")
                    try:
                        values = [float(field) for field in fields]
                    except ValueError as exc:
                        raise ValueError(
                            f"{context}; nonnumeric value; row={line!r}"
                        ) from exc
                    # Rows are float64; from 2**53 on, adjacent signed-64-bit
                    # counters collapse to one value and elapsed steps become
                    # wrong. Same rule as the execution layer (application._steps):
                    # finite, integral, abs < 2**53, or reject (REV-IO-5).
                    step = values[0]  # a thermo header always starts with Step
                    if not (
                        np.isfinite(step)
                        and step == np.trunc(step)
                        and abs(step) < 2**53
                    ):
                        raise ValueError(
                            f"{filepath}:{lineno}: thermo Step {fields[0]!r} is not an "
                            "integral counter with abs(Step) < 2**53; float64 cannot "
                            f"represent it exactly; row={line!r}"
                        )
                    current_data.append(values)
                    current_stages.append(stage)
                    continue

            # --- Stage detection ---
            # LAMMPS input scripts often print stage markers via 'print' commands.
            # We look for keywords to classify the current simulation phase.
            if (
                low.startswith('minimize ')
                or low.startswith('setting up ')
                and 'minimization' in low
            ):
                kind, stage = 'minimize', 'minimize'
            elif (
                low.startswith('run ') or low.startswith('setting up ') and 'run' in low
            ):
                kind = 'md'
                if stage == 'minimize':
                    stage = 'md'
            if 'stage 0' in low or (
                'spin' in low and ('equil' in low or 'stage' in low)
            ):
                stage = 'spin_eq'  # MC spin equilibration phase
            elif 'stage 1' in low or 'minimiz' in low:
                stage = 'minimize'  # Energy minimization (CG, FIRE, etc.)
            elif 'stage 2' in low or 'equilibrat' in low:
                stage = 'equilibrate'  # NVT/NPT equilibration
            elif 'stage 3' in low or 'oxidat' in low:
                stage = 'oxidation'  # Production oxidation run

            # --- Loop time extraction ---
            # After each 'run' command, LAMMPS prints: "Loop time of X.XX on N procs..."
            # This gives the wall-clock time for that run segment.
            if line.startswith('Loop time of'):
                parts = line.split()
                try:
                    loop_time = float(parts[3])  # Wall time in seconds
                    stage_times[stage] = stage_times.get(stage, 0) + loop_time
                except (ValueError, IndexError):
                    pass

            # --- Thermo header detection ---
            # A thermo header line begins with 'Step' (pressure-only is valid).
            # When found, we start reading numeric data rows.
            if line.split() and line.split()[0] == 'Step' and len(line.split()) > 1:
                if reading and current_data:
                    # Save the previous thermo block before starting a new one
                    blocks.append(
                        _as_block(current_headers, current_data, current_stages)
                    )
                # Start a new thermo block with the detected column headers
                current_headers = line.split()
                current_data = []
                current_stages = []
                block_kind = kind
                reading = True
                continue

            # --- End of thermo block ---
            # Thermo blocks end when LAMMPS prints a summary line, error,
            # or starts a new command (minimize, etc.).
            if reading and (
                'Loop time' in line
                or line.startswith('ERROR')
                or 'cg style' in low
                or 'minimize' in low
            ):
                if current_data:
                    blocks.append(
                        _as_block(current_headers, current_data, current_stages)
                    )
                reading = False
                current_headers = None
                continue

            # Numeric-leading rows were consumed or rejected above. Preserve
            # the legacy same-width text terminator; other text/blank lines are
            # not assumed to be thermo observations or new supported formats.
            if (
                reading
                and current_headers
                and len(line.split()) == len(current_headers)
            ):
                if current_data:
                    blocks.append(
                        _as_block(current_headers, current_data, current_stages)
                    )
                reading = False
                current_headers = None

    # Capture the last thermo block if the file ends during data reading
    if reading and current_data:
        blocks.append(_as_block(current_headers, current_data, current_stages))

    if not blocks:
        return None  # No thermo data found in the entire log file

    # Keep raw blocks exactly as written. Optimizer iterations are not physical
    # MD time even when their thermo_style happens to match the MD layout.
    # Source block IDs remain stable after filtering; compatible headers are
    # chosen from the longest MD table (or optimizer tables only if no MD exists).
    # elapsed_md_steps sums within-MD-block deltas, not unknown inter-block gaps.
    md_blocks = [(i, b) for i, b in enumerate(blocks) if block_kinds[i] == 'md']
    candidates = md_blocks or list(enumerate(blocks))
    headers = max(candidates, key=lambda item: len(item[1][1]))[1][0]
    selected = [(i, b) for i, b in candidates if b[0] == headers]
    merged_data, stages, block_ids, elapsed = [], [], [], []
    timeline_valid = bool(md_blocks)
    if any(kind == 'minimize' for kind in block_kinds[: selected[-1][0]]):
        # Even after optimizer rows are excluded, the absolute Step counter can
        # contain optimizer iterations. Only elapsed_md_steps removes that gap.
        timeline_valid = False
    elapsed_step = 0.0
    elapsed_offsets = {}
    previous_md_end = None
    for bi, (hdr, data, _) in md_blocks:
        step_column = hdr.index('Step')
        steps = data[:, step_column]
        if np.any(np.diff(steps) < 0) or (
            previous_md_end is not None and steps[0] < previous_md_end
        ):
            timeline_valid = False
        elapsed_offsets[bi] = elapsed_step
        elapsed_step += float(steps[-1] - steps[0])
        previous_md_end = steps[-1]
    si = headers.index('Step')
    previous = None
    for bi, (hdr, data, stg) in selected:
        if np.any(np.diff(data[:, si]) < 0):
            timeline_valid = False
        local = data[:, si] - data[0, si]
        # Only identical adjacent boundary records can be safely coalesced.
        start = 0
        if previous is not None:
            if data[0, si] < previous[si]:
                timeline_valid = False
            elif data[0, si] == previous[si]:
                if np.array_equal(previous, data[0]) and block_kinds[bi] == 'md':
                    start = 1
                else:
                    timeline_valid = False
        merged_data.append(data[start:])
        stages.extend(stg[start:])
        block_ids.extend([bi] * len(data[start:]))
        elapsed.extend((elapsed_offsets.get(bi, 0.0) + local[start:]).tolist())
        previous = data[-1]
    arr = np.concatenate(merged_data)
    if not timeline_valid:
        warnings.warn(
            f"{filepath}: ambiguous/reset or non-MD thermo step timeline; "
            "source rows retained, do not interpret step as elapsed MD time",
            RuntimeWarning,
        )
    omitted = len(blocks) - len(selected)
    if omitted:
        warnings.warn(
            f"{filepath}: excluded {omitted} minimization/incompatible thermo block(s) "
            "from MD arrays; all source data remain in raw_blocks",
            RuntimeWarning,
        )

    # Build the result dict with normalized column keys
    result = {
        'headers': headers,
        'stages': stages,
        'stage_times': stage_times,
        'raw_blocks': blocks,
        'block_kinds': block_kinds,
        'block_ids': np.array(block_ids, dtype=np.int64),
        'timeline_valid': timeline_valid,
        'elapsed_md_steps': np.array(elapsed) if md_blocks else None,
        'unit_system': unit_system,
        'timestep': (
            timestep if timestep is not None and not unresolved_timestep else None
        ),
        'dt_fs': (
            timestep * (1000.0 if unit_system == 'metal' else 1.0)
            if timestep is not None
            and unit_system is not None
            and not unresolved_timestep
            else None
        ),
    }
    if unresolved_timestep:
        warnings.warn(
            f"{filepath}: unresolved timestep command in log; supply confirmed input metadata",
            RuntimeWarning,
        )

    # Two columns sharing one normalized key would overwrite each other and the
    # last would win silently. Raising keeps every valid log's keys unchanged.
    owners = {}
    for i, h in enumerate(headers):
        # Normalize: 'PotEng' -> 'pe', 'TotEng' -> 'etotal', etc.
        key = NORM.get(h.lower(), h.lower())
        if key in owners:
            raise ValueError(
                f"{filepath}: thermo block {selected[0][0]}: alias collision: columns "
                f"{headers[owners[key]]!r} and {h!r} both normalize to {key!r}; "
                "use distinct thermo columns"
            )
        owners[key] = i
        result[key] = arr[:, i]

    return result


def parse_data_file(filepath):
    """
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
    """
    atoms, box, masses, _ = _parse_data_file(filepath)
    return atoms, box, masses


def read_data_file(filepath, *, pbc=None):
    """Read stored Cartesian atoms, physical Box, masses and explicit species.

    Restricted ``xy xz yz`` tilt is supported. Data-file bounds are already
    physical, unlike enclosing dump bounds; image flags are validated but do
    not unwrap coordinates. PBC remains unknown unless explicitly supplied.
    """
    atoms, cell, masses, species = _parse_data_file(
        filepath, box_model=True, pbc=pbc, collect_species=True
    )
    return {'atoms': atoms, 'cell': cell, 'masses': masses, 'species': species}


def _parse_data_file(filepath, *, box_model=False, pbc=None, collect_species=False):
    """Share structural validation while preserving the legacy geometry contract."""
    # This is a structural subset reader: topology/velocities are not returned,
    # charge/molecule/image fields are validated but not used to unwrap positions.
    # Box bounds carry no PBC flags or unit style; callers must obtain those from
    # run metadata rather than infer them from lengths or numeric mass values.
    atoms, bounds, masses = [], {}, {}
    tilt = None
    mass_comments = []
    section, atom_style, declared_atoms, declared_types = None, None, None, None
    seen_ids = set()
    saw_masses = False
    # style -> (required fields, type column, xyz start)
    styles = {
        'atomic': (5, 1, 2),
        'charge': (6, 1, 3),
        'full': (7, 2, 4),
        'molecular': (6, 2, 3),
        'bond': (6, 2, 3),
        'angle': (6, 2, 3),
    }
    with open(filepath, 'r') as f:
        next(f, None)  # LAMMPS always reserves the first line for a title.
        for lineno, line in enumerate(f, 2):
            body, _, comment = line.partition('#')
            stripped = body.strip()
            if not stripped:
                continue
            parts = stripped.split()
            if any(
                token in parts for token in ('avec', 'bvec', 'cvec', 'abc', 'origin')
            ):
                raise ValueError(
                    f"{filepath}:{lineno}: triclinic data boxes are not supported"
                )
            if any(token in parts for token in ('xy', 'xz', 'yz')):
                if not box_model:
                    raise ValueError(
                        f"{filepath}:{lineno}: triclinic data boxes are not supported"
                    )
                if (
                    len(parts) != 6
                    or parts[-3:] != ['xy', 'xz', 'yz']
                    or section is not None
                ):
                    raise ValueError(
                        f"{filepath}:{lineno}: malformed restricted triclinic tilt line"
                    )
                try:
                    values = tuple(map(float, parts[:3]))
                except ValueError:
                    raise ValueError(f"{filepath}:{lineno}: invalid box tilt") from None
                if tilt is not None or not np.isfinite(values).all():
                    raise ValueError(f"{filepath}:{lineno}: invalid/duplicate box tilt")
                tilt = values
                continue
            if len(parts) == 2 and parts[1] == 'atoms':
                try:
                    declared_atoms = int(parts[0])
                except ValueError:
                    raise ValueError(
                        f"{filepath}:{lineno}: invalid atom count {parts[0]!r}"
                    ) from None
                if declared_atoms < 0:
                    raise ValueError(f"{filepath}:{lineno}: negative atom count")
                continue
            if len(parts) == 3 and parts[1:] == ['atom', 'types']:
                try:
                    declared_types = int(parts[0])
                except ValueError:
                    raise ValueError(
                        f"{filepath}:{lineno}: invalid atom type count {parts[0]!r}"
                    ) from None
                if declared_types < 0:
                    raise ValueError(f"{filepath}:{lineno}: negative atom type count")
                continue
            bound_names = ('xlo', 'xhi', 'ylo', 'yhi', 'zlo', 'zhi')
            if (
                box_model
                and any(token in bound_names for token in parts)
                and not (
                    len(parts) == 4
                    and parts[-2:] in (['xlo', 'xhi'], ['ylo', 'yhi'], ['zlo', 'zhi'])
                )
            ):
                raise ValueError(f"{filepath}:{lineno}: malformed box bounds")
            if len(parts) == 4 and parts[-2:] in (
                ['xlo', 'xhi'],
                ['ylo', 'yhi'],
                ['zlo', 'zhi'],
            ):
                axis = parts[-2][0]
                try:
                    values = list(map(float, parts[:2]))
                except ValueError:
                    raise ValueError(
                        f"{filepath}:{lineno}: invalid box bounds {' '.join(parts[:2])!r}"
                    ) from None
                if (
                    axis in bounds
                    or not np.isfinite(values).all()
                    or values[1] <= values[0]
                ):
                    raise ValueError(
                        f"{filepath}:{lineno}: invalid/duplicate box bounds"
                    )
                bounds[axis] = values
                continue
            if stripped[0].isalpha():
                # Every section header ends the previous section, including
                # coefficient/topology sections that this API does not return.
                if re.fullmatch(
                    r'[A-Za-z][A-Za-z0-9]*(?: [A-Za-z][A-Za-z0-9]*)*', stripped
                ):
                    section = stripped
                    if section == 'Masses':
                        saw_masses = True
                    if section == 'Atoms':
                        atom_style = (
                            comment.strip().split()[0] if comment.strip() else None
                        )
                        if atom_style is not None and atom_style not in styles:
                            raise ValueError(
                                f"{filepath}:{lineno}: unsupported atom style {atom_style!r}"
                            )
                    continue
            try:
                if section == 'Masses':
                    if len(parts) != 2:
                        raise ValueError('mass row must contain type and mass')
                    tid, mass = int(parts[0]), float(parts[1])
                    if tid <= 0 or tid in masses or not np.isfinite(mass) or mass <= 0:
                        raise ValueError('invalid/duplicate mass')
                    if declared_types is not None and tid > declared_types:
                        raise ValueError('mass type exceeds declared atom types')
                    masses[tid] = mass
                    if collect_species:
                        mass_comments.append((tid, comment, lineno))
                elif section == 'Atoms':
                    if atom_style is None:
                        if len(parts) in (5, 8):
                            atom_style = 'atomic'
                        elif len(parts) in (6, 9):
                            atom_style = 'charge'
                            warnings.warn(
                                f"{filepath}:{lineno}: unlabelled six-field Atoms layout "
                                "guessed as charge; specify Atoms # charge to disambiguate molecular style",
                                RuntimeWarning,
                            )
                        else:
                            raise ValueError(
                                'ambiguous Atoms layout; specify an atom style'
                            )
                    required, type_col, xyz_col = styles[atom_style]
                    if len(parts) not in (required, required + 3):
                        raise ValueError(
                            f'wrong field count for atom style {atom_style}'
                        )
                    aid, tid = int(parts[0]), int(parts[type_col])
                    xyz = list(map(float, parts[xyz_col : xyz_col + 3]))
                    if (
                        aid <= 0
                        or aid in seen_ids
                        or tid <= 0
                        or not np.isfinite(xyz).all()
                    ):
                        raise ValueError(
                            'invalid/duplicate atom ID, type or coordinates'
                        )
                    if int(float(aid)) != aid or int(float(tid)) != tid:
                        raise ValueError(
                            'atom ID/type precision loss in float64 output'
                        )
                    if declared_types is not None and tid > declared_types:
                        raise ValueError('atom type exceeds declared atom types')
                    if len(parts) == required + 3:
                        [int(value) for value in parts[-3:]]
                    # Validate fields intentionally not returned (charge/molecule).
                    if atom_style == 'charge':
                        if not np.isfinite(float(parts[2])):
                            raise ValueError('invalid atom charge')
                    elif type_col == 2:
                        int(parts[1])
                        if atom_style == 'full' and not np.isfinite(float(parts[3])):
                            raise ValueError('invalid atom charge')
                    seen_ids.add(aid)
                    atoms.append([aid, tid, *xyz])
            except (ValueError, OverflowError) as exc:
                raise ValueError(
                    f"{filepath}:{lineno}: malformed {section} row: {exc}"
                ) from None
    if declared_atoms is not None and len(atoms) != declared_atoms:
        raise ValueError(
            f"{filepath}: atom count mismatch: read {len(atoms)}, declared {declared_atoms}"
        )
    if saw_masses and declared_types is not None and len(masses) != declared_types:
        raise ValueError(
            f"{filepath}: Masses count mismatch: read {len(masses)}, declared {declared_types}"
        )
    if bounds and len(bounds) != 3:
        raise ValueError(f"{filepath}: incomplete box bounds")
    box = [bounds[axis] for axis in 'xyz'] if bounds else []
    box = np.array(box, dtype=float).reshape(-1, 2)
    if box_model:
        from lammpkeeper.io import Box

        if box.shape != (3, 2):
            raise ValueError(f"{filepath}: complete physical box bounds are required")
        box = Box(
            box[:, 0],
            box[:, 1],
            tilt=(0.0, 0.0, 0.0) if tilt is None else tilt,
            pbc=pbc,
        )
    labels = {}
    for tid, comment, lineno in mass_comments:
        label = _mass_species_label(comment, filepath, lineno)
        if label is not None:
            labels[tid] = label
    return (np.array(atoms, dtype=float).reshape(-1, 5), box, masses, labels)


def _mass_species_label(comment, filepath, lineno):
    """Extract only an exact single label or species= label, warning on ambiguity."""
    if not comment.strip():
        return None
    tokens = comment.split()
    label = None
    if len(tokens) == 1:
        token = tokens[0]
        label = (
            (token[len('species=') :] or None)
            if token.startswith('species=')
            else token
        )
    if label is None:
        warnings.warn(
            f"{filepath}:{lineno}: ambiguous Masses species comment "
            f"{comment.strip()!r}; ignoring label",
            RuntimeWarning,
            stacklevel=3,
        )
    return label


def parse_data_species(filepath):
    """Extract exact Masses comment labels after validating the data structure.

    Only ``# A`` and ``# species=A`` assign labels. Missing comments are
    unresolved; ambiguous comments warn rather than guessing from chemical mass.
    Sparse numeric IDs and the existing ``parse_data_file`` return stay intact.
    """
    _, _, _, labels = _parse_data_file(filepath, collect_species=True)
    return labels


def parse_run_manifest(filepath):
    """Read schema-1 groups/provenance and verify explicitly referenced SHA-256s.

    No manifest is discovered or written automatically. LAMMPS identity/physics
    fields are not allowed top-level metadata. Relative hash paths resolve from
    the manifest directory, including explicit parent-directory references.
    """
    path = Path(filepath).resolve()

    def unique_object(pairs):
        """Reject duplicate JSON keys at any nesting depth instead of overwriting."""
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"{path}: manifest duplicate JSON key {key!r}")
            result[key] = value
        return result

    def reject_constant(value):
        """Reject non-JSON NaN/infinity constants accepted by Python's decoder."""
        raise ValueError(f"{path}: manifest invalid JSON constant {value!r}")

    with path.open('r', encoding='utf-8') as stream:
        try:
            payload = json.load(
                stream, object_pairs_hook=unique_object, parse_constant=reject_constant
            )
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}: malformed manifest JSON: {exc}") from None
    if not isinstance(payload, dict):
        raise ValueError(f"{path}: manifest must be a JSON object")
    allowed = {'schema_version', 'species_groups', 'domain', 'system', 'provenance'}
    unknown = set(payload) - allowed
    if unknown:
        raise ValueError(
            f"{path}: manifest unknown/duplicated LAMMPS fields: {sorted(unknown)}"
        )
    version = payload.get('schema_version')
    if type(version) is not int or version != 1:
        raise ValueError(f"{path}: manifest schema_version must be integer 1")
    groups = payload.setdefault('species_groups', {})
    if not isinstance(groups, dict):
        raise ValueError(f"{path}: manifest species_groups must be an object")
    for name, members in groups.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{path}: manifest group names must be nonblank strings")
        if (
            not isinstance(members, list)
            or not members
            or any(type(tid) is not int or tid <= 0 for tid in members)
        ):
            raise ValueError(
                f"{path}: manifest group {name!r} requires a nonempty list of positive integer IDs"
            )
    if 'domain' in payload and not isinstance(payload['domain'], str):
        raise ValueError(f"{path}: manifest domain must be a string")
    for field in ('system', 'provenance'):
        if field in payload and not isinstance(payload[field], dict):
            raise ValueError(f"{path}: manifest {field} must be an object")
    provenance = payload.get('provenance', {})
    if 'file_hashes' in provenance:
        hashes = provenance['file_hashes']
        if not isinstance(hashes, dict):
            raise ValueError(
                f"{path}: manifest provenance.file_hashes must be an object"
            )
        for reference, expected in hashes.items():
            if (
                not isinstance(reference, str)
                or not reference.strip()
                or Path(reference).is_absolute()
            ):
                raise ValueError(
                    f"{path}: manifest hash paths must be nonempty relative paths"
                )
            if not isinstance(expected, str) or not re.fullmatch(
                r'[0-9a-fA-F]{64}', expected
            ):
                raise ValueError(
                    f"{path}: manifest SHA-256 digest for {reference!r} must be 64 hex characters"
                )
            source = (path.parent / reference).resolve()
            digest = hashlib.sha256()
            with source.open('rb') as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(chunk)
            if digest.hexdigest() != expected.lower():
                message = f"{path}: manifest hash mismatch for {reference!r} ({source})"
                warnings.warn(message, RuntimeWarning, stacklevel=2)
                raise ValueError(message)
    payload['path'] = str(path)
    return payload


# Exact first-token aliases of LAMMPS pair styles, grouped by family (ADR-0005).
# Verified against docs.lammps.org (2026-11-01): pace, pace/extrapolation, their
# /kk variants, the APIP-package variants pace/apip, pace/fast/apip and
# pace/precise/apip; reaxff with /kk and /omp; hdnnp. The historical names
# reax/c (/kk, /omp) are assumed aliases that the current manual no longer
# lists. 'ace' and 'n2p2' are deliberately absent: neither is a LAMMPS pair
# style name (n2p2 is the library behind hdnnp).
_PAIR_STYLE_FAMILIES = {
    'ace': (
        'pace',
        'pace/kk',
        'pace/extrapolation',
        'pace/extrapolation/kk',
        'pace/apip',
        'pace/fast/apip',
        'pace/precise/apip',
    ),
    'reaxff': (
        'reaxff',
        'reaxff/kk',
        'reaxff/omp',
        'reax/c',
        'reax/c/kk',
        'reax/c/omp',
    ),
    'hdnnp': ('hdnnp',),
}
_PAIR_STYLE_ALIASES = {
    alias: family
    for family, aliases in _PAIR_STYLE_FAMILIES.items()
    for alias in aliases
}


def classify_pair_style(text):
    """
    Classify a pair_style command's arguments by its FIRST token only.

    The token must equal an enumerated alias exactly (case-sensitive, as in
    LAMMPS); substrings of later arguments or filenames never count. hybrid,
    hybrid/overlay, hybrid/scaled and every unlisted style are 'generic'.

    Returns:
        'ace', 'reaxff', 'hdnnp' or 'generic'; None when text is empty or
        None (no evidence, which is not the same as generic).
    """
    words = (text or '').split()
    if not words:
        return None
    return _PAIR_STYLE_ALIASES.get(words[0], 'generic')


def parse_input(filepath):
    """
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
    """
    # Static extraction is deliberately not a LAMMPS interpreter: no loops,
    # jumps, functions or simulation-dependent equal-variable evaluation run.
    # Some descriptive fields retain unresolved tokens; values required for
    # includes, species mapping and timestep use the strict resolvers below.
    config = {
        'units': None,
        'atom_style': None,
        'boundary': [],
        'pair_style': None,
        'pair_coeff': None,
        'element_map': {},
        'forcefield': 'unknown',
        'timestep': None,
        'dt_fs': None,
        'read_data': None,
        'groups': {},
        'type_groups': {},
        'variables': {},
        'fixes': [],
        'dumps': [],
        'log_file': None,
        'write_data': None,
        'write_restart': None,
        'thermo_style': [],
        'thermo_every': None,
        'temperature': None,
        'stages': [],
        'runs': [],
        'reaction_type': 'unknown',
        'z_variables': {},
    }

    # Includes are expanded lazily so definitions before an include can resolve
    # its filename. Missing files, include cycles and lexical errors propagate.
    # Yield tokenized logical commands, preserving quoted comment/continuation
    # characters; canonical include paths guard cycles with a 64-level ceiling.
    def _read_lines(fpath, parents=()):
        """Yield lexed commands with relative includes expanded and cycles rejected."""
        fpath = os.path.realpath(fpath)
        if fpath in parents or len(parents) >= 64:
            raise ValueError(f"{fpath}: cyclic or excessive include nesting")
        pending = ''
        with open(fpath, 'r') as f:
            for lineno, raw in enumerate(f, 1):
                # Strip comments without losing the distinction between quoted
                # filenames/strings and LAMMPS continuation characters.
                quote, escaped, clean = None, False, []
                for ch in raw.rstrip('\n'):
                    if escaped:
                        clean.append(ch)
                        escaped = False
                        continue
                    if ch == '\\':
                        escaped = True
                    elif quote:
                        if ch == quote:
                            quote = None
                    elif ch in ('"', "'"):
                        quote = ch
                    elif ch == '#':
                        break
                    clean.append(ch)
                text = ''.join(clean).rstrip()
                if quote is None and text.endswith('&'):
                    pending += text[:-1] + ' '
                    continue
                text = pending + text
                pending = ''
                try:
                    parts = shlex.split(text, comments=True, posix=True)
                except ValueError as exc:
                    raise ValueError(
                        f"{fpath}:{lineno}: quote/lexing error: {exc}"
                    ) from None
                if not parts:
                    continue
                if parts[0].lower() == 'include':
                    if len(parts) != 2:
                        raise ValueError(
                            f"{fpath}:{lineno}: include requires one filename"
                        )
                    inc_path = os.path.join(
                        os.path.dirname(fpath), _resolve_string(parts[1])
                    )
                    yield from _read_lines(inc_path, parents + (fpath,))
                else:
                    yield parts
        if pending:
            raise ValueError(f"{fpath}: unterminated line continuation")

    current_stage = 'init'
    timestep_raw = None
    mappings = {}
    reference = re.compile(r'\$\{(\w+)\}|\$(\w)')
    # LAMMPS `%` is C fmod (sign of the dividend), not Python's floor modulo.
    arithmetic = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Pow: operator.pow,
        ast.Mod: math.fmod,
    }
    comparisons = {
        ast.Lt: operator.lt,
        ast.LtE: operator.le,
        ast.Gt: operator.gt,
        ast.GtE: operator.ge,
        ast.Eq: operator.eq,
        ast.NotEq: operator.ne,
    }
    # Scalar LAMMPS math functions (docs.lammps.org/variable.html) with their
    # arity; `round` is LAMMPS MYROUND (half up), not Python's half-even.
    math_functions = {
        'round': (
            1,
            lambda x: math.ceil(x) if x - math.floor(x) >= 0.5 else math.floor(x),
        ),
        'floor': (1, math.floor),
        'ceil': (1, math.ceil),
        'abs': (1, abs),
        'ternary': (3, None),  # evaluated lazily below, as LAMMPS does
    }
    # LAMMPS special functions reduce ONE global vector (c_ID, f_ID, v_name);
    # they are not scalar math and cannot be evaluated from an input script.
    special_functions = ('sum', 'min', 'max', 'ave', 'trap', 'slope', 'sort', 'rsort')

    # Resolve supported static equal/string/single-value index variables only;
    # reject unknown names, dependency cycles and excessive recursive references.
    def _variable(name, stack):
        """Resolve supported static variable styles, rejecting cycles and unknowns."""
        if name in stack or len(stack) > 32 or name not in config['variables']:
            raise ValueError(
                f"{filepath}: cannot resolve variable {name!r} (unknown/cyclic)"
            )
        style, _, value = config['variables'][name].partition(' ')
        if style == 'equal':
            return format(_resolve_numeric(value, stack + (name,)), '.15g')
        if (
            style in ('string', 'index')
            and value
            and (style != 'index' or len(value.split()) == 1)
        ):
            return _resolve_string(value, stack + (name,))
        raise ValueError(
            f"{filepath}: cannot resolve variable {name!r} with style {style}"
        )

    # Substitute ${name}/single-character $X via the callback's current dependency
    # stack. Leftover dollar syntax (including runtime substitutions) is rejected.
    def _resolve_string(value, stack=()):
        """Expand named static substitutions and reject remaining dollar syntax."""
        value = reference.sub(
            lambda m: _variable(m.group(1) or m.group(2), stack), value
        )
        if '$' in value:
            raise ValueError(
                f"{filepath}: cannot resolve LAMMPS substitution {value!r}"
            )
        return value

    def _resolve_numeric(value, stack=()):
        """Bounded static LAMMPS arithmetic: no eval, attributes or runtime data.

        Supports numbers, v_name references, + - * / % ^, comparisons and the
        scalar math functions round/floor/ceil/abs/ternary with LAMMPS
        semantics (REV-IO-7). Forms that Python and LAMMPS parse differently
        (unparenthesized -a^b, a^b^c, chained comparisons) raise instead of
        guessing, as do special functions such as two-argument min()/max().
        """
        # Length/node/exponent/result limits bound static arithmetic; these are
        # supported-expression limits, not an attempt to emulate all LAMMPS math.
        value = _resolve_string(value, stack)
        try:
            if len(value) > 4096:
                raise ValueError('expression too long')
            source = value.replace('^', '**')
            tree = ast.parse(source, mode='eval')
            if len(list(ast.walk(tree))) > 64:
                raise ValueError('expression too complex')

            def parenthesized(node):
                """True if `node` starts right after '(' in the source text."""
                # ast drops parentheses; a parenthesized subexpression starts
                # just after its '(' (single-line source, so col offsets suffice).
                return source[: node.col_offset].rstrip().endswith('(')

            # Recursively evaluate only numeric constants, v_name references and
            # whitelisted operators; every intermediate must stay finite/bounded.
            def calculate(node):
                """Evaluate a whitelisted AST node with finite intermediate results."""
                if isinstance(node, ast.Constant) and type(node.value) in (int, float):
                    result = float(node.value)
                elif isinstance(node, ast.Name) and node.id.startswith('v_'):
                    result = float(_variable(node.id[2:], stack))
                elif isinstance(node, ast.UnaryOp) and isinstance(
                    node.op, (ast.UAdd, ast.USub)
                ):
                    # LAMMPS binds unary minus tighter than ^, Python looser.
                    if (
                        isinstance(node.operand, ast.BinOp)
                        and isinstance(node.operand.op, ast.Pow)
                        and not parenthesized(node.operand)
                    ):
                        raise ValueError(
                            'ambiguous -a^b: LAMMPS reads (-a)^b; add parentheses'
                        )
                    result = calculate(node.operand) * (
                        -1 if isinstance(node.op, ast.USub) else 1
                    )
                elif isinstance(node, ast.BinOp) and type(node.op) in arithmetic:
                    # LAMMPS evaluates ^ left to right, Python right to left.
                    if (
                        isinstance(node.op, ast.Pow)
                        and isinstance(node.right, ast.BinOp)
                        and isinstance(node.right.op, ast.Pow)
                        and not parenthesized(node.right)
                    ):
                        raise ValueError(
                            'ambiguous a^b^c: LAMMPS reads (a^b)^c; add parentheses'
                        )
                    left, right = calculate(node.left), calculate(node.right)
                    if isinstance(node.op, ast.Pow) and abs(right) > 100:
                        raise ValueError('exponent too large')
                    result = arithmetic[type(node.op)](left, right)
                elif isinstance(node, ast.Compare) and type(node.ops[0]) in comparisons:
                    # Python chains a<b<c; LAMMPS evaluates pairwise with ==/!=
                    # below </>. Accept a single comparison only.
                    if len(node.ops) != 1:
                        raise ValueError(
                            'chained comparison is ambiguous; add parentheses'
                        )
                    op = comparisons[type(node.ops[0])]
                    result = (
                        1.0
                        if op(calculate(node.left), calculate(node.comparators[0]))
                        else 0.0
                    )
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    name = node.func.id
                    if name in special_functions:
                        raise ValueError(
                            f'{name}() is a LAMMPS special function of one vector '
                            'argument (c_ID, f_ID or v_name), not scalar math; '
                            'use ternary() for a scalar clamp'
                        )
                    if name not in math_functions:
                        raise ValueError(
                            f'unsupported function {name}(); supported: '
                            + ', '.join(sorted(math_functions))
                        )
                    arity, function = math_functions[name]
                    if node.keywords or len(node.args) != arity:
                        raise ValueError(
                            f'{name}() takes exactly {arity} positional argument(s)'
                        )
                    if name == 'ternary':
                        # Only the selected branch is evaluated, so the other
                        # may be invalid (e.g. ternary(v_n>0,1/v_n,0) with n=0).
                        condition = calculate(node.args[0])
                        result = calculate(
                            node.args[1] if condition != 0.0 else node.args[2]
                        )
                    else:
                        result = float(function(*[calculate(arg) for arg in node.args]))
                else:
                    raise ValueError('unsupported expression')
                if (
                    isinstance(result, complex)
                    or not np.isfinite(result)
                    or abs(result) > 1e100
                ):
                    raise ValueError('nonfinite/excessive expression')
                return result

            return calculate(tree.body)
        except (ValueError, TypeError, SyntaxError, ArithmeticError) as exc:
            raise ValueError(
                f"{filepath}: cannot resolve numeric expression {value!r}: {exc}"
            ) from None

    for parts in _read_lines(filepath):
        cmd = parts[0].lower()
        # Style declarations become explicit metadata (ADR-0005), so `${var}`
        # must expand to the real style or raise; a raw '${ff}' would otherwise
        # classify as an explicit 'generic' family.
        if cmd in ('units', 'atom_style', 'pair_style'):
            parts = parts[:1] + [_resolve_string(part) for part in parts[1:]]

        if cmd == 'units' and len(parts) >= 2:
            if config['units'] is not None and config['units'] != parts[1]:
                raise ValueError(
                    f"{filepath}: changing units requires separate configurations"
                )
            config['units'] = parts[1]
            if config['units'] not in ('metal', 'real'):
                raise ValueError(
                    f"{filepath}: unsupported units style {config['units']!r}; supported: metal, real"
                )
        elif cmd == 'atom_style' and len(parts) >= 2:
            # A contradictory repeat would make one trajectory-wide atom style a
            # guess (ADR-0005); equal repeats are harmless.
            if config['atom_style'] is not None and config['atom_style'] != parts[1]:
                raise ValueError(
                    f"{filepath}: atom_style declared twice with different values "
                    f"{config['atom_style']!r} and {parts[1]!r}; one input must use one atom_style"
                )
            config['atom_style'] = parts[1]
        elif cmd == 'boundary':
            words = parse_input_boundary(
                parts[1:], where=f"{filepath}: boundary command"
            )
            if config['boundary'] and config['boundary'] != words:
                raise ValueError(
                    f"{filepath}: changing boundary requires separate trajectories/configuration"
                )
            config['boundary'] = words
        elif cmd == 'pair_style':
            declared = ' '.join(parts[1:])
            # Same rule as timestep/atom_style: one input, one pair style.
            if config['pair_style'] is not None and config['pair_style'] != declared:
                raise ValueError(
                    f"{filepath}: pair_style declared twice with different values "
                    f"{config['pair_style']!r} and {declared!r}; one input must use one pair_style"
                )
            config['pair_style'] = declared
            mappings.clear()
            config['element_map'] = {}
            config['pair_coeff'] = None
        elif cmd == 'pair_coeff':
            # pair_coeff * * <potential_file> <elem1> <elem2> ...
            if len(parts) >= 4 and parts[1] == '*' and parts[2] == '*':
                args = [_resolve_string(part) for part in parts[3:]]
                style = (config['pair_style'] or '').split()
                substyle = style[0] if style else ''
                if substyle.startswith('hybrid'):
                    substyle = args.pop(0)
                    if args and args[0].isdigit():
                        substyle += ':' + args.pop(0)
                    # Only sub-styles whose exact LAMMPS name is in the ADR-0005
                    # alias table carry a species map; a substring such as
                    # 'ace' in 'mypace' is not evidence (REV-IO-9). ':N' is a
                    # sub-style instance number, not part of the name.
                    if _PAIR_STYLE_ALIASES.get(substyle.split(':')[0]) is None:
                        # Numeric pair coefficients do not encode species maps.
                        continue
                if not args:
                    raise ValueError(f"{filepath}: incomplete pair_coeff mapping")
                try:
                    float(args[0])
                except ValueError:
                    pass
                else:
                    # Ordinary numeric pair coefficients carry no species map.
                    continue
                # hdnnp reads its weights from the pair_style directory, so its
                # pair_coeff lists elements only; every other style is
                # `file elements` (exact name, REV-IO-9).
                if _PAIR_STYLE_ALIASES.get(substyle.split(':')[0]) == 'hdnnp':
                    potential_file, elements = None, args
                else:
                    potential_file, elements = args[0], args[1:]
                if any(
                    not re.fullmatch(r'[A-Za-z][A-Za-z0-9_+.-]*', e) for e in elements
                ):
                    raise ValueError(
                        f"{filepath}: unsupported/unresolved pair_coeff species mapping {elements}"
                    )
                config['pair_coeff'] = {
                    'potential_file': potential_file,
                    'elements': elements,
                }
                mappings[substyle] = {
                    i + 1: elem
                    for i, elem in enumerate(elements)
                    if elem.upper() != 'NULL'
                }
                config['element_map'] = {}
                for mapping in mappings.values():
                    for tid, elem in mapping.items():
                        if (
                            tid in config['element_map']
                            and config['element_map'][tid] != elem
                        ):
                            raise ValueError(
                                f"{filepath}: conflicting hybrid species for type {tid}"
                            )
                        config['element_map'][tid] = elem
        elif cmd == 'timestep' and len(parts) >= 2:
            step = _resolve_numeric(parts[1])
            if step <= 0:
                raise ValueError(f"{filepath}: timestep must be positive")
            # Differing repeats would make one trajectory-wide interval a guess
            # (ADR-0005); equal repeats are harmless.
            if config['timestep'] is not None and step != config['timestep']:
                raise ValueError(
                    f"{filepath}: timestep declared twice with different values "
                    f"{config['timestep']!r} and {step!r}; one input must use one timestep"
                )
            config['timestep'] = step
            timestep_raw = parts[1]
        elif cmd == 'read_data' and len(parts) >= 2:
            config['read_data'] = _resolve_string(parts[1])
        elif cmd == 'group' and len(parts) >= 3:
            name = parts[1]
            defn = ' '.join(parts[2:])
            config['groups'][name] = defn
            # Extract type numbers from "type N" or "type N1 N2 N3"
            if 'type' in parts[2:]:
                try:
                    tidx = parts.index('type', 2)
                    type_nums = []
                    for tp in parts[tidx + 1 :]:
                        try:
                            type_nums.append(int(tp))
                        except ValueError:
                            break
                    if type_nums:
                        config['type_groups'][name] = type_nums
                except (ValueError, IndexError):
                    pass
        elif cmd == 'variable' and len(parts) >= 3:
            vname = parts[1]
            if parts[2] == 'delete':
                config['variables'].pop(vname, None)
                config['z_variables'].pop(vname, None)
                continue
            if len(parts) < 4:
                raise ValueError(
                    f"{filepath}: incomplete variable definition for {vname!r}"
                )
            # ${name}/$X are immediate substitutions, unlike dynamic v_name
            # references in equal expressions. Resolve before replacing the old
            # definition so `variable dt equal ${dt}*2` reads the previous value.
            definition = _resolve_string(' '.join(parts[3:]))
            config['variables'][vname] = parts[2] + ' ' + definition
            config['z_variables'].pop(vname, None)
            if parts[2] == 'equal':
                try:
                    config['z_variables'][vname] = _resolve_numeric(
                        definition, (vname,)
                    )
                except ValueError:
                    pass
        elif cmd == 'fix':
            config['fixes'].append(' '.join(parts[1:]))
        elif cmd == 'dump' and len(parts) >= 6:
            dump_info = {
                'name': parts[1],
                'group': parts[2],
                'style': parts[3],
                'every': None,
                'file': parts[5] if len(parts) > 5 else None,
                'columns': parts[6:] if len(parts) > 6 else [],
            }
            try:
                dump_info['every'] = int(parts[4])
            except ValueError:
                pass
            config['dumps'].append(dump_info)
        elif cmd == 'write_data' and len(parts) >= 2:
            config['write_data'] = parts[1]
        elif cmd == 'write_restart' and len(parts) >= 2:
            config['write_restart'] = parts[1]
        elif cmd == 'log' and len(parts) >= 2:
            config['log_file'] = parts[1]
        elif cmd == 'thermo_style' and len(parts) >= 2:
            if parts[1] == 'custom' and len(parts) >= 3:
                config['thermo_style'] = parts[2:]
            else:
                config['thermo_style'] = parts[1:]
        elif cmd == 'thermo' and len(parts) >= 2:
            try:
                config['thermo_every'] = int(parts[1])
            except ValueError:
                pass
        elif cmd == 'velocity' and 'create' in parts:
            try:
                cidx = parts.index('create')
                temp_str = parts[cidx + 1]
                try:
                    config['temperature'] = float(temp_str)
                except ValueError:
                    resolved = _resolve_numeric(temp_str)
                    if resolved is not None:
                        config['temperature'] = resolved
            except (ValueError, IndexError):
                pass
        elif cmd == 'run' and len(parts) >= 2:
            try:
                config['runs'].append({'steps': int(parts[1]), 'stage': current_stage})
            except ValueError:
                pass
        elif cmd == 'print' and len(parts) >= 2:
            msg = ' '.join(parts[1:]).strip('"').strip("'")
            msg_low = msg.lower()
            config['stages'].append(msg)
            # Update current stage label
            if 'spin' in msg_low and ('eq' in msg_low or 'stage 0' in msg_low):
                current_stage = 'spin_eq'
            elif 'minim' in msg_low or 'stage 1' in msg_low:
                current_stage = 'minimize'
            elif 'equilibr' in msg_low or 'stage 2' in msg_low:
                current_stage = 'equilibrate'
            elif 'oxid' in msg_low or 'stage 3' in msg_low:
                current_stage = 'oxidation'

    # Refresh dynamic equal expressions after all redefinitions. Never expose
    # a stale cached value when a dependency changed or became unresolvable.
    config['z_variables'].clear()
    for name, definition in config['variables'].items():
        if definition.startswith('equal '):
            try:
                config['z_variables'][name] = _resolve_numeric(definition[6:], (name,))
            except ValueError:
                pass

    # Legacy key derived from the exact-token classifier (ADR-0005): 'unknown'
    # only when the input has no pair_style; an unrecognized or hybrid style is
    # 'generic' rather than a substring guess at an Fe-O family.
    config['forcefield'] = classify_pair_style(config['pair_style']) or 'unknown'

    # Compute dt_fs from units + timestep
    if config['timestep'] is not None:
        if config['units'] == 'metal':
            # metal: timestep is in ps, convert to fs
            config['dt_fs'] = config['timestep'] * 1000.0
        elif config['units'] == 'real':
            # real: timestep is already in fs
            config['dt_fs'] = config['timestep']
        else:
            warnings.warn(
                f"{filepath}: timestep present without explicit units; dt_fs remains unknown",
                RuntimeWarning,
            )

    # Additive explicit-evidence record. Only commands the input declared fill
    # fields; dt_fs is derived only when both `units` and `timestep` are
    # explicit (the legacy dt_fs key above follows the same rule).
    config['metadata'] = RunMetadata.from_explicit(
        filepath,
        pair_style=config['pair_style'] or None,
        ff_family=classify_pair_style(config['pair_style']),
        atom_style=config['atom_style'],
        units=config['units'],
        timestep=config['timestep'],
        timestep_raw=timestep_raw,
    )

    # Infer reaction type
    stages_text = ' '.join(config['stages']).lower()
    has_o = any(v.upper() == 'O' or 'O' in v for v in config['element_map'].values())
    has_fe = any('fe' in v.lower() for v in config['element_map'].values())
    if 'oxid' in stages_text and has_fe and has_o:
        config['reaction_type'] = 'Fe oxidation (slab + O₂ gas)'
    elif has_fe and has_o:
        config['reaction_type'] = 'Fe-O interaction'

    return config


def detect_forcefield(columns, col_idx, frames, warn=True):
    """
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
    """
    cols_set = set(columns)
    has_element = bool(frames and frames[0].get('elements') is not None)
    explicit_map = {}
    labels = set(frames[0]['elements']) if has_element else set()
    if has_element and 'type' in col_idx:
        for value, label in zip(
            frames[0]['atoms'][:, col_idx['type']], frames[0]['elements']
        ):
            tid = int(value)
            if tid in explicit_map and explicit_map[tid] != str(label):
                raise ValueError(
                    f"type {tid} has inconsistent explicit dump element labels"
                )
            explicit_map[tid] = str(label)

    # Finalize each heuristic branch: preserve authoritative explicit labels
    # unless canonical proxy slots match, and warn about all inferred metadata.
    def _metadata(info):
        """Preserve explicit species labels where applicable and warn about guesses."""
        # Registry aliases apply only when explicit type -> element assignments
        # agree with their canonical slots. The same element set in another
        # order (or under different type IDs) is authoritative, not a proxy map.
        canonical = FORCE_FIELDS.get(info['forcefield'], {})
        alias_elements = {
            element for element, label in canonical.values() if element != label
        }
        canonical_elements = {element for element, _label in canonical.values()}
        matching_slots = all(
            tid in canonical and canonical[tid][0] == element
            for tid, element in explicit_map.items()
        )
        legacy_proxy = (
            bool(alias_elements & labels)
            and labels <= canonical_elements
            and matching_slots
        )
        if has_element and not legacy_proxy:
            info['atom_types'] = explicit_map
        info['has_element'] = has_element
        if warn:
            warnings.warn(
                "Dump forcefield/units/timestep are heuristic guesses: "
                f"{info['forcefield']}, {info['unit_system']}, dt_fs={info['dt_fs']}; "
                f"atom labels={info['atom_types']}. Supply input metadata to confirm.",
                RuntimeWarning,
                stacklevel=3,
            )
        return info

    # --- Detection Rule 1: Charge column → ReaxFF ---
    if 'q' in cols_set:
        # Build atom type mapping from the first frame's unique type values
        if frames and 'type' in col_idx:
            types = frames[0]['atoms'][:, col_idx['type']].astype(int)
            unique_types = sorted(int(t) for t in set(types))
            if len(unique_types) == 2:
                # Standard Fe-O system: type 1 = Fe, type 2 = O
                type_map = {unique_types[0]: 'Fe', unique_types[1]: 'O'}
            elif len(unique_types) == 3:
                # Fe-Cr-O system (e.g., stainless steel oxidation)
                type_map = {
                    unique_types[0]: 'Fe',
                    unique_types[1]: 'Cr',
                    unique_types[2]: 'O',
                }
            else:
                type_map = {int(t): f'Type{t}' for t in unique_types}
        else:
            type_map = type_to_label('reaxff')  # Fallback default: {1:'Fe', 2:'O'}

        return _metadata(
            {
                'forcefield': 'reaxff',
                'unit_system': 'real',  # kcal/mol, Angstrom, fs
                'dt_fs': 0.25,  # Typical ReaxFF timestep: 0.25 fs
                'has_charge': True,
                'has_velocity': 'vx' in cols_set,
                'has_element': False,
                'atom_types': type_map,
            }
        )

    # --- Detection Rule 2: registry proxy elements imply an alias convention ---
    if has_element:
        for ff, canonical in FORCE_FIELDS.items():
            alias_elements = {
                element for element, label in canonical.values() if element != label
            }
            canonical_elements = {element for element, _label in canonical.values()}
            if not (alias_elements & labels and labels <= canonical_elements):
                continue
            # Element-only dumps may infer the historical slot convention;
            # explicit numeric slots must agree before aliases can be applied.
            # atom_types is keyed by type NUMBER, like every other rule: callers
            # (state._guess_o_type, state._guess_surface_z, shell's type labels)
            # index it with the numeric type column. Element-keyed entries used to
            # slip past their `isinstance(t, int)` guards and silently degrade to
            # a "Fe is type 1 only" fallback, which drops Fe_down.
            return _metadata(
                {
                    'forcefield': ff,
                    'unit_system': 'metal',  # eV, Angstrom, ps
                    'dt_fs': 0.25,  # ACE Fe-O potential uses 0.00025 ps = 0.25 fs
                    'has_charge': False,
                    'has_velocity': 'vx' in cols_set,
                    'has_element': True,
                    'atom_types': type_to_label(ff),
                }
            )

    # --- Detection Rule 3: maximum numeric type >= 3 -> assume ACE ---
    if frames and 'type' in col_idx:
        types = frames[0]['atoms'][:, col_idx['type']].astype(int)
        max_type = int(types.max()) if len(types) else 0

        if max_type >= 3:
            unique_types = sorted(set(int(t) for t in types))

            if len(unique_types) == 3:
                # The ACE type order is fixed by the potential:
                #   pair_coeff * * ACE_Fe-O.yace Fe Mn O  ->  1=Fe_up, 2=Fe_down, 3=O
                # so read it from the shared convention rather than guessing.
                #
                # Assumes observed types are the canonical 1/2/3 slots. Sparse
                # IDs or another chargeless force field can reach this branch;
                # only explicit labels in _metadata can override this guessed map.
                #
                # This used to guess O as "the rarest type, if it has < 20% of the
                # most common". That premise ("O is far fewer than Fe") holds for a
                # slab + O2 gas, but is false for the bulk magnetite these ACE runs
                # actually target — Fe3O4 is Fe:O = 3:4, so O is the MOST abundant
                # species. Combined with ferromagnetic spin ordering (the MC swap is
                # semi-grand with mu=0, so the minority spin population can get
                # small), the rarest type becomes the minority Fe rather than O, and
                # the guess silently relabelled Fe_up as O — corrupting every
                # O-based analysis. Explicit labels, when present, are reconciled
                # by _metadata even when this classification branch is reached.
                type_map = type_to_label('ace')
            else:
                # A non-three-type population with max ID >= 3 also gets here
                # (including one/two sparse types); retain the count heuristic.
                type_counts = {int(t): int(np.sum(types == t)) for t in unique_types}
                # The key callback ranks populations, not type IDs; ties retain
                # sorted type order. This remains a guess, not species evidence.
                sorted_by_count = sorted(type_counts.items(), key=lambda x: x[1])
                rarest_type, rarest_count = sorted_by_count[0]
                most_count = sorted_by_count[-1][1]

                if rarest_count < most_count * 0.2:
                    o_type = rarest_type
                else:
                    o_type = max(unique_types)

                fe_types = [t for t in unique_types if t != o_type]
                type_map = {}
                if len(fe_types) >= 1:
                    type_map[fe_types[0]] = 'Fe_up'
                if len(fe_types) >= 2:
                    type_map[fe_types[1]] = 'Fe_down'
                if len(fe_types) >= 3:
                    type_map[fe_types[2]] = 'Fe_NM'
                for ft in fe_types[3:]:
                    type_map[ft] = f'Fe_type{ft}'
                type_map[o_type] = 'O'

            return _metadata(
                {
                    'forcefield': 'ace',
                    'unit_system': 'metal',
                    'dt_fs': 0.25,  # ACE Fe-O potential uses 0.00025 ps = 0.25 fs
                    'has_charge': False,
                    'has_velocity': 'vx' in cols_set,
                    'has_element': has_element,
                    'atom_types': type_map,
                }
            )

    # --- Detection Rule 4: Default → HDNNP ---
    # Two types without charge = 4G-HDNNP (or any simple 2-type potential)
    return _metadata(
        {
            'forcefield': 'hdnnp',
            'unit_system': 'metal',
            'dt_fs': 1.0,
            'has_charge': False,
            'has_velocity': 'vx' in cols_set,
            'has_element': has_element,
            'atom_types': type_to_label('hdnnp'),
        }
    )
