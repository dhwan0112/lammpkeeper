import cmd
import io
import math
import os
import re
import sys
import shlex
import glob as globmod
import importlib.util
import readline as readline
import threading
import traceback
import warnings

import numpy as np

from lammpkeeper.post import VERSION, CM_PER_INCH
from lammpkeeper.post.display import C, print_table, print_kv, progress_msg, HAS_RICH
from lammpkeeper.common.display import banner
from lammpkeeper.common.hosted import HostedShellMixin

from lammpkeeper.post.parsers import (
    parse_log,
    read_data_file,
    detect_forcefield,
    parse_input,
    parse_run_manifest,
    DumpReader,
    LazyFrames,
    ANALYSIS_COLUMNS,
    DEFAULT_CACHE_BYTES,
    pbc_from_boundary,
)

from lammpkeeper.common.mapping import (
    element_to_type as ff_element_to_type,
    species_type_sets,
)

from lammpkeeper.post.analysis import (
    analyze_charge_evolution,
    analyze_charge_z,
    compute_rdf,
    compute_oar,
    describe_frame_window,
    describe_time_basis,
    describe_msd_convention,
    MSD_FRAMES,
    compute_or,
    analyze_penetration,
    analyze_penetration_trend,
    compute_density_profile,
    detect_o2_dissociation,
    analyze_spin_evolution,
    analyze_msd,
    analyze_stage_performance,
    analyze_structure,
    analyze_penetration_profile,
)

from lammpkeeper.common.display import announce_overwrite
from lammpkeeper.post.plotting import (
    HAS_MPL,
    plot_thermo,
    plot_thermostat_summary,
    plot_pressure,
    plot_charge_evolution,
    plot_charge_z,
    plot_rdf,
    plot_oar,
    plot_or,
    plot_penetration,
    plot_penetration_trend,
    plot_density,
    plot_dissociation,
    plot_spin,
    plot_msd,
    plot_performance,
    plot_structure,
    plot_snapshot,
    plot_penetration_profile,
)

from lammpkeeper.post.state import SessionState

_Z_NUM = r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?'
_Z_RANGE_RE = re.compile(rf'^\s*({_Z_NUM})(?:\s+|\s*[:,]\s*|\s*-\s*)({_Z_NUM})\s*$')


def _parse_z_range(text, what):
    m = _Z_RANGE_RE.match(text)
    if m is None:
        raise ValueError(
            f"{what}: cannot parse {text!r}; give lo:hi in Angstrom "
            "(e.g. '0:80', '-10:30', '0-80' or '0 80') or 'full'/'none'"
        )
    lo, hi = float(m.group(1)), float(m.group(2))
    if not (math.isfinite(lo) and math.isfinite(hi)) or lo >= hi:
        raise ValueError(f"{what}: {text!r} needs finite bounds with lo < hi")
    return lo, hi


def _fmt_z_range(lo, hi):
    return f"{lo:g}:{hi:g}"


def _has_module(name):
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


HAS_PANDAS = _has_module('pandas')
HAS_SCIPY = _has_module('scipy')
HAS_MDA = _has_module('MDAnalysis')


class _PerThreadStdout:
    def __init__(self, real):
        self._real = real
        self._local = threading.local()

    def redirect(self, buf):
        self._local.buf = buf

    def write(self, s):
        return getattr(self._local, 'buf', self._real).write(s)

    def flush(self):
        getattr(self._local, 'buf', self._real).flush()

    def __getattr__(self, name):
        return getattr(self._real, name)


if HAS_MPL:
    import matplotlib.pyplot as plt


BANNER = (
    '\n'
    + banner(
        [
            f"{C.BOLD}LAMMPS-POST:{C.RESET} Post-Processing Interactive CLI  v{VERSION}",
            "Type 'help' for commands, 'quit' to exit",
        ]
    )
    + '\n'
)

DEPS_INFO = []
for name, flag in [
    ('rich', HAS_RICH),
    ('pandas', HAS_PANDAS),
    ('scipy', HAS_SCIPY),
    ('MDAnalysis', HAS_MDA),
]:
    status = C.ok('OK') if flag else C.dim('not found')
    DEPS_INFO.append(f"  {name}: {status}")


