import contextlib
import copy
import io
import json
import math
import os
import re
import shlex
import stat
import tempfile
import warnings

import _util

from lammpkeeper import forcefields
from lammpkeeper.prep import RecipeError, get_recipe, recipe_names
from lammpkeeper.prep.config import load_config
from lammpkeeper.prep.recipes import generic_md
from lammps_pre.cli import main
from lammps_pre.shell import LammpsPreShell

DOCS = os.path.join(_util.REPO_ROOT, 'docs', 'examples')
ARGON_CONFIG = os.path.join(DOCS, 'argon_box.json')
ARGON_FF = os.path.join(DOCS, 'forcefields', 'lj_argon.json')
FILES = {'lammps.data', 'md.in', 'run.sh', 'structure.xyz'}
FE_O_TOKEN = re.compile(r'\b(Fe|O)\b')
CIF_TEXT = """data_test
_cell_length_a 4.0
_cell_length_b 5.0
_cell_length_c 6.0
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_name_H-M_alt 'P 1'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
A1 A 0.0 0.0 0.0
B1 B 0.5 0.5 0.5
"""
AB_ENTRY = {
    'schema_version': 1,
    'name': 'ab_lj',
    'family': 'generic',
    'label': 'AB LJ',
    'short_name': 'ab',
    'units': 'metal',
    'atom_style': 'atomic',
    'types': [
        {'type': 1, 'label': 'A', 'slot': 'P', 'mass_amu': 10.0},
        {'type': 2, 'label': 'B', 'slot': 'Q', 'mass_amu': 20.0},
    ],
    'pair_style': 'lj/cut 6.0',
    'pair_coeff': ['1 1 0.01 3.0', '2 2 0.02 3.5', '1 2 0.015 3.25'],
    'timestep_fs': 2.0,
    'thermostat_damping': {'expr': '50.0*${dt}', 'fs': 100.0},
    'cutoff_angstrom': 6.0,
}
AB_CONFIG = {
    'schema_version': 1,
    'recipe': 'generic_md',
    'forcefield': 'ab_lj',
    'ff_files': ['ab.json'],
    'structure': {'source': 'cif', 'path': 'x.cif', 'repeat': [2, 2, 2]},
    'protocol': {
        'temperature_K': 50,
        'minimize': False,
        'stages': [{'ensemble': 'nvt', 'steps': 20}, {'ensemble': 'nve', 'steps': 30}],
    },
}


def _write(directory, name, data):
    path = os.path.join(directory, name)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(data if isinstance(data, str) else json.dumps(data))
    return path


def _read(directory, name):
    with open(os.path.join(directory, name), 'r', encoding='utf-8') as handle:
        return handle.read()


def _run(argv):
    out = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


def _commands(text):
    commands = []
    pending = ''
    for raw in text.splitlines():
        line = (
            raw.split('#', 1)[0].strip()
            if not raw.lstrip().startswith('print')
            else raw.strip()
        )
        if not line:
            continue
        if line.endswith('&'):
            pending += line[:-1] + ' '
            continue
        commands.append(shlex.split(pending + line))
        pending = ''
    return commands


def _of(commands, name):
    return [c for c in commands if c[0] == name]


def _argon(tmp, extra=None, mutate=None):
    config = load_config(ARGON_CONFIG)
    with open(ARGON_CONFIG, 'r', encoding='utf-8') as handle:
        data = json.load(handle)
    data['ff_files'] = [ARGON_FF]
    if mutate is not None:
        mutate(data)
    path = _write(tmp, 'argon.json', data)
    out = os.path.join(tmp, 'out')
    code, text = _run(['--config', path, '--write', out] + (extra or []))
    assert config['recipe'] == 'generic_md'
    return code, text, out


def _ab(tmp, mutate=None, ff=None):
    _write(tmp, 'x.cif', CIF_TEXT)
    _write(tmp, 'ab.json', ff or AB_ENTRY)
    data = copy.deepcopy(AB_CONFIG)
    data['structure']['path'] = os.path.join(tmp, 'x.cif')
    if mutate is not None:
        mutate(data)
    path = _write(tmp, 'ab_run.json', data)
    out = os.path.join(tmp, 'out')
    code, text = _run(['--config', path, '--write', out])
    return code, text, out


