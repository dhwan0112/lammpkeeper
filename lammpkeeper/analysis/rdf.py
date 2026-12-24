import warnings

import numpy as np

from lammpkeeper.io import Box
from lammpkeeper.core.geometry import minimum_image, unique_image_radius
from lammpkeeper.analysis.validation import (
    _cell_periodic,
    _orthogonal_box,
    _type_ids,
    _typed_cell,
)


_RDF_MAX_IMAGE = 2**45


def _check_rdf_image_range(pos_a, pos_b, lo, L, periodic, step=None):
    for dim, is_periodic in enumerate(periodic):
        if not is_periodic:
            continue
        for pos in (pos_a, pos_b):
            if np.any(np.abs(pos[:, dim] - lo[dim]) / L[dim] > _RDF_MAX_IMAGE):
                where = '' if step is None else f' timestep {step}'
                raise ValueError(
                    f'RDF{where}: periodic image coefficients exceed the '
                    f'2**45 geometry limit on axis {"xyz"[dim]}'
                )


def _rdf_candidate_pairs(pos_a, pos_b, box, r_max, z_pbc, same_species=False, pbc=None):
    if isinstance(box, Box):
        if not box.is_orthogonal:
            return None
        pbc = _cell_periodic(box, pbc, (True, True, z_pbc), 'RDF candidates')
        box = box.bounds
    try:
        from scipy.spatial import cKDTree
    except ImportError:
        return None

    lo = box[:, 0]
    L = box[:, 1] - box[:, 0]
    boxsize = L.astype(float)
    periodic = (True, True, z_pbc) if pbc is None else pbc
    _check_rdf_image_range(pos_a, pos_b, lo, L, periodic)
    scale = max(
        float(np.abs(pos_a).max()), float(np.abs(pos_b).max()), float(np.abs(lo).max())
    )
    pad = 16.0 * np.finfo(np.float64).eps * scale
    wa = pos_a - lo
    wb = pos_b - lo
    for dim, is_periodic in enumerate(periodic):
        if is_periodic:
            for w, pos in ((wa, pos_a), (wb, pos_b)):
                w[:, dim] = (
                    np.fmod(pos[:, dim], L[dim]) - np.fmod(lo[dim], L[dim])
                ) % L[dim]
                w[w[:, dim] >= L[dim], dim] = 0.0
        else:
            lower = min(wa[:, dim].min(), wb[:, dim].min())
            wa[:, dim] -= lower
            wb[:, dim] -= lower
            boxsize[dim] = max(wa[:, dim].max(), wb[:, dim].max()) + 2 * r_max + 1.0

    radius = r_max * (1 + 1e-6) + 1e-6 + pad
    tree_a = cKDTree(wa, boxsize=boxsize)
    if same_species:
        pairs = tree_a.query_pairs(radius, output_type='ndarray')
        return pairs[:, 0], pairs[:, 1], 2
    tree_b = cKDTree(wb, boxsize=boxsize)
    near = tree_a.sparse_distance_matrix(tree_b, radius, output_type='ndarray')
    return near['i'].astype(np.intp), near['j'].astype(np.intp), 1


