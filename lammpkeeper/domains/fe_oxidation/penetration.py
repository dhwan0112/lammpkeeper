import warnings

import numpy as np

from lammpkeeper.analysis.validation import (
    _count_param,
    _dt_param,
    _finite_param,
    _guard_slab_frame,
    _orthogonal_box,
    _require_finite_z,
    _type_ids,
)
from lammpkeeper.domains.fe_oxidation.constants import (
    NEAR_SURFACE_A,
)


def compute_oar(frames, col_idx, z_surf, dt_fs=0.25, o_type=2):
    z_surf = _finite_param(z_surf, 'z_surf', 'OAR')
    dt_fs = _dt_param(dt_fs, 'OAR')
    ti = col_idx['type']
    zi = col_idx['z']

    o_types = _type_ids(o_type, 'o_type')
    time, oar, n_abs, n_total = [], [], [], []
    for fr in frames:
        _guard_slab_frame(fr, 'OAR')
        atoms = fr['atoms']
        types = atoms[:, ti].astype(int)
        o_mask = np.isin(types, list(o_types))
        o_z = atoms[o_mask, zi]
        _require_finite_z(o_z, fr, 'OAR')
        n_o = len(o_z)
        n_below = int(np.sum(o_z < z_surf))

        time.append(fr['timestep'] * dt_fs / 1000)
        n_abs.append(n_below)
        n_total.append(n_o)
        oar.append(n_below / n_o if n_o > 0 else 0)

    return {
        'time': np.array(time),
        'oar': np.array(oar),
        'n_absorbed': np.array(n_abs),
        'n_total': np.array(n_total),
        'empty': np.array(n_total, dtype=int) == 0,
    }


def analyze_penetration(frames, col_idx, surface_z, dt_fs=1.0, o_type=2):
    surface_z = _finite_param(surface_z, 'surface_z', 'Penetration')
    dt_fs = _dt_param(dt_fs, 'Penetration')
    ti = col_idx['type']
    zi = col_idx['z']

    o_types = _type_ids(o_type, 'o_type')
    time, o_min_z, n_ads, n_near, n_total = [], [], [], [], []
    for fr in frames:
        _guard_slab_frame(fr, 'Penetration')
        atoms = fr['atoms']
        o_mask = np.isin(atoms[:, ti], list(o_types))
        o_z = atoms[o_mask, zi]
        _require_finite_z(o_z, fr, 'Penetration')

        if len(o_z) == 0:
            time.append(fr['timestep'] * dt_fs / 1000)
            o_min_z.append(np.nan)
            n_ads.append(0)
            n_near.append(0)
            n_total.append(0)
            continue

        time.append(fr['timestep'] * dt_fs / 1000)
        o_min_z.append(np.min(o_z))
        n_ads.append(int(np.sum(o_z < (surface_z - NEAR_SURFACE_A))))
        n_near.append(
            int(
                np.sum(
                    (o_z >= (surface_z - NEAR_SURFACE_A))
                    & (o_z < (surface_z + NEAR_SURFACE_A))
                )
            )
        )
        n_total.append(len(o_z))

    n_ads = np.array(n_ads)
    n_near = np.array(n_near)
    n_total = np.array(n_total)
    frac_ads = np.divide(
        n_ads, n_total, where=n_total > 0, out=np.zeros(len(n_ads), dtype=float)
    )
    frac_near = np.divide(
        n_near, n_total, where=n_total > 0, out=np.zeros(len(n_near), dtype=float)
    )

    return {
        'time': np.array(time),
        'o_min_z': np.array(o_min_z),
        'n_adsorbed': n_ads,
        'n_near_surface': n_near,
        'n_total_o': n_total,
        'frac_adsorbed': frac_ads,
        'frac_near_surface': frac_near,
        'surface_z': surface_z,
        'empty': n_total == 0,
    }


