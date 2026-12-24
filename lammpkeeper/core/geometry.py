"""NumPy geometry for explicit row-basis :class:`lammpkeeper.io.Box` cells.

Skew minimum images solve the closest-vector problem on *periodic basis rows*,
not Cartesian axes. Reduced QR gives ``B.T = Q @ R``. The perpendicular part
of a displacement is constant, so every improving image is in the finite sphere
``||Q.T @ d - R @ n|| <= incumbent_parallel_norm``. Back substitution enumerates
every integer in that sphere, with outward floating-point padding. Fractional
rounding and nearest-plane rounding only supply initial incumbents.

Safety limits are deliberate errors, never approximate fallbacks: condition
numbers above 1e10, singular values outside [1e-150, 1e150], image coefficients
above 2**45, and searches visiting more than 50,000 integer nodes *per displacement*
raise ValueError. The scale limits keep squared sphere radii representable. An
extreme cell can be valid metadata but unsupported for numerical geometry. Sphere
bounds include 128 float64 machine epsilons times the arithmetic scale and basis
condition number. This outward budget covers projection/QR sensitivity, including
large nonperiodic components. It only admits extra candidates, and never relaxes
the exact final comparison. A radius is changed only for an exactly verified
incumbent, never because a rejected candidate has a smaller rounded projection.

Image objectives are compared directly from the original displacement, basis,
and integer coefficients, before any residual subtraction. An extended-precision
sign filter has an absolute forward-error bound; uncertain signs use exact
stdlib Fraction arithmetic on the represented float64 inputs. Exact equal
objectives choose the lexicographically smallest periodic image coefficient
tuple (basis-row order).
Orthogonal cells retain NumPy round-to-even ties and the legacy axis arithmetic.

Coordinates and cell parameters use the same caller-supplied length unit;
fractional coordinates are dimensionless. Exact image selection refers to the
represented float64 inputs, not unknown pre-rounding coordinates, and the
returned residual is still floating-point arithmetic.
"""

from fractions import Fraction

import numpy as np

from lammpkeeper.io import Box


_MAX_CONDITION = 1.0e10
_MIN_SCALE = 1.0e-150
_MAX_SCALE = 1.0e150
_MAX_IMAGE = 2**45
_MAX_SEARCH_NODES = 50_000
_ROUNDING_PAD = 128.0 * np.finfo(np.float64).eps
_MAX_RADIUS = np.sqrt(np.finfo(np.float64).max) / 4.0


def _array(values, name):
    """Copy finite real coordinates with a final dimension of three."""
    try:
        raw = np.asarray(values)
        if np.iscomplexobj(raw):
            raise ValueError('complex coordinates are not supported')
        result = np.array(raw, dtype=np.float64, copy=True)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'{name} must be finite real coordinates ending in 3') from exc
    if result.ndim < 1 or result.shape[-1] != 3:
        raise ValueError(f'{name} must have a final dimension of 3')
    if not np.all(np.isfinite(result)):
        raise ValueError(f'{name} must contain only finite coordinates')
    return result


def _cell(cell, periodic=False):
    """Require typed metadata, and resolved lattice flags when needed."""
    if not isinstance(cell, Box):
        raise ValueError('cell must be an explicit lammpkeeper.io.Box')
    if periodic and (
        cell.pbc is None
        or len(cell.pbc) != 3
        or not all(isinstance(flag, (bool, np.bool_)) for flag in cell.pbc)
    ):
        raise ValueError('periodic geometry requires three resolved boolean PBC flags')


def _condition(matrix):
    """Check singular values of a full cell or selected periodic row basis."""
    try:
        singular = np.linalg.svd(matrix, compute_uv=False)
    except np.linalg.LinAlgError as exc:
        raise ValueError('cell conditioning could not be determined') from exc
    if (
        not np.all(np.isfinite(singular))
        or singular[-1] <= 0
        or singular[-1] < singular[0] / _MAX_CONDITION
    ):
        raise ValueError('cell conditioning exceeds the geometry limit of 1e10')
    if singular[-1] < _MIN_SCALE or singular[0] > _MAX_SCALE:
        raise ValueError('cell scale outside the safe geometry range [1e-150, 1e150]')
    return float(singular[0] / singular[-1])


def _finite_result(result):
    """Do not publish overflowed geometry as coordinates."""
    if not np.all(np.isfinite(result)):
        raise ValueError('geometry arithmetic produced nonfinite coordinates')
    return result


