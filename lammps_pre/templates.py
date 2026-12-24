"""
LAMMPS input script and PBS run script templates.

Renders force-field-specific input scripts from PreState parameters.
Protocols retain the Fe/O production workflow with documented safety repairs;
rendering alone does not validate a potential or the target site's runtime.

The multiline bodies are generated artifacts: Python-side documentation stays
outside them so maintenance notes do not change submitted LAMMPS/Bash inputs.
These renderers return text only; no solver, scheduler, or shell is executed.
"""

import math

from lammps_pre import VERSION
from lammps_pre.state import entry_of, family_of
from lammps_pre.writers import get_filenames
from lammpkeeper.forcefields import ForceFieldError, builtin_registry


# ═══════════════════════════════════════════════════════════════
# Input Script Renderer
# ═══════════════════════════════════════════════════════════════


RESTART_INTERVAL_PS = 10.0
BOUNDARY_STYLES = frozenset('pfsm')
SEED_PRIME = 2147483647
ACE_SEED_STREAMS = (
    ('seed_spin_init', 48271),
    ('seed_spin_mobile', 69621),
    ('seed_mc_swap', 40692),
    ('seed_spin_velocity', 39373),
)


def derived_seed(seed, multiplier):
    return (((seed - 1) % (SEED_PRIME - 1) + 1) * multiplier) % SEED_PRIME


def _ace_seed_lines():
    return '\n'.join(
        f'variable        {name} equal '
        f'(((${{SEED}}-1)%{SEED_PRIME - 1}+1)*{multiplier})%{SEED_PRIME}'
        for name, multiplier in ACE_SEED_STREAMS
    )


OXIDE_METAL = 'Fe'
OXIDE_ANION = 'O'
REAXFF_ALTERNATES = {'2010': 'reaxff2010', '2015': 'reaxff2015'}
EMITTED_EXTRA_SECTIONS = ('after_pair',)


def _entry(state):
    if state.forcefield is None:
        raise ValueError('no force field selected')
    return entry_of(state)


def _command(line):
    command, _, rest = line.partition(' ')
    return f'{command:<15} {rest}' if rest else command


def _extra_lines(entry):
    extra = entry.extra_lines
    unsupported = sorted(set(extra) - set(EMITTED_EXTRA_SECTIONS))
    if unsupported:
        raise ValueError(
            f'force field {entry.name!r}: extra_lines sections {unsupported} are not '
            f'emitted by the Fe-O protocol templates (emitted: '
            f'{list(EMITTED_EXTRA_SECTIONS)})'
        )
    return [_command(line) for line in extra.get('after_pair', [])]


def _extra_block(entry):
    lines = _extra_lines(entry)
    return '\n'.join(lines) + '\n\n' if lines else ''


def _dump_element(entry):
    if entry.output['dump_element']:
        return f" element {' '.join(entry.slots())}"
    return ''


def _roles(entry):
    metal_up = entry.type_of_element(OXIDE_METAL)
    anion = entry.type_of_element(OXIDE_ANION)
    return metal_up, anion


def _group_types(entry, symbol):
    return ' '.join(str(t) for t in entry.role_type_ids(symbol))


def _main_potential(entry):
    potentials = entry.potential_files
    if 'main' not in potentials:
        raise ForceFieldError(
            f"{entry.source}: potential_files needs a 'main' entry for the Fe-O "
            f'ReaxFF protocol'
        )
    return potentials['main']['name']


def _reaxff_version(entry):
    for version, name in REAXFF_ALTERNATES.items():
        if entry.name == name:
            return version
    return None


def _reaxff_potential_selection(entry, version):
    if version is None:
        return f'variable        ffield string {_main_potential(entry)}'
    registry = builtin_registry()
    files = {v: _main_potential(registry.get(n)) for v, n in REAXFF_ALTERNATES.items()}
    first, second = list(files)
    return (
        f'variable        ffield string {files[first]}\n'
        f'if "${{FF}} == {second}" then &\n'
        f'    "variable ffield string {files[second]}"'
    )


def _ace_roles(entry):
    up, anion = _roles(entry)
    metal = entry.role_type_ids(OXIDE_METAL)
    down = [t for t in metal if t != up]
    if len(down) != 1:
        raise ForceFieldError(
            f'{entry.source}: the ACE spin protocol needs the metal group of the '
            f'element {OXIDE_METAL!r} to hold exactly two types (up and down), '
            f'got {metal}'
        )
    return up, down[0], anion


