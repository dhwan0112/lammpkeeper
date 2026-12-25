import os
from collections import Counter
from dataclasses import dataclass

import numpy as np

from lammpkeeper import VERSION, sites
from lammpkeeper.forcefields import ForceFieldError
from lammpkeeper.prep.config import finite_number
from lammpkeeper.prep.jobscript import RESOURCE_KEYS, Job, render_job_script
from lammpkeeper.prep.placement import (
    PlacementError,
    PlacementRequest,
    place_molecules,
)
from lammpkeeper.prep.recipe import RecipeError, ensure_family, register
from lammpkeeper.prep.structure import (
    AseSource,
    CifSource,
    DataFileSource,
    Structure,
    StructureError,
)

CONFIG_KEYS = ('structure', 'placement', 'protocol', 'boundary')
SOURCE_KEYS = {
    'ase': {
        'required': ('builder', 'symbol'),
        'optional': ('size', 'kwargs', 'pbc'),
    },
    'cif': {'required': ('path',), 'optional': ('repeat', 'pbc')},
    'data': {'required': ('path', 'pbc'), 'optional': ('type_labels',)},
}
PLACEMENT_REQUIRED = ('species', 'template', 'count', 'region', 'min_distance', 'seed')
PLACEMENT_OPTIONAL = ('orientation', 'clearance', 'max_trials_per_molecule')
PROTOCOL_KEYS = (
    'temperature_K',
    'temperature_reduced',
    'minimize',
    'velocity',
    'velocity_seed',
    'stages',
    'thermo_interval',
    'dump_interval',
)
STAGE_KEYS = ('ensemble', 'steps')
ENSEMBLES = ('nvt', 'nve')
MINIMIZE_KEYS = ('etol', 'ftol', 'maxiter', 'maxeval')
MINIMIZE_DEFAULTS = {'etol': 1e-6, 'ftol': 1e-8, 'maxiter': 1000, 'maxeval': 10000}
DEFAULT_THERMO_INTERVAL = 100
DEFAULT_DUMP_INTERVAL = 1000
DEFAULT_VELOCITY_SEED = 12345
DEFAULT_THERMO_FIELDS = 'step temp pe ke etotal press vol'
SEED_MAX = 2147483647
FILENAMES = {
    'data': 'lammps.data',
    'input': 'md.in',
    'runscript': 'run.sh',
    'xyz': 'structure.xyz',
}
EMITTED_EXTRA_SECTIONS = ('after_atom_style', 'after_pair', 'before_run')
WRITE_TARGETS = ('all', 'data', 'input', 'runscript', 'xyz')


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _object(value, where, required=(), optional=()):
    if not isinstance(value, dict):
        raise RecipeError(f'{where} must be an object')
    unknown = sorted(set(value) - set(required) - set(optional))
    if unknown:
        raise RecipeError(
            f'{where}: unknown keys {unknown}; allowed: {list(required) + list(optional)}'
        )
    missing = [key for key in required if key not in value]
    if missing:
        raise RecipeError(f'{where}: missing keys {missing}')
    return value


def _pbc(value, where):
    if (
        not isinstance(value, list)
        or len(value) != 3
        or not all(isinstance(v, bool) for v in value)
    ):
        raise RecipeError(f'{where} must be a list of three booleans')
    return tuple(value)


def _triple(value, where):
    if (
        not isinstance(value, list)
        or len(value) != 3
        or not all(_is_int(v) and v >= 1 for v in value)
    ):
        raise RecipeError(f'{where} must be a list of three positive integers')
    return tuple(value)


def _positive_int(value, where):
    if not _is_int(value) or value < 1:
        raise RecipeError(f'{where} must be a positive integer')
    return value


