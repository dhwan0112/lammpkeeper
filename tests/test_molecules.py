import itertools
from contextlib import nullcontext
from unittest.mock import patch

import _util


COL = dict(id=0, type=1, x=2, y=3, z=4)
ALL = (True, True, True)


def _frame(rows, box=((0, 10),) * 3, step=0):
    import numpy as np

    return dict(
        atoms=np.asarray(rows, float).reshape(-1, 5),
        box=np.asarray(box, float),
        timestep=step,
    )


def _random_frame(rng, n, box_len=(6.0, 7.0, 8.0), types=(1, 2, 3), grid=0.5):
    import numpy as np

    lengths = np.asarray(box_len, float)
    pos = rng.integers(0, np.round(lengths / grid).astype(int), size=(n, 3)) * grid
    pos = pos + rng.integers(-3, 4, size=(n, 3)) * lengths
    ids = rng.permutation(n) + 1
    kinds = rng.choice(types, size=n)
    rows = np.column_stack((ids, kinds, pos))
    return _frame(rows, box=np.column_stack((np.zeros(3), lengths)))


def _images(pbc):
    return list(itertools.product(*[(-1, 0, 1) if flag else (0,) for flag in pbc]))


def _edge_list(frame, pbc, select):
    import numpy as np

    atoms = frame['atoms']
    lo = frame['box'][:, 0]
    lengths = frame['box'][:, 1] - lo
    pos = atoms[:, 2:5].copy()
    for axis, flag in enumerate(pbc):
        if flag:
            pos[:, axis] = (pos[:, axis] - lo[axis]) % lengths[axis] + lo[axis]
    out = []
    for i, j in itertools.combinations(range(len(atoms)), 2):
        distance = min(
            float(np.linalg.norm(pos[j] + np.asarray(image) * lengths - pos[i]))
            for image in _images(pbc)
        )
        out.append((distance, i, j))
    return out


def _pair_oracle(frame, pbc, types_a, types_b, cutoff):
    atoms = frame['atoms']
    kinds = atoms[:, 1]
    edges = []
    for distance, i, j in _edge_list(frame, pbc, None):
        ok = (kinds[i] in types_a and kinds[j] in types_b) or (
            kinds[i] in types_b and kinds[j] in types_a
        )
        if ok and distance < cutoff:
            low, high = sorted((int(atoms[i, 0]), int(atoms[j, 0])))
            edges.append((distance, low, high))
    used, pairs = set(), set()
    for _, low, high in sorted(edges):
        if low not in used and high not in used:
            used.update((low, high))
            pairs.add((low, high))
    return pairs


def _molecule_oracle(frame, pbc, label_types, cutoffs):
    atoms = frame['atoms']
    label_of = {}
    for label, members in label_types.items():
        for t in members:
            label_of[t] = label
    keep = [k for k in range(len(atoms)) if int(atoms[k, 1]) in label_of]
    adjacency = {k: set() for k in keep}
    for distance, i, j in _edge_list(frame, pbc, None):
        if i in adjacency and j in adjacency:
            pair = (label_of[int(atoms[i, 1])], label_of[int(atoms[j, 1])])
            limit = cutoffs.get(pair, cutoffs.get(pair[::-1], 0.0))
            if distance < limit:
                adjacency[i].add(j)
                adjacency[j].add(i)
    seen, groups = set(), set()
    for start in keep:
        if start in seen:
            continue
        stack, comp = [start], set()
        while stack:
            k = stack.pop()
            if k in comp:
                continue
            comp.add(k)
            stack.extend(adjacency[k] - comp)
        seen |= comp
        groups.add(frozenset(int(atoms[k, 0]) for k in comp))
    return groups


def _pair_set(result):
    return {tuple(int(v) for v in row) for row in result['pair_ids']}


def test_ab_diatomic_known_answer_across_boundary():
    _util.require_numpy()
    from lammpkeeper.analysis.molecules import find_pairs

    rows = [
        [1, 1, 0.2, 5, 5],
        [2, 2, 9.8, 5, 5],
        [3, 1, 5.0, 5, 5],
        [4, 2, 5.9, 5, 5],
        [5, 2, 5.5, 5, 5],
        [6, 1, 2.0, 2, 2],
        [7, 1, 2.5, 2, 2],
    ]
    result = find_pairs(_frame(rows), COL, {1}, {2}, 1.0, pbc=ALL)
    assert _pair_set(result) == {(1, 2), (3, 5)}
    assert result['n_pairs'] == 2
    assert result['n_selected'] == 7
    assert result['n_unpaired'] == 3
    import numpy as np

    np.testing.assert_allclose(sorted(result['distance_A']), [0.4, 0.5], atol=1e-12)
    assert result['pair_ids'].tolist() == [[1, 2], [3, 5]]
    unpaired_axis = find_pairs(
        _frame(rows), COL, {1}, {2}, 1.0, pbc=(False, True, True)
    )
    assert _pair_set(unpaired_axis) == {(3, 5)}


