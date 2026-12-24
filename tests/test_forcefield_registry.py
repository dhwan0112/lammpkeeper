import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import _util
import test_prep_baseline

from lammpkeeper import forcefields
from lammpkeeper.common.mapping import FORCE_FIELDS, _SPECIES_GROUPS, element_order
from lammpkeeper.forcefields import ForceFieldError

ROOT = _util.REPO_ROOT
BUILTIN_DIR = os.path.join(ROOT, 'lammpkeeper', 'forcefields', 'builtin')
FAMILY_KEY = {'ace_feo': 'ace', 'reaxff2010': 'reaxff', 'reaxff2015': 'reaxff'}
PRESET_KEY = {'ace_feo': 'ace', 'reaxff2010': 'reaxff2010', 'reaxff2015': 'reaxff2015'}


def _builtin_dict(name='ace_feo'):
    with open(os.path.join(BUILTIN_DIR, name + '.json'), encoding='utf-8') as handle:
        return json.load(handle)


def _write(directory, filename, data):
    path = os.path.join(directory, filename)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(data if isinstance(data, str) else json.dumps(data))
    return path


def _label_entry(name='ab_test', **changes):
    data = {
        'schema_version': 1,
        'name': name,
        'family': 'generic',
        'label': 'AB made-up',
        'short_name': 'ab',
        'units': 'real',
        'atom_style': 'charge',
        'types': [
            {'type': 1, 'label': 'A', 'slot': 'A', 'mass_amu': 10.0, 'charge_e': 0.5},
            {'type': 2, 'label': 'B', 'slot': 'B', 'mass_amu': 20.0},
        ],
        'groups': {'AB': [1, 2]},
        'element_labels': {'X': 'A', 'Y': 'B'},
        'potential_files': {'main': {'name': 'ab.pot', 'kind': 'file'}},
        'pair_style': 'zzz 5.0',
        'pair_coeff': ['* * @files.main@ @slots@'],
        'extra_lines': {'after_pair': ['fix q all zzz']},
        'timestep_fs': 0.5,
        'thermostat_damping': {'expr': '100.0*${dt}', 'fs': 50.0},
        'cutoff_angstrom': 5.0,
    }
    data.update(changes)
    return data


def _expect_error(data, *fragments, source='case.json'):
    try:
        forcefields.load_text(
            data if isinstance(data, str) else json.dumps(data), source
        )
    except ForceFieldError as exc:
        text = str(exc)
        assert source in text, text
        for fragment in fragments:
            assert fragment in text, (fragment, text)
        return
    raise AssertionError(f'no ForceFieldError for {fragments}')


def _mutated(mutator):
    data = _builtin_dict()
    mutator(data)
    return data


def _preset_view(entry):
    protocol = entry.protocol_defaults
    minimize = protocol['minimize']
    site = entry.site_defaults
    return {
        'label': entry.label,
        'reference': entry.reference,
        'unit_system': entry.units,
        'atom_style': entry.atom_style,
        'pair_style': entry.pair_style,
        'potential_file': entry.potential_files['main']['name'],
        'pair_coeff': entry.pair_coeff_lines()[0],
        'dt': entry.timestep_native(),
        'dt_display_fs': entry.timestep_fs,
        'T_damp': entry.damping_native(),
        'T_damp_display_fs': entry.thermostat_damping['fs'],
        'rc': entry.cutoff_angstrom,
        'atom_types': entry.type_labels(),
        'masses': entry.masses(),
        'has_spin': entry.family == 'ace',
        'has_qeq': entry.family == 'reaxff',
        'thermo_interval': protocol['thermo_interval'],
        'dump_interval': protocol['dump_interval'],
        'thermo_fields': protocol['thermo_fields'],
        'dump_fields': entry.output['dump_fields'],
        'eq_ps': protocol['eq_ps'],
        'ox_ps': protocol['ox_ps'],
        'spin_ps': protocol['spin_ps'],
        'min_etol': minimize['etol'],
        'min_ftol': minimize['ftol'],
        'min_maxiter': minimize['maxiter'],
        'min_maxeval': minimize['maxeval'],
        'ncpus': site['ncpus'],
        'memory_gb': site['memory_gb'],
        'walltime_hr': site['walltime_hr'],
        'nproc_x': site.get('nproc_x'),
        'nproc_y': site.get('nproc_y'),
    }


