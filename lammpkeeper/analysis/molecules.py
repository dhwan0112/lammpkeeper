from collections.abc import Mapping

import numpy as np

from lammpkeeper.analysis import rdf as _rdf
from lammpkeeper.analysis.validation import (
    _cell_periodic,
    _dt_param,
    _orthogonal_box,
    _type_ids,
    _typed_cell,
)


_TREE_MIN_ATOMS = 20
PAIR_CONTEXT = 'Pair detection'
MOLECULE_CONTEXT = 'Molecule detection'


def _pbc_param(pbc, context):
    try:
        pbc = tuple(pbc)
    except TypeError:
        raise ValueError(f'{context} pbc must contain exactly three booleans') from None
    if len(pbc) != 3 or not all(isinstance(v, (bool, np.bool_)) for v in pbc):
        raise ValueError(f'{context} pbc must contain exactly three booleans')
    return tuple(bool(v) for v in pbc)


def _cutoff_param(value, name, context):
    try:
        if isinstance(value, (bool, np.bool_)):
            raise ValueError
        value = float(value)
    except (TypeError, ValueError):
        raise ValueError(f'{context}: {name} must be finite and positive') from None
    if not np.isfinite(value) or value <= 0:
        raise ValueError(f'{context}: {name} must be finite and positive')
    return value


def _select(atoms, col_idx, mask, box, L, pbc, step):
    ti = col_idx['type']
    xyz = [col_idx['x'], col_idx['y'], col_idx['z']]
    id_col = col_idx.get('id')
    rows = np.flatnonzero(mask)
    pos = atoms[rows][:, xyz].astype(float, copy=True)
    if not np.all(np.isfinite(pos)):
        raise ValueError(f'Timestep {step}: selected positions must be finite')
    if id_col is not None:
        ids = atoms[rows, id_col]
        if (
            not np.all(np.isfinite(ids))
            or np.any(ids <= 0)
            or np.any(ids != np.floor(ids))
            or len(np.unique(ids)) != len(rows)
        ):
            raise ValueError(
                f'Timestep {step}: selected atom IDs must be unique positive integers'
            )
        order = np.argsort(ids)
        ids = ids[order].astype(np.int64)
    else:
        canonical = pos.copy()
        for dim, periodic in enumerate(pbc):
            if periodic:
                canonical[:, dim] = (canonical[:, dim] - box[dim, 0]) % L[dim]
        order = np.lexsort((canonical[:, 2], canonical[:, 1], canonical[:, 0]))
        ids = None
    return rows[order], pos[order], ids, atoms[rows[order], ti].astype(np.int64)


def _frame_geometry(fr, pbc, context):
    box, L = _orthogonal_box(fr, context)
    _cell_periodic(_typed_cell(fr, context), pbc, pbc, context)
    return box, L


def _edges(pos, box, L, pbc, radius):
    n = len(pos)
    periodic_dims = [dim for dim, periodic in enumerate(pbc) if periodic]
    candidates = (
        _rdf._rdf_candidate_pairs(
            pos, pos, box, radius, z_pbc=pbc[2], same_species=True, pbc=pbc
        )
        if n > _TREE_MIN_ATOMS
        else None
    )
    if candidates is not None:
        ia, ib, _weight = candidates
    else:
        left, right = [], []
        slack = radius * (1 + 1e-6) + 1e-6
        for i in range(n - 1):
            dr = pos[i + 1 :] - pos[i]
            for dim in periodic_dims:
                dr[:, dim] -= L[dim] * np.round(dr[:, dim] / L[dim])
            near = np.flatnonzero(np.linalg.norm(dr, axis=1) <= slack)
            if len(near):
                left.append(np.full(len(near), i, dtype=np.intp))
                right.append(near + i + 1)
        ia = np.concatenate(left) if left else np.empty(0, dtype=np.intp)
        ib = np.concatenate(right) if right else np.empty(0, dtype=np.intp)
    dr = pos[ib] - pos[ia]
    for dim in periodic_dims:
        dr[:, dim] -= L[dim] * np.round(dr[:, dim] / L[dim])
    dists = np.linalg.norm(dr, axis=1)
    valid = dists < radius
    return ia[valid], ib[valid], dists[valid]


