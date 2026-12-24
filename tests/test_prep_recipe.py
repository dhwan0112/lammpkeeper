import contextlib
import io
import json
import subprocess
import sys
from unittest.mock import patch

import _util
import test_templates_registry as made_up

from lammpkeeper import forcefields
from lammpkeeper.prep import (
    RecipeError,
    UnsupportedForceField,
    get_recipe,
    recipe_names,
)
from lammpkeeper.prep import recipe as recipe_module

DOMAIN = 'lammpkeeper.domains.fe_oxidation'
MOVED = {
    'builders': (
        'BuildResult',
        'HAS_ASE',
        'build_all',
        'build_fe_slab',
        'compute_regions',
        'place_o2',
    ),
    'state': (
        'ACE_ELEMENTS',
        'FF_PRESETS',
        'PreState',
        'WALL_CUTOFF',
        'entry_of',
        'family_of',
    ),
    'writers': (
        'filenames_for_family',
        'get_filenames',
        'write_all',
        'write_data_file',
        'write_input_script',
        'write_regions_inc',
        'write_run_script',
        'write_xyz',
    ),
    'templates': (
        'check_boundary',
        'render_input_script',
        'render_run_script',
        'RESTART_INTERVAL_PS',
    ),
}


def _entry(data):
    return forcefields.load_text(json.dumps(data), 'made-up.json')


def test_legacy_modules_are_the_moved_modules():
    import importlib

    for name, attributes in MOVED.items():
        legacy = importlib.import_module(f'lammps_pre.{name}')
        moved = importlib.import_module(f'{DOMAIN}.prep_{name}')
        assert legacy is moved, name
        for attribute in attributes:
            assert hasattr(legacy, attribute), (name, attribute)
    from lammps_pre import state, templates

    assert state.PreState is importlib.import_module(f'{DOMAIN}.prep_state').PreState
    assert templates.check_boundary('p p f') == 'p p f'


def test_legacy_import_forms_in_both_orders():
    forms = (
        'from lammps_pre.builders import build_all, place_o2, HAS_ASE, np\n'
        'from lammps_pre.state import PreState, FF_PRESETS, WALL_CUTOFF\n'
        'from lammps_pre.templates import render_input_script, check_boundary\n'
        'from lammps_pre.writers import write_all, get_filenames\n'
        'import lammps_pre.builders as b, lammps_pre.state as s\n'
        f'import {DOMAIN}.prep_builders as pb\n'
        'assert b is pb and s.PreState is PreState and b.np.random is np.random\n'
    )
    domain_first = (
        f'import {DOMAIN}.prep_templates\nimport {DOMAIN}.prep_recipe\n' + forms
    )
    for code in (forms, domain_first):
        out = subprocess.run(
            [
                sys.executable,
                '-I',
                '-c',
                f'import sys; sys.path.insert(0, {_util.REPO_ROOT!r})\n' + code,
            ],
            capture_output=True,
            text=True,
        )
        assert out.returncode == 0, out.stderr


def test_monkeypatch_points_reach_the_moved_code():
    _util.require_numpy()
    from lammps_pre import builders

    moved = sys.modules[f'{DOMAIN}.prep_builders']
    with patch.object(builders, 'HAS_ASE', False):
        assert moved.HAS_ASE is False
    assert moved.HAS_ASE is builders.HAS_ASE
    assert builders.np.random is moved.np.random
    sentinel = object()
    with patch.object(builders.np.random, 'default_rng', return_value=sentinel):
        assert moved.np.random.default_rng(1) is sentinel