def _fails(code, text, *needles):
    assert code != 0, text
    for needle in needles:
        assert needle in text, (needle, text)


def test_recipe_is_registered_and_generic():
    assert 'generic_md' in recipe_names()
    recipe = get_recipe('GENERIC_MD')
    assert recipe.name == 'generic_md' and recipe.domain == 'generic'
    assert recipe.uses_state is False and recipe.supports_matrix is False
    assert set(recipe.families) == {'ace', 'reaxff', 'hdnnp', 'generic'}


def test_docs_examples_load_and_match_the_adr_values():
    entry = forcefields.load_file(ARGON_FF)
    assert entry.name == 'lj_argon' and entry.units == 'metal'
    assert entry.atom_style == 'atomic' and entry.ntypes == 1
    assert entry.masses() == {1: 39.948} and entry.timestep_fs == 5.0
    assert entry.pair_style == 'lj/cut 8.5'
    assert entry.pair_coeff_lines() == ['1 1 0.0103 3.405']
    config = load_config(ARGON_CONFIG)
    assert config['recipe'] == 'generic_md' and config['forcefield'] == 'lj_argon'
    assert config['ff_files'] == [os.path.join(DOCS, 'forcefields', 'lj_argon.json')]
    assert set(config['recipe_config']) == {
        'structure',
        'placement',
        'protocol',
        'boundary',
    }
    for path in (ARGON_FF, ARGON_CONFIG):
        with open(path, 'r', encoding='utf-8') as handle:
            assert '#' not in handle.read().replace('"#', '')


def test_argon_input_and_data_are_structurally_correct():
    _util.require_numpy()
    from lammps_post.parsers import parse_input, read_data_file

    import numpy as np

    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = _argon(tmp)
        assert code == 0, text
        assert set(os.listdir(out)) == FILES
        script = os.path.join(out, 'md.in')
        config = parse_input(script)
        assert config['units'] == 'metal' and config['atom_style'] == 'atomic'
        assert config['boundary'] == ['p', 'p', 'p']
        assert config['read_data'] == 'lammps.data'
        assert config['pair_style'] == 'lj/cut 8.5'
        assert config['forcefield'] == 'generic'
        assert config['timestep'] == 0.005 and config['dt_fs'] == 5.0
        assert [r['steps'] for r in config['runs']] == [5000, 10000]
        commands = _commands(_read(out, 'md.in'))
        assert [c[1] for c in _of(commands, 'units')] == ['metal']
        (pair_style,) = _of(commands, 'pair_style')
        assert pair_style[1:] == ['lj/cut', '8.5']
        (pair_coeff,) = _of(commands, 'pair_coeff')
        assert len(pair_coeff) == 5
        assert pair_coeff[1:3] == ['1', '1']
        assert [float(v) for v in pair_coeff[3:]] == [0.0103, 3.405]
        assert [c[1:] for c in _of(commands, 'run')] == [['5000'], ['10000']]
        assert len(_of(commands, 'minimize')) == 1
        assert len(_of(commands, 'velocity')) == 1
        assert [c[2:] for c in _of(commands, 'fix')] == [
            ['all', 'nvt', 'temp', '${T}', '${T}', '${T_damp}'],
            ['all', 'nve'],
        ]
        data = read_data_file(os.path.join(out, 'lammps.data'), pbc=(True, True, True))
        assert data['masses'] == {1: 39.948} and data['species'] == {1: 'Ar'}
        atoms = data['atoms']
        assert atoms.shape == (864, 5) and set(atoms[:, 1]) == {1}
        box = data['cell']
        assert tuple(box.lo) == (0.0, 0.0, 0.0)
        for length in box.hi:
            assert math.isclose(length, 6 * 5.26, rel_tol=0, abs_tol=1e-9)
        positions = atoms[:, 2:5]
        lengths = np.asarray(box.hi)
        delta = positions - positions[0]
        delta -= lengths * np.round(delta / lengths)
        dist = np.sort(np.linalg.norm(delta, axis=1))[1:]
        nearest = 5.26 / math.sqrt(2.0)
        assert abs(dist[0] - nearest) < 1e-6
        assert int(np.sum(np.abs(dist - nearest) < 1e-6)) == 12
        assert 'element Ar' in _read(out, 'md.in')