def test_builtin_names_aliases_and_lookup():
    reg = forcefields.builtin_registry()
    assert reg.names() == ['ace_feo', 'reaxff2010', 'reaxff2015']
    assert reg.known_names() == ['ace', 'ace_feo', 'reaxff2010', 'reaxff2015']
    assert reg.get('ace') is reg.get('ACE') is reg.get('ace_feo')
    assert reg.get('ReaxFF2010').name == 'reaxff2010'
    assert forcefields.get('ace').name == 'ace_feo'
    assert forcefields.names() == reg.names()
    assert reg.get('ace_feo').source == 'builtin:ace_feo.json'


def test_unknown_name_lists_known_names():
    try:
        forcefields.builtin_registry().get('nosuch')
    except ForceFieldError as exc:
        text = str(exc)
        assert 'nosuch' in text
        for known in ('ace', 'ace_feo', 'reaxff2010', 'reaxff2015'):
            assert known in text
        return
    raise AssertionError('unknown name did not raise')


def test_builtin_entries_equal_ff_presets_field_by_field():
    from lammps_pre.state import FF_PRESETS

    reg = forcefields.builtin_registry()
    for name, preset in PRESET_KEY.items():
        view = _preset_view(reg.get(name))
        expected = test_prep_baseline.EXPECTED_FF_PRESETS[preset]
        assert sorted(view) == sorted(expected), name
        for key in expected:
            assert view[key] == expected[key], (name, key, view[key], expected[key])
            assert type(view[key]) is type(expected[key]), (name, key)
            assert view[key] == FF_PRESETS[preset][key], (name, key)
        assert view == expected


def test_builtin_slots_and_labels_equal_mapping():
    reg = forcefields.builtin_registry()
    for name, key in FAMILY_KEY.items():
        entry = reg.get(name)
        table = FORCE_FIELDS[key]
        assert sorted(entry.type_labels()) == sorted(table), name
        for item in entry.types:
            element, label = table[item['type']]
            assert item['slot'] == element, (name, item)
            assert item['label'] == label, (name, item)
        assert entry.slots() == element_order(key)
    ace = reg.get('ace_feo')
    assert {k: set(v) for k, v in ace.groups.items()} == {
        k: set(v) for k, v in _SPECIES_GROUPS['ace'].items()
    }
    assert ace.species_map().type_sets() == {
        'Fe_up': frozenset({1}),
        'Fe_down': frozenset({2}),
        'O': frozenset({3}),
        'Fe': frozenset({1, 2}),
    }
    assert reg.get('reaxff2010').groups == {}


def test_builtin_type_sets_and_element_labels():
    ace = forcefields.get('ace')
    assert ace.group_type_ids('Fe') == [1, 2]
    assert ace.group_type_ids('O') == [3]
    assert ace.type_of_element('Fe') == 1
    assert ace.type_of_element('O') == 3
    reax = forcefields.get('reaxff2015')
    assert reax.group_type_ids('Fe') == [1]
    assert reax.type_of_element('O') == 2


def test_builtin_timestep_render_equals_todays_literal():
    for name, preset in PRESET_KEY.items():
        entry = forcefields.get(name)
        literal = test_prep_baseline.EXPECTED_FF_PRESETS[preset]
        assert repr(entry.timestep_native()) == repr(literal['dt']), name
        assert repr(entry.damping_native()) == repr(literal['T_damp']), name
    assert repr(forcefields.get('ace').timestep_native()) == '0.00025'
    assert repr(forcefields.get('reaxff2010').timestep_native()) == '0.25'


def test_timestep_native_string_overrides_conversion():
    data = _label_entry(units='metal', atom_style='atomic')
    del data['timestep_fs']
    del data['types'][0]['charge_e']
    data['timestep_native'] = '0.00025'
    entry = forcefields.load_text(json.dumps(data), 'native.json')
    assert repr(entry.timestep_native()) == '0.00025'
    assert abs(entry.timestep_fs - 0.25) < 1e-12
    lj = _label_entry(units='lj', atom_style='atomic')
    del lj['timestep_fs']
    del lj['types'][0]['charge_e']
    for item in lj['types']:
        item['mass_reduced'] = item.pop('mass_amu')
    lj['timestep_native'] = '0.005'
    entry = forcefields.load_text(json.dumps(lj), 'lj.json')
    assert entry.timestep_native() == 0.005
    assert entry.timestep_fs is None
    assert entry.masses() == {1: 10.0, 2: 20.0}


