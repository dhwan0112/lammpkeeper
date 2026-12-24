from dataclasses import dataclass
import re

import numpy as np

from lammpkeeper.io.box import Box

ORIENTATIONS = ('random', 'fixed')
LABEL_PATTERN = re.compile(r'\S+')


class PlacementError(ValueError):
    pass


def _is_int(value):
    return isinstance(value, (int, np.integer)) and not isinstance(
        value, (bool, np.bool_)
    )


def _is_number(value):
    return isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(
        value, (bool, np.bool_)
    )


def _label(value):
    if not isinstance(value, str) or not LABEL_PATTERN.fullmatch(value):
        raise PlacementError(
            f'template labels must be non-empty strings without whitespace, got {value!r}'
        )
    return value


def parse_template(template):
    if isinstance(template, dict):
        if (
            set(template) != {'kind', 'labels', 'bond'}
            or template['kind'] != 'diatomic'
        ):
            raise PlacementError(
                "a dict template must be {'kind': 'diatomic', 'labels': [a, b], "
                "'bond': length}"
            )
        labels = template['labels']
        if isinstance(labels, (str, bytes)) or len(tuple(labels)) != 2:
            raise PlacementError('a diatomic template needs exactly two labels')
        bond = template['bond']
        if not _is_number(bond) or not np.isfinite(bond) or bond <= 0:
            raise PlacementError(
                f'diatomic bond must be finite and positive, got {bond!r}'
            )
        return 'diatomic', tuple(_label(v) for v in labels), bond
    try:
        items = tuple(template)
    except TypeError:
        raise PlacementError(
            'template must be a diatomic dict or a list of atoms'
        ) from None
    if not items:
        raise PlacementError('template must contain at least one atom')
    labels = []
    coords = []
    for item in items:
        try:
            label, xyz = item
            xyz = tuple(xyz)
        except (TypeError, ValueError):
            raise PlacementError(
                f'template atoms must be (label, (x, y, z)), got {item!r}'
            ) from None
        if len(xyz) != 3 or not all(_is_number(v) and np.isfinite(v) for v in xyz):
            raise PlacementError(
                f'template coordinates must be three finite numbers, got {xyz!r}'
            )
        labels.append(_label(label))
        coords.append([float(v) for v in xyz])
    return 'explicit', tuple(labels), np.array(coords, dtype=np.float64)


@dataclass(frozen=True, eq=False)
class PlacementRequest:
    species: str
    template: object
    count: int
    region: tuple
    min_distance: float
    seed: int
    orientation: str = 'random'
    clearance: float = None
    max_trials_per_molecule: int = 1000

    def __post_init__(self):
        if not isinstance(self.species, str) or not self.species.strip():
            raise PlacementError('species must be a non-empty string')
        parse_template(self.template)
        if not _is_int(self.count) or self.count < 0:
            raise PlacementError(
                f'count must be a nonnegative integer, got {self.count!r}'
            )
        try:
            region = tuple(tuple(axis) for axis in self.region)
        except TypeError:
            raise PlacementError(
                'region must be ((xlo, xhi), (ylo, yhi), (zlo, zhi))'
            ) from None
        if len(region) != 3 or any(len(axis) != 2 for axis in region):
            raise PlacementError('region must be ((xlo, xhi), (ylo, yhi), (zlo, zhi))')
        for axis, (lo, hi) in zip('xyz', region):
            if not (_is_number(lo) and _is_number(hi)) or not (
                np.isfinite(lo) and np.isfinite(hi)
            ):
                raise PlacementError(f'region {axis} bounds must be finite numbers')
            if hi <= lo:
                raise PlacementError(
                    f'region {axis} must have hi > lo, got [{lo!r}, {hi!r}]'
                )
        if (
            not _is_number(self.min_distance)
            or not np.isfinite(self.min_distance)
            or self.min_distance <= 0
        ):
            raise PlacementError(
                f'min_distance must be finite and positive, got {self.min_distance!r}'
            )
        if not _is_int(self.seed) or self.seed < 0:
            raise PlacementError(
                f'seed must be a nonnegative integer, got {self.seed!r}'
            )
        if self.orientation not in ORIENTATIONS:
            raise PlacementError(
                f'orientation must be one of {ORIENTATIONS}, got {self.orientation!r}'
            )
        if self.clearance is not None and (
            not _is_number(self.clearance)
            or not np.isfinite(self.clearance)
            or self.clearance <= 0
        ):
            raise PlacementError(
                f'clearance must be None or finite and positive, got {self.clearance!r}'
            )
        if (
            not _is_int(self.max_trials_per_molecule)
            or self.max_trials_per_molecule < 1
        ):
            raise PlacementError(
                'max_trials_per_molecule must be a positive integer, '
                f'got {self.max_trials_per_molecule!r}'
            )
        object.__setattr__(self, 'region', region)


@dataclass(frozen=True, eq=False)
class Placement:
    request: PlacementRequest
    positions: np.ndarray
    labels: tuple
    centres: np.ndarray


def _min_image_delta(delta, lengths, pbc):
    out = np.array(delta, dtype=np.float64, copy=True)
    for axis in range(3):
        if pbc[axis]:
            out[..., axis] -= lengths[axis] * np.round(out[..., axis] / lengths[axis])
    return out


