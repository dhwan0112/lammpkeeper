import itertools
import warnings

import numpy as np

from lammpkeeper.core.geometry import minimum_image
from lammpkeeper.analysis.validation import (
    _cell_periodic,
    _dt_param,
    _orthogonal_box,
    _typed_cell,
)


MSD_FRAMES = ('lab', 'comoving')


def _msd_atom_masses(types, masses):
    if not isinstance(masses, dict) or not masses:
        raise ValueError(
            'MSD remove_com needs per-type masses (load a data file with Masses '
            'or pass masses={type: mass}); equal weights are never assumed'
        )
    present = sorted({int(t) for t in types})
    missing = [t for t in present if t not in masses]
    if missing:
        raise ValueError(
            f"MSD remove_com: no mass for atom type(s) {', '.join(map(str, missing))}; "
            'refusing to fall back to equal weights'
        )
    values = np.array([masses[int(t)] for t in types], dtype=float)
    if not np.all(np.isfinite(values)) or np.any(values <= 0):
        raise ValueError('MSD remove_com: masses must be finite and positive')
    return values


def describe_msd_convention(convention):
    text = f"{convention['frame']} frame"
    if convention.get('remove_com'):
        text += ', COM drift removed'
    lengths = convention.get('reference_lengths')
    if lengths:
        text += (
            ', reference box '
            + ' x '.join('-' if v is None else f'{v:g}' for v in lengths)
            + ' A'
        )
    return text