def test_strict_cutoff_and_shortest_first_with_id_ties():
    _util.require_numpy()
    from lammpkeeper.analysis.molecules import find_pairs

    strict = find_pairs(
        _frame([[1, 1, 1, 1, 1], [2, 2, 2, 1, 1]]), COL, {1}, {2}, 1.0, pbc=ALL
    )
    assert strict['n_pairs'] == 0
    rows = [[7, 1, 5, 5, 5], [3, 2, 6, 5, 5], [5, 2, 4, 5, 5]]
    tie = find_pairs(_frame(rows), COL, {1}, {2}, 1.5, pbc=ALL)
    assert _pair_set(tie) == {(3, 7)}
    chain = [[1, 2, 5, 5, 5], [2, 2, 6.0, 5, 5], [3, 2, 6.5, 5, 5], [4, 2, 7.5, 5, 5]]
    same = find_pairs(_frame(chain), COL, {2}, {2}, 1.5, pbc=ALL)
    assert _pair_set(same) == {(2, 3)}
    assert same['n_unpaired'] == 2


def test_input_row_order_does_not_change_pairs():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.analysis.molecules import find_pairs

    rng = np.random.default_rng(5)
    for _ in range(10):
        frame = _random_frame(rng, 18)
        shuffled = dict(frame, atoms=frame['atoms'][rng.permutation(18)])
        a = find_pairs(frame, COL, {1}, {1, 2}, 1.6, pbc=ALL)
        b = find_pairs(shuffled, COL, {1}, {1, 2}, 1.6, pbc=ALL)
        assert _pair_set(a) == _pair_set(b)
        np.testing.assert_array_equal(a['distance_A'], b['distance_A'])


def test_pairs_without_ids_use_canonical_coordinates():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.analysis.molecules import find_pairs

    col = dict(type=0, x=1, y=2, z=3)
    rows = np.array([[1, 5, 5, 5], [1, 6, 5, 5], [1, 4, 5, 5], [1, 17.0, 5, 5]])
    box = np.array([[0, 10]] * 3, float)
    first = find_pairs(
        dict(atoms=rows, box=box, timestep=0), col, {1}, {1}, 1.5, pbc=ALL
    )
    order = [3, 2, 1, 0]
    second = find_pairs(
        dict(atoms=rows[order], box=box, timestep=0), col, {1}, {1}, 1.5, pbc=ALL
    )
    assert first['pair_ids'] is None
    assert first['n_pairs'] == second['n_pairs'] == 2
    got = {tuple(map(tuple, rows[p][:, 1:])) for p in first['pair_rows']}
    again = {tuple(map(tuple, rows[order][p][:, 1:])) for p in second['pair_rows']}
    assert got == again
    assert got == {
        ((4.0, 5.0, 5.0), (5.0, 5.0, 5.0)),
        ((6.0, 5.0, 5.0), (17.0, 5.0, 5.0)),
    }


def test_pairs_match_independent_image_oracle():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.analysis.molecules import find_pairs

    rng = np.random.default_rng(20261218)
    cases = [({1}, {2}), ({1, 2}, {1, 2}), ({1, 2}, {2, 3}), ({3}, {3})]
    checked = 0
    for n in (6, 12, 19, 24):
        for pbc in (
            ALL,
            (True, True, False),
            (False, False, False),
            (True, False, True),
        ):
            for types_a, types_b in cases:
                frame = _random_frame(rng, n)
                for cutoff in (1.0, 1.5, 2.5):
                    got = find_pairs(frame, COL, types_a, types_b, cutoff, pbc=pbc)
                    want = _pair_oracle(frame, pbc, types_a, types_b, cutoff)
                    assert _pair_set(got) == want, (n, pbc, types_a, types_b, cutoff)
                    checked += 1
    assert checked == 192


