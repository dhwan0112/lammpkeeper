import contextlib
import io
import json
import os
import re
import tempfile

import _util

from lammpkeeper import forcefields
from lammpkeeper.forcefields import ForceFieldError

FE_O_TOKEN = re.compile(r'\b(Fe|O)\b')


def _reaxff_like(types, **changes):
    data = {
        'schema_version': 1,
        'name': 'ab_reax',
        'family': 'reaxff',
        'label': 'AB reactive',
        'reference': 'Made-up reference, 2026',
        'short_name': 'abr',
        'units': 'real',
        'atom_style': 'charge',
        'types': types,
        'element_labels': {'Fe': 'A', 'O': 'B'},
        'potential_files': {'main': {'name': 'ab.pot', 'kind': 'file'}},
        'pair_style': 'zzz 5.0',
        'pair_coeff': ['* * @files.main@ @slots@'],
        'extra_lines': {'after_pair': ['fix q all zzz 1 2']},
        'timestep_fs': 0.5,
        'thermostat_damping': {'expr': '77.0*${dt}', 'fs': 38.5},
        'cutoff_angstrom': 5.0,
        'output': {'dump_fields': 'id type x y z q', 'dump_element': False},
        'protocol_defaults': {
            'eq_ps': 1,
            'ox_ps': 1,
            'spin_ps': 0,
            'minimize': {'etol': 1e-4, 'ftol': 1e-6, 'maxiter': 10, 'maxeval': 100},
            'thermo_interval': 50,
            'dump_interval': 100,
            'thermo_fields': 'step pe',
        },
        'site_defaults': {'ncpus': 4, 'memory_gb': 8, 'walltime_hr': 2},
    }
    data.update(changes)
    return data


def _ace_like(types, **changes):
    data = _reaxff_like(types)
    data.update(
        {
            'name': 'ab_ace',
            'family': 'ace',
            'short_name': 'aba',
            'units': 'metal',
            'atom_style': 'atomic',
            'groups': {'M': [t['type'] for t in types if t['label'].startswith('A')]},
            'element_labels': {'Fe': 'A_up', 'O': 'B'},
            'potential_files': {'main': {'name': 'ab.model', 'kind': 'file'}},
            'pair_style': 'zzz product',
            'timestep_fs': 0.5,
            'thermostat_damping': {'expr': '0.2', 'fs': 200.0},
            'extra_lines': {},
            'output': {'dump_fields': 'id type element x y z', 'dump_element': True},
            'site_defaults': {
                'ncpus': 6,
                'memory_gb': 8,
                'walltime_hr': 2,
                'nproc_x': 2,
                'nproc_y': 3,
            },
        }
    )
    data.update(changes)
    return data


REAX_TYPES = [
    {'type': 1, 'label': 'A', 'slot': 'P', 'mass_amu': 10.0, 'charge_e': 0.25},
    {'type': 2, 'label': 'B', 'slot': 'Q', 'mass_amu': 20.0, 'charge_e': -0.5},
]
REAX_SWAPPED = [
    {'type': 1, 'label': 'B', 'slot': 'Q', 'mass_amu': 20.0, 'charge_e': -0.5},
    {'type': 2, 'label': 'A', 'slot': 'P', 'mass_amu': 10.0, 'charge_e': 0.25},
]
ACE_TYPES = [
    {'type': 1, 'label': 'A_up', 'slot': 'P', 'mass_amu': 10.0},
    {'type': 2, 'label': 'A_down', 'slot': 'R', 'mass_amu': 10.0},
    {'type': 3, 'label': 'B', 'slot': 'Q', 'mass_amu': 20.0},
]
ACE_SHUFFLED = [
    {'type': 1, 'label': 'B', 'slot': 'Q', 'mass_amu': 20.0},
    {'type': 2, 'label': 'A_up', 'slot': 'P', 'mass_amu': 10.0},
    {'type': 3, 'label': 'A_down', 'slot': 'R', 'mass_amu': 10.0},
]


def _entry(data):
    return forcefields.load_text(json.dumps(data), 'made-up.json')


