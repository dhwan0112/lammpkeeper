import contextlib
import hashlib
import io
import json
import os
import shlex
import tempfile
import warnings
from unittest.mock import patch

import _util
import test_templates_registry as made_up

from lammpkeeper.prep import manifest as manifest_module
from lammpkeeper.prep.manifest import MANIFEST_NAME
from lammps_pre.cli import main
from lammps_pre.shell import LammpsPreShell

SLAB = ['--slab', '4x4x8', '--o2', '4']
FIVE_FILES = {
    'ace': {
        'ace_oxidation.in',
        'lammps_ace.data',
        'regions_ace.inc',
        'run.sh',
        'structure.xyz',
    },
    'reaxff2010': {
        'reaxff_oxidation.in',
        'lammps.data',
        'regions.inc',
        'run.sh',
        'structure.xyz',
    },
}
FORBIDDEN_KEYS = {
    'units',
    'unit',
    'unit_system',
    'boundary',
    'pair_style',
    'pair_coeff',
    'timestep',
    'timestep_fs',
    'dt',
    'atom_style',
}


def _run(argv):
    out = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


def _write_ff(directory, entry):
    path = os.path.join(directory, 'ff.json')
    with open(path, 'w', encoding='utf-8') as handle:
        json.dump(entry, handle)
    return path


def _load_json(path):
    with open(path, 'r', encoding='utf-8') as handle:
        return json.load(handle)


def _keys(value, found=None):
    found = set() if found is None else found
    if isinstance(value, dict):
        for key, item in value.items():
            found.add(key)
            _keys(item, found)
    elif isinstance(value, list):
        for item in value:
            _keys(item, found)
    return found


def _sha(path):
    with open(path, 'rb') as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _post_shell():
    from lammps_post.shell import LammpsPostShell
    from lammps_post.state import SessionState

    shell = LammpsPostShell.__new__(LammpsPostShell)
    shell.state = SessionState()
    shell.noninteractive = True
    return shell


def _post_load(shell, path):
    with contextlib.redirect_stdout(io.StringIO()):
        return shell.do_load(f'manifest {shlex.quote(str(path))}')


def test_default_output_has_no_manifest():
    _util.require_numpy()
    for preset, names in FIVE_FILES.items():
        with tempfile.TemporaryDirectory() as tmp:
            code, text = _run(['--ff', preset] + SLAB + ['--write', tmp])
            assert code == 0, text
            assert set(os.listdir(tmp)) == names, preset


def test_flag_adds_only_the_manifest():
    _util.require_numpy()
    for preset, names in FIVE_FILES.items():
        with tempfile.TemporaryDirectory() as tmp:
            code, text = _run(['--ff', preset] + SLAB + ['--manifest', '--write', tmp])
            assert code == 0, text
            assert set(os.listdir(tmp)) == names | {MANIFEST_NAME}, preset


def test_manifest_content_follows_the_schema():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        code, text = _run(['--ff', 'ace'] + SLAB + ['--manifest', '--write', tmp])
        assert code == 0, text
        data = _load_json(os.path.join(tmp, MANIFEST_NAME))
        assert set(data) == {
            'schema_version',
            'species_groups',
            'domain',
            'system',
            'provenance',
        }
        assert data['schema_version'] == 1
        assert data['species_groups'] == {'Fe': [1, 2]}
        assert data['domain'] == 'fe_oxidation'
        system = data['system']
        assert system['recipe'] == 'fe_oxidation'
        assert system['seed'] == 42
        assert system['builder'].endswith('bcc100')
        assert system['parameters']['nx'] == 4 and system['parameters']['n_o2'] == 4
        (placement,) = system['placement']
        assert placement['species'] == 'O2' and placement['count'] == 4
        assert placement['min_distance'] == 3.0 and placement['seed'] == 42
        assert placement['orientation'] == 'random'
        assert placement['template'] == {
            'kind': 'diatomic',
            'labels': ['O', 'O'],
            'bond': 1.21,
        }
        provenance = data['provenance']
        assert provenance['lkpr_version']
        assert 'lkpr_commit' in provenance and 'lkpr_tree_dirty' in provenance
        assert provenance['seeds'] == {'structure': 42, 'velocity': 12345}
        from lammpkeeper.forcefields import builtin_registry

        entry = builtin_registry().get('ace')
        assert provenance['forcefield'] == {
            'name': 'ace_feo',
            'family': 'ace',
            'sha256': entry.sha256(),
        }
        hashes = provenance['file_hashes']
        assert set(hashes) == FIVE_FILES['ace']
        for name, digest in hashes.items():
            assert digest == _sha(os.path.join(tmp, name)), name
        assert not (_keys(data) & FORBIDDEN_KEYS), _keys(data) & FORBIDDEN_KEYS
        for value in ('metal', 'p p f', 'pace product'):
            assert value not in json.dumps(data)