def compute_rdf(
    frames,
    col_idx,
    type_a=1,
    type_b=2,
    r_max=6.0,
    n_bins=200,
    max_frames=20,
    label_a=None,
    label_b=None,
    z_pbc=False,
    pbc=None,
):
    types_a, types_b = _type_ids(type_a, 'type_a'), _type_ids(type_b, 'type_b')
    try:
        periodic = (True, True, z_pbc) if pbc is None else tuple(pbc)
    except TypeError:
        raise ValueError('RDF pbc must contain exactly three booleans') from None
    if len(periodic) != 3 or not all(isinstance(v, (bool, np.bool_)) for v in periodic):
        raise ValueError('RDF pbc must contain exactly three booleans')
    if not np.isfinite(r_max) or r_max <= 0:
        raise ValueError('RDF r_max must be finite and positive')
    for name, value in (('n_bins', n_bins), ('max_frames', max_frames)):
        if (
            isinstance(value, (bool, np.bool_))
            or not isinstance(value, (int, np.integer))
            or value <= 0
        ):
            raise ValueError(f'RDF {name} must be a positive integer')
    label_a = '+'.join(map(str, sorted(types_a))) if label_a is None else label_a
    label_b = '+'.join(map(str, sorted(types_b))) if label_b is None else label_b
    same_species = types_a == types_b
    xi, yi, zi, ti = col_idx['x'], col_idx['y'], col_idx['z'], col_idx['type']
    dr = r_max / n_bins
    g_total = np.zeros(n_bins)
    n_frames_used = 0
    r_complete, limit_step = None, None
    bins_edge = np.linspace(0, r_max, n_bins + 1)
    r_centers = (bins_edge[:-1] + bins_edge[1:]) / 2
    shell_vol = (4 / 3) * np.pi * np.diff(bins_edge**3)

    truncated = len(frames) > max_frames
    use_frames = frames[-max_frames:] if truncated else frames
    frame_window = {
        'first_step': int(use_frames[0]['timestep']) if len(use_frames) else None,
        'last_step': int(use_frames[-1]['timestep']) if len(use_frames) else None,
        'n_frames': len(use_frames),
        'selection': 'last' if truncated else 'all',
    }

    for fr in use_frames:
        cell = _typed_cell(fr, 'RDF')
        if cell is not None and cell.is_orthogonal and pbc is None:
            if cell.pbc is not None and tuple(bool(f) for f in cell.pbc) != periodic:
                raise ValueError(
                    f"RDF timestep {fr['timestep']}: legacy z_pbc={z_pbc} gives PBC {periodic}, "
                    f'but the frame Box declares {tuple(bool(f) for f in cell.pbc)}; '
                    'pass pbc= explicitly (it must match the Box)'
                )
            frame_periodic = periodic
        else:
            frame_periodic = _cell_periodic(cell, pbc, periodic, 'RDF')
        triclinic = cell is not None and not cell.is_orthogonal
        if triclinic:
            box, L = cell.bounds, cell.lengths
        else:
            box, L = _orthogonal_box(fr, 'RDF')
        atoms = fr['atoms']
        types = atoms[:, ti].astype(int)
        mask_a = (
            types == next(iter(types_a))
            if len(types_a) == 1
            else np.isin(types, list(types_a))
        )
        mask_b = (
            types == next(iter(types_b))
            if len(types_b) == 1
            else np.isin(types, list(types_b))
        )

        pos_a = np.asarray(atoms[mask_a][:, [xi, yi, zi]], dtype=np.float64)
        pos_b = np.asarray(atoms[mask_b][:, [xi, yi, zi]], dtype=np.float64)
        if not np.all(np.isfinite(pos_a)) or not np.all(np.isfinite(pos_b)):
            raise ValueError(
                f"RDF timestep {fr['timestep']}: selected positions must be finite"
            )

        if len(pos_a) == 0 or len(pos_b) == 0:
            warnings.warn(
                f"RDF timestep {fr['timestep']}: empty species selection; "
                'frame excluded from RDF average',
                RuntimeWarning,
                stacklevel=2,
            )
            continue

        if triclinic:
            frame_limit = unique_image_radius(cell)
        else:
            periodic_lengths = [
                L[dim] for dim, wrap in enumerate(frame_periodic) if wrap
            ]
            frame_limit = (
                float(min(periodic_lengths)) / 2.0 if periodic_lengths else float('inf')
            )
        if r_complete is None or frame_limit < r_complete:
            r_complete, limit_step = frame_limit, fr['timestep']

        if not triclinic:
            _check_rdf_image_range(
                pos_a, pos_b, box[:, 0], L, frame_periodic, step=fr['timestep']
            )
        pairs = (
            None
            if triclinic
            else _rdf_candidate_pairs(
                pos_a,
                pos_b,
                box,
                r_max,
                z_pbc,
                same_species=same_species,
                pbc=frame_periodic,
            )
        )
        hist = np.zeros(n_bins)
        if pairs is not None:
            ia, ib, weight = pairs
            d = pos_b[ib] - pos_a[ia]
            for dim, wrap in enumerate(frame_periodic):
                if wrap:
                    d[:, dim] -= L[dim] * np.round(d[:, dim] / L[dim])
            r = np.linalg.norm(d, axis=1)
            valid = (r > 0) & (r < r_max)
            bi = (r[valid] / dr).astype(int)
            bi = bi[bi < n_bins]
            hist += weight * np.bincount(bi, minlength=n_bins)
        else:
            for p in pos_a:
                d = pos_b - p
                if triclinic:
                    d = minimum_image(d, cell)
                else:
                    for dim, wrap in enumerate(frame_periodic):
                        if wrap:
                            d[:, dim] -= L[dim] * np.round(d[:, dim] / L[dim])
                r = np.linalg.norm(d, axis=1)
                valid = (r > 0) & (r < r_max)
                bi = (r[valid] / dr).astype(int)
                bi = bi[bi < n_bins]
                np.add.at(hist, bi, 1)
        rho_b = len(pos_b) / (cell.volume if triclinic else np.prod(L))
        g_total += hist / (len(pos_a) * shell_vol * rho_b)
        n_frames_used += 1

    g = g_total / n_frames_used if n_frames_used else g_total
    if r_complete is not None and r_max > r_complete:
        warnings.warn(
            f'RDF {label_a}-{label_b}: r_max {r_max:g} Å exceeds r_complete '
            f'{r_complete:g} Å (half the shortest periodic lattice vector, '
            f'timestep {limit_step}); g(r) beyond {r_complete:g} Å counts nearest '
            f'images only and undercounts pairs. Use r_max <= {r_complete:g} Å '
            'for a complete RDF.',
            RuntimeWarning,
            stacklevel=2,
        )
    return {
        'r': r_centers,
        'g': g,
        'label': f'{label_a}-{label_b}',
        'n_frames': n_frames_used,
        'frame_window': frame_window,
        'r_max': float(r_max),
        'r_complete': r_complete,
    }


def rdf_incomplete_from(data):
    if not isinstance(data, dict):
        return None
    limit, r_max = data.get('r_complete'), data.get('r_max')
    if limit is None or r_max is None or not np.isfinite(limit):
        return None
    return float(limit) if r_max > limit else None
