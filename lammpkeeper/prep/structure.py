from dataclasses import dataclass, field
import os
import re
import warnings

import numpy as np

from lammpkeeper.io.box import Box

TRICLINIC_MESSAGE = 'triclinic cell not supported by prep writers yet (ADR-0003)'
TILT_TOLERANCE = 1e-9
ASE_BUILDERS = (
    'bulk',
    'bcc100',
    'bcc110',
    'bcc111',
    'fcc100',
    'fcc110',
    'fcc111',
    'hcp0001',
    'diamond100',
    'diamond111',
)
SUPPORTED_ATOM_STYLES = ('atomic', 'charge')
KEPT_DATA_SECTIONS = ('Masses', 'Atoms')
LABEL_PATTERN = re.compile(r'\S+')


class StructureError(ValueError):
    pass


@dataclass(frozen=True, eq=False)
class Structure:
    positions: np.ndarray
    labels: tuple
    box: Box
    provenance: dict = field(default_factory=dict)

    def __post_init__(self):
        try:
            positions = np.array(self.positions, dtype=np.float64, copy=True)
        except (TypeError, ValueError):
            raise StructureError('positions must be a numeric (N, 3) array') from None
        if positions.ndim != 2 or positions.shape[1] != 3:
            if positions.size == 0 and positions.ndim == 1:
                positions = positions.reshape(0, 3)
            else:
                raise StructureError(
                    f'positions must have shape (N, 3), got {positions.shape}'
                )
        if not np.all(np.isfinite(positions)):
            raise StructureError('positions must be finite')
        positions.setflags(write=False)
        if isinstance(self.labels, (str, bytes)):
            raise StructureError('labels must be a sequence of strings')
        labels = tuple(self.labels)
        if len(labels) != len(positions):
            raise StructureError(f'{len(labels)} labels for {len(positions)} positions')
        for label in labels:
            if not isinstance(label, str) or not LABEL_PATTERN.fullmatch(label):
                raise StructureError(
                    f'labels must be non-empty strings without whitespace, got {label!r}'
                )
        if not isinstance(self.box, Box):
            raise StructureError('box must be a lammpkeeper.io.Box')
        if self.box.pbc is None:
            raise StructureError(
                'box.pbc must be three booleans, not unresolved (ADR-0003)'
            )
        if not self.box.is_orthogonal:
            raise StructureError(TRICLINIC_MESSAGE)
        if not isinstance(self.provenance, dict):
            raise StructureError('provenance must be a dict')
        object.__setattr__(self, 'positions', positions)
        object.__setattr__(self, 'labels', labels)

    @property
    def n_atoms(self):
        return len(self.labels)


def _orthogonal_box_from_cell(cell, pbc, origin=(0.0, 0.0, 0.0)):
    cell = np.asarray(cell, dtype=np.float64)
    if cell.shape != (3, 3) or not np.all(np.isfinite(cell)):
        raise StructureError('cell must be a finite 3x3 matrix')
    diagonal = np.diag(cell)
    off = cell - np.diag(diagonal)
    scale = float(np.max(np.abs(diagonal))) if np.any(diagonal) else 1.0
    if np.any(np.abs(off) > TILT_TOLERANCE * scale):
        upper = np.triu(off, 1)
        if np.any(np.abs(upper) > TILT_TOLERANCE * scale):
            raise StructureError(
                'cell vectors are not lower-triangular (a along x, b in the xy '
                'plane); prep does not rotate cells silently'
            )
        raise StructureError(TRICLINIC_MESSAGE)
    lo = tuple(float(v) for v in origin)
    hi = tuple(lo[i] + float(diagonal[i]) for i in range(3))
    try:
        return Box(lo, hi, (0.0, 0.0, 0.0), tuple(bool(v) for v in pbc))
    except ValueError as exc:
        raise StructureError(f'invalid cell: {exc}') from None


def _json_value(value, path):
    if value is None or isinstance(value, (bool, int, float, str)):
        if isinstance(value, float) and not np.isfinite(value):
            raise StructureError(f'{path} must be a finite number')
        return value
    if isinstance(value, (list, tuple)):
        return [_json_value(item, f'{path}[{i}]') for i, item in enumerate(value)]
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise StructureError(f'{path} keys must be strings, got {key!r}')
            out[key] = _json_value(item, f'{path}.{key}')
        return out
    raise StructureError(
        f'{path} must hold JSON values only, got {type(value).__name__}'
    )


