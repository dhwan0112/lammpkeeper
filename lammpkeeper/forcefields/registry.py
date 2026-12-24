import copy
import hashlib
import json
import os
from importlib import resources

from lammpkeeper.core import SpeciesMap
from lammpkeeper.forcefields.schema import (
    DEFAULT_OUTPUT,
    ForceFieldError,
    placeholders,
    validate,
)

ENV_PATH = 'LKPR_FF_PATH'
BUILTIN_PACKAGE = 'lammpkeeper.forcefields'
BUILTIN_DIR = 'builtin'
FS_PER_PS = 1000.0


def _pairs(source):
    def hook(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ForceFieldError(f'{source}: duplicate key {key!r}')
            result[key] = value
        return result

    return hook


def _reject_constant(source):
    def hook(token):
        raise ForceFieldError(f'{source}: {token} is not valid JSON')

    return hook


def parse(text, source='<text>'):
    try:
        data = json.loads(
            text,
            object_pairs_hook=_pairs(source),
            parse_constant=_reject_constant(source),
        )
    except json.JSONDecodeError as exc:
        raise ForceFieldError(f'{source}: invalid JSON: {exc}') from None
    return data


def canonical_json(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


class ForceField:
    def __init__(self, data, source='<entry>'):
        validate(data, source)
        self._data = copy.deepcopy(data)
        self._source = source

    @property
    def source(self):
        return self._source

    @property
    def name(self):
        return self._data['name']

    @property
    def aliases(self):
        return tuple(self._data.get('aliases', ()))

    @property
    def names(self):
        return (self.name,) + self.aliases

    @property
    def family(self):
        return self._data['family']

    @property
    def label(self):
        return self._data['label']

    @property
    def reference(self):
        return self._data.get('reference', '')

    @property
    def short_name(self):
        return self._data['short_name']

    @property
    def units(self):
        return self._data['units']

    @property
    def atom_style(self):
        return self._data['atom_style']

    @property
    def pair_style(self):
        return self._data['pair_style']

    @property
    def cutoff_angstrom(self):
        return self._data['cutoff_angstrom']

    @property
    def timestep_fs(self):
        if 'timestep_fs' in self._data:
            return self._data['timestep_fs']
        if self.units == 'lj':
            return None
        native = float(self._data['timestep_native'])
        return native * FS_PER_PS if self.units == 'metal' else native

    @property
    def types(self):
        return tuple(
            copy.deepcopy(item)
            for item in sorted(self._data['types'], key=lambda t: t['type'])
        )

    @property
    def ntypes(self):
        return len(self._data['types'])

    @property
    def groups(self):
        return {k: list(v) for k, v in self._data.get('groups', {}).items()}

    @property
    def element_labels(self):
        return dict(self._data.get('element_labels', {}))

    @property
    def potential_files(self):
        return copy.deepcopy(self._data.get('potential_files', {}))

    @property
    def extra_lines(self):
        return copy.deepcopy(self._data.get('extra_lines', {}))

    @property
    def output(self):
        return {**DEFAULT_OUTPUT, **self._data.get('output', {})}

    @property
    def thermostat_damping(self):
        return dict(self._data['thermostat_damping'])

    @property
    def protocol_defaults(self):
        return copy.deepcopy(self._data.get('protocol_defaults', {}))

    @property
    def site_defaults(self):
        return dict(self._data.get('site_defaults', {}))

    def type_labels(self):
        return {t['type']: t['label'] for t in self.types}

    def slots(self):
        return [t['slot'] for t in self.types]

    def masses(self):
        key = 'mass_reduced' if self.units == 'lj' else 'mass_amu'
        return {t['type']: t[key] for t in self.types}

    def charges_e(self):
        return {t['type']: float(t.get('charge_e', 0.0)) for t in self.types}

    def species_map(self):
        return SpeciesMap.from_atom_types(
            self.type_labels(), groups=self.groups or None
        )

    def type_ids(self, name):
        return sorted(self.species_map().resolve(name))

    def type_of_element(self, symbol):
        labels = self.element_labels
        target = labels.get(symbol, symbol)
        known = self.type_labels()
        members = sorted(t for t, label in known.items() if label == target)
        if len(members) != 1:
            raise ForceFieldError(
                f'{self._source}: element {symbol!r} does not map to one type '
                f'(labels {sorted(set(known.values()))}; element_labels {labels})'
            )
        return members[0]

    def group_type_ids(self, symbol):
        species = self.species_map()
        try:
            return sorted(species.resolve(symbol))
        except ValueError:
            pass
        target = self.element_labels.get(symbol)
        if target is None:
            raise ForceFieldError(
                f'{self._source}: {symbol!r} is neither a group, a type label nor an '
                f'element_labels key'
            )
        return sorted(species.resolve(target))

    def role_type_ids(self, symbol):
        target = self.type_of_element(symbol)
        groups = self.groups
        holders = sorted(name for name, members in groups.items() if target in members)
        if len(holders) > 1:
            raise ForceFieldError(
                f'{self._source}: element {symbol!r} (type {target}) belongs to '
                f'several groups {holders}; the species set is ambiguous'
            )
        if holders:
            return sorted(groups[holders[0]])
        return [target]

    def pair_coeff_lines(self):
        slots = ' '.join(self.slots())
        files = {k: v['name'] for k, v in self._data.get('potential_files', {}).items()}
        return [
            _substitute(line, slots, str(self.ntypes), files)
            for line in self._data['pair_coeff']
        ]

    def timestep_native(self):
        if 'timestep_native' in self._data:
            return float(self._data['timestep_native'])
        fs = self._data['timestep_fs']
        return fs / FS_PER_PS if self.units == 'metal' else fs

    def damping_native(self):
        fs = self._data['thermostat_damping']['fs']
        return fs / FS_PER_PS if self.units == 'metal' else fs

    def to_dict(self):
        return copy.deepcopy(self._data)

    def sha256(self):
        return hashlib.sha256(canonical_json(self._data).encode('utf-8')).hexdigest()


def _substitute(line, slots, ntypes, files):
    placeholders(line, files=files)
    out = []
    index = 0
    while index < len(line):
        if line.startswith('@@', index):
            out.append('@')
            index += 2
        elif line[index] == '@':
            end = line.index('@', index + 1)
            token = line[index + 1 : end]
            if token == 'slots':
                out.append(slots)
            elif token == 'ntypes':
                out.append(ntypes)
            else:
                out.append(files[token[len('files.') :]])
            index = end + 1
        else:
            out.append(line[index])
            index += 1
    return ''.join(out)


def load_text(text, source='<text>'):
    data = parse(text, source)
    return ForceField(data, source)


def load_file(path):
    path = os.fspath(path)
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise ForceFieldError(f'{path}: cannot read force-field file: {exc}') from None
    return load_text(text, path)


def _builtin_entries():
    root = resources.files(BUILTIN_PACKAGE).joinpath(BUILTIN_DIR)
    try:
        items = sorted(root.iterdir(), key=lambda p: p.name)
    except OSError as exc:
        raise ForceFieldError(
            f'built-in force-field data {BUILTIN_PACKAGE}/{BUILTIN_DIR} is missing '
            f'from this installation: {exc}'
        ) from None
    return [
        load_text(item.read_text(encoding='utf-8'), f'builtin:{item.name}')
        for item in items
        if item.name.endswith('.json')
    ]


class Registry:
    def __init__(self, entries=()):
        self._by_name = {}
        self._entries = []
        self._files = {}
        for entry in entries:
            self.add(entry)

    def add(self, entry):
        for name in entry.names:
            holder = self._by_name.get(name)
            if holder is not None:
                raise ForceFieldError(
                    f'{entry.source}: name {name!r} is already defined by '
                    f'{holder.source}; there is no shadowing, copy the entry under a '
                    f'new name instead'
                )
        for name in entry.names:
            self._by_name[name] = entry
        self._entries.append(entry)
        return entry

    def add_file(self, path):
        real = os.path.realpath(os.fspath(path))
        known = self._files.get(real)
        if known is not None:
            return known
        entry = self.add(load_file(path))
        self._files[real] = entry
        return entry

    def add_dir(self, directory):
        directory = os.fspath(directory)
        if not os.path.isdir(directory):
            raise ForceFieldError(f'{directory}: not a directory (from {ENV_PATH})')
        return [
            self.add_file(os.path.join(directory, name))
            for name in sorted(os.listdir(directory))
            if name.endswith('.json') and os.path.isfile(os.path.join(directory, name))
        ]

    def entries(self):
        return tuple(self._entries)

    def names(self):
        return sorted(entry.name for entry in self._entries)

    def known_names(self):
        return sorted(self._by_name)

    def get(self, name):
        key = name.lower() if isinstance(name, str) else name
        entry = self._by_name.get(key)
        if entry is None:
            raise ForceFieldError(
                f'unknown force field {name!r}; known names: '
                f'{", ".join(self.known_names())}'
            )
        return entry

    def describe(self, name):
        return self.get(name).sha256()


_BUILTIN_CACHE = []


def builtin_registry():
    if not _BUILTIN_CACHE:
        _BUILTIN_CACHE.append(tuple(_builtin_entries()))
    return Registry(_BUILTIN_CACHE[0])


def env_directories(environ=None):
    environ = os.environ if environ is None else environ
    raw = environ.get(ENV_PATH, '')
    return [part for part in raw.split(os.pathsep) if part]


def build_registry(ff_files=(), directories=None, environ=None):
    registry = builtin_registry()
    for directory in env_directories(environ) if directories is None else directories:
        registry.add_dir(directory)
    for path in ff_files:
        registry.add_file(path)
    return registry


def get(name, ff_files=(), directories=None, environ=None):
    return build_registry(ff_files, directories, environ).get(name)


def names(ff_files=(), directories=None, environ=None):
    return build_registry(ff_files, directories, environ).names()


def describe(name, ff_files=(), directories=None, environ=None):
    return build_registry(ff_files, directories, environ).describe(name)