def _render(entry, **attrs):
    _util.require_numpy()
    from lammps_pre.builders import build_all
    from lammps_pre.state import PreState
    from lammps_pre.writers import get_filenames, write_all

    state = PreState()
    state.set_ff('reaxff2010')
    for key, value in dict(nx=4, ny=4, nz=8, n_o2=4, **attrs).items():
        setattr(state, key, value)
    with contextlib.redirect_stdout(io.StringIO()):
        build = build_all(state)
    state.set_ff_entry(entry)
    names = get_filenames(state)
    out = {'names': names, 'state': state}
    with tempfile.TemporaryDirectory() as tmp:
        with contextlib.redirect_stdout(io.StringIO()):
            write_all(build, state, tmp)
        for role, name in names.items():
            with open(os.path.join(tmp, name), encoding='utf-8') as handle:
                out[role] = handle.read()
    return out


def _code_lines(text):
    return [
        line
        for line in text.splitlines()
        if line.strip()
        and not line.lstrip().startswith('#')
        and not line.lstrip().startswith('print ')
    ]


def _data_sections(text):
    masses = text.split('\nMasses\n')[1].split('\nAtoms #')[0]
    atoms = text.split('\nAtoms # ')[1]
    return masses, atoms


def _mass_rows(text, count):
    return _data_sections(text)[0].split('\n')[1 : 1 + count]


def _atom_rows(text):
    return [
        line.split()
        for line in _data_sections(text)[1].splitlines()[2:]
        if line.strip()
    ]


def test_reaxff_family_entry_with_made_up_labels_renders_no_fe_o_in_ff_lines():
    out = _render(_entry(_reaxff_like(REAX_TYPES)))
    text = out['input']
    code = _code_lines(text)
    assert [line for line in code if FE_O_TOKEN.search(line)] == []
    for expected in (
        'units           real',
        'atom_style      charge',
        'pair_style      zzz 5.0',
        'pair_coeff      * * ${ffield} P Q',
        'fix             q all zzz 1 2',
        'variable        ffield string ab.pot',
        'variable        label   string abr_${T}K',
        'variable        dt      equal 0.5',
        'group           g_fe type 1',
        'group           g_o  type 2',
        'dump_modify     traj sort id format float %12.6f',
    ):
        assert expected in code, expected
    assert 'qeq' not in text
    assert 'FF' not in ''.join(re.findall(r'variable +FF .*', text))
    assert '# Reference: Made-up reference, 2026' in text
    assert '-var FF' not in text
    assert 'T_damp  equal 100.0*${dt}' in text


def test_reaxff_family_data_file_follows_type_ids_charges_and_masses():
    out = _render(_entry(_reaxff_like(REAX_TYPES)))
    data = out['data']
    masses, atoms = _data_sections(data)
    assert '2 atom types' in data
    assert _mass_rows(data, 2) == ['1 10.0  # A', '2 20.0  # B']
    assert 'Atoms # charge' in data
    rows = _atom_rows(data)
    assert {(r[1], r[2]) for r in rows} == {('1', '0.25'), ('2', '-0.5')}
    xyz = out['xyz'].splitlines()
    n_metal = sum(1 for line in xyz[2:] if line.startswith('Fe'))
    assert sum(1 for r in rows if r[1] == '1') == n_metal
    assert 'Fe' not in masses and 'Fe' not in atoms


def test_swapped_type_ids_follow_the_entry_not_digits():
    first = _render(_entry(_reaxff_like(REAX_TYPES)))
    swapped = _render(_entry(_reaxff_like(REAX_SWAPPED)))
    assert 'group           g_fe type 2' in swapped['input']
    assert 'group           g_o  type 1' in swapped['input']
    assert 'pair_coeff      * * ${ffield} Q P' in swapped['input']
    rows = _atom_rows(first['data'])
    rows_swapped = _atom_rows(swapped['data'])
    assert len(rows) == len(rows_swapped)
    for a, b in zip(rows, rows_swapped):
        assert a[1] != b[1]
        assert a[3:] == b[3:]
    assert _mass_rows(swapped['data'], 2) == [
        '1 20.0  # B',
        '2 10.0  # A',
    ]


