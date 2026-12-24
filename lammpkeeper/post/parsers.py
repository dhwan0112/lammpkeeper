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
from lammpkeeper.io.metadata import RunMetadata, fs_per_time_unit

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


STRING_COLUMNS = ('element',)


def _validate_frame_limits(stride, max_frames):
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


ANALYSIS_COLUMNS = ('id', 'type', 'element', 'x', 'y', 'z', 'q')

_INDEX_RELEASE_BYTES = 32 * 1024**2


_SEPARATORS = ' \t\n\r\x0c'
_ODD_ASCII_SPACE = ''.join(
    chr(c) for c in range(128) if chr(c).isspace() and chr(c) not in _SEPARATORS
)
_FOREIGN_SPACE = re.compile('[^\\S%s]' % re.escape(_SEPARATORS))


def _foreign_separator(text):
    if text.isascii() and not any(ch in text for ch in _ODD_ASCII_SPACE):
        return None
    match = _FOREIGN_SPACE.search(text)
    if match is None:
        return None
    row = len((text[: match.start()] + '.').splitlines())
    return row, match.group()


_BOUNDARY_TOKEN = re.compile(r'^[pfsm]{2}$')
_INPUT_BOUNDARY_WORD = re.compile(r'^[pfsm]{1,2}$')


def _check_face_pair(token, what):
    if ('p' in token) and token != 'pp' and token != 'p':
        raise ValueError(
            f"{what} {token!r}: periodic 'p' cannot be mixed with a non-periodic face"
        )


def parse_boundary_flags(line):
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
    if boundary is None:
        return None
    return tuple(flag == 'pp' for flag in boundary)


def _find_frame_marker(mm, marker, start):
    pos = mm.find(marker, start)
    while pos != -1:
        if pos == 0 or mm[pos - 1 : pos] == b'\n':
            end = mm.find(b'\n', pos)
            line = mm[pos : end if end != -1 else mm.size()]
            if line.strip() == marker:
                return pos
        pos = mm.find(marker, pos + 1)
    return -1


_UNITS_ITEM = 'ITEM: UNITS'
_TIME_ITEM = 'ITEM: TIME'
_PREAMBLE_ITEMS = (_UNITS_ITEM, _TIME_ITEM)