def _ace_type_mapping(entry, up, down):
    labels = entry.type_labels()
    slots = {t['type']: t['slot'] for t in entry.types}
    masses = entry.masses()
    slot_width = max(len(slot) for slot in slots.values()) + 2
    label_width = max(len(labels[up]), len(labels[down]))
    lines = []
    for tid in sorted(labels):
        head = f"#   Type {tid} {f'({slots[tid]})':<{slot_width}} = "
        if tid == up:
            lines.append(f"{head}{labels[tid]:<{label_width}} (spin up)")
        elif tid == down:
            lines.append(
                f"{head}{labels[tid]:<{label_width}} (spin down)  "
                f"[mass = {masses[tid]}]"
            )
        else:
            lines.append(f"{head}{labels[tid]}")
    return '\n'.join(lines)


def check_boundary(text):
    fields = str(text).split()
    if len(fields) != 3:
        raise ValueError(f'boundary needs three fields (x y z), got {text!r}')
    for axis, field in zip('xyz', fields):
        if (
            not 1 <= len(field) <= 2
            or set(field) - BOUNDARY_STYLES
            or ('p' in field and field != 'p')
        ):
            raise ValueError(
                f'boundary {axis} field {field!r} is not a LAMMPS boundary style '
                '(p, f, s, m, or a lo/hi pair such as fs)'
            )
    if fields[0] != 'p' or fields[1] != 'p':
        raise ValueError(
            f'boundary {text!r}: slab and gas placement assume periodic x and y; '
            'use "p p f"'
        )
    if 'p' in fields[2]:
        raise ValueError(
            f'boundary {text!r}: the reflecting z walls (fix wall/reflect) need a '
            'nonperiodic z; use f, s or m for z'
        )
    return ' '.join(fields)


def render_input_script(build, state):
    """Validate finite nonnegative ps durations, then select an oxidation protocol.

    Zero-length stages are allowed. Dense-dump duration is checked even for a
    non-ACE preset; ACE clamps the dense interval to total oxidation duration
    inside LAMMPS. Unknown force fields raise instead of guessing a template.
    Geometry freshness is checked by writer callers, not this renderer.
    Boundary text is emitted verbatim; the reflecting z walls require a compatible
    nonperiodic z boundary, and placement still assumes periodic x/y.
    """
    for name, value in (
        ('equilibration time', state.get_eq_ps()),
        ('oxidation time', state.get_ox_ps()),
        ('spin time', state.get_spin_ps()),
        ('dense dump time', state.dump_dense_ps),
    ):
        if not math.isfinite(value) or value < 0:
            raise ValueError(f'{name} must be finite and nonnegative')
    check_boundary(state.boundary)
    ff = state.forcefield
    family = family_of(state)
    if family == 'ace':
        return _render_ace(build, state)
    elif family == 'reaxff':
        return _render_reaxff(build, state)
    else:
        raise ValueError(f"No template for force field: {ff}")