def test_ace_family_entry_with_made_up_labels_renders_no_fe_o_in_ff_lines():
    out = _render(_entry(_ace_like(ACE_TYPES)))
    text = out['input']
    code = _code_lines(text)
    assert [line for line in code if FE_O_TOKEN.search(line)] == []
    for expected in (
        'units           metal',
        'atom_style      atomic',
        'pair_style      zzz product',
        'pair_coeff      * * ab.model P R Q',
        'variable        T_damp    equal 0.2',
        'variable        dt        equal 0.0005',
        'set             type 1 type/fraction 2 1.0 ${seed_spin_init}',
        'group           g_fe      type 1 2',
        'group           g_o       type 3',
        'set             group g_fe_mobile type/fraction 1 0.5 ${seed_spin_mobile}',
        '                semi-grand yes types 1 2 mu 0.0 0.0',
        'dump_modify     traj sort id element P R Q format float %12.6f',
        'dump_modify     traj_ox sort id element P R Q format float %12.6f',
        'dump_modify     traj_ox2 sort id element P R Q format float %12.6f '
        'delay $(step+(step%500==0)) append yes',
    ):
        assert expected in code, expected
    header = text.split('# Type mapping (Ising spin encoding):\n')[1].split('# ===')[0]
    assert header.splitlines() == [
        '#   Type 1 (P) = A_up   (spin up)',
        '#   Type 2 (R) = A_down (spin down)  [mass = 10.0]',
        '#   Type 3 (Q) = B',
    ]
    assert not FE_O_TOKEN.search(header)
    assert '# Potential: Made-up reference, 2026' in text
    assert out['names']['input'] == 'ace_oxidation.in'
    assert out['names']['data'] == 'lammps_ace.data'


def test_shuffled_ace_type_ids_drive_groups_spin_swap_and_data_types():
    out = _render(_entry(_ace_like(ACE_SHUFFLED)))
    text = out['input']
    for expected in (
        'pair_coeff      * * ab.model Q P R',
        'set             type 2 type/fraction 3 1.0 ${seed_spin_init}',
        'group           g_fe      type 2 3',
        'group           g_o       type 1',
        'set             group g_fe_mobile type/fraction 2 0.5 ${seed_spin_mobile}',
        '                semi-grand yes types 2 3 mu 0.0 0.0',
        'dump_modify     traj sort id element Q P R format float %12.6f',
    ):
        assert expected in _code_lines(text), expected
    rows = _atom_rows(out['data'])
    xyz = out['xyz'].splitlines()[2:]
    assert [r[1] for r in rows] == [
        '2' if line.startswith('Fe') else '1' for line in xyz
    ]
    masses = _mass_rows(out['data'], 3)
    assert masses == ['1 20.0  # B', '2 10.0  # A_up', '3 10.0  # A_down']


def test_ace_roles_need_exactly_two_metal_types():
    types = ACE_TYPES + [{'type': 4, 'label': 'A_x', 'slot': 'S', 'mass_amu': 10.0}]
    data = _ace_like(types)
    try:
        _render(_entry(data))
    except ForceFieldError as exc:
        assert 'exactly two types' in str(exc)
    else:
        raise AssertionError('three metal types were accepted')
    solo = _ace_like(ACE_TYPES, groups={})
    try:
        _render(_entry(solo))
    except ForceFieldError as exc:
        assert 'exactly two types' in str(exc)
    else:
        raise AssertionError('missing metal group was accepted')


def test_unmapped_structure_symbol_fails_loudly():
    data = _reaxff_like(REAX_TYPES, element_labels={'Fe': 'A'})
    try:
        _render(_entry(data))
    except ForceFieldError as exc:
        text = str(exc)
        assert "element 'O'" in text and 'does not map' in text, text
    else:
        raise AssertionError('unmapped oxygen was accepted')


