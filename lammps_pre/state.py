"""
PreState: simulation configuration container for lammps-pre.

All parameters needed to build a structure and generate LAMMPS input files
are stored here. Force-field presets auto-populate unit system, atom style,
timestep, and output fields when the user selects a force field.
"""

from numbers import Integral

from lammps_pre import A_FE_BCC, O2_BOND_LENGTH
from lammpkeeper.common.mapping import element_order
from lammpkeeper.forcefields import builtin_registry

# Element symbols in atom-type order, as LAMMPS wants them in `pair_coeff` and
# `dump_modify ... element`. Sourced from the shared mapping so the convention
# prep writes can never drift from the one post reads back.
ACE_ELEMENTS = ' '.join(element_order('ace'))  # 'Fe Mn O'

# ═══════════════════════════════════════════════════════════════
# Force Field Presets
# ═══════════════════════════════════════════════════════════════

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


# ═══════════════════════════════════════════════════════════════
# Wall cutoff — shared by every force field on purpose
# ═══════════════════════════════════════════════════════════════
#
# The reflective wall (`fix wall_lower_o`) has to sit at least one interaction
# cutoff above the slab, so the O2 gas cannot feel the Fe until the oxidation
# stage lifts the wall. The obvious way to do that is to use each force field's
# own cutoff — which is what this used to do, and it quietly broke the invariant
# the whole study rests on: *all force fields must start from identical
# coordinates, differing only in file format.*
#
# The wall anchors both the O2 placement band and the box height, so a 2 A
# difference in cutoff (ACE 7.0 vs ReaxFF 5.0) put the O2 layer 2 A higher and
# the box 2 A taller for ACE. The Fe slab matched; the gas did not.
#
# Using the LARGEST cutoff for every force field satisfies all of them at once
# (7.0 >= 5.0, so the ReaxFF gas is still beyond its own cutoff) and makes the
# geometry force-field independent. ACE output is unchanged; ReaxFF now matches
# it exactly.
WALL_CUTOFF = max(p['rc'] for p in FF_PRESETS.values())  # 7.0 A (ACE)


# ═══════════════════════════════════════════════════════════════
# PreState
# ═══════════════════════════════════════════════════════════════