def _structure_config(value):
    source = value.get('source') if isinstance(value, dict) else None
    if source not in SOURCE_KEYS:
        raise RecipeError(
            f"structure.source must be one of {sorted(SOURCE_KEYS)}, got {source!r}"
        )
    spec = SOURCE_KEYS[source]
    _object(
        value,
        'structure',
        required=('source',) + spec['required'],
        optional=spec['optional'],
    )
    out = {'source': source}
    for key in spec['required'] + spec['optional']:
        if key not in value:
            continue
        item = value[key]
        if key == 'pbc':
            out[key] = _pbc(item, 'structure.pbc')
        elif key in ('size', 'repeat'):
            out[key] = _triple(item, f'structure.{key}')
        elif key == 'kwargs':
            if not isinstance(item, dict):
                raise RecipeError('structure.kwargs must be an object')
            out[key] = item
        elif key == 'type_labels':
            if not isinstance(item, dict):
                raise RecipeError(
                    'structure.type_labels must map type numbers to labels'
                )
            try:
                out[key] = {int(k): v for k, v in item.items()}
            except ValueError:
                raise RecipeError(
                    'structure.type_labels keys must be type numbers'
                ) from None
        else:
            if not isinstance(item, str) or not item.strip():
                raise RecipeError(f'structure.{key} must be a nonblank string')
            out[key] = item
    return out


def _placement_config(value):
    if not isinstance(value, list):
        raise RecipeError('placement must be a list')
    requests = []
    for index, item in enumerate(value):
        where = f'placement[{index}]'
        _object(item, where, PLACEMENT_REQUIRED, PLACEMENT_OPTIONAL)
        try:
            requests.append(PlacementRequest(**item))
        except (PlacementError, TypeError) as exc:
            raise RecipeError(f'{where}: {exc}') from None
    return tuple(requests)


def _temperature(protocol):
    keys = [k for k in ('temperature_K', 'temperature_reduced') if k in protocol]
    if len(keys) > 1:
        raise RecipeError(
            'protocol: give temperature_K or temperature_reduced, not both'
        )
    if not keys:
        return None, None
    value = protocol[keys[0]]
    if not finite_number(value) or value <= 0:
        raise RecipeError(f'protocol.{keys[0]} must be finite and positive')
    return keys[0], value


def _minimize_config(value):
    if isinstance(value, bool):
        return {} if value else None
    if isinstance(value, dict):
        _object(value, 'protocol.minimize', optional=MINIMIZE_KEYS)
        out = {}
        for key, item in value.items():
            if key in ('maxiter', 'maxeval'):
                _positive_int(item, f'protocol.minimize.{key}')
            elif not finite_number(item) or item < 0:
                raise RecipeError(
                    f'protocol.minimize.{key} must be finite and nonnegative'
                )
            out[key] = item
        return out
    raise RecipeError('protocol.minimize must be true, false or an object')


def _protocol_config(value):
    _object(value, 'protocol', optional=PROTOCOL_KEYS)
    stages = value.get('stages', [])
    if not isinstance(stages, list):
        raise RecipeError('protocol.stages must be a list')
    parsed = []
    for index, stage in enumerate(stages):
        where = f'protocol.stages[{index}]'
        _object(stage, where, STAGE_KEYS)
        ensemble = stage['ensemble']
        if not isinstance(ensemble, str) or ensemble.lower() not in ENSEMBLES:
            raise RecipeError(f'{where}.ensemble must be one of {list(ENSEMBLES)}')
        parsed.append(
            {
                'ensemble': ensemble.lower(),
                'steps': _positive_int(stage['steps'], f'{where}.steps'),
            }
        )
    key, temperature = _temperature(value)
    minimize = _minimize_config(value.get('minimize', True))
    if not parsed and minimize is None:
        raise RecipeError(
            'protocol has nothing to run: no stages and minimize is false'
        )
    velocity = value.get('velocity', temperature is not None)
    if not isinstance(velocity, bool):
        raise RecipeError('protocol.velocity must be true or false')
    if velocity and temperature is None:
        raise RecipeError(
            'protocol.velocity needs temperature_K or temperature_reduced'
        )
    if any(s['ensemble'] == 'nvt' for s in parsed) and temperature is None:
        raise RecipeError('an nvt stage needs temperature_K or temperature_reduced')
    seed = value.get('velocity_seed', DEFAULT_VELOCITY_SEED)
    if not _is_int(seed) or not 1 <= seed <= SEED_MAX:
        raise RecipeError(
            f'protocol.velocity_seed must be an integer from 1 to {SEED_MAX}'
        )
    out = {
        'temperature_key': key,
        'temperature': temperature,
        'minimize': minimize,
        'velocity': velocity,
        'velocity_seed': seed,
        'stages': parsed,
        'thermo_interval': None,
        'dump_interval': None,
    }
    if 'thermo_interval' in value:
        out['thermo_interval'] = _positive_int(
            value['thermo_interval'], 'protocol.thermo_interval'
        )
    if 'dump_interval' in value:
        item = value['dump_interval']
        if not _is_int(item) or item < 0:
            raise RecipeError(
                'protocol.dump_interval must be a nonnegative integer (0 writes no dump)'
            )
        out['dump_interval'] = item
    return out