def test_builtin_protocol_and_site_defaults_hold_todays_values():
    for name, preset in PRESET_KEY.items():
        entry = forcefields.get(name)
        literal = test_prep_baseline.EXPECTED_FF_PRESETS[preset]
        protocol = entry.protocol_defaults
        for key in ('eq_ps', 'ox_ps', 'spin_ps', 'thermo_interval', 'dump_interval'):
            assert protocol[key] == literal[key], (name, key)
            assert type(protocol[key]) is type(literal[key]), (name, key)
        assert protocol['thermo_fields'] == literal['thermo_fields']
        minimize = protocol['minimize']
        for short, key in (
            ('etol', 'min_etol'),
            ('ftol', 'min_ftol'),
            ('maxiter', 'min_maxiter'),
            ('maxeval', 'min_maxeval'),
        ):
            assert minimize[short] == literal[key], (name, key)
        site = entry.site_defaults
        for key in ('ncpus', 'memory_gb', 'walltime_hr'):
            assert site[key] == literal[key], (name, key)
        for key in ('nproc_x', 'nproc_y'):
            assert site.get(key) == literal[key], (name, key)


def test_builtin_extra_lines_and_output():
    ace = forcefields.get('ace')
    assert ace.output['dump_element'] is True
    assert ace.extra_lines == {}
    for name in ('reaxff2010', 'reaxff2015'):
        entry = forcefields.get(name)
        assert entry.output['dump_element'] is False
        assert entry.extra_lines == {
            'after_pair': ['fix qeq all qeq/reaxff 10 0.0 10.0 1.0e-6 reaxff']
        }


def test_unknown_keys_are_errors():
    _expect_error(_mutated(lambda d: d.update(bogus=1)), 'bogus', 'unknown key')
    _expect_error(
        _mutated(lambda d: d['types'][0].update(bogus=1)), 'types[0]', 'bogus'
    )
    _expect_error(_mutated(lambda d: d['output'].update(bogus=1)), 'output', 'bogus')
    _expect_error(
        _mutated(lambda d: d['protocol_defaults']['minimize'].update(bogus=1)),
        'minimize',
        'bogus',
    )
    _expect_error(
        _mutated(lambda d: d['site_defaults'].update(bogus=1)), 'site_defaults', 'bogus'
    )
    _expect_error(
        _mutated(lambda d: d['thermostat_damping'].update(bogus=1)),
        'thermostat_damping',
        'bogus',
    )


def test_missing_required_key_is_error():
    for key in ('name', 'types', 'pair_style', 'pair_coeff', 'units', 'family'):
        data = _builtin_dict()
        del data[key]
        _expect_error(data, key, 'missing')


def test_schema_version_is_checked():
    for bad in (2, 0, '1', True, None):
        _expect_error(
            _mutated(lambda d, b=bad: d.update(schema_version=b)), 'schema_version'
        )


def test_bad_names_and_aliases():
    for bad in ('Ace', 'ace-feo', '', 'a b', 5, None):
        _expect_error(_mutated(lambda d, b=bad: d.update(name=b)), 'name')
    _expect_error(_mutated(lambda d: d.update(aliases=['Bad'])), 'aliases')
    _expect_error(_mutated(lambda d: d.update(aliases=['ace_feo'])), 'aliases')
    _expect_error(_mutated(lambda d: d.update(aliases=['x', 'x'])), 'aliases')
    _expect_error(_mutated(lambda d: d.update(aliases='ace')), 'aliases')
    _expect_error(_mutated(lambda d: d.update(short_name='Bad Name')), 'short_name')
    _expect_error(_mutated(lambda d: d.update(family='bogus')), 'family')


def test_units_and_atom_style_must_be_supported():
    _expect_error(_mutated(lambda d: d.update(units='si')), 'units', 'si')
    for style in ('full', 'molecular', 'bond', 'nonsense'):
        _expect_error(
            _mutated(lambda d, s=style: d.update(atom_style=s)),
            'atom_style',
            'not supported by prep yet',
        )


def test_type_ids_must_be_contiguous_and_unique():
    def gap(d):
        d['types'][2]['type'] = 4

    def duplicate(d):
        d['types'][2]['type'] = 1

    def zero(d):
        d['types'][0]['type'] = 0

    _expect_error(_mutated(gap), 'contiguous')
    _expect_error(_mutated(duplicate), 'duplicate type id')
    _expect_error(_mutated(zero), 'types[0].type')
    _expect_error(_mutated(lambda d: d.update(types=[])), 'types')


