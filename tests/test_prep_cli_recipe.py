import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile

import _prep_baseline
import _util
import test_prep_baseline
import test_templates_registry as made_up

from lammpkeeper.prep import recipe as recipe_module
from lammps_pre.cli import main
from lammps_pre.shell import LammpsPreShell

SLAB = ['--slab', '4x4x8', '--o2', '4']
CONFIG = {
    'schema_version': 1,
    'recipe': 'fe_oxidation',
    'parameters': {'nx': 4, 'ny': 4, 'nz': 8, 'n_o2': 4},
}


class DummyRecipe:
    name = 'dummy'
    families = ('ace', 'reaxff')
    supports_matrix = False

    def check_forcefield(self, ff):
        return None

    def config_parameters(self, recipe_config):
        return {}

    def apply(self, params, config):
        return params


def _write(directory, name, data):
    path = os.path.join(directory, name)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(data if isinstance(data, str) else json.dumps(data))
    return path


def _run(argv):
    out = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


def _hashes(directory, preset):
    result = {}
    for role, (name, digest) in test_prep_baseline.EXPECTED_HASHES[
        (preset, 'A')
    ].items():
        with open(os.path.join(directory, name), 'rb') as handle:
            raw = handle.read()
        result[role] = (name, hashlib.sha256(_prep_baseline.normalise(raw)).hexdigest())
    return result


def _expected(preset):
    return dict(test_prep_baseline.EXPECTED_HASHES[(preset, 'A')])


def _shell():
    shell = LammpsPreShell()
    shell.noninteractive = True
    return shell


def _cmd(shell, line):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        shell.onecmd(line)
    return shell.last_command_failed, out.getvalue()


def test_cli_output_equals_the_frozen_hashes():
    _util.require_numpy()
    for preset in ('ace', 'reaxff2010', 'reaxff2015'):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = _run(['--ff', preset] + SLAB + ['--write', tmp])
            assert code == 0, text
            assert _hashes(tmp, preset) == _expected(preset), preset


def test_python_dash_m_output_equals_the_frozen_hashes():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        out = subprocess.run(
            [sys.executable, '-m', 'lammps_pre', '--ff', 'ace']
            + SLAB
            + ['--write', tmp],
            cwd=_util.REPO_ROOT,
            capture_output=True,
            text=True,
        )
        assert out.returncode == 0, out.stderr
        assert _hashes(tmp, 'ace') == _expected('ace')


def test_alias_and_recipe_flag_give_the_same_files():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        code, text = _run(
            ['--recipe', 'fe_oxidation', '--ff', 'ACE_FEO'] + SLAB + ['--write', tmp]
        )
        assert code == 0, text
        assert _hashes(tmp, 'ace') == _expected('ace')


def test_config_file_output_equals_the_frozen_hashes():
    _util.require_numpy()
    for preset in ('ace', 'reaxff2010', 'reaxff2015'):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, 'run.json', dict(CONFIG, forcefield=preset))
            out_dir = os.path.join(tmp, 'out')
            code, text = _run(['--config', path, '--write', out_dir])
            assert code == 0, text
            assert _hashes(out_dir, preset) == _expected(preset), preset


def test_ff_file_and_ff_path_register_user_entries():
    _util.require_numpy()
    entry = made_up._reaxff_like(made_up.REAX_TYPES)
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, 'ab.json', entry)
        out_dir = os.path.join(tmp, 'out')
        code, text = _run(
            ['--ff-file', path, '--ff', 'ab_reax'] + SLAB + ['--write', out_dir]
        )
        assert code == 0, text
        with open(
            os.path.join(out_dir, 'reaxff_oxidation.in'), encoding='utf-8'
        ) as handle:
            assert 'pair_coeff      * * ${ffield} P Q' in handle.read()
        directory = os.path.join(tmp, 'dir')
        os.mkdir(directory)
        _write(directory, 'ab.json', entry)
        old = os.environ.get('LKPR_FF_PATH')
        os.environ['LKPR_FF_PATH'] = directory
        try:
            other = os.path.join(tmp, 'out2')
            code, text = _run(['--ff', 'ab_reax'] + SLAB + ['--write', other])
            assert code == 0, text
            assert os.path.exists(os.path.join(other, 'reaxff_oxidation.in'))
        finally:
            if old is None:
                del os.environ['LKPR_FF_PATH']
            else:
                os.environ['LKPR_FF_PATH'] = old
        code, text = _run(['--ff-file', path, '--ff-file', path, '--preview'])
        assert code == 0, text


