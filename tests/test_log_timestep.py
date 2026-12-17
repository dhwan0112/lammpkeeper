import itertools
import os
import tempfile
import warnings
from pathlib import Path

import _util

from test_dt_provenance import _run, _shell

REGULAR = os.path.join(
    _util.REPO_ROOT, 'tests', 'fixtures', 'ace_examples', 'regular_MD'
)
LOG = os.path.join(REGULAR, 'log.lammps')
INPUT = os.path.join(REGULAR, 'run_md.lammps')


def _write_log(tmp, name, units='metal', timestep='0.002', extra=''):
    lines = []
    if units is not None:
        lines.append(f'units {units}')
    if timestep is not None:
        lines.append(f'timestep {timestep}')
    lines.append('run 20')
    lines += [
        'Step Temp PotEng',
        '0 300 -10',
        '10 301 -11',
        '20 302 -12',
        'Loop time of 1 on 1 procs for 20 steps with 4 atoms',
    ]
    path = Path(tmp) / name
    path.write_text('\n'.join(lines) + '\n' + extra)
    return str(path)


def _write_input(tmp, timestep):
    path = Path(tmp) / 'in.test'
    path.write_text(f'units metal\npair_style pace\ntimestep {timestep}\n')
    return str(path)


def _load(shell, kind, path):
    return _run(shell, f'load {kind} {path}')


def _dump_shell():
    shell = _shell()
    _load(shell, 'dump', _util.FIXTURE)
    return shell


def _basis(shell):
    return shell.state.time_basis()


def _raises(call, *needles):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            call()
    except ValueError as exc:
        for needle in needles:
            assert needle in str(exc), (needle, str(exc))
        return
    raise AssertionError('expected ValueError')


def test_log_timestep_replaces_dump_heuristic_with_explicit_dt():
    _util.require_numpy()
    shell = _dump_shell()
    assert _basis(shell)['source'] == 'guessed' and shell.state.dt_fs == 0.25
    _load(shell, 'log', LOG)
    basis = _basis(shell)
    assert basis['dt_fs'] == 1.0 and basis['source'] == 'explicit', basis
    assert LOG in basis['note'] and 'units metal' in basis['note'], basis
    assert 'timestep 0.001' in basis['note'], basis
    assert shell.state.run_metadata.dt_fs.status == 'explicit'


def test_log_timestep_without_any_dump_or_input_is_explicit():
    _util.require_numpy()
    shell = _shell()
    _load(shell, 'log', LOG)
    basis = _basis(shell)
    assert basis['dt_fs'] == 1.0 and basis['source'] == 'explicit', basis


def test_real_units_log_timestep_is_taken_in_fs():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        shell = _dump_shell()
        _load(shell, 'log', _write_log(tmp, 'log.real', units='real', timestep='0.5'))
        basis = _basis(shell)
        assert basis['dt_fs'] == 0.5 and basis['source'] == 'explicit', basis


def test_conflicting_input_and_log_timesteps_reject_the_log_load():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        shell = _dump_shell()
        _load(shell, 'input', _write_input(tmp, '0.002'))
        shell.state.cache['marker'] = {'x': 1}
        before = (shell.state.dt_fs, _basis(shell))
        _raises(
            lambda: shell.do_load(f'log {LOG}'),
            'Conflicting explicit timesteps',
            LOG,
            'load matching run metadata',
        )
        assert shell.state.log_data is None and shell.state.log_path is None
        assert (shell.state.dt_fs, _basis(shell)) == before == (2.0, before[1])
        assert 'marker' in shell.state.cache


def test_conflicting_input_load_is_rejected_when_the_log_is_loaded_first():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        shell = _dump_shell()
        _load(shell, 'log', LOG)
        before = _basis(shell)
        _raises(
            lambda: shell.do_load(f'input {_write_input(tmp, "0.002")}'),
            'Conflicting explicit timesteps',
        )
        assert shell.state.input_config is None
        assert shell.state.log_data is not None
        assert _basis(shell) == before and before['dt_fs'] == 1.0


