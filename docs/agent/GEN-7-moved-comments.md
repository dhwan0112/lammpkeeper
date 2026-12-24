# GEN-7 S5: comments and docstrings of the moved Fe-O prep modules

S5 moved `lammps_pre/builders.py`, `state.py`, `writers.py` and `templates.py` to `lammpkeeper/domains/fe_oxidation/prep_builders.py`, `prep_state.py`, `prep_writers.py` and `prep_templates.py`. The no-comments rule (AGENTS.md section 5) applies to every line of a new file, so the Python comments and docstrings of these four modules were removed in the same commit and are kept here verbatim. Sections are named by the old module path (`lammps_pre.<name>`); each item says where the text stood (line numbers are those of the old file, and the code line it preceded or followed).

## lammps_pre.builders

- Docstring of `lammps_pre.builders` (line 1):

    Structure builders for lammps-pre.

    Generates Fe slabs, computes region boundaries, and places O2 molecules.
    Logic adapted from lammps/templates/generate_slab_o2.py.

- Comment at line 29, before or on `@dataclass`:

     ═══════════════════════════════════════════════════════════════
     Build Result
     ═══════════════════════════════════════════════════════════════

- Docstring of `lammps_pre.builders.BuildResult` (line 36):

    Retain one Fe/O geometry independently of its force-field serialization.

        Position arrays hold Cartesian Angstrom coordinates; ``o2_positions`` has
        two rows per molecule, not molecular centers. The slab cell records the
        crystalline repeat, whereas ``box`` includes the gas space. Writers compare
        ``geometry_signature`` with current settings to reject stale metadata.


- Comment at line 44, before or on `fe_positions: np.ndarray`:

     (N_Fe, 3)

- Comment at line 45, before or on `o2_positions: np.ndarray`:

     (N_O, 3)

- Comment at line 46, before or on `cell: np.ndarray`:

     (3, 3)

- Comment at line 47, before or on `regions: dict`:

     region boundaries and counts

- Comment at line 48, before or on `box: tuple`:

     (xlo, xhi, ylo, yhi, zlo, zhi)

- Comment at line 49, before or on `n_atoms: int`:

     total atom count

- Comment at line 50, before or on `unique_z: list = field(default_factory=list)`:

     slab layer z-coords

- Comment at line 51, before or on `geometry_signature: tuple = None`:

     settings used for this build

- Comment at line 55, before or on `def build_fe_slab(state):`:

     ═══════════════════════════════════════════════════════════════
     1. Fe Slab
     ═══════════════════════════════════════════════════════════════

- Docstring of `lammps_pre.builders.build_fe_slab` (line 61):

        Build a BCC Fe slab using ASE (or manual fallback for 100).

        ``nz`` counts atomic layers, not full conventional BCC unit cells. Lengths
        are Angstrom and the bottom layer is translated to z=0. Only the supported
        Miller surfaces are accepted; (110)/(111) need even ``ny`` because downstream
        writers preserve diagonal box lengths, not triclinic tilt. Without ASE only
        the alternating half-lattice (100) stacking is available.

        The manual path is not an atom-ID/coordinate-identical ASE replacement:
        lateral origin, atom ordering, and the unused slab-cell z length can differ.
        Reproducible starting structures therefore also require recording the builder
        dependency path, not only the structure seed.

        Invalid dimensions or unsupported geometry print an error and return None.
        Returns dict with 'positions', 'cell', 'n_atoms', 'unique_z'.


- Comment at line 91, before or on `if miller in ('110', '111') and ny % 2:`:

     The legacy writer emits a rectangular box. Even-width perfect surface
     repeats are compatible with it; odd widths retain a real lateral tilt.

- Comment at line 115, before or on `layer_spacing = a_fe / 2.0`:

     Manual BCC(100) generation

- Comment at line 129, before or on `positions[:, 2] -= positions[:, 2].min()`:

     Shift slab so bottom is at z=0

- Comment at line 132, before or on `unique_z = _detect_layers(positions[:, 2])`:

     Detect unique layers

