import json

import _util
import test_prep_baseline

from lammpkeeper import forcefields
from lammps_pre import state as state_module
from lammps_pre.state import (
    FF_ENTRIES,
    FF_PRESETS,
    LEGACY_PRESET_NAMES,
    WALL_CUTOFF,
    PreState,
    _preset_from_entry,
)

ROOT = _util.REPO_ROOT


def _ace_json():
    with open(
        f'{ROOT}/lammpkeeper/forcefields/builtin/ace_feo.json', encoding='utf-8'
    ) as handle:
        return json.load(handle)


def test_view_has_the_legacy_keys_and_shape():
    expected = test_prep_baseline.EXPECTED_FF_PRESETS
    assert (
        tuple(FF_PRESETS) == LEGACY_PRESET_NAMES == ('ace', 'reaxff2010', 'reaxff2015')
    )
    assert tuple(FF_ENTRIES) == LEGACY_PRESET_NAMES
    for name in expected:
        assert list(FF_PRESETS[name]) == list(expected[name]), name
        assert FF_PRESETS[name] == expected[name], name
        for key, value in expected[name].items():
            assert type(FF_PRESETS[name][key]) is type(value), (name, key)
    assert WALL_CUTOFF == 7.0


def test_view_is_built_from_the_registry_entries():
    registry = forcefields.builtin_registry()
    for name in LEGACY_PRESET_NAMES:
        assert FF_ENTRIES[name].sha256() == registry.get(name).sha256()
        assert _preset_from_entry(registry.get(name)) == FF_PRESETS[name]
    assert FF_ENTRIES['ace'].name == 'ace_feo'
    data = _ace_json()
    data['name'] = 'ace_changed'
    data['aliases'] = []
    data['cutoff_angstrom'] = 6.5
    data['timestep_fs'] = 0.5
    data['thermostat_damping'] = {'expr': '0.2', 'fs': 200.0}
    data['protocol_defaults']['eq_ps'] = 7
    data['potential_files']['main']['name'] = 'other.yace'
    changed = _preset_from_entry(forcefields.load_text(json.dumps(data), 'c.json'))
    assert changed['rc'] == 6.5
    assert changed['dt'] == 0.0005
    assert changed['dt_display_fs'] == 0.5
    assert changed['T_damp'] == 0.2
    assert changed['eq_ps'] == 7
    assert changed['potential_file'] == 'other.yace'
    assert changed['pair_coeff'] == '* * other.yace Fe Mn O'


def test_view_omits_absent_optional_defaults_but_keeps_nproc_none():
    data = _ace_json()
    data['name'] = 'bare'
    data['aliases'] = []
    del data['protocol_defaults']
    del data['site_defaults']
    del data['potential_files']
    data['pair_coeff'] = ['* * @slots@']
    preset = _preset_from_entry(forcefields.load_text(json.dumps(data), 'b.json'))
    for key in ('eq_ps', 'ncpus', 'min_etol', 'thermo_fields', 'potential_file'):
        assert key not in preset, key
    assert preset['nproc_x'] is None and preset['nproc_y'] is None
    assert preset['pair_coeff'] == '* * Fe Mn O'


def test_set_ff_shares_the_view_objects_and_exposes_the_entry():
    first = PreState()
    second = PreState()
    assert first.forcefield == 'reaxff2010'
    assert first.ff is FF_PRESETS['reaxff2010']
    assert first.ff_entry is FF_ENTRIES['reaxff2010']
    assert first.set_ff('ace') is True
    assert second.set_ff('ACE') is True
    assert first.forcefield == second.forcefield == 'ace'
    assert first.ff is second.ff is FF_PRESETS['ace']
    assert first.ff_entry is second.ff_entry is FF_ENTRIES['ace']
    assert first.ff_entry.name == 'ace_feo'
    assert first.ff['atom_types'] is FF_PRESETS['ace']['atom_types']


def test_set_ff_rejects_unknown_and_registry_only_names_without_side_effects():
    state = PreState()
    assert state.set_ff('ace')
    for name in ('ace_feo', 'nosuch', '', 'reaxff'):
        assert state.set_ff(name) is False, name
        assert state.forcefield == 'ace'
        assert state.ff is FF_PRESETS['ace']
        assert state.ff_entry is FF_ENTRIES['ace']
    assert set(forcefields.builtin_registry().known_names()) > set(FF_PRESETS)


def test_reset_restores_the_default_force_field():
    state = PreState()
    state.set_ff('ace')
    state.reset()
    assert state.forcefield == 'reaxff2010'
    assert state.ff is FF_PRESETS['reaxff2010']
    assert state.ff_entry is FF_ENTRIES['reaxff2010']


def test_state_module_keeps_its_legacy_names():
    for name in ('FF_PRESETS', 'WALL_CUTOFF', 'ACE_ELEMENTS', 'PreState'):
        assert hasattr(state_module, name), name
    assert state_module.ACE_ELEMENTS == 'Fe Mn O'


def test_entry_of_resolves_legacy_shaped_states():
    from types import SimpleNamespace

    from lammps_pre.state import entry_of, family_of

    for name in LEGACY_PRESET_NAMES:
        stub = SimpleNamespace(ff=FF_PRESETS[name])
        assert entry_of(stub) is FF_ENTRIES[name]
        copy_stub = SimpleNamespace(ff=dict(FF_PRESETS[name]))
        assert entry_of(copy_stub) is FF_ENTRIES[name]
    assert family_of(SimpleNamespace(ff=FF_PRESETS['ace'])) == 'ace'
    assert family_of(SimpleNamespace(ff={})) is None
    try:
        entry_of(SimpleNamespace(ff={'label': 'other'}))
    except ValueError as exc:
        assert 'neither a force-field entry' in str(exc)
    else:
        raise AssertionError('unknown preset dictionary was accepted')
    state = PreState()
    state.forcefield = None
    state._ff_preset = {}
    state._ff_entry = None
    assert family_of(state) is None
