import re
from numbers import Integral

SCHEMA_VERSION = 1
NAME_PATTERN = re.compile(r'[a-z0-9][a-z0-9_-]*')
VARIABLE_PATTERN = re.compile(r'[A-Z_][A-Z0-9_]*')
QUEUE_PATTERN = re.compile(r'[A-Za-z0-9._-]+')
MODULE_PATTERN = re.compile(r'[A-Za-z0-9_./+-]+')
INIT_PATTERN = re.compile(r'/[A-Za-z0-9_./+-]*')
COMMAND_PATTERN = re.compile(r'[A-Za-z0-9_.+-]+')
PROGRAM_PATTERN = re.compile(r'[A-Za-z0-9_./+-]+')
LAUNCHER_WORD_PATTERN = re.compile(r'[A-Za-z0-9_./=:+-]+')
VALUE_PATTERN = re.compile(
    r'(?:[A-Za-z0-9_./:+=,@%-]'
    r'|\$[A-Za-z_][A-Za-z0-9_]*'
    r'|\$\{[A-Za-z_][A-Za-z0-9_]*\})+'
)
NPROCS_WORD = '"$NPROCS"'
SCRATCH_PREFIXES = ('/', '$CurrDir/')
DIRECTIVES = {'pbs': '#PBS', 'slurm': '#SBATCH', 'none': None}
PLACEHOLDERS = ('job_name', 'queue', 'ncpus', 'memory_gb', 'walltime_hr')
HEADER_CONDITIONS = ('queue',)
HEADER_FORBIDDEN = ('`', '\\', '$')
CHECKS = ('legacy', 'strict')

TOP_KEYS = (
    'schema_version',
    'name',
    'description',
    'scheduler',
    'queue',
    'modules',
    'environment',
    'lammps',
    'launcher',
    'scratch_default',
    'checks',
    'resource_fallbacks',
)
SCHEDULER_KEYS = ('kind', 'header', 'submit_dir_var', 'job_id_var', 'nprocs')
NPROCS_KEYS = ('nodefile', 'count_var')
MODULE_KEYS = ('init', 'purge', 'load', 'verify')
HEADER_ITEM_KEYS = ('text', 'if')
VALUE_ENTRY_KEYS = ('name', 'value', 'quote')
PREPEND_ENTRY_KEYS = ('name', 'prepend')
LAMMPS_FORMS = ('path', 'command')
FALLBACK_KEYS = ('ncpus', 'memory_gb', 'walltime_hr')


class SiteError(ValueError):
    pass


def _fail(source, where, message):
    raise SiteError(f'{source}: {where}: {message}')


def _object(value, keys, source, where):
    if not isinstance(value, dict):
        _fail(source, where, f'must be an object, got {type(value).__name__}')
    unknown = sorted(set(value) - set(keys))
    if unknown:
        _fail(source, where, f'unknown keys {unknown}; allowed keys {list(keys)}')
    missing = [key for key in keys if key not in value]
    if missing:
        _fail(source, where, f'missing keys {missing}')
    return value


def _string(value, pattern, source, where, what):
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        _fail(source, where, f'{value!r} is not {what} ({pattern.pattern})')
    return value


def _optional_string(value, pattern, source, where, what):
    if value is None:
        return None
    return _string(value, pattern, source, where, what)


def _boolean(value, source, where):
    if not isinstance(value, bool):
        _fail(source, where, f'must be true or false, got {value!r}')
    return value


def _positive_int(value, source, where):
    if not isinstance(value, Integral) or isinstance(value, bool) or value < 1:
        _fail(source, where, f'must be a positive integer, got {value!r}')
    return value


def _value(value, source, where):
    return _string(
        value, VALUE_PATTERN, source, where, 'a value in the allowed character set'
    )


def header_placeholders(line, source='<header>', where='header'):
    found = []
    index = 0
    while index < len(line):
        if line.startswith('@@', index):
            index += 2
        elif line[index] == '@':
            end = line.find('@', index + 1)
            if end < 0:
                _fail(source, where, f'unterminated placeholder in {line!r}')
            token = line[index + 1 : end]
            if token not in PLACEHOLDERS:
                _fail(
                    source,
                    where,
                    f'unknown placeholder @{token}@ in {line!r}; known '
                    f'{["@" + name + "@" for name in PLACEHOLDERS]}',
                )
            found.append(token)
            index = end + 1
        else:
            index += 1
    return found


def _header_line(text, directive, source, where):
    if not isinstance(text, str):
        _fail(source, where, f'must be a string, got {type(text).__name__}')
    if not text.startswith(directive + ' '):
        _fail(source, where, f'{text!r} does not start with {directive!r} and a space')
    bad = [c for c in text if not ' ' <= c <= '~' or c in HEADER_FORBIDDEN]
    if bad:
        _fail(
            source,
            where,
            f'{text!r} holds {sorted(set(bad))}; header lines are printable ASCII '
            f'without backtick, backslash or $',
        )
    header_placeholders(text, source, where)
    return text


