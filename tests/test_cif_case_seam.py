import contextlib
import io
import tempfile
from pathlib import Path

import _util

CIF = '''data_test
_cell_length_a {a}
_cell_length_b {a}
_cell_length_c {a}
{symmetry}
{atom_loop}
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
{sites}
'''


def _parse(symmetry, sites='Fe1 Fe 0 0 0', a=2.8665, atom_loop='loop_'):
    from lammps_post.references import parse_cif

    text = CIF.format(a=a, symmetry=symmetry, sites=sites, atom_loop=atom_loop)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'case.cif'
        path.write_text(text)
        with contextlib.redirect_stdout(io.StringIO()):
            return parse_cif(str(path))


def _ops(*ops, loop='loop_', tag='_space_group_symop_operation_xyz'):
    return '\n'.join([loop, tag] + [f"'{op}'" for op in ops])


def test_uppercase_symmetry_loop_is_read():
    _util.require_numpy()
    for loop, tag in (
        ('LOOP_', '_SPACE_GROUP_SYMOP_OPERATION_XYZ'),
        ('Loop_', '_Symmetry_Equiv_Pos_As_XYZ'),
    ):
        crystal = _parse(_ops('x,y,z', 'x+1/2,y+1/2,z+1/2', loop=loop, tag=tag))
        assert len(crystal['atoms']) == 2, (loop, tag)


def test_uppercase_tag_after_the_symmetry_rows_ends_the_loop():
    _util.require_numpy()
    symmetry = _ops('x,y,z', 'x+1/2,y+1/2,z+1/2') + '\n_SYMMETRY_CELL_SETTING cubic'
    crystal = _parse(symmetry, atom_loop='LOOP_')
    assert len(crystal['atoms']) == 2


def test_seam_duplicates_merge_by_distance():
    _util.require_numpy()
    crystal = _parse(_ops('x+0.0004,y,z', 'x-0.0004,y,z'), a=5.0)
    assert len(crystal['atoms']) == 1, crystal['atoms']


def test_close_but_distinct_sites_are_rejected_instead_of_merged():
    _util.require_numpy()
    try:
        _parse(_ops('x,y,z', 'x+0.0008,y,z'), sites='Fe1 Fe 0.5 0.5 0.5', a=100.0)
    except ValueError as exc:
        assert 'A apart' in str(exc) and 'not the same site' in str(exc), str(exc)
    else:
        raise AssertionError('sites 0.08 A apart were merged or kept silently')


def test_sites_beyond_the_rejection_band_are_kept():
    _util.require_numpy()
    crystal = _parse(_ops('x,y,z', 'x+0.006,y,z'), sites='Fe1 Fe 0.5 0.5 0.5', a=100.0)
    assert len(crystal['atoms']) == 2


def test_different_elements_on_one_site_are_not_merged():
    _util.require_numpy()
    crystal = _parse(_ops('x,y,z'), sites='Fe1 Fe 0 0 0\nO1 O 0 0 0')
    assert [element for element, _ in crystal['atoms']] == ['Fe', 'O']


def test_built_in_crystals_keep_their_site_counts():
    _util.require_numpy()
    from lammps_post.references import CRYSTAL_DB

    assert {name: len(crystal['atoms']) for name, crystal in CRYSTAL_DB.items()} == {
        'alpha-Fe': 2,
        'FeO': 8,
        'Fe2O3': 30,
        'Fe3O4': 56,
    }