def test_argon_nvt_and_nve_fix_styles_and_dump():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = _argon(tmp)
        assert code == 0, text
        commands = _commands(_read(out, 'md.in'))
        styles = [c[3] for c in _of(commands, 'fix')]
        assert styles == ['nvt', 'nve']
        (dump,) = _of(commands, 'dump')
        assert dump[1:5] == ['traj', 'all', 'custom', '1000']
        variables = {c[1]: c[2:] for c in _of(commands, 'variable')}
        assert variables['dt'] == ['equal', '0.005']
        assert variables['T'] == ['index', '90']
        assert variables['T_damp'] == ['equal', '100.0*${dt}']


def test_argon_run_script_reuses_the_existing_script():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = _argon(tmp)
        assert code == 0, text
        script = _read(out, 'run.sh')
        assert 'lammps_input_script="md.in"' in script
        assert 'required_files="lammps.data"' in script
        assert 'LAMMPS_VARS="-var T 90 -var SEED 12345"' in script
        assert '#PBS -N ar_md_864' in script
        assert '#PBS -l select=1:ncpus=1:mpiprocs=1:mem=4gb' in script
        assert '#PBS -l walltime=1:00:00' in script
        assert 'mpirun -np "$NPROCS"' in script
        mode = stat.S_IMODE(os.stat(os.path.join(out, 'run.sh')).st_mode)
        assert mode == 0o755
        assert 'NUS PBS' in text


def test_output_is_deterministic():
    _util.require_numpy()
    seen = []
    for _ in range(2):
        with tempfile.TemporaryDirectory() as tmp:
            code, text, out = _argon(tmp)
            assert code == 0, text
            seen.append({name: _read(out, name) for name in sorted(FILES)})
    assert seen[0] == seen[1]


def test_made_up_labels_leave_no_iron_or_oxygen_tokens():
    _util.require_numpy()
    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = _ab(tmp)
        assert code == 0, text
        assert set(os.listdir(out)) == FILES
        for name in sorted(FILES):
            body = _read(out, name)
            assert not FE_O_TOKEN.search(body), (name, FE_O_TOKEN.search(body))
        data = _read(out, 'lammps.data')
        assert '1 10.0  # A' in data and '2 20.0  # B' in data
        assert '# Atoms: 8 A + 8 B = 16' in data
        commands = _commands(_read(out, 'md.in'))
        assert [c[1:] for c in _of(commands, 'pair_coeff')] == [
            ['1', '1', '0.01', '3.0'],
            ['2', '2', '0.02', '3.5'],
            ['1', '2', '0.015', '3.25'],
        ]
        assert [c[1:] for c in _of(commands, 'run')] == [['20'], ['30']]
        assert [c[1:] for c in _of(commands, 'timestep')] == [['${dt}']]
        variables = {c[1]: c[2:] for c in _of(commands, 'variable')}
        assert variables['dt'] == ['equal', '0.002']
        assert variables['T_damp'] == ['equal', '50.0*${dt}']
        assert not _of(commands, 'minimize')
        xyz = _read(out, 'structure.xyz').splitlines()
        assert xyz[0] == '16' and {line.split()[0] for line in xyz[2:]} == {'A', 'B'}


def test_made_up_labels_with_ase_and_a_placed_molecule():
    _util.require_numpy()
    entry = copy.deepcopy(AB_ENTRY)
    entry['element_labels'] = {'X': 'A'}

    def mutate(data):
        data['structure'] = {
            'source': 'ase',
            'builder': 'bulk',
            'symbol': 'X',
            'kwargs': {'crystalstructure': 'sc', 'a': 4.0, 'cubic': True},
            'size': [3, 3, 3],
        }
        data['placement'] = [
            {
                'species': 'B2',
                'template': {'kind': 'diatomic', 'labels': ['B', 'B'], 'bond': 1.1},
                'count': 3,
                'region': [[0, 12], [0, 12], [0, 12]],
                'min_distance': 3.0,
                'seed': 7,
            }
        ]
        data['protocol']['minimize'] = {'maxiter': 50}

    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = _ab(tmp, mutate, entry)
        assert code == 0, text
        data = _read(out, 'lammps.data')
        assert '# Atoms: 27 A + 6 B = 33' in data
        assert (
            '# Placement: B2 x3 | region x[0, 12] y[0, 12] z[0, 12] | '
            'min distance 3 A | seed 7 | orientation random'
        ) in data
        assert '33 atoms' in data and '2 atom types' in data
        for name in sorted(FILES):
            assert not FE_O_TOKEN.search(_read(out, name)), name
        (minimize,) = _of(_commands(_read(out, 'md.in')), 'minimize')
        assert minimize[1:] == ['1e-06', '1e-08', '50', '10000']