def analyze_penetration_trend(
    frames, col_idx, surface_z, dt_fs=1.0, o_type=2, window=None
):
    surface_z = _finite_param(surface_z, 'surface_z', 'Penetration trend')
    dt_fs = _dt_param(dt_fs, 'Penetration trend')
    if window is not None:
        window = _count_param(window, 'window', 'Penetration trend')
    ti = col_idx['type']
    zi = col_idx['z']

    o_types = _type_ids(o_type, 'o_type')
    time_arr, ads_ratio, mean_z, std_z, max_depth = [], [], [], [], []

    for fr in frames:
        _guard_slab_frame(fr, 'Penetration trend')
        atoms = fr['atoms']
        o_mask = np.isin(atoms[:, ti], list(o_types))
        o_z = atoms[o_mask, zi]
        _require_finite_z(o_z, fr, 'Penetration trend')
        time_arr.append(fr['timestep'] * dt_fs / 1000)
        if len(o_z) == 0:
            ads_ratio.append(np.nan)
            mean_z.append(np.nan)
            std_z.append(np.nan)
            max_depth.append(np.nan)
            continue
        ads_ratio.append(np.mean(o_z < surface_z))
        mean_z.append(np.mean(o_z))
        std_z.append(np.std(o_z))
        max_depth.append(max(0.0, surface_z - np.min(o_z)))

    if not time_arr or np.all(np.isnan(mean_z)):
        return None

    time_arr = np.array(time_arr)
    ads_ratio = np.array(ads_ratio)
    mean_z_arr = np.array(mean_z)
    std_z_arr = np.array(std_z)
    max_depth_arr = np.array(max_depth)

    n = len(time_arr)
    if window is None:
        window = max(5, n // 40)
    window = min(window, n)

    def _smooth(arr, w):
        if len(arr) <= w:
            return arr.copy()
        kernel = np.ones(w) / w
        padded = np.concatenate(
            [np.full(w // 2, arr[0]), arr, np.full(w - w // 2 - 1, arr[-1])]
        )
        return np.convolve(padded, kernel, mode='valid')[: len(arr)]

    return {
        'time': time_arr,
        'adsorption_ratio': _smooth(ads_ratio, window),
        'adsorption_ratio_raw': ads_ratio,
        'mean_o_z': _smooth(mean_z_arr, window),
        'mean_o_z_raw': mean_z_arr,
        'std_o_z': _smooth(std_z_arr, window),
        'std_o_z_raw': std_z_arr,
        'max_depth': _smooth(max_depth_arr, window),
        'max_depth_raw': max_depth_arr,
        'surface_z': surface_z,
        'window': window,
    }


def analyze_penetration_profile(
    frames, col_idx, dt_fs=1.0, o_type=2, surface_percentile=95, fe_type=None
):
    dt_fs = _dt_param(dt_fs, 'Penetration profile')
    ti = col_idx['type']
    zi = col_idx['z']
    idi = col_idx.get('id')
    if idi is None:
        raise ValueError('Penetration profile requires an explicit atom ID (id) column')
    o_types = _type_ids(o_type, 'o_type')
    fe_types = None if fe_type is None else _type_ids(fe_type, 'fe_type')
    if fe_types is not None and o_types & fe_types:
        raise ValueError(
            'Penetration profile fe_type and o_type selections must not overlap'
        )
    try:
        surface_percentile = float(surface_percentile)
    except (TypeError, ValueError):
        raise ValueError(
            'surface_percentile must be finite and between 0 and 100'
        ) from None
    if not np.isfinite(surface_percentile) or not 0 <= surface_percentile <= 100:
        raise ValueError('surface_percentile must be finite and between 0 and 100')

    if len(frames) < 2:
        for fr in frames:
            _guard_slab_frame(fr, 'Penetration profile')
        return None

    t0 = frames[0]['timestep']

    time_arr, samples, surface_arr = [], [], []
    selected_ids = set()

    for fr in frames:
        _orthogonal_box(fr, 'Penetration profile')
        atoms = fr['atoms']
        ids = atoms[:, idi]
        if (
            not np.all(np.isfinite(ids))
            or np.any(ids <= 0)
            or np.any(ids != np.floor(ids))
            or len(np.unique(ids)) != len(ids)
        ):
            raise ValueError(
                f"Penetration profile timestep {fr['timestep']}: "
                'atom IDs must be unique finite positive integers'
            )
        types = atoms[:, ti].astype(int)
        o_mask = np.isin(types, list(o_types))
        fe_mask = ~o_mask if fe_types is None else np.isin(types, list(fe_types))
        o_ids_frame = ids[o_mask].astype(np.int64)
        o_z = atoms[o_mask, zi]
        fe_z = atoms[fe_mask, zi]
        if not np.all(np.isfinite(o_z)) or not np.all(np.isfinite(fe_z)):
            raise ValueError(
                f"Penetration profile timestep {fr['timestep']}: "
                'selected z coordinates must be finite'
            )
        if len(fe_z):
            surface = float(np.percentile(fe_z, surface_percentile))
        else:
            warnings.warn(
                f"Penetration profile timestep {fr['timestep']}: no surface species; "
                'surface is NaN',
                RuntimeWarning,
                stacklevel=2,
            )
            surface = np.nan
        time_arr.append((fr['timestep'] - t0) * dt_fs / 1000.0)
        samples.append((o_ids_frame, o_z))
        selected_ids.update(o_ids_frame)
        surface_arr.append(surface)

    if not selected_ids:
        return None

    o_ids = np.asarray(sorted(selected_ids), dtype=np.int64)
    n_o = len(o_ids)
    o_z_traj = np.full((len(samples), n_o), np.nan)
    min_o_z = np.full(len(samples), np.nan)
    n_present_o = np.asarray([len(ids) for ids, _z in samples], dtype=int)
    for i, (ids, z) in enumerate(samples):
        o_z_traj[i, np.searchsorted(o_ids, ids)] = z
        if len(z):
            min_o_z[i] = np.min(z)
    time_arr = np.array(time_arr)
    surface_arr = np.array(surface_arr)

    cross_times, initial_cross_times = [], []
    initial_ids = set(samples[0][0])
    for j in range(n_o):
        below = o_z_traj[:, j] < surface_arr
        if np.any(below):
            first_below = time_arr[np.argmax(below)]
            cross_times.append(first_below)
            if o_ids[j] in initial_ids:
                initial_cross_times.append(first_below)
    cross_times = np.sort(cross_times) if cross_times else np.array([])

    return {
        'time': time_arr,
        'o_z_traj': o_z_traj,
        'o_ids': o_ids,
        'surface_z': surface_arr,
        'min_o_z': min_o_z,
        'n_o': n_o,
        'n_initial_o': int(n_present_o[0]),
        'n_present_o': n_present_o,
        'cross_times': cross_times,
        'initial_cross_times': np.sort(initial_cross_times),
    }