- Docstring of `lammps_pre.builders._detect_layers` (line 145):

    Group sorted heights within ``tol`` Angstrom of each layer's first atom.

        Representatives are observed heights rather than averaged plane positions;
        this is intended for the nearly planar layers produced by the slab builder.


- Comment at line 157, before or on `def compute_regions(slab_data, state):`:

     ═══════════════════════════════════════════════════════════════
     2. Region Computation
     ═══════════════════════════════════════════════════════════════

- Docstring of `lammps_pre.builders.compute_regions` (line 163):

        Compute 4-zone region boundaries from slab geometry.

        Zones (bottom to top):
            Fixed    : z < z_fixed_top          (setforce 0)
            Lower NVT: z_fixed_top..z_lower_nvt_top (thermostat)
            NVE      : z_lower_nvt_top..z_nve_top   (reaction zone)
            Upper NVT: z > z_wall_lower         (O2 gas thermostat)

        Returns dict with boundary z-coordinates and atom counts per zone.

        Both fixed and lower-thermostat counts must be positive integers and leave
        at least one reaction layer. Midpoints avoid initial atoms lying on shared
        LAMMPS region faces; counts use half-open intervals so Fe is counted once.
        The upper gas zone is separated by a shared interaction cutoff plus margins,
        not by a force-field-specific slab construction. All boundaries are Angstrom.


- Comment at line 187, before or on `rc = state.wall_cutoff`:

     Shared across force fields on purpose — using this force field's own rc
     would make the O2 layer and the box height force-field dependent, and the
     comparison assumes identical coordinates. See state.WALL_CUTOFF.

- Comment at line 211, before or on `z_fixed_top = (unique_z[n_fix - 1] + unique_z[n_fix]) / 2`:

     Boundaries at midpoints between adjacent layers

- Comment at line 217, before or on `n_fixed = int(np.sum(z_coords < z_fixed_top))`:

     Atom counts per zone

- Comment at line 238, before or on `def place_o2(slab_data, regions, state):`:

     ═══════════════════════════════════════════════════════════════
     3. O2 Placement
     ═══════════════════════════════════════════════════════════════

- Docstring of `lammps_pre.builders.place_o2` (line 244):

        Place O2 molecules with random orientations in the gas region.

        O2 molecules are placed between z_wall_lower+1.0 and
        z_wall_lower+vacuum-2.0, with PBC-aware minimum separation.

        Those bounds and separation apply to molecular centers, not every O atom.
        The seeded generator samples centers first, using x/y minimum images in an
        orthogonal cell and no z wrapping; it then samples isotropic bond axes.
        Placement is thus reproducible across presets with identical geometry.
        A zero count returns shape (0, 3); invalid inputs or failure to place all
        centers within the aggregate cap of 1000*n_mol trials raise ValueError rather
        than silently reducing the requested gas population. Lengths are Angstrom.


- Comment at line 307, before or on `def build_all(state):`:

     ═══════════════════════════════════════════════════════════════
     4. Build All
     ═══════════════════════════════════════════════════════════════

- Docstring of `lammps_pre.builders.build_all` (line 313):

        Full build pipeline: slab -> regions -> O2 -> BuildResult.

        Clear the previous result before any validation, and publish a new result
        only after every stage succeeds. Expected geometry/placement failures return
        None with visible diagnostics. The output box is orthogonal with x/y slab
        repeats and z headroom above the highest O atom (or the empty gas band).
        Store the settings signature for write-time stale-build checks; no
        force-field-specific atom types are assigned at this stage.


- Comment at line 323, before or on `state.build_result = None`:

     Never leave a previously successful build usable after a failed rebuild.

- Comment at line 325, before or on `progress_msg(`:

     1. Fe slab

- Comment at line 342, before or on `progress_msg(`:

     2. Regions

- Comment at line 351, before or on `progress_msg(f"Placing {state.n_o2} O2 molecules ({state.n_o2 * 2} O atoms)...")`:

     3. O2

- Comment at line 359, before or on `xhi, yhi = cell[0][0], cell[1][1]`:

     4. Box dimensions


## lammps_pre.state