def _scheduler(value, source):
    _object(value, SCHEDULER_KEYS, source, 'scheduler')
    kind = value['kind']
    if not isinstance(kind, str) or kind not in DIRECTIVES:
        _fail(source, 'scheduler.kind', f'{kind!r} is not one of {list(DIRECTIVES)}')
    directive = DIRECTIVES[kind]
    header = value['header']
    if not isinstance(header, list):
        _fail(source, 'scheduler.header', 'must be a list')
    if directive is None and header:
        _fail(source, 'scheduler.header', f'must be empty for kind {kind!r}')
    for index, item in enumerate(header):
        where = f'scheduler.header[{index}]'
        if isinstance(item, dict):
            _object(item, HEADER_ITEM_KEYS, source, where)
            if item['if'] not in HEADER_CONDITIONS:
                _fail(
                    source,
                    f'{where}.if',
                    f'{item["if"]!r} is not one of {list(HEADER_CONDITIONS)}',
                )
            _header_line(item['text'], directive, source, f'{where}.text')
        else:
            _header_line(item, directive, source, where)
    for key in ('submit_dir_var', 'job_id_var'):
        _optional_string(
            value[key], VARIABLE_PATTERN, source, f'scheduler.{key}', 'a variable name'
        )
    nprocs = _object(value['nprocs'], NPROCS_KEYS, source, 'scheduler.nprocs')
    _optional_string(
        nprocs['nodefile'],
        VARIABLE_PATTERN,
        source,
        'scheduler.nprocs.nodefile',
        'a variable name',
    )
    _string(
        nprocs['count_var'],
        VARIABLE_PATTERN,
        source,
        'scheduler.nprocs.count_var',
        'a variable name',
    )


def _modules(value, source):
    if value is None:
        return
    _object(value, MODULE_KEYS, source, 'modules')
    _optional_string(
        value['init'], INIT_PATTERN, source, 'modules.init', 'an absolute path'
    )
    _boolean(value['purge'], source, 'modules.purge')
    _boolean(value['verify'], source, 'modules.verify')
    load = value['load']
    if not isinstance(load, list) or not load:
        _fail(source, 'modules.load', 'must be a nonempty list of module names')
    for index, name in enumerate(load):
        _string(name, MODULE_PATTERN, source, f'modules.load[{index}]', 'a module name')


def _environment(value, source):
    if not isinstance(value, list):
        _fail(source, 'environment', 'must be a list')
    for index, entry in enumerate(value):
        where = f'environment[{index}]'
        if not isinstance(entry, dict):
            _fail(source, where, 'must be an object')
        keys = PREPEND_ENTRY_KEYS if 'prepend' in entry else VALUE_ENTRY_KEYS
        _object(entry, keys, source, where)
        _string(entry['name'], VARIABLE_PATTERN, source, f'{where}.name', 'a name')
        if 'prepend' in entry:
            items = entry['prepend']
            if not isinstance(items, list) or not items:
                _fail(source, f'{where}.prepend', 'must be a nonempty list')
            for position, item in enumerate(items):
                _value(item, source, f'{where}.prepend[{position}]')
        else:
            _value(entry['value'], source, f'{where}.value')
            _boolean(entry['quote'], source, f'{where}.quote')


def _lammps(value, source):
    if (
        not isinstance(value, dict)
        or len(value) != 1
        or not set(value) <= set(LAMMPS_FORMS)
    ):
        _fail(
            source,
            'lammps',
            f'must be exactly one of {{"path": ...}} or {{"command": ...}}, '
            f'got {value!r}',
        )
    if 'path' in value:
        _value(value['path'], source, 'lammps.path')
    else:
        _string(value['command'], COMMAND_PATTERN, source, 'lammps.command', 'a name')


def _launcher(value, source):
    if not isinstance(value, list) or not value:
        _fail(source, 'launcher', 'must be a nonempty list of words')
    _string(value[0], PROGRAM_PATTERN, source, 'launcher[0]', 'a program name')
    for index, word in enumerate(value[1:], start=1):
        if word == NPROCS_WORD:
            continue
        _string(
            word,
            LAUNCHER_WORD_PATTERN,
            source,
            f'launcher[{index}]',
            f'a launcher word or {NPROCS_WORD}',
        )


def _scratch(value, source):
    _value(value, source, 'scratch_default')
    if not value.startswith(SCRATCH_PREFIXES):
        _fail(
            source,
            'scratch_default',
            f'{value!r} must start with one of {list(SCRATCH_PREFIXES)}',
        )


def validate(data, source='<site>'):
    _object(data, TOP_KEYS, source, 'profile')
    version = data['schema_version']
    if (
        not isinstance(version, Integral)
        or isinstance(version, bool)
        or version != SCHEMA_VERSION
    ):
        _fail(
            source,
            'schema_version',
            f'must be {SCHEMA_VERSION}, got {version!r}',
        )
    _string(data['name'], NAME_PATTERN, source, 'name', 'a profile name')
    description = data['description']
    if not isinstance(description, str) or not description.strip():
        _fail(source, 'description', 'must be a nonblank string')
    _scheduler(data['scheduler'], source)
    _optional_string(data['queue'], QUEUE_PATTERN, source, 'queue', 'a queue name')
    _modules(data['modules'], source)
    _environment(data['environment'], source)
    _lammps(data['lammps'], source)
    _launcher(data['launcher'], source)
    _scratch(data['scratch_default'], source)
    checks = data['checks']
    if checks not in CHECKS:
        _fail(source, 'checks', f'{checks!r} is not one of {list(CHECKS)}')
    if checks == 'legacy' and 'path' not in data['lammps']:
        _fail(source, 'lammps', 'checks "legacy" needs the {"path": ...} form')
    fallbacks = _object(
        data['resource_fallbacks'], FALLBACK_KEYS, source, 'resource_fallbacks'
    )
    for key in FALLBACK_KEYS:
        _positive_int(fallbacks[key], source, f'resource_fallbacks.{key}')
    return data