def test_placement_record_matches_the_request_that_was_placed():
    _util.require_numpy()
    from lammpkeeper.domains.fe_oxidation import prep_builders

    seen = []
    real = prep_builders.place_molecules

    def spy(request, box, existing=None):
        seen.append(request)
        return real(request, box, existing)

    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(prep_builders, 'place_molecules', spy):
            code, text = _run(
                ['--ff', 'reaxff2010'] + SLAB + ['--manifest', '--write', tmp]
            )
        assert code == 0, text
        (placement,) = _load_json(os.path.join(tmp, MANIFEST_NAME))['system'][
            'placement'
        ]
    (request,) = seen
    assert placement['region'] == [list(axis) for axis in request.region]
    assert placement['count'] == request.count
    assert placement['seed'] == request.seed
    assert placement['min_distance'] == request.min_distance


def test_reaxff_manifest_has_no_groups():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        code, text = _run(
            ['--ff', 'reaxff2015'] + SLAB + ['--manifest', '--write', tmp]
        )
        assert code == 0, text
        data = _load_json(os.path.join(tmp, MANIFEST_NAME))
        assert data['species_groups'] == {}
        assert set(data['provenance']['file_hashes']) == {
            'reaxff_oxidation.in',
            'lammps.data',
            'regions.inc',
            'run.sh',
            'structure.xyz',
        }


def test_made_up_force_field_groups_reach_the_manifest():
    _util.require_numpy()
    entry = made_up._ace_like(made_up.ACE_TYPES)
    with tempfile.TemporaryDirectory() as tmp:
        ff_path = _write_ff(tmp, entry)
        out = os.path.join(tmp, 'out')
        code, text = _run(
            ['--ff-file', ff_path, '--ff', 'ab_ace']
            + SLAB
            + ['--manifest', '--write', out]
        )
        assert code == 0, text
        data = _load_json(os.path.join(out, MANIFEST_NAME))
        assert data['species_groups'] == {'M': [1, 2]}
        assert data['provenance']['forcefield']['name'] == 'ab_ace'
        assert 'Fe' not in json.dumps(data['species_groups'])


def test_manifest_loads_in_post():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        code, text = _run(['--ff', 'ace'] + SLAB + ['--manifest', '--write', tmp])
        assert code == 0, text
        shell = _post_shell()
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            _post_load(shell, os.path.join(tmp, MANIFEST_NAME))
        loaded = shell.state.run_manifest
        assert loaded['species_groups'] == {'Fe': [1, 2]}
        assert loaded['domain'] == 'fe_oxidation'
        assert shell.state.manifest_path == os.path.realpath(
            os.path.join(tmp, MANIFEST_NAME)
        )