- Docstring of `lammps_pre.state` (line 1):

    PreState: simulation configuration container for lammps-pre.

    All parameters needed to build a structure and generate LAMMPS input files
    are stored here. Force-field presets auto-populate unit system, atom style,
    timestep, and output fields when the user selects a force field.

- Comment at line 15, before or on `ACE_ELEMENTS = ' '.join(element_order('ace'))  # 'Fe Mn O'`:

     Element symbols in atom-type order, as LAMMPS wants them in `pair_coeff` and
     `dump_modify ... element`. Sourced from the shared mapping so the convention
     prep writes can never drift from the one post reads back.

- Comment at line 18, before or on `ACE_ELEMENTS = ' '.join(element_order('ace'))`:

     'Fe Mn O'

- Comment at line 20, before or on `LEGACY_PRESET_NAMES = ('ace', 'reaxff2010', 'reaxff2015')`:

     ═══════════════════════════════════════════════════════════════
     Force Field Presets
     ═══════════════════════════════════════════════════════════════

- Comment at line 95, before or on `WALL_CUTOFF = max(p['rc'] for p in FF_PRESETS.values())  # 7.0 A (ACE)`:

     ═══════════════════════════════════════════════════════════════
     Wall cutoff — shared by every force field on purpose
     ═══════════════════════════════════════════════════════════════

     The reflective wall (`fix wall_lower_o`) has to sit at least one interaction
     cutoff above the slab, so the O2 gas cannot feel the Fe until the oxidation
     stage lifts the wall. The obvious way to do that is to use each force field's
     own cutoff — which is what this used to do, and it quietly broke the invariant
     the whole study rests on: *all force fields must start from identical
     coordinates, differing only in file format.*

     The wall anchors both the O2 placement band and the box height, so a 2 A
     difference in cutoff (ACE 7.0 vs ReaxFF 5.0) put the O2 layer 2 A higher and
     the box 2 A taller for ACE. The Fe slab matched; the gas did not.

     Using the LARGEST cutoff for every force field satisfies all of them at once
     (7.0 >= 5.0, so the ReaxFF gas is still beyond its own cutoff) and makes the
     geometry force-field independent. ACE output is unchanged; ReaxFF now matches
     it exactly.

- Comment at line 114, before or on `WALL_CUTOFF = max(p['rc'] for p in FF_PRESETS.values())`:

     7.0 A (ACE)

- Comment at line 117, before or on `class PreState:`:

     ═══════════════════════════════════════════════════════════════
     PreState
     ═══════════════════════════════════════════════════════════════

- Docstring of `lammps_pre.state.PreState` (line 123):

    Mutable Fe/O setup with preset defaults and explicit user overrides.

        Geometry lengths are Angstrom, requested durations are ps, and displayed
        timesteps are fs. Native timestep/damping values use ps for metal (ACE) or
        fs for real (ReaxFF). Presets describe this oxidation workflow, not arbitrary
        elements: ACE's second type is an Fe spin state in a Mn potential slot and
        retains the Fe mass. Selecting a preset does not copy or reset overrides.


- Docstring of `lammps_pre.state.PreState.__setattr__` (line 148):

    Invalidate cached coordinates when an existing geometry setting changes.

- Comment at line 149, before or on `if name in self._GEOMETRY_FIELDS and name in self.__dict__:`:

     Cover both interactive setters and direct Python API edits. Force-field
     selection is deliberately excluded: every preset shares the geometry.

- Docstring of `lammps_pre.state.PreState.geometry_signature` (line 157):

    Snapshot geometry inputs in fixed order for writer stale-build checks.

            Force-field and temperature settings are excluded: they change the run
            protocol or representation, not the shared initial coordinates.


- Docstring of `lammps_pre.state.PreState.__init__` (line 165):

    Initialize through reset so fresh and explicitly reset shells agree.

- Docstring of `lammps_pre.state.PreState.reset` (line 169):

    Discard builds and overrides, restoring the default oxidation setup.

            None-valued timing/output/HPC settings defer to the selected preset.
            The boundary string is emitted into LAMMPS; the slab/gas builder itself
            assumes lateral periodic geometry and a nonperiodic vertical direction.