def _line_before(mm, floor, end):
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

        self._numeric_pos = [k for k, c in enumerate(kept) if c not in STRING_COLUMNS]
        self._element_pos = kept.index('element') if self.has_elements else None
        self._element_col = (
            self._usecols[self._element_pos] if self.has_elements else None
        )
        self._native = _native if self.dtype in (np.float64, np.float32) else None

    @property
    def type_ids(self):
        with self._type_labels_lock:
            return frozenset(self._type_ids)

    @property
    def type_labels(self):
        with self._type_labels_lock:
            return dict(self._type_labels)

    def _observe_type_labels(self, fields, timestep):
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

    def _read_layout(self):
        self.boundary = None
        self.units = None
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

        def text(value):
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
        end = pos
        time = None
        seen = set()
        while True:
            probe = end
            while True:
                line = _line_before(mm, floor, probe)
                if line is None or line[1].strip():
                    break
                probe = line[0]
            value = _line_before(mm, floor, probe)
            key = None if value is None else _line_before(mm, floor, value[0])
            if key is None:
                break
            if not key[1].strip():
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

    def _check_source(self):
        if self._source_changed():
            raise ValueError(
                f"{self.filepath}: dump source changed; create a new DumpReader/index/cache"
            )

    def _index_contract(self):
        boundary = None if self.boundary is None else tuple(self.boundary)
        return self.box_model, tuple(self.raw_columns), boundary

    def _check_index(self, index):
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

        def line():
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
                if can_release and pos - released >= _INDEX_RELEASE_BYTES:
                    upto = pos - pos % mmap.PAGESIZE
                    mm.madvise(mmap.MADV_DONTNEED, released, upto - released)
                    released = upto
                mm.seek(pos)
                mm.readline()
                timestep, natoms, box, _, cell = self._read_header(mm)
                previous = self._check_step_order(previous, timestep, k)
                start = mm.tell()
                pos = _find_frame_marker(mm, marker, start)
                if pos == -1:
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
        per_atom = len(self.columns) * self.dtype.itemsize + (
            8 if self.has_elements else 0
        )
        return natoms * per_atom

    def _check_stream_source(self):
        try:
            changed = self._source_changed()
        except OSError:
            changed = True
        if changed:
            raise ValueError(
                f"{self.filepath}: dump source changed during reading; "
                "create a new DumpReader/index/cache"
            )

    def __iter__(self):
        self._check_source()
        n_seen = 0
        n_yielded = 0
        previous = None
        with open(self.filepath, 'r', encoding='utf-8') as f:
            while True:
                try:
                    line = f.readline()
                    if not line:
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
        for number, width in enumerate(widths, 1):
            if width != n_raw:
                raise ValueError(
                    f"{self.filepath}: malformed atom block at step {timestep}: "
                    f"row {number} has {width} columns, expected {n_raw}"
                )
        if fields is not None:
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
                atoms = np.frombuffer(values, dtype=self.dtype).reshape(
                    natoms, n_numeric
                )
                if elements is not None:
                    elements = np.array(elements)
                self._observe_type_labels(fields, timestep)
                return atoms, elements

        try:
            if not self._usecols:
                atoms = np.empty((natoms, 0), dtype=self.dtype)
                elements = None
            elif not self.has_elements:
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
    def __init__(self, *, source_signature=None, header_contract=None):
        self._rows = []
        self._source_signature = source_signature
        self._header_contract = header_contract

    def add(
        self, timestep, natoms, box, block_start, block_end, *, cell=None, time=None
    ):
        self._rows.append((timestep, natoms, box, block_start, block_end, cell, time))

    def finalize(self):
        rows = self._rows
        self.timesteps = np.array([r[0] for r in rows], dtype=np.int64)
        self.natoms = np.array([r[1] for r in rows], dtype=np.int64)
        self.boxes = np.array([r[2] for r in rows], dtype=np.float64).reshape(-1, 3, 2)
        self.block_start = np.array([r[3] for r in rows], dtype=np.int64)
        self.block_end = np.array([r[4] for r in rows], dtype=np.int64)
        self.cells = (
            tuple(r[5] for r in rows) if rows and rows[0][5] is not None else None
        )
        self.times = np.array(
            [np.nan if r[6] is None else r[6] for r in rows], dtype=np.float64
        )
        del self._rows
        return self

    def __len__(self):
        return len(self.timesteps)


DEFAULT_CACHE_BYTES = 128 * 1024**2

_INHERIT_READER_LIMIT = object()


class _FrameStore:
    def __init__(self, reader, index, cache_bytes, transform):
        self.reader = reader
        self.index = index
        self.cache_bytes = cache_bytes
        self.keep = True
        self.transform = transform
        self.cache = {}
        self.cached_bytes = 0
        self._lock = threading.Lock()

    def get(self, k):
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

    def clear(self):
        self.cache.clear()
        self.cached_bytes = 0


class LazyFrames(Sequence):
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

    def __len__(self):
        return len(self._positions)

    def __getitem__(self, i):
        if isinstance(i, slice):
            return LazyFrames(None, _store=self._store, _positions=self._positions[i])
        return self._store.get(self._positions[i])

    def __iter__(self):
        shared = self._shared
        if shared is not None:
            return shared.subscribe()
        return self._iter_range(0, len(self._positions))

    def _iter_range(self, begin, end):
        get = self._store.get
        for k in self._positions[begin:end]:
            yield get(k)

    @contextmanager
    def shared_pass(self, depth=4):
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
        self._store.transform = transform
        self._store.clear()

    @property
    def reader(self):
        return self._store.reader

    @property
    def timesteps(self):
        return self._store.index.timesteps[list(self._positions)]

    @property
    def boxes(self):
        return self._store.index.boxes[list(self._positions)]

    @property
    def times(self):
        return self._store.index.times[list(self._positions)]

    @property
    def estimated_bytes(self):
        natoms = self._store.index.natoms[list(self._positions)]
        return int(self._store.reader.frame_nbytes(int(natoms.sum())))

    @property
    def cache_bytes(self):
        return self._store.cache_bytes

    @property
    def fits_in_cache(self):
        return self.estimated_bytes <= self._store.cache_bytes


_END = object()


class _Failure:
    def __init__(self, exc):
        self.exc = exc


class _Subscriber:
    def __init__(self, depth):
        self.queue = queue.Queue(maxsize=depth)
        self.closed = False

    def put(self, item, stop):
        while not self.closed and not stop.is_set():
            try:
                self.queue.put(item, timeout=0.05)
                return
            except queue.Full:
                continue

    def close(self):
        self.closed = True
        try:
            while True:
                self.queue.get_nowait()
        except queue.Empty:
            pass


