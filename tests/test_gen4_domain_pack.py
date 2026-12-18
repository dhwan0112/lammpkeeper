import importlib
import math
import re
from pathlib import Path

import _util

GENERIC_MOVED = {
    'lammpkeeper.analysis.density': ['compute_density_profile', '_density_options'],
    'lammpkeeper.analysis.describe': ['describe_frame_window', 'describe_time_basis'],
    'lammpkeeper.analysis.msd': [
        'MSD_FRAMES',
        'analyze_msd',
        'describe_msd_convention',
        '_msd_atom_masses',
    ],
    'lammpkeeper.analysis.rdf': [
        'rdf_incomplete_from',
        '_rdf_candidate_pairs',
        '_check_rdf_image_range',
        '_RDF_MAX_IMAGE',
    ],
    'lammpkeeper.analysis.structure': ['analyze_structure'],
    'lammpkeeper.analysis.thermo': ['analyze_stage_performance'],
    'lammpkeeper.analysis.validation': [
        '_type_ids',
        '_typed_cell',
        '_cell_periodic',
        '_guard_slab_frame',
        '_orthogonal_box',
        '_require_finite_charges',
        '_require_finite_z',
        '_is_real',
        '_finite_param',
        '_dt_param',
        '_range_param',
        '_count_param',
    ],
}

DOMAIN_MOVED = {
    'lammpkeeper.domains.fe_oxidation.charge': [
        'analyze_charge_evolution',
        'analyze_charge_z',
        'compute_or',
    ],
    'lammpkeeper.domains.fe_oxidation.penetration': [
        'compute_oar',
        'analyze_penetration',
        'analyze_penetration_trend',
        'analyze_penetration_profile',
    ],
    'lammpkeeper.domains.fe_oxidation.spin': ['analyze_spin_evolution'],
    'lammpkeeper.domains.fe_oxidation.o2': ['detect_o2_dissociation'],
    'lammpkeeper.domains.fe_oxidation.rdf': ['compute_rdf'],
    'lammpkeeper.domains.fe_oxidation.constants': [
        'Q_OXIDIZED_E',
        'NEAR_SURFACE_A',
        'O2_BOND_CUTOFF_A',
    ],
}

COL = dict(id=0, type=1, x=2, y=3, z=4)


def _frame(step, rows):
    import numpy as np

    return dict(
        atoms=np.asarray(rows, dtype=float),
        timestep=step,
        box=np.asarray([(0, 10)] * 3, dtype=float),
    )


def _ab_frames():
    return [_frame(k, [[1, 1, 1, 1, 1], [2, 2, 1 + 0.5 * k, 1, 2.5]]) for k in range(3)]


def test_old_and_new_paths_are_the_same_objects():
    _util.require_numpy()
    legacy = importlib.import_module('lammps_post.analysis')
    for table in (GENERIC_MOVED, DOMAIN_MOVED):
        for module_name, names in table.items():
            new = importlib.import_module(module_name)
            for name in names:
                assert getattr(legacy, name) is getattr(new, name), (module_name, name)


def test_legacy_constants_and_references_alias():
    _util.require_numpy()
    import lammps_post
    from lammps_post import references as old_references
    from lammpkeeper.domains.fe_oxidation import constants, references

    assert old_references is references
    for name in ('Q_OXIDIZED_E', 'SURFACE_OFFSET_A', 'NEAR_SURFACE_A'):
        assert getattr(lammps_post, name) is getattr(constants, name)
    assert lammps_post.O2_BOND_CUTOFF_A == 1.8
    assert (lammps_post.Q_OXIDIZED_E, lammps_post.SURFACE_OFFSET_A) == (0.3, 1.4)


def test_package_reexports_match_modules():
    _util.require_numpy()
    import lammpkeeper.analysis as analysis
    import lammpkeeper.domains.fe_oxidation as pack

    for package in (analysis, pack):
        for name in package.__all__:
            owner = [
                m
                for m in sys_modules_of(package)
                if name in vars(m) and getattr(m, name) is getattr(package, name)
            ]
            assert owner, name