def test_reaxff_ignores_pair_coeff_and_damping_but_ace_uses_them():
    changed = _reaxff_like(
        REAX_TYPES,
        pair_coeff=['1 1 0.5 0.5', '2 2 1 1'],
        thermostat_damping={'expr': '9.0', 'fs': 9.0},
    )
    text = _render(_entry(changed))['input']
    assert 'pair_coeff      * * ${ffield} P Q' in text
    assert '1 1 0.5 0.5' not in text
    assert 'T_damp  equal 100.0*${dt}' in text
    assert (
        '9.0'
        not in text.split('# --- Derived variables ---')[1].split(
            'variable        eq_steps'
        )[0]
    )
    ace = _ace_like(ACE_TYPES, pair_coeff=['* * @files.main@ @slots@', '1 1 0.5'])
    ace_text = _render(_entry(ace))['input']
    assert 'pair_coeff      * * ab.model P R Q\npair_coeff      1 1 0.5\n' in ace_text
    assert 'T_damp    equal 0.2' in ace_text


def test_dump_element_flag_is_honoured_by_both_templates():
    reax = _render(
        _entry(
            _reaxff_like(
                REAX_TYPES,
                output={'dump_fields': 'id type x y z', 'dump_element': True},
            )
        )
    )
    assert (
        'dump_modify     traj sort id element P Q format float %12.6f' in reax['input']
    )
    ace = _render(
        _entry(
            _ace_like(
                ACE_TYPES,
                output={'dump_fields': 'id type x y z', 'dump_element': False},
            )
        )
    )
    assert 'element' not in ace['input'].split('# --- Output ---')[1].split('Stage 0')[
        0
    ].replace('dump_fields', '')


def test_unsupported_extra_line_sections_raise():
    data = _reaxff_like(REAX_TYPES, extra_lines={'before_run': ['fix a all nve']})
    try:
        _render(_entry(data))
    except ValueError as exc:
        assert 'before_run' in str(exc) and 'not emitted' in str(exc)
    else:
        raise AssertionError('unemitted section was ignored')


def test_other_families_have_no_template():
    data = _reaxff_like(REAX_TYPES, family='generic')
    try:
        _render(_entry(data))
    except ValueError as exc:
        assert 'No template for force field' in str(exc)
    else:
        raise AssertionError('generic family rendered')


def test_run_script_follows_the_entry():
    reax = _render(_entry(_reaxff_like(REAX_TYPES)))['runscript']
    assert 'required_files="lammps.data regions.inc ab.pot"' in reax
    assert 'LAMMPS_VARS="-var T 300"' in reax
    assert '#PBS -N abr_o2_4_300K' in reax
    ace = _render(_entry(_ace_like(ACE_TYPES)))['runscript']
    assert 'required_files="lammps_ace.data regions_ace.inc ab.model"' in ace
    assert (
        'LAMMPS_VARS="-var T 300 -var SEED 12345"' in ace
        or 'LAMMPS_VARS="-var T 300 -var SEED' in ace
    )
    assert '#PBS -N aba_o2_4_300K' in ace


def test_builtin_alternates_keep_the_version_switch():
    _util.require_numpy()
    from lammps_pre.builders import build_all
    from lammps_pre.state import PreState
    from lammps_pre.templates import render_input_script, render_run_script

    state = PreState()
    state.nx, state.ny, state.nz, state.n_o2 = 4, 4, 8, 2
    for name, version, other in (
        ('reaxff2010', '2010', '2015'),
        ('reaxff2015', '2015', '2010'),
    ):
        state.set_ff(name)
        with contextlib.redirect_stdout(io.StringIO()):
            build = build_all(state)
        text = render_input_script(build, state)
        assert f'variable        FF      index {version}' in text
        assert 'variable        ffield string ffield.reax.Fe_O_C_H' in text
        assert 'if "${FF} == 2015" then &' in text
        assert '    "variable ffield string ffield.reax.Shin2015"' in text
        assert 'variable        label   string reaxff${FF}_${T}K' in text
        assert 'pair_coeff      * * ${ffield} Fe O' in text
        assert f'LAMMPS_VARS="-var T 300 -var FF {version}"' in render_run_script(
            build, state
        )
        assert other not in text.split('# Usage:')[1].split('# Reference')[0]
