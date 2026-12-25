import copy
import hashlib
import json
import os
from importlib import resources

from lammpkeeper.sites.schema import DIRECTIVES, SiteError, validate

BUILTIN_PACKAGE = 'lammpkeeper.sites'
BUILTIN_DIR = 'builtin'
DEFAULT_SITE = 'nus-pbs'
ENV_PATH = 'LKPR_SITE_PATH'


def _pairs(source):
    def hook(items):
        result = {}
        for key, value in items:
            if key in result:
                raise SiteError(f'{source}: duplicate key {key!r}')
            result[key] = value
        return result

    return hook


def _reject_constant(source):
    def hook(token):
        raise SiteError(f'{source}: {token} is not valid JSON')

    return hook


def parse(text, source='<text>'):
    try:
        return json.loads(
            text,
            object_pairs_hook=_pairs(source),
            parse_constant=_reject_constant(source),
        )
    except json.JSONDecodeError as exc:
        raise SiteError(f'{source}: invalid JSON: {exc}') from None


def canonical_json(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


class SiteProfile:
    def __init__(self, data, source='<site>'):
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
    def description(self):
        return self._data['description']

    @property
    def kind(self):
        return self._data['scheduler']['kind']

    @property
    def directive(self):
        return DIRECTIVES[self.kind]

    @property
    def header(self):
        return tuple(
            (item['text'], item['if']) if isinstance(item, dict) else (item, None)
            for item in self._data['scheduler']['header']
        )

    @property
    def submit_dir_var(self):
        return self._data['scheduler']['submit_dir_var']

    @property
    def job_id_var(self):
        return self._data['scheduler']['job_id_var']

    @property
    def nprocs(self):
        return dict(self._data['scheduler']['nprocs'])

    @property
    def queue(self):
        return self._data['queue']

    @property
    def modules(self):
        return copy.deepcopy(self._data['modules'])

    @property
    def environment(self):
        return copy.deepcopy(self._data['environment'])

    @property
    def lammps(self):
        return dict(self._data['lammps'])

    @property
    def launcher(self):
        return tuple(self._data['launcher'])

    @property
    def scratch_default(self):
        return self._data['scratch_default']

    @property
    def checks(self):
        return self._data['checks']

    @property
    def resource_fallbacks(self):
        return dict(self._data['resource_fallbacks'])

    def to_dict(self):
        return copy.deepcopy(self._data)

    def sha256(self):
        return hashlib.sha256(canonical_json(self._data).encode('utf-8')).hexdigest()


def load_text(text, source='<text>'):
    return SiteProfile(parse(text, source), source)


def load_file(path):
    path = os.fspath(path)
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise SiteError(f'{path}: cannot read site profile: {exc}') from None
    return load_text(text, path)


def _builtin_profiles():
    root = resources.files(BUILTIN_PACKAGE).joinpath(BUILTIN_DIR)
    try:
        items = sorted(root.iterdir(), key=lambda p: p.name)
    except OSError as exc:
        raise SiteError(
            f'built-in site profiles {BUILTIN_PACKAGE}/{BUILTIN_DIR} are missing '
            f'from this installation: {exc}'
        ) from None
    profiles = []
    for item in items:
        if not item.name.endswith('.json'):
            continue
        source = f'builtin:{item.name}'
        profile = load_text(item.read_text(encoding='utf-8'), source)
        if item.name != f'{profile.name}.json':
            raise SiteError(
                f'{source}: file name does not match the profile name {profile.name!r}'
            )
        profiles.append(profile)
    if not profiles:
        raise SiteError(
            f'built-in site profiles {BUILTIN_PACKAGE}/{BUILTIN_DIR} hold no '
            f'.json file in this installation'
        )
    return profiles


class Registry:
    def __init__(self, profiles=()):
        self._by_name = {}
        self._profiles = []
        self._files = {}
        for profile in profiles:
            self.add(profile)

    def add(self, profile):
        holder = self._by_name.get(profile.name)
        if holder is not None:
            raise SiteError(
                f'{profile.source}: site name {profile.name!r} is already defined by '
                f'{holder.source}; there is no shadowing, copy the profile under a '
                f'new name instead'
            )
        self._by_name[profile.name] = profile
        self._profiles.append(profile)
        return profile

    def add_file(self, path):
        real = os.path.realpath(os.fspath(path))
        known = self._files.get(real)
        if known is not None:
            return known
        profile = self.add(load_file(path))
        self._files[real] = profile
        return profile

    def add_dir(self, directory):
        directory = os.fspath(directory)
        if not os.path.isdir(directory):
            raise SiteError(f'{directory}: not a directory of site profiles')
        return [
            self.add_file(os.path.join(directory, name))
            for name in sorted(os.listdir(directory))
            if name.endswith('.json') and os.path.isfile(os.path.join(directory, name))
        ]

    def profiles(self):
        return tuple(self._profiles)

    def names(self):
        return sorted(self._by_name)

    def get(self, name):
        key = name.lower() if isinstance(name, str) else name
        profile = self._by_name.get(key)
        if profile is None:
            raise SiteError(
                f'unknown site profile {name!r}; known names: {", ".join(self.names())}'
            )
        return profile

    def describe(self, name):
        return self.get(name).sha256()


_BUILTIN_CACHE = []


def builtin_registry():
    if not _BUILTIN_CACHE:
        _BUILTIN_CACHE.append(tuple(_builtin_profiles()))
    return Registry(_BUILTIN_CACHE[0])


def _env_directories(environ=None):
    environ = os.environ if environ is None else environ
    raw = environ.get(ENV_PATH, '')
    return [part for part in raw.split(os.pathsep) if part]


def build_registry(site_files=(), directories=None, environ=None):
    registry = builtin_registry()
    if directories is None:
        directories = _env_directories(environ)
    for directory in directories:
        registry.add_dir(directory)
    for path in site_files:
        registry.add_file(path)
    return registry


def get(name, site_files=(), directories=None, environ=None):
    return build_registry(site_files, directories, environ).get(name)


def names(site_files=(), directories=None, environ=None):
    return build_registry(site_files, directories, environ).names()


def describe(name, site_files=(), directories=None, environ=None):
    return build_registry(site_files, directories, environ).describe(name)
