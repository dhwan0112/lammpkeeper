import math
import re
from numbers import Integral, Real
from pathlib import PurePosixPath, PureWindowsPath

from lammpkeeper.core import SpeciesMap

SCHEMA_VERSION = 1
NAME_PATTERN = re.compile(r'[a-z0-9_]+')
FAMILIES = ('ace', 'reaxff', 'hdnnp', 'generic')
UNITS = ('metal', 'real', 'lj')
ATOM_STYLES = ('atomic', 'charge')
POTENTIAL_KINDS = ('file', 'dir')
EXTRA_SECTIONS = ('after_atom_style', 'after_pair', 'after_regions', 'before_run')
PLACEHOLDER_FIXED = ('slots', 'ntypes')
DEFAULT_OUTPUT = {'dump_fields': 'id type x y z', 'dump_element': False}

REQUIRED_KEYS = (
    'schema_version',
    'name',
    'family',
    'label',
    'short_name',
    'units',
    'atom_style',
    'types',
    'pair_style',
    'pair_coeff',
    'thermostat_damping',
    'cutoff_angstrom',
)
OPTIONAL_KEYS = (
    'aliases',
    'reference',
    'groups',
    'element_labels',
    'potential_files',
    'extra_lines',
    'timestep_fs',
    'timestep_native',
    'output',
    'protocol_defaults',
    'site_defaults',
)
TYPE_KEYS = ('type', 'label', 'slot', 'mass_amu', 'mass_reduced', 'charge_e')
PROTOCOL_KEYS = (
    'eq_ps',
    'ox_ps',
    'spin_ps',
    'minimize',
    'thermo_interval',
    'dump_interval',
    'thermo_fields',
)
MINIMIZE_KEYS = ('etol', 'ftol', 'maxiter', 'maxeval')
SITE_KEYS = ('ncpus', 'memory_gb', 'walltime_hr', 'nproc_x', 'nproc_y')
OUTPUT_KEYS = ('dump_fields', 'thermo_fields_extra', 'dump_element')
DAMPING_KEYS = ('expr', 'fs')
POTENTIAL_KEYS = ('name', 'kind')


class ForceFieldError(ValueError):
    pass


def _fail(source, field, message):
    raise ForceFieldError(f'{source}: {field}: {message}')


def _is_int(value):
    return isinstance(value, Integral) and not isinstance(value, bool)


def _is_number(value):
    return isinstance(value, Real) and not isinstance(value, bool)


def _check_keys(source, field, mapping, allowed, required=()):
    if not isinstance(mapping, dict):
        _fail(source, field, 'must be an object')
    for key in mapping:
        if key not in allowed:
            _fail(source, field, f'unknown key {key!r}')
    for key in required:
        if key not in mapping:
            _fail(source, field, f'missing required key {key!r}')


def _text(source, field, value):
    if not isinstance(value, str) or not value.strip():
        _fail(source, field, 'must be a nonblank string')
    return value


def _positive_number(source, field, value):
    if not _is_number(value):
        _fail(source, field, f'must be a number, got {value!r}')
    if not math.isfinite(value) or value <= 0:
        _fail(source, field, f'must be finite and positive, got {value!r}')
    return value


def _nonnegative_number(source, field, value):
    if not _is_number(value):
        _fail(source, field, f'must be a number, got {value!r}')
    if not math.isfinite(value) or value < 0:
        _fail(source, field, f'must be finite and nonnegative, got {value!r}')
    return value


def _positive_int(source, field, value):
    if not _is_int(value) or value <= 0:
        _fail(source, field, f'must be a positive integer, got {value!r}')
    return value


def _name(source, field, value):
    if not isinstance(value, str) or not NAME_PATTERN.fullmatch(value):
        _fail(source, field, f'{value!r} does not match [a-z0-9_]+')
    return value


def _relative_path(source, field, value):
    _text(source, field, value)
    if (
        value.startswith(('/', '\\'))
        or PurePosixPath(value).is_absolute()
        or PureWindowsPath(value).is_absolute()
        or PureWindowsPath(value).drive
    ):
        _fail(source, field, f'{value!r} must be relative to the output directory')
    if '..' in re.split(r'[\\/]', value):
        _fail(source, field, f'{value!r} must not contain ..')
    return value