def _render_ace(build, state):
    s = state
    ff = s.ff
    entry = _entry(s)
    names = get_filenames(s)
    up, down, anion = _ace_roles(entry)
    metal_types = _group_types(entry, OXIDE_METAL)
    pair_coeff = '\n'.join(
        f'pair_coeff      {line}' for line in entry.pair_coeff_lines()
    )
    extra = _extra_block(entry)
    dump_element = _dump_element(entry)
    nproc_x, nproc_y = s.get_processor_grid()
    seed_lines = _ace_seed_lines()

    return f"""\
# ===================================================================
# Fe Slab + O2 Oxidation — ACE
# Generated by lammps-pre v{VERSION}
# ===================================================================
#
# Usage:
#   lmp -var T {s.temperature} -var SEED {s.velocity_seed} -in {names['input']}
#
# Potential: {entry.reference}
#
# Type mapping (Ising spin encoding):
{_ace_type_mapping(entry, up, down)}
# ===================================================================

# --- Default variables (overridable via command line) ---
variable        T        index {s.temperature}
variable        SEED     index {s.velocity_seed}
variable        SPIN_PS  index {s.get_spin_ps()}
variable        EQ_PS    index {s.get_eq_ps()}
variable        OX_PS    index {s.get_ox_ps()}
variable        DENSE_PS index {s.dump_dense_ps}
variable        MC_EVERY index {s.mc_every}
variable        MC_N     index {s.mc_n}
variable        NPROC_X  index {nproc_x}
variable        NPROC_Y  index {nproc_y}

# --- Derived variables ---
variable        dt        equal {entry.timestep_native()}
variable        T_damp    equal {entry.thermostat_damping['expr']}
variable        spin_steps equal round(${{SPIN_PS}}/${{dt}})
variable        eq_steps   equal round(${{EQ_PS}}/${{dt}})
variable        ox_steps   equal round(${{OX_PS}}/${{dt}})
# Clamp with ternary(): LAMMPS min()/max() take one vector argument only.
variable        ox_dense_req equal round(${{DENSE_PS}}/${{dt}})
variable        ox_dense_pos equal ternary(${{ox_dense_req}}>0,${{ox_dense_req}},0)
variable        ox_dense   equal ternary(${{ox_steps}}<${{ox_dense_pos}},${{ox_steps}},${{ox_dense_pos}})
variable        ox_remain  equal ternary(${{ox_steps}}-${{ox_dense}}>0,${{ox_steps}}-${{ox_dense}},0)
{seed_lines}

variable        label     string ace_${{T}}K

# ===================================================================
# Basic Settings
# ===================================================================
units           {entry.units}
atom_style      {entry.atom_style}
boundary        {s.boundary}
processors      ${{NPROC_X}} ${{NPROC_Y}} 1
read_data       {names['data']}

# --- Spin initialization: fixed layer = all Fe_down, mobile = 50/50 ---
set             type {up} type/fraction {down} 1.0 ${{seed_spin_init}}

# --- ACE potential ---
pair_style      {entry.pair_style}
{pair_coeff}

{extra}neighbor        2.0 bin
neigh_modify    every 1 delay 0 check yes

# ===================================================================
# Region Definitions
# ===================================================================
include         {names['regions']}

region          r_fixed block INF INF INF INF INF ${{z_fixed_top}}
group           g_fixed region r_fixed
group           g_mobile subtract all g_fixed

group           g_fe      type {metal_types}
group           g_o       type {anion}

region          r_lower_nvt block INF INF INF INF ${{z_fixed_top}} ${{z_lower_nvt_top}}
region          r_nve block INF INF INF INF ${{z_lower_nvt_top}} ${{z_nve_top}}
region          r_upper_nvt block INF INF INF INF ${{z_wall_lower}} INF

group           g_lower_nvt region r_lower_nvt
group           g_nve region r_nve
group           g_upper_nvt region r_upper_nvt

# --- Restore mobile Fe to 50/50 spin ---
group           g_fe_mobile intersect g_fe g_mobile
set             group g_fe_mobile type/fraction {up} 0.5 ${{seed_spin_mobile}}

# --- Walls ---
fix             wall_upper all wall/reflect zhi EDGE
fix             wall_lower_o g_o wall/reflect zlo v_z_wall_lower

# --- Frozen layer ---
velocity        g_fixed set 0.0 0.0 0.0
fix             freeze g_fixed setforce 0.0 0.0 0.0

# --- MC spin swap ---
fix             mc_spin g_fe_mobile atom/swap ${{MC_EVERY}} ${{MC_N}} ${{seed_mc_swap}} ${{T}} &
                semi-grand yes types {up} {down} mu 0.0 0.0

# --- Diagnostics ---
compute         temp_mobile g_mobile temp
compute         o_z g_o property/atom z
compute         o_z_min g_o reduce min c_o_z
compute         o_z_max g_o reduce max c_o_z

# --- Output ---
thermo          {s.get_thermo_interval()}
thermo_style    custom {ff['thermo_fields']}
thermo_modify   temp temp_mobile
log             ${{label}}.log
variable        restart_steps equal round({RESTART_INTERVAL_PS}/${{dt}})
restart         ${{restart_steps}} restart_${{label}}.a restart_${{label}}.b

dump            traj all custom {s.get_dump_interval()} traj_${{label}}.lammpstrj &
                {ff['dump_fields']}
dump_modify     traj sort id{dump_element} format float %12.6f

# ===================================================================
# Stage 0: Spin Equilibration (${{SPIN_PS}} ps)
# ===================================================================
print "========== Stage 0: Spin Equilibration (${{SPIN_PS}} ps at ${{T}} K) =========="
timestep        ${{dt}}
velocity        g_mobile create ${{T}} ${{seed_spin_velocity}} dist gaussian

fix             nvt_lower g_lower_nvt nvt temp ${{T}} ${{T}} ${{T_damp}}
fix             nve_middle g_nve nve
fix             nvt_upper g_upper_nvt nvt temp ${{T}} ${{T}} ${{T_damp}}

run             ${{spin_steps}}

print "========== Spin Eq Complete =========="

# ===================================================================
# Stage 1: Energy Minimization
# ===================================================================
print "========== Stage 1: Energy Minimization =========="
unfix           nvt_lower
unfix           nve_middle
unfix           nvt_upper

min_style       cg
minimize        {ff['min_etol']:.0e} {ff['min_ftol']:.0e} {ff['min_maxiter']} {ff['min_maxeval']}

# ===================================================================
# Stage 2: Equilibration (${{EQ_PS}} ps)
# ===================================================================
print "========== Stage 2: Equilibration (${{EQ_PS}} ps at ${{T}} K) =========="
timestep        ${{dt}}
velocity        g_mobile create ${{T}} ${{SEED}} dist gaussian

fix             nvt_lower g_lower_nvt nvt temp ${{T}} ${{T}} ${{T_damp}}
fix             nve_middle g_nve nve
fix             nvt_upper g_upper_nvt nvt temp ${{T}} ${{T}} ${{T_damp}}

run             ${{eq_steps}}

# ===================================================================
# Stage 3: Oxidation (${{OX_PS}} ps)
# ===================================================================
print "========== Stage 3: Oxidation (${{OX_PS}} ps at ${{T}} K) =========="

# 3a: First ${{DENSE_PS}} ps (clamped to oxidation duration) — dense dump ({s.dump_dense_interval} steps)
undump          traj
dump            traj_ox all custom {s.dump_dense_interval} traj_oxidation_${{label}}.lammpstrj &
                {ff['dump_fields']}
dump_modify     traj_ox sort id{dump_element} format float %12.6f

unfix           wall_lower_o
run             ${{ox_dense}}

# 3b: Remaining time — standard dump ({s.get_dump_interval()} steps)
undump          traj_ox
dump            traj_ox2 all custom {s.get_dump_interval()} traj_oxidation_${{label}}.lammpstrj &
                {ff['dump_fields']}
dump_modify     traj_ox2 sort id{dump_element} format float %12.6f append yes

run             ${{ox_remain}}

# ===================================================================
# Save
# ===================================================================
write_data      final_${{label}}.data
write_restart   final_${{label}}.restart
print "========== ${{label}} Complete =========="
"""