def test_timestep_fields_are_exclusive():
    _expect_error(
        _mutated(lambda d: d.update(timestep_native='0.00025')), 'exactly one'
    )
    _expect_error(_mutated(lambda d: d.pop('timestep_fs')), 'exactly one')
    _expect_error(_mutated(lambda d: d.update(timestep_fs=0)), 'timestep_fs')
    _expect_error(_mutated(lambda d: d.update(timestep_fs=-0.25)), 'timestep_fs')
    _expect_error(_mutated(lambda d: d.update(timestep_fs='0.25')), 'timestep_fs')
    lj = _label_entry(units='lj', atom_style='atomic')
    del lj['types'][0]['charge_e']
    for item in lj['types']:
        item['mass_reduced'] = item.pop('mass_amu')
    _expect_error(lj, 'timestep_fs', 'lj')
    data = _builtin_dict()
    del data['timestep_fs']
    data['timestep_native'] = 'abc'
    _expect_error(data, 'timestep_native')
    data['timestep_native'] = '-1'
    _expect_error(data, 'timestep_native')


def test_mass_field_must_match_units():
    def wrong_for_metal(d):
        d['types'][0]['mass_reduced'] = d['types'][0].pop('mass_amu')

    def missing(d):
        del d['types'][1]['mass_amu']

    def both(d):
        d['types'][0]['mass_reduced'] = 1.0

    _expect_error(_mutated(wrong_for_metal), 'mass_reduced', 'not allowed')
    _expect_error(_mutated(missing), 'mass_amu')
    _expect_error(_mutated(both), 'mass_reduced')
    lj = _label_entry(units='lj', atom_style='atomic', timestep_native='0.005')
    del lj['timestep_fs']
    del lj['types'][0]['charge_e']
    _expect_error(lj, 'mass_amu', 'lj')


def test_nonfinite_or_nonpositive_values_are_errors():
    for bad in (0, -1.0, 'x', True):
        _expect_error(
            _mutated(lambda d, b=bad: d['types'][0].update(mass_amu=b)), 'mass_amu'
        )
        _expect_error(
            _mutated(lambda d, b=bad: d.update(cutoff_angstrom=b)), 'cutoff_angstrom'
        )
    text = json.dumps(_builtin_dict())
    _expect_error(
        text.replace('"cutoff_angstrom": 7.0', '"cutoff_angstrom": 1e999'),
        'cutoff_angstrom',
        'finite',
    )
    _expect_error(
        text.replace('"cutoff_angstrom": 7.0', '"cutoff_angstrom": NaN'), 'NaN'
    )
    _expect_error(
        text.replace('"timestep_fs": 0.25', '"timestep_fs": Infinity'), 'Infinity'
    )
    _expect_error(
        text.replace('"timestep_fs": 0.25', '"timestep_fs": 1e999'),
        'timestep_fs',
        'finite',
    )
    _expect_error(
        _mutated(lambda d: d['thermostat_damping'].update(fs=0)),
        'thermostat_damping.fs',
    )
    _expect_error(
        _mutated(lambda d: d['thermostat_damping'].update(expr=' ')),
        'thermostat_damping.expr',
    )


def test_charge_requires_charge_atom_style():
    _expect_error(
        _mutated(lambda d: d['types'][0].update(charge_e=0.1)), 'charge_e', 'atomic'
    )
    entry = forcefields.load_text(json.dumps(_label_entry()), 'c.json')
    assert entry.charges_e() == {1: 0.5, 2: 0.0}
    data = _label_entry()
    data['types'][0]['charge_e'] = 'x'
    _expect_error(data, 'charge_e')


def test_groups_are_validated_through_species_map():
    _expect_error(_mutated(lambda d: d['groups'].update(Fe=[1, 9])), 'groups.Fe', '9')
    _expect_error(_mutated(lambda d: d['groups'].update(Fe=[])), 'groups.Fe', 'empty')
    _expect_error(_mutated(lambda d: d['groups'].update(Fe=[True])), 'groups.Fe')
    _expect_error(_mutated(lambda d: d['groups'].update(Fe='12')), 'groups.Fe')
    _expect_error(
        _mutated(lambda d: d['groups'].update(O=[1, 2])), 'groups', 'Conflicting'
    )
    _expect_error(_mutated(lambda d: d.update(groups=[1])), 'groups')


