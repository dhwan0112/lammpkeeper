import math

import numpy as np

SAFETY = 1e-9


def _periodic_basis(rows, flags):
    rows = np.asarray(rows, dtype=float)
    periodic = [axis for axis, flag in enumerate(flags) if flag]
    basis = rows[periodic]
    if periodic and np.linalg.matrix_rank(basis) != len(periodic):
        raise ValueError('periodic rows are linearly dependent')
    return rows, periodic, basis


def image_intervals(rows, flags, delta, rho):
    rows, periodic, basis = _periodic_basis(rows, flags)
    intervals = [(0, 0)] * len(rows)
    if not periodic:
        return intervals
    dual = np.linalg.pinv(basis)
    centre = np.asarray(delta, dtype=float) @ dual
    for column, axis in enumerate(periodic):
        half = rho * float(np.linalg.norm(dual[:, column]))
        slack = SAFETY * (1 + abs(centre[column]) + half)
        intervals[axis] = (
            math.ceil(centre[column] - half - slack),
            math.floor(centre[column] + half + slack),
        )
    return intervals


def in_span(rows, flags, vectors):
    rows, periodic, basis = _periodic_basis(rows, flags)
    vectors = np.asarray(vectors, dtype=float).reshape(-1, rows.shape[1])
    if not periodic:
        return np.zeros_like(vectors)
    return vectors @ np.linalg.pinv(basis) @ basis


def assert_minimum_image_covered(reach, rows, flags, displacements, images, what):
    deltas = np.asarray(displacements, dtype=float).reshape(-1, np.shape(rows)[1])
    found = np.asarray(images, dtype=float).reshape(deltas.shape)
    parallel = in_span(rows, flags, found)
    for delta, image in zip(deltas, parallel):
        rho = float(np.linalg.norm(image))
        for axis, (low, high) in enumerate(image_intervals(rows, flags, delta, rho)):
            if not flags[axis]:
                continue
            assert -reach[axis] <= low and high <= reach[axis], (
                f'{what}: axis {axis} needs images {low}..{high}, '
                f'the oracle enumerates {-reach[axis]}..{reach[axis]}'
            )


def assert_lattice_ball_covered(reach, rows, radius, what):
    rows = np.asarray(rows, dtype=float)
    flags = (True,) * len(rows)
    intervals = image_intervals(rows, flags, np.zeros(rows.shape[1]), radius)
    for axis, (low, high) in enumerate(intervals):
        assert -reach <= low and high <= reach, (
            f'{what}: axis {axis} needs coefficients {low}..{high}, '
            f'the oracle enumerates {-reach}..{reach}'
        )