def _render_reaxff(build, state):
    """Render reactive minimization, thermal equilibration, and oxidation.

    Real units use fs dt, so requested ps are multiplied by 1000 before rounding
    to steps. The force-field version selects the external potential filename;
    type 1 is Fe and type 2 is O, with QEq every ten steps rather than ACE spin
    swaps. Thermostat damping is rendered as 100 timesteps.

    Static groups and walls use the same region include geometry as ACE. The
    gas-isolating lower wall is removed only for oxidation; the frozen layer
    and upper reflecting wall remain. ``build`` is not dereferenced because
    coordinates and boundaries are read from companion files at runtime.
    """
    s = state
    ff = s.ff
    entry = _entry(s)
    names = get_filenames(s)
    version = _reaxff_version(entry)
    usage_ff = f' -var FF {version}' if version else ''
    index_ff = f'variable        FF      index {version}\n' if version else ''
    label = 'reaxff${FF}' if version else entry.short_name
    potential = _reaxff_potential_selection(entry, version)
    slots = ' '.join(entry.slots())
    anion = entry.type_of_element(OXIDE_ANION)
    metal_types = _group_types(entry, OXIDE_METAL)
    extra = _extra_block(entry)
    dump_element = _dump_element(entry)

    return f"""\
# ===================================================================
# Fe Slab + O2 Oxidation — ReaxFF
# Generated by lammps-pre v{VERSION}
# ===================================================================
#
# Usage:
#   lmp -var T {s.temperature}{usage_ff} -var SEED {s.velocity_seed} -in {names['input']}
#
# Reference: {entry.reference}
# ===================================================================

# --- Default variables (overridable via command line) ---
variable        T       index {s.temperature}
{index_ff}variable        SEED    index {s.velocity_seed}
variable        EQ_PS   index {s.get_eq_ps()}
variable        OX_PS   index {s.get_ox_ps()}

# --- Derived variables ---
variable        dt      equal {entry.timestep_native()}
variable        T_damp  equal 100.0*${{dt}}
variable        eq_steps equal round(${{EQ_PS}}*1000/${{dt}})
variable        ox_steps equal round(${{OX_PS}}*1000/${{dt}})

variable        label   string {label}_${{T}}K

# --- Force field file selection ---
{potential}

# ===================================================================
# Basic Settings
# ===================================================================
units           {entry.units}
atom_style      {entry.atom_style}
boundary        {s.boundary}

read_data       {names['data']}

pair_style      {entry.pair_style}
pair_coeff      * * ${{ffield}} {slots}

{extra}neighbor        2.0 bin
neigh_modify    every 1 delay 0 check yes

# ===================================================================
# Region Definitions
# ===================================================================
include         {names['regions']}

region          r_fixed block INF INF INF INF INF ${{z_fixed_top}}
group           g_fixed region r_fixed
group           g_mobile subtract all g_fixed

group           g_fe type {metal_types}
group           g_o  type {anion}

region          r_lower_nvt block INF INF INF INF ${{z_fixed_top}} ${{z_lower_nvt_top}}
region          r_nve block INF INF INF INF ${{z_lower_nvt_top}} ${{z_nve_top}}
region          r_upper_nvt block INF INF INF INF ${{z_wall_lower}} INF

group           g_lower_nvt region r_lower_nvt
group           g_nve region r_nve
group           g_upper_nvt region r_upper_nvt

# --- Walls ---
fix             wall_upper all wall/reflect zhi EDGE
fix             wall_lower_o g_o wall/reflect zlo v_z_wall_lower

# --- Frozen layer ---
velocity        g_fixed set 0.0 0.0 0.0
fix             freeze g_fixed setforce 0.0 0.0 0.0

# --- Diagnostics ---
compute         temp_mobile g_mobile temp
compute         o_z g_o property/atom z
compute         o_z_min g_o reduce min c_o_z
compute         o_z_max g_o reduce max c_o_z

# --- Output ---
thermo          {s.get_thermo_interval()}
thermo_style    custom {ff['thermo_fields']}
thermo_modify   temp temp_mobile
log             ${{label}}.log
variable        restart_steps equal round({RESTART_INTERVAL_PS}*1000/${{dt}})
restart         ${{restart_steps}} restart_${{label}}.a restart_${{label}}.b

dump            traj all custom {s.get_dump_interval()} traj_${{label}}.lammpstrj &
                {ff['dump_fields']}
dump_modify     traj sort id{dump_element} format float %12.6f

# ===================================================================
# Stage 1: Energy Minimization
# ===================================================================
print "========== Stage 1: Energy Minimization =========="
min_style       cg
minimize        {ff['min_etol']:.0e} {ff['min_ftol']:.0e} {ff['min_maxiter']} {ff['min_maxeval']}

# ===================================================================
# Stage 2: Equilibration (${{EQ_PS}} ps)
# ===================================================================
print "========== Stage 2: Equilibration (${{EQ_PS}} ps at ${{T}} K) =========="
timestep        ${{dt}}
velocity        g_mobile create ${{T}} ${{SEED}} dist gaussian

fix             nvt_lower g_lower_nvt nvt temp ${{T}} ${{T}} ${{T_damp}}
fix             nve_middle g_nve nve
fix             nvt_upper g_upper_nvt nvt temp ${{T}} ${{T}} ${{T_damp}}

run             ${{eq_steps}}

# ===================================================================
# Stage 3: Oxidation (${{OX_PS}} ps)
# ===================================================================
print "========== Stage 3: Oxidation (${{OX_PS}} ps at ${{T}} K) =========="
unfix           wall_lower_o
run             ${{ox_steps}}

# ===================================================================
# Save
# ===================================================================
write_data      final_${{label}}.data
write_restart   final_${{label}}.restart
print "========== ${{label}} Complete =========="
"""