def test_element_labels_must_target_type_labels():
    _expect_error(
        _mutated(lambda d: d['element_labels'].update(Fe='Fe')),
        'element_labels.Fe',
        'Fe_up',
    )
    _expect_error(_mutated(lambda d: d.update(element_labels=['Fe'])), 'element_labels')


def test_potential_paths_must_be_relative_and_inside():
    for bad in (
        '/abs/ff.yace',
        'C:\\ff.yace',
        '\\\\host\\ff',
        '../ff.yace',
        'a/../../b',
        'a\\..\\b',
        '',
    ):
        _expect_error(
            _mutated(lambda d, b=bad: d['potential_files']['main'].update(name=b)),
            'potential_files.main.name',
        )
    _expect_error(
        _mutated(lambda d: d['potential_files']['main'].update(kind='link')),
        'potential_files.main.kind',
    )
    _expect_error(
        _mutated(
            lambda d: d['potential_files'].update(Bad={'name': 'x', 'kind': 'file'})
        ),
        'potential_files',
    )
    data = _label_entry()
    data['potential_files']['dir1'] = {'name': 'sub/model', 'kind': 'dir'}
    forcefields.load_text(json.dumps(data), 'ok.json')


def test_pair_coeff_placeholders():
    _expect_error(
        _mutated(lambda d: d.update(pair_coeff=['* * @nosuch@ @slots@'])),
        'pair_coeff[0]',
        '@nosuch@',
    )
    _expect_error(
        _mutated(lambda d: d.update(pair_coeff=['* * @files.other@ @slots@'])),
        'pair_coeff[0]',
        '@files.other@',
    )
    _expect_error(
        _mutated(lambda d: d.update(pair_coeff=['* * @slots'])),
        'pair_coeff[0]',
        'unterminated',
    )
    _expect_error(_mutated(lambda d: d.update(pair_coeff='* *')), 'pair_coeff')
    _expect_error(_mutated(lambda d: d.update(pair_coeff=[3])), 'pair_coeff[0]')
    data = _label_entry(
        pair_coeff=['* * @files.main@ @slots@ @ntypes@ a@@b ${var} @@@slots@']
    )
    entry = forcefields.load_text(json.dumps(data), 'ph.json')
    assert entry.pair_coeff_lines() == ['* * ab.pot A B 2 a@b ${var} @A B']
    empty = _label_entry(pair_coeff=[])
    assert forcefields.load_text(json.dumps(empty), 'e.json').pair_coeff_lines() == []


def test_empty_pair_style_is_error():
    _expect_error(_mutated(lambda d: d.update(pair_style='')), 'pair_style')
    _expect_error(_mutated(lambda d: d.update(pair_style='  ')), 'pair_style')


def test_extra_lines_sections():
    _expect_error(
        _mutated(lambda d: d.update(extra_lines={'somewhere': ['x']})),
        'extra_lines',
        'somewhere',
    )
    _expect_error(
        _mutated(lambda d: d.update(extra_lines={'after_pair': 'x'})),
        'extra_lines.after_pair',
    )
    for section in ('after_atom_style', 'after_pair', 'after_regions', 'before_run'):
        data = _label_entry(extra_lines={section: ['a b']})
        forcefields.load_text(json.dumps(data), 'ok.json')


def test_protocol_and_site_values_are_checked():
    _expect_error(
        _mutated(lambda d: d['protocol_defaults'].update(eq_ps=-1)),
        'protocol_defaults.eq_ps',
    )
    _expect_error(
        _mutated(lambda d: d['protocol_defaults'].update(thermo_interval=0)),
        'protocol_defaults.thermo_interval',
    )
    _expect_error(
        _mutated(lambda d: d['protocol_defaults']['minimize'].update(maxiter=1.5)),
        'minimize.maxiter',
    )
    _expect_error(
        _mutated(lambda d: d['site_defaults'].update(ncpus=0)), 'site_defaults.ncpus'
    )


def test_output_block_and_defaults():
    _expect_error(
        _mutated(lambda d: d['output'].pop('dump_fields')), 'output', 'dump_fields'
    )
    _expect_error(
        _mutated(lambda d: d['output'].update(dump_element='yes')),
        'output.dump_element',
    )
    entry = forcefields.load_text(json.dumps(_label_entry()), 'd.json')
    assert entry.output == {'dump_fields': 'id type x y z', 'dump_element': False}
    assert entry.reference == ''


