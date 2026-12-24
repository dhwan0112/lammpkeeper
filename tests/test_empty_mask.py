import contextlib
import io
import tempfile
from pathlib import Path

import _util

_util.require_numpy()
import numpy as np

from lammps_post.analysis import (
    analyze_charge_evolution,
    analyze_penetration,
    compute_oar,
    compute_or,
)
from lammps_post.shell import LammpsPostShell

COLUMNS = {'type': 0, 'q': 1, 'z': 2}


def _frames():
    box = np.array([[0, 10]] * 3, dtype=float)
    full = {
        'timestep': 0,
        'box': box,
        'atoms': np.array([[1, 0.9, 1.0], [1, 0.1, 6.0], [2, -0.5, 2.0]]),
    }
    no_fe = {
        'timestep': 10,
        'box': box,
        'atoms': np.array([[2, -0.5, 2.0], [2, -0.4, 7.0]]),
    }
    no_o = {
        'timestep': 20,
        'box': box,
        'atoms': np.array([[1, 0.9, 1.0], [1, 0.1, 6.0]]),
    }
    return [full, no_fe, no_o]


def _check_mask(result, expected):
    assert result['empty'].dtype == bool
    assert result['empty'].tolist() == expected, result['empty'].tolist()
    assert len(result['empty']) == len(result['time'])


def test_charge_evolution_reports_empty_frames_and_keeps_values():
    got = analyze_charge_evolution(_frames(), COLUMNS)
    _check_mask(got, [False, True, False])
    assert got['avg'].tolist() == [0.5, 0.0, 0.5]
    assert got['n_total_fe'].tolist() == [2, 0, 2]
    assert got['frac_oxidized'].tolist() == [0.5, 0.0, 0.5]


def test_charge_evolution_region_selection_marks_empty():
    got = analyze_charge_evolution(_frames(), COLUMNS, z_range=(5.0, 9.0))
    _check_mask(got, [False, True, False])


def test_oxidation_rate_reports_empty_frames():
    got = compute_or(_frames(), COLUMNS)
    _check_mask(got, [False, True, False])
    assert got['or'].tolist() == [0.5, 0.0, 0.5]


def test_oar_reports_empty_frames_and_keeps_zero():
    got = compute_oar(_frames(), COLUMNS, z_surf=5.0, o_type=2)
    _check_mask(got, [False, False, True])
    assert got['oar'].tolist() == [1.0, 0.5, 0.0]
    assert got['n_total'].tolist() == [1, 2, 0]


def test_penetration_reports_empty_frames_and_keeps_nan():
    got = analyze_penetration(_frames(), COLUMNS, surface_z=5.0, o_type=2)
    _check_mask(got, [False, False, True])
    assert got['o_min_z'][:2].tolist() == [2.0, 2.0]
    assert np.isnan(got['o_min_z'][2])
    assert got['n_total_o'].tolist() == [1, 2, 0]


def test_mask_is_all_false_without_empty_selections():
    frames = _frames()[:1]
    for got in (
        analyze_charge_evolution(frames, COLUMNS),
        compute_or(frames, COLUMNS),
        compute_oar(frames, COLUMNS, z_surf=5.0, o_type=2),
        analyze_penetration(frames, COLUMNS, surface_z=5.0, o_type=2),
    ):
        _check_mask(got, [False])


def test_exports_do_not_gain_an_empty_column_or_summary_line():
    frames = _frames()
    shell = LammpsPostShell()
    results = {
        'charge': analyze_charge_evolution(frames, COLUMNS),
        'or': compute_or(frames, COLUMNS),
        'oar': compute_oar(frames, COLUMNS, z_surf=5.0, o_type=2),
        'penetration': analyze_penetration(frames, COLUMNS, surface_z=5.0, o_type=2),
    }
    for name, data in results.items():
        columns = shell._export_columns(name, data)
        assert 'empty' not in columns, name
        assert all(v.dtype != bool for v in columns.values()), name
    with tempfile.TemporaryDirectory(prefix='lk-empty-') as temp:
        shell.state.output_dir = temp
        shell.state.cache.update(results)
        summary = Path(temp) / 'summary.txt'
        with contextlib.redirect_stdout(io.StringIO()):
            shell._export_summary(str(summary))
        assert 'empty' not in summary.read_text(encoding='utf-8')
