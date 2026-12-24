import itertools

import _util


def _api():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.io import Box
    from lammpkeeper.core import geometry as geo

    return np, Box, geo


def _points(np, count=300):
    rng = np.random.default_rng(11)
    return rng.uniform(-7.0, 9.0, (count, 3)) * rng.choice([1.0, 0.1, 1e3], (count, 3))


def test_orthogonal_nonperiodic_components_are_bit_identical():
    np, Box, geo = _api()
    points = _points(np)
    cells = [
        ((0, 0, 0), (1, 1, 1)),
        ((2, -3, 4), (5, 1, 9)),
        ((-0.1, 0.3, 1 / 3), (2.9, 4.4, 7.7)),
    ]
    for lo, hi in cells:
        for flags in itertools.product((False, True), repeat=3):
            if not any(flags):
                continue
            cell = Box(lo, hi, pbc=flags)
            wrapped = geo.wrap_positions(points, cell)
            for axis, periodic in enumerate(flags):
                if not periodic:
                    assert np.array_equal(wrapped[:, axis], points[:, axis]), (
                        lo,
                        hi,
                        flags,
                        axis,
                        np.abs(wrapped[:, axis] - points[:, axis]).max(),
                    )


def test_orthogonal_periodic_axes_still_wrap_into_the_cell():
    np, Box, geo = _api()
    points = _points(np)
    cell = Box((2, -3, 4), (5, 1, 9), pbc=(True, False, True))
    wrapped = geo.wrap_positions(points, cell)
    frac = geo.to_fractional(wrapped, cell)
    assert np.all(frac[:, [0, 2]] >= 0.0) and np.all(frac[:, [0, 2]] < 1.0)
    shifts = (wrapped - points)[:, [0, 2]] / cell.lengths[[0, 2]]
    assert np.allclose(shifts, np.round(shifts), atol=1e-9)
    assert np.array_equal(geo.wrap_positions(wrapped, cell), wrapped)


def test_triclinic_matches_the_fractional_reference():
    np, Box, geo = _api()
    points = _points(np, 100)
    cell = Box((2, -3, 4), (5, 1, 9), tilt=(0.7, -0.3, 1.2), pbc=(True, True, False))
    wrapped = geo.wrap_positions(points, cell)
    frac = geo.to_fractional(points, cell)
    frac[:, :2] -= np.floor(frac[:, :2])
    reference = geo.to_cartesian(frac, cell)
    assert np.allclose(wrapped, reference, atol=1e-9)
    back = geo.to_fractional(wrapped, cell)
    assert np.allclose(back[:, 2], geo.to_fractional(points, cell)[:, 2], atol=1e-9)