def test_json_level_errors():
    _expect_error('{not json', 'invalid JSON')
    _expect_error('[1, 2]', 'must be an object')
    _expect_error('{"name": "a", "name": "b"}', 'duplicate key')
    with tempfile.TemporaryDirectory() as tmp:
        missing = os.path.join(tmp, 'absent.json')
        try:
            forcefields.load_file(missing)
        except ForceFieldError as exc:
            assert missing in str(exc)
        else:
            raise AssertionError('missing file did not raise')
        binary = os.path.join(tmp, 'bad.json')
        with open(binary, 'wb') as handle:
            handle.write(b'\xff\xfe\x00')
        try:
            forcefields.load_file(binary)
        except ForceFieldError as exc:
            assert binary in str(exc)
        else:
            raise AssertionError('undecodable file did not raise')


def test_made_up_labels_load_and_resolve():
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, 'ab.json', _label_entry())
        reg = forcefields.build_registry([path], directories=[])
        entry = reg.get('ab_test')
        assert entry.source == path
        assert entry.type_labels() == {1: 'A', 2: 'B'}
        assert entry.slots() == ['A', 'B']
        assert entry.group_type_ids('AB') == [1, 2]
        assert entry.group_type_ids('X') == [1]
        assert entry.group_type_ids('Y') == [2]
        assert entry.type_of_element('X') == 1
        assert entry.type_of_element('A') == 1
        assert entry.species_map().resolve('AB') == frozenset({1, 2})
        assert entry.pair_coeff_lines() == ['* * ab.pot A B']
        assert entry.masses() == {1: 10.0, 2: 20.0}
        assert entry.timestep_native() == 0.5
        assert entry.damping_native() == 50.0
        for symbol in ('Fe', 'O', 'Q'):
            try:
                entry.type_of_element(symbol)
            except ForceFieldError:
                pass
            else:
                raise AssertionError(symbol)
        text = json.dumps(entry.to_dict())
        assert 'Fe' not in text and '"O"' not in text


def test_adr_argon_example_loads():
    data = {
        'schema_version': 1,
        'name': 'lj_argon',
        'family': 'generic',
        'label': 'LJ argon',
        'short_name': 'ar',
        'units': 'metal',
        'atom_style': 'atomic',
        'types': [{'type': 1, 'label': 'Ar', 'slot': 'Ar', 'mass_amu': 39.948}],
        'pair_style': 'lj/cut 8.5',
        'pair_coeff': ['1 1 0.0103 3.405'],
        'timestep_fs': 5.0,
        'thermostat_damping': {'expr': '100.0*${dt}', 'fs': 500.0},
        'cutoff_angstrom': 8.5,
    }
    entry = forcefields.load_text(json.dumps(data), 'argon.json')
    assert entry.timestep_native() == 0.005
    assert entry.pair_coeff_lines() == ['1 1 0.0103 3.405']


def test_user_entry_cannot_shadow_builtin_names_or_aliases():
    with tempfile.TemporaryDirectory() as tmp:
        for index, changes in enumerate(
            (
                {'name': 'ace_feo'},
                {'name': 'mine', 'aliases': ['ace']},
                {'name': 'mine', 'aliases': ['reaxff2010']},
            )
        ):
            path = _write(tmp, f's{index}.json', _label_entry(**changes))
            try:
                forcefields.build_registry([path], directories=[])
            except ForceFieldError as exc:
                text = str(exc)
                assert path in text, text
                assert 'builtin:' in text, text
                assert 'shadowing' in text, text
            else:
                raise AssertionError(changes)


def test_user_entries_cannot_collide_with_each_other():
    with tempfile.TemporaryDirectory() as tmp:
        first = _write(tmp, 'one.json', _label_entry(name='dup_a'))
        second = _write(tmp, 'two.json', _label_entry(name='dup_b', aliases=['dup_a']))
        try:
            forcefields.build_registry([first, second], directories=[])
        except ForceFieldError as exc:
            text = str(exc)
            assert first in text and second in text, text
        else:
            raise AssertionError('collision not detected')
        again = forcefields.build_registry([first, first], directories=[])
        assert again.names().count('dup_a') == 1


def test_lookup_is_case_insensitive_for_user_entries():
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, 'ab.json', _label_entry())
        reg = forcefields.build_registry([path], directories=[])
        assert reg.get('AB_TEST') is reg.get('ab_test')