class _SharedPass:
    def __init__(self, view, depth):
        self._view = view
        self._depth = depth
        self._lock = threading.Lock()
        self._subs = []
        self._next = 0
        self._producer = None
        self._stop = threading.Event()
        self.frames_parsed = 0

    def subscribe(self):
        yield from self._subscribe_started()

    def _subscribe_started(self):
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

    def _consume(self, sub, start):
        try:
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

    def _produce(self):
        get = self._view._store.get
        positions = self._view._positions
        n = len(positions)
        try:
            while True:
                with self._lock:
                    self._subs = [s for s in self._subs if not s.closed]
                    i = self._next
                    if self._stop.is_set() or not self._subs:
                        self._producer = None
                        return
                    if i >= n:
                        finished, self._subs, self._producer = self._subs, [], None
                        break
                fr = get(positions[i])
                self.frames_parsed += 1
                with self._lock:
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

    def shutdown(self):
        self._stop.set()
        producer = self._producer
        if producer is not None:
            producer.join(timeout=5)


def parse_log(filepath):
    NORM = {
        'step': 'step',
        'temp': 'temp',
        'temperature': 'temp',
        'c_temp_mobile': 'temp',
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
        'pzz': 'pzz',
        'volume': 'vol',
        'vol': 'vol',
        'density': 'density',
    }

    block_kinds = []

    def _as_block(headers, rows, stages):
        block_kinds.append(block_kind)
        return (headers, np.array(rows, dtype=np.float64), stages)

    blocks = []
    current_headers = None
    current_data = []
    current_stages = []
    reading = False
    stage = "init"
    stage_times = {}
    kind = 'md'
    block_kind = 'md'
    unit_system = None
    timestep = None
    unresolved_timestep = False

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
                    unresolved_timestep = True
                else:
                    if not np.isfinite(value) or value <= 0:
                        raise ValueError(
                            f"{filepath}: timestep must be finite and positive"
                        )
                    if timestep is not None and timestep != value:
                        raise ValueError(
                            f"{filepath}:{lineno}: changing timestep from {timestep!r} "
                            f"to {value!r} requires separate thermo timelines"
                        )
                    timestep = value
                    unresolved_timestep = False

            if line.startswith('WARNING'):
                continue

            if reading and current_headers and line:
                fields = line.split()
                try:
                    float(fields[0])
                except ValueError:
                    pass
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
                    step = values[0]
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
            if 'spin' in low and ('equil' in low or 'stage' in low):
                stage = 'spin_eq'
            elif 'minimiz' in low:
                stage = 'minimize'
            elif 'equilibrat' in low:
                stage = 'equilibrate'
            elif 'oxidat' in low:
                stage = 'oxidation'

            if line.startswith('Loop time of'):
                parts = line.split()
                try:
                    loop_time = float(parts[3])
                    stage_times[stage] = stage_times.get(stage, 0) + loop_time
                except (ValueError, IndexError):
                    pass

            if line.split() and line.split()[0] == 'Step' and len(line.split()) > 1:
                if reading and current_data:
                    blocks.append(
                        _as_block(current_headers, current_data, current_stages)
                    )
                current_headers = line.split()
                current_data = []
                current_stages = []
                block_kind = kind
                reading = True
                continue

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

    if reading and current_data:
        blocks.append(_as_block(current_headers, current_data, current_stages))

    if not blocks:
        return None

    md_blocks = [(i, b) for i, b in enumerate(blocks) if block_kinds[i] == 'md']
    candidates = md_blocks or list(enumerate(blocks))
    headers = max(candidates, key=lambda item: len(item[1][1]))[1][0]
    selected = [(i, b) for i, b in candidates if b[0] == headers]
    merged_data, stages, block_ids, elapsed = [], [], [], []
    timeline_valid = bool(md_blocks)
    if any(kind == 'minimize' for kind in block_kinds[: selected[-1][0]]):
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
            timestep * fs_per_time_unit(unit_system)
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

    owners = {}
    for i, h in enumerate(headers):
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
    atoms, box, masses, _ = _parse_data_file(filepath)
    return atoms, box, masses