- Comment at line 175, before or on `self.surface = '100'`:

     ── Structure ──

- Comment at line 185, before or on `self.seed = 42`:

     Structure RNG only: velocity creation and ACE spin/MC use separate seeds.

- Comment at line 188, before or on `self.n_fixed_layers = 3`:

     ── Regions ──

- Comment at line 192, before or on `self.forcefield = None`:

     ── Force field (populated by set_ff) ──

- Comment at line 197, before or on `self.temperature = 300`:

     ── Simulation ──

- Comment at line 199, before or on `self.velocity_seed = 12345`:

     Rendered as SEED for thermal equilibration, not for initial ACE spin EQ.

- Comment at line 202, before or on `self.eq_ps = None`:

     None = use FF default

- Comment at line 208, before or on `self.thermo_interval = None  # None = use FF default`:

     ── Output ──

- Comment at line 209, before or on `self.thermo_interval = None`:

     None = use FF default

- Comment at line 211, before or on `self.dump_dense_ps = 50`:

     ACE only

- Comment at line 214, before or on `self.job_name = None  # None = auto`:

     ── HPC ──

- Comment at line 215, before or on `self.job_name = None`:

     None = auto

- Comment at line 226, before or on `self.output_dir = '.'`:

     ── Output directory ──

- Comment at line 229, before or on `self.build_result = None`:

     ── Build result (populated after build) ──

- Comment at line 232, before or on `self.set_ff('reaxff2010')`:

     Set default ff

- Comment at line 254, before or on `@property`:

     ── Convenience accessors (preset with user override) ──

- Docstring of `lammps_pre.state.PreState.ff` (line 262):

    Expose the selected preset, including its type labels and native units.

- Docstring of `lammps_pre.state.PreState.unit_system` (line 267):

    Return the LAMMPS unit style used for native time conversion.

- Docstring of `lammps_pre.state.PreState.atom_style` (line 272):

    Choose charge-bearing ReaxFF records or atomic ACE spin-type records.

- Docstring of `lammps_pre.state.PreState.rc` (line 277):

    This force field's own interaction cutoff (informational).

- Docstring of `lammps_pre.state.PreState.wall_cutoff` (line 282):

    Cutoff used to place the O2 wall — the same for every force field.

            Deliberately NOT self.rc: see WALL_CUTOFF above. Keeping the geometry
            force-field independent is what makes the cross-force-field comparison
            fair.


- Docstring of `lammps_pre.state.PreState.dt_display_fs` (line 292):

    Return the preset timestep in fs, independent of its native unit style.

- Docstring of `lammps_pre.state.PreState.has_spin` (line 297):

    Indicate whether the protocol uses Fe type swaps as Ising spin states.

- Docstring of `lammps_pre.state.PreState.has_qeq` (line 302):

    Indicate whether the preset requires reactive charge equilibration.

- Docstring of `lammps_pre.state.PreState.get_eq_ps` (line 306):

    Resolve equilibration duration in ps, preserving an explicit zero.

- Docstring of `lammps_pre.state.PreState.get_ox_ps` (line 312):

    Resolve oxidation duration in ps; rendering validates its range.

- Docstring of `lammps_pre.state.PreState.get_spin_ps` (line 318):

    Resolve spin-equilibration ps, normally zero for non-spin presets.

- Docstring of `lammps_pre.state.PreState.get_thermo_interval` (line 326):

    Resolve thermodynamic output cadence in steps, not physical time.

- Docstring of `lammps_pre.state.PreState.get_dump_interval` (line 334):

    Resolve ordinary trajectory cadence in steps, outside ACE's dense phase.

- Docstring of `lammps_pre.state.PreState.get_ncpus` (line 342):

    Resolve MPI ranks and reject nonpositive/noninteger values, including bool.

- Docstring of `lammps_pre.state.PreState.get_processor_grid` (line 351):

    Resolve the lateral processor grid, with one rank layer along z.

            Explicit x/y counts must both be positive integers whose product equals
            ncpus. A compatible preset grid is retained; otherwise wildcards let
            LAMMPS partition x/y automatically rather than emitting a stale grid.