def _validate_types(source, data):
    types = data['types']
    if not isinstance(types, list) or not types:
        _fail(source, 'types', 'must be a nonempty list')
    seen = set()
    for index, item in enumerate(types):
        field = f'types[{index}]'
        _check_keys(source, field, item, TYPE_KEYS, ('type', 'label', 'slot'))
        type_id = item['type']
        if not _is_int(type_id) or type_id <= 0:
            _fail(
                source, f'{field}.type', f'must be a positive integer, got {type_id!r}'
            )
        if type_id in seen:
            _fail(source, f'{field}.type', f'duplicate type id {type_id}')
        seen.add(type_id)
        _text(source, f'{field}.label', item['label'])
        slot = _text(source, f'{field}.slot', item['slot'])
        if slot != slot.strip() or re.search(r'\s', slot):
            _fail(source, f'{field}.slot', f'{slot!r} must not contain whitespace')
        mass_key = 'mass_reduced' if data['units'] == 'lj' else 'mass_amu'
        other_key = 'mass_amu' if data['units'] == 'lj' else 'mass_reduced'
        if other_key in item:
            _fail(
                source,
                f'{field}.{other_key}',
                f'not allowed with units {data["units"]}; use {mass_key}',
            )
        if mass_key not in item:
            _fail(source, field, f'units {data["units"]} needs {mass_key}')
        _positive_number(source, f'{field}.{mass_key}', item[mass_key])
        if 'charge_e' in item:
            if data['atom_style'] == 'atomic':
                _fail(source, f'{field}.charge_e', 'not allowed with atom_style atomic')
            charge = item['charge_e']
            if not _is_number(charge) or not math.isfinite(charge):
                _fail(
                    source,
                    f'{field}.charge_e',
                    f'must be a finite number, got {charge!r}',
                )
    if seen != set(range(1, len(types) + 1)):
        _fail(
            source,
            'types',
            f'type ids must be contiguous 1..{len(types)}, got {sorted(seen)}',
        )


def _validate_groups(source, data):
    groups = data.get('groups')
    atom_types = {item['type']: item['label'] for item in data['types']}
    if groups is None:
        return
    if not isinstance(groups, dict):
        _fail(source, 'groups', 'must be an object')
    for name, members in groups.items():
        if not isinstance(members, list):
            _fail(source, f'groups.{name}', 'must be a list of type ids')
        if not members:
            _fail(source, f'groups.{name}', 'must not be empty')
        for member in members:
            if not _is_int(member):
                _fail(source, f'groups.{name}', f'member {member!r} is not a type id')
            if member not in atom_types:
                _fail(
                    source,
                    f'groups.{name}',
                    f'member {member} is not a type id of this entry',
                )
    try:
        SpeciesMap.from_atom_types(atom_types, groups=groups)
    except ValueError as exc:
        _fail(source, 'groups', str(exc))


def _validate_element_labels(source, data):
    mapping = data.get('element_labels')
    if mapping is None:
        return
    if not isinstance(mapping, dict):
        _fail(source, 'element_labels', 'must be an object')
    labels = {item['label'] for item in data['types']}
    for symbol, target in mapping.items():
        _text(source, 'element_labels', symbol)
        if target not in labels:
            _fail(
                source,
                f'element_labels.{symbol}',
                f'target {target!r} is not a type label; labels are {sorted(labels)}',
            )


def _validate_potentials(source, data):
    potentials = data.get('potential_files', {})
    if not isinstance(potentials, dict):
        _fail(source, 'potential_files', 'must be an object')
    for key, item in potentials.items():
        field = f'potential_files.{key}'
        _name(source, field, key)
        _check_keys(source, field, item, POTENTIAL_KEYS, POTENTIAL_KEYS)
        _relative_path(source, f'{field}.name', item['name'])
        if item['kind'] not in POTENTIAL_KINDS:
            _fail(source, f'{field}.kind', f'must be one of {list(POTENTIAL_KINDS)}')
    return potentials


def placeholders(text, source='<text>', field='pair_coeff', files=()):
    tokens = []
    index = 0
    while index < len(text):
        if text[index] != '@':
            index += 1
            continue
        if text.startswith('@@', index):
            index += 2
            continue
        end = text.find('@', index + 1)
        if end < 0:
            _fail(source, field, f'unterminated placeholder in {text!r}')
        token = text[index + 1 : end]
        if token.startswith('files.'):
            if token[len('files.') :] not in files:
                _fail(
                    source,
                    field,
                    f'unknown placeholder @{token}@; potential_files has {sorted(files)}',
                )
        elif token not in PLACEHOLDER_FIXED:
            _fail(source, field, f'unknown placeholder @{token}@')
        tokens.append(token)
        index = end + 1
    return tokens


def _validate_pair(source, data, potentials):
    _text(source, 'pair_style', data['pair_style'])
    lines = data['pair_coeff']
    if not isinstance(lines, list):
        _fail(source, 'pair_coeff', 'must be a list of strings')
    for index, line in enumerate(lines):
        if not isinstance(line, str):
            _fail(source, f'pair_coeff[{index}]', 'must be a string')
        placeholders(line, source, f'pair_coeff[{index}]', potentials)


def _validate_extra_lines(source, data):
    extra = data.get('extra_lines', {})
    if not isinstance(extra, dict):
        _fail(source, 'extra_lines', 'must be an object')
    for section, lines in extra.items():
        if section not in EXTRA_SECTIONS:
            _fail(
                source,
                'extra_lines',
                f'unknown section {section!r}; sections are {list(EXTRA_SECTIONS)}',
            )
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            _fail(source, f'extra_lines.{section}', 'must be a list of strings')