def test_recipe_registry_by_name():
    assert recipe_names() == ['fe_oxidation', 'generic_md']
    recipe = get_recipe('fe_oxidation')
    assert get_recipe('Fe_Oxidation') is recipe
    assert recipe.name == 'fe_oxidation'
    assert recipe.families == ('ace', 'reaxff')
    try:
        get_recipe('nosuch')
    except RecipeError as exc:
        assert 'nosuch' in str(exc) and 'fe_oxidation' in str(exc)
    else:
        raise AssertionError('unknown recipe accepted')
    try:
        recipe_module.register(type('Other', (), {'name': 'fe_oxidation'})())
    except RecipeError as exc:
        assert 'already registered' in str(exc)
    else:
        raise AssertionError('duplicate registration accepted')
    assert recipe_module.register(recipe) is recipe


def test_unsupported_families_raise_loudly():
    recipe = get_recipe('fe_oxidation')
    reax = made_up._reaxff_like(made_up.REAX_TYPES)
    for family in ('generic', 'hdnnp'):
        entry = _entry(dict(reax, family=family))
        for call in (
            lambda e=entry: recipe.check_forcefield(e),
            lambda e=entry: recipe.filenames(e),
            lambda e=entry: recipe.build(recipe.parameters(), e),
        ):
            try:
                call()
            except UnsupportedForceField as exc:
                assert family in str(exc) and 'fe_oxidation' in str(exc)
                assert isinstance(exc, RecipeError) and isinstance(exc, ValueError)
            else:
                raise AssertionError(family)
    recipe.check_forcefield(forcefields.get('ace'))
    recipe.check_forcefield(forcefields.get('reaxff2015'))


def test_parameters_accept_state_fields_only():
    recipe = get_recipe('fe_oxidation')
    params = recipe.parameters(
        {'nx': 4, 'ny': 4, 'nz': 8, 'n_o2': 2, 'temperature': 500}
    )
    assert (params.nx, params.n_o2, params.temperature) == (4, 2, 500)
    for bad in ('forcefield', 'build_result', '_ff_entry', 'bogus'):
        try:
            recipe.parameters({bad: 1})
        except RecipeError as exc:
            assert repr(bad) in str(exc)
        else:
            raise AssertionError(bad)


def test_recipe_output_equals_the_legacy_state_path():
    _util.require_numpy()
    from lammps_pre.builders import build_all
    from lammps_pre.state import PreState
    from lammps_pre.templates import render_input_script, render_run_script
    from lammps_pre.writers import get_filenames

    recipe = get_recipe('fe_oxidation')
    config = {'nx': 4, 'ny': 4, 'nz': 8, 'n_o2': 4}
    for name, key in (
        ('ace', 'ace'),
        ('reaxff2010', 'reaxff2010'),
        ('reaxff2015', 'reaxff2015'),
    ):
        ff = forcefields.get(name)
        params = recipe.parameters(config)
        with contextlib.redirect_stdout(io.StringIO()):
            build = recipe.build(params, ff)
        assert params.forcefield == key
        assert params.ff_entry is not None and params.ff['label'] == ff.label
        legacy = PreState()
        legacy.set_ff(key)
        for field, value in config.items():
            setattr(legacy, field, value)
        with contextlib.redirect_stdout(io.StringIO()):
            legacy_build = build_all(legacy)
        assert recipe.filenames(ff) == get_filenames(legacy)
        assert recipe.render_input(build, params, ff) == render_input_script(
            legacy_build, legacy
        )
        assert recipe.render_run_script(build, params, ff) == render_run_script(
            legacy_build, legacy
        )


def test_recipe_accepts_a_user_entry_of_a_supported_family():
    _util.require_numpy()
    recipe = get_recipe('fe_oxidation')
    ff = _entry(made_up._reaxff_like(made_up.REAX_TYPES))
    params = recipe.parameters({'nx': 4, 'ny': 4, 'nz': 8, 'n_o2': 2})
    with contextlib.redirect_stdout(io.StringIO()):
        build = recipe.build(params, ff)
    text = recipe.render_input(build, params, ff)
    assert 'pair_coeff      * * ${ffield} P Q' in text
    assert recipe.filenames(ff)['data'] == 'lammps.data'
    assert params.ff_entry is ff