def _pair_frame(fr, col_idx, types_a, types_b, cutoff_A, pbc, context=PAIR_CONTEXT):
    box, L = _frame_geometry(fr, pbc, context)
    atoms = fr['atoms']
    types = atoms[:, col_idx['type']]
    in_a_all = np.isin(types, list(types_a))
    in_b_all = np.isin(types, list(types_b))
    rows, pos, ids, sel_types = _select(
        atoms, col_idx, in_a_all | in_b_all, box, L, pbc, fr['timestep']
    )
    n = len(rows)
    in_a = np.isin(sel_types, list(types_a))
    in_b = np.isin(sel_types, list(types_b))
    paired = np.zeros(n, dtype=bool)
    accepted = []
    if n >= 2:
        ia, ib, dists = _edges(pos, box, L, pbc, cutoff_A)
        role = (in_a[ia] & in_b[ib]) | (in_b[ia] & in_a[ib])
        ia, ib, dists = ia[role], ib[role], dists[role]
        for idx in np.lexsort((ib, ia, dists)):
            i, j = int(ia[idx]), int(ib[idx])
            if not paired[i] and not paired[j]:
                paired[i] = True
                paired[j] = True
                accepted.append((i, j, float(dists[idx])))
    pair_index = np.array([(i, j) for i, j, _ in accepted], dtype=np.intp).reshape(
        -1, 2
    )
    return {
        'rows': rows,
        'ids': ids,
        'pair_index': pair_index,
        'distance_A': np.array([d for _, _, d in accepted], dtype=float),
        'n_a': int(np.count_nonzero(in_a)),
        'n_b': int(np.count_nonzero(in_b)),
        'n_selected': n,
    }


def find_pairs(frame, col_idx, species_a, species_b, cutoff_A, pbc=(True, True, False)):
    pbc = _pbc_param(pbc, PAIR_CONTEXT)
    cutoff_A = _cutoff_param(cutoff_A, 'cutoff_A', PAIR_CONTEXT)
    types_a = _type_ids(species_a, 'species_a')
    types_b = _type_ids(species_b, 'species_b')
    found = _pair_frame(frame, col_idx, types_a, types_b, cutoff_A, pbc)
    pair_rows = found['rows'][found['pair_index']]
    pair_ids = None if found['ids'] is None else found['ids'][found['pair_index']]
    return {
        'pair_rows': pair_rows,
        'pair_ids': pair_ids,
        'distance_A': found['distance_A'],
        'n_pairs': len(pair_rows),
        'n_selected': found['n_selected'],
        'n_unpaired': found['n_selected'] - 2 * len(pair_rows),
    }