def read_data_file(filepath, *, pbc=None):
    atoms, cell, masses, species = _parse_data_file(
        filepath, box_model=True, pbc=pbc, collect_species=True
    )
    return {'atoms': atoms, 'cell': cell, 'masses': masses, 'species': species}


def _parse_data_file(filepath, *, box_model=False, pbc=None, collect_species=False):
    atoms, bounds, masses = [], {}, {}
    tilt = None
    mass_comments = []
    section, atom_style, declared_atoms, declared_types = None, None, None, None
    seen_ids = set()
    saw_masses = False
    styles = {
        'atomic': (5, 1, 2),
        'charge': (6, 1, 3),
        'full': (7, 2, 4),
        'molecular': (6, 2, 3),
        'bond': (6, 2, 3),
        'angle': (6, 2, 3),
    }
    with open(filepath, 'r') as f:
        next(f, None)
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
    _, _, _, labels = _parse_data_file(filepath, collect_species=True)
    return labels


def parse_run_manifest(filepath):
    path = Path(filepath).resolve()

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"{path}: manifest duplicate JSON key {key!r}")
            result[key] = value
        return result

    def reject_constant(value):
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
    words = (text or '').split()
    if not words:
        return None
    return _PAIR_STYLE_ALIASES.get(words[0], 'generic')


def parse_input(filepath):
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

    def _read_lines(fpath, parents=()):
        fpath = os.path.realpath(fpath)
        if fpath in parents or len(parents) >= 64:
            raise ValueError(f"{fpath}: cyclic or excessive include nesting")
        pending = ''
        with open(fpath, 'r') as f:
            for lineno, raw in enumerate(f, 1):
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
    run_count = 0
    guessed_labels = []
    timestep_raw = None
    mappings = {}
    reference = re.compile(r'\$\{(\w+)\}|\$(\w)')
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
    math_functions = {
        'round': (
            1,
            lambda x: math.ceil(x) if x - math.floor(x) >= 0.5 else math.floor(x),
        ),
        'floor': (1, math.floor),
        'ceil': (1, math.ceil),
        'abs': (1, abs),
        'ternary': (3, None),
    }
    special_functions = ('sum', 'min', 'max', 'ave', 'trap', 'slope', 'sort', 'rsort')

    def _variable(name, stack):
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

    def _resolve_string(value, stack=()):
        value = reference.sub(
            lambda m: _variable(m.group(1) or m.group(2), stack), value
        )
        if '$' in value:
            raise ValueError(
                f"{filepath}: cannot resolve LAMMPS substitution {value!r}"
            )
        return value

    def _resolve_numeric(value, stack=()):
        value = _resolve_string(value, stack)
        try:
            if len(value) > 4096:
                raise ValueError('expression too long')
            source = value.replace('^', '**')
            tree = ast.parse(source, mode='eval')
            if len(list(ast.walk(tree))) > 64:
                raise ValueError('expression too complex')

            def parenthesized(node):
                return source[: node.col_offset].rstrip().endswith('(')

            def calculate(node):
                if isinstance(node, ast.Constant) and type(node.value) in (int, float):
                    result = float(node.value)
                elif isinstance(node, ast.Name) and node.id.startswith('v_'):
                    result = float(_variable(node.id[2:], stack))
                elif isinstance(node, ast.UnaryOp) and isinstance(
                    node.op, (ast.UAdd, ast.USub)
                ):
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
            if len(parts) >= 4 and parts[1] == '*' and parts[2] == '*':
                args = [_resolve_string(part) for part in parts[3:]]
                style = (config['pair_style'] or '').split()
                substyle = style[0] if style else ''
                if substyle.startswith('hybrid'):
                    substyle = args.pop(0)
                    if args and args[0].isdigit():
                        substyle += ':' + args.pop(0)
                    if _PAIR_STYLE_ALIASES.get(substyle.split(':')[0]) is None:
                        continue
                if not args:
                    raise ValueError(f"{filepath}: incomplete pair_coeff mapping")
                try:
                    float(args[0])
                except ValueError:
                    pass
                else:
                    continue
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
            run_count += 1
            label = current_stage
            if label is None:
                label = f'run{run_count}'
                guessed_labels.append(label)
            try:
                config['runs'].append({'steps': int(parts[1]), 'stage': label})
            except ValueError:
                pass
        elif cmd == 'print' and len(parts) >= 2:
            msg = ' '.join(parts[1:]).strip('"').strip("'")
            msg_low = msg.lower()
            config['stages'].append(msg)
            if 'spin' in msg_low and 'eq' in msg_low:
                current_stage = 'spin_eq'
            elif 'minim' in msg_low:
                current_stage = 'minimize'
            elif 'equilibr' in msg_low:
                current_stage = 'equilibrate'
            elif 'oxid' in msg_low:
                current_stage = 'oxidation'
            else:
                current_stage = None

    config['label_notes'] = []
    if guessed_labels:
        note = (
            f"run labels guessed: no minimize/equilibrate/oxidation keyword in the "
            f"preceding print; labelled {', '.join(guessed_labels)} by run order"
        )
        config['label_notes'].append(note)
        warnings.warn(f"{filepath}: {note}", RuntimeWarning)

    config['z_variables'].clear()
    for name, definition in config['variables'].items():
        if definition.startswith('equal '):
            try:
                config['z_variables'][name] = _resolve_numeric(definition[6:], (name,))
            except ValueError:
                pass

    config['forcefield'] = classify_pair_style(config['pair_style']) or 'unknown'

    if config['timestep'] is not None:
        if config['units'] in ('metal', 'real'):
            config['dt_fs'] = config['timestep'] * fs_per_time_unit(config['units'])
        else:
            warnings.warn(
                f"{filepath}: timestep present without explicit units; dt_fs remains unknown",
                RuntimeWarning,
            )

    config['metadata'] = RunMetadata.from_explicit(
        filepath,
        pair_style=config['pair_style'] or None,
        ff_family=classify_pair_style(config['pair_style']),
        atom_style=config['atom_style'],
        units=config['units'],
        timestep=config['timestep'],
        timestep_raw=timestep_raw,
    )

    stages_text = ' '.join(config['stages']).lower()
    symbols = {v.lower() for v in config['element_map'].values()}
    has_o = 'o' in symbols
    has_fe = 'fe' in symbols
    if 'oxid' in stages_text and has_fe and has_o:
        config['reaction_type'] = 'Fe oxidation (slab + O₂ gas)'
    elif has_fe and has_o:
        config['reaction_type'] = 'Fe-O interaction'

    return config