def _ase_builder_table():
    try:
        import ase
        from ase.build import (
            bcc100,
            bcc110,
            bcc111,
            bulk,
            diamond100,
            diamond111,
            fcc100,
            fcc110,
            fcc111,
            hcp0001,
        )
    except ImportError:
        raise StructureError(
            'ASE is required for AseSource; install it with: pip install ase'
        ) from None
    table = {
        'bulk': bulk,
        'bcc100': bcc100,
        'bcc110': bcc110,
        'bcc111': bcc111,
        'fcc100': fcc100,
        'fcc110': fcc110,
        'fcc111': fcc111,
        'hcp0001': hcp0001,
        'diamond100': diamond100,
        'diamond111': diamond111,
    }
    return table, ase.__version__


@dataclass(frozen=True)
class AseSource:
    builder: str
    symbol: str
    size: tuple = (1, 1, 1)
    kwargs: dict = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.builder, str) or self.builder not in ASE_BUILDERS:
            raise StructureError(
                f'unknown ASE builder {self.builder!r}; allowed: '
                + ', '.join(ASE_BUILDERS)
            )
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise StructureError('symbol must be a non-empty string')
        try:
            size = tuple(self.size)
        except TypeError:
            raise StructureError('size must be three positive integers') from None
        if (
            len(size) != 3
            or any(
                isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer))
                for n in size
            )
            or any(n < 1 for n in size)
        ):
            raise StructureError('size must be three positive integers')
        if not isinstance(self.kwargs, dict):
            raise StructureError('kwargs must be a dict of JSON values')
        kwargs = _json_value(self.kwargs, 'kwargs')
        if self.builder != 'bulk' and 'size' in kwargs:
            raise StructureError('pass size as the size field, not in kwargs')
        object.__setattr__(self, 'size', tuple(int(n) for n in size))
        object.__setattr__(self, 'kwargs', kwargs)

    def load(self):
        table, version = _ase_builder_table()
        build = table[self.builder]
        try:
            if self.builder == 'bulk':
                atoms = build(self.symbol, **self.kwargs).repeat(self.size)
            else:
                atoms = build(self.symbol, size=self.size, **self.kwargs)
        except (TypeError, ValueError, KeyError) as exc:
            raise StructureError(
                f'ASE {self.builder}({self.symbol!r}) failed: {exc}'
            ) from None
        box = _orthogonal_box_from_cell(atoms.get_cell()[:], atoms.get_pbc())
        provenance = {
            'kind': 'ase',
            'text': f'ASE {version} {self.builder}',
            'ase_version': version,
            'builder': self.builder,
            'symbol': self.symbol,
            'size': list(self.size),
            'kwargs': self.kwargs,
        }
        return Structure(
            atoms.get_positions(), tuple(atoms.get_chemical_symbols()), box, provenance
        )


@dataclass(frozen=True)
class CifSource:
    path: str
    repeat: tuple = (1, 1, 1)

    def __post_init__(self):
        path = os.fspath(self.path)
        if not isinstance(path, str) or not path.strip():
            raise StructureError('CIF path must be a non-empty string')
        if path.lower().startswith('cod:'):
            raise StructureError(
                'cod: sources are not supported by prep (no network); '
                'download the CIF and pass a local path'
            )
        try:
            repeat = tuple(self.repeat)
        except TypeError:
            raise StructureError('repeat must be three positive integers') from None
        if (
            len(repeat) != 3
            or any(
                isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer))
                for n in repeat
            )
            or any(n < 1 for n in repeat)
        ):
            raise StructureError('repeat must be three positive integers')
        object.__setattr__(self, 'path', path)
        object.__setattr__(self, 'repeat', tuple(int(n) for n in repeat))

    def load(self):
        if not os.path.isfile(self.path):
            raise StructureError(f'CIF file not found: {self.path}')
        from lammpkeeper.post.references import parse_cif

        crystal = parse_cif(self.path)
        if not crystal:
            raise StructureError(f'no usable crystal in CIF file {self.path}')
        cell = np.asarray(crystal['cell'], dtype=np.float64)
        atoms = crystal['atoms']
        if not atoms:
            raise StructureError(f'no atoms in CIF file {self.path}')
        nx, ny, nz = self.repeat
        unit = _orthogonal_box_from_cell(cell, (True, True, True))
        lengths = np.asarray(unit.lengths)
        frac = np.array([site[1] for site in atoms], dtype=np.float64)
        labels = [site[0] for site in atoms]
        base = frac @ np.diag(np.diag(cell))
        shifts = [(i, j, k) for i in range(nx) for j in range(ny) for k in range(nz)]
        positions = np.concatenate(
            [base + np.array(s, dtype=np.float64) * lengths for s in shifts]
        )
        box = Box(
            (0.0, 0.0, 0.0),
            tuple(float(v) for v in lengths * np.array(self.repeat)),
            (0.0, 0.0, 0.0),
            (True, True, True),
        )
        provenance = {
            'kind': 'cif',
            'text': f'CIF {os.path.basename(self.path)} repeat {nx}x{ny}x{nz}',
            'path': self.path,
            'name': crystal.get('name'),
            'repeat': list(self.repeat),
        }
        return Structure(positions, tuple(labels) * len(shifts), box, provenance)