def test_placement_failure_and_unknown_labels_raise_loudly():
    _util.require_numpy()

    def too_many(data):
        data['placement'] = [
            {
                'species': 'B2',
                'template': {'kind': 'diatomic', 'labels': ['B', 'B'], 'bond': 1.1},
                'count': 500,
                'region': [[0, 8], [0, 10], [0, 12]],
                'min_distance': 3.0,
                'seed': 1,
            }
        ]

    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = _ab(tmp, too_many)
        _fails(code, text, 'could only place', 'B2')
        assert not os.path.exists(out)

    def unknown(data):
        data['placement'] = [
            {
                'species': 'Z2',
                'template': {'kind': 'diatomic', 'labels': ['Z', 'Z'], 'bond': 1.1},
                'count': 1,
                'region': [[0, 8], [0, 10], [0, 12]],
                'min_distance': 3.0,
                'seed': 1,
            }
        ]

    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = _ab(tmp, unknown)
        _fails(code, text, "label 'Z' has no type")


def test_boundary_words_follow_lammps_and_must_match_the_periodicity():
    _util.require_numpy()
    for boundary, pbc in (
        ('p p f', [True, True, False]),
        ('p p s', [True, True, False]),
        ('pp ff m', [True, False, False]),
        ('f f f', [False, False, False]),
    ):
        with tempfile.TemporaryDirectory() as tmp:

            def mutate(data, boundary=boundary, pbc=pbc):
                data['boundary'] = boundary
                data['structure']['pbc'] = pbc

            code, text, out = _argon(tmp, mutate=mutate)
            assert code == 0, (boundary, text)
            commands = _commands(_read(out, 'md.in'))
            assert _of(commands, 'boundary')[0][1:] == boundary.split()
    with tempfile.TemporaryDirectory() as tmp:

        def periodic_but_f(data):
            data['boundary'] = 'p p f'

        code, text, out = _argon(tmp, mutate=periodic_but_f)
        _fails(code, text, 'makes axes', 'periodic')
    with tempfile.TemporaryDirectory() as tmp:

        def mixed_word(data):
            data['boundary'] = 'p pf p'

        code, text, out = _argon(tmp, mutate=mixed_word)
        _fails(code, text, 'periodic')
    with tempfile.TemporaryDirectory() as tmp:

        def derived(data):
            del data['boundary']
            data['structure']['pbc'] = [True, False, True]

        code, text, out = _argon(tmp, mutate=derived)
        assert code == 0, text
        assert _of(_commands(_read(out, 'md.in')), 'boundary')[0][1:] == ['p', 'f', 'p']


def test_protocol_validation_errors():
    _util.require_numpy()
    cases = {
        'ensemble': (
            lambda d: d['protocol'].update(stages=[{'ensemble': 'npt', 'steps': 5}]),
            'ensemble',
        ),
        'steps': (
            lambda d: d['protocol'].update(stages=[{'ensemble': 'nve', 'steps': 0}]),
            'steps',
        ),
        'steps type': (
            lambda d: d['protocol'].update(stages=[{'ensemble': 'nve', 'steps': 1.5}]),
            'steps',
        ),
        'unknown key': (lambda d: d['protocol'].update(ps=3), 'unknown keys'),
        'nvt without T': (
            lambda d: d['protocol'].update(
                temperature_K=None, stages=[{'ensemble': 'nvt', 'steps': 5}]
            ),
            'temperature',
        ),
        'nothing': (
            lambda d: d['protocol'].update(stages=[], minimize=False),
            'nothing to run',
        ),
        'velocity without T': (
            lambda d: (
                d['protocol'].pop('temperature_K'),
                d['protocol'].update(
                    velocity=True, stages=[{'ensemble': 'nve', 'steps': 5}]
                ),
            ),
            'velocity needs',
        ),
        'wrong unit key': (
            lambda d: (
                d['protocol'].pop('temperature_K'),
                d['protocol'].update(temperature_reduced=0.7),
            ),
            'give temperature_K',
        ),
        'both keys': (
            lambda d: d['protocol'].update(temperature_reduced=0.7),
            'not both',
        ),
        'seed': (lambda d: d['protocol'].update(velocity_seed=0), 'velocity_seed'),
        'structure source': (lambda d: d['structure'].update(source='xyz'), 'source'),
        'builder': (lambda d: d['structure'].update(builder='eval'), 'builder'),
        'config key': (lambda d: d.update(wall=1.0), 'unknown keys'),
        'missing protocol': (lambda d: d.pop('protocol'), "missing keys ['protocol']"),
    }
    for label, (change, needle) in cases.items():
        with tempfile.TemporaryDirectory() as tmp:

            def mutate(data, change=change):
                if label == 'nvt without T':
                    data['protocol'].pop('temperature_K')
                    data['protocol']['stages'] = [{'ensemble': 'nvt', 'steps': 5}]
                    return
                change(data)

            code, text, out = _argon(tmp, mutate=mutate)
            assert code == 1 and needle in text, (label, code, text)
            assert not os.path.exists(out), label