def test_ff_path_directories_and_no_implicit_scan():
    with tempfile.TemporaryDirectory() as tmp:
        one = os.path.join(tmp, 'one')
        two = os.path.join(tmp, 'two')
        os.mkdir(one)
        os.mkdir(two)
        _write(one, 'a.json', _label_entry(name='dir_a'))
        _write(one, 'notes.txt', 'not json')
        _write(two, 'b.json', _label_entry(name='dir_b'))
        os.mkdir(os.path.join(two, 'nested.json'))
        nested = os.path.join(two, 'sub')
        os.mkdir(nested)
        _write(nested, 'c.json', _label_entry(name='dir_c'))
        env = {forcefields.ENV_PATH: os.pathsep.join([one, '', two])}
        assert forcefields.env_directories(env) == [one, two]
        reg = forcefields.build_registry(environ=env)
        assert reg.names() == [
            'ace_feo',
            'dir_a',
            'dir_b',
            'reaxff2010',
            'reaxff2015',
        ]
        assert forcefields.names(environ=env) == reg.names()
        assert forcefields.get('dir_a', environ=env).source == os.path.join(
            one, 'a.json'
        )
        assert forcefields.build_registry(environ={}).names() == [
            'ace_feo',
            'reaxff2010',
            'reaxff2015',
        ]
        _write(tmp, 'cwd_entry.json', _label_entry(name='cwd_entry'))
        old = os.getcwd()
        os.chdir(tmp)
        try:
            assert 'cwd_entry' not in forcefields.build_registry(environ={}).names()
        finally:
            os.chdir(old)
        missing = {forcefields.ENV_PATH: os.path.join(tmp, 'nope')}
        try:
            forcefields.build_registry(environ=missing)
        except ForceFieldError as exc:
            assert 'not a directory' in str(exc)
        else:
            raise AssertionError('missing directory did not raise')


def test_ff_path_conflict_with_builtin_and_ff_file():
    with tempfile.TemporaryDirectory() as tmp:
        _write(tmp, 'x.json', _label_entry(name='ace'))
        try:
            forcefields.build_registry(environ={forcefields.ENV_PATH: tmp})
        except ForceFieldError as exc:
            assert os.path.join(tmp, 'x.json') in str(exc)
        else:
            raise AssertionError('alias collision not detected')
        other = os.path.join(tmp, 'other')
        os.mkdir(other)
        _write(other, 'y.json', _label_entry(name='same'))
        explicit = _write(tmp, 'z.json', _label_entry(name='same'))
        try:
            forcefields.build_registry(
                [explicit], environ={forcefields.ENV_PATH: other}
            )
        except ForceFieldError as exc:
            text = str(exc)
            assert explicit in text and os.path.join(other, 'y.json') in text
        else:
            raise AssertionError('collision not detected')


def test_failed_user_file_does_not_change_the_cached_builtins():
    with tempfile.TemporaryDirectory() as tmp:
        path = _write(tmp, 'ab.json', _label_entry())
        forcefields.build_registry([path], directories=[])
        assert forcefields.builtin_registry().names() == [
            'ace_feo',
            'reaxff2010',
            'reaxff2015',
        ]


def test_describe_is_sha256_of_canonical_json():
    entry = forcefields.get('ace')
    data = _builtin_dict('ace_feo')
    canonical = json.dumps(
        data, sort_keys=True, separators=(',', ':'), ensure_ascii=True
    )
    expected = hashlib.sha256(canonical.encode('utf-8')).hexdigest()
    assert entry.sha256() == expected
    assert forcefields.describe('ace') == expected
    assert forcefields.describe('ace_feo') == expected
    assert forcefields.canonical_json(data) == canonical
    assert re.fullmatch(r'[0-9a-f]{64}', expected)
    assert len({forcefields.describe(n) for n in forcefields.names()}) == 3


def test_describe_ignores_layout_and_tracks_content():
    data = _label_entry()
    reordered = json.dumps(dict(reversed(list(data.items()))), indent=4)
    one = forcefields.load_text(json.dumps(data), 'one.json')
    two = forcefields.load_text(reordered, 'two.json')
    assert one.sha256() == two.sha256()
    changed = _label_entry(cutoff_angstrom=5.5)
    assert forcefields.load_text(json.dumps(changed), 'c.json').sha256() != one.sha256()