def sys_modules_of(package):
    import sys

    prefix = package.__name__ + '.'
    return [m for n, m in list(sys.modules.items()) if n.startswith(prefix)]


def test_fe_o_defaults_live_in_the_domain_wrapper():
    _util.require_numpy()
    from lammpkeeper.analysis.rdf import compute_rdf as generic
    from lammps_post.analysis import compute_rdf as legacy

    frames = _ab_frames()
    assert legacy(frames, COL, 1, 2, r_max=3, n_bins=6, pbc=(True,) * 3)['label'] == (
        'Fe-O'
    )
    assert generic(frames, COL, 1, 2, r_max=3, n_bins=6, pbc=(True,) * 3)['label'] == (
        '1-2'
    )


def test_generic_rdf_with_made_up_labels():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.analysis import compute_rdf

    result = compute_rdf(
        _ab_frames()[:1],
        COL,
        type_a=1,
        type_b=2,
        r_max=3.0,
        n_bins=6,
        label_a='A',
        label_b='B',
        pbc=(True, True, True),
    )
    assert result['label'] == 'A-B'
    assert np.flatnonzero(result['g']).tolist() == [3]
    shell = (4 / 3) * math.pi * (2.0**3 - 1.5**3)
    assert math.isclose(result['g'][3], 1000.0 / shell, rel_tol=1e-12)


def test_generic_msd_density_structure_with_made_up_labels():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.analysis import (
        analyze_msd,
        analyze_stage_performance,
        analyze_structure,
        compute_density_profile,
    )

    frames = _ab_frames()
    msd = analyze_msd(frames, COL, species_type=2, dt_fs=1000.0, pbc=(True,) * 3)
    np.testing.assert_allclose(msd['time'], [0.0, 1.0, 2.0])
    np.testing.assert_allclose(msd['msd'], [0.0, 0.25, 1.0])
    still = analyze_msd(frames, COL, species_type=1, dt_fs=1000.0, pbc=(True,) * 3)
    np.testing.assert_allclose(still['msd'], [0.0, 0.0, 0.0])

    density = compute_density_profile(
        frames, COL, z_range=(0.0, 10.0), n_bins=10, species_type=2, species_name='B'
    )
    expected = np.zeros(10)
    expected[2] = 1 / (10.0 * 10.0 * 1.0)
    np.testing.assert_allclose(density['density'], expected)
    assert density['species'] == 'B' and density['n_frames'] == 3

    structure = analyze_structure(frames[0]['atoms'])
    assert sorted(structure) == [1, 2]
    assert structure[2]['count'] == 1 and structure[2]['z_mean'] == 2.5
    assert analyze_stage_performance(None) is None


def test_domain_analyses_accept_made_up_types():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.domains.fe_oxidation import compute_oar

    frames = _ab_frames()
    result = compute_oar(frames, COL, z_surf=3.0, dt_fs=1000.0, o_type={2})
    np.testing.assert_allclose(result['oar'], [1.0, 1.0, 1.0])
    result = compute_oar(frames, COL, z_surf=2.0, dt_fs=1000.0, o_type={2})
    np.testing.assert_allclose(result['oar'], [0.0, 0.0, 0.0])


def test_generic_layers_have_no_element_literals_or_domain_imports():
    import lammpkeeper

    root = Path(lammpkeeper.__file__).parent
    literal = re.compile(r"Fe|'O'")
    checked = 0
    for layer in ('analysis', 'core'):
        for path in sorted((root / layer).rglob('*.py')):
            text = path.read_text(encoding='utf-8')
            checked += 1
            hit = [
                n for n, line in enumerate(text.split('\n'), 1) if literal.search(line)
            ]
            assert not hit, (str(path), hit)
            assert 'lammps_post' not in text, str(path)
            assert 'lammpkeeper.domains' not in text, str(path)
    assert checked >= 8
