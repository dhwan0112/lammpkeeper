import pickle
import tempfile
import warnings
from pathlib import Path

import _util

COL = dict(type=0, q=1, z=2)


def _cif(site_columns, rows):
    header = ''.join(f'{tag}\n' for tag in site_columns)
    return (
        'data_t\n_cell_length_a 4.0\n_cell_length_b 4.0\n_cell_length_c 4.0\n'
        '_cell_angle_alpha 90\n_cell_angle_beta 90\n_cell_angle_gamma 90\n'
        'loop_\n_space_group_symop_operation_xyz\n\'x,y,z\'\n'
        'loop_\n' + header + ''.join(f'{row}\n' for row in rows)
    )


def _parse(text):
    from lammps_post.references import parse_cif

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'x.cif'
        path.write_text(text)
        return parse_cif(str(path))


def _charge_frame(rows, **geometry):
    import numpy as np

    frame = dict(atoms=np.asarray(rows, dtype=float), timestep=7)
    frame.update(geometry)
    return frame


def test_charge_z_counts_atoms_outside_the_bounds_in_a_warning():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.domains.fe_oxidation import analyze_charge_z

    frame = _charge_frame(
        [[1, 0.5, 2.0], [1, 0.9, 10.0], [2, 0.0, -0.1], [2, 0.0, 7.5], [3, 0, 99.0]],
        box=np.array([[0, 10]] * 3, dtype=float),
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        result = analyze_charge_z(frame, COL, z_bins=2)
    texts = [str(w.message) for w in caught]
    assert len(texts) == 1, texts
    assert 'timestep 7' in texts[0] and '2 selected atom' in texts[0], texts[0]
    assert list(result['fe_count']) == [1, 0] and list(result['o_count']) == [0, 1]
    assert np.allclose(result['fe_charge'], [0.5, 0.0])


def test_charge_z_inside_the_box_is_silent():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.domains.fe_oxidation import analyze_charge_z

    frame = _charge_frame(
        [[1, 0.5, 2.0], [2, 0.0, 7.5]], box=np.array([[0, 10]] * 3, dtype=float)
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        result = analyze_charge_z(frame, COL, z_bins=2)
    assert not caught
    assert list(result['fe_count']) == [1, 0] and list(result['o_count']) == [0, 1]


def test_charge_z_cell_only_frame_uses_the_cell_bounds():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.io import Box
    from lammpkeeper.domains.fe_oxidation import analyze_charge_z

    rows = [[1, 0.5, 2.0], [2, 0.0, 7.5]]
    cell = Box((0, 0, 0), (10, 10, 10))
    result = analyze_charge_z(_charge_frame(rows, cell=cell), COL, z_bins=2)
    assert np.allclose(result['z'], [2.5, 7.5])
    assert list(result['fe_count']) == [1, 0] and list(result['o_count']) == [0, 1]


def test_charge_z_without_any_bounds_names_the_missing_bounds():
    _util.require_numpy()
    from lammpkeeper.domains.fe_oxidation import analyze_charge_z

    try:
        analyze_charge_z(_charge_frame([[1, 0.5, 2.0]]), COL, z_bins=2)
    except ValueError as exc:
        text = str(exc)
        assert 'z bounds' in text and "'box'" in text and 'timestep 7' in text, text
    else:
        raise AssertionError('missing z bounds must raise ValueError')


def test_cif_label_with_site_suffix_gives_the_leading_element():
    _util.require_numpy()
    crystal = _parse(
        _cif(
            (
                '_atom_site_label',
                '_atom_site_fract_x',
                '_atom_site_fract_y',
                '_atom_site_fract_z',
            ),
            [
                'Fe1A 0 0 0',
                'O1A 0.5 0.5 0.5',
                'Fe2 0.25 0.25 0.25',
                'O2B 0.75 0.75 0.75',
            ],
        )
    )
    assert [e for e, _ in crystal['atoms']] == ['Fe', 'O', 'Fe', 'O']


def test_cif_type_symbol_column_wins_over_the_label():
    _util.require_numpy()
    crystal = _parse(
        _cif(
            (
                '_atom_site_label',
                '_atom_site_type_symbol',
                '_atom_site_fract_x',
                '_atom_site_fract_y',
                '_atom_site_fract_z',
            ),
            ['Fe1A Fe3+ 0 0 0', 'Xa1 O2- 0.5 0.5 0.5'],
        )
    )
    assert [e for e, _ in crystal['atoms']] == ['Fe', 'O']


def test_cif_label_that_is_no_element_is_rejected_with_its_name():
    _util.require_numpy()
    try:
        _parse(
            _cif(
                (
                    '_atom_site_label',
                    '_atom_site_fract_x',
                    '_atom_site_fract_y',
                    '_atom_site_fract_z',
                ),
                ['Qq1 0 0 0'],
            )
        )
    except ValueError as exc:
        assert 'Qq1' in str(exc) and 'element' in str(exc), str(exc)
    else:
        raise AssertionError('a non-element label must not become an element')


def test_builtin_reference_crystals_keep_their_elements():
    _util.require_numpy()
    from lammps_post.references import CRYSTAL_DB

    for crystal in CRYSTAL_DB.values():
        for element, _ in crystal['atoms']:
            assert element in {'Fe', 'O'}, element
    assert [e for e, _ in CRYSTAL_DB['alpha-Fe']['atoms']] == ['Fe', 'Fe']


def test_species_map_is_hashable_and_consistent_with_equality():
    from lammpkeeper.core import SpeciesMap

    first = SpeciesMap({'A': [1, 2], 'B': [3]})
    same = SpeciesMap({'B': [3], 'A': [2, 1]})
    other = SpeciesMap({'A': [1], 'B': [3]})
    assert first == same and hash(first) == hash(same)
    assert first != other
    assert {first: 'x'}[same] == 'x' and len({first, same, other}) == 2


def test_species_map_survives_pickle_and_copy_round_trips():
    import copy
    from lammpkeeper.core import SpeciesMap

    species = SpeciesMap.from_atom_types({2: 'A', 7: 'A', 9: 'B'}, groups={'X': [2, 9]})
    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        clone = pickle.loads(pickle.dumps(species, protocol))
        assert clone == species and hash(clone) == hash(species)
        assert clone.type_sets() == species.type_sets()
    assert copy.deepcopy(species) == species and copy.copy(species) == species
    try:
        pickle.loads(pickle.dumps(species))._label_types['Z'] = frozenset({1})
    except TypeError:
        pass
    else:
        raise AssertionError('unpickled map must stay immutable')