def test_equal_input_and_log_timesteps_are_accepted_in_any_order():
    _util.require_numpy()
    for order in itertools.permutations(('dump', 'log', 'input')):
        shell = _shell()
        paths = {'dump': _util.FIXTURE, 'log': LOG, 'input': INPUT}
        for kind in order:
            _load(shell, kind, paths[kind])
        basis = _basis(shell)
        assert basis['dt_fs'] == 1.0 and basis['source'] == 'explicit', (order, basis)
        assert shell.state.log_data is not None, order


def test_load_order_does_not_change_log_or_dump_result():
    _util.require_numpy()
    results = []
    for order in (('dump', 'log'), ('log', 'dump')):
        shell = _shell()
        paths = {'dump': _util.FIXTURE, 'log': LOG}
        for kind in order:
            _load(shell, kind, paths[kind])
        results.append((_basis(shell), shell.state.ff_info['dt_fs']))
    assert results[0] == results[1] and results[0][0]['dt_fs'] == 1.0, results


def test_unresolved_log_timestep_contributes_nothing_and_says_why():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        cases = {
            'variable': _write_log(tmp, 'log.var', timestep='${dt}'),
            'no units': _write_log(tmp, 'log.nounits', units=None, timestep='0.001'),
            'no timestep': _write_log(tmp, 'log.nostep', timestep=None),
        }
        for name, path in cases.items():
            shell = _dump_shell()
            out = _load(shell, 'log', path)
            basis = _basis(shell)
            assert basis['dt_fs'] == 0.25 and basis['source'] == 'guessed', (
                name,
                basis,
            )
            assert shell.state.log_data is not None, name
            assert 'not used' in out and 'dt_fs' in out, (name, out)


def test_changing_log_timestep_rejects_the_load_and_keeps_the_session():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        path = _write_log(
            tmp,
            'log.change',
            timestep='0.001',
            extra='timestep 0.002\nrun 20\nStep Temp PotEng\n0 1 1\n',
        )
        shell = _dump_shell()
        before = _basis(shell)
        _raises(lambda: shell.do_load(f'log {path}'), 'changing timestep')
        assert shell.state.log_data is None and _basis(shell) == before


def test_manual_dt_wins_over_log_timestep_in_both_orders():
    _util.require_numpy()
    shell = _dump_shell()
    _load(shell, 'log', LOG)
    _run(shell, 'set dt 0.5')
    basis = _basis(shell)
    assert basis['dt_fs'] == 0.5 and basis['source'] == 'manual', basis
    shell = _dump_shell()
    _run(shell, 'set dt 0.5')
    _load(shell, 'log', LOG)
    basis = _basis(shell)
    assert basis['dt_fs'] == 0.5 and basis['source'] == 'manual', basis


def test_unload_log_restores_guess_or_input_and_other_log_re_resolves():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        shell = _dump_shell()
        _load(shell, 'log', LOG)
        _load(shell, 'log', _write_log(tmp, 'log.two', timestep='0.002'))
        assert _basis(shell)['dt_fs'] == 2.0
        _run(shell, 'unload log')
        basis = _basis(shell)
        assert basis['dt_fs'] == 0.25 and basis['source'] == 'guessed', basis
        shell = _dump_shell()
        _load(shell, 'input', INPUT)
        _load(shell, 'log', LOG)
        _run(shell, 'unload log')
        basis = _basis(shell)
        assert basis['dt_fs'] == 1.0 and basis['source'] == 'explicit', basis
        assert LOG not in basis['note'], basis


def test_cached_time_results_do_not_survive_a_log_driven_dt_change():
    _util.require_numpy()
    shell = _dump_shell()
    _run(shell, 'analyze spin')
    assert shell.state.cache['spin']['time_basis']['dt_fs'] == 0.25
    _load(shell, 'log', LOG)
    assert 'spin' not in shell.state.cache
    _run(shell, 'analyze spin')
    basis = shell.state.cache['spin']['time_basis']
    assert basis['dt_fs'] == 1.0 and basis['source'] == 'explicit', basis
    _run(shell, 'unload log')
    assert 'spin' not in shell.state.cache