def test_fast_and_fallback_candidate_search_agree():
    _util.require_numpy()
    try:
        from scipy.spatial import cKDTree
    except ImportError:
        _util.skip('scipy not installed: accelerated/fallback equality')
    import numpy as np
    from lammpkeeper.analysis.molecules import (
        analyze_molecules,
        analyze_pairs,
        find_pairs,
    )

    rng = np.random.default_rng(77)
    species = {'P': {1}, 'Q': {2}, 'R': {3}}
    bonds = {('P', 'Q'): 1.4, ('Q', 'R'): 1.1, ('P', 'P'): 1.0}
    for n in (21, 40, 60):
        frames = [_random_frame(rng, n, box_len=(9.0, 9.0, 9.0)) for _ in range(3)]
        with patch('scipy.spatial.cKDTree', wraps=cKDTree) as tree:
            fast = analyze_pairs(frames, COL, {1, 2}, {2, 3}, 1.5, pbc=ALL)
            fast_mol = analyze_molecules(frames, COL, species, bonds, pbc=ALL)
        assert tree.call_count > 0
        with patch(
            'lammpkeeper.analysis.rdf._rdf_candidate_pairs', return_value=None
        ) as helper:
            slow = analyze_pairs(frames, COL, {1, 2}, {2, 3}, 1.5, pbc=ALL)
            slow_mol = analyze_molecules(frames, COL, species, bonds, pbc=ALL)
            single = find_pairs(frames[0], COL, {1, 2}, {2, 3}, 1.5, pbc=ALL)
        assert helper.call_count > 0
        for key in ('time', 'n_pairs', 'n_unpaired', 'n_selected', 'n_a', 'n_b'):
            np.testing.assert_array_equal(fast[key], slow[key])
        for a, b in zip(fast['pair_ids'], slow['pair_ids']):
            np.testing.assert_array_equal(a, b)
        np.testing.assert_array_equal(single['pair_ids'], fast['pair_ids'][0])
        np.testing.assert_array_equal(fast_mol['n_molecules'], slow_mol['n_molecules'])
        assert fast_mol['size_histogram'] == slow_mol['size_histogram']
        assert fast_mol['composition_histogram'] == slow_mol['composition_histogram']
        assert fast_mol['molecule_by_id'] == slow_mol['molecule_by_id']


def _triatomic_rows():
    return [
        [1, 1, 0.3, 5.0, 5.0],
        [2, 3, 9.6, 5.0, 5.0],
        [3, 3, 1.0, 5.0, 5.0],
        [4, 1, 2.0, 2.0, 0.2],
        [5, 3, 2.0, 2.0, 9.5],
        [6, 3, 2.0, 2.0, 0.9],
        [7, 1, 6.0, 8.0, 8.0],
        [8, 3, 6.7, 8.0, 8.0],
        [9, 2, 6.0, 8.0, 9.1],
        [10, 3, 8.0, 2.0, 2.0],
        [11, 3, 8.5, 2.0, 2.0],
        [12, 3, 4.0, 4.0, 4.0],
        [13, 4, 4.0, 4.0, 4.7],
    ]


def test_xax_triatomics_across_periodic_boundaries():
    _util.require_numpy()
    from lammpkeeper.analysis.molecules import find_molecules

    species = {'A': {1}, 'B': {2}, 'X': {3}}
    bonds = {('X', 'A'): 1.0, ('A', 'B'): 1.2}
    result = find_molecules(_frame(_triatomic_rows()), COL, species, bonds, pbc=ALL)
    mol = result['molecule_by_id']
    assert len(mol) == 12
    assert 13 not in mol
    assert mol[1] == mol[2] == mol[3]
    assert mol[4] == mol[5] == mol[6]
    assert mol[7] == mol[8] == mol[9]
    assert len({mol[1], mol[4], mol[7], mol[10], mol[11], mol[12]}) == 6
    assert result['n_molecules'] == 6
    assert result['size_histogram'] == {1: 3, 3: 3}
    assert result['composition_histogram'] == {
        (('X', 1),): 3,
        (('A', 1), ('X', 2)): 2,
        (('A', 1), ('B', 1), ('X', 1)): 1,
    }
    assert [mol[k] for k in (1, 4, 7, 10, 11, 12)] == [0, 1, 2, 3, 4, 5]
    no_wrap = find_molecules(
        _frame(_triatomic_rows()), COL, species, bonds, pbc=(False, False, False)
    )
    assert no_wrap['n_molecules'] == 8
    assert no_wrap['size_histogram'] == {1: 5, 2: 2, 3: 1}


