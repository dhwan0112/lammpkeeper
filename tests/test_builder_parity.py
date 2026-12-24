import contextlib
import io
import tempfile
from pathlib import Path
from unittest.mock import patch

import _util

SIZES = ((2, 2, 8), (3, 2, 5), (4, 3, 1), (1, 1, 2), (10, 10, 12))


def _slab(size, with_ase):
    from lammps_pre import builders
    from lammps_pre.state import PreState

    s = PreState()
    s.nx, s.ny, s.nz = size
    with contextlib.redirect_stdout(io.StringIO()):
        if with_ase:
            return builders.build_fe_slab(s)
        with patch.object(builders, 'HAS_ASE', False):
            return builders.build_fe_slab(s)


def test_manual_bcc100_bottom_layers_follow_the_ase_layout():
    _util.require_numpy()
    import numpy as np

    a = 2.87
    half = a / 2
    slab = _slab((2, 2, 8), with_ase=False)
    expected_bottom = [[half, half, 0], [a + half, half, 0], [half, a + half, 0]]
    np.testing.assert_allclose(slab['positions'][:3], expected_bottom, atol=1e-12)
    np.testing.assert_allclose(slab['positions'][4], [0, 0, half], atol=1e-12)
    np.testing.assert_allclose(slab['positions'][-1], [a, a, 7 * half], atol=1e-12)
    odd = _slab((3, 2, 5), with_ase=False)
    np.testing.assert_allclose(odd['positions'][0], [0, 0, 0], atol=1e-12)
    np.testing.assert_allclose(np.diag(odd['cell']), [3 * a, 2 * a, 4 * half])
    assert slab['builder'] == 'manual bcc100 (ASE layout)'


def test_manual_and_ase_slabs_match_atom_for_atom():
    _util.require_numpy()
    from lammps_pre import builders

    _util.require(builders.HAS_ASE, 'ase not installed')
    import numpy as np

    for size in SIZES:
        ase, manual = _slab(size, True), _slab(size, False)
        np.testing.assert_allclose(
            manual['positions'], ase['positions'], rtol=0, atol=1e-12, err_msg=str(size)
        )
        np.testing.assert_allclose(manual['cell'], ase['cell'], rtol=0, atol=1e-12)
        assert np.allclose(manual['unique_z'], ase['unique_z'], rtol=0, atol=1e-12)
        assert ase['builder'].startswith('ASE ') and ase['builder'].endswith(' bcc100')


def _data_file(with_ase, forcefield):
    from lammps_pre import builders
    from lammps_pre.state import PreState
    from lammps_pre.writers import write_data_file

    s = PreState()
    s.set_ff(forcefield)
    s.nx, s.ny, s.nz = 4, 4, 8
    s.n_fixed_layers, s.n_thermostat_layers = 1, 2
    s.n_o2 = 4
    with (
        tempfile.TemporaryDirectory() as tmp,
        contextlib.redirect_stdout(io.StringIO()),
    ):
        if with_ase:
            build = builders.build_all(s)
        else:
            with patch.object(builders, 'HAS_ASE', False):
                build = builders.build_all(s)
        path = Path(tmp) / 'slab.data'
        write_data_file(build, s, path)
        return path.read_text().splitlines()


def test_written_data_files_differ_only_in_the_builder_line():
    _util.require_numpy()
    from lammps_pre import builders

    _util.require(builders.HAS_ASE, 'ase not installed')
    for forcefield in ('ace', 'reaxff2010'):
        ase, manual = _data_file(True, forcefield), _data_file(False, forcefield)
        builder_lines = [
            i for i, line in enumerate(ase) if line.startswith('# Builder:')
        ]
        assert len(builder_lines) == 1, forcefield
        index = builder_lines[0]
        assert ase[:index] + ase[index + 1 :] == manual[:index] + manual[index + 1 :]
        assert ase[index].startswith('# Builder: ASE ')
        assert manual[index].startswith('# Builder: manual bcc100 (ASE layout)')


def test_builder_line_records_seed_and_gas_parameters():
    _util.require_numpy()
    lines = _data_file(False, 'ace')
    (line,) = [line for line in lines if line.startswith('# Builder:')]
    from lammps_pre.state import PreState

    s = PreState()
    assert f'seed {s.seed}' in line, line
    assert f'O2 bond {s.o2_bond:g} A' in line, line
    assert f'separation {s.o2_separation:g} A' in line, line
    assert 'vacuum 35 A' in line, line