def _rotation(cos_theta, sin_theta, phi, spin):
    cp, sp = np.cos(phi), np.sin(phi)
    cs, ss = np.cos(spin), np.sin(spin)
    rz_phi = np.array([[cp, -sp, 0.0], [sp, cp, 0.0], [0.0, 0.0, 1.0]])
    ry = np.array(
        [[cos_theta, 0.0, sin_theta], [0.0, 1.0, 0.0], [-sin_theta, 0.0, cos_theta]]
    )
    rz_spin = np.array([[cs, -ss, 0.0], [ss, cs, 0.0], [0.0, 0.0, 1.0]])
    return rz_phi @ ry @ rz_spin


def _check_region(request, box):
    if not isinstance(box, Box):
        raise PlacementError('box must be a lammpkeeper.io.Box')
    if box.pbc is None:
        raise PlacementError('box.pbc must be resolved before placement (ADR-0003)')
    if not box.is_orthogonal:
        raise PlacementError(
            'triclinic cell not supported by prep writers yet (ADR-0003)'
        )
    for axis, (lo, hi) in enumerate(request.region):
        if not box.pbc[axis] and (lo < box.lo[axis] or hi > box.hi[axis]):
            raise PlacementError(
                f'region {"xyz"[axis]} [{lo!r}, {hi!r}] lies outside the box '
                f'[{box.lo[axis]!r}, {box.hi[axis]!r}] on a non-periodic axis'
            )


def place_molecules(request, box, existing=None):
    _check_region(request, box)
    kind, labels, data = parse_template(request.template)
    count = int(request.count)
    if existing is None:
        existing = np.zeros((0, 3))
    else:
        existing = np.asarray(existing, dtype=np.float64)
        if existing.size == 0:
            existing = existing.reshape(0, 3)
        if (
            existing.ndim != 2
            or existing.shape[1] != 3
            or not np.all(np.isfinite(existing))
        ):
            raise PlacementError('existing must be a finite (n, 3) array')
    if count == 0:
        return Placement(request, np.zeros((0, 3)), (), np.zeros((0, 3)))

    lengths = box.lengths
    pbc = box.pbc
    rng = np.random.default_rng(request.seed)
    (xlo, xhi), (ylo, yhi), (zlo, zhi) = request.region
    min_sep = request.min_distance

    centres = []
    max_trials = count * request.max_trials_per_molecule
    for _ in range(max_trials):
        if len(centres) >= count:
            break
        c = np.array(
            [rng.uniform(xlo, xhi), rng.uniform(ylo, yhi), rng.uniform(zlo, zhi)]
        )
        ok = True
        for e in centres:
            dx = c - e
            for axis in range(3):
                if pbc[axis]:
                    dx[axis] -= lengths[axis] * round(dx[axis] / lengths[axis])
            if np.linalg.norm(dx) < min_sep:
                ok = False
                break
        if ok:
            centres.append(c)

    if len(centres) < count:
        raise PlacementError(
            f'could only place {len(centres)}/{count} {request.species} molecules '
            f'(region x[{xlo:g}, {xhi:g}] y[{ylo:g}, {yhi:g}] z[{zlo:g}, {zhi:g}], '
            f'min distance {min_sep:g}, trial cap {max_trials}); enlarge the region '
            'or reduce count/min_distance'
        )

    positions = []
    for c in centres:
        if kind == 'diatomic':
            if request.orientation == 'random':
                cos_theta = rng.uniform(-1.0, 1.0)
                phi = rng.uniform(0, 2 * np.pi)
                sin_theta = np.sqrt(max(0.0, 1.0 - cos_theta * cos_theta))
                d = np.array(
                    [sin_theta * np.cos(phi), sin_theta * np.sin(phi), cos_theta]
                )
            else:
                d = np.array([0.0, 0.0, 1.0])
            half = d * data / 2
            positions.extend([c + half, c - half])
        else:
            if request.orientation == 'random':
                cos_theta = rng.uniform(-1.0, 1.0)
                phi = rng.uniform(0, 2 * np.pi)
                spin = rng.uniform(0, 2 * np.pi)
                sin_theta = np.sqrt(max(0.0, 1.0 - cos_theta * cos_theta))
                rotated = data @ _rotation(cos_theta, sin_theta, phi, spin).T
            else:
                rotated = data
            positions.extend(c + row for row in rotated)

    out = np.array(positions)
    centres_out = np.array(centres)
    if request.clearance is not None and len(existing):
        worst = None
        bad = 0
        for p in out:
            delta = _min_image_delta(existing - p, lengths, pbc)
            nearest = float(np.min(np.linalg.norm(delta, axis=1)))
            if nearest < request.clearance:
                bad += 1
                worst = nearest if worst is None else min(worst, nearest)
        if bad:
            raise PlacementError(
                f'{bad}/{len(out)} placed {request.species} atom(s) are closer than '
                f'the clearance {request.clearance!r} to existing atoms (closest '
                f'{worst:.4f}); enlarge the region or lower the clearance'
            )
    out.setflags(write=False)
    centres_out.setflags(write=False)
    return Placement(request, out, tuple(labels) * count, centres_out)
