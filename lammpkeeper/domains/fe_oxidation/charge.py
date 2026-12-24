import warnings

import numpy as np

from lammpkeeper.analysis.validation import (
    _count_param,
    _dt_param,
    _finite_param,
    _guard_slab_frame,
    _range_param,
    _require_finite_charges,
    _require_finite_z,
    _type_ids,
)
from lammpkeeper.domains.fe_oxidation.constants import (
    Q_OXIDIZED_E,
)


def analyze_charge_evolution(
    frames, col_idx, dt_fs=0.25, z_range=None, q_thr=Q_OXIDIZED_E, fe_type=1
):
    z_range = _range_param(z_range, 'z_range', 'Charge evolution')
    q_thr = _finite_param(q_thr, 'q_thr', 'Charge evolution')
    dt_fs = _dt_param(dt_fs, 'Charge evolution')
    zi = col_idx.get('z')
    if z_range is not None and zi is None:
        raise ValueError("Charge evolution region z_range requires a 'z' column")
    qi = col_idx.get('q')
    ti = col_idx['type']
    if qi is None:
        if z_range is not None:
            for fr in frames:
                _guard_slab_frame(fr, 'Charge z restriction')
        return None

    fe_types = _type_ids(fe_type, 'fe_type')
    time, avg, mx, n_ox, n_fe = [], [], [], [], []
    for fr in frames:
        if z_range is not None:
            _guard_slab_frame(fr, 'Charge z restriction')
        atoms = fr['atoms']
        fe_mask = np.isin(atoms[:, ti], list(fe_types))
        if z_range is not None and zi is not None:
            z = atoms[:, zi]
            _require_finite_z(z[fe_mask], fr, 'Charge evolution')
            fe_mask &= (z >= z_range[0]) & (z <= z_range[1])
        qs = atoms[fe_mask, qi]
        _require_finite_charges(qs, fr, 'Charge evolution')
        n_fe_total = len(qs)
        time.append(fr['timestep'] * dt_fs / 1000)
        n_fe.append(n_fe_total)
        if n_fe_total > 0:
            avg.append(np.mean(qs))
            mx.append(np.max(qs))
            n_ox.append(int(np.sum(qs > q_thr)))
        else:
            avg.append(0)
            mx.append(0)
            n_ox.append(0)

    n_ox = np.array(n_ox)
    n_fe = np.array(n_fe)
    frac_ox = np.divide(
        n_ox, n_fe, where=n_fe > 0, out=np.zeros(len(n_ox), dtype=float)
    )

    return {
        'time': np.array(time),
        'avg': np.array(avg),
        'max': np.array(mx),
        'n_oxidized': n_ox,
        'n_total_fe': n_fe,
        'frac_oxidized': frac_ox,
        'q_thr': float(q_thr),
        'empty': n_fe == 0,
    }


def analyze_charge_z(frame, col_idx, z_bins=50, fe_type=1, o_type=2):
    z_bins = _count_param(z_bins, 'z_bins', 'Charge z profile')
    zi = col_idx.get('z')
    qi = col_idx.get('q')
    ti = col_idx['type']
    _guard_slab_frame(frame, 'Charge z profile')
    if qi is None or zi is None:
        return None

    fe_types = _type_ids(fe_type, 'fe_type')
    o_types = _type_ids(o_type, 'o_type')
    atoms = frame['atoms']
    if 'box' in frame:
        zlo, zhi = frame['box'][2]
    elif 'cell' in frame:
        zlo, zhi = frame['cell'].bounds[2]
    else:
        raise ValueError(
            f"Charge z profile timestep {frame['timestep']}: frame has no z bounds; "
            "expected a 'box' or 'cell' entry"
        )
    bins = np.linspace(zlo, zhi, z_bins + 1)
    ctr = (bins[:-1] + bins[1:]) / 2

    fe_q_sum = np.zeros(z_bins)
    fe_n = np.zeros(z_bins)
    o_n = np.zeros(z_bins)

    z_all = atoms[:, zi]
    types = atoms[:, ti].astype(int)
    charges = atoms[:, qi]
    _require_finite_z(
        z_all[np.isin(types, list(fe_types) + list(o_types))], frame, 'Charge z profile'
    )
    bin_idx = np.digitize(z_all, bins) - 1
    valid = (bin_idx >= 0) & (bin_idx < z_bins)
    n_outside = int(
        np.count_nonzero(~valid & np.isin(types, list(fe_types) + list(o_types)))
    )
    if n_outside:
        warnings.warn(
            f"Charge z profile timestep {frame['timestep']}: {n_outside} selected "
            f'atom(s) lie outside z bounds [{zlo:g}, {zhi:g}) and are not counted',
            RuntimeWarning,
            stacklevel=2,
        )
    _require_finite_charges(
        charges[valid & np.isin(types, list(fe_types))], frame, 'Charge z profile'
    )

    for i in np.where(valid)[0]:
        bi = bin_idx[i]
        if types[i] in fe_types:
            fe_q_sum[bi] += charges[i]
            fe_n[bi] += 1
        elif types[i] in o_types:
            o_n[bi] += 1

    fe_q_avg = np.divide(fe_q_sum, fe_n, where=fe_n > 0, out=np.zeros(z_bins))

    return {'z': ctr, 'fe_charge': fe_q_avg, 'fe_count': fe_n, 'o_count': o_n}


def compute_or(
    frames, col_idx, dt_fs=0.25, q_thr=Q_OXIDIZED_E, z_range=None, fe_type=1
):
    z_range = _range_param(z_range, 'z_range', 'Oxidation rate')
    q_thr = _finite_param(q_thr, 'q_thr', 'Oxidation rate')
    dt_fs = _dt_param(dt_fs, 'Oxidation rate')
    zi = col_idx.get('z')
    if z_range is not None and zi is None:
        raise ValueError("Oxidation rate region z_range requires a 'z' column")
    ti = col_idx['type']
    qi = col_idx.get('q')
    if qi is None:
        if z_range is not None:
            for fr in frames:
                _guard_slab_frame(fr, 'Oxidation rate z restriction')
        return None

    fe_types = _type_ids(fe_type, 'fe_type')
    time, vals, empty = [], [], []
    for fr in frames:
        if z_range is not None:
            _guard_slab_frame(fr, 'Oxidation rate z restriction')
        atoms = fr['atoms']
        fe_mask = np.isin(atoms[:, ti], list(fe_types))
        if z_range is not None and zi is not None:
            z = atoms[:, zi]
            _require_finite_z(z[fe_mask], fr, 'Oxidation rate')
            fe_mask &= (z >= z_range[0]) & (z <= z_range[1])
        qs = atoms[fe_mask, qi]
        _require_finite_charges(qs, fr, 'Oxidation rate')
        time.append(fr['timestep'] * dt_fs / 1000)
        vals.append(np.sum(qs > q_thr) / len(qs) if len(qs) > 0 else 0)
        empty.append(len(qs) == 0)

    return {
        'time': np.array(time),
        'or': np.array(vals),
        'q_thr': float(q_thr),
        'empty': np.array(empty, dtype=bool),
    }
