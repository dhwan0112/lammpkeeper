import warnings

import numpy as np

from lammpkeeper.post import Q_OXIDIZED_E, SURFACE_OFFSET_A

TYPE_MASS_MISMATCH_AMU = 0.5


class SessionState:
    def __init__(self):
        self.dump_path = None
        self.dump_frames = None
        self.dump_columns = None
        self.dump_col_idx = None

        self.log_path = None
        self.log_data = None

        self.data_path = None
        self.data_atoms = None
        self.data_box = None
        self.data_cell = None
        self.data_masses = None
        self._mass_mismatch_seen = frozenset()

        self.input_path = None
        self.input_config = None
        self.manifest_path = None
        self.run_manifest = None
        self.species_sources = {}
        self._dump_ff_info = None
        self._dump_units = None
        self._user_species = {}
        self._species_override = None
        self._species_list_identity = None
        self._dump_type_ids = frozenset()
        self._metadata_transaction = False
        self.run_metadata = None
        self.manual_overrides = {}

        self.ff_info = {
            'forcefield': 'unknown',
            'unit_system': 'metal',
            'dt_fs': 1.0,
            'has_charge': False,
            'has_velocity': False,
            'has_element': False,
            'atom_types': {},
        }

        self.surface_z = None
        self.surface_z_manual = False
        self.q_threshold = Q_OXIDIZED_E
        self.normalize = False
        self.z_focus = None

        self.cache = {}

        self.total_mass_amu = None
        self.pressure_unit = 'bar'

        self.output_dir = './lammps-post_output'
        self.dpi = 150
        self.linewidth = 1.5
        self.marker_size = 3
        self.font_size = 11
        self.grid = True
        self.grid_alpha = 0.3
        self.fig_width = 12
        self.fig_height = 6
        self.figsize_override = None
        self.theme = 'default'
        self.save_format = 'png'

        self.plot_recipes = {}

    @property
    def ff(self):
        return self.ff_info['forcefield']

    @property
    def dt_fs(self):
        value = self.ff_info['dt_fs']
        if value is None:
            md = self.run_metadata
            reason = (
                md.dt_fs.note
                if md is not None and md.dt_fs.note
                else 'no timestep evidence'
            )
            raise ValueError(
                "timestep unresolved: load an input with units and timestep, "
                f"or 'set dt <fs>' ({reason})"
            )
        return value

    @property
    def dt_fs_or_none(self):
        return self.ff_info['dt_fs']

    def log_dt_field(self):
        from lammpkeeper.io.metadata import EXPLICIT, MetadataField

        log = self.log_data
        if not log or log.get('dt_fs') is None or log.get('timestep') is None:
            return None
        return MetadataField(
            log['dt_fs'],
            None,
            EXPLICIT,
            self.log_path,
            f"log {self.log_path}: units {log['unit_system']}, "
            f"timestep {log['timestep']:g}",
        )

    def log_dt_rejection(self):
        log = self.log_data
        if not log or self.log_dt_field() is not None:
            return None
        if log.get('unit_system') is None:
            return 'the log declares no supported units'
        return 'the log declares no single numeric timestep'

    def time_basis(self):
        value = self.dt_fs
        md = self.run_metadata
        if 'dt' in self.manual_overrides:
            return {
                'dt_fs': value,
                'source': 'manual',
                'note': f"set dt; evidence: {self.manual_overrides['dt']['evidence']}",
            }
        if md is None:
            return {
                'dt_fs': value,
                'source': 'guessed',
                'note': 'legacy session default; no trajectory metadata loaded',
            }
        field = md.dt_fs
        parts = [part for part in (field.source, field.note) if part]
        return {'dt_fs': value, 'source': field.status, 'note': '; '.join(parts)}

    def effective_metadata(self, with_overrides=True):
        from lammpkeeper.io.metadata import (
            EXPLICIT,
            GUESSED,
            MetadataField,
            RunMetadata,
            derive_dt_fs,
        )
        from lammpkeeper.post.parsers import classify_pair_style

        config = self.input_config
        explicit = None
        if config is not None:
            explicit = config.get('metadata')
            if explicit is None:
                pair = config.get('pair_style') or None
                explicit = RunMetadata.from_explicit(
                    self.input_path or 'input_config',
                    pair_style=pair,
                    ff_family=classify_pair_style(pair),
                    atom_style=config.get('atom_style'),
                    units=config.get('units'),
                    timestep=self._legacy_timestep(config),
                )
        guess = self._dump_ff_info
        legacy = RunMetadata.from_guess(guess, 'dump heuristic') if guess else None
        none = RunMetadata.from_explicit('none')
        base = explicit if explicit is not None else none
        declared = any(
            getattr(base, n).status == EXPLICIT
            for n in ('pair_style', 'units', 'timestep')
        )

        def session_default(value):
            return MetadataField(
                value,
                value,
                GUESSED,
                'legacy session default',
                'no trajectory metadata loaded',
            )

        ff_family = base.ff_family
        if ff_family.status != EXPLICIT:
            ff_family = (
                legacy.ff_family
                if legacy is not None
                and legacy.ff_family.value not in (None, 'unknown')
                else base.ff_family
            )
        units = base.units
        dump_units = self._dump_units
        if dump_units is not None:
            if units.status == EXPLICIT and units.value != dump_units:
                raise ValueError(
                    f"Conflicting explicit units: dump {self.dump_path} declares "
                    f"{dump_units!r} (ITEM: UNITS), input {units.source} declares "
                    f"{units.value!r}; load matching run metadata"
                )
            if units.status != EXPLICIT:
                units = MetadataField(
                    dump_units,
                    dump_units,
                    EXPLICIT,
                    self.dump_path,
                    'ITEM: UNITS (dump_modify units yes)',
                )
        elif units.status != EXPLICIT:
            units = (
                legacy.units
                if legacy is not None
                else (base.units if declared else session_default('metal'))
            )
        dt_fs = base.dt_fs
        if (
            dt_fs.status != EXPLICIT
            and dump_units is not None
            and base.timestep.status == EXPLICIT
        ):
            step = base.timestep.value
            value, reason = derive_dt_fs(dump_units, step)
            dt_fs = (
                MetadataField(None, None, 'unresolved', None, reason)
                if value is None
                else MetadataField(
                    value,
                    None,
                    EXPLICIT,
                    f"{base.timestep.source} + {self.dump_path}",
                    f"input timestep {step!r} x dump ITEM: UNITS {dump_units!r}",
                )
            )
        elif dt_fs.status != EXPLICIT:
            if (
                not declared
                and dump_units is not None
                and legacy is not None
                and legacy.units.value != dump_units
            ):
                dt_fs = MetadataField(
                    None,
                    None,
                    'unresolved',
                    None,
                    f"the dump declares {dump_units!r} units (ITEM: UNITS) but the "
                    f"heuristic guessed {legacy.units.value!r}; its timestep is not used",
                )
            elif not declared:
                dt_fs = legacy.dt_fs if legacy is not None else session_default(1.0)
            else:
                dt_fs = MetadataField(
                    None,
                    None,
                    'unresolved',
                    None,
                    f"{base.dt_fs.note}; the legacy guessed timestep is not used "
                    "when the input declares pair_style, units or timestep",
                )
        log_dt = self.log_dt_field()
        if log_dt is not None:
            log_units = self.log_data['unit_system']
            if units.status == EXPLICIT and units.value != log_units:
                origin = (
                    'dump'
                    if dump_units is not None and units.source == self.dump_path
                    else 'input'
                )
                raise ValueError(
                    f"Conflicting explicit units: log {self.log_path} declares "
                    f"{log_units!r}, {origin} {units.source} declares {units.value!r}; "
                    "load matching run metadata"
                )
            if dt_fs.status == EXPLICIT:
                if not np.isclose(dt_fs.value, log_dt.value):
                    raise ValueError(
                        f"Conflicting explicit timesteps: log {self.log_path} declares "
                        f"{log_dt.value!r} fs, input {dt_fs.source} declares "
                        f"{dt_fs.value!r} fs; load matching run metadata"
                    )
            else:
                dt_fs = log_dt
        metadata = RunMetadata(
            pair_style=base.pair_style,
            ff_family=ff_family,
            atom_style=base.atom_style,
            units=units,
            timestep=base.timestep,
            dt_fs=dt_fs,
        )
        values = {
            'forcefield': ff_family.value or 'unknown',
            'unit_system': units.value,
            'dt_fs': dt_fs.value,
        }
        if with_overrides:
            for key, record in self.manual_overrides.items():
                values['dt_fs' if key == 'dt' else key] = record['value']
        return metadata, values

    @staticmethod
    def _legacy_timestep(config):
        from lammpkeeper.io.metadata import fs_per_time_unit

        step = config.get('timestep')
        if (
            step is None
            and config.get('dt_fs')
            and config.get('units') in ('metal', 'real')
        ):
            step = config['dt_fs'] / fs_per_time_unit(config['units'])
        return step

    def describe_metadata(self):
        md = self.run_metadata
        lines = (
            md.describe().splitlines()
            if md is not None
            else ['metadata: none resolved']
        )
        for key in sorted(self.manual_overrides):
            record = self.manual_overrides[key]
            unit = ' fs' if key == 'dt' else ''
            lines.append(
                f"manual override {key}: {record['value']!r}{unit} [manual]"
                f" (evidence: {record['evidence']})"
            )
        return lines

    @property
    def atom_types(self):
        return self.ff_info['atom_types']

    @property
    def species_groups(self):
        return (self.run_manifest or {}).get('species_groups', {})

    def _combined_species(self):
        combined = {}
        identities = {}
        owners = {}
        for source in ('input', 'data', 'dump'):
            raw = self.species_sources.get(source, {})
            comparable = self._preset_identities(raw)
            for type_id, label in raw.items():
                if type_id in identities and identities[type_id] != comparable[type_id]:
                    message = (
                        f'Conflicting species for type {type_id}: '
                        f'{owners[type_id]}={combined[type_id]!r}, '
                        f'{source}={label!r}'
                    )
                    warnings.warn(message, RuntimeWarning, stacklevel=3)
                    raise ValueError(message)
                combined.setdefault(type_id, label)
                identities.setdefault(type_id, comparable[type_id])
                owners.setdefault(type_id, source)
        for type_id, label in self._user_species.items():
            combined.setdefault(type_id, label)
        return combined

    def _preset_identities(self, raw):
        from lammpkeeper.common.mapping import FORCE_FIELDS

        for preset in FORCE_FIELDS.values():
            proxies = {
                value
                for element, label in preset.values()
                if element != label
                for value in (element, label)
            }
            if proxies.intersection(raw.values()) and all(
                t in preset and value in preset[t] for t, value in raw.items()
            ):
                return {t: preset[t][0] for t in raw}
        return dict(raw)

    def _analysis_species(self, raw):
        from lammpkeeper.common.mapping import element_to_type, type_to_label

        ff = self.ff
        try:
            canonical = {t: element for element, t in element_to_type(ff).items()}
            labels = type_to_label(ff)
        except KeyError:
            return dict(raw)
        explicit_input = self.species_sources.get('input', {})
        complete_input = bool(explicit_input) and explicit_input == canonical
        dump = self.species_sources.get('dump', {})
        proxy_elements = {
            element for t, element in canonical.items() if labels[t] != element
        }
        matching_dump = bool(proxy_elements & set(dump.values())) and all(
            canonical.get(t) == value for t, value in dump.items()
        )
        if complete_input or matching_dump:
            return {
                t: labels[t] if canonical.get(t) == value else value
                for t, value in raw.items()
            }
        return dict(raw)

    def _known_species_ids(self, atom_types):
        known = set(self._combined_species())
        reader = getattr(self.dump_frames, 'reader', None)
        if reader is not None:
            known.update(reader.type_ids)
        else:
            known.update(self._dump_type_ids)
            if self._dump_ff_info is None:
                known.update(atom_types)
        if self.data_masses:
            known.update(self.data_masses)
        if self.data_atoms is not None:
            known.update(self.data_atoms[:, 1].astype(int))
        if self._species_override is not None:
            known.update(self._species_override)
        return frozenset(known)

    def _validate_species(self, atom_types, allow_pending=False, declared=False):
        from lammpkeeper.core import SpeciesMap
        from lammpkeeper.common.mapping import make_species_map

        groups = self.species_groups
        known = self._known_species_ids(atom_types)
        if declared:
            known = known.union(atom_types)
        pending = {
            name: sorted(set(ids) - known)
            for name, ids in groups.items()
            if set(ids) - known
        }
        baseline = make_species_map(atom_types, ff=self.ff).type_sets()
        if (
            declared
            or self._species_override is not None
            or (
                getattr(self.dump_frames, 'reader', None) is None
                and self._dump_ff_info is None
            )
        ):
            authoritative = baseline
        else:
            raw = self._combined_species()
            authoritative = make_species_map(
                self._analysis_species(raw), ff=self.ff
            ).type_sets()
        for name, ids in groups.items():
            members = frozenset(ids)
            exact = authoritative.get(name)
            other_labels = (
                set().union(
                    *(
                        selection
                        for label, selection in authoritative.items()
                        if label != name
                    )
                )
                if authoritative
                else set()
            )
            if exact is not None and (
                (name not in pending and members != exact)
                or exact - members
                or ((members - exact) & other_labels)
            ):
                raise ValueError(
                    f'Conflicting definition for species {name!r} '
                    f'in manifest {self.manifest_path!r}'
                )
        if pending and not allow_pending:
            raise ValueError(
                f'Pending species groups in manifest {self.manifest_path!r}: '
                f'unknown atom type IDs {pending}'
            )
        baseline.update(
            {name: ids for name, ids in groups.items() if name not in pending}
        )
        return SpeciesMap(baseline)

    def type_mass_mismatches(self):
        from lammpkeeper.common.mapping import species_mass_hint

        masses = self.data_masses
        if not masses:
            return []
        try:
            groups = self.species_map.type_sets()
        except ValueError:
            return []
        found = []
        for name, members in sorted(groups.items()):
            known = sorted(t for t in members if t in masses)
            if len(known) < 2:
                continue
            values = [masses[t] for t in known]
            if max(values) - min(values) <= TYPE_MASS_MISMATCH_AMU:
                continue
            listed = ', '.join(f'type {t} = {masses[t]} amu' for t in known)
            message = (
                f'Atom types of species {name!r} have different data-file masses '
                f'({listed}; gap above {TYPE_MASS_MISMATCH_AMU} amu). Types of one '
                f'element are expected to share a mass. '
                f'{species_mass_hint(name, members, self.ff)} '
                f'Dynamics run with this file use the listed masses; positional '
                f'analyses are unaffected.'
            )
            found.append(
                (
                    (name, tuple((t, masses[t]) for t in known)),
                    ' '.join(message.split()),
                )
            )
        return found

    def refresh_species(self):
        raw = self._combined_species()
        heuristic = (
            {}
            if self.ff == 'generic'
            else dict((self._dump_ff_info or {}).get('atom_types', {}))
        )
        labels = (
            dict(self._species_override)
            if self._species_override is not None
            else self._analysis_species(raw)
            if raw
            else heuristic
        )
        self._validate_species(labels, allow_pending=True)
        self.ff_info['atom_types'] = labels

    def _invalidate_species_geometry(self):
        self.clear_cache()
        self.z_focus = None
        if not self.surface_z_manual:
            self.surface_z = None

    def species_display_name(self, name):
        from lammpkeeper.common.mapping import make_species_map, species_display_name

        members = self.species_map.resolve(name)
        baseline = make_species_map(self.atom_types, ff=self.ff).type_sets()
        if baseline.get(name) == members:
            return species_display_name(name, self.atom_types, ff=self.ff)
        if len(members) > 1:
            return f'{name} (types {", ".join(map(str, sorted(members)))})'
        return name

    @property
    def species_map(self):
        reader = getattr(self.dump_frames, 'reader', None)
        evidence = getattr(reader, 'type_labels', None)
        type_ids = getattr(reader, 'type_ids', frozenset())
        if evidence is not None and (
            evidence != self.species_sources.get('dump', {})
            or type_ids != self._dump_type_ids
        ):
            old_sources = self.species_sources
            old_ids = self._dump_type_ids
            self.species_sources = dict(old_sources, dump=dict(evidence))
            self._dump_type_ids = type_ids
            try:
                self.refresh_species()
            except Exception:
                self.species_sources = old_sources
                self._dump_type_ids = old_ids
                self._invalidate_species_geometry()
                raise
            self._invalidate_species_geometry()
        elif (
            reader is None
            and isinstance(self.dump_frames, (list, tuple))
            and self._species_list_identity
            != (id(self.dump_frames), len(self.dump_frames), id(self.dump_col_idx))
        ):
            evidence = {}
            raw_ids = set()
            ti = (self.dump_col_idx or {}).get('type')
            if ti is not None:
                for frame in self.dump_frames:
                    raw_ids.update(frame['atoms'][:, ti].astype(int))
                    if frame.get('elements') is None:
                        continue
                    for tid, label in zip(frame['atoms'][:, ti], frame['elements']):
                        if not np.isfinite(tid) or tid != int(tid) or tid <= 0:
                            raise ValueError(
                                f'Invalid explicit dump atom type ID {tid!r}'
                            )
                        tid, label = int(tid), str(label)
                        if tid in evidence and evidence[tid] != label:
                            message = f'Conflicting dump species for type {tid}: '
                            message += f'{evidence[tid]!r}, {label!r}'
                            warnings.warn(message, RuntimeWarning, stacklevel=2)
                            self._invalidate_species_geometry()
                            raise ValueError(message)
                        evidence[tid] = label
            if evidence and evidence != self.species_sources.get('dump'):
                old_sources = self.species_sources
                self.species_sources = dict(self.species_sources, dump=evidence)
                try:
                    self.refresh_species()
                except Exception:
                    self.species_sources = old_sources
                    self._invalidate_species_geometry()
                    raise
                self._invalidate_species_geometry()
            self._dump_type_ids = frozenset(raw_ids)
            self._species_list_identity = (
                id(self.dump_frames),
                len(self.dump_frames),
                id(self.dump_col_idx),
            )
        return self._validate_species(self.atom_types)

    @property
    def has_charge(self):
        return self.ff_info['has_charge']

    def clear_cache(self):
        self.cache.clear()
        self._structure_atoms = None

    def verify_trajectory_source(self):
        if not self.cache:
            return
        reader = getattr(getattr(self, 'dump_frames', None), 'reader', None)
        check = getattr(reader, '_check_source', None)
        if check is None:
            return
        try:
            check()
        except (ValueError, OSError) as exc:
            self.clear_cache()
            raise ValueError(
                f"cached results were discarded because the loaded dump "
                f"changed or disappeared ({exc}); reload the file with "
                f"'load dump <file>' and rerun the analysis"
            ) from exc

    @property
    def input_pbc(self):
        boundary = (getattr(self, 'input_config', None) or {}).get('boundary')
        if not boundary:
            return None
        if not isinstance(boundary, (list, tuple)) or len(boundary) != 3:
            raise ValueError('Input boundary must contain exactly three axis flags')
        if any(
            not isinstance(flag, str)
            or len(flag) not in (1, 2)
            or set(flag) - set('pfsm')
            or ('p' in flag and flag not in ('p', 'pp'))
            for flag in boundary
        ):
            raise ValueError('Input boundary contains invalid axis flags')
        return tuple(flag in ('p', 'pp') for flag in boundary)

    @property
    def pbc(self):
        from lammpkeeper.post.parsers import pbc_from_boundary

        reader = getattr(getattr(self, 'dump_frames', None), 'reader', None)
        flags = pbc_from_boundary(getattr(reader, 'boundary', None))
        if flags is not None:
            return flags
        flags = SessionState.input_pbc.fget(self)
        if flags is not None:
            return flags
        if SessionState.has_triclinic_dump(self):
            raise ValueError(
                'Triclinic PBC is unresolved: supply dump boundary flags '
                'or load an input with an explicit boundary command'
            )
        return (True, True, getattr(self, 'surface_z', None) is None)

    def has_triclinic_dump(self):
        frames = getattr(self, 'dump_frames', None)
        if not frames:
            return False
        index = getattr(getattr(frames, '_store', None), 'index', None)
        cells = getattr(index, 'cells', None)
        if cells is not None:
            return any(not cells[k].is_orthogonal for k in frames._positions)
        if index is not None and not getattr(frames.reader, 'box_model', False):
            return False
        return any(
            (fr.get('cell') is not None and not fr['cell'].is_orthogonal)
            or fr.get('triclinic', False)
            or any(
                np.any(np.asarray(fr.get(key, 0)) != 0)
                for key in ('tilt', 'tilt_factors', 'xy', 'xz', 'yz')
            )
            for fr in frames
        )

    def require_orthogonal(self, operation, include_data=False):
        if self.has_triclinic_dump() or (
            include_data
            and self.data_cell is not None
            and not self.data_cell.is_orthogonal
        ):
            raise ValueError(
                f'{operation} is orthogonal-only; triclinic geometry '
                'is supported only for RDF and constant-cell MSD'
            )

    def apply_plot_style(self):
        import lammpkeeper.post.plotting as _plotting
        from lammpkeeper.post import WONG_PALETTE

        _plotting._SAVE_FORMAT = self.save_format

        if _plotting.HAS_MPL:
            _plotting._setup_plot_style(self.theme)
            _plotting.plt.rcParams.update(
                {
                    'font.size': self.font_size,
                    'axes.labelsize': self.font_size + 1,
                    'axes.titlesize': self.font_size + 2,
                    'legend.fontsize': max(7, self.font_size - 2),
                    'lines.linewidth': self.linewidth,
                    'lines.markersize': self.marker_size,
                    'axes.grid': self.grid,
                    'grid.alpha': self.grid_alpha,
                    'savefig.dpi': self.dpi,
                    'axes.prop_cycle': _plotting.plt.cycler('color', WONG_PALETTE),
                }
            )

    def _guess_surface_z(self):
        if not self.dump_frames or not self.dump_col_idx:
            return
        if self.has_triclinic_dump():
            return
        if 'z' not in self.dump_col_idx:
            return

        zi = self.dump_col_idx['z']
        atoms = self.dump_frames[0]['atoms']
        fr = self.dump_frames[0]

        if 'type' in self.dump_col_idx:
            ti = self.dump_col_idx['type']
            types = atoms[:, ti].astype(int)
            try:
                fe_type_nums = self._guess_fe_types()
            except ValueError:
                return
            fe_mask = np.isin(types, list(fe_type_nums))
            if np.any(fe_mask):
                fe_max = float(np.max(atoms[fe_mask, zi]))
                self.surface_z = fe_max - SURFACE_OFFSET_A
                return

        if fr.get('elements') is not None:
            elements = fr['elements']
            fe_mask = np.array([e in ('Fe', 'Mn') for e in elements])
            if np.any(fe_mask):
                fe_max = float(np.max(atoms[fe_mask, zi]))
                self.surface_z = fe_max - SURFACE_OFFSET_A
                return

        self.surface_z = float(np.max(atoms[:, zi])) - SURFACE_OFFSET_A

    def _guess_fe_types(self):
        selections = self.species_map.type_sets()
        if 'Fe' in selections:
            return selections['Fe']
        fe_type_nums = frozenset(
            t
            for t, n in self.atom_types.items()
            if isinstance(t, int) and 'Fe' in str(n)
        )
        if not fe_type_nums:
            raise ValueError('No surface species in the explicit atom type mapping')
        return fe_type_nums

    def _guess_o_type(self):
        selections = self.species_map.type_sets()
        at = self.atom_types
        matches = selections.get('O', frozenset())
        if matches:
            return next(iter(matches)) if len(matches) == 1 else matches
        if at:
            raise ValueError('No oxygen species in the explicit atom type mapping')
        if self.dump_frames and self.dump_col_idx and 'type' in self.dump_col_idx:
            types = self.dump_frames[0]['atoms'][:, self.dump_col_idx['type']].astype(
                int
            )
            print(
                '  Warning: no species metadata; guessing oxygen from the highest atom type'
            )
            return int(types.max())
        print('  Warning: no species metadata; using the legacy oxygen type default')
        return 2

    def compute_z_focus(self, margin=10.0):
        self.require_orthogonal('Automatic geometry focus', include_data=True)
        if self.z_focus is not None:
            return self.z_focus

        if not self.dump_frames or not self.dump_col_idx:
            return None

        if 'z' not in self.dump_col_idx:
            return None

        zi = self.dump_col_idx['z']
        fr = self.dump_frames[-1]
        atoms = fr['atoms']

        o_z = np.array([])
        fe_z = np.array([])

        if 'type' in self.dump_col_idx:
            ti = self.dump_col_idx['type']
            types = atoms[:, ti].astype(int)
            try:
                o_type = self._guess_o_type()
            except ValueError:
                return None
            selection = [o_type] if np.isscalar(o_type) else list(o_type)
            o_z = atoms[np.isin(types, selection), zi]
            try:
                fe_type_nums = self._guess_fe_types()
            except ValueError:
                return None
            fe_mask = np.isin(types, list(fe_type_nums))
            fe_z = atoms[fe_mask, zi]
        elif fr.get('elements') is not None:
            elements = fr['elements']
            o_mask = np.array([e == 'O' for e in elements])
            fe_mask = np.array([e in ('Fe', 'Mn') for e in elements])
            o_z = atoms[o_mask, zi]
            fe_z = atoms[fe_mask, zi]

        if len(o_z) == 0 or len(fe_z) == 0:
            return None

        sz = (
            self.surface_z
            if self.surface_z is not None
            else float(np.percentile(fe_z, 95))
        )
        o_min = float(np.min(o_z))
        o_max = float(np.max(o_z))

        zlo = min(o_min, sz) - margin
        zhi = max(o_max, sz) + margin

        box_zlo = self.dump_frames[-1]['box'][2][0]
        box_zhi = self.dump_frames[-1]['box'][2][1]
        zlo = max(zlo, box_zlo)
        zhi = min(zhi, box_zhi)

        return (zlo, zhi)