def test_cli_rejects_bad_selections():
    code, text = _run(['--ff', 'nosuch', '--preview'])
    assert code == 2 and 'invalid choice' in text and 'ace_feo' in text, text
    code, text = _run(['--recipe', 'nosuch', '--preview'])
    assert code == 2 and 'unknown recipe' in text and 'fe_oxidation' in text, text
    with tempfile.TemporaryDirectory() as tmp:
        bad = _write(tmp, 'bad.json', {'schema_version': 1, 'name': 'x'})
        code, text = _run(['--ff-file', bad, '--preview'])
        assert code == 2 and bad in text, text
        generic = _write(
            tmp,
            'g.json',
            dict(made_up._reaxff_like(made_up.REAX_TYPES), family='generic'),
        )
        code, text = _run(['--ff-file', generic, '--ff', 'ab_reax', '--preview'])
        assert code == 1 and 'does not support force field' in text, text
        cfg = _write(tmp, 'c.json', CONFIG)
        for flags in (
            ['--ff', 'ace'],
            ['--temp', '300'],
            ['--o2', '4'],
            ['--slab', '4x4x8'],
            ['--surface', '100'],
            ['--boundary', 'p p f'],
            ['--seed', '3'],
            ['--matrix', 'temps=300 o2=1'],
        ):
            code, text = _run(['--config', cfg] + flags)
            assert code == 2 and 'cannot be combined' in text and flags[0] in text, text
        code, text = _run(['--config', os.path.join(tmp, 'absent.json')])
        assert code == 2 and 'cannot read config file' in text, text
        other = _write(tmp, 'o.json', dict(CONFIG, recipe='nosuch'))
        code, text = _run(['--config', other])
        assert code == 2 and 'unknown recipe' in text, text


def test_other_recipes_reject_o2_and_matrix():
    recipe_module.register(DummyRecipe())
    try:
        for flags in (['--o2', '3'], ['--matrix', 'temps=300 o2=1']):
            code, text = _run(['--recipe', 'dummy'] + flags)
            assert code == 2 and 'fe_oxidation recipe only' in text, text
        shell = _shell()
        assert _cmd(shell, 'set recipe dummy')[0] is False
        for line in ('set o2 3', 'matrix temps=300 o2=1'):
            failed, text = _cmd(shell, line)
            assert failed and 'fe_oxidation recipe only' in text, (line, text)
        with tempfile.TemporaryDirectory() as tmp:
            cfg = _write(tmp, 'd.json', {'schema_version': 1, 'recipe': 'dummy'})
            code, text = _run(['--recipe', 'fe_oxidation', '--config', cfg])
            assert code == 2 and 'does not match' in text, text
    finally:
        recipe_module._REGISTERED.pop('dummy', None)


def test_shell_set_recipe_and_show_recipe():
    shell = _shell()
    failed, text = _cmd(shell, 'show recipe')
    assert not failed and 'fe_oxidation' in text and 'reaxff2010' in text
    assert 'ace, reaxff' in text
    failed, text = _cmd(shell, 'set recipe fe_oxidation')
    assert not failed and 'Recipe: fe_oxidation' in text
    failed, text = _cmd(shell, 'set recipe nosuch')
    assert failed and 'unknown recipe' in text and shell.recipe_name == 'fe_oxidation'
    failed, text = _cmd(shell, 'set ff')
    assert not failed and 'ace_feo' in text and 'reaxff2015' in text
    failed, text = _cmd(shell, 'set ff ace_feo')
    assert not failed and 'ACE' in text and shell.state.forcefield == 'ace'
    failed, text = _cmd(shell, 'set ff nosuch')
    assert (
        failed and 'Unknown FF. Available:' in text and shell.state.forcefield == 'ace'
    )
    assert shell.complete_set('fe', 'set recipe fe', 11, 13) == ['fe_oxidation ']
    assert 'recipe ' in shell.complete_show('r', 'show r', 5, 6)


