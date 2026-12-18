import contextlib
import io
import tempfile
import warnings
from pathlib import Path

import _util

NOTICE = 'Overwrote existing file: '


def _run(shell, command):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            shell.onecmd(command)
    return out.getvalue()


def _shell(temp):
    import numpy as np
    from lammps_post.shell import LammpsPostShell

    shell = LammpsPostShell()
    shell.noninteractive = True
    shell.state.output_dir = temp
    shell.state.cache['msd_O'] = {
        'time': np.array([0.0, 1.0]),
        'msd': np.array([0.0, 2.0]),
    }
    return shell


def _need_pandas():
    _util.require_numpy()
    _util.require(_util.have_module('pandas'), 'pandas is not installed')


def _export_twice(kind, name):
    _need_pandas()
    with tempfile.TemporaryDirectory(prefix='lk-over-') as temp:
        shell = _shell(temp)
        path = Path(temp) / name
        first = _run(shell, f'export {kind} msd_O {path}')
        second = _run(shell, f'export {kind} msd_O {path}')
        assert path.is_file()
        return first, second, str(path)


def test_csv_export_says_when_it_replaces_a_file():
    first, second, path = _export_twice('csv', 'msd.csv')
    assert NOTICE not in first, first
    assert NOTICE + path in second, second


def test_latex_export_says_when_it_replaces_a_file():
    first, second, path = _export_twice('latex', 'msd.tex')
    assert NOTICE not in first, first
    assert NOTICE + path in second, second


def test_summary_export_says_when_it_replaces_a_file():
    _util.require_numpy()
    with tempfile.TemporaryDirectory(prefix='lk-over-') as temp:
        shell = _shell(temp)
        path = str(Path(temp) / 'summary.txt')
        first = _run(shell, f'export summary {path}')
        second = _run(shell, f'export summary {path}')
    assert NOTICE not in first, first
    assert NOTICE + path in second, second


def test_plot_save_says_when_it_replaces_a_file():
    _util.require(_util.have_module('matplotlib'), 'matplotlib is not installed')
    from lammps_post import plotting

    with tempfile.TemporaryDirectory(prefix='lk-over-') as temp:
        path = str(Path(temp) / 'fig.png')
        outputs = []
        for _ in range(2):
            fig, ax = plotting.plt.subplots()
            ax.plot([0, 1], [0, 1])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                plotting._save_fig(fig, path, save_format='png')
            outputs.append(out.getvalue())
    assert NOTICE not in outputs[0], outputs[0]
    assert NOTICE + path in outputs[1], outputs[1]


def test_replaced_file_gets_the_new_content():
    _need_pandas()
    with tempfile.TemporaryDirectory(prefix='lk-over-') as temp:
        shell = _shell(temp)
        path = Path(temp) / 'msd.csv'
        path.write_text('STALE-CONTENT\n', encoding='utf-8')
        out = _run(shell, f'export csv msd_O {path}')
        text = path.read_text(encoding='utf-8')
    assert NOTICE + str(path) in out, out
    assert 'STALE-CONTENT' not in text and 'msd' in text, text
