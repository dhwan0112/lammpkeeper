import _util

A2 = {'kind': 'diatomic', 'labels': ['A', 'A'], 'bond': 1.4}
X3 = (
    ('X', (0.0, 0.0, 1.0)),
    ('X', (0.0, 0.0, -1.0)),
    ('Y', (1.5, 0.0, 0.0)),
)
REGION = ((0.0, 20.0), (0.0, 16.0), (3.0, 12.0))


def _box(pbc=(True, True, False)):
    from lammpkeeper.io.box import Box

    return Box((0.0, 0.0, 0.0), (20.0, 16.0, 15.0), pbc=pbc)


def _request(template=A2, **overrides):
    from lammpkeeper.prep import PlacementRequest

    fields = {
        'species': 'S',
        'template': template,
        'count': 12,
        'region': REGION,
        'min_distance': 2.5,
        'seed': 17,
    }
    fields.update(overrides)
    return PlacementRequest(**fields)


def _raises(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except ValueError as exc:
        return exc
    raise AssertionError('no error raised')


def test_centres_obey_min_distance_with_minimum_image_and_stay_in_region():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.prep import place_molecules

    box = _box()
    lengths = np.array([20.0, 16.0, 15.0])
    for template in (A2, X3):
        for seed in range(8):
            req = _request(template, seed=seed, count=30, min_distance=3.0)
            c = place_molecules(req, box).centres
            assert c.shape == (30, 3)
            for axis, (lo, hi) in enumerate(REGION):
                assert c[:, axis].min() >= lo and c[:, axis].max() <= hi
            for i in range(30):
                for j in range(i):
                    d = c[i] - c[j]
                    d[:2] -= lengths[:2] * np.round(d[:2] / lengths[:2])
                    assert np.linalg.norm(d) >= 3.0, (template, seed, i, j)


def test_periodic_axis_uses_minimum_image_and_open_axis_does_not():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.io.box import Box
    from lammpkeeper.prep import place_molecules

    region = ((0.0, 10.0), (0.0, 10.0), (0.0, 10.0))
    box = Box((0.0, 0.0, 0.0), (10.0, 10.0, 10.0), pbc=(True, True, True))
    open_box = Box((0.0, 0.0, 0.0), (10.0, 10.0, 10.0), pbc=(False, False, False))
    req = _request(
        A2, count=8, region=region, min_distance=3.2, max_trials_per_molecule=400
    )
    periodic = place_molecules(req, box).centres
    for i in range(len(periodic)):
        for j in range(i):
            d = periodic[i] - periodic[j]
            d -= 10.0 * np.round(d / 10.0)
            assert np.linalg.norm(d) >= 3.2
    plain = place_molecules(req, open_box).centres
    assert len(plain) == 8
    assert not np.array_equal(plain, periodic)


def test_diatomic_follows_the_documented_draw_order():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.prep import place_molecules

    n, seed = 5, 4
    req = _request(A2, count=n, seed=seed, min_distance=1e-6)
    out = place_molecules(req, _box())
    rng = np.random.default_rng(seed)
    centres = []
    for _ in range(n):
        centres.append(
            [rng.uniform(0, 20.0), rng.uniform(0, 16.0), rng.uniform(3.0, 12.0)]
        )
    expected = []
    for c in centres:
        cos_t = rng.uniform(-1.0, 1.0)
        phi = rng.uniform(0, 2 * np.pi)
        sin_t = np.sqrt(1.0 - cos_t * cos_t)
        d = np.array([sin_t * np.cos(phi), sin_t * np.sin(phi), cos_t])
        expected.append(np.array(c) + d * 1.4 / 2)
        expected.append(np.array(c) - d * 1.4 / 2)
    assert np.array_equal(out.positions, np.array(expected))
    assert out.labels == ('A', 'A') * n


def test_explicit_template_draws_a_spin_and_rotates_z_onto_the_axis():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.prep import place_molecules

    n, seed = 4, 9
    req = _request(X3, count=n, seed=seed, min_distance=1e-6)
    out = place_molecules(req, _box())
    rng = np.random.default_rng(seed)
    for _ in range(n):
        for lo, hi in REGION:
            rng.uniform(lo, hi)
    for m in range(n):
        cos_t = rng.uniform(-1.0, 1.0)
        phi = rng.uniform(0, 2 * np.pi)
        rng.uniform(0, 2 * np.pi)
        sin_t = np.sqrt(1.0 - cos_t * cos_t)
        d = np.array([sin_t * np.cos(phi), sin_t * np.sin(phi), cos_t])
        atoms = out.positions[3 * m : 3 * m + 3]
        axis = (atoms[0] - atoms[1]) / 2.0
        assert np.allclose(axis, d, atol=1e-12)
        assert np.allclose(out.centres[m], (atoms[0] + atoms[1]) / 2.0, atol=1e-12)
        side = atoms[2] - out.centres[m]
        assert abs(np.linalg.norm(side) - 1.5) < 1e-12
        assert abs(np.dot(side, d)) < 1e-12
    assert out.labels == ('X', 'X', 'Y') * n


def test_seed_reproduces_and_changes_the_result():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.prep import place_molecules

    for template in (A2, X3):
        a = place_molecules(_request(template, seed=3), _box())
        b = place_molecules(_request(template, seed=3), _box())
        c = place_molecules(_request(template, seed=4), _box())
        assert np.array_equal(a.positions, b.positions)
        assert not np.array_equal(a.positions, c.positions)


def test_fixed_orientation_keeps_the_template_and_the_same_centres():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.prep import place_molecules

    fixed = place_molecules(_request(X3, orientation='fixed'), _box())
    rand = place_molecules(_request(X3), _box())
    assert np.array_equal(fixed.centres, rand.centres)
    template = np.array([xyz for _, xyz in X3])
    for m, c in enumerate(fixed.centres):
        assert np.array_equal(fixed.positions[3 * m : 3 * m + 3], c + template)
    diatomic = place_molecules(_request(A2, orientation='fixed', count=3), _box())
    for m, c in enumerate(diatomic.centres):
        assert np.array_equal(diatomic.positions[2 * m], c + np.array([0, 0, 0.7]))
        assert np.array_equal(diatomic.positions[2 * m + 1], c - np.array([0, 0, 0.7]))


def test_failure_names_the_numbers_and_never_reduces_the_count():
    _util.require_numpy()
    from lammpkeeper.prep import PlacementError, place_molecules

    req = _request(A2, count=50, min_distance=8.0, max_trials_per_molecule=20)
    exc = _raises(place_molecules, req, _box())
    assert isinstance(exc, PlacementError)
    text = str(exc)
    assert '/50 S molecules' in text, text
    assert 'trial cap 1000' in text, text
    assert 'x[0, 20]' in text and 'z[3, 12]' in text, text
    assert 'min distance 8' in text, text


def test_invalid_requests_and_regions_raise():
    _util.require_numpy()
    from lammpkeeper.prep import PlacementError, place_molecules

    nan = float('nan')
    bad = (
        {'count': -1},
        {'count': True},
        {'count': 1.5},
        {'min_distance': 0.0},
        {'min_distance': -1.0},
        {'min_distance': nan},
        {'seed': -1},
        {'orientation': 'spin'},
        {'clearance': 0.0},
        {'max_trials_per_molecule': 0},
        {'region': ((0.0, nan), (0.0, 1.0), (0.0, 1.0))},
        {'region': ((0.0, 1.0), (2.0, 1.0), (0.0, 1.0))},
        {'template': ()},
        {'template': {'kind': 'diatomic', 'labels': ['A'], 'bond': 1.0}},
        {'template': {'kind': 'diatomic', 'labels': ['A', 'A'], 'bond': -1.0}},
        {'template': (('A', (0.0, nan, 0.0)),)},
    )
    for overrides in bad:
        exc = _raises(_request, **overrides)
        assert isinstance(exc, PlacementError), overrides
    outside = _request(A2, region=((0.0, 20.0), (0.0, 16.0), (3.0, 40.0)))
    exc = _raises(place_molecules, outside, _box())
    assert 'non-periodic' in str(exc), exc
    periodic_ok = place_molecules(
        _request(A2, region=((-5.0, 25.0), (0.0, 16.0), (3.0, 12.0))), _box()
    )
    assert len(periodic_ok.centres) == 12


def test_unresolved_pbc_and_tilted_boxes_raise():
    _util.require_numpy()
    from lammpkeeper.io.box import Box
    from lammpkeeper.prep import place_molecules

    unresolved = Box((0.0, 0.0, 0.0), (20.0, 16.0, 15.0))
    assert 'pbc' in str(_raises(place_molecules, _request(A2), unresolved))
    tilted = Box(
        (0.0, 0.0, 0.0),
        (20.0, 16.0, 15.0),
        tilt=(1.0, 0.0, 0.0),
        pbc=(True, True, False),
    )
    assert 'triclinic' in str(_raises(place_molecules, _request(A2), tilted))


def test_zero_count_returns_an_empty_placement():
    _util.require_numpy()
    from lammpkeeper.prep import place_molecules

    out = place_molecules(_request(A2, count=0), _box())
    assert out.positions.shape == (0, 3)
    assert out.centres.shape == (0, 3)
    assert out.labels == ()


def test_clearance_is_off_by_default_and_raises_when_violated():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.prep import place_molecules

    existing = np.array([[10.0, 8.0, 7.0]])
    free = place_molecules(_request(A2, count=40, min_distance=0.5), _box(), existing)
    assert len(free.positions) == 80
    near = _request(A2, count=40, min_distance=0.5, clearance=5.0)
    text = str(_raises(place_molecules, near, _box(), existing))
    assert 'clearance' in text and 'existing' in text, text
    far = np.array([[10.0, 8.0, 100.0]])
    ok = place_molecules(near, _box(), far)
    assert len(ok.positions) == 80


def test_clearance_uses_the_minimum_image_on_periodic_axes():
    _util.require_numpy()
    import numpy as np
    from lammpkeeper.io.box import Box
    from lammpkeeper.prep import place_molecules

    region = ((0.0, 0.2), (0.4, 0.6), (4.4, 4.6))
    existing = np.array([[19.9, 0.5, 4.5]])
    req = _request(A2, count=1, region=region, min_distance=0.5, clearance=1.0)
    periodic = Box((0.0, 0.0, 0.0), (20.0, 16.0, 15.0), pbc=(True, True, False))
    open_box = Box((0.0, 0.0, 0.0), (20.0, 16.0, 15.0), pbc=(False, False, False))
    assert 'clearance' in str(_raises(place_molecules, req, periodic, existing))
    assert len(place_molecules(req, open_box, existing).positions) == 2