def test_shell_load_ff_registers_and_keeps_data_file_load():
    entry = made_up._reaxff_like(made_up.REAX_TYPES)
    shell = _shell()
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, 'ab.json', entry)
        failed, text = _cmd(shell, f'load ff {path}')
        assert not failed and 'ab_reax (reaxff)' in text, text
        failed, text = _cmd(shell, 'set ff ab_reax')
        assert not failed and shell.state.forcefield == 'ab_reax'
        failed, text = _cmd(shell, 'show recipe')
        assert 'ab_reax' in text and path in text
        failed, text = _cmd(shell, 'reset ff')
        assert not failed and shell.state.forcefield == 'ab_reax'
        clash = _write(tmp, 'clash.json', dict(entry, name='ace'))
        failed, text = _cmd(shell, f'load ff {clash}')
        assert failed and 'shadowing' in text and shell.ff_files == [path]
        failed, text = _cmd(shell, f"load ff {os.path.join(tmp, 'absent.json')}")
        assert failed and 'File not found' in text
        data = _write(tmp, 'x.data', '# t\n\n3 atoms\n2 atom types\n')
        failed, text = _cmd(shell, f'load {data}')
        assert not failed and 'Atoms: 3, Types: 2' in text, text


def test_shell_config_applies_on_top_and_validates():
    entry = made_up._reaxff_like(made_up.REAX_TYPES)
    shell = _shell()
    with tempfile.TemporaryDirectory() as tmp:
        _write(tmp, 'ab.json', entry)
        path = _write(
            tmp,
            'run.json',
            {
                'schema_version': 1,
                'forcefield': 'ab_reax',
                'ff_files': ['ab.json'],
                'parameters': {
                    'nx': 5,
                    'n_o2': 7,
                    'temperature': 450,
                    'surface': '110',
                },
            },
        )
        _cmd(shell, 'set vacuum 20')
        failed, text = _cmd(shell, f'config {path}')
        assert not failed, text
        state = shell.state
        assert (state.nx, state.n_o2, state.temperature, state.surface) == (
            5,
            7,
            450,
            '110',
        )
        assert state.vacuum == 20.0 and state.forcefield == 'ab_reax'
        assert shell.ff_files == [os.path.join(tmp, 'ab.json')]
        before = (state.nx, state.forcefield, tuple(shell.ff_files))
        cases = {
            'bad.json': ('{oops', 'invalid JSON'),
            'ver.json': ({'schema_version': 2}, 'schema_version'),
            'dup.json': ('{"schema_version": 1, "schema_version": 1}', 'duplicate key'),
            'key.json': ({'schema_version': 1, 'structure': {}}, 'unknown config keys'),
            'par.json': (
                {'schema_version': 1, 'parameters': {'bogus': 1}},
                "unknown parameter 'bogus'",
            ),
            'typ.json': (
                {'schema_version': 1, 'parameters': {'nx': 'x'}},
                "parameter 'nx'",
            ),
            'neg.json': (
                {'schema_version': 1, 'parameters': {'n_o2': -1}},
                'nonnegative',
            ),
            'bool.json': (
                {'schema_version': 1, 'parameters': {'nx': True}},
                "parameter 'nx'",
            ),
            'ff.json': ({'schema_version': 1, 'forcefield': 'nosuch'}, 'Unknown FF'),
            'rec.json': ({'schema_version': 1, 'recipe': 'nosuch'}, 'unknown recipe'),
        }
        for name, (data, fragment) in cases.items():
            bad = _write(tmp, name, data)
            failed, text = _cmd(shell, f'config {bad}')
            assert failed and fragment in text, (name, text)
            assert (state.nx, state.forcefield, tuple(shell.ff_files)) == before, name
        failed, text = _cmd(shell, 'config')
        assert failed and 'Usage: config <path>' in text


def test_fe_oxidation_recipe_rejects_unsupported_families_in_the_shell():
    shell = _shell()
    with tempfile.TemporaryDirectory() as tmp:
        generic = _write(
            tmp,
            'g.json',
            dict(made_up._reaxff_like(made_up.REAX_TYPES), family='hdnnp'),
        )
        assert _cmd(shell, f'load ff {generic}')[0] is False
        failed, text = _cmd(shell, 'set ff ab_reax')
        assert failed and 'does not support force field' in text
        assert shell.state.forcefield == 'reaxff2010'
        cfg = _write(
            tmp,
            'c.json',
            {'schema_version': 1, 'forcefield': 'ab_reax', 'ff_files': [generic]},
        )
        failed, text = _cmd(shell, f'config {cfg}')
        assert failed and 'does not support force field' in text
        assert shell.state.forcefield == 'reaxff2010' and shell.ff_files == [generic]