def to_fractional(positions, cell):
    """Return dimensionless s in ``positions = cell.lo + s @ cell.matrix``.

    PBC is unnecessary: this is an affine coordinate conversion, not wrapping.
    The full cell must satisfy the numerical conditioning/scale limits.
    """
    _cell(cell)
    points = _array(positions, 'positions')
    matrix = cell.matrix
    _condition(matrix)
    with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
        if cell.is_orthogonal:
            result = (points - np.asarray(cell.lo)) / cell.lengths
        else:
            shifted = points - np.asarray(cell.lo)
            result = np.linalg.solve(matrix.T, shifted.reshape(-1, 3).T).T
            result = result.reshape(points.shape)
    return _finite_result(result)


def to_cartesian(fractional, cell):
    """Return ``cell.lo + fractional @ cell.matrix`` without wrapping."""
    _cell(cell)
    points = _array(fractional, 'fractional')
    matrix = cell.matrix
    _condition(matrix)
    with np.errstate(over='ignore', invalid='ignore'):
        result = np.asarray(cell.lo) + points @ matrix
    return _finite_result(result)


def _wrap_tolerance(cell, mask):
    """Allowed rounding outside [0, 1) when converting a wrapped point back.

    Zero for orthogonal cells, where the axes are independent and the face
    can be met exactly. For tilted cells, 64 machine epsilons times the
    periodic basis condition number: rebuilding Cartesian points through the
    tilt can round a 0 fraction to about -1e-17 (or a near-1 one to 1.0).
    """
    if cell.is_orthogonal:
        return 0.0
    return 64.0 * np.finfo(np.float64).eps * _condition(cell.matrix[mask])


def _inside(fractions, tol):
    """True where periodic fractions lie in [-tol, 1) (tol 0) or [-tol, 1 + tol)."""
    upper = (fractions < 1) if tol == 0 else (fractions < 1 + tol)
    return (fractions >= -tol) & upper


def wrap_positions(positions, cell):
    """Wrap periodic fractions into strict [0, 1); other fractions stay unwrapped.

    Convention (REV-GEOM-1, maintainer approved 2026-11-02):

    - Wrapping produces fractions in [0, 1) on periodic axes. A value that
      rounds onto the upper face (``x - floor(x) == 1.0``) is the same
      periodic position as the lower face and is mapped to 0.
    - Points that are already wrapped are returned unchanged, so the function
      is idempotent bit for bit.
    - Orthogonal cells: ``to_fractional(result)`` is in [0, 1) exactly.
      Tilted cells: rebuilding Cartesian points through the tilt can round by
      a tolerance ``tol`` (64 eps times the periodic basis condition number),
      so ``to_fractional(result)`` is in [-tol, 1 + tol); no exact arithmetic.

    Only lattice-vector shifts are applied, so the physical image selection
    never changes.
    """
    _cell(cell, periodic=True)
    points = _array(positions, 'positions')
    if not any(cell.pbc):
        return points
    mask = np.asarray(cell.pbc, dtype=bool)
    tol = _wrap_tolerance(cell, mask)
    fractional = to_fractional(points, cell)
    periodic = fractional[..., mask]
    if np.any(np.abs(periodic) > _MAX_IMAGE):
        raise ValueError('periodic image coefficients exceed the 2**45 geometry limit')
    # Already wrapped: return unchanged. This is what makes a second call a no-op.
    if np.all(_inside(periodic, tol)):
        return points
    periodic = periodic - np.floor(periodic)
    periodic[periodic >= 1] = 0.0  # x - floor(x) rounded up to 1: same face as 0
    fractional[..., mask] = periodic
    result = to_cartesian(fractional, cell)
    if cell.is_orthogonal:
        # lo + f * L can still round onto the upper face; per axis that face
        # is the same position as lo, which converts back to exactly 0.
        lo, lengths = np.asarray(cell.lo), cell.lengths
        for axis in np.flatnonzero(mask):
            back = (result[..., axis] - lo[axis]) / lengths[axis]
            result[..., axis] = np.where(back >= 1, lo[axis], result[..., axis])
        for axis in np.flatnonzero(~mask):
            result[..., axis] = points[..., axis]
    if not np.all(_inside(to_fractional(result, cell)[..., mask], tol)):
        raise ValueError(
            'wrap_positions could not meet the wrap convention; cell '
            'conditioning is too poor'
        )
    return result