def analyze_pairs(
    frames,
    col_idx,
    species_a,
    species_b,
    cutoff_A,
    dt_fs=1.0,
    pbc=(True, True, False),
):
    dt_fs = _dt_param(dt_fs, PAIR_CONTEXT)
    pbc = _pbc_param(pbc, PAIR_CONTEXT)
    cutoff_A = _cutoff_param(cutoff_A, 'cutoff_A', PAIR_CONTEXT)
    types_a = _type_ids(species_a, 'species_a')
    types_b = _type_ids(species_b, 'species_b')
    time, n_pairs, n_unpaired, n_selected, n_a, n_b = [], [], [], [], [], []
    pair_rows, pair_ids = [], []
    for fr in frames:
        found = _pair_frame(fr, col_idx, types_a, types_b, cutoff_A, pbc)
        count = len(found['pair_index'])
        time.append(fr['timestep'] * dt_fs / 1000)
        n_pairs.append(count)
        n_unpaired.append(found['n_selected'] - 2 * count)
        n_selected.append(found['n_selected'])
        n_a.append(found['n_a'])
        n_b.append(found['n_b'])
        pair_rows.append(found['rows'][found['pair_index']])
        pair_ids.append(
            None if found['ids'] is None else found['ids'][found['pair_index']]
        )
    n_pairs_arr = np.array(n_pairs)
    n_unpaired_arr = np.array(n_unpaired)
    n_selected_arr = np.array(n_selected)
    frac_paired = np.divide(
        2 * n_pairs_arr,
        n_selected_arr,
        where=n_selected_arr > 0,
        out=np.zeros(len(n_pairs_arr), dtype=float),
    )
    frac_unpaired = np.divide(
        n_unpaired_arr,
        n_selected_arr,
        where=n_selected_arr > 0,
        out=np.zeros(len(n_unpaired_arr), dtype=float),
    )
    return {
        'time': np.array(time),
        'n_pairs': n_pairs_arr,
        'n_unpaired': n_unpaired_arr,
        'n_selected': n_selected_arr,
        'n_a': np.array(n_a),
        'n_b': np.array(n_b),
        'frac_paired': frac_paired,
        'frac_unpaired': frac_unpaired,
        'pair_rows': pair_rows,
        'pair_ids': pair_ids,
    }


def _species_param(species, context):
    if hasattr(species, 'type_sets') and not isinstance(species, Mapping):
        species = species.type_sets()
    if not isinstance(species, Mapping) or not species:
        raise ValueError(
            f'{context}: species must be a nonempty label-to-types mapping'
        )
    resolved, owner = {}, {}
    for label, members in species.items():
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f'{context}: species labels must be nonblank strings')
        ids = _type_ids(members, f'species {label!r}')
        for type_id in ids:
            if type_id in owner:
                raise ValueError(
                    f'{context}: type {type_id} belongs to both '
                    f'{owner[type_id]!r} and {label!r}; labels must not overlap'
                )
            owner[type_id] = label
        resolved[label] = ids
    return resolved


def _bonds_param(bonds_A, labels, context):
    if not isinstance(bonds_A, Mapping) or not bonds_A:
        raise ValueError(f'{context}: bonds_A must be a nonempty mapping')
    index = {label: k for k, label in enumerate(labels)}
    cutoff = np.zeros((len(labels), len(labels)))
    for key, value in bonds_A.items():
        if not isinstance(key, tuple) or len(key) != 2:
            raise ValueError(f'{context}: bond keys must be (label, label) tuples')
        for label in key:
            if label not in index:
                raise ValueError(f'{context}: bond label {label!r} is not in species')
        a, b = index[key[0]], index[key[1]]
        if cutoff[a, b] != 0:
            raise ValueError(f'{context}: bond {key!r} is given more than once')
        value = _cutoff_param(value, f'cutoff for {key!r}', context)
        cutoff[a, b] = cutoff[b, a] = value
    return cutoff


def _components(n, ia, ib):
    parent = np.arange(n)

    def find(x):
        root = x
        while parent[root] != root:
            root = parent[root]
        while parent[x] != root:
            parent[x], x = root, parent[x]
        return root

    for i, j in zip(ia.tolist(), ib.tolist()):
        ri, rj = find(i), find(j)
        if ri != rj:
            if ri < rj:
                parent[rj] = ri
            else:
                parent[ri] = rj
    roots = np.array([find(i) for i in range(n)], dtype=np.intp)
    return np.unique(roots, return_inverse=True)[1].astype(np.intp)