def analyze_msd(
    frames,
    col_idx,
    species_type=None,
    dt_fs=1.0,
    pbc=(True, True, False),
    frame='lab',
    remove_com=False,
    masses=None,
):
    dt_fs = _dt_param(dt_fs, 'MSD')
    if not isinstance(frame, str) or frame not in MSD_FRAMES:
        raise ValueError(
            f"MSD frame must be one of {', '.join(MSD_FRAMES)}; got {frame!r}"
        )
    if not isinstance(remove_com, (bool, np.bool_)):
        raise ValueError(f'MSD remove_com must be a bool; got {remove_com!r}')
    frame_mode = frame
    comoving = frame_mode == 'comoving'
    if len(frames) < 2:
        return None

    try:
        pbc = tuple(pbc)
    except TypeError:
        raise ValueError('MSD pbc must contain exactly three booleans') from None
    if len(pbc) != 3 or not all(isinstance(v, (bool, np.bool_)) for v in pbc):
        raise ValueError('MSD pbc must contain exactly three booleans')

    reference_cell = None
    for frame in frames:
        cell = _typed_cell(frame, 'MSD')
        _cell_periodic(cell, pbc, pbc, 'MSD')
        if cell is not None and not cell.is_orthogonal:
            reference_cell = cell
            break
    if reference_cell is not None:
        for frame in frames:
            cell = _typed_cell(frame, 'MSD')
            if cell is None:
                raise ValueError(
                    'MSD triclinic trajectories cannot mix cell representations'
                )
            _cell_periodic(cell, pbc, pbc, 'MSD')
            if (
                not np.array_equal(cell.bounds[:, 0], reference_cell.bounds[:, 0])
                or not np.array_equal(cell.matrix, reference_cell.matrix)
                or cell.pbc != reference_cell.pbc
            ):
                raise ValueError(
                    f"MSD timestep {frame['timestep']}: triclinic MSD requires "
                    'constant origin, matrix and PBC; cell deformation/flips are unsupported'
                )

    position_cols = [col_idx[k] for k in ('x', 'y', 'z')]
    first = frames[0]
    atoms0 = first['atoms']
    if species_type is None:
        mask = np.ones(len(atoms0), dtype=bool)
    else:
        if isinstance(species_type, (int, np.integer)):
            types = [species_type]
        else:
            try:
                types = list(species_type)
            except TypeError:
                raise ValueError(
                    'MSD species_type must be an integer or iterable of type IDs'
                ) from None
        if any(
            isinstance(t, (bool, np.bool_))
            or not isinstance(t, (int, np.integer))
            or t <= 0
            for t in types
        ):
            raise ValueError('MSD species_type must contain positive integer type IDs')
        mask = np.isin(atoms0[:, col_idx['type']], types)

    if not np.any(mask):
        return None
    id_col = col_idx.get('id')
    if id_col is None:
        raise ValueError(
            'MSD requires an explicit atom ID (id) column to track the initial cohort'
        )

    def sorted_atoms(frame):
        atoms = frame['atoms']
        ids = atoms[:, id_col]
        step = frame['timestep']
        if (
            not np.all(np.isfinite(ids))
            or np.any(ids <= 0)
            or np.any(ids != np.floor(ids))
        ):
            raise ValueError(
                f'MSD timestep {step}: atom IDs must be finite positive integers'
            )
        order = np.argsort(ids)
        ids = ids[order]
        if np.any(ids[1:] == ids[:-1]):
            raise ValueError(f'MSD timestep {step}: duplicate atom IDs')
        return atoms[order], ids

    def box_bounds(frame):
        if reference_cell is not None:
            return reference_cell.bounds[:, 0], reference_cell.lengths
        box, lengths = _orthogonal_box(frame, 'MSD')
        return box[:, 0], lengths

    ref_lo, ref_len = box_bounds(first)
    ordered0, initial_ids = sorted_atoms(first)
    selected_ids = np.sort(atoms0[mask, id_col])
    tracked_ids = initial_ids if remove_com else selected_ids
    sel_rows = np.searchsorted(tracked_ids, selected_ids)
    atom_masses = None
    if remove_com:
        if 'type' not in col_idx:
            raise ValueError(
                'MSD remove_com requires an atom type column to assign masses'
            )
        atom_masses = _msd_atom_masses(ordered0[:, col_idx['type']], masses)
    indices = np.searchsorted(initial_ids, tracked_ids)
    ref_pos = ordered0[indices][:, position_cols].astype(float, copy=True)
    if not np.all(np.isfinite(ref_pos)):
        raise ValueError(
            f"MSD timestep {first['timestep']}: selected positions must be finite"
        )
    prev_pos = ref_pos.copy()
    prev_lo, prev_len = ref_lo, ref_len
    unwrapped = ref_pos.copy()
    reported_new_ids = set()

    t0 = first['timestep']
    time_arr, msd_arr = [0.0], [0.0]
    wrap_dims = [dim for dim, periodic in enumerate(pbc) if periodic]

    for fr in itertools.islice(frames, 1, None):
        lo, lengths = box_bounds(fr)
        ordered, ids = sorted_atoms(fr)
        present = np.isin(tracked_ids, ids, assume_unique=True)
        if not np.all(present):
            missing = tracked_ids[~present]
            preview = ', '.join(str(int(v)) for v in missing[:8])
            raise ValueError(
                f"MSD timestep {fr['timestep']}: missing {len(missing)} tracked atom ID(s) "
                f'[{preview}]; cannot unwrap across missing samples'
            )
        added = np.setdiff1d(ids, initial_ids, assume_unique=True)
        new_ids = set(added) - reported_new_ids
        if new_ids:
            warnings.warn(
                f"MSD timestep {fr['timestep']}: {len(new_ids)} new atom ID(s) ignored; "
                'tracking the fixed initial cohort',
                RuntimeWarning,
                stacklevel=2,
            )
            reported_new_ids.update(new_ids)
        indices = np.searchsorted(ids, tracked_ids)
        cur_pos = ordered[indices][:, position_cols].astype(float, copy=False)
        if not np.all(np.isfinite(cur_pos)):
            raise ValueError(
                f"MSD timestep {fr['timestep']}: selected positions must be finite"
            )

        delta = cur_pos - prev_pos
        if reference_cell is not None:
            delta = minimum_image(delta, reference_cell)
        else:
            for dim in wrap_dims:
                at_ref = (
                    lo[dim] == ref_lo[dim]
                    and lengths[dim] == ref_len[dim]
                    and prev_lo[dim] == ref_lo[dim]
                    and prev_len[dim] == ref_len[dim]
                )
                if comoving and not at_ref:
                    ds = (cur_pos[:, dim] - lo[dim]) / lengths[dim] - (
                        prev_pos[:, dim] - prev_lo[dim]
                    ) / prev_len[dim]
                    delta[:, dim] = (ds - np.round(ds)) * ref_len[dim]
                else:
                    delta[:, dim] -= lengths[dim] * np.round(
                        delta[:, dim] / lengths[dim]
                    )
        unwrapped += delta
        prev_pos = cur_pos.copy()
        prev_lo, prev_len = lo, lengths

        disp = unwrapped - ref_pos
        if remove_com:
            disp = disp - (atom_masses @ disp) / np.sum(atom_masses)
        disp = disp[sel_rows]
        msd = np.mean(np.sum(disp**2, axis=1))
        time_arr.append((fr['timestep'] - t0) * dt_fs / 1000)
        msd_arr.append(msd)

    reference_lengths = None
    if comoving:
        reference_lengths = tuple(
            float(ref_len[d]) if pbc[d] else None for d in range(3)
        )
    convention = {
        'frame': frame_mode,
        'remove_com': bool(remove_com),
        'reference_lengths': reference_lengths,
    }
    return {
        'time': np.array(time_arr),
        'msd': np.array(msd_arr),
        'msd_convention': convention,
    }