def _integers_nearest_first(low, high, center):
    """Yield a finite interval by distance from center, with lower integer ties."""
    left = min(high, int(np.floor(center)))
    right = max(low, left + 1)
    while left >= low or right <= high:
        if left >= low and (right > high or center - left <= right - center):
            yield left
            left -= 1
        else:
            yield right
            right += 1


def _image_comparator(displacement, basis):
    """Make a filtered/exact comparison of image objectives from original inputs.

    For candidate n and incumbent m the squared-norm difference is exactly
    ``((m-n) @ B) dot (2*d - (n+m) @ B)``. Computing rounded residuals first
    would destroy this identity near a large perpendicular displacement.

    The filter uses 128*eps*sum(T*(2*abs(d)+S)) plus 128*tiny, where
    T=abs(m-n)@abs(B), S=abs(n+m)@abs(B). For at most three basis rows this
    bounds all product/sum/subtraction errors, including evaluation of the
    positive error scale itself; 128*tiny covers gradual-underflow errors.
    Integer sums/differences (<=2**46) and float64 inputs convert exactly to
    longdouble, even when it is only float64. Overflow or an uncertain sign
    invokes exact arithmetic, never an approximate tie. Fractions are lazy
    and reused for all uncertain comparisons of this displacement.
    """
    extended_d = displacement.astype(np.longdouble)
    extended_b = basis.astype(np.longdouble)
    absolute_b = np.abs(extended_b)
    precision = np.finfo(np.longdouble)
    exact_d = exact_b = None

    def compare(candidate, incumbent):
        """Return -1, 0, or 1 for the exact objective difference."""
        nonlocal exact_d, exact_b
        if candidate == incumbent:
            return 0
        delta = tuple(m - n for n, m in zip(candidate, incumbent))
        total = tuple(n + m for n, m in zip(candidate, incumbent))
        extended_delta = np.asarray(delta, dtype=np.longdouble)
        extended_total = np.asarray(total, dtype=np.longdouble)
        with np.errstate(over='ignore', under='ignore', invalid='ignore'):
            difference = np.sum(
                (extended_delta @ extended_b)
                * (2 * extended_d - extended_total @ extended_b)
            )
            scale = np.sum(
                (np.abs(extended_delta) @ absolute_b)
                * (2 * np.abs(extended_d) + np.abs(extended_total) @ absolute_b)
            )
            error = 128 * precision.eps * scale + 128 * precision.tiny
        if np.isfinite(difference) and np.isfinite(error):
            if difference > error:
                return 1
            if difference < -error:
                return -1
        if exact_d is None:
            exact_d = tuple(Fraction.from_float(float(value)) for value in displacement)
            exact_b = tuple(
                tuple(Fraction.from_float(float(value)) for value in row)
                for row in basis
            )
        difference = sum(
            sum(delta[row] * exact_b[row][axis] for row in range(len(basis)))
            * (
                2 * exact_d[axis]
                - sum(total[row] * exact_b[row][axis] for row in range(len(basis)))
            )
            for axis in range(3)
        )
        return (difference > 0) - (difference < 0)

    return compare