def detect_forcefield(columns, col_idx, frames, warn=True):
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

    def _metadata(info):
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

    if 'q' in cols_set:
        if frames and 'type' in col_idx:
            types = frames[0]['atoms'][:, col_idx['type']].astype(int)
            unique_types = sorted(int(t) for t in set(types))
            if len(unique_types) == 2:
                type_map = {unique_types[0]: 'Fe', unique_types[1]: 'O'}
            elif len(unique_types) == 3:
                type_map = {
                    unique_types[0]: 'Fe',
                    unique_types[1]: 'Cr',
                    unique_types[2]: 'O',
                }
            else:
                type_map = {int(t): f'Type{t}' for t in unique_types}
        else:
            type_map = type_to_label('reaxff')

        return _metadata(
            {
                'forcefield': 'reaxff',
                'unit_system': 'real',
                'dt_fs': 0.25,
                'has_charge': True,
                'has_velocity': 'vx' in cols_set,
                'has_element': False,
                'atom_types': type_map,
            }
        )

    if has_element:
        for ff, canonical in FORCE_FIELDS.items():
            alias_elements = {
                element for element, label in canonical.values() if element != label
            }
            canonical_elements = {element for element, _label in canonical.values()}
            if not (alias_elements & labels and labels <= canonical_elements):
                continue
            return _metadata(
                {
                    'forcefield': ff,
                    'unit_system': 'metal',
                    'dt_fs': 0.25,
                    'has_charge': False,
                    'has_velocity': 'vx' in cols_set,
                    'has_element': True,
                    'atom_types': type_to_label(ff),
                }
            )

    if frames and 'type' in col_idx:
        types = frames[0]['atoms'][:, col_idx['type']].astype(int)
        max_type = int(types.max()) if len(types) else 0

        if max_type >= 3:
            unique_types = sorted(set(int(t) for t in types))

            if len(unique_types) == 3:
                type_map = type_to_label('ace')
            else:
                type_counts = {int(t): int(np.sum(types == t)) for t in unique_types}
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
                    'dt_fs': 0.25,
                    'has_charge': False,
                    'has_velocity': 'vx' in cols_set,
                    'has_element': has_element,
                    'atom_types': type_map,
                }
            )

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
