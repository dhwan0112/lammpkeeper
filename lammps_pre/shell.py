"""
Interactive cmd.Cmd shell for lammps-pre.

Provides set/build/preview/write/show commands with tab completion,
persistent command history, and colored terminal output.
"""

import cmd
import math
import os
import shlex

from lammps_pre import VERSION
from lammps_pre.display import C, progress_msg, print_table, print_kv
from lammpkeeper.common.display import banner
from lammpkeeper.common.hosted import HostedShellMixin
from lammps_pre.state import PreState
from lammpkeeper.forcefields import build_registry
from lammpkeeper.prep.config import load_config
from lammpkeeper.prep.manifest import MANIFEST_NAME, write_manifest
from lammpkeeper.prep.recipe import get_recipe, recipe_names
from lammps_pre.builders import build_all
from lammps_pre.writers import (
    write_all,
    write_data_file,
    write_regions_inc,
    write_input_script,
    write_run_script,
    write_xyz,
    get_filenames,
)

MASS_TOLERANCE_AMU = 0.05
STATELESS_SET_KEYS = ('ff', 'forcefield', 'recipe', 'output', 'manifest')
WRITE_TARGETS_STATELESS = ('all', 'data', 'input', 'runscript', 'xyz')

BANNER = (
    '\n'
    + banner(
        [
            f"{C.BOLD}LAMMPS-PRE:{C.RESET} Pre-Processing Interactive CLI  v{VERSION}",
            "Type 'help' for commands, 'quit' to exit",
        ]
    )
    + '\n'
)