def test_molecule_time_series_counts_and_composition_series():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.analysis.molecules import analyze_molecules

    species = {'A': {1}, 'B': {2}, 'X': {3}}
    bonds = {('X', 'A'): 1.0, ('A', 'B'): 1.2}
    second_rows = [list(r) for r in _triatomic_rows()]
    second_rows[1][2] = 8.0
    frames = [
        _frame(_triatomic_rows(), step=0),
        _frame(second_rows, step=2000),
        _frame([], step=4000),
    ]
    result = analyze_molecules(frames, COL, species, bonds, dt_fs=0.5, pbc=ALL)
    np.testing.assert_allclose(result['time'], [0.0, 1.0, 2.0])
    assert result['n_molecules'].tolist() == [6, 7, 0]
    assert result['n_atoms'].tolist() == [12, 12, 0]
    key = (('A', 1), ('X', 2))
    assert result['composition_counts'][key].tolist() == [2, 1, 0]
    assert result['composition_counts'][(('X', 1),)].tolist() == [3, 4, 0]
    assert result['molecule_by_id'][2] is not None
    assert result['molecule_by_id'][2] == {}


def test_molecules_match_independent_image_oracle():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.analysis.molecules import find_molecules

    rng = np.random.default_rng(424242)
    label_types = {'P': {1}, 'Q': {2, 4}, 'R': {3}}
    cutoffs = {('P', 'Q'): 1.6, ('Q', 'R'): 1.1, ('P', 'P'): 1.0}
    checked = 0
    for n in (8, 14, 23, 30):
        for pbc in (ALL, (True, True, False), (False, False, False)):
            for _ in range(6):
                frame = _random_frame(rng, n, types=(1, 2, 3, 4, 5))
                got = find_molecules(frame, COL, label_types, cutoffs, pbc=pbc)
                want = _molecule_oracle(frame, pbc, label_types, cutoffs)
                by_mol = {}
                for atom_id, m in got['molecule_by_id'].items():
                    by_mol.setdefault(m, set()).add(atom_id)
                assert {frozenset(v) for v in by_mol.values()} == want, (n, pbc)
                assert got['n_molecules'] == len(want)
                checked += 1
    assert checked == 72


def test_overlapping_labels_and_bad_arguments_fail_loudly():
    _util.require_numpy()
    from lammpkeeper.analysis.molecules import (
        analyze_molecules,
        analyze_pairs,
        find_molecules,
        find_pairs,
    )

    frame = _frame(_triatomic_rows())
    ok = {'A': {1}, 'X': {3}}
    bonds = {('X', 'A'): 1.0}

    def rejects(call):
        try:
            call()
        except ValueError:
            return
        raise AssertionError('expected ValueError')

    rejects(lambda: find_molecules(frame, COL, {'A': {1}, 'X': {1, 3}}, bonds))
    rejects(lambda: find_molecules(frame, COL, ok, {('X', 'Z'): 1.0}))
    rejects(lambda: find_molecules(frame, COL, ok, {('X', 'A'): 1.0, ('A', 'X'): 1.0}))
    rejects(lambda: find_molecules(frame, COL, ok, {('X', 'A'): 0.0}))
    rejects(lambda: find_molecules(frame, COL, ok, {('X', 'A'): float('nan')}))
    rejects(lambda: find_molecules(frame, COL, ok, {}))
    rejects(lambda: find_molecules(frame, COL, {}, bonds))
    rejects(lambda: find_molecules(frame, COL, ok, bonds, pbc=(True, True)))
    rejects(lambda: find_molecules(frame, COL, ok, bonds, pbc=(1, 1, 0)))
    rejects(lambda: find_pairs(frame, COL, {1}, {3}, 0.0))
    rejects(lambda: find_pairs(frame, COL, {1}, {3}, True))
    rejects(lambda: find_pairs(frame, COL, {0}, {3}, 1.0))
    rejects(lambda: find_pairs(frame, COL, {1}, set(), 1.0))
    rejects(lambda: analyze_pairs([frame], COL, {1}, {3}, 1.0, dt_fs=0))
    rejects(lambda: analyze_molecules([frame], COL, ok, bonds, dt_fs=float('inf')))
    dup = _frame([[1, 1, 1, 1, 1], [1, 3, 2, 1, 1]])
    rejects(lambda: find_pairs(dup, COL, {1}, {3}, 1.5))
    rejects(lambda: find_molecules(dup, COL, ok, bonds))
    nonfinite = _frame([[1, 1, float('nan'), 1, 1], [2, 3, 2, 1, 1]])
    rejects(lambda: find_pairs(nonfinite, COL, {1}, {3}, 1.5))