def _nearest_image(displacement, basis, q, r, condition):
    """Search one QR sphere using periodic rows and their reduced factorization.

    Base coefficients translate the search near zero without changing the
    original-input objective used to decide the winning integer image.
    """
    k = len(basis)
    coefficients = np.linalg.solve(r, q.T @ displacement)
    if not np.all(np.isfinite(coefficients)) or np.any(
        np.abs(coefficients) > _MAX_IMAGE
    ):
        raise ValueError('periodic image coefficients exceed the 2**45 geometry limit')
    base = np.round(coefficients)
    shifted = displacement - base @ basis
    projected = q.T @ shifted
    if not np.all(np.isfinite(shifted)) or not np.all(np.isfinite(projected)):
        raise ValueError('minimum-image arithmetic produced nonfinite coordinates')

    # Nearest-plane initialization avoids a huge sphere from unreduced tilts.
    babai = np.zeros(k, dtype=np.float64)
    for level in range(k - 1, -1, -1):
        babai[level] = np.round(
            (projected[level] - r[level, level + 1 :] @ babai[level + 1 :])
            / r[level, level]
        )
    if not np.all(np.isfinite(babai)):
        raise ValueError('minimum-image nearest-plane arithmetic is nonfinite')
    compare = _image_comparator(displacement, basis)
    best_image = None
    best_parallel = np.inf
    for seed in (np.zeros(k), babai):
        image = tuple(int(value) for value in base + seed)
        if any(abs(value) > _MAX_IMAGE for value in image):
            raise ValueError(
                'periodic image coefficients exceed the 2**45 geometry limit'
            )
        parallel = projected - r @ seed
        difference = -1 if best_image is None else compare(image, best_image)
        if difference < 0 or (difference == 0 and image < best_image):
            best_image = image
            best_parallel = float(parallel @ parallel)
    scale = max(
        float(np.linalg.norm(displacement)),
        float(np.linalg.norm(base @ basis)),
        float(np.linalg.norm(basis))
        * (1.0 + float(np.linalg.norm(base)) + float(np.linalg.norm(babai))),
        float(np.sqrt(best_parallel)),
    )
    # QR is backward stable, but a periodic subspace may be sensitive by cond(B).
    # The unprojected displacement scale is essential when a large perpendicular
    # component nearly cancels in Q.T @ d. Inside the incumbent sphere,
    # ||m|| <= ||R^-1|| * (||projected|| + radius); hence the condition factor
    # also bounds R@m rounding for candidate coefficients, not only the seeds.
    # The budget is outward-only and is never a final comparison tolerance.
    padding = _ROUNDING_PAD * condition * scale
    if not np.isfinite(best_parallel) or not np.isfinite(padding):
        raise ValueError('minimum-image norm arithmetic is nonfinite')
    if np.sqrt(best_parallel) + padding > _MAX_RADIUS:
        raise ValueError('minimum-image sphere arithmetic exceeds the safe scale')

    trial = np.zeros(k, dtype=np.float64)
    nodes = 0

    def visit(level, partial):
        """Back-substitute upper-triangular R, fixing high-index coefficients first."""
        nonlocal nodes, best_image, best_parallel
        radius = np.sqrt(best_parallel) + padding
        available = radius * radius - partial
        if available < 0:
            return
        offset = float(r[level, level + 1 :] @ trial[level + 1 :])
        center = (projected[level] - offset) / r[level, level]
        extent = np.sqrt(available) / abs(r[level, level])
        endpoint_pad = _ROUNDING_PAD * max(1.0, abs(center), extent)
        low = int(np.ceil(center - extent - endpoint_pad))
        high = int(np.floor(center + extent + endpoint_pad))
        if low + base[level] < -_MAX_IMAGE or high + base[level] > _MAX_IMAGE:
            raise ValueError(
                'periodic image coefficients exceed the 2**45 geometry limit'
            )
        for integer in _integers_nearest_first(low, high, center):
            nodes += 1
            if nodes > _MAX_SEARCH_NODES:
                raise ValueError(
                    'minimum-image search work limit exceeded (50000 nodes)'
                )
            trial[level] = integer
            error = projected[level] - offset - r[level, level] * integer
            next_partial = partial + error * error
            if next_partial > (np.sqrt(best_parallel) + padding) ** 2:
                continue
            if level:
                visit(level - 1, next_partial)
            else:
                image = tuple(int(value) for value in base + trial)
                difference = compare(image, best_image)
                if difference < 0 or (difference == 0 and image < best_image):
                    best_image = image
                    best_parallel = next_partial

    visit(k - 1, 0.0)
    return displacement - np.asarray(best_image, dtype=np.float64) @ basis


def minimum_image(displacements, cell):
    """Return exact shortest periodic images, preserving leading array dimensions.

    Orthogonal images use ``d[..., i] -= L[i] * np.round(d[..., i] / L[i])``.
    Skew images use the complete finite sphere described in this module's docs;
    resource or conditioning limits raise instead of returning an approximation.
    Input arrays are never modified. Unknown PBC is an error even for empty input.
    Conditioning is checked on periodic rows only; with no periodic rows the
    operation is an identity copy and does not need a numerically usable basis.
    """
    _cell(cell, periodic=True)
    result = _array(displacements, 'displacements')
    mask = np.asarray(cell.pbc, dtype=bool)
    if not np.any(mask):
        return result
    if cell.is_orthogonal:
        lengths = cell.lengths
        _condition(np.diag(lengths[mask]))
        with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
            for axis in np.flatnonzero(mask):
                ratios = result[..., axis] / lengths[axis]
                if not np.all(np.isfinite(ratios)) or np.any(
                    np.abs(ratios) > _MAX_IMAGE
                ):
                    raise ValueError(
                        'periodic image coefficients exceed the 2**45 geometry limit'
                    )
                result[..., axis] -= lengths[axis] * np.round(ratios)
        return _finite_result(result)
    basis = cell.matrix[mask]
    condition = _condition(basis)
    q, r = np.linalg.qr(basis.T, mode='reduced')
    flat = result.reshape(-1, 3)
    for index in range(len(flat)):
        flat[index] = _nearest_image(flat[index], basis, q, r, condition)
    return _finite_result(result)