# ═══════════════════════════════════════════════════════════════
# PBS Run Script Renderer
# ═══════════════════════════════════════════════════════════════


def render_run_script(build, state):
    """Render the site-specific PBS/MPI launcher and recovery lifecycle.

    CPU validation (and ACE grid compatibility) happens before text is returned.
    Data, region, input, and potential files must already exist in the submission
    directory. Module/compiler paths are site assumptions, not portable discovery;
    an unavailable configured LAMMPS binary falls back to lmp/lmp_mpi on PATH.

    The emitted Bash always uses scratch: LKPR_SCRATCH overrides the default
    /hpctmp user/job path, and the path must be absolute. Exclusive mkdir refuses
    stale directories or symlinks; staging failures preserve scratch for manual
    recovery. Successful solver output copies to the working directory, while
    failed runs require exclusive creation of a failed_JOBID archive, preventing
    accidental mixing with an older failure. Hidden outputs are copied as child
    entries so source-root permissions do not replace destination permissions.
    Before any result copy, reject colliding destination symlinks, including
    nested/hidden entries and the named root (after trailing slash/dot removal).
    Source symlinks remain artifacts, not traversed trees. This copyback-only
    preflight assumes trusted, stable path ancestors: it is not atomic, a sandbox
    or protection for the earlier run.log tee, hardlinks or mount aliases.

    Scratch is deleted only after copyback succeeds and the script leaves it.
    Copy/cleanup failures are visible and nonzero; solver failures retain their
    status when recovery succeeds. Runtime directory paths and copied children
    are quoted, but required-file/module/variable lists intentionally use shell
    word splitting and configuration is interpolated as trusted shell text.
    The use_scratch state flag is not consulted by this template. ``build`` is
    retained for the renderer API rather than used to regenerate coordinates.
    """
    s = state
    entry = _entry(s)
    names = get_filenames(s)
    ncpus = s.get_ncpus()
    if s.has_spin:
        s.get_processor_grid()  # fail before generating an incompatible MPI job
    mem = s.get_memory_gb()
    wt = s.get_walltime_hr()
    job_name = s.get_job_name()

    # Input is staged separately; these whitespace-delimited companion names
    # include the external potential, which Python's write_all does not supply.
    required = [names['data'], names['regions']]
    required.extend(item['name'] for item in entry.potential_files.values())
    required_str = ' '.join(required)

    # Keep runtime variables aligned with the selected template. ReaxFF's seed
    # remains embedded in its input, whereas ACE also passes it on the command.
    version = _reaxff_version(entry)
    if entry.family == 'ace':
        lammps_vars = f'-var T {s.temperature} -var SEED {s.velocity_seed}'
    elif entry.family == 'reaxff' and version is not None:
        lammps_vars = f'-var T {s.temperature} -var FF {version}'
    else:
        lammps_vars = f'-var T {s.temperature}'

    modules_str = ' '.join(s.modules)

    return f"""\
#!/bin/bash
#PBS -N {job_name}
#PBS -q {s.queue}
#PBS -l select=1:ncpus={ncpus}:mpiprocs={ncpus}:mem={mem}gb
#PBS -l walltime={wt}:00:00
#PBS -j oe
#PBS -o pbs_output.log
lammps_input_script="{names['input']}"
required_files="{required_str}"
LAMMPS_VARS="{lammps_vars}"
CurrDir="${{PBS_O_WORKDIR:-$(pwd)}}"
JOBID="${{PBS_JOBID:-local_$$}}"
RUNLOG="$CurrDir/run.log"
RUNLOG_NOTE=""
if [ -L "$RUNLOG" ] || {{ [ -e "$RUNLOG" ] && [ ! -f "$RUNLOG" ]; }}; then
    RUNLOG_NOTE="Warning: $RUNLOG is a symlink or not a regular file; logging to run_${{JOBID}}.log instead"
    echo "$RUNLOG_NOTE"
    RUNLOG="$CurrDir/run_${{JOBID}}.log"
    if [ -L "$RUNLOG" ] || [ -e "$RUNLOG" ]; then
        echo "Error: $RUNLOG already exists; not appending to it"
        exit 1
    fi
fi
exec > >(trap '' TERM; exec tee -i -a "$RUNLOG") 2>&1
if [ -n "$RUNLOG_NOTE" ]; then echo "$RUNLOG_NOTE"; fi
echo "=== 1. Environment ==="
echo "Start: $(date)"
echo "Host: $(hostname)"
echo "Dir: $CurrDir"
echo "Job ID: $JOBID"
source /etc/profile.d/modules.sh 2>/dev/null || true
module purge 2>/dev/null
module load {modules_str} 2>/dev/null || echo "Warning: module load failed"
export OMPI_CC=/app1/centos7/gnu/gcc-9.2.0/bin/gcc
export OMPI_CXX=/app1/centos7/gnu/gcc-9.2.0/bin/g++
export OMPI_FC=/app1/centos7/gnu/gcc-9.2.0/bin/gfortran
export PATH="${{HOME}}/local/lammps/bin:${{HOME}}/local/bin:$PATH"
export OMP_NUM_THREADS=1
export LD_LIBRARY_PATH="/app1/centos7/gnu/gcc-9.2.0/lib64:/usr/lib64:${{LD_LIBRARY_PATH}}"
LAMMPS_EXECUTABLE="{s.lammps_bin}"
if [ ! -x "$LAMMPS_EXECUTABLE" ]; then
    LAMMPS_EXECUTABLE=$(which lmp 2>/dev/null || which lmp_mpi 2>/dev/null)
    if [ -z "$LAMMPS_EXECUTABLE" ]; then echo "Error: LAMMPS not found"; exit 1; fi
fi
echo "LAMMPS: $LAMMPS_EXECUTABLE"
echo "=== File Check ==="
MISSING=0
for file in $lammps_input_script $required_files; do
    if [ -f "$CurrDir/$file" ]; then echo "  OK: $file"; else echo "  MISSING: $file"; MISSING=1; fi
done
if [ $MISSING -eq 1 ]; then echo "Error: required files missing"; exit 1; fi
if [ -f "$PBS_NODEFILE" ]; then NPROCS=$(wc -l < "$PBS_NODEFILE"); else NPROCS=${{NCPUS:-{ncpus}}}; fi
echo "Input: $lammps_input_script | Cores: $NPROCS"
echo "=== 2. Scratch ==="
tdir="${{LKPR_SCRATCH:-/hpctmp/$USER/$JOBID}}"
scratch_error() {{
    echo "Error: $1"
    echo "Scratch kept for manual recovery (if created): $tdir"
    exit 1
}}
claim_directory() {{
    [ -d "$1" ] && [ ! -L "$1" ] && ( set -C; echo "$JOBID" > "$1/.lkpr-claim" ) 2>/dev/null
}}
case "$tdir" in
    /*) ;;
    *) scratch_error "scratch path must be absolute" ;;
esac
mkdir -p "$(dirname -- "$tdir")" || scratch_error "cannot create scratch parent: $tdir"
# Never mix this run with stale results or follow an existing scratch symlink.
mkdir -- "$tdir" || scratch_error "cannot create fresh scratch directory: $tdir"
claim_directory "$tdir" || scratch_error "scratch directory is already claimed by another job: $tdir"
cp "$CurrDir/$lammps_input_script" "$tdir/" || scratch_error "cannot stage input"
for file in $required_files; do
    cp "$CurrDir/$file" "$tdir/" || scratch_error "cannot stage required file: $file"
done
cd "$tdir" || scratch_error "cannot enter scratch directory"
echo "=== 3. LAMMPS Run: $(date) ==="
SIGNAL_NAME=""
SOLVER_PID=""
forward_signal() {{
    SIGNAL_NAME="$1"
    echo "Signal $1 received at $(date): stopping LAMMPS, then copying results back"
    if [ -n "$SOLVER_PID" ]; then kill -s TERM "$SOLVER_PID" 2>/dev/null; fi
}}
trap 'forward_signal TERM' TERM
trap 'forward_signal INT' INT
mpirun -np "$NPROCS" "$LAMMPS_EXECUTABLE" $LAMMPS_VARS -in "$lammps_input_script" &
SOLVER_PID=$!
while :; do
    wait "$SOLVER_PID"
    EXIT_CODE=$?
    if [ -z "$SIGNAL_NAME" ] || ! kill -0 "$SOLVER_PID" 2>/dev/null; then break; fi
done
if [ -n "$SIGNAL_NAME" ]; then
    wait "$SOLVER_PID" 2>/dev/null
    LAST_STATUS=$?
    if [ $LAST_STATUS -ne 127 ]; then EXIT_CODE=$LAST_STATUS; fi
    echo "Interrupted by SIG$SIGNAL_NAME; restart_*.a/.b hold the latest periodic restart"
fi
echo "=== LAMMPS Done: $(date) | exit=$EXIT_CODE ==="
echo "=== 4. Copy Results ==="
if [ $EXIT_CODE -eq 0 ]; then
    DEST="$CurrDir"
    DEST_READY=1
else
    DEST="$CurrDir/failed_${{JOBID}}"
    DEST_READY=0
    # Exclusive creation rejects existing directories and even dangling symlinks.
    if mkdir -- "$DEST" && claim_directory "$DEST"; then DEST_READY=1; fi
fi
# Preflight protects copyback on a stable, trusted filesystem, not against
# concurrent mutation, hardlinks or mount aliases. Never remove user symlinks.
copyback_path_safe() {{
    local source_path="$1" destination_path="$2" child
    local children=()
    # Check links before -d/-e: both directory links and dangling links reject.
    if [ -L "$destination_path" ]; then
        echo "Error: unsafe copyback destination symlink: $destination_path"
        return 1
    fi
    # cp -a preserves source links as artifacts; do not traverse their targets.
    # Only existing real directory merges can contain deeper destination links.
    if [ -d "$source_path" ] && [ ! -L "$source_path" ] && [ -d "$destination_path" ]; then
        children=("$source_path"/*)
        for child in "${{children[@]}}"; do
            copyback_path_safe "$child" "$destination_path/${{child##*/}}" || return 1
        done
    fi
    return 0
}}
staged_input_unchanged() {{
    local name="$1" file
    for file in $lammps_input_script $required_files; do
        if [ "${{file##*/}}" = "$name" ]; then
            [ -f "$tdir/$name" ] && [ ! -L "$tdir/$name" ] && cmp -s -- "$tdir/$name" "$CurrDir/$file"
            return
        fi
    done
    return 1
}}
COPY_OK=0
if [ $DEST_READY -eq 1 ]; then
    # Trailing slashes and '/.' must not hide the named destination root link.
    # Earlier path components remain trusted; this is not pathname isolation.
    while [[ "$DEST" != / ]]; do
        case "$DEST" in
            */) DEST="${{DEST%/}}" ;;
            */.) DEST="${{DEST%/.}}"; [ -n "$DEST" ] || DEST=/ ;;
            *) break ;;
        esac
    done
    # Copy children, including hidden outputs, NOT the scratch root's attributes:
    # cp -a scratch/. DEST/ changes DEST's mode and may relax access permissions.
    shopt -s dotglob nullglob
    outputs=()
    for output in "$tdir"/*; do
        if [ "${{output##*/}}" = .lkpr-claim ]; then continue; fi
        if [ $EXIT_CODE -eq 0 ] && staged_input_unchanged "${{output##*/}}"; then
            echo "  Unchanged staged input, not copied back: ${{output##*/}}"
            continue
        fi
        outputs+=("$output")
    done
    PREFLIGHT_OK=1
    if [ -L "$DEST" ] || [ ! -d "$DEST" ]; then
        echo "Error: unsafe copyback destination root (symlink or non-directory): $DEST"
        PREFLIGHT_OK=0
    else
        # Finish the entire walk before the single result-copy command. A late
        # collision must not allow earlier outputs to overwrite ordinary files.
        for output in "${{outputs[@]}}"; do
            if ! copyback_path_safe "$output" "$DEST/${{output##*/}}"; then
                PREFLIGHT_OK=0
                break
            fi
        done
    fi
    if [ $PREFLIGHT_OK -eq 1 ]; then
        if [ ${{#outputs[@]}} -eq 0 ] || cp -a -- "${{outputs[@]}}" "$DEST"/; then COPY_OK=1; fi
    fi
    shopt -u dotglob nullglob
fi
if [ $COPY_OK -ne 1 ]; then
    echo "Error: failed to copy results to $DEST"
    echo "Scratch kept for manual recovery: $tdir"
    if [ $EXIT_CODE -eq 0 ]; then exit 1; else exit $EXIT_CODE; fi
fi
cd "$CurrDir" || scratch_error "cannot leave scratch directory after copying results"
if ! rm -rf -- "$tdir"; then
    echo "Error: scratch cleanup incomplete; inspect retained path: $tdir"
    exit 1
fi
if [ $EXIT_CODE -eq 0 ]; then
    echo "Success: results copied to $DEST"
else
    echo "Failed: results copied to $DEST"
fi
echo "=== Complete: $(date) ==="
exit $EXIT_CODE
"""