def test_triclinic_is_rejected_and_box_pbc_must_match():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.io import Box
    from lammpkeeper.analysis.molecules import find_molecules, find_pairs

    def rejects(call):
        try:
            call()
        except ValueError:
            return
        raise AssertionError('expected ValueError')

    rows = np.array([[1, 1, 1, 1, 1], [2, 3, 2, 1, 1.0]])
    cell = Box((0, 0, 0), (5, 5, 5), tilt=(1.0, 0.0, 0.0), pbc=ALL)
    tri = dict(atoms=rows, cell=cell, box=cell.bounds, tilt=(1.0, 0.0, 0.0), timestep=0)
    rejects(lambda: find_pairs(tri, COL, {1}, {3}, 1.5, pbc=ALL))
    rejects(lambda: find_molecules(tri, COL, {'A': {1}, 'X': {3}}, {('A', 'X'): 1.5}))
    flat = Box((0, 0, 0), (5, 5, 5), pbc=(True, True, False))
    ortho = dict(atoms=rows, cell=flat, box=flat.bounds, timestep=0)
    rejects(lambda: find_pairs(ortho, COL, {1}, {3}, 1.5, pbc=ALL))
    good = find_pairs(ortho, COL, {1}, {3}, 1.5, pbc=(True, True, False))
    assert good['n_pairs'] == 1


def _grid_frames(rng, n, with_ids, count=2):
    frames = []
    for step in range(count):
        frame = _random_frame(rng, n, types=(2, 4, 7))
        frame['timestep'] = 500 * step
        if not with_ids:
            frame['atoms'] = frame['atoms'][:, 1:]
        frames.append(frame)
    return frames


def _o2_from_generic(frames, col, bond_cutoff, o_type, pbc, dt_fs):
    from lammpkeeper.analysis.molecules import analyze_pairs

    result = analyze_pairs(frames, col, o_type, o_type, bond_cutoff, dt_fs, pbc)
    return {
        'time': result['time'],
        'n_o2': result['n_pairs'],
        'n_dissociated': result['n_unpaired'],
        'n_total_o': result['n_selected'],
        'frac_in_o2': result['frac_paired'],
        'frac_dissociated': result['frac_unpaired'],
    }


def _same_result(a, b):
    import numpy as np

    assert list(a) == list(b)
    for key in a:
        assert a[key].dtype == b[key].dtype, key
        np.testing.assert_array_equal(a[key], b[key])


def test_o2_preset_equals_legacy_implementation_on_random_periodic_frames():
    _util.require_numpy()
    import numpy as np
    from _o2_legacy import legacy_detect_o2_dissociation as legacy
    from lammpkeeper.domains.fe_oxidation import detect_o2_dissociation

    rng = np.random.default_rng(3182026)
    checked = 0
    for n in (1, 2, 7, 15, 21, 33, 48):
        for with_ids in (True, False):
            col = COL if with_ids else dict(type=0, x=1, y=2, z=3)
            frames = _grid_frames(rng, n, with_ids)
            for pbc in (
                ALL,
                (True, True, False),
                (False, False, False),
                (False, True, True),
            ):
                for o_type in (4, {4, 7}, [2, 4, 7]):
                    for cutoff in (1.0, 1.8, 3.0):
                        for fallback in (False, True):
                            kwargs = dict(
                                bond_cutoff=cutoff, o_type=o_type, pbc=pbc, dt_fs=0.25
                            )
                            with (
                                patch(
                                    'lammpkeeper.analysis.rdf._rdf_candidate_pairs',
                                    return_value=None,
                                )
                                if fallback
                                else nullcontext()
                            ):
                                want = legacy(frames, col, **kwargs)
                                got = detect_o2_dissociation(frames, col, **kwargs)
                            _same_result(want, got)
                            checked += 1
    assert checked == 1008


def test_o2_preset_equals_legacy_for_default_arguments_and_empty_input():
    _util.require_numpy()
    import numpy as np
    from _o2_legacy import legacy_detect_o2_dissociation as legacy
    from lammpkeeper.domains.fe_oxidation import detect_o2_dissociation

    rng = np.random.default_rng(9)
    frames = _grid_frames(rng, 30, True, count=3)
    _same_result(legacy(frames, COL), detect_o2_dissociation(frames, COL))
    _same_result(legacy([], COL), detect_o2_dissociation([], COL))