def _boundary_config(value):
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise RecipeError('boundary must be a nonblank string such as "p p p"')
    from lammpkeeper.post.parsers import parse_input_boundary

    try:
        return ' '.join(parse_input_boundary(value.split(), 'boundary'))
    except ValueError as exc:
        raise RecipeError(str(exc)) from None


@dataclass(frozen=True, eq=False)
class GenericParameters:
    structure: dict
    placement: tuple
    protocol: dict
    boundary: str = None


@dataclass(frozen=True, eq=False)
class GenericBuild:
    positions: np.ndarray
    types: tuple
    box: object
    boundary: str
    builder: str
    structure: dict
    placements: tuple
    n_structure: int

    @property
    def n_atoms(self):
        return len(self.types)


def _load_structure(config):
    kind = config['source']
    try:
        if kind == 'ase':
            source = AseSource(
                config['builder'],
                config['symbol'],
                config.get('size', (1, 1, 1)),
                config.get('kwargs', {}),
            )
        elif kind == 'cif':
            source = CifSource(config['path'], config.get('repeat', (1, 1, 1)))
        else:
            source = DataFileSource(
                config['path'], config.get('type_labels'), config['pbc']
            )
        structure = source.load()
    except StructureError as exc:
        raise RecipeError(f'structure: {exc}') from None
    if kind != 'data' and 'pbc' in config:
        structure = Structure(
            structure.positions,
            structure.labels,
            structure.box.with_pbc(config['pbc']),
            structure.provenance,
        )
    return structure


def _axis_periodic(word):
    return word in ('p', 'pp')


def _resolve_boundary(params, box):
    pbc = tuple(bool(v) for v in box.pbc)
    if params.boundary is None:
        return ' '.join('p' if flag else 'f' for flag in pbc)
    periodic = tuple(_axis_periodic(word) for word in params.boundary.split())
    if periodic != pbc:
        raise RecipeError(
            f'boundary {params.boundary!r} makes axes {list(periodic)} periodic but '
            f'the structure is periodic along {list(pbc)}; set structure.pbc to match '
            'or change boundary'
        )
    return params.boundary


def _check_inside(positions, box, boundary):
    words = boundary.split()
    lo = np.asarray(box.lo)
    hi = np.asarray(box.hi)
    for axis, word in enumerate(words):
        if _axis_periodic(word):
            continue
        outside = (positions[:, axis] < lo[axis]) | (positions[:, axis] >= hi[axis])
        if np.any(outside):
            raise RecipeError(
                f'{int(outside.sum())} atom(s) lie outside the box along '
                f'{"xyz"[axis]} [{lo[axis]:g}, {hi[axis]:g}) where boundary is '
                f'{word!r}; LAMMPS would lose them'
            )


def _bind(ff, labels, where):
    types = {}
    for label in dict.fromkeys(labels):
        try:
            types[label] = ff.type_of_element(label)
        except ForceFieldError as exc:
            raise RecipeError(f'{where}: label {label!r} has no type: {exc}') from None
    return [types[label] for label in labels]


def _number(value):
    return f'{value:.10f}'


def _split(line):
    command, _, rest = line.partition(' ')
    return command, rest


def _command(name, text=''):
    return f'{name:<15} {text}'.rstrip()


def _placement_comment(request):
    (xlo, xhi), (ylo, yhi), (zlo, zhi) = request.region
    return (
        f'# Placement: {request.species} x{request.count} | region '
        f'x[{xlo:g}, {xhi:g}] y[{ylo:g}, {yhi:g}] z[{zlo:g}, {zhi:g}] | '
        f'min distance {request.min_distance:g} A | seed {request.seed} | '
        f'orientation {request.orientation}'
    )