def test_hash_mismatch_warns_and_rejects_the_load():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        code, text = _run(['--ff', 'ace'] + SLAB + ['--manifest', '--write', tmp])
        assert code == 0, text
        with open(os.path.join(tmp, 'lammps_ace.data'), 'a', encoding='utf-8') as fh:
            fh.write('\n')
        shell = _post_shell()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            try:
                _post_load(shell, os.path.join(tmp, MANIFEST_NAME))
            except ValueError as exc:
                assert 'hash mismatch' in str(exc) and 'lammps_ace.data' in str(exc)
            else:
                raise AssertionError('a changed file must reject the manifest')
        messages = [str(w.message) for w in caught]
        assert any('hash mismatch' in m and 'lammps_ace.data' in m for m in messages), (
            messages
        )
        assert shell.state.run_manifest is None


def test_manifest_is_deterministic_apart_from_documented_fields():
    _util.require_numpy()
    docs = []
    with patch.dict(os.environ, {manifest_module.ENV_COMMIT: 'c0ffee'}):
        for _ in range(2):
            with tempfile.TemporaryDirectory() as tmp:
                code, text = _run(
                    ['--ff', 'ace'] + SLAB + ['--manifest', '--write', tmp]
                )
                assert code == 0, text
                with open(os.path.join(tmp, MANIFEST_NAME), 'rb') as handle:
                    docs.append(handle.read())
    assert docs[0] == docs[1]
    data = json.loads(docs[0])
    assert data['provenance']['lkpr_commit'] == 'c0ffee'
    assert data['provenance']['lkpr_tree_dirty'] is None
    assert 'time' not in json.dumps(data).lower()


def test_commit_is_null_outside_git():
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ)
        env.pop(manifest_module.ENV_COMMIT, None)
        with patch.dict(os.environ, env, clear=True):
            with patch.object(manifest_module, 'PACKAGE_DIR', tmp):
                assert manifest_module.source_commit() == (None, None)
            with patch.object(manifest_module, 'PACKAGE_DIR', os.path.join(tmp, 'x')):
                assert manifest_module.source_commit() == (None, None)


def test_commit_in_a_checkout_is_a_full_hash():
    env = dict(os.environ)
    env.pop(manifest_module.ENV_COMMIT, None)
    with patch.dict(os.environ, env, clear=True):
        commit, dirty = manifest_module.source_commit()
    if commit is None:
        raise _util.Skip('the package is not inside a tracked git checkout')
    assert len(commit) == 40 and set(commit) <= set('0123456789abcdef')
    assert dirty in (True, False)


def test_manifest_flag_needs_write_all_and_rejects_matrix():
    _util.require_numpy()
    code, text = _run(['--manifest', '--matrix', 'temps=300 o2=1'])
    assert code == 2 and 'cannot be combined with --matrix' in text, text
    with tempfile.TemporaryDirectory() as tmp:
        shell = LammpsPreShell()
        shell.noninteractive = True
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            for line in (
                'set ff ace',
                'set slab 4x4x8',
                'set o2 4',
                'set manifest on',
                'build',
                f'write data {shlex.quote(tmp)}',
            ):
                shell.onecmd(line)
        assert MANIFEST_NAME not in os.listdir(tmp)
        assert 'written by' in out.getvalue() and 'not written' in out.getvalue()
        with contextlib.redirect_stdout(io.StringIO()):
            shell.onecmd('set manifest maybe')
        assert shell.last_command_failed and shell.manifest is True
        with contextlib.redirect_stdout(io.StringIO()):
            shell.onecmd('set manifest off')
        assert shell.manifest is False


def test_manifest_rejects_unsafe_file_names_and_json_values():
    _util.require_numpy()
    from lammpkeeper.prep.recipe import RecipeError, get_recipe

    recipe = get_recipe('fe_oxidation')
    with tempfile.TemporaryDirectory() as tmp:
        try:
            manifest_module.build_manifest(
                recipe, None, None, None, {'data': '../x'}, tmp
            )
        except RecipeError as exc:
            assert 'plain file name' in str(exc)
        else:
            raise AssertionError('a path in the file table must be rejected')
        try:
            manifest_module.build_manifest(recipe, None, None, None, {}, tmp)
        except RecipeError as exc:
            assert 'at least one' in str(exc)
        else:
            raise AssertionError('an empty file table must be rejected')
