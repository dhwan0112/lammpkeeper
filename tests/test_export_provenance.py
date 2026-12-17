import contextlib
import io
import os
import tempfile
import warnings
from pathlib import Path

import _util

FIXTURE_IN = os.path.join(
    _util.REPO_ROOT, 'tests', 'fixtures', 'ace_examples', 'regular_MD', 'run_md.lammps'
)


def _run(shell, command):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            shell.onecmd(command)
    return out.getvalue()


def _session(with_input=True):
    from lammps_post.shell import LammpsPostShell

    shell = LammpsPostShell()
    shell.noninteractive = True
    if with_input:
        _run(shell, f'load input {FIXTURE_IN}')
    _run(shell, f'load dump {_util.FIXTURE}')
    return shell


def _header(path, prefix):
    lines = Path(path).read_text(encoding='utf-8').splitlines()
    return [line[len(prefix) :] for line in lines if line.startswith(prefix)]


def test_csv_records_version_sources_species_surface_and_threshold():
    _util.require_numpy()
    if not _util.have_module('pandas'):
        _util.skip('pandas is not installed')
    from lammpkeeper import VERSION

    shell = _session()
    _run(shell, 'set surface_z 12.5')
    _run(shell, 'analyze spin')
    with tempfile.TemporaryDirectory(prefix='lk-prov-') as temp:
        shell.state.output_dir = temp
        csv = Path(temp) / 'spin.csv'
        _run(shell, f'export csv spin {csv}')
        header = _header(csv, '# ')
    assert f'lammpkeeper: {VERSION}' in header, header
    assert 'result: spin' in header, header
    sources = [line for line in header if line.startswith('sources: ')]
    assert sources and f'input={FIXTURE_IN}' in sources[0], header
    assert f'dump={_util.FIXTURE}' in sources[0], header
    assert any(
        line.startswith('species: ') and line.endswith('(metadata)') for line in header
    ), header
    assert 'surface_z: 12.5 Å (manual)' in header, header
    assert f'q_threshold: {shell.state.q_threshold:g} e' in header, header
    assert any(line.startswith('time_basis: ') for line in header), header


def test_automatic_surface_is_labelled_auto():
    _util.require_numpy()
    shell = _session()
    assert shell.state.surface_z is not None and not shell.state.surface_z_manual
    lines = shell._provenance_lines('spin')
    assert f'surface_z: {shell.state.surface_z:g} Å (auto)' in lines, lines


def test_prefix_export_names_the_cache_key_it_used():
    _util.require_numpy()
    if not _util.have_module('pandas'):
        _util.skip('pandas is not installed')
    import numpy as np

    shell = _session(with_input=False)
    shell.state.cache['msd_O'] = {
        'time': np.array([0.0, 1.0]),
        'msd': np.array([0.0, 2.0]),
    }
    with tempfile.TemporaryDirectory(prefix='lk-prov-') as temp:
        shell.state.output_dir = temp
        csv = Path(temp) / 'msd.csv'
        _run(shell, f'export csv msd {csv}')
        assert 'result: msd_O' in _header(csv, '# ')
        tex = Path(temp) / 'msd.tex'
        _run(shell, f'export latex msd_O {tex}')
        assert 'result: msd_O' in _header(tex, '% ')


def test_summary_marks_the_timestep_source_and_lists_provenance():
    _util.require_numpy()
    guessed = _session(with_input=False)
    explicit = _session()
    with tempfile.TemporaryDirectory(prefix='lk-prov-') as temp:
        texts = []
        for shell in (guessed, explicit):
            shell.state.output_dir = temp
            path = Path(temp) / 'summary.txt'
            _run(shell, f'export summary {path}')
            texts.append(path.read_text(encoding='utf-8'))
    assert 'fs [guessed]' in texts[0], texts[0]
    assert 'fs [explicit]' in texts[1], texts[1]
    for text in texts:
        assert 'Provenance:\n  lammpkeeper: ' in text, text
        assert f'dump={_util.FIXTURE}' in text, text
