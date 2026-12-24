import _util

SEEDS = (0, 1, 7, 12345, 99991, 2**31 - 1)
VACUA = (12.0, 25.0, 60.0)


def _state(**overrides):
    from lammps_pre.state import PreState

    s = PreState()
    s.n_o2 = 6
    s.o2_bond = 1.21
    s.o2_separation = 2.0
    for key, value in overrides.items():
        setattr(s, key, value)
    return s


def _inputs(lx=37.3, ly=29.1, z_wall=10.0):
    import numpy as np

    return {'cell': np.diag([lx, ly, 40.0])}, {'z_wall_lower': z_wall}


def _outcome(fn, slab, regions, state):
    try:
        return ('ok', fn(slab, regions, state))
    except ValueError as exc:
        return ('error', str(exc).split(' (region')[0].split(';')[0])


def test_place_o2_equals_the_old_function_for_six_seeds_and_three_vacua():
    _util.require_numpy()
    import numpy as np
    from _o2_place_oracle import place_o2_oracle
    from lammps_pre import builders

    slab, regions = _inputs()
    compared = 0
    for seed in SEEDS:
        for vacuum in VACUA:
            s = _state(seed=seed, vacuum=vacuum)
            new = builders.place_o2(slab, regions, s)
            old = place_o2_oracle(slab, regions, s)
            assert new.dtype == old.dtype and new.shape == old.shape == (12, 3)
            assert np.array_equal(new, old), (seed, vacuum)
            assert new.tobytes() == old.tobytes(), (seed, vacuum)
            compared += 1
    assert compared == 18


def test_place_o2_equals_the_old_function_on_a_square_cell_and_other_counts():
    _util.require_numpy()
    import numpy as np
    from _o2_place_oracle import place_o2_oracle
    from lammps_pre import builders

    slab, regions = _inputs(lx=20.0, ly=20.0, z_wall=7.5)
    for n_o2 in (1, 2, 25):
        for seed in (3, 4):
            s = _state(seed=seed, vacuum=30.0, n_o2=n_o2, o2_bond=1.0)
            assert np.array_equal(
                builders.place_o2(slab, regions, s),
                place_o2_oracle(slab, regions, s),
            )


def test_place_o2_failures_match_the_old_function():
    _util.require_numpy()
    from _o2_place_oracle import place_o2_oracle
    from lammps_pre import builders

    slab, regions = _inputs(lx=4.0, ly=4.0)
    cases = (
        {'n_o2': 5, 'vacuum': 5.0, 'seed': 5, 'o2_separation': 3.0},
        {'n_o2': 4, 'vacuum': 2.5, 'seed': 5},
        {'n_o2': 4, 'vacuum': -1.0, 'seed': 5},
        {'n_o2': 4, 'vacuum': 30.0, 'seed': 5, 'o2_bond': 0.0},
        {'n_o2': 4, 'vacuum': 30.0, 'seed': 5, 'o2_separation': float('nan')},
        {'n_o2': -1, 'vacuum': 30.0, 'seed': 5},
        {'n_o2': 20, 'vacuum': 3.1, 'seed': 12345, 'o2_bond': 3.0},
    )
    for overrides in cases:
        s = _state(**{'o2_separation': 0.5, **overrides})
        new = _outcome(builders.place_o2, slab, regions, s)
        old = _outcome(place_o2_oracle, slab, regions, s)
        assert new[0] == old[0] == 'error', (overrides, new, old)
        assert new[1] == old[1], (overrides, new[1], old[1])


def test_place_o2_zero_count_is_an_empty_array_and_wall_check_is_kept():
    _util.require_numpy()
    from lammps_pre import builders

    slab, regions = _inputs()
    empty = builders.place_o2(slab, regions, _state(n_o2=0, vacuum=30.0))
    assert empty.shape == (0, 3)
    try:
        builders.place_o2(
            slab, regions, _state(n_o2=20, vacuum=3.1, seed=12345, o2_bond=3.0)
        )
    except ValueError as exc:
        assert 'lower O wall z = 10.0000 A' in str(exc)
    else:
        raise AssertionError('wall check lost')


def test_place_o2_failure_is_a_placement_error_with_the_numbers():
    _util.require_numpy()
    from lammpkeeper.prep import PlacementError
    from lammps_pre import builders

    slab, regions = _inputs(lx=4.0, ly=4.0)
    s = _state(n_o2=5, vacuum=5.0, seed=5, o2_separation=3.0)
    try:
        builders.place_o2(slab, regions, s)
    except PlacementError as exc:
        text = str(exc)
        assert '/5 O2 molecules' in text, text
        assert 'trial cap 5000' in text, text
        assert 'increase vacuum or reduce count/separation' in text, text
    else:
        raise AssertionError('an impossible gas count was accepted')
