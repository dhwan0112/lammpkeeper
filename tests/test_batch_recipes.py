import contextlib
import io
from unittest.mock import patch

import _util

PLOTS = {
    'charge': ('charge_evolution', 'plot_charge_evolution', True),
    'charge_z': ('charge_z_distribution', 'plot_charge_z', True),
    'oar': ('oxygen_absorption_rate', 'plot_oar', True),
    'penetration': ('o_penetration', 'plot_penetration', True),
    'penetration_trend': ('o_penetration_trend', 'plot_penetration_trend', False),
    'dissociation': ('o2_dissociation', 'plot_dissociation', True),
    'spin': ('spin_evolution', 'plot_spin', True),
}


def _shell(name):
    from lammps_post.shell import LammpsPostShell

    shell = LammpsPostShell()
    shell.noninteractive = True
    shell.state.cache[name] = {'stub': True}
    shell._ensure_cache = lambda *args, **kwargs: True
    return shell


@contextlib.contextmanager
def _recording(function_name):
    import lammps_post.shell as module
    import matplotlib.pyplot as plt

    calls = []

    def record(*args, **kwargs):
        calls.append((dict(kwargs), plt.rcParams['lines.linewidth']))

    with patch.object(module, function_name, record):
        yield calls


def _run(shell, command):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        shell.onecmd(command)
    return out.getvalue()


def test_batch_plots_save_a_recipe_with_the_values_they_used():
    _util.require_numpy()
    _util.require(_util.have_module('matplotlib'), 'matplotlib is not installed')
    for name, (key, function, has_normalize) in PLOTS.items():
        shell = _shell(name)
        shell.state.linewidth = 1.75
        with _recording(function) as calls:
            getattr(shell, '_iplot_' + name)([], _batch=True)
        assert len(calls) == 1, name
        recipe = shell.state.plot_recipes.get(key)
        assert recipe is not None, (name, shell.state.plot_recipes)
        assert recipe['lw'] == 1.75 and calls[0][1] == 1.75, (name, recipe, calls)
        assert recipe['normalize'] == shell.state.normalize, name
        if has_normalize:
            assert calls[0][0]['normalize'] == shell.state.normalize, name


def test_batch_plots_read_their_saved_recipe():
    _util.require_numpy()
    _util.require(_util.have_module('matplotlib'), 'matplotlib is not installed')
    for name, (key, function, has_normalize) in PLOTS.items():
        shell = _shell(name)
        shell.state.normalize = False
        shell.state.plot_recipes[key] = {'normalize': True, 'lw': 3.5}
        with _recording(function) as calls:
            getattr(shell, '_iplot_' + name)([], _batch=True)
        assert calls[0][1] == 3.5, (name, calls)
        if has_normalize:
            assert calls[0][0]['normalize'] is True, (name, calls)


def test_redo_finds_the_recipe_a_noninteractive_plot_saved():
    _util.require_numpy()
    _util.require(_util.have_module('matplotlib'), 'matplotlib is not installed')
    for name, (key, function, _) in PLOTS.items():
        shell = _shell(name)
        shell.state.verify_trajectory_source = lambda: None
        with _recording(function) as calls:
            _run(shell, f'plot {name}')
            out = _run(shell, f'plot redo {name}')
        assert 'No saved recipe' not in out, (name, out)
        assert len(calls) == 2, (name, calls, out)


def test_charge_z_batch_uses_the_recipe_z_focus():
    _util.require_numpy()
    _util.require(_util.have_module('matplotlib'), 'matplotlib is not installed')
    shell = _shell('charge_z')
    shell.state.plot_recipes['charge_z_distribution'] = {'z_focus': (-2.0, 9.0)}
    with _recording('plot_charge_z') as calls:
        shell._iplot_charge_z([], _batch=True)
    assert calls[0][0]['z_focus'] == (-2.0, 9.0)
    assert shell.state.plot_recipes['charge_z_distribution']['z_focus'] == (-2.0, 9.0)
