import itertools

import numpy as np

import _image_bounds as bounds


def _best_in_cube(delta, rows, cube):
    images = np.array(list(itertools.product(range(-cube, cube + 1), repeat=len(rows))))
    candidates = np.asarray(delta, float) - images @ np.asarray(rows, float)
    norms = np.einsum('ij,ij->i', candidates, candidates)
    best = norms.min()
    winners = images[np.isclose(norms, best, rtol=0, atol=1e-12)]
    return candidates[int(np.argmin(norms))], winners


def _rejected(call):
    try:
        call()
    except AssertionError:
        return True
    return False


def test_f_core_2_counterexample_rejects_the_seven_cube():
    rows = ((1, 0, 0), (9, 1, 0), (0, 0, 1))
    delta = (0, 0.6, 0)
    flags = (True,) * 3
    found7, _ = _best_in_cube(delta, rows, 7)
    assert abs(float(found7 @ found7) - 0.36) < 1e-12
    assert _rejected(
        lambda: bounds.assert_minimum_image_covered(
            (7, 7, 7), rows, flags, [delta], [found7], 'seven cube'
        )
    )
    found12, winners = _best_in_cube(delta, rows, 12)
    assert [list(w) for w in winners] == [[-9, 1, 0]]
    assert abs(float(found12 @ found12) - 0.16) < 1e-12
    bounds.assert_minimum_image_covered(
        (12, 12, 12), rows, flags, [delta], [found12], 'twelve cube'
    )


def test_intervals_contain_every_optimum_of_random_skewed_cells():
    rng = np.random.default_rng(20261218)
    for _ in range(40):
        rows = np.eye(3) + np.triu(rng.uniform(-3, 3, (3, 3)), 1)
        rows *= rng.uniform(0.5, 2.0, (3, 1))
        delta = rng.uniform(-3, 3, 3)
        rho = float(np.linalg.norm(delta - np.rint(delta @ np.linalg.inv(rows)) @ rows))
        intervals = bounds.image_intervals(rows, (True,) * 3, delta, rho)
        cube = max(max(abs(low), abs(high)) for low, high in intervals) + 2
        _, winners = _best_in_cube(delta, rows, cube)
        for winner in winners:
            assert all(
                low <= int(n) <= high for n, (low, high) in zip(winner, intervals)
            ), (winner, intervals)


def test_perpendicular_component_does_not_move_the_intervals():
    rows = np.array([[0.4, 1, 0], [0.2, 0.3, 1]])
    normal = np.cross(rows[0], rows[1])
    small = 0.5 * rows[0]
    near = bounds.image_intervals(rows, (True, True), small, 0.5)
    far = bounds.image_intervals(rows, (True, True), small + 1e8 * normal, 0.5)
    assert near == far
    assert np.allclose(
        bounds.in_span(rows, (True, True), [small + 1e8 * normal]),
        small,
        rtol=0,
        atol=1e-6,
    )


def test_nonperiodic_axes_get_no_images():
    rows = ((1.7, 0, 0), (0.8, 1.3, 0), (-0.6, 0.5, 1.1))
    intervals = bounds.image_intervals(rows, (True, False, True), (5.0, 5.0, 5.0), 9.0)
    assert intervals[1] == (0, 0) and intervals[0] != (0, 0) and intervals[2] != (0, 0)


def test_shortest_vector_intervals_contain_the_shortest_combination():
    rng = np.random.default_rng(7)
    for _ in range(25):
        rows = np.eye(3) + np.triu(rng.uniform(-4, 4, (3, 3)), 1)
        shortest_row = float(np.min(np.linalg.norm(rows, axis=1)))
        intervals = bounds.image_intervals(rows, (True,) * 3, np.zeros(3), shortest_row)
        cube = max(high for _, high in intervals) + 3
        images = np.array(list(itertools.product(range(-cube, cube + 1), repeat=3)))
        images = images[np.any(images != 0, axis=1)]
        lengths = np.linalg.norm(images @ rows, axis=1)
        for n in images[lengths <= lengths.min() + 1e-12]:
            assert all(low <= int(c) <= high for c, (low, high) in zip(n, intervals)), (
                n,
                intervals,
            )


def test_dependent_periodic_rows_are_rejected():
    try:
        bounds.image_intervals(
            ((1, 0, 0), (2, 0, 0), (0, 0, 1)), (True, True, False), (0, 0, 0), 1.0
        )
    except ValueError as exc:
        assert 'dependent' in str(exc)
    else:
        raise AssertionError('dependent rows were accepted')
