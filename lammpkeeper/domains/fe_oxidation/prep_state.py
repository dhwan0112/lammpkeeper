from numbers import Integral

from lammpkeeper.domains.fe_oxidation.constants import A_FE_BCC, O2_BOND_LENGTH
from lammpkeeper.common.mapping import element_order
from lammpkeeper import sites
from lammpkeeper.forcefields import builtin_registry

ACE_ELEMENTS = ' '.join(element_order('ace'))


LEGACY_PRESET_NAMES = ('ace', 'reaxff2010', 'reaxff2015')


def _preset_from_entry(entry):
    protocol = entry.protocol_defaults
    minimize = protocol.get('minimize', {})
    site = entry.site_defaults
    potentials = entry.potential_files
    pair_coeff = entry.pair_coeff_lines()
    preset = {
        'label': entry.label,
        'reference': entry.reference,
        'unit_system': entry.units,
        'atom_style': entry.atom_style,
        'pair_style': entry.pair_style,
    }
    if 'main' in potentials:
        preset['potential_file'] = potentials['main']['name']
    preset['pair_coeff'] = pair_coeff[0] if pair_coeff else ''
    preset['dt'] = entry.timestep_native()
    preset['dt_display_fs'] = entry.timestep_fs
    preset['T_damp'] = entry.damping_native()
    preset['T_damp_display_fs'] = entry.thermostat_damping['fs']
    preset['rc'] = entry.cutoff_angstrom
    preset['atom_types'] = entry.type_labels()
    preset['masses'] = entry.masses()
    preset['has_spin'] = entry.family == 'ace'
    preset['has_qeq'] = entry.family == 'reaxff'
    for key in ('thermo_interval', 'dump_interval', 'thermo_fields'):
        if key in protocol:
            preset[key] = protocol[key]
    preset['dump_fields'] = entry.output['dump_fields']
    for key in ('eq_ps', 'ox_ps', 'spin_ps'):
        if key in protocol:
            preset[key] = protocol[key]
    for key in ('etol', 'ftol', 'maxiter', 'maxeval'):
        if key in minimize:
            preset[f'min_{key}'] = minimize[key]
    for key in ('ncpus', 'memory_gb', 'walltime_hr'):
        if key in site:
            preset[key] = site[key]
    preset['nproc_x'] = site.get('nproc_x')
    preset['nproc_y'] = site.get('nproc_y')
    return preset


_BUILTIN_FF = builtin_registry()
FF_ENTRIES = {name: _BUILTIN_FF.get(name) for name in LEGACY_PRESET_NAMES}
FF_PRESETS = {name: _preset_from_entry(entry) for name, entry in FF_ENTRIES.items()}


def entry_of(state):
    entry = getattr(state, 'ff_entry', None)
    if entry is not None:
        return entry
    preset = getattr(state, 'ff', None)
    for name, known in FF_PRESETS.items():
        if preset is known or preset == known:
            return FF_ENTRIES[name]
    raise ValueError(
        'state carries neither a force-field entry nor a built-in preset dictionary'
    )


def family_of(state):
    try:
        return entry_of(state).family
    except ValueError:
        return None


WALL_CUTOFF = max(p['rc'] for p in FF_PRESETS.values())


