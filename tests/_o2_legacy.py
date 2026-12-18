import numpy as np
from lammpkeeper.analysis import rdf as _rdf

from lammpkeeper.analysis.validation import (
    _cell_periodic,
    _typed_cell,
    _dt_param,
    _orthogonal_box,
)
from lammpkeeper.domains.fe_oxidation.constants import (
    O2_BOND_CUTOFF_A,
)


def legacy_detect_o2_dissociation(
    frames,
    col_idx,
    bond_cutoff=O2_BOND_CUTOFF_A,
    dt_fs=1.0,
    o_type=2,
    pbc=(True, True, False),
):
    dt_fs = _dt_param(dt_fs, 'O2 detection')
    try:
        pbc = tuple(pbc)
    except TypeError:
        raise ValueError(
            'Pair detection pbc must contain exactly three booleans'
        ) from None
    if len(pbc) != 3 or not all(isinstance(v, (bool, np.bool_)) for v in pbc):
        raise ValueError('Pair detection pbc must contain exactly three booleans')
    try:
        if isinstance(bond_cutoff, (bool, np.bool_)):
            raise ValueError
        bond_cutoff = float(bond_cutoff)
    except (TypeError, ValueError):
        raise ValueError('Bond cutoff must be finite and positive') from None
    if not np.isfinite(bond_cutoff) or bond_cutoff <= 0:
        raise ValueError('Bond cutoff must be finite and positive')
    if isinstance(o_type, (int, np.integer)):
        selected_types = [o_type]
    else:
        try:
            selected_types = list(o_type)
        except TypeError:
            raise ValueError(
                'o_type must be an integer or iterable of type IDs'
            ) from None
    if not selected_types or any(
        isinstance(t, (bool, np.bool_))
        or not isinstance(t, (int, np.integer))
        or t <= 0
        for t in selected_types
    ):
        raise ValueError('o_type must contain positive integer type IDs')

    ti = col_idx['type']
    xi, yi, zi_col = col_idx['x'], col_idx['y'], col_idx['z']
    id_col = col_idx.get('id')
    periodic_dims = [dim for dim, periodic in enumerate(pbc) if periodic]
    time, n_o2_list, n_diss_list, n_total_list = [], [], [], []

    for fr in frames:
        atoms = fr['atoms']
        box, L = _orthogonal_box(fr, 'Pair detection')
        _cell_periodic(_typed_cell(fr, 'Pair detection'), pbc, pbc, 'Pair detection')
        step = fr['timestep']
        o_mask = np.isin(atoms[:, ti], selected_types)
        selected = atoms[o_mask]
        o_pos = selected[:, [xi, yi, zi_col]].astype(float, copy=True)
        n_o = len(o_pos)
        if not np.all(np.isfinite(o_pos)):
            raise ValueError(f'Timestep {step}: selected positions must be finite')
        if id_col is not None:
            ids = selected[:, id_col]
            if (
                not np.all(np.isfinite(ids))
                or np.any(ids <= 0)
                or np.any(ids != np.floor(ids))
                or len(np.unique(ids)) != n_o
            ):
                raise ValueError(
                    f'Timestep {step}: selected atom IDs must be unique positive integers'
                )
            order = np.argsort(ids)
        else:
            canonical_pos = o_pos.copy()
            for dim in periodic_dims:
                canonical_pos[:, dim] = (canonical_pos[:, dim] - box[dim, 0]) % L[dim]
            order = np.lexsort(
                (canonical_pos[:, 2], canonical_pos[:, 1], canonical_pos[:, 0])
            )
        o_pos = o_pos[order]

        if n_o < 2:
            time.append(step * dt_fs / 1000)
            n_o2_list.append(0)
            n_diss_list.append(n_o)
            n_total_list.append(n_o)
            continue

        bonded = np.zeros(n_o, dtype=bool)
        n_o2 = 0

        candidates = (
            _rdf._rdf_candidate_pairs(
                o_pos, o_pos, box, bond_cutoff, z_pbc=pbc[2], same_species=True, pbc=pbc
            )
            if n_o > 20
            else None
        )
        if candidates is not None:
            ia, ib, _weight = candidates
        else:
            left, right = [], []
            radius = bond_cutoff * (1 + 1e-6) + 1e-6
            for i in range(n_o - 1):
                dr = o_pos[i + 1 :] - o_pos[i]
                for dim in periodic_dims:
                    dr[:, dim] -= L[dim] * np.round(dr[:, dim] / L[dim])
                near = np.flatnonzero(np.linalg.norm(dr, axis=1) <= radius)
                if len(near):
                    left.append(np.full(len(near), i, dtype=np.intp))
                    right.append(near + i + 1)
            ia = np.concatenate(left) if left else np.empty(0, dtype=np.intp)
            ib = np.concatenate(right) if right else np.empty(0, dtype=np.intp)

        dr = o_pos[ib] - o_pos[ia]
        for dim in periodic_dims:
            dr[:, dim] -= L[dim] * np.round(dr[:, dim] / L[dim])
        dists = np.linalg.norm(dr, axis=1)
        valid = dists < bond_cutoff
        ia, ib, dists = ia[valid], ib[valid], dists[valid]
        order = np.lexsort((ib, ia, dists))
        for idx in order:
            i, j = ia[idx], ib[idx]
            if not bonded[i] and not bonded[j]:
                bonded[i] = True
                bonded[j] = True
                n_o2 += 1

        time.append(fr['timestep'] * dt_fs / 1000)
        n_o2_list.append(n_o2)
        n_diss_list.append(int(np.sum(~bonded)))
        n_total_list.append(n_o)

    n_o2_arr = np.array(n_o2_list)
    n_diss_arr = np.array(n_diss_list)
    n_total_arr = np.array(n_total_list)
    frac_o2 = np.divide(
        2 * n_o2_arr,
        n_total_arr,
        where=n_total_arr > 0,
        out=np.zeros(len(n_o2_arr), dtype=float),
    )
    frac_diss = np.divide(
        n_diss_arr,
        n_total_arr,
        where=n_total_arr > 0,
        out=np.zeros(len(n_diss_arr), dtype=float),
    )

    return {
        'time': np.array(time),
        'n_o2': n_o2_arr,
        'n_dissociated': n_diss_arr,
        'n_total_o': n_total_arr,
        'frac_in_o2': frac_o2,
        'frac_dissociated': frac_diss,
    }