class LammpsPostShell(HostedShellMixin, cmd.Cmd):
    prompt = f"\x01{C.BLUE}\x02lammps-post>\x01{C.RESET}\x02 "
    intro = BANNER + '\n'.join(DEPS_INFO) + '\n'
    shell_name = 'post'

    def __init__(self):
        super().__init__()
        self.state = SessionState()
        self.noninteractive = False
        self.last_command_ok = True
        self.command_failures = 0
        self._setup_history('~/.lammps-post_history')

    @property
    def _no_prompt(self):
        return getattr(self, 'noninteractive', False) or not sys.stdin.isatty()

    def onecmd(self, line):
        self.last_command_ok = True
        try:
            with warnings.catch_warnings():
                return super().onecmd(line)
        except Exception as exc:
            self.last_command_ok = False
            self.command_failures = getattr(self, 'command_failures', 0) + 1
            print(C.err(f"  {type(exc).__name__}: {exc}"))
            return False

    def _mark_command_failed(self):
        self.last_command_ok = False
        self.command_failures = getattr(self, 'command_failures', 0) + 1

    def _invalidate_metadata(self):
        s = self.state
        s.clear_cache()
        s.z_focus = None
        if s.data_cell is not None:
            from lammpkeeper.io import Box

            cell = s.data_cell
            s.data_cell = Box(cell.lo, cell.hi, tilt=cell.tilt, pbc=s.input_pbc)
        if isinstance(s.dump_frames, LazyFrames):
            s.dump_frames.set_transform(s.dump_frames._store.transform)
        if not s.surface_z_manual:
            s.surface_z = None
            s._guess_surface_z()

    def _ask(self, prompt, default=None):
        if self._no_prompt:
            if default is None:
                raise ValueError(
                    f'{prompt}: an explicit value is required in noninteractive mode'
                )
            return default
        suffix = f" [{default}]" if default else ""
        try:
            ans = input(
                f"  \x01{C.YELLOW}\x02?\x01{C.RESET}\x02 {prompt}{suffix}: "
            ).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        return ans if ans else default

    def _ask_yn(self, prompt, default='y'):
        ans = self._ask(f"{prompt} (y/n)", default)
        return ans is not None and ans.lower() in ('y', 'yes')

    def _publish_metadata(self):
        s = self.state
        metadata, values = s.effective_metadata()
        s.run_metadata = metadata
        s.ff_info['forcefield'] = values['forcefield']
        s.ff_info['unit_system'] = values['unit_system']
        s.ff_info['dt_fs'] = values['dt_fs']

    def _warn_dump_guesses(self):
        s = self.state
        guess = s._dump_ff_info
        metadata = s.run_metadata
        if not guess or metadata is None:
            return
        shown = (
            ('forcefield', 'ff_family', guess['forcefield']),
            ('units', 'units', guess['unit_system']),
            ('timestep', 'dt_fs', guess['dt_fs']),
        )
        names = [
            name
            for name, field, _ in shown
            if getattr(metadata, field).status == 'guessed'
        ]
        if not names:
            return
        if len(names) == 3:
            values = (
                f"{guess['forcefield']}, {guess['unit_system']}, dt_fs={guess['dt_fs']}"
            )
        else:
            values = ', '.join(
                f"{'dt_fs' if name == 'timestep' else name}={value}"
                for name, _, value in shown
                if name in names
            )
        warnings.warn(
            f"Dump {'/'.join(names)} are heuristic guesses: {values}; "
            f"atom labels={guess['atom_types']}. Supply input metadata to confirm.",
            RuntimeWarning,
            stacklevel=2,
        )

    def _expire_manual_overrides(self):
        self.state.manual_overrides = {}

    def _apply_input_config(self):
        s = self.state
        config = s.input_config
        if config is None:
            return

        self._publish_metadata()
        s.species_sources = dict(
            s.species_sources, input=dict(config.get('element_map', {}))
        )
        s.refresh_species()
        if (
            not s.dump_frames
            and config.get('pair_coeff')
            and config['pair_coeff'].get('elements')
        ):
            s.ff_info['has_charge'] = s.ff == 'reaxff'

        self._invalidate_metadata()

        progress_msg(
            f"Applied input config: {s.ff.upper()}, types={config['element_map']}"
        )

    def _suggest_output_dir(self, loaded_path):
        s = self.state
        if self._no_prompt:
            return
        if s.output_dir != './lammps-post_output':
            return
        n_loaded = sum(
            1 for x in [s.dump_path, s.log_path, s.data_path] if x is not None
        )
        if n_loaded != 1:
            return

        file_dir = os.path.dirname(os.path.abspath(loaded_path))
        suggestion = os.path.join(file_dir, 'lammps-post_output')

        print()
        print(f"  {C.bold('Output directory for plots/exports:')}")
        print(f"    1. ./lammps-post_output {C.dim('(current dir)')}")
        print(f"    2. {suggestion} {C.dim('(next to the data)')}")
        print("    3. Custom path")
        print()
        choice = self._ask("Choose output directory (1/2/3)", '1')

        if choice == '1':
            s.output_dir = './lammps-post_output'
        elif choice == '2':
            s.output_dir = suggestion
        elif choice == '3':
            custom = self._ask("Enter output directory path")
            if custom:
                s.output_dir = custom
            else:
                return
        else:
            s.output_dir = choice

        progress_msg(f"Output directory: {s.output_dir}")

    def _require_dump(self):
        if self.state.dump_frames is not None:
            return True
        print(C.warn("  No dump file loaded."))
        if self._no_prompt:
            raise ValueError('No dump file loaded')
        path = self._ask("Enter dump file path (or empty to cancel)")
        if path and os.path.exists(path):
            self.do_load(f'dump {shlex.quote(path)}')
            return self.state.dump_frames is not None
        if path:
            print(C.err(f"  File not found: {path}"))
        return False

    def _require_log(self):
        if self.state.log_data is not None:
            return True
        print(C.warn("  No log file loaded."))
        if self._no_prompt:
            raise ValueError('No log file loaded')
        path = self._ask("Enter log file path (or empty to cancel)")
        if path and os.path.exists(path):
            self.do_load(f'log {shlex.quote(path)}')
            return self.state.log_data is not None
        if path:
            print(C.err(f"  File not found: {path}"))
        return False

    def _require_charge(self):
        if self.state.has_charge:
            return True
        print(
            C.warn("  Charge data not available (requires ReaxFF dump with q column).")
        )
        if self._no_prompt:
            raise ValueError('Charge data not available')
        if self.state.dump_frames:
            print(
                f"  Current FF: {self.state.ff.upper()} — available analyses: "
                f"rdf, penetration, density, dissociation, msd"
                + (", spin" if self.state.ff == 'ace' else "")
            )
        return False

    @staticmethod
    def _finite_value(name, text, positive=False):
        value = float(text)
        if not math.isfinite(value):
            raise ValueError(f'{name} must be a finite number, got {text!r}')
        if positive and value <= 0.0:
            raise ValueError(f'{name} must be strictly positive, got {text!r}')
        return value

    @staticmethod
    def _positive_int(name, text):
        try:
            value = int(text)
        except ValueError:
            raise ValueError(
                f'{name} must be a positive integer, got {text!r}'
            ) from None
        if value < 1:
            raise ValueError(f'{name} must be a positive integer, got {text!r}')
        return value

    def _require_surface_z(self):
        self._guard_geometry('Surface analysis')
        if self.state.surface_z is not None:
            return True
        print(C.warn("  Surface z not set."))
        val = self._ask("Enter Fe surface z coordinate (A), or 'auto'")
        if val is None:
            return False
        if val.lower() == 'auto':
            self.state._guess_surface_z()
            if self.state.surface_z is not None:
                progress_msg(f"Auto-detected surface z: {self.state.surface_z:.1f} A")
                return True
            print(C.err("  Could not auto-detect surface z."))
            return False
        try:
            self.state.surface_z = self._finite_value('surface_z', val)
            self.state.surface_z_manual = True
            progress_msg(f"Surface z set to: {self.state.surface_z:.1f} A")
            return True
        except ValueError:
            print(C.err(f"  Invalid number: {val}"))
            return False

    def _periodicity(self):
        s = self.state
        reader = getattr(s.dump_frames, 'reader', None)
        pbc = pbc_from_boundary(getattr(reader, 'boundary', None))
        if pbc is not None:
            return pbc, 'dump'
        pbc = SessionState.input_pbc.fget(s)
        if pbc is not None:
            return pbc, 'input'
        return SessionState.pbc.fget(s), 'surface_z'

    def _guard_geometry(self, operation, family=None, include_data=False):
        try:
            require = getattr(self.state, 'require_orthogonal', None)
            if callable(require):
                require(operation, include_data=include_data)
            else:
                from lammpkeeper.post.analysis import _orthogonal_box

                for frame in getattr(self.state, 'dump_frames', None) or ():
                    _orthogonal_box(frame, operation)
                cell = getattr(self.state, 'data_cell', None)
                box = getattr(self.state, 'data_box', None)
                if include_data and (cell is not None or box is not None):
                    frame = {'timestep': 'static'}
                    if cell is not None:
                        frame['cell'] = cell
                    if box is not None:
                        frame['box'] = box
                    _orthogonal_box(frame, operation)
        except ValueError:
            cache = getattr(self.state, 'cache', None)
            if family == 'all':
                clear = getattr(self.state, 'clear_cache', None)
                if callable(clear):
                    clear()
                elif cache is not None:
                    cache.clear()
            elif family and cache is not None:
                for key in list(cache):
                    if key == family or key.startswith(family + '_'):
                        cache.pop(key, None)
                if family == 'structure' and hasattr(self.state, '_structure_atoms'):
                    self.state._structure_atoms = None
            raise

    def _require_data(self):
        if self.state.data_atoms is not None and len(self.state.data_atoms) > 0:
            return True
        print(C.warn("  No data file loaded."))
        path = self._ask("Enter LAMMPS data file path (or empty to cancel)")
        if path and os.path.exists(path):
            self.do_load(f'data {shlex.quote(path)}')
            return self.state.data_atoms is not None and len(self.state.data_atoms) > 0
        if path:
            print(C.err(f"  File not found: {path}"))
        return False

    def do_load(self, arg):
        if ',' in arg:
            for segment in (part.strip() for part in arg.split(',')):
                if segment:
                    self.do_load(segment)
            return
        s = self.state
        original = dict(s.__dict__)
        s.ff_info = dict(s.ff_info, atom_types=dict(s.atom_types))
        s.cache = dict(s.cache)
        s.species_sources = {
            key: dict(value) for key, value in s.species_sources.items()
        }
        s._metadata_transaction = True
        try:
            self._load_source(arg)
            if (
                original['_species_override'] is not None
                and s._species_override is None
            ):
                warnings.warn(
                    'Manual species override cleared by typed source load; '
                    'restored automatic source metadata',
                    RuntimeWarning,
                    stacklevel=2,
                )
            if original['manual_overrides'] and not s.manual_overrides:
                warnings.warn(
                    f"Manual overrides {sorted(original['manual_overrides'])} cleared by "
                    'typed source load; restored resolved source metadata',
                    RuntimeWarning,
                    stacklevel=2,
                )
            if isinstance(s.dump_frames, LazyFrames):
                s.dump_frames.set_transform(s.dump_frames._store.transform)
        except Exception:
            s.__dict__.clear()
            s.__dict__.update(original)
            raise
        finally:
            s._metadata_transaction = original['_metadata_transaction']

    def _load_source(self, arg):
        parts = shlex.split(arg) if arg.strip() else []

        if len(parts) == 1 and os.path.exists(parts[0]):
            fpath = parts[0]
            lower = fpath.lower()
            if lower.endswith(('.dump', '.lammpstrj')):
                parts = ['dump', fpath]
            elif 'log' in os.path.basename(lower) or lower.endswith('.log'):
                parts = ['log', fpath]
            elif lower.endswith('.data') or os.path.basename(lower).startswith('data.'):
                parts = ['data', fpath]
            elif lower.endswith('.in'):
                parts = ['input', fpath]
            else:
                print(C.warn(f"  Cannot auto-detect type for: {fpath}"))
                print(f"  Use: load dump|log|data {fpath}")
                self._mark_command_failed()
                return

        if len(parts) < 1:
            ftype = self._ask("File type (dump/log/data/input/manifest)")
            if not ftype or ftype.lower() not in (
                'dump',
                'log',
                'data',
                'input',
                'manifest',
            ):
                print("  Cancelled. Usage: load dump|log|data <filepath>")
                return
            parts = [ftype]

        if len(parts) < 2:
            fpath = self._ask(f"Enter {parts[0]} file path")
            if not fpath:
                print("  Cancelled.")
                return
            parts.append(fpath)

        ftype = parts[0].lower()
        fpath = parts[1]

        max_frames = None
        stride = 1
        lite = False
        all_columns = False
        cache_mb = DEFAULT_CACHE_BYTES / 1024**2
        i = 2
        while i < len(parts):
            if parts[i] == '--max' and i + 1 < len(parts):
                max_frames = int(parts[i + 1])
                i += 2
            elif parts[i] == '--stride' and i + 1 < len(parts):
                stride = int(parts[i + 1])
                i += 2
            elif parts[i] == '--cache-mb' and i + 1 < len(parts):
                cache_mb = float(parts[i + 1])
                i += 2
            elif parts[i] == '--lite':
                lite = True
                i += 1
            elif parts[i] == '--all-columns':
                all_columns = True
                i += 1
            else:
                raise ValueError(f'Unknown or incomplete load option: {parts[i]}')

        if ftype != 'dump' and len(parts) > 2:
            raise ValueError(
                f'Load option {parts[2]} applies only to dump files, not {ftype}'
            )

        if not os.path.exists(fpath):
            raise ValueError(f"File not found: {fpath}")

        if ftype == 'dump':
            self.state._species_override = None
            self._expire_manual_overrides()
            progress_msg(f"Loading dump: {fpath} ...")
            try:
                reader = DumpReader(
                    fpath,
                    columns=None if all_columns else ANALYSIS_COLUMNS,
                    dtype=np.float32 if lite else np.float64,
                    box_model=True,
                )
                frames = LazyFrames(
                    reader,
                    cache_bytes=int(cache_mb * 1024**2),
                    stride=stride,
                    max_frames=max_frames,
                )

                def resolve_cell_pbc(frame):
                    cell = frame['cell']
                    if cell.pbc is None:
                        flags = self.state.input_pbc
                        if flags is not None:
                            return dict(frame, cell=cell.with_pbc(flags))
                    return frame

                frames.set_transform(resolve_cell_pbc)
                if frames:
                    frames[-1]
            except (ValueError, OSError) as e:
                raise ValueError(str(e)) from e
            if not frames:
                raise ValueError('No frames found in dump file')
            columns, col_idx = list(reader.columns), dict(reader.col_idx)

            if (
                'type' not in col_idx
                and frames
                and frames[0].get('elements') is not None
            ):
                unique_elems = sorted(set(frames[0]['elements']))
                elem_to_type = None
                lookup = None
                explicit_generic = (self.state.input_config or {}).get(
                    'forcefield'
                ) == 'generic'
                for ff_name in () if explicit_generic else ('ace', 'reaxff'):
                    canonical = ff_element_to_type(ff_name)
                    if set(unique_elems) <= set(canonical):
                        elem_to_type = {e: canonical[e] for e in unique_elems}
                        lookup = dict(canonical)
                        break
                if elem_to_type is None:
                    elem_to_type = {e: i + 1 for i, e in enumerate(unique_elems)}
                    lookup = elem_to_type
                progress_msg(
                    f"Synthesizing 'type' column from elements: {elem_to_type}"
                )

                def add_type_column(fr, lookup=lookup):
                    elements = fr['elements']
                    type_arr = np.zeros((len(elements), 1), dtype=fr['atoms'].dtype)
                    for e, t in lookup.items():
                        type_arr[elements == e, 0] = t
                    unknown = set(elements[type_arr[:, 0] == 0].tolist())
                    if unknown:
                        raise ValueError(
                            f"step {fr['timestep']}: element(s) {sorted(unknown)} have no "
                            f"type mapping {lookup}"
                        )
                    return dict(fr, atoms=np.hstack([fr['atoms'], type_arr]))

                cell_transform = frames._store.transform

                def typed_frame(frame):
                    return add_type_column(cell_transform(frame))

                frames.set_transform(typed_frame)
                col_idx['type'] = len(col_idx)
                columns.append('type')

            self.state.dump_path = fpath
            self.state.dump_frames = frames
            self.state.dump_columns = columns
            self.state.dump_col_idx = col_idx
            self.state.clear_cache()

            ff_info = detect_forcefield(columns, col_idx, frames, warn=False)
            ff_info['has_velocity'] = 'vx' in reader.raw_columns
            self.state.ff_info = ff_info
            self.state._dump_ff_info = dict(
                ff_info, atom_types=dict(ff_info['atom_types'])
            )
            self.state.species_sources = dict(
                self.state.species_sources, dump=dict(reader.type_labels)
            )
            self.state._dump_type_ids = reader.type_ids
            self.state._dump_units = reader.units

            self._publish_metadata()

            if self.state.input_config:
                self._apply_input_config()
            else:
                self.state.refresh_species()
                self._invalidate_metadata()
            self._warn_dump_guesses()

            previous_transform = frames._store.transform

            def validate_species_frame(frame):
                if previous_transform is not None:
                    frame = previous_transform(frame)
                s = self.state
                if s.dump_frames is not frames:
                    return frame
                evidence = reader.type_labels
                if (
                    evidence != s.species_sources.get('dump', {})
                    or reader.type_ids != s._dump_type_ids
                ):
                    before = dict(s.atom_types)
                    s.species_map
                    if before != s.atom_types and not s._metadata_transaction:
                        raise ValueError(
                            'Dump species metadata expanded while streaming; '
                            'retry analysis with the updated species map'
                        )
                if any(s.species_sources.values()) and not s._metadata_transaction:
                    known = set(s._combined_species())
                    if s._species_override is not None:
                        known.update(s._species_override)
                    for members in s.species_groups.values():
                        known.update(members)
                    present = set(frame['atoms'][:, col_idx['type']].astype(int))
                    missing = present - known
                    if missing:
                        raise ValueError(
                            f'No explicit species labels for dump type IDs '
                            f'{sorted(missing)}'
                        )
                return frame

            frames.set_transform(validate_species_frame)

            n_atoms = frames[0]['natoms']
            n_frames = len(frames)
            progress_msg(f"Columns: {C.info(', '.join(columns))}")
            skipped = [
                c for c in reader.raw_columns if c not in columns and c != 'element'
            ]
            if skipped:
                progress_msg(
                    f"Not loaded (unused by analyses): {', '.join(skipped)} "
                    f"(--all-columns keeps them)"
                )
            md = self.state.run_metadata
            dt_text = (
                'unresolved'
                if ff_info['dt_fs'] is None
                else f"{ff_info['dt_fs']} fs [{md.dt_fs.status}]"
            )
            progress_msg(
                f"Detected: {C.bold(ff_info['forcefield'].upper())} "
                f"[{md.ff_family.status}] "
                f"({ff_info['unit_system'] or 'unresolved'} units [{md.units.status}], "
                f"dt={dt_text})"
            )
            progress_msg(f"Loaded {C.ok(str(n_frames))} frames, {n_atoms} atoms")
            est_mb = frames.estimated_bytes / 1024**2
            if frames.fits_in_cache:
                progress_msg(f"Frames cached in memory on first use (~{est_mb:.0f} MB)")
            else:
                progress_msg(
                    f"Streaming from disk: ~{est_mb:.0f} MB of frames exceeds the "
                    f"{cache_mb:.0f} MB cache (--cache-mb N to keep them in memory)"
                )
            progress_msg(f"Types: {ff_info['atom_types']}")
            if self.state.surface_z is not None and self.state.surface_z_manual:
                message = f"Preserved manual surface z: {self.state.surface_z:.1f} A"
                if self.state.has_triclinic_dump():
                    message += ' (does not enable triclinic slab analysis)'
                progress_msg(message)
            elif self.state.surface_z is not None:
                progress_msg(f"Auto-detected surface z: {self.state.surface_z:.1f} A")

        elif ftype == 'log':
            progress_msg(f"Loading log: {fpath} ...")
            log_data = parse_log(fpath)
            if log_data is None:
                raise ValueError('No thermo data found in log file')

            self.state.log_path = fpath
            self.state.log_data = log_data
            self._publish_metadata()
            self.state.clear_cache()
            reason = self.state.log_dt_rejection()
            if reason:
                progress_msg(f"Log timestep not used as session dt_fs: {reason}")

            n_points = len(log_data.get('step', []))
            headers = log_data.get('headers', [])
            progress_msg(f"Columns: {C.info(', '.join(headers))}")
            progress_msg(f"Extracted {C.ok(str(n_points))} data points")
            if log_data.get('stage_times'):
                stages = ', '.join(
                    f"{k}: {v:.0f}s" for k, v in log_data['stage_times'].items()
                )
                progress_msg(f"Stages: {stages}")

        elif ftype == 'data':
            self.state._species_override = None
            self._expire_manual_overrides()
            self._publish_metadata()
            progress_msg(f"Loading data file: {fpath} ...")
            data = read_data_file(fpath, pbc=self.state.input_pbc)
            atoms, cell, masses, species = (
                data[key] for key in ('atoms', 'cell', 'masses', 'species')
            )
            if len(atoms) == 0:
                raise ValueError('No atoms found in data file')

            self.state.data_path = fpath
            self.state.data_atoms = atoms
            self.state.data_box = cell.bounds
            self.state.data_cell = cell
            self.state.data_masses = masses
            self.state._mass_mismatch_seen = frozenset()
            self.state.species_sources = dict(self.state.species_sources, data=species)
            self.state.refresh_species()
            self.state.total_mass_amu = None
            self._invalidate_metadata()

            if masses and len(atoms) > 0:
                types = atoms[:, 1].astype(int)
                missing = set(types) - masses.keys()
                if missing:
                    print(
                        C.warn(
                            f'  Total mass unavailable: missing masses for types {sorted(missing)}'
                        )
                    )
                else:
                    total_mass = sum(np.sum(types == t) * m for t, m in masses.items())
                    self.state.total_mass_amu = total_mass
                    progress_msg(f"Total mass: {total_mass:.2f} amu")

            progress_msg(f"Loaded {C.ok(str(len(atoms)))} atoms")
            if masses:
                mass_str = ', '.join(f"type {k}: {v}" for k, v in masses.items())
                progress_msg(f"Masses: {mass_str}")
        elif ftype == 'input':
            self.state._species_override = None
            self._expire_manual_overrides()
            progress_msg(f"Loading input: {fpath} ...")
            config = parse_input(fpath)
            s = self.state
            s.ff_info = dict(s._dump_ff_info or SessionState().ff_info)
            self.state.input_path = fpath
            self.state.input_config = config

            progress_msg(f"Units: {C.info(config.get('units') or 'unknown')}")
            if config['boundary']:
                progress_msg(f"Boundary: {C.info(' '.join(config['boundary']))}")
            progress_msg(f"Force field: {C.bold(config['forcefield'].upper())}")
            if config.get('pair_coeff'):
                progress_msg(
                    f"Potential: {C.info(config['pair_coeff']['potential_file'])}"
                )
            if config['element_map']:
                type_str = ', '.join(
                    f"{k}: {v}" for k, v in sorted(config['element_map'].items())
                )
                progress_msg(f"Type mapping: {C.info(type_str)}")
            if config.get('dt_fs'):
                progress_msg(f"Timestep: {config['dt_fs']} fs")
            elif config['metadata'].dt_fs.note:
                progress_msg(f"Timestep unresolved: {config['metadata'].dt_fs.note}")
            if config.get('temperature'):
                progress_msg(f"Temperature: {config['temperature']} K")
            if config['reaction_type'] != 'unknown':
                progress_msg(f"Reaction: {C.info(config['reaction_type'])}")
            if config['stages']:
                progress_msg(f"Stages: {len(config['stages'])} detected")
            for note in config.get('label_notes', []):
                progress_msg(C.warn(note))
            if config['dumps']:
                dump_files = [d['file'] for d in config['dumps'] if d['file']]
                progress_msg(f"Dump files: {', '.join(dump_files)}")
            output_files = []
            if config['write_data']:
                output_files.append(f"data: {config['write_data']}")
            if config['write_restart']:
                output_files.append(f"restart: {config['write_restart']}")
            if config['log_file']:
                output_files.append(f"log: {config['log_file']}")
            if output_files:
                progress_msg(f"Output: {', '.join(output_files)}")

            self._apply_input_config()

        elif ftype == 'manifest':
            manifest = parse_run_manifest(fpath)
            self.state.run_manifest = manifest
            self.state.manifest_path = manifest['path']
            self.state._validate_species(self.state.atom_types, allow_pending=True)
            self._invalidate_metadata()
            progress_msg(f"Loaded species manifest: {self.state.manifest_path}")

        else:
            raise ValueError(
                f"Unknown file type: {ftype}. Use dump|log|data|input|manifest."
            )

        self._warn_type_mass_mismatch()

        self._suggest_output_dir(fpath)

    def _warn_type_mass_mismatch(self):
        state = self.state
        found = state.type_mass_mismatches()
        keys = frozenset(key for key, _message in found)
        for key, message in found:
            if key not in state._mass_mismatch_seen:
                warnings.warn(message, RuntimeWarning, stacklevel=3)
                print(C.warn(f'  {message}'))
        state._mass_mismatch_seen = keys

    def complete_load(self, text, line, begidx, endidx):
        tokens = line.split()
        if len(tokens) == 1 or (len(tokens) == 2 and not text):
            return ['dump ', 'log ', 'data ', 'input ', 'manifest ']
        if len(tokens) == 2:
            return [
                t + ' '
                for t in ['dump', 'log', 'data', 'input', 'manifest']
                if t.startswith(text)
            ]
        if len(tokens) >= 3:
            return self._complete_path(text)
        return []

    def do_unload(self, arg):
        if arg.strip().lower() == 'all':
            for source in ('dump', 'log', 'data', 'input', 'manifest'):
                self.do_unload(source)
            self.state.manual_overrides = {}
            self._publish_metadata()
            return
        s = self.state
        original = dict(s.__dict__)
        s.ff_info = dict(s.ff_info, atom_types=dict(s.atom_types))
        s.cache = dict(s.cache)
        s.species_sources = {
            key: dict(value) for key, value in s.species_sources.items()
        }
        s._metadata_transaction = True
        try:
            self._unload_source(arg)
            if (
                original['_species_override'] is not None
                and s._species_override is None
            ):
                warnings.warn(
                    'Manual species override cleared by typed source unload; '
                    'restored automatic source metadata',
                    RuntimeWarning,
                    stacklevel=2,
                )
            if original['manual_overrides'] and not s.manual_overrides:
                warnings.warn(
                    f"Manual overrides {sorted(original['manual_overrides'])} cleared by "
                    'typed source unload; restored resolved source metadata',
                    RuntimeWarning,
                    stacklevel=2,
                )
            if isinstance(s.dump_frames, LazyFrames):
                s.dump_frames.set_transform(s.dump_frames._store.transform)
        except Exception:
            s.__dict__.clear()
            s.__dict__.update(original)
            raise
        finally:
            s._metadata_transaction = original['_metadata_transaction']

    def _unload_source(self, arg):
        ftype = arg.strip().lower()
        if ftype in ('dump', 'data', 'input'):
            self.state._species_override = None
            self._expire_manual_overrides()
        if ftype == 'dump':
            self.state.dump_path = None
            self.state.dump_frames = None
            self.state.dump_columns = None
            self.state.dump_col_idx = None
            self.state._dump_ff_info = None
            self.state._dump_units = None
            self.state._dump_type_ids = frozenset()
            self.state.species_sources = {
                key: value
                for key, value in self.state.species_sources.items()
                if key != 'dump'
            }
            self.state.ff_info = {
                'forcefield': 'unknown',
                'unit_system': 'metal',
                'dt_fs': 1.0,
                'has_charge': False,
                'has_velocity': False,
                'has_element': False,
                'atom_types': {},
            }
            self.state.clear_cache()
            self.state.surface_z = None
            self.state.surface_z_manual = False
            self.state.z_focus = None
            self._publish_metadata()
            if self.state.input_config:
                self._apply_input_config()
            else:
                self.state.refresh_species()
            progress_msg("Dump data unloaded.")
        elif ftype == 'log':
            self.state.log_path = None
            self.state.log_data = None
            self._publish_metadata()
            self.state.clear_cache()
            progress_msg("Log data unloaded.")
        elif ftype == 'data':
            self.state.data_path = None
            self.state.data_atoms = None
            self.state.data_box = None
            self.state.data_cell = None
            self.state.data_masses = None
            self.state._mass_mismatch_seen = frozenset()
            self.state.total_mass_amu = None
            self.state.species_sources = {
                key: value
                for key, value in self.state.species_sources.items()
                if key != 'data'
            }
            self._publish_metadata()
            self.state.refresh_species()
            self._invalidate_metadata()
            progress_msg("Data file unloaded.")
        elif ftype == 'input':
            self.state.input_path = None
            self.state.input_config = None
            s = self.state
            s.species_sources = {
                key: value for key, value in s.species_sources.items() if key != 'input'
            }
            s.ff_info = dict(s._dump_ff_info or SessionState().ff_info)
            self._publish_metadata()
            s.refresh_species()
            self._invalidate_metadata()
            progress_msg("Input file unloaded.")
        elif ftype == 'manifest':
            self.state.run_manifest = None
            self.state.manifest_path = None
            self._invalidate_metadata()
            progress_msg("Species manifest unloaded.")
        else:
            raise ValueError('Usage: unload dump|log|data|input|manifest|all')

    def complete_unload(self, text, line, begidx, endidx):
        return [
            t
            for t in ['dump', 'log', 'data', 'input', 'manifest', 'all']
            if t.startswith(text)
        ]

    def do_info(self, arg):
        s = self.state
        md = s.run_metadata
        ff_status = (
            'manual'
            if 'forcefield' in s.manual_overrides
            else (md.ff_family.status if md is not None else 'unresolved')
        )
        dt_status = (
            'manual'
            if 'dt' in s.manual_overrides
            else (md.dt_fs.status if md is not None else 'unresolved')
        )
        dt_value = s.dt_fs_or_none
        pairs = [
            ('Force Field', f"{s.ff.upper()} ({ff_status})"),
            ('Units', s.ff_info['unit_system'] or 'unresolved'),
            (
                'Timestep',
                'unresolved' if dt_value is None else f"{dt_value} fs ({dt_status})",
            ),
        ]
        for index, line in enumerate(s.describe_metadata()):
            pairs.append(('Run metadata' if index == 0 else '', line))

        if s.dump_path:
            pairs.append(('Dump', os.path.basename(s.dump_path)))
            pairs.append(('  Frames', str(len(s.dump_frames))))
            pairs.append(('  Atoms', str(s.dump_frames[0]['natoms'])))
            pairs.append(('  Columns', ', '.join(s.dump_columns)))
            type_str = ', '.join(f"{v}({k})" for k, v in s.atom_types.items())
            pairs.append(('  Types', type_str))
        else:
            pairs.append(('Dump', C.dim('not loaded')))

        if s.log_path:
            pairs.append(('Log', os.path.basename(s.log_path)))
            pairs.append(('  Data points', str(len(s.log_data.get('step', [])))))
        else:
            pairs.append(('Log', C.dim('not loaded')))

        if s.data_path:
            pairs.append(('Data', os.path.basename(s.data_path)))
            pairs.append(('  Atoms', str(len(s.data_atoms))))
        else:
            pairs.append(('Data', C.dim('not loaded')))

        if s.input_path:
            pairs.append(('Input', os.path.basename(s.input_path)))
            ic = s.input_config
            if ic:
                pairs.append(('  Boundary', ' '.join(ic.get('boundary', []))))
                pairs.append(('  Reaction', ic.get('reaction_type', 'unknown')))
                if ic['element_map']:
                    tm = ', '.join(
                        f"{k}:{v}" for k, v in sorted(ic['element_map'].items())
                    )
                    pairs.append(('  Type map', tm))
        else:
            pairs.append(('Input', C.dim('not loaded')))

        pairs.append(('Manifest', s.manifest_path or C.dim('not loaded')))
        cell = s.dump_frames[0].get('cell') if s.dump_frames else s.data_cell
        if cell is not None:
            pairs.append(
                (
                    'Cell kind',
                    'orthogonal' if cell.is_orthogonal else 'restricted triclinic',
                )
            )
            pairs.append(('Physical bounds', str(cell.bounds.tolist())))
            pairs.append(('Tilt (xy,xz,yz)', str(cell.tilt)))
            pairs.append(
                ('Cell PBC', str(cell.pbc) if cell.pbc is not None else 'unresolved')
            )

        pairs.append(
            (
                'Surface z',
                f"{s.surface_z:.1f} A" if s.surface_z is not None else C.dim('not set'),
            )
        )
        pairs.append(('Normalize', C.ok('ON') if s.normalize else C.dim('OFF')))
        zf = s.z_focus
        pairs.append(
            ('z_focus', f"[{zf[0]:.1f}, {zf[1]:.1f}] A" if zf else C.dim('full range'))
        )
        pairs.append(('Pressure unit', s.pressure_unit.upper()))
        pairs.append(
            (
                'Total mass',
                f"{s.total_mass_amu:.2f} amu" if s.total_mass_amu else C.dim('not set'),
            )
        )
        pairs.append(('Output dir', s.output_dir))
        pairs.append(('DPI', str(s.dpi)))
        pairs.append(('Theme', s.theme))
        pairs.append(('Save format', s.save_format.upper()))
        fig_info = f"lw={s.linewidth}, ms={s.marker_size}, font={s.font_size}, "
        fig_info += f"grid={'ON' if s.grid else 'OFF'}({s.grid_alpha}), "
        if s.figsize_override:
            fig_info += f"fig={s.figsize_override[0]:.2f}x{s.figsize_override[1]:.2f} (override)"
        else:
            fig_info += f"fig={s.fig_width}x{s.fig_height} (per-function)"
        pairs.append(('Plot style', fig_info))

        print_kv(pairs, 'Session Info')

    def do_show(self, arg):
        parts = arg.strip().split()
        if not parts:
            print("  Usage: show thermo|columns|types|frames|box|composition|stages")
            return

        what = parts[0].lower()
        s = self.state

        if what == 'thermo':
            if not self._require_log():
                return
            from lammpkeeper.application import summarize_thermo

            summary = summarize_thermo(s.log_data)
            headers = ['Column', 'Min', 'Max', 'Mean', 'Std']
            rows = []
            for key, stats in summary['statistics'].items():
                rows.append(
                    [key]
                    + [f'{stats[name]:.4g}' for name in ('min', 'max', 'mean', 'std')]
                )
            print_table(headers, rows, 'Thermo Summary')

        elif what == 'columns':
            if not self._require_dump():
                return
            print(f"  Dump columns: {C.info(', '.join(s.dump_columns))}")

        elif what == 'types':
            if not s.atom_types:
                print("  No type information available.")
                return
            headers = ['Type ID', 'Name']
            rows = [[str(k), str(v)] for k, v in s.atom_types.items()]
            print_table(headers, rows, 'Atom Types')

        elif what == 'frames':
            if not self._require_dump():
                return
            first = s.dump_frames[0]
            last = s.dump_frames[-1]
            print_kv(
                [
                    ('Total frames', str(len(s.dump_frames))),
                    ('First timestep', str(first['timestep'])),
                    ('Last timestep', str(last['timestep'])),
                    ('Atoms per frame', str(first['natoms'])),
                ],
                'Frame Info',
            )

        elif what == 'box':
            if s.dump_frames:
                frame = s.dump_frames[0]
                box, cell = frame['box'], frame.get('cell')
            elif s.data_cell is not None:
                cell = s.data_cell
                box = cell.bounds
            else:
                if not self._require_dump():
                    return
                frame = s.dump_frames[0]
                box, cell = frame['box'], frame.get('cell')
            L = box[:, 1] - box[:, 0]
            print_kv(
                [
                    (
                        'Kind',
                        'restricted triclinic'
                        if cell is not None and not cell.is_orthogonal
                        else 'orthogonal',
                    ),
                    ('Bounds', 'physical lo/hi (not enclosing AABB)'),
                    (
                        'Tilt (xy,xz,yz)',
                        str(cell.tilt) if cell is not None else '(0, 0, 0)',
                    ),
                    (
                        'PBC',
                        str(cell.pbc)
                        if cell is not None and cell.pbc is not None
                        else 'unresolved',
                    ),
                    ('x', f"{box[0][0]:.4f} to {box[0][1]:.4f}  (L={L[0]:.4f} A)"),
                    ('y', f"{box[1][0]:.4f} to {box[1][1]:.4f}  (L={L[1]:.4f} A)"),
                    ('z', f"{box[2][0]:.4f} to {box[2][1]:.4f}  (L={L[2]:.4f} A)"),
                    (
                        'Volume',
                        f"{cell.volume if cell is not None else L[0] * L[1] * L[2]:.1f} A^3",
                    ),
                ],
                'Simulation Box',
            )

        elif what == 'composition':
            if not self._require_dump():
                return
            frame_idx = int(parts[1]) if len(parts) > 1 else -1
            fr = s.dump_frames[frame_idx]
            types = fr['atoms'][:, s.dump_col_idx['type']].astype(int)
            unique, counts = np.unique(types, return_counts=True)
            headers = ['Type', 'Name', 'Count', 'Fraction']
            rows = []
            total = len(types)
            for t, c in zip(unique, counts):
                name = s.atom_types.get(int(t), f'Type {t}')
                rows.append([str(int(t)), str(name), str(c), f'{c / total * 100:.1f}%'])
            rows.append(['', 'Total', str(total), '100%'])
            label = f'Composition (frame {frame_idx})'
            print_table(headers, rows, label)

        elif what == 'stages':
            if not self._require_log():
                return
            st = s.log_data.get('stage_times', {})
            if not st:
                print("  No stage information detected.")
                return
            headers = ['Stage', 'Wall Time (s)', 'Wall Time (hr)', 'Fraction']
            total = sum(st.values())
            rows = []
            for stage, t in st.items():
                rows.append(
                    [stage, f'{t:.1f}', f'{t / 3600:.2f}', f'{t / total * 100:.1f}%']
                )
            rows.append(['Total', f'{total:.1f}', f'{total / 3600:.2f}', '100%'])
            print_table(headers, rows, 'Stage Performance')
        else:
            print(
                f"  Unknown: '{what}'. Options: thermo|columns|types|frames|box|composition|stages"
            )

    def complete_show(self, text, line, begidx, endidx):
        opts = ['thermo', 'columns', 'types', 'frames', 'box', 'composition', 'stages']
        return [o for o in opts if o.startswith(text)]

    def _set_manual_dt(self, value):
        s = self.state
        evidence, _ = s.effective_metadata(with_overrides=False)
        if evidence.units.value not in (None, 'metal', 'real'):
            raise ValueError(
                f"set dt cannot create a conversion for units "
                f"{evidence.units.value!r}; only metal and real are supported"
            )
        if evidence.dt_fs.value is not None:
            text = f"{evidence.dt_fs.value!r} fs [{evidence.dt_fs.status}]"
            if not np.isclose(value, evidence.dt_fs.value):
                warnings.warn(
                    f"Manual dt {value!r} fs differs from resolved evidence {text}",
                    RuntimeWarning,
                    stacklevel=3,
                )
        else:
            text = f"unresolved ({evidence.dt_fs.note})"
        previous = s.manual_overrides
        previous_published = {
            k: s.ff_info[k] for k in ('forcefield', 'unit_system', 'dt_fs')
        }
        previous_metadata = s.run_metadata
        s.manual_overrides = dict(previous, dt={'value': value, 'evidence': text})
        try:
            self._publish_metadata()
        except Exception:
            s.manual_overrides = previous
            s.ff_info.update(previous_published)
            s.run_metadata = previous_metadata
            raise
        s.clear_cache()
        progress_msg(f"Timestep: {s.dt_fs} fs [manual]")

    def _set_manual_forcefield(self, family):
        s = self.state
        evidence, _ = s.effective_metadata(with_overrides=False)
        text = f"{evidence.ff_family.value!r} [{evidence.ff_family.status}]"
        previous = s.manual_overrides
        previous_types = s.ff_info['atom_types']
        previous_published = {
            k: s.ff_info[k] for k in ('forcefield', 'unit_system', 'dt_fs')
        }
        previous_metadata = s.run_metadata
        s.manual_overrides = dict(
            previous, forcefield={'value': family, 'evidence': text}
        )
        try:
            previous_family = s.ff
            self._publish_metadata()
            s._validate_species(s.atom_types, allow_pending=True)
            if 'generic' in (family, previous_family):
                s.refresh_species()
        except Exception:
            s.manual_overrides = previous
            s.ff_info.update(previous_published)
            s.ff_info['atom_types'] = previous_types
            s.run_metadata = previous_metadata
            raise
        if evidence.ff_family.value is not None and evidence.ff_family.value != family:
            warnings.warn(
                f"Manual force field {family!r} differs from resolved evidence {text}",
                RuntimeWarning,
                stacklevel=3,
            )
        self._invalidate_metadata()
        progress_msg(f"Force field: {family.upper()} [manual]")

    def do_set(self, arg):
        parts = shlex.split(arg)
        if len(parts) < 2:
            print("  Usage: set <key> <value>")
            print("  Keys: output, surface_z, dt, forcefield, types, dpi, normalize,")
            print(
                "        z_focus, linewidth, markersize, fontsize, grid, grid_alpha, figsize"
            )
            raise ValueError('set requires a setting and value')

        key = parts[0].lower()
        val = parts[1]
        s = self.state
        if key not in ('types', 'z_focus', 'figsize') and len(parts) != 2:
            raise ValueError(
                f'Setting {key!r} requires one value; quote paths containing spaces'
            )

        if key == 'output':
            s.output_dir = val
            progress_msg(f"Output directory: {val}")
        elif key == 'surface_z':
            s.surface_z = self._finite_value('surface_z', val)
            s.surface_z_manual = True
            s.clear_cache()
            progress_msg(f"Surface z: {s.surface_z} A")
        elif key == 'dt':
            self._set_manual_dt(self._finite_value('dt', val, positive=True))
        elif key == 'forcefield':
            valid = ['reaxff', 'ace', 'hdnnp', 'generic']
            if val.lower() in valid:
                self._set_manual_forcefield(val.lower())
            else:
                raise ValueError(
                    f"Invalid force field. Choose from: {', '.join(valid)}"
                )
        elif key == 'types':
            type_map = {}
            for pair in parts[1:]:
                if '=' not in pair:
                    raise ValueError('Type mapping requires TYPE=LABEL entries')
                k, v = pair.split('=', 1)
                type_id = int(k)
                if type_id in type_map:
                    raise ValueError(f'Duplicate type mapping for {type_id}')
                type_map[type_id] = v
            species_type_sets(type_map, ff=s.ff)
            s._validate_species(type_map, allow_pending=True, declared=True)
            raw = s._combined_species()
            changed = {
                tid: (label, type_map.get(tid))
                for tid, label in raw.items()
                if type_map.get(tid) != label
            }
            if changed:
                warnings.warn(
                    f'Manual analysis species override differs from raw source '
                    f'metadata: {changed}',
                    RuntimeWarning,
                    stacklevel=2,
                )
            s.ff_info['atom_types'] = type_map
            s._species_override = dict(type_map)
            self._invalidate_metadata()
            progress_msg(f"Types: {type_map}")
        elif key == 'dpi':
            s.dpi = self._positive_int('dpi', val)
            s.apply_plot_style()
            progress_msg(f"DPI: {s.dpi}")
        elif key == 'normalize':
            if val.lower() in ('on', 'true', '1', 'yes'):
                s.normalize = True
                progress_msg("Normalize: ON (plots show ratios/fractions)")
            elif val.lower() in ('off', 'false', '0', 'no'):
                s.normalize = False
                progress_msg("Normalize: OFF (plots show raw counts)")
            else:
                raise ValueError('Usage: set normalize on|off')
        elif key == 'z_focus':
            if val.lower() in ('auto', 'off', 'none', 'reset') and len(parts) != 2:
                raise ValueError('Usage: set z_focus auto | off | <zlo> <zhi>')
            if val.lower() == 'auto':
                zf = s.compute_z_focus()
                if zf:
                    s.z_focus = zf
                    progress_msg(f"z_focus auto-computed: [{zf[0]:.1f}, {zf[1]:.1f}] A")
                else:
                    print(C.warn("  Cannot auto-compute z_focus. Load dump first."))
            elif val.lower() in ('off', 'none', 'reset'):
                s.z_focus = None
                progress_msg("z_focus: OFF (full z-range)")
            elif len(parts) == 3:
                lo = self._finite_value('z_focus lo', parts[1])
                hi = self._finite_value('z_focus hi', parts[2])
                if not lo < hi:
                    raise ValueError(
                        f'z_focus requires lo < hi, got {parts[1]!r} {parts[2]!r}'
                    )
                s.z_focus = (lo, hi)
                progress_msg(f"z_focus: [{s.z_focus[0]:.1f}, {s.z_focus[1]:.1f}] A")
            else:
                raise ValueError('Usage: set z_focus auto | off | <zlo> <zhi>')
        elif key == 'linewidth' or key == 'lw':
            s.linewidth = self._finite_value('linewidth', val, positive=True)
            s.apply_plot_style()
            progress_msg(f"Line width: {s.linewidth}")
        elif key == 'markersize' or key == 'ms':
            s.marker_size = self._finite_value('markersize', val, positive=True)
            s.apply_plot_style()
            progress_msg(f"Marker size: {s.marker_size}")
        elif key == 'fontsize' or key == 'fs':
            s.font_size = self._positive_int('fontsize', val)
            s.apply_plot_style()
            progress_msg(f"Font size: {s.font_size}")
        elif key == 'grid':
            if val.lower() in ('on', 'true', '1', 'yes'):
                s.grid = True
                s.apply_plot_style()
                progress_msg("Grid: ON")
            elif val.lower() in ('off', 'false', '0', 'no'):
                s.grid = False
                s.apply_plot_style()
                progress_msg("Grid: OFF")
            else:
                raise ValueError('Usage: set grid on|off')
        elif key == 'grid_alpha':
            alpha = self._finite_value('grid_alpha', val)
            if not 0.0 <= alpha <= 1.0:
                raise ValueError(f'grid_alpha must be within [0, 1], got {val!r}')
            s.grid_alpha = alpha
            s.apply_plot_style()
            progress_msg(f"Grid alpha: {s.grid_alpha}")
        elif key == 'figsize':
            presets = {
                'slide16x9': (10, 5.6),
                'slide4x3': (8, 6),
                'a4': (11.7, 8.3),
                'single_col': (8.3 / CM_PER_INCH, 6.0 / CM_PER_INCH),
                'double_col': (
                    17.1 / CM_PER_INCH,
                    8.0 / CM_PER_INCH,
                ),
                '1.5col': (12.0 / CM_PER_INCH, 7.0 / CM_PER_INCH),
                'reset': None,
                'none': None,
            }
            if val.lower() in presets:
                s.figsize_override = presets[val.lower()]
                if s.figsize_override:
                    s.fig_width, s.fig_height = s.figsize_override
                    progress_msg(
                        f"Figure size preset '{val}': "
                        f"{s.fig_width:.2f} x {s.fig_height:.2f} inches "
                        f"({s.fig_width * CM_PER_INCH:.1f} x {s.fig_height * CM_PER_INCH:.1f} cm)"
                    )
                else:
                    s.figsize_override = None
                    progress_msg(
                        "Figure size override: OFF (using per-function defaults)"
                    )
            elif len(parts) == 3:
                width = self._finite_value('figsize width', parts[1], positive=True)
                height = self._finite_value('figsize height', parts[2], positive=True)
                s.fig_width, s.fig_height = width, height
                s.figsize_override = (s.fig_width, s.fig_height)
                progress_msg(f"Figure size: {s.fig_width} x {s.fig_height} inches")
            else:
                raise ValueError(
                    'Usage: set figsize <W> <H> | single_col | double_col | '
                    '1.5col | slide16x9 | slide4x3 | a4 | reset'
                )
        elif key == 'pressure_unit' or key == 'press_unit':
            if val.lower() in ('gpa', 'giga'):
                s.pressure_unit = 'gpa'
                progress_msg("Pressure unit: GPa")
            elif val.lower() in ('bar', 'default'):
                s.pressure_unit = 'bar'
                progress_msg("Pressure unit: bar")
            else:
                raise ValueError('Usage: set pressure_unit bar|gpa')
        elif key == 'mass':
            s.total_mass_amu = self._finite_value('mass', val, positive=True)
            progress_msg(f"Total mass: {s.total_mass_amu:.2f} amu (manual override)")
        elif key == 'theme':
            valid_themes = ['default', 'publication', 'presentation']
            if val.lower() in valid_themes:
                s.theme = val.lower()
                if s.theme == 'publication':
                    s.grid = False
                    s.font_size = 10
                    s.linewidth = 1.2
                    s.marker_size = 4
                    s.dpi = 300
                    s.save_format = 'pdf'
                elif s.theme == 'presentation':
                    s.grid = True
                    s.font_size = 14
                    s.linewidth = 2.0
                    s.marker_size = 6
                    s.dpi = 200
                else:
                    s.grid = True
                    s.font_size = 11
                    s.linewidth = 1.5
                    s.marker_size = 3
                    s.dpi = 150
                    s.save_format = 'png'
                s.apply_plot_style()
                progress_msg(
                    f"Theme: {s.theme} (grid={'on' if s.grid else 'off'}, "
                    f"dpi={s.dpi}, format={s.save_format})"
                )
            else:
                raise ValueError(f"Usage: set theme {' | '.join(valid_themes)}")
        elif key == 'save_format' or key == 'format':
            valid_fmts = ['png', 'pdf', 'svg', 'both']
            if val.lower() in valid_fmts:
                s.save_format = val.lower()
                progress_msg(
                    f"Save format: {s.save_format}"
                    + (" (PNG + PDF + SVG)" if s.save_format == 'both' else "")
                )
            else:
                raise ValueError(f"Usage: set save_format {' | '.join(valid_fmts)}")
        else:
            raise ValueError(f'Unknown setting: {key}')

    def complete_set(self, text, line, begidx, endidx):
        opts = [
            'output',
            'surface_z',
            'dt',
            'forcefield',
            'types',
            'dpi',
            'normalize',
            'z_focus',
            'pressure_unit',
            'mass',
            'linewidth',
            'markersize',
            'fontsize',
            'grid',
            'grid_alpha',
            'figsize',
            'theme',
            'save_format',
        ]
        return [o for o in opts if o.startswith(text)]

    def _get_available_analyses(self):
        s = self.state
        available = []

        if s.dump_frames:
            if s.has_charge:
                available.append(('charge', 'Fe charge evolution (ReaxFF)'))
                available.append(
                    ('charge_z', 'z-direction charge distribution (ReaxFF)')
                )
                available.append(('or', 'Fe oxidation rate (ReaxFF)'))
            available.append(('rdf', 'Radial distribution function'))
            available.append(('oar', 'Oxygen absorption rate'))
            available.append(('penetration', 'O penetration depth'))
            available.append(('penetration_trend', 'Smoothed O penetration trends'))
            available.append(('density', 'z-direction density profile'))
            available.append(('dissociation', 'O2 dissociation tracking'))
            if s.ff == 'ace':
                available.append(('spin', 'Magnetic spin evolution (ACE)'))
            available.append(('msd', 'Mean square displacement'))
        else:
            available.append(('rdf', 'Radial distribution function'))
            available.append(('penetration', 'O penetration depth'))
            available.append(('density', 'z-direction density profile'))
            available.append(('dissociation', 'O2 dissociation tracking'))
            available.append(('msd', 'Mean square displacement'))

        available.append(('performance', 'Stage-wise wall time'))

        available.append(('structure', 'Final structure z-profile'))

        available.append(('all', 'Run ALL applicable analyses'))
        return available

    def do_analyze(self, arg):
        parts = shlex.split(arg) if arg.strip() else []

        if not parts:
            available = self._get_available_analyses()
            print(f"\n  {C.bold('Available analyses:')}")
            for i, (name, desc) in enumerate(available, 1):
                cached = ''
                if name in self.state.cache or any(
                    k.startswith(f'{name}_') for k in self.state.cache
                ):
                    cached = f" {C.ok('[cached]')}"
                print(
                    f"  {C.CYAN}{i:>3}.{C.RESET} {name:<15} {C.DIM}{desc}{C.RESET}{cached}"
                )
            print()

            choice = self._ask("Enter analysis name or number (or 'all')")
            if choice is None:
                return

            choice = choice.strip()
            if choice.isdigit():
                idx = int(choice) - 1
                if 0 <= idx < len(available):
                    what = available[idx][0]
                    parts = [what]
                else:
                    print(C.err(f"  Invalid number. Choose 1-{len(available)}."))
                    return
            else:
                parts = shlex.split(choice)

        what = parts[0].lower()
        s = self.state

        if what == 'all':
            if len(parts) != 1:
                raise ValueError('analyze all does not accept options')
            self._analyze_all()
            return

        analyzers = {
            'charge': self._analyze_charge,
            'charge_z': self._analyze_charge_z,
            'rdf': self._analyze_rdf,
            'oar': self._analyze_oar,
            'or': self._analyze_or,
            'penetration': self._analyze_penetration,
            'density': self._analyze_density,
            'dissociation': self._analyze_dissociation,
            'penetration_trend': self._analyze_penetration_trend,
            'spin': self._analyze_spin,
            'msd': self._analyze_msd,
            'performance': self._analyze_performance,
            'structure': self._analyze_structure,
        }

        if what in analyzers:
            if what in (
                'charge_z',
                'oar',
                'penetration',
                'penetration_trend',
                'density',
                'dissociation',
                'structure',
            ):
                self._guard_geometry(what, what, include_data=what == 'structure')
            if len(parts) > 1 and what not in ('rdf', 'msd', 'density', 'charge_z'):
                raise ValueError(f'Analysis {what!r} does not accept options')
            if what == 'structure' and s.data_atoms is None and not s.dump_frames:
                raise ValueError('No data file or dump loaded')
            if what == 'charge_z' and len(parts) > 2:
                raise ValueError('charge_z accepts one frame index')
            analyzer = analyzers[what]
            if what in ('rdf', 'msd', 'density', 'charge_z'):
                analyzer(parts[1:], _batch=self._no_prompt)
            else:
                analyzer(parts[1:])
        else:
            raise ValueError(f"Unknown analysis: '{what}'")

    def _analyze_all(self):
        self._guard_geometry('analyze all', 'all', include_data=True)
        s = self.state

        if (
            s.dump_frames is None
            and s.log_data is None
            and (s.data_atoms is None or len(s.data_atoms) == 0)
        ):
            print(C.warn("  No data loaded. Load at least one file first."))
            if not self._require_dump():
                return

        print(f"\n  {C.bold('Running all applicable analyses...')}\n")

        shared = (
            bool(s.dump_frames)
            and not s.dump_frames.fits_in_cache
            and s.surface_z is not None
        )

        if s.dump_frames:
            jobs = []
            if s.has_charge:
                jobs.append(lambda: self._analyze_charge([]))
                jobs.append(lambda: self._analyze_charge_z([], _batch=True))
                jobs.append(lambda: self._analyze_or([]))
            jobs.append(lambda: self._analyze_rdf([], _batch=True))
            if shared:
                jobs += self._dump_jobs_after_rdf(split_density=True)
                self._run_jobs_shared(jobs)
            else:
                for job in jobs:
                    job()
                for job in self._dump_jobs_after_rdf(split_density=False):
                    job()

        if s.log_data:
            self._analyze_performance([])

        if s.data_atoms is not None and len(s.data_atoms) > 0:
            self._analyze_structure([])

        print(f"\n  {C.ok('All analyses complete.')}")
        print(f"  Cached results: {', '.join(s.cache.keys())}")
        print("  Use 'plot <name>' or 'plot all' to generate figures.")

    def _dump_jobs_after_rdf(self, split_density):
        s = self.state
        jobs = []
        if s.surface_z is None:
            s._guess_surface_z()
            if s.surface_z is not None:
                progress_msg(f"Auto-detected surface z: {s.surface_z:.1f} A")
        if s.surface_z is not None:
            jobs.append(lambda: self._analyze_oar([]))
            jobs.append(lambda: self._analyze_penetration([]))
            jobs.append(lambda: self._analyze_penetration_trend([]))
        else:
            jobs.append(
                lambda: print(
                    C.warn(
                        "  Skipping OAR/penetration (surface_z unknown). "
                        "Use 'set surface_z <value>' to enable."
                    )
                )
            )
        if split_density:
            jobs.append(lambda: self._density_one(None, 'all'))
            for name, type_id in self._density_species().items():
                jobs.append(lambda n=name, t=type_id: self._density_one(t, n))
        else:
            jobs.append(lambda: self._analyze_density([], _batch=True))
        jobs.append(lambda: self._analyze_dissociation([]))
        if s.ff == 'ace':
            mismatch = self._spin_channel_mismatch()
            if mismatch:
                jobs.append(lambda m=mismatch: print(C.warn(f"  Skipping spin: {m}")))
            else:
                jobs.append(lambda: self._analyze_spin([]))
        jobs.append(lambda: self._analyze_msd([], _batch=True))
        return jobs

    def _run_jobs_shared(self, jobs):
        frames = self.state.dump_frames
        progress_msg(
            f"Trajectory exceeds the {frames.cache_bytes / 1024**2:.0f} MB frame "
            f"cache: running {len(jobs)} analyses over one shared read..."
        )
        outputs = [io.StringIO() for _ in jobs]
        errors = [None] * len(jobs)
        proxy = _PerThreadStdout(sys.stdout)

        def run(i, job):
            proxy.redirect(outputs[i])
            try:
                job()
            except Exception:
                errors[i] = traceback.format_exc()

        saved = sys.stdout
        sys.stdout = proxy
        try:
            with frames.shared_pass() as shared:
                threads = [
                    threading.Thread(target=run, args=(i, job), daemon=True)
                    for i, job in enumerate(jobs)
                ]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
        finally:
            sys.stdout = saved
        for out, err in zip(outputs, errors):
            sys.stdout.write(out.getvalue())
            if err:
                print(C.err(f"  Analysis failed: {err.strip().splitlines()[-1]}"))
        if any(errors):
            self.state.clear_cache()
            raise RuntimeError(
                f'{sum(err is not None for err in errors)} shared analysis job(s) failed'
            )
        progress_msg(
            f"Shared read parsed {shared.frames_parsed} of {len(frames)} frames once "
            f"for all analyses"
        )

    def _density_species(self):
        return self.state.species_map.type_sets()

    def _density_one(self, species_type, species_name):
        self._guard_geometry('Density profile', 'density')
        s = self.state
        progress_msg(f"Computing density profile (species: {species_name})...")
        s.cache[f'density_{species_name}'] = compute_density_profile(
            s.dump_frames,
            s.dump_col_idx,
            species_type=species_type,
            species_name=species_name,
        )

    def _annotate_time_basis(self, result):
        if not isinstance(result, dict) or not result:
            return result
        basis = self.state.time_basis()
        result['time_basis'] = basis
        if basis['source'] == 'guessed':
            print(
                C.warn(
                    f"  Time axis uses a guessed dt_fs = {basis['dt_fs']:g} fs "
                    f"({basis['note']}); times and rates scale with it. Load an input "
                    "with units and timestep, or use 'set dt <fs>' to supply the real timestep."
                )
            )
        return result

    def _analyze_charge(self, opts):
        self.state.cache.pop('charge', None)
        if not self._require_dump() or not self._require_charge():
            return
        s = self.state
        progress_msg("Computing charge evolution...")
        result = analyze_charge_evolution(
            s.dump_frames,
            s.dump_col_idx,
            dt_fs=s.dt_fs,
            q_thr=s.q_threshold,
            fe_type=s._guess_fe_types(),
        )
        s.cache['charge'] = self._annotate_time_basis(result)
        if result:
            progress_msg(f"Final avg Fe charge: {result['avg'][-1]:.4f} e")
            progress_msg(f"Oxidized Fe (q>{s.q_threshold}): {result['n_oxidized'][-1]}")
        print(C.ok("  Done. Use 'plot charge' to visualize."))

    def _analyze_charge_z(self, opts, _batch=False):
        self._guard_geometry('Charge z profile', 'charge_z')
        if not self._require_dump() or not self._require_charge():
            return
        s = self.state

        if opts:
            frame_idx = int(opts[0])
        elif _batch:
            frame_idx = -1
        else:
            n = len(s.dump_frames)
            ans = self._ask(f"Frame index (0 to {n - 1}, or -1 for last)", default='-1')
            if ans is None:
                return
            frame_idx = int(ans)

        self.state.cache.pop('charge_z', None)
        progress_msg(
            f"Computing z-direction charge distribution (frame {frame_idx})..."
        )
        result = analyze_charge_z(
            s.dump_frames[frame_idx],
            s.dump_col_idx,
            fe_type=s._guess_fe_types(),
            o_type=s._guess_o_type(),
        )
        s.cache['charge_z'] = result
        print(C.ok("  Done. Use 'plot charge_z' to visualize."))

    def _analyze_rdf(self, opts, _batch=False):
        if not self._require_dump():
            return
        s = self.state

        species = s.species_map
        species_names = sorted(species.type_sets())
        choices = ', '.join(species_names)

        pair_candidates = []
        frame_value = None
        option_error = None
        max_frames = 20
        i = 0
        while i < len(opts):
            o = opts[i]
            if o == '--frames':
                if frame_value is not None or i + 1 >= len(opts):
                    option_error = (
                        option_error or '--frames requires one positive integer value'
                    )
                if i + 1 >= len(opts):
                    i += 1
                else:
                    frame_value = opts[i + 1]
                    i += 2
            elif o.startswith('--'):
                option_error = option_error or f'Unknown RDF option {o!r}'
                i += 1
            else:
                pair_candidates.append(o)
                i += 1

        unique_pairs = list(dict.fromkeys(pair_candidates))
        if len(unique_pairs) > 1:
            raise ValueError(
                f'Ambiguous RDF pairs {unique_pairs!r}; specify one pair. '
                f'Valid species: {choices}'
            )
        pair_str = unique_pairs[0] if unique_pairs else None
        if len(pair_candidates) > 1:
            option_error = option_error or 'Specify the RDF pair only once'

        if pair_str is None and not _batch and option_error is None:
            print(f"  Available species: {', '.join(species_names)}")
            common_pairs = []
            if len(species_names) >= 2:
                for i, a in enumerate(species_names):
                    for b in species_names[i:]:
                        common_pairs.append(f"{a}-{b}")
            if common_pairs:
                print(f"  Suggested pairs: {', '.join(common_pairs[:6])}")
            pair_str = self._ask("Enter atom pair (e.g., Fe-O)", default='Fe-O')
            if pair_str is None:
                return
        elif pair_str is None:
            pair_str = 'Fe-O'

        cache_key = f'rdf_{pair_str}'
        s.cache.pop(cache_key, None)
        if option_error:
            raise ValueError(f'{option_error}. Valid species: {choices}')
        if frame_value is not None:
            try:
                max_frames = int(frame_value)
            except (TypeError, ValueError):
                raise ValueError('--frames requires a positive integer') from None
            if max_frames <= 0:
                raise ValueError('--frames requires a positive integer')

        pair_parts = pair_str.split('-')
        if len(pair_parts) != 2 or not all(pair_parts):
            raise ValueError(
                f'Invalid RDF pair {pair_str!r}; use species-species. '
                f'Valid species: {choices}'
            )
        type_a = species.resolve(pair_parts[0])
        type_b = species.resolve(pair_parts[1])
        display_a = s.species_display_name(pair_parts[0])
        display_b = s.species_display_name(pair_parts[1])

        if not _batch and '--frames' not in ' '.join(opts) and not opts:
            n_total = len(s.dump_frames)
            frames_ans = self._ask(
                f"Number of frames to average (total: {n_total})",
                default=str(min(20, n_total)),
            )
            if frames_ans:
                try:
                    max_frames = int(frames_ans)
                except ValueError:
                    raise ValueError(
                        'RDF frame count must be a positive integer'
                    ) from None
                if max_frames <= 0:
                    raise ValueError('RDF frame count must be a positive integer')

        pbc, pbc_src = self._periodicity()
        z_pbc = pbc[2]

        progress_msg(
            f"Computing RDF {display_a}-{display_b} (last {max_frames} frames, "
            f"z_pbc={z_pbc} from {pbc_src})..."
        )
        result = compute_rdf(
            s.dump_frames,
            s.dump_col_idx,
            type_a=type_a,
            type_b=type_b,
            max_frames=max_frames,
            label_a=pair_parts[0],
            label_b=pair_parts[1],
            z_pbc=z_pbc,
            pbc=pbc,
        )
        result['label'] = pair_str
        result['display_label'] = f'{display_a}-{display_b}'
        s.cache[cache_key] = result

        if result['g'].max() > 0:
            peak_idx = np.argmax(result['g'])
            progress_msg(
                f"Peak at r = {result['r'][peak_idx]:.2f} A "
                f"(g = {result['g'][peak_idx]:.2f})"
            )
        print(C.ok(f"  Done. Use 'plot rdf {pair_str}' to visualize."))

    def _analyze_oar(self, opts):
        self._guard_geometry('OAR', 'oar')
        if not self._require_dump() or not self._require_surface_z():
            return
        s = self.state
        z_surf = s.surface_z

        o_type = s._guess_o_type()
        progress_msg(f"Computing OAR (surface z = {z_surf:.1f} A)...")
        result = compute_oar(
            s.dump_frames, s.dump_col_idx, z_surf=z_surf, dt_fs=s.dt_fs, o_type=o_type
        )
        s.cache['oar'] = self._annotate_time_basis(result)
        progress_msg(
            f"Final OAR: {result['oar'][-1]:.4f} ({result['n_absorbed'][-1]} O atoms absorbed)"
        )
        print(C.ok("  Done. Use 'plot oar' to visualize."))

    def _analyze_or(self, opts):
        self.state.cache.pop('or', None)
        if not self._require_dump() or not self._require_charge():
            return
        s = self.state
        progress_msg("Computing oxidation rate...")
        result = compute_or(
            s.dump_frames,
            s.dump_col_idx,
            dt_fs=s.dt_fs,
            q_thr=s.q_threshold,
            fe_type=s._guess_fe_types(),
        )
        s.cache['or'] = self._annotate_time_basis(result)
        if result:
            progress_msg(f"Final OR: {result['or'][-1]:.4f}")
        print(C.ok("  Done. Use 'plot or' to visualize."))

    def _analyze_penetration(self, opts):
        self._guard_geometry('Penetration', 'penetration')
        if not self._require_dump() or not self._require_surface_z():
            return
        s = self.state
        sz = s.surface_z

        o_type = s._guess_o_type()
        progress_msg(f"Computing O penetration (surface z = {sz:.1f} A)...")
        result = analyze_penetration(
            s.dump_frames, s.dump_col_idx, surface_z=sz, dt_fs=s.dt_fs, o_type=o_type
        )
        s.cache['penetration'] = self._annotate_time_basis(result)
        if len(result['o_min_z']) > 0:
            depth = sz - result['o_min_z'][-1]
            progress_msg(f"Max penetration depth: {depth:.2f} A")
            progress_msg(f"O atoms below surface: {result['n_adsorbed'][-1]}")
        print(C.ok("  Done. Use 'plot penetration' to visualize."))

    def _analyze_penetration_trend(self, opts):
        self._guard_geometry('Penetration trend', 'penetration_trend')
        if not self._require_dump() or not self._require_surface_z():
            return
        s = self.state
        sz = s.surface_z
        o_type = s._guess_o_type()
        progress_msg(f"Computing penetration trends (surface z = {sz:.1f} A)...")
        result = analyze_penetration_trend(
            s.dump_frames, s.dump_col_idx, surface_z=sz, dt_fs=s.dt_fs, o_type=o_type
        )
        s.cache['penetration_trend'] = self._annotate_time_basis(result)
        if result:
            progress_msg(
                f"Final adsorption ratio: {result['adsorption_ratio'][-1] * 100:.1f}%"
            )
            progress_msg(f"Smoothing window: {result['window']} frames")
        print(C.ok("  Done. Use 'plot penetration_trend' to visualize."))

    def _analyze_density(self, opts, _batch=False):
        if not self._require_dump():
            return
        s = self.state

        self._guard_geometry('Density profile', 'density')
        requested = [
            opts[i + 1]
            for i, o in enumerate(opts)
            if o == '--species'
            and i + 1 < len(opts)
            and not opts[i + 1].startswith('--')
        ]
        unique_species = list(dict.fromkeys(requested))
        if len(unique_species) > 1:
            raise ValueError(
                f'Ambiguous density species {unique_species!r}; specify one species'
            )
        species_name = unique_species[0] if unique_species else None
        if opts and (
            len(opts) != 2 or opts[0] != '--species' or opts[1].startswith('--')
        ):
            s.cache.pop(f'density_{species_name or "all"}', None)
            raise ValueError('Density selection requires --species NAME')

        inv = self._density_species()
        species_list = list(inv.keys())

        if species_name is None and not opts and not _batch:
            if species_list:
                print(f"  Available species: {', '.join(species_list)}")
            choice = self._ask(
                "Species to analyze (or 'all' for every species)", default='all'
            )
            if choice is None:
                return
            if choice.lower() != 'all':
                species_name = choice

        if species_name is not None and species_name.lower() == 'all':
            species_name = None

        if species_name is not None:
            s.cache.pop(f'density_{species_name}', None)
            species_type = s.species_map.resolve(species_name)
            progress_msg(f"Computing density profile (species: {species_name})...")
            result = compute_density_profile(
                s.dump_frames,
                s.dump_col_idx,
                species_type=species_type,
                species_name=species_name,
            )
            s.cache[f'density_{species_name}'] = result
        else:
            progress_msg("Computing density profiles for each species...")
            result = compute_density_profile(
                s.dump_frames, s.dump_col_idx, species_type=None, species_name='all'
            )
            s.cache['density_all'] = result
            for name, type_id in inv.items():
                progress_msg(f"  Species: {name} (type {type_id})...")
                r = compute_density_profile(
                    s.dump_frames,
                    s.dump_col_idx,
                    species_type=type_id,
                    species_name=name,
                )
                s.cache[f'density_{name}'] = r

        print(C.ok("  Done. Use 'plot density' to visualize."))

    def _analyze_dissociation(self, opts):
        self._guard_geometry('O2 dissociation', 'dissociation')
        if not self._require_dump():
            return
        s = self.state
        s.cache.pop('dissociation', None)
        o_type = s._guess_o_type()
        pbc, pbc_src = self._periodicity()
        progress_msg(f"Detecting O2 pairs (pbc={pbc} from {pbc_src})...")
        result = detect_o2_dissociation(
            s.dump_frames, s.dump_col_idx, dt_fs=s.dt_fs, o_type=o_type, pbc=pbc
        )
        s.cache['dissociation'] = self._annotate_time_basis(result)
        if len(result['n_o2']) > 0:
            progress_msg(
                f"Initial O2: {result['n_o2'][0]}, Final O2: {result['n_o2'][-1]}"
            )
            progress_msg(f"Dissociated O atoms: {result['n_dissociated'][-1]}")
        print(C.ok("  Done. Use 'plot dissociation' to visualize."))

    def _spin_channel_mismatch(self):
        from lammpkeeper.common.mapping import label_to_type

        canonical = label_to_type('ace')
        slots = {name: frozenset({canonical[name]}) for name in ('Fe_up', 'Fe_down')}
        active_map = self.state.species_map.type_sets()
        active = {name: active_map.get(name) for name in slots}
        if active == slots:
            return None

        def fmt(sel):
            return (
                'missing' if sel is None else '{%s}' % ', '.join(map(str, sorted(sel)))
            )

        return (
            'Spin analysis uses canonical ACE type channels ('
            + ', '.join(f'{n}={fmt(v)}' for n, v in slots.items())
            + ') but the active species selections are ('
            + ', '.join(f'{n}={fmt(v)}' for n, v in active.items())
            + '); a manual override, input/data labels or groups changed them. '
            'Remove the override or relabel types to the canonical ACE convention.'
        )

    def _analyze_spin(self, opts):
        if not self._require_dump():
            return
        s = self.state
        if s.ff != 'ace':
            raise ValueError(
                'Spin analysis is not applicable to the current force field'
            )
        s.cache.pop('spin', None)
        mismatch = self._spin_channel_mismatch()
        if mismatch:
            raise ValueError(mismatch)
        progress_msg("Computing spin evolution...")
        result = analyze_spin_evolution(s.dump_frames, s.dump_col_idx, dt_fs=s.dt_fs)
        s.cache['spin'] = self._annotate_time_basis(result)
        progress_msg(f"Final Fe_up fraction: {result['up_fraction'][-1]:.3f}")
        print(C.ok("  Done. Use 'plot spin' to visualize."))

    @staticmethod
    def _parse_msd_options(opts):
        frame_mode, remove_com, species_seen, error = 'lab', False, 0, None
        i = 0
        while i < len(opts):
            o = opts[i]
            has_value = i + 1 < len(opts) and not opts[i + 1].startswith('--')
            if o == '--species' and has_value:
                species_seen += 1
                i += 2
            elif o == '--frame' and has_value and opts[i + 1] in MSD_FRAMES:
                if '--frame' in opts[:i]:
                    error = error or 'MSD --frame may be given once'
                frame_mode = opts[i + 1]
                i += 2
            elif o == '--remove-com':
                if remove_com:
                    error = error or 'MSD --remove-com may be given once'
                remove_com = True
                i += 1
            else:
                error = error or (
                    'MSD options are --species NAME, --frame lab|comoving '
                    'and --remove-com'
                )
                i += 1
        if species_seen > 1:
            error = error or 'MSD --species may be given once'
        return frame_mode, remove_com, error

    def _analyze_msd(self, opts, _batch=False):
        if not self._require_dump():
            return
        s = self.state

        requested = [
            opts[i + 1]
            for i, o in enumerate(opts)
            if o == '--species'
            and i + 1 < len(opts)
            and not opts[i + 1].startswith('--')
        ]
        unique_species = list(dict.fromkeys(requested))
        species_name = unique_species[0] if len(unique_species) == 1 else None
        frame_mode, remove_com, option_error = self._parse_msd_options(opts)

        species = s.species_map
        species_list = sorted(species.type_sets())
        if len(unique_species) > 1:
            raise ValueError(
                f'Ambiguous MSD species {unique_species!r}; specify one species. '
                f'Valid species: {", ".join(species_list)}'
            )

        if species_name is None and not opts and not _batch:
            if species_list:
                print(f"  Available species: {', '.join(species_list)}")
            species_name = self._ask("Species to analyze", default='Fe')
            if species_name is None:
                return

        if species_name is None:
            species_name = 'Fe'

        cache_key = f'msd_{species_name}'
        s.cache.pop(cache_key, None)
        if option_error:
            raise ValueError(
                f'{option_error}. Valid species: {", ".join(species_list)}'
            )
        species_type = species.resolve(species_name)
        display_name = s.species_display_name(species_name)

        pbc, pbc_src = self._periodicity()
        axes = ''.join(a for a, p in zip('xyz', pbc) if p) or 'none'
        progress_msg(
            f"Computing MSD for {display_name} (unwrap {axes} from {pbc_src})..."
        )
        result = analyze_msd(
            s.dump_frames,
            s.dump_col_idx,
            species_type=species_type,
            dt_fs=s.dt_fs,
            pbc=pbc,
            frame=frame_mode,
            remove_com=remove_com,
            masses=s.data_masses if remove_com else None,
        )
        if result is not None:
            result['label'] = species_name
            result['display_label'] = display_name
        s.cache[cache_key] = self._annotate_time_basis(result)
        if result and len(result['msd']) > 0:
            progress_msg(f"Final MSD: {result['msd'][-1]:.2f} A^2")
        print(C.ok("  Done. Use 'plot msd' to visualize."))

    def _analyze_performance(self, opts):
        if not self._require_log():
            return
        s = self.state
        result = analyze_stage_performance(s.log_data)
        s.cache['performance'] = result
        if result:
            total = sum(result.values())
            progress_msg(f"Total wall time: {total:.1f} s ({total / 3600:.2f} hr)")
        print(C.ok("  Done. Use 'plot performance' or 'show stages' to view."))

    def _analyze_structure(self, opts):
        self._guard_geometry('Structure z profile', 'structure', include_data=True)
        s = self.state

        if s.data_atoms is not None and len(s.data_atoms) > 0:
            source = 'data file'
            atoms_array = s.data_atoms
        elif s.dump_frames is not None and len(s.dump_frames) > 0:
            source = 'last dump frame'
            fr = s.dump_frames[-1]
            ti = s.dump_col_idx['type']
            xi, yi, zi = s.dump_col_idx['x'], s.dump_col_idx['y'], s.dump_col_idx['z']
            atoms = fr['atoms']
            id_col = (
                atoms[:, s.dump_col_idx['id']]
                if 'id' in s.dump_col_idx
                else np.arange(1, len(atoms) + 1)
            )
            atoms_array = np.column_stack(
                [id_col, atoms[:, ti], atoms[:, xi], atoms[:, yi], atoms[:, zi]]
            )
        else:
            print(C.warn("  No data file or dump loaded."))
            return

        progress_msg(
            f"Analyzing structure from {source} (step {s.dump_frames[-1]['timestep'] if source == 'last dump frame' else 'static'})..."
        )
        result = analyze_structure(atoms_array, z_surface=s.surface_z)
        s.cache['structure'] = result
        s._structure_atoms = atoms_array
        if result:
            for t, info in result.items():
                name = s.atom_types.get(int(t), f'Type {t}')
                progress_msg(
                    f"  {name}: {info['count']} atoms, z=[{info['z_min']:.1f}, {info['z_max']:.1f}] A"
                )
        print(C.ok("  Done. Use 'plot structure' to visualize."))

    def complete_analyze(self, text, line, begidx, endidx):
        analyses = [
            'charge',
            'charge_z',
            'rdf',
            'oar',
            'or',
            'penetration',
            'density',
            'dissociation',
            'spin',
            'msd',
            'performance',
            'structure',
            'all',
        ]
        s = self.state
        if s.ff != 'reaxff':
            analyses = [a for a in analyses if a not in ('charge', 'charge_z', 'or')]
        if s.ff != 'ace':
            analyses = [a for a in analyses if a != 'spin']
        return [a for a in analyses if a.startswith(text)]

    def _get_available_plots(self):
        s = self.state
        available = []

        available.append(
            (
                'thermo',
                'Thermodynamic properties (T, P, E, V, density)',
                bool(s.log_data),
            )
        )
        available.append(
            ('thermostat', 'Thermostat QC summary (T+P twinx)', bool(s.log_data))
        )
        available.append(
            (
                'pressure',
                'Pressure analysis (stress tensor, slab correction)',
                bool(s.log_data),
            )
        )

        if s.dump_frames and s.has_charge:
            available.append(
                ('charge', 'Fe charge evolution (ReaxFF)', 'charge' in s.cache)
            )
            available.append(
                (
                    'charge_z',
                    'z-direction charge distribution (ReaxFF)',
                    'charge_z' in s.cache,
                )
            )
            available.append(('oar', 'Oxygen absorption rate', 'oar' in s.cache))
            available.append(('or', 'Fe oxidation rate (ReaxFF)', 'or' in s.cache))

        if s.dump_frames or any(k.startswith('rdf_') for k in s.cache):
            available.append(
                (
                    'rdf',
                    'Radial distribution function',
                    any(k.startswith('rdf_') for k in s.cache),
                )
            )
        if s.dump_frames or 'penetration' in s.cache:
            available.append(
                ('penetration', 'O penetration depth', 'penetration' in s.cache)
            )
            available.append(
                (
                    'penetration_profile',
                    'O penetration profiling (5 plots: trajectories, kymograph, ridge, timeline, 3D)',
                    'penetration_profile' in s.cache,
                )
            )
        if s.dump_frames or any(k.startswith('density_') for k in s.cache):
            available.append(
                (
                    'density',
                    'z-direction density profile',
                    any(k.startswith('density_') for k in s.cache),
                )
            )
        if s.dump_frames or 'dissociation' in s.cache:
            available.append(
                ('dissociation', 'O2 dissociation tracking', 'dissociation' in s.cache)
            )
        if (s.dump_frames and s.ff == 'ace') or 'spin' in s.cache:
            available.append(
                ('spin', 'Magnetic spin evolution (ACE)', 'spin' in s.cache)
            )
        if s.dump_frames or any(k.startswith('msd_') for k in s.cache):
            available.append(
                (
                    'msd',
                    'Mean square displacement',
                    any(k.startswith('msd_') for k in s.cache),
                )
            )

        available.append(
            ('performance', 'Stage-wise wall time', 'performance' in s.cache)
        )

        if s.data_atoms is not None:
            available.append(('structure', 'Final structure z-profile', True))

        if s.dump_frames:
            available.append(('snapshot', 'z-x plane atomic snapshots', True))

        available.append(('all', 'Generate ALL applicable plots', False))
        return available

    def do_plot(self, arg):
        parts = shlex.split(arg) if arg.strip() else []

        if not (parts and parts[0] in ('recipes', 'save_defaults')):
            self.state.verify_trajectory_source()

        if parts and parts[0] == 'recipes':
            recipes = self.state.plot_recipes
            if not recipes:
                print(C.dim("  No saved plot recipes."))
            else:
                print(f"\n  {C.bold('Saved plot recipes:')}")
                for name, recipe in sorted(recipes.items()):
                    display_items = [
                        f"{k}={v}" for k, v in recipe.items() if not k.startswith('_')
                    ]
                    print(f"    {C.CYAN}{name}{C.RESET}: {', '.join(display_items)}")
                print()
                print(
                    f"  {C.DIM}Use 'plot redo <type>' to regenerate, 'plot edit <type>' to modify{C.RESET}"
                )
            return

        if len(parts) >= 2 and parts[0] == 'save_defaults':
            recipe_key, recipe = self._resolve_recipe_name(parts[1])
            if not recipe:
                print(C.warn(f"  No saved recipe for '{recipe_key}'."))
                self._mark_command_failed()
                return
            if 'normalize' in recipe:
                self.state.normalize = recipe['normalize']
            if 'lw' in recipe:
                self.state.linewidth = recipe['lw']
            if 'z_focus' in recipe:
                self.state.z_focus = recipe['z_focus']
            if 'figsize' in recipe:
                self.state.figsize_override = recipe['figsize']
            self.state.apply_plot_style()
            progress_msg(f"Recipe '{recipe_key}' saved as session defaults")
            return

        if len(parts) >= 2 and parts[0] == 'redo':
            redo_type, recipe = self._resolve_recipe_name(parts[1])
            if not recipe:
                print(
                    C.warn(
                        f"  No saved recipe for '{redo_type}'. Run 'plot {redo_type}' first."
                    )
                )
                self._mark_command_failed()
                return
            progress_msg(f"Regenerating '{redo_type}' with saved settings...")
            parts = [redo_type] + parts[2:]

        _edit_mode = False
        if len(parts) >= 2 and parts[0] == 'edit':
            edit_type, edit_recipe = self._resolve_recipe_name(parts[1])
            if not edit_recipe:
                print(
                    C.warn(
                        f"  No saved recipe for '{edit_type}'. Run 'plot {edit_type}' first."
                    )
                )
                self._mark_command_failed()
                return
            _edit_mode = True
            parts = [edit_type] + parts[2:]

        if not parts:
            available = self._get_available_plots()
            if len(available) <= 1:
                print(C.warn("  No data loaded. Use 'load' first."))
                return
            print(f"\n  {C.bold('Available plot types:')}")
            for i, (name, desc, ready) in enumerate(available, 1):
                status = ''
                if name == 'all':
                    pass
                elif ready:
                    status = f" {C.ok('[ready]')}"
                else:
                    status = f" {C.DIM}[need analyze]{C.RESET}"
                print(
                    f"  {C.CYAN}{i:>3}.{C.RESET} {name:<15} {C.DIM}{desc}{C.RESET}{status}"
                )
            print()
            print(
                f"  {C.DIM}[ready] = data available, [need analyze] = run 'analyze' first{C.RESET}"
            )
            print()

            choice = self._ask("Enter plot type name or number (or 'all')")
            if choice is None:
                return

            choice = choice.strip()
            if choice.isdigit():
                idx = int(choice) - 1
                if 0 <= idx < len(available):
                    what = available[idx][0]
                    parts = [what]
                else:
                    print(C.err(f"  Invalid number. Choose 1-{len(available)}."))
                    return
            else:
                parts = shlex.split(choice)

        what = parts[0].lower()
        s = self.state

        if what in (
            'all',
            'charge_z',
            'oar',
            'penetration',
            'penetration_trend',
            'penetration_profile',
            'density',
            'dissociation',
            'structure',
            'snapshot',
        ):
            self._guard_geometry(
                'plot ' + what, what, include_data=what in ('all', 'structure')
            )
        plot_dispatch = {
            'thermo': self._iplot_thermo,
            'thermostat': self._iplot_thermostat,
            'pressure': self._iplot_pressure,
            'charge': self._iplot_charge,
            'charge_z': self._iplot_charge_z,
            'rdf': self._iplot_rdf,
            'oar': self._iplot_oar,
            'or': self._iplot_or,
            'penetration': self._iplot_penetration,
            'penetration_trend': self._iplot_penetration_trend,
            'penetration_profile': self._iplot_penetration_profile,
            'density': self._iplot_density,
            'dissociation': self._iplot_dissociation,
            'spin': self._iplot_spin,
            'msd': self._iplot_msd,
            'performance': self._iplot_performance,
            'structure': self._iplot_structure,
            'snapshot': self._iplot_snapshot,
        }

        if what == 'all':
            if len(parts) != 1:
                raise ValueError('plot all does not accept options')
            if (
                not s.cache
                and s.log_data is None
                and s.data_atoms is None
                and not s.dump_frames
            ):
                raise ValueError('No data loaded')
        elif what not in plot_dispatch:
            raise ValueError(f"Unknown plot type: '{what}'")
        else:
            if parts[1:] and what not in ('rdf', 'msd', 'snapshot'):
                raise ValueError(f'Plot {what!r} does not accept options')
            if what in ('rdf', 'msd') and len(parts) > 2:
                raise ValueError(f'Plot {what!r} accepts one selection')
            if what in ('thermo', 'thermostat', 'pressure') and s.log_data is None:
                raise ValueError('No log data loaded')
            if what == 'structure' and s.data_atoms is None and not s.dump_frames:
                raise ValueError('No data file or dump loaded')
            if what == 'penetration_profile' and not s.dump_frames:
                raise ValueError('No dump data loaded')

        current = s.output_dir or './lammps-post_output'
        if not self._no_prompt:
            new_dir = self._ask("Output directory", current)
            if new_dir and new_dir != current:
                s.output_dir = new_dir
                progress_msg(f"Output directory: {s.output_dir}")
            elif new_dir:
                s.output_dir = new_dir
        else:
            s.output_dir = current

        os.makedirs(s.output_dir, exist_ok=True)

        s.apply_plot_style()

        if what == 'all':
            self._plot_all()
            return

        if what in plot_dispatch:
            is_redo = (
                self._resolve_recipe_name(what)[1] is not None
                and len(arg.split()) >= 2
                and arg.split()[0] == 'redo'
            )
            if self._no_prompt and what in ('rdf', 'density', 'msd'):
                if not any(k.startswith(f'{what}_') for k in s.cache) and not parts[1:]:
                    getattr(self, f'_analyze_{what}')([], _batch=True)
            plot_dispatch[what](
                parts[1:], _batch=is_redo or self._no_prompt, _edit_mode=_edit_mode
            )
        else:
            raise ValueError(f"Unknown plot type: '{what}'")

    def _iplot_common_opts(self, plot_name, edit_mode=False, *, spatial=True):
        s = self.state
        recipe_key = plot_name.lower().replace(' ', '_').replace('-', '_')

        prev = s.plot_recipes.get(recipe_key, {})

        opts = {
            'normalize': prev.get('normalize', s.normalize),
            'z_focus': (prev['z_focus'] if 'z_focus' in prev else s.compute_z_focus())
            if spatial
            else None,
            'lw': prev.get('lw', s.linewidth),
            'figsize': prev.get('figsize', s.figsize_override),
        }

        if edit_mode and prev:
            print(f"\n  {C.bold(f'Edit settings for: {plot_name}')}")
            print(
                f"  {C.DIM}(saved recipe shown as defaults — Enter to keep){C.RESET}\n"
            )
        else:
            print(f"\n  {C.bold(f'Plot options for: {plot_name}')}")
            print(f"  {C.DIM}(press Enter to keep defaults){C.RESET}\n")

        cur = 'ON' if opts['normalize'] else 'OFF'
        ans = self._ask("Normalize mode (ratios/fractions)? [y/n]", cur)
        if ans is None:
            return None
        if ans.lower() in ('y', 'yes', 'on'):
            opts['normalize'] = True
        elif ans.lower() in ('n', 'no', 'off'):
            opts['normalize'] = False

        if spatial:
            zf = opts['z_focus']
            cur_zf = _fmt_z_range(*zf) if zf else "full range"
            ans = self._ask(
                "z-axis focus range in A? (e.g. '0:30', '-10:30', 'full')", cur_zf
            )
            if ans is None:
                return None
            ans = ans.strip().lower()
            if ans in ('full', 'full range', 'none', 'all', ''):
                opts['z_focus'] = None
            else:
                try:
                    opts['z_focus'] = _parse_z_range(ans, 'z-axis focus range')
                except ValueError as exc:
                    print(C.warn(f"  {exc}; keeping the current z-focus"))

        ans = self._ask("Line width", str(opts['lw']))
        if ans is None:
            return None
        try:
            opts['lw'] = float(ans)
        except ValueError:
            pass

        s.plot_recipes[recipe_key] = opts.copy()
        return opts

    def _batch_common_opts(self, plot_name, *, spatial=True):
        s = self.state
        recipe_key = plot_name.lower().replace(' ', '_').replace('-', '_')
        prev = s.plot_recipes.get(recipe_key, {})
        opts = {
            'normalize': prev.get('normalize', s.normalize),
            'z_focus': (prev['z_focus'] if 'z_focus' in prev else s.compute_z_focus())
            if spatial
            else None,
            'lw': prev.get('lw', s.linewidth),
            'figsize': prev.get('figsize', s.figsize_override),
        }
        s.plot_recipes[recipe_key] = opts.copy()
        return opts

    def _common_opts(self, plot_name, batch, edit_mode, *, spatial=True):
        if batch:
            return self._batch_common_opts(plot_name, spatial=spatial)
        return self._iplot_common_opts(plot_name, edit_mode=edit_mode, spatial=spatial)

    _RECIPE_KEYS = {
        'charge': ('charge_evolution',),
        'charge_z': ('charge_z_distribution',),
        'oar': ('oxygen_absorption_rate',),
        'penetration': ('o_penetration',),
        'penetration_trend': ('penetration_trend', 'o_penetration_trend'),
        'dissociation': ('o2_dissociation',),
        'spin': ('spin_evolution',),
    }

    def _resolve_recipe_name(self, name):
        name = name.lower()
        recipes = self.state.plot_recipes
        dispatch = name
        for disp, keys in self._RECIPE_KEYS.items():
            if name == disp or name in keys:
                dispatch = disp
                break
        candidates = [dispatch] + list(self._RECIPE_KEYS.get(dispatch, ()))
        for key in candidates:
            if recipes.get(key):
                return dispatch, recipes[key]
        return dispatch, None

    def _save_recipe(self, plot_name, extra=None):
        s = self.state
        recipe_key = plot_name.lower().replace(' ', '_').replace('-', '_')
        recipe = s.plot_recipes.get(recipe_key, {})
        if extra:
            recipe.update(extra)
        recipe['_output_dir'] = s.output_dir
        recipe['_dpi'] = s.dpi
        s.plot_recipes[recipe_key] = recipe

    def _ensure_cache(self, key, analyzer_name, analyzer_args=None):
        s = self.state
        s.verify_trajectory_source()
        if key in (
            'charge_z',
            'oar',
            'penetration',
            'penetration_trend',
            'penetration_profile',
            'density',
            'dissociation',
            'structure',
        ):
            self._guard_geometry('plot ' + key, key, include_data=key == 'structure')
        if key in s.cache:
            return True
        if any(k.startswith(f'{key}_') for k in s.cache):
            return True
        analyzer_method = getattr(self, analyzer_name, None)
        if analyzer_method:
            if self._ask_yn(f"No data for '{key}'. Run analyze {key} now?"):
                import inspect

                sig = inspect.signature(analyzer_method)
                if '_batch' in sig.parameters:
                    analyzer_method(analyzer_args or [], _batch=True)
                else:
                    analyzer_method(analyzer_args or [])
                return key in s.cache or any(k.startswith(f'{key}_') for k in s.cache)
        return False

    def _thermo_plot_metadata(self):
        s = self.state
        log = s.log_data or {}
        md, _ = s.effective_metadata()
        explicit_units = md is not None and md.units.status == 'explicit'
        input_units = md.units.value if explicit_units else None
        units = log.get('unit_system')
        if units and input_units and units != input_units:
            origin = (
                'dump'
                if s._dump_units is not None and md.units.source == s.dump_path
                else 'input'
            )
            raise ValueError(
                f"Conflicting explicit units: log {s.log_path} declares {units!r}, "
                f"{origin} {md.units.source} declares {input_units!r}; "
                'load matching run metadata'
            )
        if units:
            if s.dump_frames and units != s.ff_info.get('unit_system'):
                warnings.warn(
                    'Log and trajectory unit metadata differ; using explicit log units '
                    'for thermo plots',
                    RuntimeWarning,
                    stacklevel=2,
                )
        elif input_units:
            units = input_units
        elif s.dump_frames:
            units = s.ff_info['unit_system']
            if units is None:
                raise ValueError(
                    'Native units are unresolved: neither the log nor the input '
                    'declares units; load an input or log with explicit units'
                )
            warnings.warn(
                'Native log units are unconfirmed; using trajectory metadata for thermo plots',
                RuntimeWarning,
                stacklevel=2,
            )
        else:
            raise ValueError(
                'Native log units are unknown; load an input script with explicit units'
            )
        dt_fs = log.get('dt_fs')
        input_dt = (
            md.dt_fs.value if md is not None and md.dt_fs.status == 'explicit' else None
        )
        if (
            dt_fs is not None
            and input_dt is not None
            and not np.isclose(dt_fs, input_dt)
        ):
            raise ValueError(
                f"Conflicting explicit timesteps: log {s.log_path} declares {dt_fs!r} fs, "
                f"input {md.dt_fs.source} declares {input_dt!r} fs; "
                'load matching run metadata'
            )
        manual_dt = s.manual_overrides.get('dt')
        if (
            dt_fs is not None
            and manual_dt is not None
            and not np.isclose(dt_fs, manual_dt['value'])
        ):
            warnings.warn(
                f"Manual dt {manual_dt['value']!r} fs differs from the timestep "
                f"{dt_fs!r} fs declared by log {s.log_path}; thermo plots use the "
                'log value while trajectory analyses use the manual value',
                RuntimeWarning,
                stacklevel=2,
            )
        if dt_fs is None:
            if 'dt' in s.manual_overrides:
                dt_fs = s.dt_fs
            elif input_dt is not None:
                dt_fs = input_dt
            else:
                dt_fs = s.dt_fs
                warnings.warn(
                    'Log timestep is unconfirmed; using session timestep for thermo plots',
                    RuntimeWarning,
                    stacklevel=2,
                )
        return units, dt_fs

    def _iplot_thermo(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        if s.log_data is None:
            print(C.warn("  No log data loaded. Use 'load log' first."))
            return
        unit_system, dt_fs = self._thermo_plot_metadata()
        plot_thermo(
            s.log_data,
            s.output_dir,
            s.dpi,
            dt_fs=dt_fs,
            pressure_unit=s.pressure_unit,
            total_mass_amu=s.total_mass_amu,
            figsize=s.figsize_override,
            unit_system=unit_system,
        )
        self._save_recipe('thermo', {'pressure_unit': s.pressure_unit})

    def _iplot_thermostat(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        if s.log_data is None:
            print(C.warn("  No log data loaded. Use 'load log' first."))
            return
        unit_system, dt_fs = self._thermo_plot_metadata()
        plot_thermostat_summary(
            s.log_data,
            s.output_dir,
            s.dpi,
            dt_fs=dt_fs,
            pressure_unit=s.pressure_unit,
            figsize=s.figsize_override,
            unit_system=unit_system,
        )
        self._save_recipe('thermostat', {'pressure_unit': s.pressure_unit})

    def _iplot_pressure(self, opts, _batch=False, _edit_mode=False, _optional=False):
        s = self.state
        if s.log_data is None:
            print(C.warn("  No log data loaded. Use 'load log' first."))
            return

        d = s.log_data
        has_stress = all(k in d for k in ('pxx', 'pyy', 'pzz'))
        if not has_stress and 'press' not in d:
            if _optional:
                print(
                    C.warn(
                        "  Skipping pressure plot: log has no Press or Pxx/Pyy/Pzz columns."
                    )
                )
                return
            raise ValueError(
                'Cannot plot pressure: the log has no Press or Pxx/Pyy/Pzz columns '
                '(add press pxx pyy pzz to thermo_style)'
            )
        if not has_stress:
            print(C.warn("  Pxx/Pyy/Pzz not found in log data."))
            print(
                f"  {C.DIM}Add to your LAMMPS input: thermo_style custom step temp pe ke etotal press pxx pyy pzz vol{C.RESET}"
            )
            print(
                f"  {C.DIM}Generating basic pressure plot from total Press...{C.RESET}"
            )

        slab_z = None
        if not _batch:
            recipe = s.plot_recipes.get('pressure', {})
            prev_slab = recipe.get('slab_z_range')

            if prev_slab:
                default = _fmt_z_range(*prev_slab)
            elif s.surface_z and s.surface_z > 0:
                default = _fmt_z_range(0, s.surface_z)
            else:
                default = 'none'

            ans = self._ask(
                "Slab z-range for correction (e.g. '0:80', '-5:80', or 'none' for bulk)",
                default,
            )
            if ans and ans.lower() not in ('none', 'n', 'full', ''):
                slab_z = _parse_z_range(ans, 'Slab z-range')
        else:
            slab_z = s.plot_recipes.get('pressure', {}).get('slab_z_range')

        if slab_z is not None:
            self._guard_geometry('Slab pressure normalization', include_data=True)
        pressure_data = s.log_data
        if slab_z is not None and 'lz' not in pressure_data and s.dump_frames:
            heights = {
                fr['timestep']: float(fr['box'][2, 1] - fr['box'][2, 0])
                for fr in s.dump_frames
            }
            steps = pressure_data.get('step', [])
            unique_steps = len(heights) == len(s.dump_frames) and len(
                set(steps)
            ) == len(steps)
            if len(steps) and unique_steps and all(step in heights for step in steps):
                pressure_data = dict(
                    pressure_data, lz=np.array([heights[step] for step in steps])
                )
        unit_system, dt_fs = self._thermo_plot_metadata()
        plot_pressure(
            pressure_data,
            s.output_dir,
            s.dpi,
            dt_fs=dt_fs,
            pressure_unit=s.pressure_unit,
            slab_z_range=slab_z,
            figsize=s.figsize_override,
            unit_system=unit_system,
        )
        self._save_recipe(
            'pressure',
            {
                'pressure_unit': s.pressure_unit,
                'slab_z_range': slab_z,
            },
        )

    def _iplot_charge(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        if not self._ensure_cache('charge', '_analyze_charge'):
            return
        popts = self._common_opts('charge_evolution', _batch, _edit_mode, spatial=False)
        if popts is None:
            return
        plt.rcParams['lines.linewidth'] = popts['lw']
        plot_charge_evolution(
            s.cache['charge'],
            s.output_dir,
            s.dpi,
            normalize=popts['normalize'],
            figsize=s.figsize_override,
        )

    def _iplot_charge_z(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        if not self._ensure_cache('charge_z', '_analyze_charge_z'):
            return
        popts = self._common_opts('charge_z_distribution', _batch, _edit_mode)
        if popts is None:
            return
        plt.rcParams['lines.linewidth'] = popts['lw']
        plot_charge_z(
            s.cache['charge_z'],
            s.output_dir,
            s.dpi,
            normalize=popts['normalize'],
            z_focus=popts['z_focus'],
            figsize=s.figsize_override,
        )

    @staticmethod
    def _rdf_reference_pair(key, data):
        candidates = []
        if isinstance(data, dict):
            candidates.extend([data.get('display_label'), data.get('label')])
        stem = key[len('rdf_') :] if key.startswith('rdf_') else key
        candidates.append(stem.replace('_', '-'))
        for text in candidates:
            if not isinstance(text, str):
                continue
            parts = [part.strip() for part in text.split('-')]
            if len(parts) == 2 and all(parts):
                return (parts[0], parts[1])
        return None

    @staticmethod
    def _rdf_recipe_references(recipe, key):
        if not isinstance(recipe, dict):
            return None
        refs = recipe.get('_ref_rdfs')
        if isinstance(refs, dict):
            return refs.get(key) or None
        return None

    def _iplot_rdf(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        rdf_keys = [k for k in s.cache if k.startswith('rdf_')]

        pair_str = opts[0] if opts else None
        if pair_str:
            key = f'rdf_{pair_str}'
            if key not in s.cache:
                if self._ask_yn(
                    f"No cached RDF for '{pair_str}'. Run analyze rdf {pair_str} now?"
                ):
                    self._analyze_rdf([pair_str], _batch=True)
            if f'rdf_{pair_str}' in s.cache:
                plot_rdf(
                    s.cache[f'rdf_{pair_str}'],
                    s.output_dir,
                    s.dpi,
                    figsize=s.figsize_override,
                )
                self._save_recipe('rdf')
            return

        if not rdf_keys:
            if _batch:
                return
            if self._ask_yn("No RDF data. Run analyze rdf now?"):
                self._analyze_rdf([], _batch=True)
                rdf_keys = [k for k in s.cache if k.startswith('rdf_')]
            if not rdf_keys:
                return

        if _batch:
            recipe = s.plot_recipes.get('rdf', {})
            saved = recipe.get('_ref_rdfs') if isinstance(recipe, dict) else None
            for k in rdf_keys:
                if isinstance(saved, dict) and k not in saved:
                    print(
                        C.dim(
                            f"  {k}: not part of the saved reference selection; plotted without overlay."
                        )
                    )
                plot_rdf(
                    s.cache[k],
                    s.output_dir,
                    s.dpi,
                    figsize=s.figsize_override,
                    ref_rdfs=self._rdf_recipe_references(recipe, k),
                )
            self._save_recipe('rdf')
            return

        print(f"\n  {C.bold('Cached RDF pairs:')}")
        for i, k in enumerate(rdf_keys, 1):
            pair = k.replace('rdf_', '').replace('_', '-')
            print(f"  {C.CYAN}{i:>3}.{C.RESET} {pair}")
        print(f"  {C.CYAN}{len(rdf_keys) + 1:>3}.{C.RESET} All pairs")
        print()

        choice = self._ask("Which pair to plot? (number or 'all')", 'all')
        if choice is None:
            return
        choice = choice.strip()

        if choice.lower() == 'all' or choice == str(len(rdf_keys) + 1):
            selected = rdf_keys
        elif choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(rdf_keys):
                selected = [rdf_keys[idx]]
            else:
                print(C.err("  Invalid number."))
                return
        else:
            selected = rdf_keys

        ref_by_key = None
        ans = self._ask("Overlay reference crystal g(r)? (y/n)", 'y')
        if ans and ans.lower() in ('y', 'yes'):
            pairs = {k: self._rdf_reference_pair(k, s.cache[k]) for k in selected}
            for k, pair in pairs.items():
                if pair is None:
                    print(
                        C.warn(
                            f"  {k}: cannot read its atom pair; no reference overlay for this curve."
                        )
                    )
            distinct = list(
                dict.fromkeys(pair for pair in pairs.values() if pair is not None)
            )
            if not distinct:
                print(
                    C.warn(
                        "  No reference overlay: none of the selected curves names an atom pair."
                    )
                )
            else:
                ref_by_key = self._rdf_select_references(pairs, distinct)

        for k in selected:
            plot_rdf(
                s.cache[k],
                s.output_dir,
                s.dpi,
                figsize=s.figsize_override,
                ref_rdfs=ref_by_key.get(k) if ref_by_key else None,
            )
        self._save_recipe('rdf', {'_ref_rdfs': ref_by_key})

    def _rdf_select_references(self, pairs, distinct):
        from lammpkeeper.post.references import (
            compute_reference_rdf,
            get_available_phases,
            get_phases_for_pair,
            parse_cif,
        )

        order = [phase for phase, _ in get_available_phases()]
        phases_db = dict(get_available_phases())
        serves = {}
        for pair in distinct:
            for phase in get_phases_for_pair(pair):
                serves.setdefault(phase, []).append(pair)
        builtin = sorted(
            serves,
            key=lambda phase: order.index(phase) if phase in order else len(order),
        )
        pair_text = ', '.join('-'.join(pair) for pair in distinct)
        print(f"\n  {C.bold('Available references for ' + pair_text + ':')}")
        for i, phase in enumerate(builtin, 1):
            tag = ''
            if len(distinct) > 1:
                tag = '  [' + ', '.join('-'.join(pair) for pair in serves[phase]) + ']'
            print(f"    {C.CYAN}{i}.{C.RESET} {phases_db.get(phase, phase)}{tag}")
        if not builtin:
            print(C.dim("    (no built-in phase contains these pairs)"))
        print(f"    {C.CYAN}{len(builtin) + 1}.{C.RESET} All built-in phases")
        print(f"    {C.CYAN}{len(builtin) + 2}.{C.RESET} Load CIF file or COD ID")
        print()

        ref_choice = self._ask(
            "Select references (numbers, e.g. '1,3' or 'all')", 'all'
        )
        if ref_choice is None:
            ref_choice = ''

        sources = []
        if ref_choice.strip() == str(len(builtin) + 2):
            cif_src = self._ask("CIF file path or COD ID (e.g. 'cod:9009768')")
            if cif_src:
                progress_msg(f"Loading CIF: {cif_src}")
                crystal = parse_cif(cif_src)
                if crystal:
                    sources.append((crystal, None))
                else:
                    print(C.warn("  Failed to parse CIF."))
        else:
            if ref_choice.lower() in ('all', str(len(builtin) + 1)):
                sel_phases = builtin
            else:
                sel_phases = []
                for token in ref_choice.replace(',', ' ').split():
                    if token.isdigit():
                        idx = int(token) - 1
                        if 0 <= idx < len(builtin):
                            sel_phases.append(builtin[idx])
            sources = [(phase, serves[phase]) for phase in sel_phases]

        ref_by_key = {}
        computed = {}
        for k, pair in pairs.items():
            refs = []
            if pair is not None:
                for idx, (source, served) in enumerate(sources):
                    if served is not None and pair not in served:
                        continue
                    if (idx, pair) not in computed:
                        ref = compute_reference_rdf(source, pair=pair, r_max=6.0)
                        computed[(idx, pair)] = ref
                        if served is None:
                            if ref:
                                progress_msg(
                                    f"Reference loaded: {ref['label']} ({'-'.join(pair)})"
                                )
                            else:
                                print(
                                    C.warn(
                                        f"  Could not compute the {'-'.join(pair)} RDF from this CIF."
                                    )
                                )
                    ref = computed[(idx, pair)]
                    if ref:
                        refs.append(ref)
                if not refs:
                    print(
                        C.warn(
                            f"  {k}: no {'-'.join(pair)} reference among the selected sources; "
                            "plotted without overlay."
                        )
                    )
            ref_by_key[k] = refs or None
        if not any(ref_by_key.values()):
            return None
        return ref_by_key

    def _iplot_oar(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        if not self._ensure_cache('oar', '_analyze_oar'):
            return
        popts = self._common_opts('Oxygen Absorption Rate', _batch, _edit_mode)
        if popts is None:
            return
        plt.rcParams['lines.linewidth'] = popts['lw']
        plot_oar(
            s.cache['oar'],
            s.output_dir,
            s.dpi,
            normalize=popts['normalize'],
            figsize=s.figsize_override,
        )

    def _iplot_or(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        if not self._ensure_cache('or', '_analyze_or'):
            return
        if _batch:
            plot_or(s.cache['or'], s.output_dir, s.dpi, figsize=s.figsize_override)
            return

        ans = self._ask("Line width", str(s.linewidth))
        if ans is None:
            return
        try:
            lw = float(ans)
        except ValueError:
            lw = s.linewidth
        plt.rcParams['lines.linewidth'] = lw
        plot_or(s.cache['or'], s.output_dir, s.dpi, figsize=s.figsize_override)

    def _iplot_penetration(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        if not self._ensure_cache('penetration', '_analyze_penetration'):
            return
        popts = self._common_opts('O Penetration', _batch, _edit_mode)
        if popts is None:
            return
        plt.rcParams['lines.linewidth'] = popts['lw']
        plot_penetration(
            s.cache['penetration'],
            s.output_dir,
            s.dpi,
            normalize=popts['normalize'],
            figsize=s.figsize_override,
        )

    def _iplot_penetration_trend(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        if not self._ensure_cache('penetration_trend', '_analyze_penetration_trend'):
            return
        popts = self._common_opts('O Penetration Trend', _batch, _edit_mode)
        if popts is None:
            return
        plt.rcParams['lines.linewidth'] = popts['lw']
        plot_penetration_trend(
            s.cache['penetration_trend'],
            s.output_dir,
            s.dpi,
            figsize=s.figsize_override,
        )
        self._save_recipe('penetration_trend')

    def _iplot_penetration_profile(self, opts, _batch=False, _edit_mode=False):
        self._guard_geometry('Penetration profile plot', 'penetration_profile')
        s = self.state
        if s.dump_frames is None:
            print(C.warn("  No dump file loaded. Use 'load dump' first."))
            return

        if 'penetration_profile' not in s.cache:
            progress_msg("Computing O penetration profile...")
            o_type = s._guess_o_type()
            result = analyze_penetration_profile(
                s.dump_frames,
                s.dump_col_idx,
                dt_fs=s.dt_fs,
                o_type=o_type,
                fe_type=s._guess_fe_types(),
            )
            if result is None:
                print(C.warn("  No O atoms found in trajectory."))
                self._mark_command_failed()
                return
            s.cache['penetration_profile'] = self._annotate_time_basis(result)
            progress_msg(
                f"Tracked {result['n_o']} O atoms across {len(result['time'])} frames"
            )
            progress_msg(
                f"Adsorbed: {len(result['cross_times'])}/{result['n_o']} O atoms crossed surface"
            )

        data = s.cache['penetration_profile']
        zf = s.z_focus or s.compute_z_focus()
        plot_penetration_profile(
            data, s.output_dir, s.dpi, figsize=s.figsize_override, z_focus=zf
        )
        self._save_recipe('penetration_profile')

    def _iplot_density(self, opts, _batch=False, _edit_mode=False):
        self._guard_geometry('Density plot', 'density')
        s = self.state
        dens_keys = [k for k in s.cache if k.startswith('density_')]
        if not dens_keys:
            if _batch:
                return
            if self._ask_yn("No density data. Run analyze density now?"):
                self._analyze_density([], _batch=True)
                dens_keys = [k for k in s.cache if k.startswith('density_')]
            if not dens_keys:
                return

        if _batch:
            data_list = [s.cache[k] for k in dens_keys]
            plot_density(
                data_list,
                s.output_dir,
                s.dpi,
                z_focus=s.compute_z_focus(),
                figsize=s.figsize_override,
            )
            return

        print(f"\n  {C.bold('Cached density profiles:')}")
        for i, k in enumerate(dens_keys, 1):
            sp = k.replace('density_', '')
            print(f"  {C.CYAN}{i:>3}.{C.RESET} {sp}")
        print(f"  {C.CYAN}{len(dens_keys) + 1:>3}.{C.RESET} All species (overlay)")
        print()

        choice = self._ask("Which species to plot? (number or 'all')", 'all')
        if choice is None:
            return
        choice = choice.strip()

        if choice.lower() == 'all' or choice == str(len(dens_keys) + 1):
            selected = dens_keys
        elif choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(dens_keys):
                selected = [dens_keys[idx]]
            else:
                print(C.err("  Invalid number."))
                return
        else:
            selected = dens_keys

        zf = s.compute_z_focus()
        cur_zf = _fmt_z_range(*zf) if zf else "full range"
        ans = self._ask(
            "z-axis focus range in A? (e.g. '0:30', '-10:30', 'full')", cur_zf
        )
        if ans is not None:
            ans = ans.strip().lower()
            if ans in ('full', 'full range', 'none', 'all', ''):
                zf = None
            else:
                zf = _parse_z_range(ans, 'z-axis focus range')

        data_list = [s.cache[k] for k in selected]
        plot_density(
            data_list, s.output_dir, s.dpi, z_focus=zf, figsize=s.figsize_override
        )

    def _iplot_dissociation(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        if not self._ensure_cache('dissociation', '_analyze_dissociation'):
            return
        popts = self._common_opts('O2 Dissociation', _batch, _edit_mode)
        if popts is None:
            return
        plt.rcParams['lines.linewidth'] = popts['lw']
        plot_dissociation(
            s.cache['dissociation'],
            s.output_dir,
            s.dpi,
            normalize=popts['normalize'],
            figsize=s.figsize_override,
        )

    def _iplot_spin(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        if not self._ensure_cache('spin', '_analyze_spin'):
            return
        popts = self._common_opts('Spin Evolution', _batch, _edit_mode, spatial=False)
        if popts is None:
            return
        plt.rcParams['lines.linewidth'] = popts['lw']
        plot_spin(
            s.cache['spin'],
            s.output_dir,
            s.dpi,
            normalize=popts['normalize'],
            figsize=s.figsize_override,
        )

    def _iplot_msd(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        msd_keys = [k for k in s.cache if k.startswith('msd_')]

        sp = opts[0] if opts else None
        if sp:
            key = f'msd_{sp}'
            if key not in s.cache:
                if self._ask_yn(
                    f"No MSD for '{sp}'. Run analyze msd --species {sp} now?"
                ):
                    self._analyze_msd(['--species', sp], _batch=True)
            if f'msd_{sp}' in s.cache:
                plot_msd(
                    s.cache[f'msd_{sp}'],
                    sp,
                    s.output_dir,
                    s.dpi,
                    figsize=s.figsize_override,
                )
            return

        if not msd_keys:
            if _batch:
                return
            if self._ask_yn("No MSD data. Run analyze msd now?"):
                self._analyze_msd([], _batch=True)
                msd_keys = [k for k in s.cache if k.startswith('msd_')]
            if not msd_keys:
                return

        if _batch:
            for k in msd_keys:
                plot_msd(
                    s.cache[k],
                    k.replace('msd_', ''),
                    s.output_dir,
                    s.dpi,
                    figsize=s.figsize_override,
                )
            return

        print(f"\n  {C.bold('Cached MSD species:')}")
        for i, k in enumerate(msd_keys, 1):
            sp_name = k.replace('msd_', '')
            print(f"  {C.CYAN}{i:>3}.{C.RESET} {sp_name}")
        print(f"  {C.CYAN}{len(msd_keys) + 1:>3}.{C.RESET} All species")
        print()

        choice = self._ask("Which species to plot? (number or 'all')", 'all')
        if choice is None:
            return
        choice = choice.strip()

        if choice.lower() == 'all' or choice == str(len(msd_keys) + 1):
            selected = msd_keys
        elif choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(msd_keys):
                selected = [msd_keys[idx]]
            else:
                print(C.err("  Invalid number."))
                return
        else:
            selected = msd_keys

        for k in selected:
            plot_msd(
                s.cache[k],
                k.replace('msd_', ''),
                s.output_dir,
                s.dpi,
                figsize=s.figsize_override,
            )

    def _iplot_performance(self, opts, _batch=False, _edit_mode=False):
        s = self.state
        if not self._ensure_cache('performance', '_analyze_performance'):
            return
        plot_performance(
            s.cache['performance'], s.output_dir, s.dpi, figsize=s.figsize_override
        )

    def _plot_species(self):
        try:
            return self.state.species_map.type_sets()
        except ValueError as exc:
            print(
                C.warn(
                    f"  Species map unavailable ({exc}); plots use exact preset labels only."
                )
            )
            return None

    def _iplot_structure(self, opts, _batch=False, _edit_mode=False):
        self._guard_geometry('Structure plot', 'structure', include_data=True)
        s = self.state
        atoms = getattr(s, '_structure_atoms', None)
        if atoms is None:
            atoms = s.data_atoms if s.data_atoms is not None else np.empty((0, 5))
        if atoms is None or len(atoms) == 0:
            if s.dump_frames and s.dump_col_idx:
                self._analyze_structure([])
                atoms = getattr(s, '_structure_atoms', np.empty((0, 5)))
        if len(atoms) == 0:
            print(C.warn("  No data file or dump loaded."))
            return

        if _batch:
            zf = s.compute_z_focus()
            plot_structure(
                atoms,
                s.atom_types,
                s.output_dir,
                s.dpi,
                z_surface=s.surface_z,
                z_focus=zf,
                figsize=s.figsize_override,
                species=self._plot_species(),
            )
            return

        zf = s.compute_z_focus()
        cur_zf = _fmt_z_range(*zf) if zf else "full range"
        ans = self._ask(
            "z-axis focus range in A? (e.g. '0:30', '-10:30', 'full')", cur_zf
        )
        if ans is not None:
            ans = ans.strip().lower()
            if ans in ('full', 'full range', 'none', 'all', ''):
                zf = None
            else:
                zf = _parse_z_range(ans, 'z-axis focus range')

        plot_structure(
            atoms,
            s.atom_types,
            s.output_dir,
            s.dpi,
            z_surface=s.surface_z,
            z_focus=zf,
            species=self._plot_species(),
        )

    def _iplot_snapshot(self, opts, _batch=False, _edit_mode=False):
        self._guard_geometry('Snapshot plot')
        s = self.state
        if not self._require_dump():
            return

        if opts:
            try:
                indices = [int(x) for x in opts]
            except ValueError:
                raise ValueError('Frame indices must be integers') from None
            plot_snapshot(
                s.dump_frames,
                s.dump_col_idx,
                s.atom_types,
                s.output_dir,
                indices,
                s.dpi,
                z_focus=s.compute_z_focus(),
                figsize=s.figsize_override,
                species=self._plot_species(),
            )
            return

        if _batch:
            plot_snapshot(
                s.dump_frames,
                s.dump_col_idx,
                s.atom_types,
                s.output_dir,
                dpi=s.dpi,
                z_focus=s.compute_z_focus(),
                figsize=s.figsize_override,
                species=self._plot_species(),
            )
            return

        n = len(s.dump_frames)
        default_idx = [0, n // 4, n // 2, 3 * n // 4, n - 1]
        default_idx = sorted(set(i for i in default_idx if 0 <= i < n))
        default_str = ' '.join(str(i) for i in default_idx)

        print(f"\n  {C.bold('Snapshot options')}")
        print(f"  Total frames: {n} (indices 0-{n - 1})")
        print()

        ans = self._ask("Frame indices (space-separated)", default_str)
        if ans is None:
            return
        try:
            indices = [int(x) for x in ans.split()]
            indices = [i for i in indices if 0 <= i < n]
        except ValueError:
            indices = default_idx

        zf = s.compute_z_focus()
        cur_zf = _fmt_z_range(*zf) if zf else "full range"
        ans = self._ask(
            "z-axis focus range in A? (e.g. '0:30', '-10:30', 'full')", cur_zf
        )
        if ans is not None:
            ans = ans.strip().lower()
            if ans in ('full', 'full range', 'none', 'all', ''):
                zf = None
            else:
                zf = _parse_z_range(ans, 'z-axis focus range')

        plot_snapshot(
            s.dump_frames,
            s.dump_col_idx,
            s.atom_types,
            s.output_dir,
            indices,
            s.dpi,
            z_focus=zf,
            figsize=s.figsize_override,
            species=self._plot_species(),
        )

    def _plot_all(self):
        self._guard_geometry('plot all', 'all', include_data=True)
        s = self.state
        s.apply_plot_style()
        print(f"\n  {C.bold('Generating all plots...')}")
        if s.normalize:
            progress_msg("Normalize mode: ON (showing ratios/fractions)")
        zf = s.compute_z_focus()
        if zf:
            progress_msg(f"z_focus: [{zf[0]:.1f}, {zf[1]:.1f}] A")
        print()

        self._iplot_thermo([], _batch=True)
        self._iplot_thermostat([], _batch=True)
        self._iplot_pressure([], _batch=True, _optional=True)

        for key in list(s.cache.keys()):
            if s.cache[key] is None:
                continue
            if key == 'charge':
                self._iplot_charge([], _batch=True)
            elif key == 'charge_z':
                self._iplot_charge_z([], _batch=True)
            elif key == 'oar':
                self._iplot_oar([], _batch=True)
            elif key == 'or':
                self._iplot_or([], _batch=True)
            elif key == 'penetration':
                self._iplot_penetration([], _batch=True)
            elif key == 'penetration_trend':
                self._iplot_penetration_trend([], _batch=True)
            elif key == 'dissociation':
                self._iplot_dissociation([], _batch=True)
            elif key == 'spin':
                self._iplot_spin([], _batch=True)
            elif key == 'performance':
                self._iplot_performance([], _batch=True)

        self._iplot_rdf([], _batch=True)
        self._iplot_density([], _batch=True)
        self._iplot_msd([], _batch=True)

        self._iplot_structure([], _batch=True)

        if s.dump_frames:
            self._iplot_snapshot([], _batch=True)

        print(f"\n  {C.ok('All plots saved to:')} {s.output_dir}/")

    def complete_plot(self, text, line, begidx, endidx):
        plots = [
            'thermo',
            'thermostat',
            'charge',
            'charge_z',
            'rdf',
            'oar',
            'or',
            'penetration',
            'penetration_trend',
            'penetration_profile',
            'density',
            'dissociation',
            'spin',
            'msd',
            'performance',
            'structure',
            'snapshot',
            'all',
        ]
        return [p for p in plots if p.startswith(text)]

    def do_export(self, arg):
        usage = (
            'Usage: export csv|latex <analysis> [filename] | export summary [filename]'
        )
        parts = shlex.split(arg)
        if not parts:
            raise ValueError(usage)
        fmt = parts[0].lower()
        if fmt not in ('csv', 'latex', 'summary'):
            raise ValueError(f'Unknown export format {parts[0]!r}. {usage}')
        if fmt == 'summary':
            if len(parts) > 2:
                raise ValueError(usage)
            self.state.verify_trajectory_source()
            self._export_summary(parts[1] if len(parts) > 1 else None)
            return
        if len(parts) not in (2, 3):
            raise ValueError(usage)
        what = parts[1]
        fname = parts[2] if len(parts) > 2 else None
        self.state.verify_trajectory_source()
        if fmt == 'csv':
            self._export_csv(what, fname)
        else:
            self._export_latex(what, fname)

    @staticmethod
    def _require_pandas(fmt):
        if not HAS_PANDAS:
            raise RuntimeError(
                f'export {fmt} needs pandas, which is not installed '
                '(pip install pandas)'
            )

    @staticmethod
    def _export_columns(what, data):
        columns = {
            k: v
            for k, v in data.items()
            if isinstance(v, np.ndarray) and v.ndim == 1 and k != 'empty'
        }
        if not columns:
            raise ValueError(f"Cached result '{what}' has no 1-D array data to export")
        return columns

    def _export_csv(self, what, fname):
        s = self.state
        self._require_pandas('csv')

        data = s.cache.get(what)
        if data is None:
            matches = [k for k in s.cache if k.startswith(what)]
            if not matches:
                raise ValueError(
                    f"No cached data for '{what}'. Run 'analyze {what}' first."
                )
            data = s.cache[matches[0]]
            what = matches[0]

        import pandas as pd

        df = pd.DataFrame(self._export_columns(what, data))
        text = ''.join(f'# {line}\n' for line in self._export_lines(what, data))
        text += df.to_csv(index=False)
        os.makedirs(s.output_dir, exist_ok=True)
        if fname is None:
            fname = os.path.join(s.output_dir, f'{what}.csv')
        with announce_overwrite(fname):
            with open(fname, 'w', encoding='utf-8', newline='') as f:
                f.write(text)
        progress_msg(f"Exported: {C.ok(fname)}")

    def _export_lines(self, key, data):
        return self._export_header_lines(data) + self._provenance_lines(key)

    def _provenance_lines(self, key=None):
        from lammpkeeper import VERSION

        s = self.state
        lines = [f'lammpkeeper: {VERSION}']
        if key is not None:
            lines.append(f'result: {key}')
        sources = [
            (name, path)
            for name, path in (
                ('input', s.input_path),
                ('data', s.data_path),
                ('dump', s.dump_path),
                ('log', s.log_path),
                ('manifest', s.manifest_path),
            )
            if path
        ]
        if sources:
            lines.append(
                'sources: ' + '; '.join(f'{name}={path}' for name, path in sources)
            )
        types = (s.ff_info or {}).get('atom_types') or {}
        if types:
            origin = 'set types' if s._species_override is not None else 'metadata'
            listed = ', '.join(f'{tid}={types[tid]}' for tid in sorted(types))
            lines.append(f'species: {listed} ({origin})')
        if s.surface_z is not None:
            owner = 'manual' if s.surface_z_manual else 'auto'
            lines.append(f'surface_z: {s.surface_z:g} Å ({owner})')
        lines.append(f'q_threshold: {s.q_threshold:g} e')
        return lines

    @staticmethod
    def _export_header_lines(data):
        if not isinstance(data, dict):
            return []
        lines = []
        window = data.get('frame_window')
        if window:
            from lammpkeeper.post.analysis import (
                describe_frame_window,
                rdf_incomplete_from,
            )

            lines.append(f'frame_window: {describe_frame_window(window)}')
            limit = rdf_incomplete_from(data)
            if limit is not None:
                lines.append(
                    f'r_complete: {limit:g} Å; g(r) beyond counts nearest images only '
                    '(undercounted)'
                )
        if data.get('time_basis'):
            lines.append(f"time_basis: {describe_time_basis(data['time_basis'])}")
        if data.get('msd_convention'):
            lines.append(
                f"msd_convention: {describe_msd_convention(data['msd_convention'])}"
            )
        return lines

    def _export_latex(self, what, fname):
        s = self.state
        self._require_pandas('latex')

        data = s.cache.get(what)
        if data is None:
            raise ValueError(
                f"No cached data for '{what}'. Run 'analyze {what}' first."
            )

        import pandas as pd

        df = pd.DataFrame(self._export_columns(what, data))
        text = ''.join(f'% {line}\n' for line in self._export_lines(what, data))
        text += df.to_latex(index=False, float_format='%.4f')
        os.makedirs(s.output_dir, exist_ok=True)
        if fname is None:
            fname = os.path.join(s.output_dir, f'{what}.tex')
        with announce_overwrite(fname):
            with open(fname, 'w', encoding='utf-8') as f:
                f.write(text)
        progress_msg(f"Exported: {C.ok(fname)}")

    def _export_summary(self, fname):
        s = self.state
        if fname is None:
            fname = os.path.join(s.output_dir, 'summary.txt')

        lines = []
        lines.append("=" * 60)
        lines.append("LAMMPS-POST Analysis Summary")
        lines.append("=" * 60)
        lines.append(f"Force Field: {s.ff.upper()}")
        lines.append(f"Units: {s.ff_info['unit_system'] or 'unresolved'}")
        if s.dt_fs_or_none is None:
            lines.append('Timestep: unresolved')
        else:
            lines.append(f"Timestep: {s.dt_fs_or_none} fs [{s.time_basis()['source']}]")
        lines.append('Provenance:')
        lines.extend(f'  {line}' for line in self._provenance_lines())

        if s.dump_path:
            lines.append(f"\nDump: {s.dump_path}")
            lines.append(f"  Frames: {len(s.dump_frames)}")
            lines.append(f"  Atoms: {s.dump_frames[0]['natoms']}")

        if s.log_path:
            lines.append(f"\nLog: {s.log_path}")

        lines.append(f"\nCached analyses: {', '.join(s.cache.keys())}")
        lines.append("")

        for key, data in s.cache.items():
            if data is None:
                continue
            lines.append(f"\n--- {key} ---")
            if isinstance(data, dict):
                for k, v in data.items():
                    if k == 'empty':
                        continue
                    if isinstance(v, np.ndarray):
                        lines.append(
                            f"  {k}: min={v.min():.4g}, max={v.max():.4g}, mean={v.mean():.4g}"
                        )
                    elif isinstance(v, (int, float)):
                        lines.append(f"  {k}: {v}")
                    elif k == 'frame_window' and isinstance(v, dict):
                        lines.append(f"  {k}: {describe_frame_window(v)}")
                    elif k == 'time_basis' and isinstance(v, dict):
                        lines.append(f"  {k}: {describe_time_basis(v)}")
                    elif k == 'msd_convention' and isinstance(v, dict):
                        lines.append(f"  {k}: {describe_msd_convention(v)}")

        os.makedirs(s.output_dir, exist_ok=True)
        with announce_overwrite(fname):
            with open(fname, 'w') as f:
                f.write('\n'.join(lines))
        progress_msg(f"Summary exported: {C.ok(fname)}")

    def complete_export(self, text, line, begidx, endidx):
        tokens = line.split()
        if len(tokens) == 2:
            return [t for t in ['csv', 'latex', 'summary'] if t.startswith(text)]
        if len(tokens) == 3:
            return [k for k in self.state.cache if k.startswith(text)]
        return self._complete_path(text)

    def do_files(self, arg):
        parts = shlex.split(arg) if arg else ['.']
        path = parts[0] if parts else '.'
        pattern = parts[1] if len(parts) > 1 else '*'

        if not os.path.isdir(path):
            matches = sorted(globmod.glob(arg or '*'))
        else:
            matches = sorted(globmod.glob(os.path.join(path, pattern)))

        if not matches:
            print("  No files found.")
            return

        for m in matches:
            if os.path.isdir(m):
                print(f"  {C.BLUE}{m}/{C.RESET}")
            else:
                size = os.path.getsize(m)
                if size > 1e9:
                    sz = f"{size / 1e9:.1f} GB"
                elif size > 1e6:
                    sz = f"{size / 1e6:.1f} MB"
                elif size > 1e3:
                    sz = f"{size / 1e3:.1f} KB"
                else:
                    sz = f"{size} B"
                print(f"  {m}  {C.dim(sz)}")

    def do_find(self, arg):
        parts = shlex.split(arg) if arg.strip() else []

        presets = {
            'dump': ['**/*.dump', '**/*.lammpstrj'],
            'log': ['**/log.*', '**/log.lammps', '**/*.log'],
            'data': ['**/*.data', '**/data.*'],
        }

        search_dir = '.'
        patterns = []

        for p in parts:
            if p in presets:
                patterns.extend(presets[p])
            elif os.path.isdir(p):
                search_dir = p
            else:
                patterns.append(f'**/{p}' if '/' not in p and '*' not in p else p)

        if not patterns:
            for v in presets.values():
                patterns.extend(v)

        found = {}
        for pat in patterns:
            for m in globmod.glob(os.path.join(search_dir, pat), recursive=True):
                found[os.path.abspath(m)] = m

        if not found:
            print(C.dim("  No LAMMPS files found."))
            if getattr(self, 'require_find_match', False):
                raise ValueError('find: no LAMMPS files found')
            return

        groups = {'dump': [], 'log': [], 'data': [], 'other': []}
        for abspath, relpath in sorted(found.items()):
            lower = relpath.lower()
            if lower.endswith(('.dump', '.lammpstrj')):
                groups['dump'].append(relpath)
            elif 'log' in os.path.basename(lower):
                groups['log'].append(relpath)
            elif lower.endswith('.data') or os.path.basename(lower).startswith('data.'):
                groups['data'].append(relpath)
            else:
                groups['other'].append(relpath)

        idx = 1
        results = []
        for gname, files in groups.items():
            if not files:
                continue
            label = {
                'dump': 'Dump/Trajectory',
                'log': 'Log',
                'data': 'Data',
                'other': 'Other',
            }[gname]
            print(f"\n  {C.bold(label)} ({len(files)})")
            for f in sorted(files):
                size = os.path.getsize(f)
                if size > 1e9:
                    sz = f"{size / 1e9:.1f} GB"
                elif size > 1e6:
                    sz = f"{size / 1e6:.1f} MB"
                elif size > 1e3:
                    sz = f"{size / 1e3:.1f} KB"
                else:
                    sz = f"{size} B"
                print(f"    {C.CYAN}{idx:>3}.{C.RESET} {f}  {C.dim(sz)}")
                results.append(f)
                idx += 1

        parent_dirs = set(os.path.dirname(os.path.abspath(f)) for f in results)
        n_dump = len(groups['dump'])
        n_log = len(groups['log'])
        n_data = len(groups['data'])
        total = len(results) - len(groups['other'])

        can_load_all = (
            total > 0
            and total <= 5
            and n_dump <= 1
            and n_log <= 1
            and n_data <= 1
            and len(parent_dirs) <= 3
        )

        print()
        if can_load_all and total > 1:
            load_summary = []
            if n_dump:
                load_summary.append(f'{n_dump} dump')
            if n_log:
                load_summary.append(f'{n_log} log')
            if n_data:
                load_summary.append(f'{n_data} data')
            print(f"  {C.bold('Quick load:')} 'all' to load {' + '.join(load_summary)}")

        choice = self._ask("Load file(s)? Enter numbers, 'all', or Enter to skip")
        if not choice:
            return

        if choice.strip().lower() == 'all':
            if not can_load_all:
                if total > 5:
                    print(C.warn(f"  Too many files ({total}) to load all at once."))
                elif len(parent_dirs) > 3:
                    print(
                        C.warn(
                            f"  Files spread across {len(parent_dirs)} directories. Select individually."
                        )
                    )
                elif n_dump > 1 or n_log > 1:
                    print(
                        C.warn(
                            "  Multiple dump or log files found. Select individually."
                        )
                    )
                print(f"  {C.DIM}Pick specific numbers instead (e.g. '1,3').{C.RESET}")
                return
            for ftype in ['dump', 'log', 'data']:
                if groups[ftype]:
                    self.do_load(sorted(groups[ftype])[0])
            return

        nums = []
        for token in choice.replace(',', ' ').split():
            token = token.strip()
            if token.isdigit():
                nums.append(int(token))

        for n in nums:
            if 1 <= n <= len(results):
                fpath = results[n - 1]
                self.do_load(fpath)

    def complete_find(self, text, line, begidx, endidx):
        opts = ['dump', 'log', 'data']
        dirs = [d + '/' for d in globmod.glob(text + '*') if os.path.isdir(d)]
        return [o for o in opts if o.startswith(text)] + dirs

    def do_pwd(self, arg):
        print(f"  {os.getcwd()}")

    def do_ls(self, arg):
        self.do_files(arg)

    def do_cd(self, arg):
        path = arg.strip()
        if not path:
            path = os.path.expanduser('~')
        try:
            os.chdir(path)
            print(f"  {os.getcwd()}")
        except FileNotFoundError:
            print(C.err(f"  Directory not found: {path}"))
            self._mark_command_failed()

    def do_clear(self, arg):
        os.system('clear' if os.name != 'nt' else 'cls')

    def do_quit(self, arg):
        print(f"\n  {C.dim('Goodbye!')}\n")
        self._next = 'quit'
        return True

    do_exit = do_quit
    do_q = do_quit

    def do_EOF(self, arg):
        print()
        return self.do_quit(arg)

    def do_help(self, arg):
        if arg:
            super().do_help(arg)
            return

        help_text = f"""
{C.bold('FILE I/O')}
  load dump <path> [--max N] [--stride N]   Load trajectory file
            [--lite] [--all-columns]        float32 columns / keep unused columns
            [--cache-mb N]                  frame cache budget (default 128 MB)
  load log <path>                           Load LAMMPS log file
  load data <path>                          Load LAMMPS data file
  load input <path>                         Load explicit input metadata
  load manifest <path>                      Load species groups/provenance JSON
  unload dump|log|data|input|manifest|all    Unload a source
  info                                      Session summary

{C.bold('INSPECTION')}
  show thermo                               Thermo data statistics
  show columns                              Dump column names
  show types                                Atom type mapping
  show frames                               Frame count & timestep range
  show box                                  Simulation box dimensions
  show composition [frame]                  Atom counts by type
  show stages                               Stage-wise timing

{C.bold('ANALYSIS')} (results are cached)
  analyze charge                            Fe charge evolution (ReaxFF)
  analyze charge_z [frame]                  z-direction charge dist (ReaxFF)
  analyze rdf [pair] [--frames N]           RDF (default: Fe-O)
  analyze oar                               Oxygen Absorption Rate
  analyze or                                Oxidation Rate (ReaxFF)
  analyze penetration                       O penetration depth
  analyze penetration_trend                 Smoothed O penetration trends
  analyze density [--species X]             Density profile rho(z)
  analyze dissociation                      O2 dissociation tracking
  analyze spin                              Spin evolution (ACE)
  analyze msd [--species X] [--frame lab|comoving] [--remove-com]
                                            Mean Square Displacement
  analyze performance                       Stage wall time
  analyze structure                         Final structure z-profile
  analyze all                               Run all applicable

{C.bold('PLOTTING')}
  plot <type>                               Generate plot (runs the analysis if missing)
                                            thermo thermostat pressure charge charge_z
                                            rdf oar or penetration density dissociation
                                            spin msd performance structure
  plot snapshot [frame_indices]              z-x plane snapshots
  plot all                                  All applicable plots (log/structure/snapshots
                                            plus cached analyses)
  plot penetration_trend                    O penetration depth trend
  plot penetration_profile                  Atom-resolved O penetration profile
  plot redo <type>                          Regenerate with the saved recipe (no prompts)
  plot edit <type>                          Show the saved recipe, modify, regenerate
  plot recipes                              List saved plot recipes
  plot save_defaults <type>                 Save a recipe as session defaults
  z-range prompts accept lo:hi (also lo,hi / lo hi / lo-hi; signed; 'none'/'full')

{C.bold('EXPORT')}
  export csv <analysis> [filename]          Export to CSV
  export latex <analysis> [filename]        Export to LaTeX table
  export summary [filename]                 Export text summary

{C.bold('SETTINGS')}
  set output <dir>                          Output directory
  set surface_z <float>                     Fe surface z coordinate (A)
  set dt <float>                            Override timestep (fs)
  set forcefield reaxff|ace|hdnnp|generic  Manual force-field override
  set types 1=Fe 2=O ...                    Override type mapping
  set dpi <int>                             Plot resolution
  set normalize on|off                      Show ratios instead of raw counts
  set z_focus auto|off|<zlo> <zhi>          Focus z-range for plots
  set linewidth <float>                     Plot line width (default: 1.5)
  set markersize <float>                    Scatter marker size (default: 3)
  set fontsize <int>                        Plot font size (default: 11)
  set grid on|off                           Toggle grid lines
  set grid_alpha <float>                    Grid transparency 0-1
  set figsize <W> <H> | <preset> | reset     Figure size; presets: single_col
                                            double_col 1.5col slide16x9 slide4x3 a4
  set theme default|publication|presentation  Plot theme preset
  set save_format png|pdf|svg|both           Output file format
  set pressure_unit bar|gpa                  Pressure display unit
  set mass <float>                           Total system mass (amu)

{C.bold('UTILITY')}
  find [dump|log|data] [dir]                Search for LAMMPS files recursively
  files [path] [pattern]                    List files
  pwd / ls / cd                             Navigation
  clear                                     Clear screen
  quit / exit / q                           Exit
"""
        print(help_text + self._hosted_help())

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

    def default(self, line):
        raise ValueError(
            f"Unknown command: '{line}'. Type 'help' for available commands."
        )

    def emptyline(self):
        pass