class PreState:
    _GEOMETRY_FIELDS = (
        'surface',
        'nx',
        'ny',
        'nz',
        'a_fe',
        'n_o2',
        'o2_bond',
        'o2_separation',
        'vacuum',
        'seed',
        'n_fixed_layers',
        'n_thermostat_layers',
    )

    def __setattr__(self, name, value):
        if name in self._GEOMETRY_FIELDS and name in self.__dict__:
            if self.__dict__[name] != value:
                object.__setattr__(self, 'build_result', None)
        object.__setattr__(self, name, value)

    def geometry_signature(self):
        return tuple(getattr(self, name) for name in self._GEOMETRY_FIELDS)

    def __init__(self):
        self.reset()

    def reset(self):
        self.surface = '100'
        self.nx = 10
        self.ny = 10
        self.nz = 20
        self.a_fe = A_FE_BCC
        self.n_o2 = 40
        self.o2_bond = O2_BOND_LENGTH
        self.o2_separation = 3.0
        self.vacuum = 35.0
        self.seed = 42

        self.n_fixed_layers = 3
        self.n_thermostat_layers = 4

        self.forcefield = None
        self._ff_preset = {}
        self._ff_entry = None

        self.temperature = 300
        self.velocity_seed = 12345
        self.boundary = 'p p f'
        self.eq_ps = None
        self.ox_ps = None
        self.spin_ps = None
        self.mc_every = 10
        self.mc_n = 100

        self.thermo_interval = None
        self.dump_interval = None
        self.dump_dense_ps = 50
        self.dump_dense_interval = 500

        site = self.__dict__.get('_site')
        if site is None:
            site = sites.builtin_registry().get(sites.DEFAULT_SITE)
        self._site = site
        self._site_chosen = self.__dict__.get('_site_chosen', False)
        self.job_name = None
        self.queue = None
        self.ncpus = None
        self.memory_gb = None
        self.walltime_hr = None
        self.modules = None
        self.lammps_bin = None
        self._select_site(site, self._site_chosen)
        self.use_scratch = True
        self.nproc_x = None
        self.nproc_y = None

        self.output_dir = '.'

        self.build_result = None

        self.set_ff('reaxff2010')

    def _select_site(self, profile, chosen=True):
        site_modules = profile.modules
        self._site = profile
        self._site_chosen = chosen
        self.queue = profile.queue
        self.modules = None if site_modules is None else list(site_modules['load'])
        self.lammps_bin = profile.lammps.get('path')

    def set_ff(self, ff_name):
        ff_name = ff_name.lower()
        if ff_name not in FF_PRESETS:
            return False
        self.forcefield = ff_name
        self._ff_preset = FF_PRESETS[ff_name]
        self._ff_entry = FF_ENTRIES[ff_name]
        return True

    def set_ff_entry(self, entry):
        digest = entry.sha256()
        for key, known in FF_ENTRIES.items():
            if known.sha256() == digest:
                self.set_ff(key)
                return
        self.forcefield = entry.name
        self._ff_preset = _preset_from_entry(entry)
        self._ff_entry = entry

    @property
    def ff_entry(self):
        return self._ff_entry

    @property
    def ff(self):
        return self._ff_preset

    @property
    def unit_system(self):
        return self._ff_preset.get('unit_system', 'metal')

    @property
    def atom_style(self):
        return self._ff_preset.get('atom_style', 'atomic')

    @property
    def rc(self):
        return self._ff_preset.get('rc', 5.0)

    @property
    def wall_cutoff(self):
        return WALL_CUTOFF

    @property
    def dt_display_fs(self):
        return self._ff_preset.get('dt_display_fs', 0.25)

    @property
    def has_spin(self):
        return self._ff_preset.get('has_spin', False)

    @property
    def has_qeq(self):
        return self._ff_preset.get('has_qeq', False)

    def get_eq_ps(self):
        return (
            self.eq_ps if self.eq_ps is not None else self._ff_preset.get('eq_ps', 100)
        )

    def get_ox_ps(self):
        return (
            self.ox_ps if self.ox_ps is not None else self._ff_preset.get('ox_ps', 200)
        )

    def get_spin_ps(self):
        return (
            self.spin_ps
            if self.spin_ps is not None
            else self._ff_preset.get('spin_ps', 0)
        )

    def get_thermo_interval(self):
        return (
            self.thermo_interval
            if self.thermo_interval is not None
            else self._ff_preset.get('thermo_interval', 100)
        )

    def get_dump_interval(self):
        return (
            self.dump_interval
            if self.dump_interval is not None
            else self._ff_preset.get('dump_interval', 1000)
        )

    def _fallback(self, key):
        return self._site.resource_fallbacks[key]

    def get_ncpus(self):
        value = (
            self.ncpus
            if self.ncpus is not None
            else self._ff_preset.get('ncpus', self._fallback('ncpus'))
        )
        if not isinstance(value, Integral) or isinstance(value, bool) or value < 1:
            raise ValueError('ncpus must be a positive integer')
        return value

    def get_processor_grid(self):
        ncpus = self.get_ncpus()
        if self.nproc_x is not None or self.nproc_y is not None:
            grid = (self.nproc_x, self.nproc_y)
            if any(
                not isinstance(n, Integral) or isinstance(n, bool) or n < 1
                for n in grid
            ):
                raise ValueError('nproc_x and nproc_y must both be positive integers')
            if grid[0] * grid[1] != ncpus:
                raise ValueError('nproc_x * nproc_y must equal ncpus')
            return grid
        grid = (self.ff.get('nproc_x'), self.ff.get('nproc_y'))
        if all(grid) and grid[0] * grid[1] == ncpus:
            return grid
        return ('*', '*')

    def get_memory_gb(self):
        return (
            self.memory_gb
            if self.memory_gb is not None
            else self._ff_preset.get('memory_gb', self._fallback('memory_gb'))
        )

    def get_walltime_hr(self):
        return (
            self.walltime_hr
            if self.walltime_hr is not None
            else self._ff_preset.get('walltime_hr', self._fallback('walltime_hr'))
        )

    def get_job_name(self):
        if self.job_name:
            return self.job_name
        entry = self._ff_entry
        name = entry.short_name if entry is not None else self.forcefield
        return f"{name}_o2_{self.n_o2}_{self.temperature}K"

    def ps_to_steps(self, ps):
        if self.unit_system == 'metal':
            dt_ps = self._ff_preset['dt']
            return round(ps / dt_ps)
        else:
            dt_fs = self._ff_preset['dt']
            return round(ps * 1000.0 / dt_fs)