- Docstring of `lammps_pre.state.PreState.get_memory_gb` (line 374):

    Resolve total PBS memory in GB without changing the stored override.

- Docstring of `lammps_pre.state.PreState.get_walltime_hr` (line 382):

    Resolve PBS walltime in hours rather than simulation duration.

- Docstring of `lammps_pre.state.PreState.get_job_name` (line 390):

    Prefer an explicit PBS name, else label the preset/O2/temperature case.

- Docstring of `lammps_pre.state.PreState.ps_to_steps` (line 398):

    Round requested ps to whole steps using the preset's native timestep.

            Metal dt is already ps; the non-metal branch assumes the fs timestep
            used by the supported real-unit presets. This helper does not validate
            durations or add support for other LAMMPS unit styles.



## lammps_pre.writers

- Docstring of `lammps_pre.writers` (line 1):

    File writers for lammps-pre.

    Generates LAMMPS data files, region include files, and XYZ visualization files.

- Docstring of `lammps_pre.writers._validate_build` (line 16):

    Refuse a retained old build before writing misleading new metadata.

        Legacy build objects without a signature remain accepted. A signed build
        must match geometry settings even when a caller retained it after state
        invalidation; force-field changes alone deliberately remain compatible.
        This compares provenance settings, not array contents: mutable BuildResult
        coordinates are not hashed or revalidated here.


- Comment at line 29, before or on `def write_data_file(build, state, filepath):`:

     ═══════════════════════════════════════════════════════════════
     LAMMPS Data File
     ═══════════════════════════════════════════════════════════════

- Docstring of `lammps_pre.writers.write_data_file` (line 35):

        Write LAMMPS data file.

        Format depends on force field:
          - ReaxFF: atom_style charge (id type q x y z), q=0.0
          - ACE:    atom_style atomic (id type x y z), spin encoding

        Cartesian coordinates and orthogonal bounds are Angstrom. IDs remain
        contiguous with Fe first and O second across both formats; serialization
        changes types/charge columns but never regenerates coordinates. Preset
        masses are amu: both ACE Fe spin types carry Fe mass despite the Mn slot
        label in the potential. All initial ACE Fe is type 1; the input protocol
        assigns fixed/mobile spins later. Charge-style records start neutral and
        rely on QEq during the run. Existing destination files are overwritten.


- Comment at line 69, before or on `f.write(f"# Generated by lammps-pre v{VERSION}\n")`:

     Header

- Comment at line 92, before or on `f.write("Masses\n\n")`:

     Mass comments preserve domain labels for readers, including the two
     ACE Fe spin states that must not be interpreted as distinct elements.

- Comment at line 100, before or on `if entry.atom_style == 'charge':`:

     Atoms section

- Comment at line 129, before or on `def write_regions_inc(build, state, filepath):`:

     ═══════════════════════════════════════════════════════════════
     Region Include File
     ═══════════════════════════════════════════════════════════════

- Docstring of `lammps_pre.writers.write_regions_inc` (line 135):

    Write the four built z boundaries in Angstrom for template inclusion.

        Boundaries come from the validated geometry, not current force-field rc;
        four-decimal output is shared by both oxidation protocols.


- Comment at line 160, before or on `def write_xyz(build, filepath):`:

     ═══════════════════════════════════════════════════════════════
     XYZ Visualization File
     ═══════════════════════════════════════════════════════════════

- Docstring of `lammps_pre.writers.write_xyz` (line 166):

    Write chemical Fe/O coordinates for visualization, not a restart format.

        Ordinary XYZ omits box/PBC, charges, spin types, and molecular connectivity.
        No state is supplied, so this writes the given build without a signature
        check; callers needing current settings must validate before calling.


- Comment at line 189, before or on `def filenames_for_family(family):`:

     ═══════════════════════════════════════════════════════════════
     Write All
     ═══════════════════════════════════════════════════════════════