def _resolved_protocol(params, ff):
    protocol = params.protocol
    defaults = ff.protocol_defaults
    minimize = protocol['minimize']
    if minimize is not None:
        minimize = {**MINIMIZE_DEFAULTS, **defaults.get('minimize', {}), **minimize}
    return {
        **protocol,
        'minimize': minimize,
        'thermo_interval': protocol['thermo_interval']
        or defaults.get('thermo_interval', DEFAULT_THERMO_INTERVAL),
        'dump_interval': (
            protocol['dump_interval']
            if protocol['dump_interval'] is not None
            else defaults.get('dump_interval', DEFAULT_DUMP_INTERVAL)
        ),
        'thermo_fields': defaults.get('thermo_fields', DEFAULT_THERMO_FIELDS),
    }


def _lammps_vars(protocol):
    parts = []
    if protocol['temperature'] is not None:
        parts.append(f'-var T {protocol["temperature"]}')
    if protocol['velocity']:
        parts.append(f'-var SEED {protocol["velocity_seed"]}')
    return ' '.join(parts)


class GenericMdRecipe:
    name = 'generic_md'
    domain = 'generic'
    families = ('ace', 'reaxff', 'hdnnp', 'generic')
    supports_matrix = False
    uses_state = False

    def check_forcefield(self, ff):
        ensure_family(self, ff)

    def config_parameters(self, recipe_config):
        _object(recipe_config, 'config', optional=CONFIG_KEYS)
        return dict(recipe_config)

    def parameters(self, config=None):
        config = config or {}
        _object(
            config, 'config', required=('structure', 'protocol'), optional=CONFIG_KEYS
        )
        return GenericParameters(
            structure=_structure_config(config['structure']),
            placement=_placement_config(config.get('placement', [])),
            protocol=_protocol_config(config['protocol']),
            boundary=_boundary_config(config.get('boundary')),
        )

    def apply(self, params, config):
        return self.parameters(config)

    def filenames(self, ff):
        self.check_forcefield(ff)
        return dict(FILENAMES)

    def _check_units(self, params, ff):
        key = params.protocol['temperature_key']
        wanted = 'temperature_reduced' if ff.units == 'lj' else 'temperature_K'
        if key is not None and key != wanted:
            raise RecipeError(
                f'force field {ff.name!r} uses units {ff.units}; give {wanted}, not {key}'
            )

    def build(self, params, ff):
        self.check_forcefield(ff)
        self._check_units(params, ff)
        structure = _load_structure(params.structure)
        boundary = _resolve_boundary(params, structure.box)
        positions = [np.asarray(structure.positions)]
        labels = list(structure.labels)
        types = _bind(ff, labels, 'structure')
        placements = []
        for request in params.placement:
            existing = np.concatenate(positions)
            try:
                placement = place_molecules(request, structure.box, existing)
            except PlacementError as exc:
                raise RecipeError(f'placement {request.species}: {exc}') from None
            positions.append(np.asarray(placement.positions))
            types.extend(_bind(ff, placement.labels, f'placement {request.species}'))
            placements.append(placement)
        stacked = np.concatenate(positions)
        _check_inside(stacked, structure.box, boundary)
        return GenericBuild(
            positions=stacked,
            types=tuple(types),
            box=structure.box,
            boundary=boundary,
            builder=structure.provenance.get('text', 'unrecorded'),
            structure=structure.provenance,
            placements=tuple(placements),
            n_structure=len(labels),
        )

    def render_data(self, build, params, ff):
        type_labels = ff.type_labels()
        masses = ff.masses()
        charges = ff.charges_e()
        counts = Counter(build.types)
        lines = [
            f'# Generated by lammps-pre v{VERSION}',
            f'# Force field: {ff.label} | Recipe: {self.name}',
            f'# Builder: {build.builder}',
        ]
        for placement in build.placements:
            lines.append(_placement_comment(placement.request))
        lines.append(
            '# Atoms: '
            + ' + '.join(
                f'{counts[tid]} {type_labels[tid]}' for tid in sorted(type_labels)
            )
            + f' = {build.n_atoms}'
        )
        lines += ['', f'{build.n_atoms} atoms', f'{ff.ntypes} atom types', '']
        for axis, name in enumerate('xyz'):
            lines.append(
                f'{_number(build.box.lo[axis])} {_number(build.box.hi[axis])} '
                f'{name}lo {name}hi'
            )
        lines += ['', 'Masses', '']
        for tid, mass in sorted(masses.items()):
            lines.append(f'{tid} {mass}  # {type_labels[tid]}')
        lines.append('')
        charged = ff.atom_style == 'charge'
        lines += [f'Atoms # {ff.atom_style}', '']
        for index, (tid, pos) in enumerate(zip(build.types, build.positions), 1):
            coords = f'{pos[0]:16.8f} {pos[1]:16.8f} {pos[2]:16.8f}'
            charge = f' {charges[tid]}' if charged else ''
            lines.append(f'{index:8d} {tid}{charge} {coords}')
        return '\n'.join(lines) + '\n'

    def render_xyz(self, build, params, ff):
        type_labels = ff.type_labels()
        lines = [
            str(build.n_atoms),
            f'{self.name}: {build.builder} (generated by lammps-pre v{VERSION})',
        ]
        for tid, pos in zip(build.types, build.positions):
            lines.append(f'{type_labels[tid]} {pos[0]:.8f} {pos[1]:.8f} {pos[2]:.8f}')
        return '\n'.join(lines) + '\n'

    def render_input(self, build, params, ff):
        self._check_units(params, ff)
        protocol = _resolved_protocol(params, ff)
        names = self.filenames(ff)
        slots = ' '.join(ff.slots())
        extra = ff.extra_lines
        unsupported = sorted(set(extra) - set(EMITTED_EXTRA_SECTIONS))
        if unsupported:
            raise RecipeError(
                f'force field {ff.name!r}: extra_lines sections {unsupported} are not '
                f'emitted by recipe {self.name!r} (emitted: {list(EMITTED_EXTRA_SECTIONS)})'
            )
        vars_text = _lammps_vars(protocol)
        usage = (
            f'lmp {vars_text} -in {names["input"]}'
            if vars_text
            else (f'lmp -in {names["input"]}')
        )
        out = [
            '# ===================================================================',
            f'# {ff.label} - generic MD ({self.name})',
            f'# Generated by lammps-pre v{VERSION}',
            '# ===================================================================',
            '#',
            '# Usage:',
            f'#   {usage}',
        ]
        if ff.reference:
            out += ['#', f'# Reference: {ff.reference}']
        out += [
            '# ===================================================================',
            '',
        ]
        if protocol['temperature'] is not None:
            out.append(
                _command('variable', f'T        index {protocol["temperature"]}')
            )
        if protocol['velocity']:
            out.append(
                _command('variable', f'SEED     index {protocol["velocity_seed"]}')
            )
        out += [
            _command('variable', f'dt       equal {ff.timestep_native()}'),
            _command('variable', f'T_damp   equal {ff.thermostat_damping["expr"]}'),
            '',
            _command('units', ff.units),
            _command('atom_style', ff.atom_style),
        ]
        out += [_command(*_split(line)) for line in extra.get('after_atom_style', [])]
        out += [
            _command('boundary', build.boundary),
            '',
            _command('read_data', names['data']),
            '',
            _command('pair_style', ff.pair_style),
        ]
        out += [_command('pair_coeff', line) for line in ff.pair_coeff_lines()]
        out += [_command(*_split(line)) for line in extra.get('after_pair', [])]
        out += ['', _command('timestep', '${dt}'), '']
        out += [_command(*_split(line)) for line in extra.get('before_run', [])]
        out += [
            _command('thermo', protocol['thermo_interval']),
            _command('thermo_style', f'custom {protocol["thermo_fields"]}'),
        ]
        if protocol['dump_interval'] > 0:
            output = ff.output
            element = f' element {slots}' if output['dump_element'] else ''
            out += [
                '',
                _command(
                    'dump',
                    f'traj all custom {protocol["dump_interval"]} '
                    f'traj.lammpstrj {output["dump_fields"]}',
                ),
                _command(
                    'dump_modify',
                    f'traj sort id{element} format float %12.6f',
                ),
            ]
        stage = 0
        if protocol['minimize'] is not None:
            minimize = protocol['minimize']
            stage += 1
            out += [
                '',
                f'print "========== Stage {stage}: Energy Minimization =========="',
                _command('min_style', 'cg'),
                _command(
                    'minimize',
                    f'{minimize["etol"]:.0e} {minimize["ftol"]:.0e} '
                    f'{minimize["maxiter"]} {minimize["maxeval"]}',
                ),
            ]
        if protocol['velocity']:
            out += [
                '',
                _command('velocity', 'all create ${T} ${SEED} dist gaussian'),
            ]
        for item in protocol['stages']:
            stage += 1
            ensemble = item['ensemble']
            steps = item['steps']
            fix_id = f'stage{stage}'
            if ensemble == 'nvt':
                title = f'NVT ({steps} steps at ${{T}} K)'
                fix = _command(
                    'fix', f'{fix_id} all nvt temp ${{T}} ${{T}} ${{T_damp}}'
                )
            else:
                title = f'NVE ({steps} steps)'
                fix = _command('fix', f'{fix_id} all nve')
            out += [
                '',
                f'print "========== Stage {stage}: {title} =========="',
                fix,
                _command('run', steps),
                _command('unfix', fix_id),
            ]
        out += [
            '',
            _command('write_data', 'final.data'),
            _command('write_restart', 'final.restart'),
            'print "========== Complete =========="',
        ]
        return '\n'.join(out) + '\n'

    def render_run_script(self, build, params, ff, site=None):
        names = self.filenames(ff)
        protocol = _resolved_protocol(params, ff)
        required = [names['data']] + [
            item['name'] for item in ff.potential_files.values()
        ]
        resources = {key: ff.site_defaults.get(key) for key in RESOURCE_KEYS}
        job = Job(
            input_name=names['input'],
            required=required,
            lammps_vars=_lammps_vars(protocol),
            job_name=f'{ff.short_name}_md_{build.n_atoms}',
            **resources,
        )
        if site is None:
            site = sites.builtin_registry().get(sites.DEFAULT_SITE)
        return render_job_script(job, site)

    def render_all(self, build, params, ff, site=None):
        return {
            'data': self.render_data(build, params, ff),
            'input': self.render_input(build, params, ff),
            'runscript': self.render_run_script(build, params, ff, site),
            'xyz': self.render_xyz(build, params, ff),
        }

    def write(self, build, params, ff, directory, target='all', site=None):
        if target not in WRITE_TARGETS:
            raise RecipeError(
                f'unknown target {target!r}; options: {", ".join(WRITE_TARGETS)}'
            )
        names = self.filenames(ff)
        texts = self.render_all(build, params, ff, site)
        roles = [r for r in texts if target in ('all', r)]
        os.makedirs(directory, exist_ok=True)
        written = {}
        for role in roles:
            path = os.path.join(directory, names[role])
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write(texts[role])
            if role == 'runscript':
                os.chmod(path, 0o755)
            written[role] = names[role]
        return written

    def summary(self, params, build, ff):
        protocol = _resolved_protocol(params, ff)
        stages = ', '.join(f'{s["ensemble"]} {s["steps"]}' for s in protocol['stages'])
        pairs = [
            ('Structure source', params.structure['source']),
            ('Placement requests', str(len(params.placement))),
            ('Boundary', params.boundary or 'from structure'),
            ('Minimize', 'yes' if protocol['minimize'] is not None else 'no'),
            ('Stages (steps)', stages or 'none'),
        ]
        if build is not None:
            pairs.append(('Atoms', f'{build.n_atoms} ({build.builder})'))
        return pairs

    def manifest_system(self, build, params, ff):
        protocol = _resolved_protocol(params, ff)
        placement = [
            {
                'species': p.request.species,
                'template': p.request.template,
                'count': p.request.count,
                'region': [list(axis) for axis in p.request.region],
                'min_distance': p.request.min_distance,
                'seed': p.request.seed,
                'orientation': p.request.orientation,
            }
            for p in build.placements
        ]
        return {
            'recipe': self.name,
            'builder': build.builder,
            'seed': None,
            'n_atoms': build.n_atoms,
            'structure': build.structure,
            'placement': placement,
            'parameters': {'protocol': protocol},
            'seeds': {
                'velocity': protocol['velocity_seed'] if protocol['velocity'] else None,
                'placement': [p.request.seed for p in build.placements],
            },
        }


RECIPE = register(GenericMdRecipe())