class LammpsPreShell(HostedShellMixin, cmd.Cmd):
    """Command dispatcher shared by standalone, hosted, and batch prep clients.

    A truthy command result means leave the shell; last_command_failed carries
    validation/I/O failure separately so batch callers can stop with an error
    while an interactive session remains usable.
    """

    prompt = f"\x01{C.BLUE}\x02lammps-pre>\x01{C.RESET}\x02 "
    intro = BANNER
    shell_name = 'prep'

    def __init__(self):
        """Start with default state and shared history, without building structures."""
        super().__init__()
        self.state = PreState()
        self.last_command_failed = False
        self.noninteractive = False
        self.recipe_name = 'fe_oxidation'
        self.ff_files = []
        self.manifest = False
        self.recipe_params = None
        self.recipe_build = None
        self.ff_chosen = False
        self._setup_history('~/.lammps-pre_history')

    def _registry(self):
        return build_registry(self.ff_files)

    def _recipe(self):
        return get_recipe(self.recipe_name)

    def _stateful(self):
        return getattr(self._recipe(), 'uses_state', True)

    def _require_stateful(self, feature):
        if not self._stateful():
            raise ValueError(
                f'{feature} applies to the fe_oxidation recipe only '
                f'(current recipe: {self.recipe_name}); the recipe takes it from '
                f'its config file'
            )

    def _select_ff(self, name):
        registry = self._registry()
        key = name.lower()
        if key not in registry.known_names():
            raise ValueError(
                f"Unknown FF. Available: {', '.join(registry.known_names())}"
            )
        entry = registry.get(key)
        self._recipe().check_forcefield(entry)
        self.state.set_ff_entry(entry)
        self.ff_chosen = True
        self.recipe_build = None
        return entry

    def _require_matrix_recipe(self, feature):
        recipe = self._recipe()
        if not recipe.supports_matrix:
            raise ValueError(
                f'{feature} applies to the fe_oxidation recipe only '
                f'(current recipe: {recipe.name})'
            )

    def _fail(self, message):
        """Record a command failure and show its diagnostic without quitting."""
        self.last_command_failed = True
        print(C.err(f'  Error: {message}'))

    def onecmd(self, line):
        """Keep expected errors interactive, but observable by batch callers.

        Reset the flag for each command and translate common validation/I/O
        exceptions to diagnostics. Do not turn the command's quit signal into
        an error or swallow unrelated exception types.
        """
        self.last_command_failed = False
        try:
            return super().onecmd(line)
        except (ValueError, IndexError, OSError, RuntimeError) as exc:
            self._fail(str(exc))
            return False

    # ── Helper: interactive prompt ──

    def _ask(self, prompt, default=None):
        """Prompt interactively, using a blank answer's default or None on cancel.

        EOF/interrupt cancels this prompt rather than terminating the dispatcher.
        Noninteractive command paths must avoid requesting user input.
        """
        suffix = f" [{default}]" if default else ""
        try:
            ans = input(
                f"  \x01{C.YELLOW}\x02?\x01{C.RESET}\x02 {prompt}{suffix}: "
            ).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        return ans if ans else default

    # ── Path completion helper ──

    def _complete_path(self, text):
        """Suggest literal filesystem prefixes, marking directories with a slash.

        An unreadable directory gives no suggestions, not a failed command.
        Results are not shell-quoted, so completion is not a replacement for
        quoting paths with spaces when submitting a command.
        """
        if not text:
            text = './'
        dirname = os.path.dirname(text) or '.'
        basename = os.path.basename(text)
        try:
            entries = os.listdir(dirname)
        except OSError:
            return []
        matches = []
        for e in entries:
            if e.startswith(basename):
                full = os.path.join(dirname, e)
                if os.path.isdir(full):
                    matches.append(full + '/')
                else:
                    matches.append(full)
        return matches

    # ═══════════════════════════════════════════════════════════
    # set
    # ═══════════════════════════════════════════════════════════

    def do_set(self, arg):
        """Set a parameter: set <key> <value>

        Structure:  ff, temperature, slab, surface, o2, vacuum, lattice, seed
        Simulation: boundary, dt, eq_time, ox_time, spin_time
        Regions:    fixed_layers, nvt_layers, wall
        Output:     thermo, dump, output
        HPC:        job_name, queue, ncpus, walltime, memory

        shlex preserves quoted paths/compound values. Validate recognized numeric
        ranges before assignment; geometry edits invalidate the current build
        through PreState. Durations are ps, lengths Angstrom, temperature K, and
        output intervals steps. dt and wall are informational branches rather
        than writable parameters. The boundary text is stored as supplied; it
        does not change the slab builder's lateral-periodic placement algorithm.
        """
        try:
            parts = shlex.split(arg) if arg.strip() else []
        except ValueError as exc:
            self._fail(str(exc))
            return
        if len(parts) < 2 and parts:
            # special case: 'set ff' with no value
            if parts[0] == 'ff':
                print(f"  Available: {', '.join(self._registry().known_names())}")
                return
        if len(parts) < 2:
            self.last_command_failed = True
            print("  Usage: set <key> <value>")
            print("  Keys: ff, temperature, slab, surface, o2, vacuum, lattice,")
            print("        boundary, dt, eq_time, ox_time, seed, velocity_seed,")
            print(
                "        fixed_layers, nvt_layers, wall, thermo, dump, output, job_name,"
            )
            print("        queue, ncpus, walltime, memory")
            return

        key = parts[0].lower()
        s = self.state

        try:
            if key not in STATELESS_SET_KEYS:
                self._require_stateful(f'set {key}')
            # Zero thermostat/fixed layers are unsupported by region indexing;
            # zero gas molecules and zero-duration stages are supported cases.
            positive_ints = {
                'temperature',
                'temp',
                'fixed_layers',
                'nvt_layers',
                'thermo',
                'dump',
                'ncpus',
                'walltime',
                'memory',
                'mem',
            }
            if key in positive_ints and int(parts[1]) < 1:
                raise ValueError(f'{key} must be a positive integer')
            if key == 'o2':
                self._require_matrix_recipe('set o2')
            if key == 'o2' and int(parts[1]) < 0:
                raise ValueError('o2 must be a nonnegative integer')
            if (
                key in ('velocity_seed', 'vseed')
                and not 1 <= int(parts[1]) <= 2147483647
            ):
                raise ValueError(
                    'velocity_seed must be an integer from 1 to 2147483647 '
                    '(LAMMPS velocity create)'
                )
            if key in ('vacuum', 'lattice', 'a_fe', 'eq_time', 'ox_time', 'spin_time'):
                value = float(parts[1])
                if not math.isfinite(value) or value < 0:
                    raise ValueError(f'{key} must be finite and nonnegative')
                if key in ('vacuum', 'lattice', 'a_fe') and value == 0:
                    raise ValueError(f'{key} must be positive')
            if key == 'ff' or key == 'forcefield':
                self._select_ff(parts[1])
                ff = s.ff
                progress_msg(
                    f"Force field: {C.bold(ff['label'])} "
                    f"({ff['unit_system']} units, "
                    f"dt={ff['dt_display_fs']} fs, "
                    f"atom_style={ff['atom_style']})"
                )

            elif key == 'recipe':
                recipe = get_recipe(parts[1])
                if s.ff_entry is not None:
                    recipe.check_forcefield(s.ff_entry)
                if recipe.name != self.recipe_name:
                    self.recipe_params = None
                    self.recipe_build = None
                self.recipe_name = recipe.name
                progress_msg(f"Recipe: {recipe.name}")

            elif key == 'temperature' or key == 'temp':
                s.temperature = int(parts[1])
                progress_msg(f"Temperature: {s.temperature} K")

            elif key == 'slab':
                # nx/ny are in-plane repeats; nz is atomic layers. The builder
                # subsequently checks orientation-dependent even-ny constraints.
                if len(parts) == 4:
                    dims = [int(p) for p in parts[1:]]
                elif len(parts) == 2 and 'x' in parts[1]:
                    dims = [int(p) for p in parts[1].split('x')]
                else:
                    raise ValueError('Usage: set slab <nx> <ny> <nz> or set slab NxNxN')
                if len(dims) != 3 or any(n < 1 for n in dims):
                    raise ValueError('slab requires three positive integer dimensions')
                s.nx, s.ny, s.nz = dims
                n_fe = s.nx * s.ny * s.nz
                progress_msg(
                    f"Supercell: {s.nx} x {s.ny} x {s.nz} layers ({n_fe} Fe atoms)"
                )

            elif key == 'surface':
                val = parts[1]
                if val in ('100', '110', '111'):
                    s.surface = val
                    progress_msg(f"Surface: Fe({s.surface})")
                else:
                    raise ValueError('Valid surfaces: 100, 110, 111')

            elif key == 'o2':
                s.n_o2 = int(parts[1])
                progress_msg(f"O2 molecules: {s.n_o2} ({s.n_o2 * 2} O atoms)")

            elif key == 'vacuum':
                s.vacuum = float(parts[1])
                progress_msg(f"Vacuum: {s.vacuum} A")

            elif key == 'lattice' or key == 'a_fe':
                s.a_fe = float(parts[1])
                progress_msg(f"Lattice constant: {s.a_fe} A")

            elif key == 'boundary':
                from lammps_pre.templates import check_boundary

                s.boundary = check_boundary(' '.join(parts[1:]))
                progress_msg(f"Boundary: {s.boundary}")

            elif key == 'dt':
                # Deliberately informational: preset dt stays in native units;
                # there is no assignment or implicit conversion from this value.
                progress_msg(
                    f"Note: dt is set per force field preset. "
                    f"Current: {s.dt_display_fs} fs"
                )

            elif key == 'eq_time':
                s.eq_ps = float(parts[1])
                progress_msg(
                    f"Equilibration: {s.eq_ps} ps ({s.ps_to_steps(s.eq_ps)} steps)"
                )

            elif key == 'ox_time':
                s.ox_ps = float(parts[1])
                progress_msg(
                    f"Oxidation: {s.ox_ps} ps ({s.ps_to_steps(s.ox_ps)} steps)"
                )

            elif key == 'spin_time':
                s.spin_ps = float(parts[1])
                progress_msg(f"Spin equilibration: {s.spin_ps} ps")

            elif key == 'seed':
                s.seed = int(parts[1])
                progress_msg(f"Structure seed: {s.seed}")

            elif key == 'velocity_seed' or key == 'vseed':
                s.velocity_seed = int(parts[1])
                progress_msg(f"Velocity seed: {s.velocity_seed}")

            elif key == 'fixed_layers':
                s.n_fixed_layers = int(parts[1])
                progress_msg(f"Fixed layers: {s.n_fixed_layers}")

            elif key == 'nvt_layers':
                s.n_thermostat_layers = int(parts[1])
                progress_msg(f"NVT thermostat layers: {s.n_thermostat_layers}")

            elif key == 'wall':
                from lammps_pre.state import WALL_CUTOFF

                progress_msg(
                    f"Wall position is auto-computed: slab top + "
                    f"{WALL_CUTOFF} A + 0.9. That cutoff is shared by every "
                    f"force field on purpose, so all of them start from "
                    f"identical coordinates. "
                    f"Use 'set fixed_layers' or 'set nvt_layers' to adjust."
                )

            elif key == 'thermo':
                s.thermo_interval = int(parts[1])
                progress_msg(f"Thermo interval: {s.thermo_interval} steps")

            elif key == 'dump':
                s.dump_interval = int(parts[1])
                progress_msg(f"Dump interval: {s.dump_interval} steps")

            elif key == 'output':
                s.output_dir = parts[1]
                progress_msg(f"Output directory: {s.output_dir}")

            elif key == 'manifest':
                flag = parts[1].lower()
                if flag not in ('on', 'off'):
                    raise ValueError('manifest must be on or off')
                self.manifest = flag == 'on'
                progress_msg(
                    f"Manifest: {flag} ({MANIFEST_NAME} is written by 'write all')"
                )

            elif key == 'job_name':
                s.job_name = parts[1]
                progress_msg(f"Job name: {s.job_name}")

            elif key == 'queue':
                s.queue = parts[1]
                progress_msg(f"Queue: {s.queue}")

            elif key == 'ncpus':
                s.ncpus = int(parts[1])
                progress_msg(f"CPUs: {s.ncpus}")

            elif key == 'walltime':
                s.walltime_hr = int(parts[1])
                progress_msg(f"Walltime: {s.walltime_hr} hr")

            elif key == 'memory' or key == 'mem':
                s.memory_gb = int(parts[1])
                progress_msg(f"Memory: {s.memory_gb} GB")

            else:
                raise ValueError(f'Unknown setting: {key}')

        except (ValueError, IndexError) as e:
            self._fail(str(e))

    def complete_set(self, text, line, begidx, endidx):
        """Complete setting names and selected preset/surface/path values.

        This lightweight token split is for suggestions only; do_set owns the
        quote-aware parsing and actual validation.
        """
        keys = [
            'ff',
            'recipe',
            'temperature',
            'slab',
            'surface',
            'o2',
            'vacuum',
            'lattice',
            'boundary',
            'dt',
            'eq_time',
            'ox_time',
            'seed',
            'velocity_seed',
            'fixed_layers',
            'nvt_layers',
            'wall',
            'thermo',
            'dump',
            'output',
            'manifest',
            'job_name',
            'queue',
            'ncpus',
            'walltime',
            'memory',
        ]
        tokens = line.split()
        if len(tokens) == 2 and text:
            return [k + ' ' for k in keys if k.startswith(text)]
        if len(tokens) == 2 and not text:
            return [k + ' ' for k in keys]
        # Value completion for specific keys
        if len(tokens) >= 3:
            key = tokens[1].lower()
            if key == 'ff':
                names = self._registry().known_names()
                return [f + ' ' for f in names if f.startswith(text)]
            elif key == 'recipe':
                return [r + ' ' for r in recipe_names() if r.startswith(text)]
            elif key == 'surface':
                return [s + ' ' for s in ('100', '110', '111') if s.startswith(text)]
            elif key == 'output':
                return self._complete_path(text)
            elif key == 'manifest':
                return [v + ' ' for v in ('on', 'off') if v.startswith(text)]
        return []

    # ═══════════════════════════════════════════════════════════
    # load
    # ═══════════════════════════════════════════════════════════

    def do_load(self, arg):
        """Load an existing LAMMPS data file: load <filepath>

        Inspect header atom/type counts, box bounds, available masses, and the
        Atoms style comment. Quoted paths are supported. This is not a structure
        import: coordinates, selected preset, and build_result are unchanged.
        Reported style-based force-field detection is informational, not proof
        that the file contains the Fe/O species or a compatible potential.
        """
        parts = shlex.split(arg) if arg.strip() else []
        if len(parts) == 2 and parts[0] == 'ff':
            self._load_ff_file(parts[1])
            return
        if not parts:
            fpath = self._ask("Data file path")
            if not fpath:
                return
        else:
            fpath = parts[0]

        if not os.path.exists(fpath):
            self._fail(f'File not found: {fpath}')
            return

        progress_msg(f"Loading: {fpath} ...")

        try:
            info = self._parse_data_file(fpath)
        except Exception as e:
            self._fail(f'Parse error: {e}')
            return

        progress_msg(f"Atoms: {info['n_atoms']}, Types: {info['n_types']}")
        progress_msg(
            f"Box: {info['xhi'] - info['xlo']:.1f} x "
            f"{info['yhi'] - info['ylo']:.1f} x "
            f"{info['zhi'] - info['zlo']:.1f} A"
        )
        if info['masses']:
            for tid, mass in sorted(info['masses'].items()):
                progress_msg(f"  Type {tid}: {mass} amu")
            preset = self.state.ff
            for tid, mass in sorted(info['masses'].items()):
                expected = preset['masses'].get(tid)
                if expected is not None and abs(mass - expected) > MASS_TOLERANCE_AMU:
                    print(
                        C.warn(
                            f"  Warning: type {tid} mass {mass} amu in the file "
                            f"differs from {expected} amu of the {preset['label']} "
                            f"preset ({preset['atom_types'].get(tid, '')})"
                        )
                    )

        # Report a workflow-specific hint, not a species mapping or state change.
        if info.get('atom_style') == 'charge':
            progress_msg("Detected: atom_style charge (ReaxFF)")
        elif info.get('atom_style') == 'atomic':
            if info['n_types'] == 3:
                progress_msg("Detected: atom_style atomic, 3 types (ACE)")
            else:
                progress_msg("Detected: atom_style atomic")

    def _load_ff_file(self, path):
        if not os.path.isfile(path):
            raise ValueError(f'File not found: {path}')
        candidate = self.ff_files + [path]
        registry = build_registry(candidate)
        self.ff_files = candidate
        entry = registry.entries()[-1]
        progress_msg(f"Force field file: {path} -> {entry.name} ({entry.family})")

    def do_config(self, arg):
        parts = shlex.split(arg) if arg.strip() else []
        if len(parts) != 1:
            self._fail('Usage: config <path>')
            return
        config = load_config(parts[0])
        recipe = get_recipe(config['recipe'])
        parameters = recipe.config_parameters(config['recipe_config'])
        candidate = self.ff_files + [
            p for p in config['ff_files'] if p not in self.ff_files
        ]
        registry = build_registry(candidate)
        entry = None
        if config['forcefield'] is not None:
            key = config['forcefield'].lower()
            if key not in registry.known_names():
                raise ValueError(
                    f"Unknown FF. Available: {', '.join(registry.known_names())}"
                )
            entry = registry.get(key)
            recipe.check_forcefield(entry)
        elif self.state.ff_entry is not None:
            recipe.check_forcefield(self.state.ff_entry)
        if getattr(recipe, 'uses_state', True):
            recipe.apply(self.state, parameters)
            params = None
        else:
            params = recipe.parameters(parameters)
        self.ff_files = candidate
        self.recipe_name = recipe.name
        self.recipe_params = params
        self.recipe_build = None
        if entry is not None:
            self.state.set_ff_entry(entry)
            self.ff_chosen = True
        progress_msg(f"Config: {config['path']} (recipe {recipe.name})")

    def complete_config(self, text, line, begidx, endidx):
        return self._complete_path(text)

    @staticmethod
    def _parse_data_file(filepath):
        """Scan header metadata only, stopping at Atoms rather than reading atoms.

        This lightweight inspector is not a validating data reader: missing or
        malformed count fields can retain zero defaults, and tilt/PBC is not
        interpreted. The Masses section may have blank lines before its entries
        (the LAMMPS convention, and prep's own writer). A blank line after at
        least one entry, a comment line or the next section keyword ends it.
        Inline `# label` text is ignored. Never use this result to reconstruct
        coordinates or prove box support.
        """
        info = {
            'n_atoms': 0,
            'n_types': 0,
            'masses': {},
            'xlo': 0,
            'xhi': 0,
            'ylo': 0,
            'yhi': 0,
            'zlo': 0,
            'zhi': 0,
            'atom_style': None,
        }
        in_masses = False
        masses_started = False
        with open(filepath) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    if in_masses and (line.startswith('#') or masses_started):
                        in_masses = False
                    continue
                if in_masses:
                    parts = line.split()
                    try:
                        info['masses'][int(parts[0])] = float(parts[1])
                    except (ValueError, IndexError):
                        # A keyword or malformed line ends the section; fall through.
                        in_masses = False
                    else:
                        masses_started = True
                        continue
                if 'atoms' in line and 'atom' not in line.split()[0]:
                    try:
                        info['n_atoms'] = int(line.split()[0])
                    except ValueError:
                        pass
                elif 'atom types' in line:
                    try:
                        info['n_types'] = int(line.split()[0])
                    except ValueError:
                        pass
                elif 'xlo' in line and 'xhi' in line:
                    parts = line.split()
                    info['xlo'], info['xhi'] = float(parts[0]), float(parts[1])
                elif 'ylo' in line and 'yhi' in line:
                    parts = line.split()
                    info['ylo'], info['yhi'] = float(parts[0]), float(parts[1])
                elif 'zlo' in line and 'zhi' in line:
                    parts = line.split()
                    info['zlo'], info['zhi'] = float(parts[0]), float(parts[1])
                elif line == 'Masses':
                    in_masses = True
                    masses_started = False
                    continue
                elif line.startswith('Atoms'):
                    # Detect atom_style from comment
                    if '# charge' in line:
                        info['atom_style'] = 'charge'
                    elif '# atomic' in line:
                        info['atom_style'] = 'atomic'
                    break  # Stop reading after Atoms header
        return info

    def complete_load(self, text, line, begidx, endidx):
        """Suggest data-file paths without opening or interpreting the files."""
        return self._complete_path(text)

    # ═══════════════════════════════════════════════════════════
    # build
    # ═══════════════════════════════════════════════════════════

    def do_build(self, arg):
        """Build the complete slab/regions/gas pipeline from current settings.

        ``arg`` is presently ignored; this does not perform partial rebuilds.
        Invalidate any prior result before checking that a reaction layer and
        preset exist, then expose builder failure through the command flag.
        """
        if not self._stateful():
            self._build_recipe()
            return
        s = self.state
        s.build_result = None

        # Validate before building
        n_nve = s.nz - s.n_fixed_layers - s.n_thermostat_layers
        if n_nve < 1:
            self._fail(
                f'fixed({s.n_fixed_layers}) + NVT({s.n_thermostat_layers}) '
                f'>= slab layers({s.nz}). Increase nz or reduce layer counts.'
            )
            return
        if s.forcefield is None:
            self._fail("no force field set. Use 'set ff <name>' first.")
            return

        result = build_all(s)
        if result:
            print(f"  {C.ok('Build complete.')}")
        else:
            self._fail('Build failed.')

    def _recipe_inputs(self):
        recipe = self._recipe()
        if self.recipe_params is None:
            raise ValueError(
                f'recipe {recipe.name} needs a config file: use --config FILE or '
                f"'config <path>'"
            )
        if not self.ff_chosen:
            raise ValueError(
                "no force field selected: use 'set ff <name>' or give forcefield "
                'in the config'
            )
        return recipe, self.recipe_params, self.state.ff_entry

    def _build_recipe(self):
        self.recipe_build = None
        recipe, params, ff = self._recipe_inputs()
        build = recipe.build(params, ff)
        self.recipe_build = build
        progress_msg(f"Built {build.n_atoms} atoms ({build.builder})")
        print(f"  {C.ok('Build complete.')}")

    def _write_recipe(self, what, directory):
        recipe, params, ff = self._recipe_inputs()
        build = self.recipe_build
        if build is None:
            if self.noninteractive:
                raise ValueError("No current structure built. Run 'build' first.")
            print(C.warn("  No structure built. Run 'build' first."))
            ans = self._ask("Build now? (y/n)", 'y')
            if not (ans and ans.lower() in ('y', 'yes')):
                self.last_command_failed = True
                return
            self._build_recipe()
            build = self.recipe_build
        written = recipe.write(build, params, ff, directory, what)
        for role, name in written.items():
            progress_msg(f"Saved: {C.ok(os.path.join(directory, name))} ({role})")
        if 'runscript' in written:
            print(
                C.warn(
                    '  run.sh targets the NUS PBS site (modules, /hpctmp scratch, '
                    'queue) until site profiles exist (GEN-6)'
                )
            )
        if what == 'all':
            self._write_manifest(build, params, directory, written, ff)
        elif self.manifest:
            print(
                C.warn(
                    f"  {MANIFEST_NAME} is written by 'write all' only; "
                    f"not written for target {what}"
                )
            )

    # ═══════════════════════════════════════════════════════════
    # preview / show
    # ═══════════════════════════════════════════════════════════

    def do_preview(self, arg):
        """Alias show without building or writing: preview [ff|regions|hpc|output|files]."""
        self.do_show(arg)

    def do_show(self, arg):
        """Display a settings category; empty or unrecognized selectors show all.

        Views resolve preset defaults but do not validate a runnable simulation
        or regenerate coordinates. Built region values are shown when available.
        """
        sub = arg.strip().lower() if arg else ''

        if not self._stateful():
            if sub not in ('', 'all', 'recipe', 'ff'):
                self._fail(
                    f'show {sub} applies to the fe_oxidation recipe only '
                    f'(current recipe: {self.recipe_name})'
                )
                return
            self._show_recipe()
            return
        if sub == 'ff':
            self._show_ff()
        elif sub == 'recipe':
            self._show_recipe()
        elif sub == 'hpc':
            self._show_hpc()
        elif sub == 'regions':
            self._show_regions()
        elif sub == 'output':
            self._show_output()
        elif sub == 'files':
            self._show_files()
        else:
            self._show_all()

    def _show_recipe(self):
        recipe = self._recipe()
        entry = self.state.ff_entry
        pairs = [
            ('Recipe', recipe.name),
            ('Force-field families', ', '.join(recipe.families)),
            ('Force field', entry.name if entry is not None else 'none'),
            ('Family', entry.family if entry is not None else 'none'),
            ('Entry source', entry.source if entry is not None else 'none'),
            ('Entry SHA-256', entry.sha256()[:16] if entry is not None else 'none'),
            ('Extra force-field files', ', '.join(self.ff_files) or 'none'),
            ('Manifest', f'on ({MANIFEST_NAME})' if self.manifest else 'off'),
        ]
        if not self._stateful() and self.recipe_params is not None:
            pairs += recipe.summary(self.recipe_params, self.recipe_build, entry)
        print_kv(pairs, title=f'Recipe: {recipe.name}')

    def _show_all(self):
        """Summarize configured counts and ps/step timing, plus any built regions.

        Pre-build atom totals are estimates from layer repeats, not measurements
        from a generated data file.
        """
        s = self.state
        ff = s.ff
        n_fe = s.nx * s.ny * s.nz
        n_o = s.n_o2 * 2
        n_nve = s.nz - s.n_fixed_layers - s.n_thermostat_layers

        pairs = [
            ('Force field', f"{ff['label']} ({ff['unit_system']} units)"),
            ('Temperature', f"{s.temperature} K"),
            ('Surface', f"Fe({s.surface}), a={s.a_fe} A"),
            ('Slab', f"{s.nx}x{s.ny}x{s.nz} ({n_fe} Fe atoms)"),
            (
                'Layers',
                f"fixed {s.n_fixed_layers} / NVT {s.n_thermostat_layers} / NVE {n_nve}",
            ),
            ('O2 molecules', f"{s.n_o2} ({n_o} O atoms)"),
            ('Total atoms', f"{n_fe + n_o}"),
            ('Boundary', s.boundary),
            ('Timestep', f"{ff['dt_display_fs']} fs"),
            ('Eq. time', f"{s.get_eq_ps()} ps ({s.ps_to_steps(s.get_eq_ps())} steps)"),
            ('Ox. time', f"{s.get_ox_ps()} ps ({s.ps_to_steps(s.get_ox_ps())} steps)"),
        ]
        if s.has_spin:
            pairs.append(('Spin EQ', f"{s.get_spin_ps()} ps"))
        pairs.append(('Output dir', s.output_dir))

        print_kv(pairs, title='Configuration Summary')

        if s.build_result:
            self._show_regions()

    def _show_ff(self):
        """Expose preset provenance, native units, species/spin labels, and outputs."""
        ff = self.state.ff
        pairs = [
            ('Name', ff['label']),
            ('Reference', ff.get('reference', '')),
            ('Unit system', ff['unit_system']),
            ('atom_style', ff['atom_style']),
            ('pair_style', ff['pair_style']),
            ('Potential', ff['potential_file']),
            ('Timestep', f"{ff['dt_display_fs']} fs"),
            ('T damping', f"{ff['T_damp_display_fs']} fs"),
            ('Cutoff (rc)', f"{ff['rc']} A"),
            ('Atom types', str(ff['atom_types'])),
            ('Spin model', 'MC swap (Ising)' if ff['has_spin'] else 'None'),
            ('Charge model', 'QEq (every 10 steps)' if ff['has_qeq'] else 'None'),
            ('Thermo fields', ff['thermo_fields']),
            ('Dump fields', ff['dump_fields']),
        ]
        print_kv(pairs, title=f'Force Field: {ff["label"]}')

    def _show_regions(self):
        """Show planned layer counts or built Angstrom boundaries and atom counts.

        Upper-zone counts refer to gas O atoms, not O2 molecules; displayed walls
        describe the initial protocol before the lower wall is removed.
        """
        s = self.state
        b = s.build_result
        if b is None:
            n_nve = s.nz - s.n_fixed_layers - s.n_thermostat_layers
            print(f"\n  {C.dim('(No build yet — showing layer counts only)')}")
            headers = ['Zone', 'Ensemble', 'Layers']
            rows = [
                ['Fixed', 'frozen (setforce 0)', str(s.n_fixed_layers)],
                ['Lower NVT', 'NVT (Nose-Hoover)', str(s.n_thermostat_layers)],
                ['NVE reaction', 'NVE', str(n_nve)],
                ['Upper NVT', 'NVT (O2 gas)', '—'],
            ]
            print_table(headers, rows, title='Region / Ensemble Layout')
            return

        r = b.regions
        headers = ['Zone', 'Ensemble', 'z range (A)', 'Atoms']
        rows = [
            ['Fixed', 'frozen', f'z < {r["z_fixed_top"]:.2f}', str(r['n_fixed'])],
            [
                'Lower NVT',
                'NVT',
                f'{r["z_fixed_top"]:.2f} – {r["z_lower_nvt_top"]:.2f}',
                str(r['n_lower_nvt']),
            ],
            [
                'NVE reaction',
                'NVE',
                f'{r["z_lower_nvt_top"]:.2f} – {r["z_nve_top"]:.2f}',
                str(r['n_nve']),
            ],
            [
                'Upper NVT',
                'NVT',
                f'{r["z_wall_lower"]:.2f} – {b.box[5]:.1f}',
                str(len(b.o2_positions)),
            ],
        ]
        print_table(headers, rows, title='Region / Ensemble Layout')

        print("  Walls:")
        print("    upper  : wall/reflect zhi EDGE (all atoms)")
        print(
            f"    lower O: wall/reflect z={r['z_wall_lower']:.2f} A "
            f"{C.dim('(removed in Stage 3)')}"
        )
        print()

    def _show_hpc(self):
        """Display configured PBS resources without submitting or probing a cluster.

        The scratch row reflects state only; the current run template always
        stages through scratch regardless of that flag.
        """
        s = self.state
        pairs = [
            ('Job name', s.get_job_name()),
            ('Queue', s.queue),
            ('CPUs', str(s.get_ncpus())),
            ('Memory', f"{s.get_memory_gb()} GB"),
            ('Walltime', f"{s.get_walltime_hr()} hr"),
            ('Modules', ', '.join(s.modules)),
            ('LAMMPS', s.lammps_bin),
            ('Scratch', 'Yes' if s.use_scratch else 'No'),
        ]
        print_kv(pairs, title='HPC Settings')

    def _show_output(self):
        """Show effective step cadences and ACE's requested dense-dump ps window.

        The rendered protocol clamps that window to oxidation duration; this
        configuration view intentionally displays the requested value.
        """
        ff = self.state.ff
        s = self.state
        pairs = [
            ('Thermo interval', f"{s.get_thermo_interval()} steps"),
            ('Thermo fields', ff['thermo_fields']),
            ('Dump interval', f"{s.get_dump_interval()} steps"),
            ('Dump fields', ff['dump_fields']),
        ]
        if s.has_spin:
            pairs.append(
                (
                    'Dense dump',
                    f"first {s.dump_dense_ps} ps, every {s.dump_dense_interval} steps",
                )
            )
        print_kv(pairs, title='Output Settings')

    def _show_files(self):
        """List preset-specific output paths and existence, not content validity."""
        names = get_filenames(self.state)
        d = self.state.output_dir
        print(f"\n  {C.bold('Files to generate:')}")
        for key, fname in names.items():
            status = ''
            fpath = os.path.join(d, fname)
            if os.path.exists(fpath):
                status = f' {C.dim("(exists)")}'
            print(f"    {os.path.join(d, fname)}{status}")
        print()

    def complete_show(self, text, line, begidx, endidx):
        """Offer view selectors shared by show and its preview completion alias."""
        opts = ['ff', 'recipe', 'regions', 'hpc', 'output', 'files', 'all']
        return [o + ' ' for o in opts if o.startswith(text)]

    complete_preview = complete_show

    # ═══════════════════════════════════════════════════════════
    # write
    # ═══════════════════════════════════════════════════════════

    def do_write(self, arg):
        """Write [all|data|regions|input|runscript|xyz] [quoted directory].

        Reject unknown targets before creating directories. Interactive callers
        may approve a missing build; batch callers fail rather than prompt.
        Writers validate signed geometry (except standalone XYZ), and existing
        output files may be overwritten. This command generates but never runs
        LAMMPS inputs or PBS jobs.
        """
        s = self.state
        b = s.build_result

        parts = shlex.split(arg) if arg.strip() else []
        what = parts[0].lower() if parts else 'all'
        directory = parts[1] if len(parts) > 1 else s.output_dir
        if not self._stateful():
            if what not in WRITE_TARGETS_STATELESS:
                self._fail(
                    f'Unknown target: {what}; options: '
                    f'{", ".join(WRITE_TARGETS_STATELESS)}'
                )
                return
            self._write_recipe(what, directory)
            return
        if what not in ('all', 'data', 'regions', 'input', 'runscript', 'xyz'):
            self._fail(
                f'Unknown target: {what}; options: all, data, regions, input, runscript, xyz'
            )
            return

        if b is None:
            if self.noninteractive:
                self._fail("No current structure built. Run 'build' first.")
                return
            print(C.warn("  No structure built. Run 'build' first."))
            ans = self._ask("Build now? (y/n)", 'y')
            if ans and ans.lower() in ('y', 'yes'):
                self.do_build('')
                b = s.build_result
                if b is None:
                    self.last_command_failed = True
                    return
            else:
                self.last_command_failed = True
                return

        os.makedirs(directory, exist_ok=True)
        names = get_filenames(s)

        if what == 'all':
            write_all(b, s, directory)
            self._write_manifest(b, s, directory, names)
        elif what == 'data':
            write_data_file(b, s, os.path.join(directory, names['data']))
        elif what == 'regions':
            write_regions_inc(b, s, os.path.join(directory, names['regions']))
        elif what == 'input':
            write_input_script(b, s, os.path.join(directory, names['input']))
        elif what == 'runscript':
            write_run_script(b, s, os.path.join(directory, names['runscript']))
        elif what == 'xyz':
            write_xyz(b, os.path.join(directory, names['xyz']))
        else:
            print(f"  Unknown target: {what}")
            print("  Options: all, data, regions, input, runscript, xyz")
        if self.manifest and what != 'all':
            print(
                C.warn(
                    f"  {MANIFEST_NAME} is written by 'write all' only; "
                    f"not written for target {what}"
                )
            )

    def _write_manifest(self, build, params, directory, names, ff=None):
        if not self.manifest:
            return
        path = write_manifest(
            self._recipe(),
            build,
            params,
            params.ff_entry if ff is None else ff,
            names,
            directory,
        )
        progress_msg(f"Saved: {C.ok(path)} (run manifest)")

    def complete_write(self, text, line, begidx, endidx):
        """Complete output targets first, then literal destination path prefixes."""
        targets = ['all', 'data', 'regions', 'xyz', 'input', 'runscript']
        tokens = line.split()
        if len(tokens) == 2 and text:
            return [t + ' ' for t in targets if t.startswith(text)]
        if len(tokens) == 2 and not text:
            return [t + ' ' for t in targets]
        if len(tokens) >= 3:
            return self._complete_path(text)
        return []

    # ═══════════════════════════════════════════════════════════
    # matrix
    # ═══════════════════════════════════════════════════════════

    def do_matrix(self, arg):
        """Generate a temperature/O2 matrix of simulations.

        Usage:
          matrix temps=300,500,800 o2=40,100,200
          matrix temps=300,500,800 o2=40,100,200 output=./atlas/ace
          matrix temps=300,800 o2=100     (single O2 count is fine)

        Creates directory structure:
          <output>/o2_40/300K/  (data + input + regions + run.sh + xyz)
          <output>/o2_40/500K/
          ...

        Parse quoted key=value tokens, then stop on the first invalid combination
        or failed build/write instead of claiming a complete matrix. The same
        structure seed is reused for each build; temperature alone does not
        change initial coordinates. Changing O2 count moves the start of axis
        sampling in the random stream, so full molecular coordinates need not
        form nested gas configurations even when accepted centers share a prefix.
        State is intentionally left at the last attempted combination; completed
        directories are not rolled back if later generation fails.
        """
        s = self.state

        # Parse key=value pairs
        self._require_matrix_recipe('matrix')
        parts = shlex.split(arg) if arg.strip() else []
        temps = None
        o2s = None
        output_base = None

        for part in parts:
            if '=' not in part:
                self._fail(f"expected key=value, got '{part}'")
                return
            key, val = part.split('=', 1)
            key = key.lower()
            if key in ('temps', 'temp', 'temperatures', 't'):
                temps = [int(t) for t in val.split(',')]
            elif key in ('o2', 'o2s', 'n_o2'):
                o2s = [int(n) for n in val.split(',')]
            elif key in ('output', 'dir', 'base'):
                output_base = val
            else:
                self._fail(f'Unknown matrix setting: {key}')
                return

        if not temps or not o2s:
            self._fail('Usage: matrix temps=300,500,800 o2=40,100,200 [output=./dir]')
            return
        if any(t < 1 for t in temps) or any(n < 0 for n in o2s):
            self._fail('matrix temperatures must be positive and O2 counts nonnegative')
            return

        if output_base is None:
            output_base = s.output_dir

        n_total = len(temps) * len(o2s)
        ff_label = s.ff['label']
        print(f"\n  {C.bold(f'Matrix generation: {ff_label}')}")
        print(f"  Temperatures: {temps}")
        print(f"  O2 counts:    {o2s}")
        print(f"  Total:        {n_total} simulations")
        print(f"  Output base:  {output_base}")
        print()

        count = 0
        for n_o2 in o2s:
            for temp in temps:
                count += 1
                subdir = os.path.join(output_base, f"o2_{n_o2}", f"{temp}K")
                print(f"  [{count}/{n_total}] {ff_label} / o2_{n_o2} / {temp}K")

                # Update state for this combination
                s.n_o2 = n_o2
                s.temperature = temp
                s.build_result = None

                # Build
                result = build_all(s)
                if result is None:
                    self._fail('Matrix build failed; generation stopped.')
                    return

                # Write
                write_all(result, s, subdir)

        print(f"\n  {C.ok(f'Matrix complete: {count} simulations generated.')}")
        print(f"  Base directory: {os.path.abspath(output_base)}/")
        print()

    # ═══════════════════════════════════════════════════════════
    # reset
    # ═══════════════════════════════════════════════════════════

    def do_reset(self, arg):
        """Reset settings to defaults; reset ff only reselects the current preset.

        Reselecting a preset does not clear separate timing/resource overrides;
        a full reset does clear overrides and the built structure.
        """
        sub = arg.strip().lower()
        if sub == 'ff':
            self.state.set_ff_entry(self.state.ff_entry)
            progress_msg("Force field settings reset.")
        else:
            self.state.reset()
            self.recipe_params = None
            self.recipe_build = None
            self.ff_chosen = False
            progress_msg("All settings reset to defaults.")

    # ═══════════════════════════════════════════════════════════
    # Exit / misc
    # ═══════════════════════════════════════════════════════════

    def do_quit(self, arg):
        """Return the cmd stop signal and mark hosted navigation as quit.

        Batch callers honor the same signal, so later commands are not executed.
        No generation, scheduler submission, or output cleanup happens on exit.
        """
        print(f"\n  {C.dim('Goodbye!')}\n")
        self._next = 'quit'
        return True

    do_exit = do_quit
    do_q = do_quit

    def do_EOF(self, arg):
        """Translate Ctrl+D to the same quit signal used by explicit exit aliases."""
        print()
        return self.do_quit(arg)

    def emptyline(self):
        """Ignore blank input rather than cmd.Cmd's default repeat-last behavior."""
        pass

    def default(self, line):
        """Flag unknown commands so batch automation cannot silently continue."""
        self._fail(f"Unknown command: '{line}'. Type 'help' for available commands.")

    def do_help(self, arg):
        """Use command docstrings for topics, or show the grouped command overview.

        Append hosted navigation help supplied by the shared mixin; the overview
        is display text only and never interpreted as shell commands.
        """
        if arg:
            super().do_help(arg)
            return

        help_text = f"""
{C.bold('STRUCTURE')}
  set ff <name>             Force field (ace / reaxff2010 / reaxff2015 / registry name)
  set recipe <name>         Recipe (fe_oxidation)
  set manifest on|off       Write lkpr-run.json with 'write all' (default off)
  config <path>             Apply a JSON run configuration
  load ff <path>            Register a force-field JSON file
  set slab <nx> <ny> <nz>   Supercell size
  set surface <100|110|111> Miller index
  set o2 <count>            O2 molecule count
  set temperature <K>       Simulation temperature
  build                     Build structure from current settings
  load <data_file>          Inspect existing LAMMPS data file

{C.bold('SETTINGS')}
  set boundary <bx by bz>   Boundary conditions (p/f/s)
  set eq_time <ps>           Equilibration time
  set ox_time <ps>           Oxidation time
  set fixed_layers <N>       Fixed layer count
  set nvt_layers <N>         NVT buffer layer count
  set vacuum <A>             Gas band depth above the lower O wall (A);
                             with o2 > 0 the box top follows the sampled O heights
  set thermo <N>             Thermo output interval (steps)
  set dump <N>               Dump output interval (steps)
  set output <dir>           Output directory

{C.bold('VIEW')}
  show [ff|recipe|regions|hpc|output|files]
  preview                   Same as show

{C.bold('OUTPUT')}
  write all                 Write all files (data + regions + input + run.sh + xyz)
  write data                Write LAMMPS data file only
  write regions             Write regions.inc only
  write input               Write LAMMPS input script only
  write runscript           Write PBS run.sh only
  write xyz                 Write XYZ visualization file

{C.bold('BATCH')}
  matrix temps=.. o2=..     Generate temperature/O2 combination matrix
  (--batch <file>)          Execute commands from script (CLI flag)

{C.bold('OTHER')}
  reset                     Reset all settings
  help [cmd]                Show help
  quit / exit / q           Exit
"""
        print(help_text + self._hosted_help())