class PreState:
    """Mutable Fe/O setup with preset defaults and explicit user overrides.

    Geometry lengths are Angstrom, requested durations are ps, and displayed
    timesteps are fs. Native timestep/damping values use ps for metal (ACE) or
    fs for real (ReaxFF). Presets describe this oxidation workflow, not arbitrary
    elements: ACE's second type is an Fe spin state in a Mn potential slot and
    retains the Fe mass. Selecting a preset does not copy or reset overrides.
    """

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
        """Invalidate cached coordinates when an existing geometry setting changes."""
        # Cover both interactive setters and direct Python API edits. Force-field
        # selection is deliberately excluded: every preset shares the geometry.
        if name in self._GEOMETRY_FIELDS and name in self.__dict__:
            if self.__dict__[name] != value:
                object.__setattr__(self, 'build_result', None)
        object.__setattr__(self, name, value)

    def geometry_signature(self):
        """Snapshot geometry inputs in fixed order for writer stale-build checks.

        Force-field and temperature settings are excluded: they change the run
        protocol or representation, not the shared initial coordinates.
        """
        return tuple(getattr(self, name) for name in self._GEOMETRY_FIELDS)

    def __init__(self):
        """Initialize through reset so fresh and explicitly reset shells agree."""
        self.reset()

    def reset(self):
        """Discard builds and overrides, restoring the default oxidation setup.

        None-valued timing/output/HPC settings defer to the selected preset.
        The boundary string is emitted into LAMMPS; the slab/gas builder itself
        assumes lateral periodic geometry and a nonperiodic vertical direction.
        """
        # ── Structure ──
        self.surface = '100'
        self.nx = 10
        self.ny = 10
        self.nz = 20
        self.a_fe = A_FE_BCC
        self.n_o2 = 40
        self.o2_bond = O2_BOND_LENGTH
        self.o2_separation = 3.0
        self.vacuum = 35.0
        # Structure RNG only: velocity creation and ACE spin/MC use separate seeds.
        self.seed = 42

        # ── Regions ──
        self.n_fixed_layers = 3
        self.n_thermostat_layers = 4

        # ── Force field (populated by set_ff) ──
        self.forcefield = None
        self._ff_preset = {}
        self._ff_entry = None

        # ── Simulation ──
        self.temperature = 300
        # Rendered as SEED for thermal equilibration, not for initial ACE spin EQ.
        self.velocity_seed = 12345
        self.boundary = 'p p f'
        self.eq_ps = None  # None = use FF default
        self.ox_ps = None
        self.spin_ps = None
        self.mc_every = 10
        self.mc_n = 100

        # ── Output ──
        self.thermo_interval = None  # None = use FF default
        self.dump_interval = None
        self.dump_dense_ps = 50  # ACE only
        self.dump_dense_interval = 500

        # ── HPC ──
        self.job_name = None  # None = auto
        self.queue = 'colo-chmlu'
        self.ncpus = None
        self.memory_gb = None
        self.walltime_hr = None
        self.modules = ['gcc/9.2.0', 'openmpi/4.1.2']
        self.lammps_bin = '${HOME}/local/lammps/bin/lmp'
        self.use_scratch = True
        self.nproc_x = None
        self.nproc_y = None

        # ── Output directory ──
        self.output_dir = '.'

        # ── Build result (populated after build) ──
        self.build_result = None

        # Set default ff
        self.set_ff('reaxff2010')

    def set_ff(self, ff_name):
        ff_name = ff_name.lower()
        if ff_name not in FF_PRESETS:
            return False
        self.forcefield = ff_name
        self._ff_preset = FF_PRESETS[ff_name]
        self._ff_entry = FF_ENTRIES[ff_name]
        return True

    def set_ff_entry(self, entry):
        self.forcefield = entry.name
        self._ff_preset = _preset_from_entry(entry)
        self._ff_entry = entry

    # ── Convenience accessors (preset with user override) ──

    @property
    def ff_entry(self):
        return self._ff_entry

    @property
    def ff(self):
        """Expose the selected preset, including its type labels and native units."""
        return self._ff_preset

    @property
    def unit_system(self):
        """Return the LAMMPS unit style used for native time conversion."""
        return self._ff_preset.get('unit_system', 'metal')

    @property
    def atom_style(self):
        """Choose charge-bearing ReaxFF records or atomic ACE spin-type records."""
        return self._ff_preset.get('atom_style', 'atomic')

    @property
    def rc(self):
        """This force field's own interaction cutoff (informational)."""
        return self._ff_preset.get('rc', 5.0)

    @property
    def wall_cutoff(self):
        """Cutoff used to place the O2 wall — the same for every force field.

        Deliberately NOT self.rc: see WALL_CUTOFF above. Keeping the geometry
        force-field independent is what makes the cross-force-field comparison
        fair.
        """
        return WALL_CUTOFF

    @property
    def dt_display_fs(self):
        """Return the preset timestep in fs, independent of its native unit style."""
        return self._ff_preset.get('dt_display_fs', 0.25)

    @property
    def has_spin(self):
        """Indicate whether the protocol uses Fe type swaps as Ising spin states."""
        return self._ff_preset.get('has_spin', False)

    @property
    def has_qeq(self):
        """Indicate whether the preset requires reactive charge equilibration."""
        return self._ff_preset.get('has_qeq', False)

    def get_eq_ps(self):
        """Resolve equilibration duration in ps, preserving an explicit zero."""
        return (
            self.eq_ps if self.eq_ps is not None else self._ff_preset.get('eq_ps', 100)
        )

    def get_ox_ps(self):
        """Resolve oxidation duration in ps; rendering validates its range."""
        return (
            self.ox_ps if self.ox_ps is not None else self._ff_preset.get('ox_ps', 200)
        )

    def get_spin_ps(self):
        """Resolve spin-equilibration ps, normally zero for non-spin presets."""
        return (
            self.spin_ps
            if self.spin_ps is not None
            else self._ff_preset.get('spin_ps', 0)
        )

    def get_thermo_interval(self):
        """Resolve thermodynamic output cadence in steps, not physical time."""
        return (
            self.thermo_interval
            if self.thermo_interval is not None
            else self._ff_preset.get('thermo_interval', 100)
        )

    def get_dump_interval(self):
        """Resolve ordinary trajectory cadence in steps, outside ACE's dense phase."""
        return (
            self.dump_interval
            if self.dump_interval is not None
            else self._ff_preset.get('dump_interval', 1000)
        )

    def get_ncpus(self):
        """Resolve MPI ranks and reject nonpositive/noninteger values, including bool."""
        value = (
            self.ncpus if self.ncpus is not None else self._ff_preset.get('ncpus', 24)
        )
        if not isinstance(value, Integral) or isinstance(value, bool) or value < 1:
            raise ValueError('ncpus must be a positive integer')
        return value

    def get_processor_grid(self):
        """Resolve the lateral processor grid, with one rank layer along z.

        Explicit x/y counts must both be positive integers whose product equals
        ncpus. A compatible preset grid is retained; otherwise wildcards let
        LAMMPS partition x/y automatically rather than emitting a stale grid.
        """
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
        """Resolve total PBS memory in GB without changing the stored override."""
        return (
            self.memory_gb
            if self.memory_gb is not None
            else self._ff_preset.get('memory_gb', 48)
        )

    def get_walltime_hr(self):
        """Resolve PBS walltime in hours rather than simulation duration."""
        return (
            self.walltime_hr
            if self.walltime_hr is not None
            else self._ff_preset.get('walltime_hr', 72)
        )

    def get_job_name(self):
        """Prefer an explicit PBS name, else label the preset/O2/temperature case."""
        if self.job_name:
            return self.job_name
        entry = self._ff_entry
        name = entry.short_name if entry is not None else self.forcefield
        return f"{name}_o2_{self.n_o2}_{self.temperature}K"

    def ps_to_steps(self, ps):
        """Round requested ps to whole steps using the preset's native timestep.

        Metal dt is already ps; the non-metal branch assumes the fs timestep
        used by the supported real-unit presets. This helper does not validate
        durations or add support for other LAMMPS unit styles.
        """
        if self.unit_system == 'metal':
            dt_ps = self._ff_preset['dt']
            return round(ps / dt_ps)
        else:
            dt_fs = self._ff_preset['dt']
            return round(ps * 1000.0 / dt_fs)
