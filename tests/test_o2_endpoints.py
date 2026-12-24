import contextlib
import io

import _util


def _state(**overrides):
    from lammps_pre.state import PreState

    s = PreState()
    s.nx, s.ny, s.nz = 4, 4, 8
    s.n_fixed_layers, s.n_thermostat_layers = 1, 2
    s.n_o2 = 4
    for key, value in overrides.items():
        setattr(s, key, value)
    return s


def _gas_inputs(n_o2, bond, vacuum, seed):
    import numpy as np

    s = _state(n_o2=n_o2, o2_bond=bond, vacuum=vacuum, seed=seed, o2_separation=0.5)
    slab = {'cell': np.diag([40.0, 40.0, 40.0])}
    regions = {'z_wall_lower': 10.0}
    return s, slab, regions


def test_long_bond_with_thin_gas_layer_is_rejected():
    _util.require_numpy()
    from lammps_pre import builders

    s, slab, regions = _gas_inputs(n_o2=20, bond=3.0, vacuum=3.1, seed=12345)
    try:
        builders.place_o2(slab, regions, s)
    except ValueError as exc:
        assert 'lower O wall z = 10.0000 A' in str(exc), str(exc)
        assert 'O2 bond 3 A' in str(exc), str(exc)
    else:
        raise AssertionError('an O endpoint below the lower O wall was accepted')


def test_build_reports_the_rejection_instead_of_a_structure():
    _util.require_numpy()
    from lammps_pre.builders import build_all

    s = _state(n_o2=20, o2_bond=3.0, vacuum=3.1, o2_separation=0.5)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = build_all(s)
    assert result is None
    assert 'lower O wall' in out.getvalue(), out.getvalue()


def test_bonds_within_the_margin_are_never_rejected():
    _util.require_numpy()
    from lammps_pre import builders

    for seed in range(200):
        s, slab, regions = _gas_inputs(n_o2=5, bond=1.9, vacuum=3.1, seed=seed)
        positions = builders.place_o2(slab, regions, s)
        assert positions[:, 2].min() > regions['z_wall_lower']


def test_default_build_keeps_every_o_above_the_wall():
    _util.require_numpy()
    from lammps_pre.builders import build_all
    from lammps_pre.state import PreState

    s = PreState()
    with contextlib.redirect_stdout(io.StringIO()):
        result = build_all(s)
    assert result is not None
    assert len(result.o2_positions) == 2 * s.n_o2
    assert result.o2_positions[:, 2].min() > result.regions['z_wall_lower'] + 0.3
