import cmd
import math
import os
import shlex

from lammpkeeper import VERSION, sites
from lammpkeeper.prep.display import C, progress_msg, print_table, print_kv
from lammpkeeper.common.display import banner
from lammpkeeper.common.hosted import HostedShellMixin
from lammpkeeper.domains.fe_oxidation.prep_state import PreState
from lammpkeeper.forcefields import build_registry
from lammpkeeper.prep.config import load_config
from lammpkeeper.prep.jobscript import _default_site_note
from lammpkeeper.prep.manifest import MANIFEST_NAME, write_manifest
from lammpkeeper.prep.recipe import get_recipe, recipe_names
from lammpkeeper.domains.fe_oxidation.prep_builders import build_all
from lammpkeeper.domains.fe_oxidation.prep_writers import (
    write_all,
    write_data_file,
    write_regions_inc,
    write_input_script,
    write_run_script,
    write_xyz,
    get_filenames,
)

MASS_TOLERANCE_AMU = 0.05
STATELESS_SET_KEYS = (
    'ff',
    'forcefield',
    'recipe',
    'output',
    'manifest',
    'site',
    'site_file',
)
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
    prompt = f"\x01{C.BLUE}\x02lammps-pre>\x01{C.RESET}\x02 "
    intro = BANNER
    shell_name = 'prep'

    def __init__(self):
        super().__init__()
        self.state = PreState()
        self.last_command_failed = False
        self.noninteractive = False
        self.recipe_name = 'fe_oxidation'
        self.ff_files = []
        self.site_files = []
        self.site_pending = []
        self.manifest = False
        self.recipe_params = None
        self.recipe_build = None
        self.ff_chosen = False
        self._setup_history('~/.lammps-pre_history')

    def _registry(self):
        return build_registry(self.ff_files)

    def _site_registry(self, files=None):
        return sites.build_registry(self.site_files if files is None else files)

    def _choose_site(self, profile):
        s = self.state
        old = s._site
        before = (s.queue, s.modules, s.lammps_bin)
        defaults = (
            old.queue,
            None if old.modules is None else old.modules['load'],
            old.lammps.get('path'),
        )
        s._select_site(profile)
        self.site_pending = []
        labels = ('queue', 'modules', 'LAMMPS binary')
        after = (s.queue, s.modules, s.lammps_bin)
        new = ', '.join(
            f'{label} {_site_value(label, value, profile)}'
            for label, value in zip(labels, after)
        )
        replaced = [
            f'{label} {_site_value(label, value, old)}'
            for label, value, default in zip(labels, before, defaults)
            if value != default
        ]
        message = (
            f"Site: {profile.name} ({profile.source}); queue, modules and LAMMPS "
            f"binary re-initialised from the profile: {new}"
        )
        if replaced:
            message += f"; this replaces your {', '.join(replaced)}"
        progress_msg(message)

    def _load_site_file(self, path):
        if not os.path.isfile(path):
            raise ValueError(f'File not found: {path}')
        registry = self._site_registry()
        profile = registry.add_file(path)
        if path not in self.site_files:
            self.site_files = self.site_files + [path]
        self.site_pending = self.site_pending + [path]
        progress_msg(
            f"Site profile file: {path} -> {profile.name} (registered, not selected; "
            f"select it with 'set site {profile.name}')"
        )

    def _require_site_selected(self):
        if self.site_pending:
            raise ValueError(
                f"site profile file {', '.join(self.site_pending)} was registered "
                f"with 'set site_file' but no site was selected after it; name the "
                f"profile with 'set site NAME' (CLI: --site NAME) before writing "
                f"run.sh"
            )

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
        self.last_command_failed = True
        print(C.err(f'  Error: {message}'))

    def onecmd(self, line):
        self.last_command_failed = False
        try:
            return super().onecmd(line)
        except (ValueError, IndexError, OSError, RuntimeError) as exc:
            self._fail(str(exc))
            return False

    def _ask(self, prompt, default=None):
        suffix = f" [{default}]" if default else ""
        try:
            ans = input(
                f"  \x01{C.YELLOW}\x02?\x01{C.RESET}\x02 {prompt}{suffix}: "
            ).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        return ans if ans else default

    def _complete_path(self, text):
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

    def do_set(self, arg):
        try:
            parts = shlex.split(arg) if arg.strip() else []
        except ValueError as exc:
            self._fail(str(exc))
            return
        if len(parts) < 2 and parts:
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
            print("        queue, ncpus, walltime, memory, site, site_file")
            return

        key = parts[0].lower()
        s = self.state

        try:
            if key not in STATELESS_SET_KEYS:
                self._require_stateful(f'set {key}')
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
                from lammpkeeper.domains.fe_oxidation.prep_templates import (
                    check_boundary,
                )

                s.boundary = check_boundary(' '.join(parts[1:]))
                progress_msg(f"Boundary: {s.boundary}")

            elif key == 'dt':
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
                from lammpkeeper.domains.fe_oxidation.prep_state import WALL_CUTOFF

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

            elif key == 'site':
                self._choose_site(self._site_registry().get(parts[1]))

            elif key == 'site_file':
                self._load_site_file(parts[1])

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
            'site',
            'site_file',
        ]
        tokens = line.split()
        if len(tokens) == 2 and text:
            return [k + ' ' for k in keys if k.startswith(text)]
        if len(tokens) == 2 and not text:
            return [k + ' ' for k in keys]
        if len(tokens) >= 3:
            key = tokens[1].lower()
            if key == 'ff':
                names = self._registry().known_names()
                return [f + ' ' for f in names if f.startswith(text)]
            elif key == 'recipe':
                return [r + ' ' for r in recipe_names() if r.startswith(text)]
            elif key == 'surface':
                return [s + ' ' for s in ('100', '110', '111') if s.startswith(text)]
            elif key in ('output', 'site_file'):
                return self._complete_path(text)
            elif key == 'site':
                try:
                    names = self._site_registry().names()
                except ValueError:
                    return []
                return [n + ' ' for n in names if n.startswith(text)]
            elif key == 'manifest':
                return [v + ' ' for v in ('on', 'off') if v.startswith(text)]
        return []

    def do_load(self, arg):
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
        site_candidate = self.site_files + [
            p for p in config['site_files'] if p not in self.site_files
        ]
        profile = None
        if config['site'] is not None:
            profile = self._site_registry(site_candidate).get(config['site'])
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
        stateful = getattr(recipe, 'uses_state', True)
        params = recipe.parameters(parameters)
        self.site_files = site_candidate
        if profile is not None:
            self._choose_site(profile)
        if stateful:
            recipe.apply(self.state, parameters)
            params = None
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
                    if '# charge' in line:
                        info['atom_style'] = 'charge'
                    elif '# atomic' in line:
                        info['atom_style'] = 'atomic'
                    break
        return info

    def complete_load(self, text, line, begidx, endidx):
        return self._complete_path(text)

    def do_build(self, arg):
        if not self._stateful():
            self._build_recipe()
            return
        s = self.state
        s.build_result = None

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
        if what in ('all', 'runscript'):
            self._require_site_selected()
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
        site = self.state._site
        written = recipe.write(build, params, ff, directory, what, site=site)
        for role, name in written.items():
            suffix = f', site {site.name}' if role == 'runscript' else ''
            progress_msg(
                f"Saved: {C.ok(os.path.join(directory, name))} ({role}{suffix})"
            )
        if 'runscript' in written and not self.state._site_chosen:
            print(C.warn(f'  {_default_site_note(site)}'))
        if what == 'all':
            self._write_manifest(build, params, directory, written, ff)
        elif self.manifest:
            print(
                C.warn(
                    f"  {MANIFEST_NAME} is written by 'write all' only; "
                    f"not written for target {what}"
                )
            )

    def do_preview(self, arg):
        self.do_show(arg)

    def do_show(self, arg):
        sub = arg.strip().lower() if arg else ''

        if not self._stateful():
            if sub not in ('', 'all', 'recipe', 'ff', 'hpc'):
                self._fail(
                    f'show {sub} applies to the fe_oxidation recipe only '
                    f'(current recipe: {self.recipe_name})'
                )
                return
            if sub == 'hpc':
                print_kv(self._site_pairs(), title='HPC Site')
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

    def _site_pairs(self):
        site = self.state._site
        name = (
            site.name
            if self.state._site_chosen
            else f'{site.name} (default, none chosen)'
        )
        files = ', '.join(self.site_files) or 'none'
        if self.site_pending:
            files += (
                f" ({', '.join(self.site_pending)} registered, not selected: "
                f"'set site NAME' before writing run.sh)"
            )
        return [
            ('Site', name),
            ('Description', site.description),
            ('Site source', site.source),
            ('Site SHA-256', site.sha256()),
            ('Site files', files),
        ]

    def _show_hpc(self):
        s = self.state
        site = s._site
        modules = 'none' if s.modules is None else ', '.join(s.modules) or '(empty)'
        pairs = self._site_pairs() + [
            ('Job name', s.get_job_name()),
            ('Queue', 'none' if s.queue is None else s.queue),
            ('CPUs', str(s.get_ncpus())),
            ('Memory', f"{s.get_memory_gb()} GB"),
            ('Walltime', f"{s.get_walltime_hr()} hr"),
            ('Modules', modules),
            ('LAMMPS', _site_value('LAMMPS binary', s.lammps_bin, site)),
            ('Scratch', 'Yes' if s.use_scratch else 'No'),
        ]
        print_kv(pairs, title='HPC Settings')

    def _show_output(self):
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
        opts = ['ff', 'recipe', 'regions', 'hpc', 'output', 'files', 'all']
        return [o + ' ' for o in opts if o.startswith(text)]

    complete_preview = complete_show

    def do_write(self, arg):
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
        if what in ('all', 'runscript'):
            self._require_site_selected()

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
        targets = ['all', 'data', 'regions', 'xyz', 'input', 'runscript']
        tokens = line.split()
        if len(tokens) == 2 and text:
            return [t + ' ' for t in targets if t.startswith(text)]
        if len(tokens) == 2 and not text:
            return [t + ' ' for t in targets]
        if len(tokens) >= 3:
            return self._complete_path(text)
        return []

    def do_matrix(self, arg):
        s = self.state

        self._require_matrix_recipe('matrix')
        self._require_site_selected()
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

                s.n_o2 = n_o2
                s.temperature = temp
                s.build_result = None

                result = build_all(s)
                if result is None:
                    self._fail('Matrix build failed; generation stopped.')
                    return

                write_all(result, s, subdir)

        print(f"\n  {C.ok(f'Matrix complete: {count} simulations generated.')}")
        print(f"  Base directory: {os.path.abspath(output_base)}/")
        print()

    def do_reset(self, arg):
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

    def do_quit(self, arg):
        print(f"\n  {C.dim('Goodbye!')}\n")
        self._next = 'quit'
        return True

    do_exit = do_quit
    do_q = do_quit

    def do_EOF(self, arg):
        print()
        return self.do_quit(arg)

    def emptyline(self):
        pass

    def default(self, line):
        self._fail(f"Unknown command: '{line}'. Type 'help' for available commands.")

    def do_help(self, arg):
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
  set site <name>            HPC site profile for run.sh (default nus-pbs)
  set site_file <path>       Register a site profile JSON file (then set site)

{C.bold('VIEW')}
  show [ff|recipe|regions|hpc|output|files]
  preview                   Same as show

{C.bold('OUTPUT')}
  write all                 Write all files (data + regions + input + run.sh + xyz)
  write data                Write LAMMPS data file only
  write regions             Write regions.inc only
  write input               Write LAMMPS input script only
  write runscript           Write the site job script (run.sh) only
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


def _site_value(label, value, profile):
    if value is None:
        lammps = profile.lammps
        if label == 'LAMMPS binary' and 'command' in lammps:
            return f"command {lammps['command']}"
        return 'none'
    if isinstance(value, (list, tuple)):
        return ' '.join(value) or '(empty)'
    return f'{value}'