def test_nve_only_protocol_needs_no_variables():
    _util.require_numpy()

    def mutate(data):
        data['protocol'] = {
            'minimize': False,
            'stages': [{'ensemble': 'nve', 'steps': 40}],
        }

    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = _argon(tmp, mutate=mutate)
        assert code == 0, text
        commands = _commands(_read(out, 'md.in'))
        assert not _of(commands, 'velocity') and not _of(commands, 'minimize')
        assert [c[1] for c in _of(commands, 'variable')] == ['dt', 'T_damp']
        assert 'LAMMPS_VARS=""' in _read(out, 'run.sh')
        assert 'lmp -in md.in' in _read(out, 'md.in')
        assert [c[3] for c in _of(commands, 'fix')] == ['nve']


def test_velocity_can_be_skipped_and_dump_switched_off():
    _util.require_numpy()

    def mutate(data):
        data['protocol'].update(velocity=False, dump_interval=0, thermo_interval=7)

    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = _argon(tmp, mutate=mutate)
        assert code == 0, text
        commands = _commands(_read(out, 'md.in'))
        assert not _of(commands, 'velocity') and not _of(commands, 'dump')
        assert _of(commands, 'thermo')[0][1] == '7'
        assert (
            'SEED' not in _read(out, 'run.sh').split('LAMMPS_VARS=')[1].split('\n')[0]
        )


def test_data_file_source_round_trips_the_argon_box():
    _util.require_numpy()
    from lammps_post.parsers import read_data_file

    with tempfile.TemporaryDirectory() as tmp:
        code, text, first = _argon(tmp)
        assert code == 0, text
        copy_path = os.path.join(tmp, 'argon.data')
        with open(os.path.join(first, 'lammps.data'), 'rb') as src:
            with open(copy_path, 'wb') as dst:
                dst.write(src.read())

        def mutate(data):
            data['structure'] = {
                'source': 'data',
                'path': copy_path,
                'pbc': [True, True, True],
            }

        second_dir = os.path.join(tmp, 'again')
        os.makedirs(second_dir)
        code, text, second = _argon(second_dir, mutate=mutate)
        assert code == 0, text
        a = read_data_file(os.path.join(first, 'lammps.data'), pbc=(True,) * 3)
        b = read_data_file(os.path.join(second, 'lammps.data'), pbc=(True,) * 3)
        assert a['atoms'].shape == b['atoms'].shape == (864, 5)
        assert abs(a['atoms'] - b['atoms']).max() < 1e-7