- Docstring of `lammps_pre.writers.get_filenames` (line 213):

    Return the legacy filenames shared by writers and rendered include paths.

        ACE has distinct data/region/input names; both ReaxFF versions share names
        and therefore need separate directories to avoid overwriting one another.


- Docstring of `lammps_pre.writers.write_input_script` (line 222):

    Validate geometry and render the selected protocol before opening output.

        Template validation errors propagate to the CLI rather than creating an
        apparently successful but unsupported simulation input.


- Docstring of `lammps_pre.writers.write_run_script` (line 239):

    Write an executable PBS launcher; do not submit or run the generated job.

        Rendering checks relevant CPU/grid constraints before opening the file.
        The launcher owns runtime scratch/copyback safety, not this Python writer.


- Docstring of `lammps_pre.writers.write_all` (line 282):

    Preflight templates, then write the five files using one shared geometry.

        A supplied truthy directory overrides state.output_dir. Validation occurs
        before directory creation, but writes are not transactional: filesystem
        failures can leave earlier files present, and existing files are replaced.
        Potential files are external prerequisites and are not copied here.


- Comment at line 290, before or on `from lammpkeeper.domains.fe_oxidation.prep_templates import (`:

     Validate templates before leaving a partially generated runnable directory.


## lammps_pre.templates

- Docstring of `lammps_pre.templates` (line 1):

    LAMMPS input script and PBS run script templates.

    Renders force-field-specific input scripts from PreState parameters.
    Protocols retain the Fe/O production workflow with documented safety repairs;
    rendering alone does not validate a potential or the target site's runtime.

    The multiline bodies are generated artifacts: Python-side documentation stays
    outside them so maintenance notes do not change submitted LAMMPS/Bash inputs.
    These renderers return text only; no solver, scheduler, or shell is executed.

- Comment at line 21, before or on `RESTART_INTERVAL_PS = 10.0`:

     ═══════════════════════════════════════════════════════════════
     Input Script Renderer
     ═══════════════════════════════════════════════════════════════

- Docstring of `lammps_pre.templates.render_input_script` (line 191):

    Validate finite nonnegative ps durations, then select an oxidation protocol.

        Zero-length stages are allowed. Dense-dump duration is checked even for a
        non-ACE preset; ACE clamps the dense interval to total oxidation duration
        inside LAMMPS. Unknown force fields raise instead of guessing a template.
        Geometry freshness is checked by writer callers, not this renderer.
        Boundary text is emitted verbatim; the reflecting z walls require a compatible
        nonperiodic z boundary, and placement still assumes periodic x/y.


- Docstring of `lammps_pre.templates._render_reaxff` (line 420):

    Render reactive minimization, thermal equilibration, and oxidation.

        Real units use fs dt, so requested ps are multiplied by 1000 before rounding
        to steps. The force-field version selects the external potential filename;
        type 1 is Fe and type 2 is O, with QEq every ten steps rather than ACE spin
        swaps. Thermostat damping is rendered as 100 timesteps.

        Static groups and walls use the same region include geometry as ACE. The
        gas-isolating lower wall is removed only for oxidation; the frozen layer
        and upper reflecting wall remain. ``build`` is not dereferenced because
        coordinates and boundaries are read from companion files at runtime.


- Comment at line 573, before or on `def render_run_script(build, state):`:

     ═══════════════════════════════════════════════════════════════
     PBS Run Script Renderer
     ═══════════════════════════════════════════════════════════════

- Docstring of `lammps_pre.templates.render_run_script` (line 579):

    Render the site-specific PBS/MPI launcher and recovery lifecycle.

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


- Comment at line 612, before or on `s.get_processor_grid()`:

     fail before generating an incompatible MPI job

- Comment at line 617, before or on `required = [names['data'], names['regions']]`:

     Input is staged separately; these whitespace-delimited companion names
     include the external potential, which Python's write_all does not supply.

- Comment at line 623, before or on `version = _reaxff_version(entry)`:

     Keep runtime variables aligned with the selected template. ReaxFF's seed
     remains embedded in its input, whereas ACE also passes it on the command.