def unique_image_radius(cell):
    """Return half the shortest nonzero periodic lattice vector (inf if none periodic).

    Below this radius every atom has at most one periodic image of any other
    atom, so a nearest-image distance list misses no pair: two images both
    closer than r differ by a lattice vector shorter than 2r. Analyses that
    count pairs up to a cutoff (RDF) are complete only for cutoff <= this value.

    Orthogonal cells give exactly ``min(L[i] / 2)`` over periodic axes. Skew
    cells use an exact Fincke-Pohst enumeration of integer combinations of the
    periodic rows inside the sphere of the shortest basis row (Cholesky of the
    Gram matrix), not the conservative plane-spacing bound, which would reject
    valid cutoffs in tilted cells. The same condition and node limits as
    minimum_image apply and raise instead of approximating.
    """
    _cell(cell, periodic=True)
    mask = np.asarray(cell.pbc, dtype=bool)
    if not np.any(mask):
        return float('inf')
    if cell.is_orthogonal:
        return float(np.min(cell.lengths[mask])) / 2.0
    basis = cell.matrix[mask]
    _condition(basis)
    gram = basis @ basis.T
    upper = np.linalg.cholesky(gram).T  # gram = upper.T @ upper
    best = float(np.min(np.diag(gram)))  # a basis row is an upper bound
    # Outward padding only admits extra candidates; each is scored exactly below.
    bound = best * (1.0 + 1.0e-9)
    size = len(basis)
    coeffs = [0] * size
    visited = 0

    def search(level, remaining):
        """Enumerate coefficient level `level` given the higher levels already fixed."""
        nonlocal best, visited
        visited += 1
        if visited > _MAX_SEARCH_NODES:
            raise ValueError('shortest-vector search exceeds the geometry node limit')
        diag = upper[level, level]
        center = (
            -sum(upper[level, j] * coeffs[j] for j in range(level + 1, size)) / diag
        )
        spread = np.sqrt(max(remaining, 0.0)) / diag
        for value in range(
            int(np.ceil(center - spread)), int(np.floor(center + spread)) + 1
        ):
            coeffs[level] = value
            partial = upper[level, level] * value + sum(
                upper[level, j] * coeffs[j] for j in range(level + 1, size)
            )
            rest = remaining - partial * partial
            if rest < -bound * 1.0e-9:
                continue
            if level == 0:
                if any(coeffs):
                    vector = np.asarray(coeffs, dtype=np.float64) @ basis
                    best = min(best, float(vector @ vector))
            else:
                search(level - 1, rest)
        coeffs[level] = 0

    search(size - 1, bound)
    return float(np.sqrt(best)) / 2.0


def unwrap_step(previous_wrapped, current_wrapped, previous_unwrapped, cell):
    """Advance a constant-cell image walk using the exact minimum-image step.

    All three arrays must have identical shapes. Correct reconstruction requires
    that each physical step lie strictly inside the periodic Voronoi cell; wrapped
    samples alone cannot diagnose aliasing. Atom-ID alignment is the caller's job.
    Only one cell is supplied, so detecting origin/matrix/PBC changes between
    frames is also the caller's job; no affine cell-motion correction is inferred.
    """
    _cell(cell, periodic=True)
    previous = _array(previous_wrapped, 'previous_wrapped')
    current = _array(current_wrapped, 'current_wrapped')
    unwrapped = _array(previous_unwrapped, 'previous_unwrapped')
    if previous.shape != current.shape or previous.shape != unwrapped.shape:
        raise ValueError('unwrap_step requires identical coordinate array shapes')
    with np.errstate(over='ignore', invalid='ignore'):
        delta = current - previous
        result = unwrapped + minimum_image(delta, cell)
    return _finite_result(result)