def test_charge_style_real_units_and_extra_lines():
    _util.require_numpy()
    entry = copy.deepcopy(AB_ENTRY)
    entry.update(
        {
            'name': 'ab_charge',
            'atom_style': 'charge',
            'units': 'real',
            'timestep_fs': 0.5,
            'extra_lines': {
                'after_atom_style': ['kspace_style ewald 1e-4'],
                'after_pair': ['pair_modify mix arithmetic'],
                'before_run': ['fix chk all print 10 "x"'],
            },
            'potential_files': {'main': {'name': 'ab.pot', 'kind': 'file'}},
            'pair_style': 'lj/cut/coul/long 6.0',
            'pair_coeff': ['* * 0.01 3.0'],
        }
    )
    entry['types'][0]['charge_e'] = 0.25
    entry['types'][1]['charge_e'] = -0.5

    def mutate(data):
        data['forcefield'] = 'ab_charge'

    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = _ab(tmp, mutate, entry)
        assert code == 0, text
        data = _read(out, 'lammps.data')
        assert 'Atoms # charge' in data
        rows = data.split('Atoms # charge')[1].split()
        assert rows[:6] == ['1', '1', '0.25', '0.00000000', '0.00000000', '0.00000000']
        commands = _commands(_read(out, 'md.in'))
        names = [c[0] for c in commands]
        assert names.index('kspace_style') == names.index('atom_style') + 1
        assert names.index('pair_modify') == names.index('pair_coeff') + 1
        assert names.index('fix') > names.index('read_data')
        assert [c[1] for c in _of(commands, 'units')] == ['real']
        assert 'required_files="lammps.data ab.pot"' in _read(out, 'run.sh')
        variables = {c[1]: c[2:] for c in _of(commands, 'variable')}
        assert variables['dt'] == ['equal', '0.5']
    bad = copy.deepcopy(entry)
    bad['extra_lines']['after_regions'] = ['fix x all nve']

    def bad_mutate(data):
        data['forcefield'] = 'ab_charge'

    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = _ab(tmp, bad_mutate, bad)
        _fails(code, text, 'after_regions', 'not emitted')


def test_cli_quick_flags_are_rejected_for_generic_recipes():
    _util.require_numpy()
    for flags in (
        ['--temp', '300'],
        ['--slab', '2x2x2'],
        ['--surface', '100'],
        ['--boundary', 'p p p'],
        ['--seed', '3'],
        ['--o2', '4'],
        ['--matrix', 'temps=300 o2=1'],
    ):
        code, text = _run(['--recipe', 'generic_md'] + flags)
        assert code == 2 and 'fe_oxidation recipe only' in text, (flags, text)
        assert flags[0] in text


def test_generic_recipe_needs_a_config_and_a_force_field():
    _util.require_numpy()
    code, text = _run(['--recipe', 'generic_md', '--build'])
    _fails(code, text, 'needs a config file')
    with tempfile.TemporaryDirectory() as tmp:
        data = {
            'schema_version': 1,
            'recipe': 'generic_md',
            'structure': {
                'source': 'ase',
                'builder': 'bulk',
                'symbol': 'Ar',
                'kwargs': {'crystalstructure': 'fcc', 'a': 5.26},
            },
            'protocol': {'minimize': True},
        }
        path = _write(tmp, 'noff.json', data)
        code, text = _run(['--config', path, '--build'])
        _fails(code, text, 'no force field selected')


def test_shell_guards_for_generic_recipes():
    _util.require_numpy()
    shell = LammpsPreShell()
    shell.noninteractive = True

    def cmd(line):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            shell.onecmd(line)
        return shell.last_command_failed, out.getvalue()

    assert cmd('set recipe generic_md')[0] is False
    failed, text = cmd('set temperature 300')
    assert failed and 'fe_oxidation recipe only' in text
    failed, text = cmd('set slab 2x2x2')
    assert failed
    failed, text = cmd('show regions')
    assert failed and 'fe_oxidation recipe only' in text
    failed, text = cmd('show recipe')
    assert not failed and 'generic_md' in text
    failed, text = cmd('write all /nonexistent-dir-for-test')
    assert failed and 'needs a config file' in text
    failed, text = cmd(f'config {shlex.quote(ARGON_CONFIG)}')
    assert not failed, text
    failed, text = cmd('write all /nonexistent-dir-for-test')
    assert failed and 'Run' in text
    failed, text = cmd('build')
    assert not failed and 'Built 864 atoms' in text
    with tempfile.TemporaryDirectory() as tmp:
        failed, text = cmd(f'write regions {shlex.quote(tmp)}')
        assert failed and 'Unknown target' in text
        failed, text = cmd(f'write data {shlex.quote(tmp)}')
        assert not failed and os.listdir(tmp) == ['lammps.data']
        failed, text = cmd('set ff lj_argon')
        assert not failed
        failed, text = cmd(f'write xyz {shlex.quote(tmp)}')
        assert failed and 'Run' in text
        cmd('build')
        assert cmd(f'write all {shlex.quote(tmp)}')[0] is False
        assert set(os.listdir(tmp)) == FILES
        failed, text = cmd('set recipe fe_oxidation')
        assert failed and 'does not support force field' in text
        assert shell.recipe_name == 'generic_md'
        assert cmd('set ff ace')[0] is False
        assert cmd('set recipe fe_oxidation')[0] is False
        assert shell.recipe_name == 'fe_oxidation'
        assert shell.recipe_params is None and shell.recipe_build is None
        assert cmd('set temperature 300')[0] is False