def _validate_timestep(source, data):
    has_fs = 'timestep_fs' in data
    has_native = 'timestep_native' in data
    if has_fs == has_native:
        _fail(
            source, 'timestep_fs', 'give exactly one of timestep_fs and timestep_native'
        )
    if has_fs:
        if data['units'] == 'lj':
            _fail(
                source, 'timestep_fs', 'not allowed with units lj; use timestep_native'
            )
        _positive_number(source, 'timestep_fs', data['timestep_fs'])
    else:
        text = data['timestep_native']
        if not isinstance(text, str):
            _fail(source, 'timestep_native', 'must be a string')
        try:
            value = float(text)
        except ValueError:
            _fail(source, 'timestep_native', f'{text!r} is not a number')
        _positive_number(source, 'timestep_native', value)


def _validate_damping(source, data):
    damping = data['thermostat_damping']
    _check_keys(source, 'thermostat_damping', damping, DAMPING_KEYS, DAMPING_KEYS)
    _text(source, 'thermostat_damping.expr', damping['expr'])
    _positive_number(source, 'thermostat_damping.fs', damping['fs'])


def _validate_output(source, data):
    if 'output' not in data:
        return
    output = data['output']
    _check_keys(source, 'output', output, OUTPUT_KEYS, ('dump_fields',))
    _text(source, 'output.dump_fields', output['dump_fields'])
    if 'thermo_fields_extra' in output:
        _text(source, 'output.thermo_fields_extra', output['thermo_fields_extra'])
    if 'dump_element' in output and not isinstance(output['dump_element'], bool):
        _fail(source, 'output.dump_element', 'must be true or false')


def _validate_protocol(source, data):
    if 'protocol_defaults' not in data:
        return
    protocol = data['protocol_defaults']
    _check_keys(source, 'protocol_defaults', protocol, PROTOCOL_KEYS)
    for key in ('eq_ps', 'ox_ps', 'spin_ps'):
        if key in protocol:
            _nonnegative_number(source, f'protocol_defaults.{key}', protocol[key])
    for key in ('thermo_interval', 'dump_interval'):
        if key in protocol:
            _positive_int(source, f'protocol_defaults.{key}', protocol[key])
    if 'thermo_fields' in protocol:
        _text(source, 'protocol_defaults.thermo_fields', protocol['thermo_fields'])
    if 'minimize' in protocol:
        minimize = protocol['minimize']
        _check_keys(source, 'protocol_defaults.minimize', minimize, MINIMIZE_KEYS)
        for key in ('etol', 'ftol'):
            if key in minimize:
                _nonnegative_number(
                    source, f'protocol_defaults.minimize.{key}', minimize[key]
                )
        for key in ('maxiter', 'maxeval'):
            if key in minimize:
                _positive_int(
                    source, f'protocol_defaults.minimize.{key}', minimize[key]
                )


def _validate_site(source, data):
    if 'site_defaults' not in data:
        return
    site = data['site_defaults']
    _check_keys(source, 'site_defaults', site, SITE_KEYS)
    for key, value in site.items():
        _positive_int(source, f'site_defaults.{key}', value)


def validate(data, source='<entry>'):
    _check_keys(source, '<entry>', data, REQUIRED_KEYS + OPTIONAL_KEYS, REQUIRED_KEYS)
    version = data['schema_version']
    if not _is_int(version) or version != SCHEMA_VERSION:
        _fail(source, 'schema_version', f'must be {SCHEMA_VERSION}, got {version!r}')
    name = _name(source, 'name', data['name'])
    aliases = data.get('aliases', [])
    if not isinstance(aliases, list):
        _fail(source, 'aliases', 'must be a list')
    seen = {name}
    for alias in aliases:
        _name(source, 'aliases', alias)
        if alias in seen:
            _fail(source, 'aliases', f'{alias!r} repeats the name or another alias')
        seen.add(alias)
    if data['family'] not in FAMILIES:
        _fail(source, 'family', f'must be one of {list(FAMILIES)}')
    _text(source, 'label', data['label'])
    if 'reference' in data:
        _text(source, 'reference', data['reference'])
    _name(source, 'short_name', data['short_name'])
    if data['units'] not in UNITS:
        _fail(
            source,
            'units',
            f'{data["units"]!r} is not supported; use one of {list(UNITS)}',
        )
    if data['atom_style'] not in ATOM_STYLES:
        _fail(
            source,
            'atom_style',
            f'{data["atom_style"]!r} is not supported by prep yet; use one of {list(ATOM_STYLES)}',
        )
    _validate_types(source, data)
    _validate_groups(source, data)
    _validate_element_labels(source, data)
    potentials = _validate_potentials(source, data)
    _validate_pair(source, data, potentials)
    _validate_extra_lines(source, data)
    _validate_timestep(source, data)
    _validate_damping(source, data)
    _positive_number(source, 'cutoff_angstrom', data['cutoff_angstrom'])
    _validate_output(source, data)
    _validate_protocol(source, data)
    _validate_site(source, data)
