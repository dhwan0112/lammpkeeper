import numpy as np
from lammpkeeper.io import Box
from lammpkeeper.core.geometry import to_fractional


def _type_ids(selection, name):
    if isinstance(selection, (int, np.integer)):
        members = [selection]
    else:
        try:
            members = list(selection)
        except TypeError:
            raise ValueError(
                f'{name} must be an integer or iterable of type IDs'
            ) from None
    if not members or any(
        isinstance(t, (bool, np.bool_))
        or not isinstance(t, (int, np.integer))
        or t <= 0
        for t in members
    ):
        raise ValueError(f'{name} must contain positive integer type IDs')
    return frozenset(map(int, members))


def _typed_cell(frame, analysis):
    if 'cell' not in frame:
        return None
    cell = frame['cell']
    context = f"{analysis} timestep {frame['timestep']}"
    if not isinstance(cell, Box):
        raise ValueError(f'{context}: cell must be a Box')
    bounds = np.asarray(cell.bounds, dtype=float)
    matrix = np.asarray(cell.matrix, dtype=float)
    if (
        bounds.shape != (3, 2)
        or matrix.shape != (3, 3)
        or not np.all(np.isfinite(bounds))
        or not np.all(np.isfinite(matrix))
        or not np.isfinite(cell.volume)
        or cell.volume <= 0
    ):
        raise ValueError(f'{context}: cell geometry must be finite and positive')
    if 'box' in frame:
        legacy = np.asarray(frame['box'], dtype=float)
        if legacy.shape != (3, 2) or not np.array_equal(legacy, bounds):
            raise ValueError(f'{context}: cell and compatibility box bounds disagree')
    for key in ('tilt', 'tilt_factors'):
        if key in frame:
            retained = np.asarray(frame[key], dtype=float)
            if retained.shape != (3,) or not np.array_equal(retained, cell.tilt):
                raise ValueError(f'{context}: cell and retained {key} disagree')
    for dim, key in enumerate(('xy', 'xz', 'yz')):
        if key in frame:
            retained = np.asarray(frame[key], dtype=float)
            if retained.shape != () or retained != cell.tilt[dim]:
                raise ValueError(f'{context}: cell and retained {key} disagree')
    if 'triclinic' in frame:
        marker = frame['triclinic']
        if not isinstance(marker, (bool, np.bool_)):
            raise ValueError(
                f'{context}: retained triclinic flag must be a boolean scalar'
            )
        if bool(marker) != (not cell.is_orthogonal):
            raise ValueError(f'{context}: cell and retained triclinic flag disagree')
    try:
        to_fractional(np.empty((0, 3), dtype=np.float64), cell)
    except ValueError as exc:
        raise ValueError(f'{context}: unsupported numerical geometry: {exc}') from exc
    with np.errstate(over='ignore', divide='ignore', invalid='ignore'):
        inverse_volume = np.float64(1.0) / cell.volume
    if not np.isfinite(inverse_volume):
        raise ValueError(
            f'{context}: geometry volume is too small for finite density normalization'
        )
    return cell


def _cell_periodic(cell, explicit, fallback, analysis):
    if cell is None:
        return fallback
    if cell.pbc is None:
        if not cell.is_orthogonal:
            raise ValueError(f'{analysis}: triclinic Box PBC is unresolved')
        return fallback
    if explicit is not None and tuple(explicit) != tuple(cell.pbc):
        raise ValueError(f'{analysis}: explicit PBC and Box PBC disagree')
    return tuple(cell.pbc)


def _guard_slab_frame(frame, analysis):
    if (
        'cell' in frame
        or frame.get('triclinic', False)
        or any(key in frame for key in ('tilt', 'tilt_factors', 'xy', 'xz', 'yz'))
    ):
        _orthogonal_box(frame, analysis)


def _orthogonal_box(frame, analysis):
    cell = _typed_cell(frame, analysis)
    box = np.asarray(frame['box'] if 'box' in frame else cell.bounds, dtype=float)
    tilted = any(
        np.any(np.asarray(frame.get(key, 0), dtype=float) != 0)
        for key in ('tilt', 'tilt_factors', 'xy', 'xz', 'yz')
    )
    if (
        box.shape != (3, 2)
        or tilted
        or (cell is not None and not cell.is_orthogonal)
        or (cell is None and frame.get('triclinic', False))
    ):
        raise ValueError(
            f"{analysis} timestep {frame['timestep']}: requires orthogonal (3, 2) "
            'bounds; triclinic geometry is unsupported'
        )
    lengths = box[:, 1] - box[:, 0]
    if (
        not np.all(np.isfinite(box))
        or not np.all(np.isfinite(lengths))
        or np.any(lengths <= 0)
    ):
        raise ValueError(
            f"{analysis} timestep {frame['timestep']}: box lengths must be finite and positive"
        )
    return box, lengths


def _require_finite_charges(charges, frame, analysis):
    if not np.all(np.isfinite(charges)):
        raise ValueError(
            f"{analysis} timestep {frame.get('timestep', 'unknown')}: "
            'selected charges contain nonfinite values (NaN/Inf)'
        )


def _require_finite_z(z, frame, analysis):
    bad = int(np.size(z) - np.count_nonzero(np.isfinite(z)))
    if bad:
        raise ValueError(
            f"{analysis} timestep {frame.get('timestep', 'unknown')}: "
            f'{bad} selected z coordinate(s) are nonfinite (NaN/Inf); '
            'the analysis requires finite z'
        )


def _is_real(value):
    return not isinstance(value, (bool, np.bool_, str)) and isinstance(
        value, (int, float, np.integer, np.floating)
    )


def _finite_param(value, name, analysis, positive=False):
    if not _is_real(value) or not np.isfinite(value) or (positive and value <= 0):
        need = 'a finite number > 0' if positive else 'a finite number'
        raise ValueError(f'{analysis}: {name} must be {need}, got {value!r}')
    return float(value)


def _dt_param(dt_fs, analysis):
    return _finite_param(dt_fs, 'dt_fs', analysis, positive=True)


def _range_param(z_range, name, analysis):
    if z_range is None:
        return None
    try:
        ends = tuple(z_range)
    except TypeError:
        ends = ()
    if len(ends) != 2 or not all(_is_real(e) for e in ends):
        raise ValueError(
            f'{analysis}: {name} must be two finite (lo, hi) numbers, got {z_range!r}'
        )
    lo, hi = float(ends[0]), float(ends[1])
    if not (np.isfinite(lo) and np.isfinite(hi) and lo < hi):
        raise ValueError(
            f'{analysis}: {name} must be finite with lo < hi, got {z_range!r}'
        )
    return lo, hi


def _count_param(value, name, analysis):
    if (
        isinstance(value, (bool, np.bool_))
        or not isinstance(value, (int, np.integer))
        or value < 1
    ):
        raise ValueError(
            f'{analysis}: {name} must be a positive integer, got {value!r}'
        )
    return int(value)