def test_manifest_for_the_argon_box_loads_in_post():
    _util.require_numpy()
    from lammps_post.shell import LammpsPostShell
    from lammps_post.state import SessionState

    with tempfile.TemporaryDirectory() as tmp:
        code, text, out = _argon(tmp, ['--manifest'])
        assert code == 0, text
        assert set(os.listdir(out)) == FILES | {'lkpr-run.json'}
        with open(os.path.join(out, 'lkpr-run.json'), 'r', encoding='utf-8') as handle:
            data = json.load(handle)
        assert data['domain'] == 'generic' and data['species_groups'] == {}
        assert data['system']['recipe'] == 'generic_md'
        assert data['system']['n_atoms'] == 864 and data['system']['placement'] == []
        assert data['system']['structure']['kwargs']['a'] == 5.26
        assert set(data['provenance']['file_hashes']) == FILES
        assert data['provenance']['forcefield']['name'] == 'lj_argon'
        shell = LammpsPostShell.__new__(LammpsPostShell)
        shell.state = SessionState()
        shell.noninteractive = True
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            with contextlib.redirect_stdout(io.StringIO()):
                shell.do_load(
                    f"manifest {shlex.quote(os.path.join(out, 'lkpr-run.json'))}"
                )
        assert shell.state.run_manifest['domain'] == 'generic'
        other = os.path.join(tmp, 'plain')
        os.makedirs(other)
        code, text, plain = _argon(other)
        assert code == 0, text
        assert 'lkpr-run.json' not in os.listdir(plain)


def test_manifest_lists_the_placements_of_a_generic_run():
    _util.require_numpy()
    entry = copy.deepcopy(AB_ENTRY)
    entry['groups'] = {'AB': [1, 2]}

    def mutate(data):
        data['placement'] = [
            {
                'species': 'B2',
                'template': {'kind': 'diatomic', 'labels': ['B', 'B'], 'bond': 1.1},
                'count': 2,
                'region': [[0, 8], [0, 10], [0, 12]],
                'min_distance': 3.0,
                'seed': 11,
                'orientation': 'fixed',
            }
        ]

    with tempfile.TemporaryDirectory() as tmp:
        _write(tmp, 'x.cif', CIF_TEXT)
        _write(tmp, 'ab.json', entry)
        config = copy.deepcopy(AB_CONFIG)
        config['structure']['path'] = os.path.join(tmp, 'x.cif')
        mutate(config)
        path = _write(tmp, 'run.json', config)
        out = os.path.join(tmp, 'out')
        code, text = _run(['--config', path, '--manifest', '--write', out])
        assert code == 0, text
        with open(os.path.join(out, 'lkpr-run.json'), 'r', encoding='utf-8') as handle:
            data = json.load(handle)
        assert data['species_groups'] == {'AB': [1, 2]}
        (placement,) = data['system']['placement']
        assert placement['species'] == 'B2' and placement['count'] == 2
        assert placement['seed'] == 11 and placement['orientation'] == 'fixed'
        assert placement['region'] == [[0, 8], [0, 10], [0, 12]]
        assert data['provenance']['seeds'] == {'velocity': 12345, 'placement': [11]}
        assert not FE_O_TOKEN.search(json.dumps(data))


def test_parameters_reject_bad_input_directly():
    recipe = generic_md.RECIPE
    for config in (None, {}, {'structure': {}}, {'protocol': {}, 'structure': 3}):
        try:
            recipe.parameters(config)
        except RecipeError:
            continue
        raise AssertionError(f'{config!r} must be rejected')
    try:
        recipe.config_parameters({'unknown': 1})
    except RecipeError as exc:
        assert 'unknown keys' in str(exc)
    else:
        raise AssertionError('unknown config keys must be rejected')