def _scan_data_file(path):
    sections = []
    atom_style = None
    with open(path, 'r') as handle:
        next(handle, None)
        for line in handle:
            body, _, comment = line.partition('#')
            stripped = body.strip()
            if not stripped or not stripped[0].isalpha():
                continue
            if re.fullmatch(
                r'[A-Za-z][A-Za-z0-9]*(?: [A-Za-z][A-Za-z0-9]*)*', stripped
            ):
                if stripped == 'Atoms':
                    tokens = comment.split()
                    atom_style = tokens[0] if tokens else None
                if stripped not in KEPT_DATA_SECTIONS:
                    sections.append(stripped)
    return sections, atom_style


@dataclass(frozen=True)
class DataFileSource:
    path: str
    type_labels: dict = None
    pbc: tuple = None

    def __post_init__(self):
        path = os.fspath(self.path)
        if not isinstance(path, str) or not path.strip():
            raise StructureError('data file path must be a non-empty string')
        if self.pbc is None:
            raise StructureError(
                'a data file carries no periodic flags; pass pbc=(bool, bool, bool)'
            )
        try:
            pbc = tuple(self.pbc)
        except TypeError:
            raise StructureError('pbc must be three booleans') from None
        if len(pbc) != 3 or not all(isinstance(v, (bool, np.bool_)) for v in pbc):
            raise StructureError('pbc must be three booleans')
        labels = None
        if self.type_labels is not None:
            if not isinstance(self.type_labels, dict):
                raise StructureError('type_labels must map type numbers to labels')
            labels = {}
            for tid, label in self.type_labels.items():
                if (
                    isinstance(tid, (bool, np.bool_))
                    or not isinstance(tid, (int, np.integer))
                    or tid < 1
                ):
                    raise StructureError(
                        f'type_labels keys must be positive integers, got {tid!r}'
                    )
                if not isinstance(label, str) or not LABEL_PATTERN.fullmatch(label):
                    raise StructureError(
                        f'type_labels values must be non-empty strings without '
                        f'whitespace, got {label!r}'
                    )
                labels[int(tid)] = label
        object.__setattr__(self, 'path', path)
        object.__setattr__(self, 'pbc', tuple(bool(v) for v in pbc))
        object.__setattr__(self, 'type_labels', labels)

    def load(self):
        from lammpkeeper.post.parsers import read_data_file

        if not os.path.isfile(self.path):
            raise StructureError(f'data file not found: {self.path}')
        sections, atom_style = _scan_data_file(self.path)
        if atom_style is not None and atom_style not in SUPPORTED_ATOM_STYLES:
            raise StructureError(
                f'atom_style {atom_style!r} not supported by prep yet; '
                'only atomic and charge are'
            )
        if sections:
            warnings.warn(
                f'{self.path}: ignoring section(s) not written by prep: '
                + ', '.join(sections),
                UserWarning,
                stacklevel=2,
            )
        data = read_data_file(self.path, pbc=self.pbc)
        atoms = data['atoms']
        masses_labels = data['species']
        explicit = self.type_labels or {}
        for tid, label in explicit.items():
            other = masses_labels.get(tid)
            if other is not None and other != label:
                warnings.warn(
                    f'{self.path}: type_labels gives type {tid} the label {label!r} '
                    f'but the Masses comment says {other!r}; the explicit label wins',
                    UserWarning,
                    stacklevel=2,
                )
        types = sorted({int(t) for t in atoms[:, 1]})
        resolved = {}
        missing = []
        for tid in types:
            label = explicit.get(tid, masses_labels.get(tid))
            if label is None:
                missing.append(tid)
            else:
                resolved[tid] = label
        if missing:
            raise StructureError(
                f'{self.path}: no label for atom type(s) {missing}; pass '
                'type_labels={type: label} or add "# label" comments to Masses'
            )
        labels = tuple(resolved[int(t)] for t in atoms[:, 1])
        provenance = {
            'kind': 'data',
            'text': f'data file {os.path.basename(self.path)}',
            'path': self.path,
            'atom_style': atom_style,
            'ignored_sections': sections,
            'type_labels': {str(t): resolved[t] for t in types},
        }
        return Structure(atoms[:, 2:5], labels, data['cell'], provenance)
