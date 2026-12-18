import warnings

import numpy as np

from lammpkeeper.analysis.validation import (
    _orthogonal_box,
    _require_finite_z,
    _type_ids,
)


def _density_options(z_range, n_bins):
    if (
        isinstance(n_bins, (bool, np.bool_))
        or not isinstance(n_bins, (int, np.integer))
        or n_bins < 1
    ):
        raise ValueError(f'n_bins must be a positive integer, got {n_bins!r}')
    if z_range is None:
        return int(n_bins), None
    try:
        ends = tuple(z_range)
    except TypeError:
        ends = ()
    if len(ends) != 2 or any(
        isinstance(e, (bool, np.bool_, str))
        or not isinstance(e, (int, float, np.integer, np.floating))
        for e in ends
    ):
        raise ValueError(
            f'z_range must be two finite (zlo, zhi) numbers, got {z_range!r}'
        )
    zlo, zhi = float(ends[0]), float(ends[1])
    if not (np.isfinite(zlo) and np.isfinite(zhi) and zlo < zhi):
        raise ValueError(f'z_range must be finite with zlo < zhi, got {z_range!r}')
    return int(n_bins), (zlo, zhi)


def compute_density_profile(
    frames, col_idx, z_range=None, n_bins=200, species_type=None, species_name='all'
):
    zi = col_idx['z']
    ti = col_idx['type']

    n_bins, z_range = _density_options(z_range, n_bins)
    if z_range is None and not frames:
        raise ValueError(
            'z_range is required for an empty trajectory '
            '(no box bounds to derive an automatic range)'
        )

    if z_range is None:
        checked = [_orthogonal_box(fr, 'Density profile')[0] for fr in frames]
        boxes = getattr(frames, 'boxes', None)
        if boxes is not None:
            zlo, zhi = float(boxes[:, 2, 0].min()), float(boxes[:, 2, 1].max())
        else:
            zlo = min(b[2][0] for b in checked)
            zhi = max(b[2][1] for b in checked)
        z_range = _density_options((zlo, zhi), n_bins)[1] if zlo < zhi else None
        if z_range is None:
            raise ValueError(
                f'automatic z_range is degenerate or nonfinite '
                f'(box z bounds {zlo!r}..{zhi!r}); pass an explicit z_range'
            )

    dz = (z_range[1] - z_range[0]) / n_bins
    z_bins = np.linspace(z_range[0] + dz / 2, z_range[1] - dz / 2, n_bins)
    density_sum = np.zeros(n_bins)
    n_used = 0

    selected_types = (
        None if species_type is None else _type_ids(species_type, 'species_type')
    )
    for fr in frames:
        box, _ = _orthogonal_box(fr, 'Density profile')
        atoms = fr['atoms']
        if species_type is not None:
            mask = np.isin(atoms[:, ti], list(selected_types))
            z_coords = atoms[mask, zi]
        else:
            z_coords = atoms[:, zi]
        _require_finite_z(z_coords, fr, 'Density profile')

        Lx = box[0][1] - box[0][0]
        Ly = box[1][1] - box[1][0]
        area = Lx * Ly

        h, _ = np.histogram(z_coords, bins=n_bins, range=z_range)
        density_sum += h / (area * dz)
        n_used += 1

    if n_used == 0:
        warnings.warn(
            'Density profile: no frames; returning zero density with n_frames=0',
            RuntimeWarning,
        )
    density_avg = density_sum / n_used if n_used > 0 else density_sum

    return {
        'z': z_bins,
        'density': density_avg,
        'species': species_name,
        'n_frames': n_used,
    }