def _molecule_frame(fr, col_idx, labels, type_sets, cutoff, pbc, context):
    box, L = _frame_geometry(fr, pbc, context)
    atoms = fr['atoms']
    types = atoms[:, col_idx['type']]
    labelled = np.zeros(len(atoms), dtype=bool)
    for members in type_sets:
        labelled |= np.isin(types, list(members))
    rows, pos, ids, sel_types = _select(
        atoms, col_idx, labelled, box, L, pbc, fr['timestep']
    )
    n = len(rows)
    label_of = np.zeros(n, dtype=np.intp)
    for k, members in enumerate(type_sets):
        label_of[np.isin(sel_types, list(members))] = k
    if n >= 2:
        ia, ib, dists = _edges(pos, box, L, pbc, float(cutoff.max()))
        keep = dists < cutoff[label_of[ia], label_of[ib]]
        ia, ib = ia[keep], ib[keep]
    else:
        ia = ib = np.empty(0, dtype=np.intp)
    molecule = _components(n, ia, ib)
    n_mol = int(molecule.max()) + 1 if n else 0
    sizes = np.bincount(molecule, minlength=n_mol)
    counts = np.bincount(
        molecule * len(labels) + label_of, minlength=n_mol * len(labels)
    ).reshape(n_mol, len(labels))
    order = sorted(range(len(labels)), key=lambda k: labels[k])
    compositions = [
        tuple((labels[k], int(counts[m, k])) for k in order if counts[m, k])
        for m in range(n_mol)
    ]
    size_hist = {int(s): int(c) for s, c in zip(*np.unique(sizes, return_counts=True))}
    comp_hist = {}
    for key in sorted(set(compositions)):
        comp_hist[key] = compositions.count(key)
    return {
        'atom_rows': rows,
        'atom_ids': ids,
        'molecule': molecule,
        'n_molecules': n_mol,
        'sizes': sizes,
        'compositions': compositions,
        'size_histogram': size_hist,
        'composition_histogram': comp_hist,
        'molecule_by_id': (
            None
            if ids is None
            else {int(i): int(m) for i, m in zip(ids.tolist(), molecule.tolist())}
        ),
    }


def _molecule_setup(species, bonds_A, pbc):
    pbc = _pbc_param(pbc, MOLECULE_CONTEXT)
    resolved = _species_param(species, MOLECULE_CONTEXT)
    labels = list(resolved)
    cutoff = _bonds_param(bonds_A, labels, MOLECULE_CONTEXT)
    return pbc, labels, [resolved[label] for label in labels], cutoff


def find_molecules(frame, col_idx, species, bonds_A, pbc=(True, True, False)):
    pbc, labels, type_sets, cutoff = _molecule_setup(species, bonds_A, pbc)
    return _molecule_frame(
        frame, col_idx, labels, type_sets, cutoff, pbc, MOLECULE_CONTEXT
    )


def analyze_molecules(
    frames, col_idx, species, bonds_A, dt_fs=1.0, pbc=(True, True, False)
):
    dt_fs = _dt_param(dt_fs, MOLECULE_CONTEXT)
    pbc, labels, type_sets, cutoff = _molecule_setup(species, bonds_A, pbc)
    time, n_mol, n_atoms = [], [], []
    size_hist, comp_hist, assignment = [], [], []
    for fr in frames:
        found = _molecule_frame(
            fr, col_idx, labels, type_sets, cutoff, pbc, MOLECULE_CONTEXT
        )
        time.append(fr['timestep'] * dt_fs / 1000)
        n_mol.append(found['n_molecules'])
        n_atoms.append(len(found['atom_rows']))
        size_hist.append(found['size_histogram'])
        comp_hist.append(found['composition_histogram'])
        assignment.append(found['molecule_by_id'])
    keys = sorted({key for hist in comp_hist for key in hist})
    counts = {
        key: np.array([hist.get(key, 0) for hist in comp_hist], dtype=np.int64)
        for key in keys
    }
    return {
        'time': np.array(time),
        'n_molecules': np.array(n_mol),
        'n_atoms': np.array(n_atoms),
        'size_histogram': size_hist,
        'composition_histogram': comp_hist,
        'composition_counts': counts,
        'molecule_by_id': assignment,
    }
