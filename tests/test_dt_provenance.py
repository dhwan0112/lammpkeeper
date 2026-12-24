import contextlib
import io
import os
import tempfile
import warnings
from pathlib import Path

import _util

from test_species_plot_labels import _fake_backend

FIXTURE_IN = os.path.join(
    _util.REPO_ROOT, 'tests', 'fixtures', 'ace_examples', 'regular_MD', 'run_md.lammps'
)
GUESS_WORDS = ('guessed dt_fs', 'set dt', 'Load an input')


def _shell():
    from lammps_post.shell import LammpsPostShell

    shell = LammpsPostShell()
    shell.noninteractive = True
    return shell


def _run(shell, command):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            shell.onecmd(command)
    return out.getvalue()


def _dump_only_shell():
    shell = _shell()
    _run(shell, f'load dump {_util.FIXTURE}')
    return shell


def _input_shell():
    shell = _shell()
    _run(shell, f'load input {FIXTURE_IN}')
    _run(shell, f'load dump {_util.FIXTURE}')
    return shell


def test_dump_only_spin_result_records_guessed_dt_and_prints_a_line():
    _util.require_numpy()
    shell = _dump_only_shell()
    out = _run(shell, 'analyze spin')
    basis = shell.state.cache['spin']['time_basis']
    assert basis['dt_fs'] == 0.25 and basis['source'] == 'guessed', basis
    assert 'dump heuristic' in basis['note'], basis
    assert all(word in out for word in GUESS_WORDS), out


def test_explicit_input_spin_result_records_explicit_dt_without_warning():
    _util.require_numpy()
    shell = _input_shell()
    out = _run(shell, 'analyze spin')
    basis = shell.state.cache['spin']['time_basis']
    assert basis['dt_fs'] == 1.0 and basis['source'] == 'explicit', basis
    assert 'guessed dt_fs' not in out, out


def test_manual_dt_override_is_labelled_manual_and_not_a_guess():
    _util.require_numpy()
    shell = _dump_only_shell()
    _run(shell, 'set dt 1.0')
    out = _run(shell, 'analyze spin')
    basis = shell.state.cache['spin']['time_basis']
    assert basis['dt_fs'] == 1.0 and basis['source'] == 'manual', basis
    assert 'guessed dt_fs' not in out, out


def test_attached_basis_does_not_change_time_or_values():
    _util.require_numpy()
    import numpy as np
    from lammps_post.analysis import analyze_spin_evolution

    shell = _dump_only_shell()
    _run(shell, 'analyze spin')
    cached = shell.state.cache['spin']
    direct = analyze_spin_evolution(
        shell.state.dump_frames, shell.state.dump_col_idx, dt_fs=0.25
    )
    assert set(cached) - set(direct) == {'time_basis'}
    for key, value in direct.items():
        assert np.array_equal(cached[key], value), key


def test_empty_results_stay_falsy_and_unannotated():
    shell = _shell()
    state = shell.state
    assert shell._annotate_time_basis({}) == {}
    assert shell._annotate_time_basis(None) is None
    assert state.time_basis()['source'] == 'guessed'


def test_describe_time_basis_text():
    from lammps_post.analysis import describe_time_basis

    text = describe_time_basis(
        {'dt_fs': 0.25, 'source': 'guessed', 'note': 'dump heuristic'}
    )
    assert text.startswith('dt_fs=0.25 fs (guessed') and 'dump heuristic' in text, text
    text = describe_time_basis(
        {'dt_fs': 1.0, 'source': 'explicit', 'note': 'run_md.lammps'}
    )
    assert text == 'dt_fs=1 fs (explicit: run_md.lammps)', text


def test_exports_record_time_basis_like_frame_window():
    _util.require_numpy()
    import numpy as np

    shell = _shell()
    basis = {'dt_fs': 0.25, 'source': 'guessed', 'note': 'dump heuristic'}
    data = {
        'time': np.array([0.0, 0.25]),
        'msd': np.array([0.0, 1.0]),
        'time_basis': basis,
    }
    from lammps_post.analysis import describe_time_basis

    expected = f'time_basis: {describe_time_basis(basis)}'
    assert shell._export_header_lines(data) == [expected]
    assert shell._export_header_lines({'time': data['time']}) == []
    with tempfile.TemporaryDirectory(prefix='lk-dt-') as temp:
        shell.state.output_dir = temp
        shell.state.cache['msd_O'] = data
        summary = Path(temp) / 'summary.txt'
        _run(shell, f'export summary {summary}')
        assert f'  {expected}' in summary.read_text(encoding='utf-8')
        if not _util.have_module('pandas'):
            return
        csv = Path(temp) / 'msd.csv'
        _run(shell, f'export csv msd_O {csv}')
        lines = csv.read_text(encoding='utf-8').splitlines()
        assert lines[0] == f'# {expected}', lines
        assert [line for line in lines if not line.startswith('# ')][0] == 'time,msd', (
            lines
        )
        tex = Path(temp) / 'msd.tex'
        _run(shell, f'export latex msd_O {tex}')
        assert tex.read_text(encoding='utf-8').splitlines()[0] == f'% {expected}'


def test_plots_label_a_guessed_time_axis_only():
    _util.require_numpy()
    import numpy as np

    base = {'time': np.array([0.0, 1.0]), 'msd': np.array([0.0, 1.0])}
    guessed = dict(base, time_basis={'dt_fs': 0.25, 'source': 'guessed', 'note': 'x'})
    explicit = dict(base, time_basis={'dt_fs': 1.0, 'source': 'explicit', 'note': 'x'})
    with _fake_backend() as (plotting, axes, paths):
        plotting.plot_msd(guessed, 'O', 'out')
    label = axes.properties['xlabel']
    assert label.startswith('Time (ps') and 'guessed dt_fs=0.25' in label, label
    for data in (explicit, base):
        with _fake_backend() as (plotting, axes, paths):
            plotting.plot_msd(data, 'O', 'out')
        assert axes.properties['xlabel'] == 'Time (ps)'