def test_entries_are_not_mutable_through_accessors():
    entry = forcefields.get('ace')
    entry.types[0]['label'] = 'changed'
    entry.groups['Fe'].append(9)
    entry.protocol_defaults['eq_ps'] = 1
    entry.to_dict()['name'] = 'changed'
    entry.potential_files['main']['name'] = 'changed'
    again = forcefields.get('ace')
    assert again.type_labels()[1] == 'Fe_up'
    assert again.groups == {'Fe': [1, 2]}
    assert again.protocol_defaults['eq_ps'] == 100
    assert again.name == 'ace_feo'
    assert again.potential_files['main']['name'] == 'ACE_Fe-O.yace'


def test_builtin_files_are_listed_in_package_data():
    with open(os.path.join(ROOT, 'pyproject.toml'), encoding='utf-8') as handle:
        text = handle.read()
    assert '"lammpkeeper.forcefields"' in re.search(
        r'^packages = \[(.*)\]$', text, re.M
    ).group(1)
    assert re.search(
        r'\[tool\.setuptools\.package-data\]\s+"lammpkeeper\.forcefields" = \["builtin/\*\.json"\]',
        text,
    )
    shipped = sorted(n for n in os.listdir(BUILTIN_DIR) if n.endswith('.json'))
    assert shipped == ['ace_feo.json', 'reaxff2010.json', 'reaxff2015.json']


def test_builtins_load_from_an_uninstalled_copy_of_the_tree():
    with tempfile.TemporaryDirectory() as tmp:
        copy_root = os.path.join(tmp, 'tree')
        shutil.copytree(
            os.path.join(ROOT, 'lammpkeeper'),
            os.path.join(copy_root, 'lammpkeeper'),
            ignore=shutil.ignore_patterns('__pycache__', '*.so'),
        )
        code = (
            'import sys\n'
            'sys.path.insert(0, sys.argv[1])\n'
            'import lammpkeeper.forcefields as f\n'
            'print(f.__file__)\n'
            'print(",".join(f.names()))\n'
            'print(f.describe("ace"))\n'
        )
        elsewhere = os.path.join(tmp, 'elsewhere')
        os.mkdir(elsewhere)
        out = subprocess.run(
            [sys.executable, '-I', '-c', code, copy_root],
            cwd=elsewhere,
            capture_output=True,
            text=True,
        )
        assert out.returncode == 0, out.stderr
        lines = out.stdout.split()
        assert lines[0].startswith(copy_root), lines[0]
        assert lines[1] == 'ace_feo,reaxff2010,reaxff2015'
        assert lines[2] == forcefields.describe('ace')
        shutil.rmtree(os.path.join(copy_root, 'lammpkeeper', 'forcefields', 'builtin'))
        broken = subprocess.run(
            [sys.executable, '-I', '-c', code, copy_root],
            cwd=elsewhere,
            capture_output=True,
            text=True,
        )
        assert broken.returncode != 0
        assert 'ForceFieldError' in broken.stderr, broken.stderr
        assert 'missing from this installation' in broken.stderr


def test_role_type_ids_use_the_group_holding_the_element_type():
    ace = forcefields.get('ace')
    assert ace.role_type_ids('Fe') == [1, 2]
    assert ace.role_type_ids('O') == [3]
    assert forcefields.get('reaxff2010').role_type_ids('Fe') == [1]
    data = _label_entry(
        types=[
            {'type': 1, 'label': 'B', 'slot': 'B', 'mass_amu': 20.0, 'charge_e': 0.0},
            {'type': 2, 'label': 'A_up', 'slot': 'A', 'mass_amu': 10.0},
            {'type': 3, 'label': 'A_dn', 'slot': 'C', 'mass_amu': 10.0},
        ],
        groups={'M': [2, 3]},
        element_labels={'X': 'A_up', 'Y': 'B'},
    )
    entry = forcefields.load_text(json.dumps(data), 'roles.json')
    assert entry.role_type_ids('X') == [2, 3]
    assert entry.role_type_ids('Y') == [1]
    data['groups'] = {'M': [2, 3], 'N': [1, 2]}
    overlapping = forcefields.load_text(json.dumps(data), 'overlap.json')
    try:
        overlapping.role_type_ids('X')
    except ForceFieldError as exc:
        assert 'several groups' in str(exc)
    else:
        raise AssertionError('ambiguous role was accepted')
