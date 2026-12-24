# GEN-4 moved docstrings

The no-comment rule removed every docstring and comment from code that moved in GEN-4. Docstrings of the moved functions and modules are kept here verbatim (from commit ec244c2) so that the physics notes are not lost. Inline comments are in the same commit for the old files.

## lammps_post/analysis.py (now in lammpkeeper/analysis, lammpkeeper/domains/fe_oxidation)

### module docstring

```text
═══════════════════════════════════════════════════════════════
Section 3: Analysis Functions
═══════════════════════════════════════════════════════════════
Numerical analyses that take parsed data and return result dictionaries.
Most species selections accept explicit type unions; the spin analysis
deliberately retains the ACE domain mapping. Missing optional charge data
returns None, while invalid geometry or atom identity raises where checked.

Time-series results use picoseconds, assuming caller-supplied dt_fs is valid
for the represented steps. Most population analyses use absolute dump steps;
MSD and the ID-resolved penetration profile instead start at the first frame.
Spatial analyses assume Angstrom coordinates. Position-based slab metrics
use the supplied z coordinates without unwrapping or following a moving
surface unless explicitly stated. Empty-selection behavior is metric-specific.
These routines do not infer or convert units; caller/reader metadata must supply
literal Cartesian columns, valid types and the intended timestep convention.
Validation is local to each metric, not a general certification of input data.

Dependencies:
  Required : numpy
  Optional : scipy.spatial.cKDTree (loaded when finding RDF/O2 candidates)
═══════════════════════════════════════════════════════════════
```

### _type_ids

```text
Return a nonempty immutable union of positive integer type IDs.

Reject booleans rather than accepting their integer representation. Repeated
IDs collapse to one member; no element or force-field inference is attempted.
``name`` identifies the caller's selection in validation errors.
```

### _typed_cell

```text
Validate an explicit Box and all retained compatibility geometry copies.

Bare legacy bounds/tilt never opt into triclinic interpretation. Exact
agreement is required: compatibility arrays describe the very same cell,
not an independently fitted or approximately equivalent lattice. A retained
``triclinic`` boolean claims nonorthogonal geometry, not format provenance.
Numerical analyses also enforce the core geometry's condition/scale limits
and a representable inverse volume; extreme valid metadata is not permission
to publish overflowed distances or density normalization.
```

### _cell_periodic

```text
Resolve typed PBC without guessing unknown triclinic boundary flags.

``fallback`` is caller-owned legacy policy, used only for absent cells or
orthogonal cells with unresolved flags. An explicit mask cannot resolve an
unknown tilted cell here: the authoritative Box must first be updated.
Orthogonal RDF's historical z-only override is handled by its caller.
```

### _guard_slab_frame

```text
Reject unsupported typed or retained tilted slab geometry visibly.

Bare legacy frames without tilt retain their old coordinate-only path;
this helper does not validate every such frame's bounds or z values.
```

### _orthogonal_box

```text
Return finite orthogonal bounds and their three positive side lengths.

Check both the bounds shape and retained tilt metadata: a (3, 2) bounds
array alone does not prove orthogonality. Tilt already discarded upstream
cannot be recovered here. ``analysis`` supplies context for visible errors.
```

### _require_finite_charges

```text
Reject nonfinite contributing charges; keep empty selections valid.
```

### _require_finite_z

```text
Reject nonfinite z of atoms that contribute to an analysis.

A NaN/Inf coordinate has an unknown location, so the atom is neither inside
nor outside any slab, band or histogram range; dropping it would silently
dilute fractions or lose counts. Callers pass only the selected population,
so unrelated species and empty selections stay valid.
```

### _is_real

```text
Return True for a real Python/NumPy number; bool and str are not numbers here.
```

### _finite_param

```text
Return ``value`` as a finite float, or raise ValueError naming the parameter.

``positive`` also requires value > 0 (timesteps). Booleans and strings are
rejected so a flag or a text value is never read as a number.
```

### _dt_param

```text
Validate a timestep in femtoseconds: finite and strictly positive.

Zero, negative or nonfinite values give a degenerate or reversed time axis.
```

### _range_param

```text
Validate an optional ``(lo, hi)`` pair: two finite reals with lo < hi.

Return a float tuple, or None when ``z_range`` is None. Inclusivity of the
ends stays with the caller. A reversed or NaN range would select nothing
and report zeros, so it raises.
```

### _count_param

```text
Validate a positive integer count (bool, float and str are rejected).
```

### analyze_charge_evolution

```text
Track the evolution of Fe atomic partial charges over time.
Intended for ReaxFF partial charges; mechanically requires only a 'q' column.

In ReaxFF simulations, Fe atoms gain positive charge upon oxidation.
This function tracks:
- Average Fe charge within each frame
- Maximum Fe charge (most oxidized atom)
- Count and fraction of "oxidized" Fe atoms (charge > q_thr)

The default charge cutoff is a domain heuristic, not a formal oxidation
state or a phase classifier; partial charges depend on the force field.
Selection is repeated per frame, so type changes and slab entry/exit alter
the population. Empty selections produce zero statistics and fractions.
A requested z restriction requires a z column; otherwise ValueError is raised
before consuming frames, even when charge data are absent.
Slab endpoints are inclusive; charges equal to q_thr are not oxidized.
Without a z restriction neither a Box nor orthogonality is required.
Nonfinite charges in the selected type/slab population raise ValueError, as
does nonfinite z of a selected-type atom when z_range is given.

Args:
    frames:  list[dict] — Parsed trajectory frames from parse_dump
    col_idx: dict       — Column name -> index mapping
    dt_fs:   float      — Timestep in femtoseconds (0.25 for ReaxFF)
    z_range: tuple or None — (zlo, zhi) to restrict analysis to a z-slab
    q_thr:   float      — Charge threshold for "oxidized" classification (e)
    fe_type: int or iterable[int] — Explicit metal species type(s).

Returns:
    dict with keys:
        'time'         : np.array — Time in picoseconds
        'avg'          : np.array — Average Fe charge per frame
        'max'          : np.array — Maximum Fe charge per frame
        'n_oxidized'   : np.array — Count of Fe atoms with q > q_thr
        'n_total_fe'   : np.array — Total Fe atom count per frame
        'frac_oxidized': np.array — Fraction of oxidized Fe atoms
        'q_thr'        : float    — Charge cutoff (e) that defined "oxidized"
    Returns None if no charge column is found.
```

### analyze_charge_z

```text
Compute the z-direction charge distribution for a single frame.
Intended for ReaxFF partial charges; requires the 'q' column.

Divides the simulation box along the z-axis into bins and computes:
- Average Fe charge in each bin (shows where oxidation is occurring)
- O atom count in each bin (shows O penetration profile)

Charge/count overlap can highlight candidate reaction regions, but does
not establish bonding or an oxide phase. Coordinates are binned as supplied;
bins exclude the upper box boundary with the digitize convention used here.
Empty metal bins report zero mean charge, distinguished by fe_count == 0.
If type selections overlap, the metal branch takes precedence for counts.
Nonfinite metal charges in valid bins raise ValueError; charges of count-only
species and atoms outside the bins do not contribute and are not validated.
Nonfinite z of any metal or count-only selected atom raises ValueError.

Args:
    frame:   dict — A single frame from parse_dump output
    col_idx: dict — Column name -> index mapping
    z_bins:  int  — Number of bins along z-axis (default: 50)
    fe_type, o_type: int or iterable[int] — Explicit species type(s).

Returns:
    dict with keys:
        'z'         : np.array — Bin center positions (Angstroms)
        'fe_charge' : np.array — Average Fe charge per bin
        'fe_count'  : np.array — Number of Fe atoms per bin
        'o_count'   : np.array — Number of O atoms per bin
    Returns None if charge or z columns are missing.
```

### _check_rdf_image_range

```text
Raise ValueError when a periodic coordinate lies more than 2**45 box
lengths from the box origin (the core.geometry image limit).

Beyond it float64 cannot resolve a position within the cell, so a pair
could be counted or lost depending on rounding. Both RDF pair backends
call this with the same inputs, so they accept and reject identically.
```

### _rdf_candidate_pairs

```text
(ia, ib, weight) for every (a, b) pair whose minimum-image distance may be
below r_max, found with an orthogonal periodic cKDTree. Return None without
scipy or for a tilted Box; callers must then enumerate pairs themselves.

The search radius carries a small margin, so the result is a superset of
the pairs the brute-force loop would bin. Explicit pbc overrides the legacy
x/y-periodic, optional-z convention. Each nonperiodic axis gets a padded
box larger than its coordinate span, so no wrapped image enters the cutoff.
Legacy RDF callers omitting pbc retain their original behavior.
Callers supply finite, nonempty position arrays and validated bounds/cutoff;
this private helper does not perform the public analyses' full validation.

For same_species, each unordered pair is returned once with weight 2: the
brute-force loop sees (i, j) and (j, i), whose minimum-image distances are
bitwise equal (the displacement only changes sign).
```

### compute_rdf

```text
Compute the radial distribution function g(r) between two atom types.

The RDF describes how atomic density varies as a function of distance
from a reference atom. It reveals characteristic bond lengths and
coordination shells. Approximate Fe-O first-shell comparison markers are:
    - ~1.76 A → amorphous FeO
    - ~1.95 A → Fe₂O₃ (hematite)
    - ~2.06 A → Fe₃O₄ (magnetite)
    - ~2.16 A → FeO (wustite)

These distances are contextual guides, not unique phase fingerprints:
temperature, strain, disorder and mixed phases can shift/overlap peaks.

Algorithm:
1. For each reference atom of type_a, compute distances to all type_b atoms
2. Apply minimum image convention on explicitly periodic axes
3. Histogram the distances into radial bins
4. Normalize each frame by N_a * shell_vol * (N_b / V), then take the
   arithmetic mean of those instantaneous RDFs. Equal frame weighting is
   appropriate for equally sampled configurations, including changing volume
   or populations; this is not a pooled-pair/exposure-weighted estimator.
   Same-species histograms count both ordered directions, with no extra /2.
   Using rho_b=N_b/V gives the finite-N ideal-gas plateau (N_b-1)/N_b
   for identical selections. Nonperiodic boundaries use the same global
   density convention, without a finite-boundary shell-volume correction.

For orthogonal cells with scipy, a periodic cKDTree finds pairs within r_max and
their distances are recomputed with the same minimum-image formula as the
brute-force fallback (used without scipy), so both paths bin identically.
Typed triclinic cells use exact nearest-lattice MIC and complete row-wise
NumPy pairs, without a triclinic cKDTree backend. The distance is the nearest
cell image, not a sum over repeated images. The caller must choose a cutoff
suitable for the periodic cell. The count is complete only below
``r_complete``, half the shortest nonzero periodic lattice vector (min L/2
over periodic axes for orthogonal cells): beyond it a second image within
the cutoff is missed and g(r) is undercounted. A cutoff above r_complete
is kept (ADR-0003 estimator) but warns, and the result reports r_complete
so plots and exports can mark the incomplete range (REV-ANALYSIS-7).
Exactly coincident pairs and r == r_max are excluded in both paths.
Empty species frames warn and do not enter the average; if none contribute,
the returned g array is zero and n_frames is zero. Overlapping, unequal
type unions retain directed A-to-B counting rather than the identical-set
optimization; zero-distance self contributions are still excluded.

Args:
    frames:     list[dict] — Trajectory frames
    col_idx:    dict       — Column index mapping
    type_a:     int or iterable[int] — Reference type(s), selected each frame.
    type_b:     int or iterable[int] — Target type(s), selected each frame.
    r_max:      float      — Maximum radial distance in Angstroms (default: 6.0)
    n_bins:     int        — Number of histogram bins (default: 200)
    max_frames: int        — Use only the last N frames for averaging (default: 20)
    label_a:    str        — Name of reference species for plot labels
    label_b:    str        — Name of target species for plot labels
    z_pbc:      bool       — Apply PBC in z-direction (default: False).
                             Set to False for slab geometries (boundary p p f).
    pbc:        three bools or None — Explicit lattice-vector flags must
                agree with known Box metadata. None uses resolved flags for
                a tilted Box. For orthogonal inputs None means
                (True, True, z_pbc); if a typed Box has resolved flags that
                differ from it, ValueError is raised (REV-ANALYSIS-9).
                Triclinic Box flags must already be resolved.

Returns:
    dict with keys:
        'r'        : np.array — Bin center distances (Angstroms)
        'g'        : np.array — Normalized RDF values g(r)
        'label'    : str      — Pair label (e.g., 'Fe-O')
        'n_frames' : int      — Number of frames used in averaging
        'frame_window' : dict — The frames selected for averaging, before
                                empty-species frames are dropped:
                                'first_step'/'last_step' (dump timesteps,
                                None when no frame is selected), 'n_frames'
                                (selected count) and 'selection' ('last'
                                when the trajectory was truncated to its
                                last max_frames frames, 'all' otherwise).
                                describe_frame_window() renders it.
        'r_max'    : float    — The cutoff used.
        'r_complete' : float  — Smallest nearest-image limit over the
                                contributing frames (inf without a
                                periodic axis, None with no frame); g is
                                complete only for r below it.
```

### rdf_incomplete_from

```text
Return r_complete when it is below the RDF's r_max, else None.

Older cached results without r_max/r_complete, and results whose count is
complete (r_max <= r_complete, or no periodic axis), return None.
```

### describe_frame_window

```text
Render a compute_rdf frame_window as 'last 20 frames (steps 3400–3587)'.

'all N frames' marks an untruncated trajectory; a window with no frames
renders as '0 frames'. This describes which frames were selected, not
whether they are equilibrated.
```

### compute_oar

```text
Compute the Oxygen Absorption Rate (OAR) over time.

OAR is defined as the fraction of O atoms that have penetrated below
the Fe surface z-coordinate. An OAR of 0.5 means 50% of O atoms are
below the surface. Despite the historical name "rate", this is an
instantaneous population fraction, not a time derivative or reaction flux.
The fixed surface and instantaneous selected population define the metric;
an empty population returns zero. No boundary wrapping or bond test is used.
Nonfinite z of a selected atom raises ValueError rather than diluting the fraction.

Args:
    frames:  list[dict] — Trajectory frames
    col_idx: dict       — Column index mapping
    z_surf:  float      — z-coordinate of the Fe surface (Angstroms)
    dt_fs:   float      — Timestep in femtoseconds
    o_type:  int or iterable[int] — Oxygen species type(s).

Returns:
    dict with keys:
        'time'       : np.array — Time in picoseconds
        'oar'        : np.array — Oxygen absorption rate (0 to 1)
        'n_absorbed' : np.array — Count of O atoms below surface
        'n_total'    : np.array — Total O atom count per frame
```

### compute_or

```text
Compute the Oxidation Rate (OR) partial-charge proxy, intended for ReaxFF.

OR is the fraction of Fe atoms whose partial charge exceeds q_thr.
Unlike OAR (which counts O positions), OR uses a partial-charge threshold.
It is a force-field-dependent oxidation proxy, not proof of a formal charge,
chemical bond or oxide phase, and is not a time derivative. Selection and
its denominator are recomputed per frame; empty selections return zero.
As in charge evolution, a requested z restriction requires a z column;
otherwise ValueError is raised before consuming frames, even without charge
data. Slab endpoints are inclusive; the charge threshold is strict.
Without that restriction this is a pure scalar-charge population fraction,
independent of box shape; only the z-restricted variant requires a slab.
Nonfinite charges in the selected type/slab population raise ValueError, as
does nonfinite z of a selected-type atom when z_range is given.

Args:
    frames:  list[dict] — Trajectory frames
    col_idx: dict       — Column index mapping
    dt_fs:   float      — Timestep in femtoseconds
    q_thr:   float      — Charge threshold for oxidized Fe (default: 0.3 e)
    z_range: tuple or None — Optional (zlo, zhi) to restrict analysis
    fe_type: int or iterable[int] — Explicit metal species type(s).

Returns:
    dict with keys:
        'time' : np.array — Time in picoseconds
        'or'   : np.array — Oxidation rate (0 to 1) per frame
        'q_thr': float    — Charge cutoff (e) that defined "oxidized"
    Returns None if no charge column is available.
```

### analyze_penetration

```text
Track oxygen atom penetration depth into the Fe slab over time.

Monitors three quantities:
1. Deepest O position: the minimum O z per frame, returned as 'o_min_z';
   the depth (surface_z - o_min_z) is left to consumers.
2. Adsorbed O count: O atoms more than NEAR_SURFACE_A (3.0 A) below
   the surface z-coordinate.
3. Near-surface O count: O atoms within NEAR_SURFACE_A of the surface
   (in the reaction zone but not yet fully absorbed).

The surface is fixed, and positions are not unwrapped. The function returns
min_O_z rather than a derived depth; consumers subtract it from surface_z.
An empty selection gives NaN for that position but zero counts/fractions.
The adsorbed and near-surface bands are disjoint, with all other atoms
remaining in the total-population denominator.
The shared lower band edge belongs to near-surface, while its upper edge
is excluded. A minimum z above the surface is retained, not clipped.
Nonfinite z of a selected atom raises ValueError rather than diluting fractions.

Args:
    frames:    list[dict] — Trajectory frames
    col_idx:   dict       — Column index mapping
    surface_z: float      — z-coordinate of the Fe surface (Angstroms)
    dt_fs:     float      — Timestep in femtoseconds
    o_type:    int or iterable[int] — Oxygen species type(s).

Returns:
    dict with keys:
        'time'              : np.array — Time in picoseconds
        'o_min_z'           : np.array — Minimum O z-coordinate per frame
        'n_adsorbed'        : np.array — O atoms below surface_z - NEAR_SURFACE_A
        'n_near_surface'    : np.array — O atoms within 3 A of surface
        'n_total_o'         : np.array — Total O atom count
        'frac_adsorbed'     : np.array — Fraction below surface_z - NEAR_SURFACE_A
        'frac_near_surface' : np.array — Fraction of O near surface
        'surface_z'         : float    — The surface z used
```

### analyze_penetration_trend

```text
Compute smoothed O penetration trend metrics over time.

Provides the same fundamental metrics as analyze_penetration() but adds
running-average smoothing for cleaner trend visualization. Designed for
single-panel line graphs of the selected coordinate-based observables.

Here adsorption means strictly below surface_z, unlike the deeper offset
band in analyze_penetration(). Depth is clipped at zero when all selected
atoms are above the surface. Statistics describe each instantaneous
population, not fixed atom identities. Nonfinite z of a selected atom raises
ValueError. Smoothing averages frame samples,
not physical-duration intervals, and propagates NaNs across its window.

Args:
    frames:    list[dict] — Trajectory frames
    col_idx:   dict       — Column index mapping
    surface_z: float      — z-coordinate of the Fe surface (Angstroms)
    dt_fs:     float      — Timestep in femtoseconds
    o_type:    int or iterable[int] — Oxygen species type(s).
    window:    int or None — Smoothing window size (auto if None)

Returns:
    dict with keys (all arrays have the same length as frames):
        'time'                : np.array — Time in ps
        'adsorption_ratio'    : np.array — Fraction of O below surface (smoothed)
        'adsorption_ratio_raw': np.array — Raw fraction (unsmoothed)
        'mean_o_z'            : np.array — Mean O z-position (smoothed)
        'mean_o_z_raw'        : np.array — Raw
        'std_o_z'             : np.array — O z-distribution width (smoothed)
        'std_o_z_raw'         : np.array — Raw
        'max_depth'           : np.array — Max penetration depth (smoothed)
        'max_depth_raw'       : np.array — Raw
        'surface_z'           : float
        'window'              : int      — Smoothing window used (clamped to the
                                           number of frames; equal to n means no smoothing)
    Returns None if no O atoms found.
    Frames without selected atoms retain NaN spatial/ratio measurements.
```

### _smooth

```text
Keep sample alignment with an endpoint-padded moving average.

Do not impute missing measurements: a NaN contaminates every window
containing it. A series no longer than the window is returned unsmoothed.
```

### _density_options

```text
Validate density-profile bin count and optional explicit z range.

Return ``(n_bins, (zlo, zhi) or None)`` as plain Python numbers. The bin
count must be a real integer type >= 1 (bool, float and string are rejected
even when integral, so a count is never guessed). An explicit range needs
two finite real endpoints with zlo < zhi; equal or reversed endpoints give
zero/negative bin widths and NaN/inf densities, so they raise instead.
```

### compute_density_profile

```text
Compute the z-direction number density profile rho(z), averaged
over all trajectory frames.

The density profile reveals the layered structure of the simulation:
- Fe slab: high density in the bulk region
- Fe surface: density drop-off at the slab edges
- Oxide layer: overlap of Fe and O density at the interface
- Gas phase: low O density above the surface

Density is computed as: rho(z) = N_atoms_in_bin / (Lx * Ly * dz)
where Lx*Ly is the cross-sectional area and dz is the bin width.
Units: atoms/Angstrom^3.

All frames share fixed laboratory-z bin edges, spanning the union of box
bounds when no range is given. Each histogram is divided by its own frame's
cross-sectional area before arithmetic averaging: this is a mean of
instantaneous densities, not total counts divided by a mean volume.
Empty selected populations still contribute a zero-density frame. Coordinates
outside the range are excluded; the last histogram bin includes its upper
endpoint, unlike analyze_charge_z. No wrapping, comoving rescaling or boundary
correction is performed. Only orthogonal boxes are accepted. Callers must
supply a usable range for an empty trajectory. An invalid n_bins or
explicit z_range raises ValueError before any frame is read: n_bins must
be an integer >= 1 and an explicit z_range two finite numbers with
zlo < zhi. An automatic range must have positive, finite thickness, which
is checked after the frame boxes are validated. Nonfinite z of any
selected atom raises ValueError: it is not an "outside the range" atom.

Args:
    frames:       list[dict] — Trajectory frames
    col_idx:      dict       — Column index mapping
    z_range:      tuple or None — (zlo, zhi) range; auto-detected if None
    n_bins:       int   — Number of z-bins (default: 200)
    species_type: int, iterable[int] or None — Species type(s); None selects all.
    species_name: str   — Label for this species (used in plot legends)

Returns:
    dict with keys:
        'z'        : np.array — Bin center z-coordinates (Angstroms)
        'density'  : np.array — Average number density (atoms/A^3)
        'species'  : str      — Species label
        'n_frames' : int      — Number of frames averaged over
```

### detect_o2_dissociation

```text
Track O₂ molecule dissociation over time by detecting O-O bonds.

This is a distance-cutoff pair heuristic, not chemical bond order or a
maximum-cardinality matching. Eligible pairs are assigned globally by
shortest distance; each selected atom belongs to at most one pair.
Unassigned atoms are reported as "dissociated" for API compatibility.

Algorithm:
1. Extract all O atom positions for each frame
2. Find periodic candidate pairs using scipy.cKDTree when available and
   N > 20, or a row-wise brute-force search as fallback.
3. Recompute MIC distances on exactly the periodic axes, apply the strict
   distance < bond_cutoff criterion, and use one global shortest-first
   greedy pairing rule. Equal distances are ordered by IDs (or canonical
   coordinates without IDs), independently of input row order or backend.
4. Unpaired O atoms are classified as "dissociated"

These instantaneous counts do not track molecule identities or establish
chemical reaction events without independent evidence.

Args:
    frames:      list[dict] — Trajectory frames
    col_idx:     dict       — Column index mapping
    bond_cutoff: float      — Maximum O-O distance to consider bonded (A)
    dt_fs:       float      — Timestep in femtoseconds
    o_type:      int or iterable[int] — Types selected independently per frame.
    pbc:         three bools — Periodic axes; default retains legacy slab PBC.

Only supplied orthogonal (3, 2) bounds without retained tilt are supported.
Invalid settings, selected positions or selected
IDs fail visibly. Empty selections retain a time point with zero counts.
IDs, when present, determine tie order; counts do not follow a fixed cohort.
Distinct IDs at coincident positions are eligible under this distance-only
rule (unlike RDF, which drops zero distances); pairing does not certify a
physically plausible bond length.

Returns:
    dict with keys:
        'time'            : np.array — Time in picoseconds
        'n_o2'            : np.array — Number of O₂ molecules per frame
        'n_dissociated'   : np.array — Number of unpaired O atoms
        'n_total_o'       : np.array — Total O atom count
        'frac_in_o2'      : np.array — Fraction of O atoms in O₂ (0 to 1)
        'frac_dissociated': np.array — Fraction of dissociated O atoms
```

### analyze_spin_evolution

```text
Track the evolution of magnetic spin populations over time. ACE-only.

In ACE simulations of magnetic iron oxides (e.g., Fe₃O₄ magnetite),
Fe atoms are classified by their spin state:
  - Type 1 = Fe_up   (ACE spin-state label, not an assumed majority)
  - Type 2 = Fe_down (ACE spin-state label via the 'Mn' proxy slot)
  - Type 3 = O       (oxygen, non-magnetic)

The convention is defined in common.mapping (Bienvenu et al., npj Comput.
Mater. 11, 81, 2025). In the committed regular_MD fixture there are 64
type-1 Fe slots and 128 type-2 Mn proxy slots: Fe_down is the majority and
n_up/n_total_Fe = 64/192 = 1/3. This is a measured fixture population, not
a general assignment of crystallographic sites to spin labels. An ideal
8:16 antiparallel site population gives 1/3 OR 2/3 under reversed spin
encoding. Counts alone do not establish magnetic order or an oxide phase.

MC atom/swap moves may change these labels during a simulation; population
histories alone cannot establish equilibration of the magnetic structure.

This counts instantaneous labels, not persistent spin histories or spatial
correlations. total_atoms here is the sum of the three recognized ACE
populations, not any additional/unrecognized types. Empty denominators
produce zero fractions; no magnetic moment magnitudes are inferred.

Args:
    frames:  list[dict] — Trajectory frames
    col_idx: dict       — Column index mapping
    dt_fs:   float      — Timestep in femtoseconds

Returns:
    dict with keys:
        'time'          : np.array — Time in picoseconds
        'n_up'          : np.array — Count of spin-up Fe (type 1)
        'n_down'        : np.array — Count of spin-down Fe (type 2)
        'n_o'           : np.array — Count of O atoms (type 3)
        'total_fe'      : np.array — Total Fe count (up + down)
        'total_atoms'   : np.array — n_up + n_down + n_o (recognized ACE types only)
        'up_fraction'   : np.array — n_up / total_fe (0 to 1)
        'down_fraction' : np.array — n_down / total_fe
        'o_fraction'    : np.array — n_o / total_atoms
```

### sorted_atoms

```text
Validate every frame ID and return rows/IDs in common sorted order.

Whole-frame uniqueness is necessary even for a smaller tracked cohort:
searchsorted must identify one unambiguous row for every selected ID.
```

### analyze_stage_performance

```text
Extract stage-wise wall-clock time breakdown from parsed log data.

Multi-stage simulations (e.g., minimize → equilibrate → production)
have separate 'Loop time' values for each 'run' command. This function
returns the accumulated wall time per stage for performance analysis.

Aggregation belongs to the parser: this accessor returns its mapping
unchanged (not a copy), and None when the mapping is absent or empty.

Args:
    log_data: dict or None — Output from parse_log()

Returns:
    dict[str, float] — Stage name -> wall time in seconds.
    Returns None if no stage timing information is available.
```

### analyze_structure

```text
Analyze the final (relaxed) structure from a LAMMPS data file.

Computes z-resolved statistics for each atom type: count, z-range
(min/max/mean). These are descriptive per-type extents, not automatic
interface detection or certification of crystallographic ordering.
Coordinates are used as stored, without periodic wrapping or species unions.
z_fixed and z_surface are compatibility parameters and do not change these
statistics; corresponding annotations are handled by plotting code.
This array-only API has no geometry metadata to validate: tilted-slab
rejection, when needed, belongs to the caller before extracting this array.

Args:
    atoms_array: np.array shape (N, 5) — [id, type, x, y, z]
    z_fixed:     float or None — z-coordinate of the fixed layer boundary
    z_surface:   float or None — z-coordinate of the Fe surface

Returns:
    dict[int, dict] — Type ID -> {'count', 'z_min', 'z_max', 'z_mean'}
    Returns None if atoms_array is empty.
```

### analyze_penetration_profile

```text
Detailed oxygen penetration profiling: tracks per-atom O trajectories,
z-distribution evolution, and adsorption timeline.

Columns follow the sorted union of selected atom IDs across all frames.
Missing atoms (or atoms outside the instantaneous species selection) are
NaN; no frames are dropped. The surface is the requested percentile of
selected metal z-coordinates, with NaN and a warning if none are present.
"Crossing" times are first observed below-surface times, including atoms
initially below it; missing samples do not imply an interpolated crossing.

Unlike the fixed initial MSD cohort, type membership is evaluated in every
frame and an ID may enter or leave the instantaneous selection. The percentile
surface is a moving coordinate-based proxy, not a local interface mesh. Coordinates
are not unwrapped, so this slab metric requires a consistent z convention.
initial_cross_times separates initial-population observations from later
arrivals; n_o is the union size, not a suitable initial-cohort denominator.
A moving percentile may pass a stationary atom; therefore a first-below
observation is not necessarily transport through a stationary material plane.

This provides the raw data for four visualization modes:
  1. Individual O atom z-trajectories (spaghetti plot)
  2. O density kymograph (z vs time heatmap)
  3. z-distribution evolution (ridge/waterfall plot)
  4. O adsorption timeline (cumulative surface crossing)

Args:
    frames:              list[dict] — Trajectory frames
    col_idx:             dict       — Column index mapping
    dt_fs:               float      — Timestep in femtoseconds
    o_type:              int or iterable[int] — Oxygen species type(s).
    surface_percentile:  float      — Percentile of Fe z-coords for surface (default 95)
    fe_type:             int, iterable[int] or None — Explicit surface species.
                         None retains legacy selection of all non-oxygen types.

Returns:
    dict with keys:
        'time'       : np.array shape (N,)       — Time in ps
        'o_z_traj'   : np.array shape (N, N_o)   — ID-aligned z, NaN if absent
        'o_ids'      : np.array shape (N_o,)     — O atom IDs (for tracking)
        'surface_z'  : np.array shape (N,)       — Fe surface z per frame
        'min_o_z'    : np.array shape (N,)       — Deepest O z per frame
        'n_o'        : int                       — Number of distinct selected IDs (union)
        'n_initial_o': int                       — Initial selected population
        'n_present_o': np.array shape (N,)       — Selected population per frame
        'cross_times': np.array                  — Time (ps) each O first crossed surface
        'initial_cross_times': np.array          — First-below times for initial IDs only
    Returns None if no O atoms found or fewer than 2 frames.
```

## lammps_post/references.py (now in lammpkeeper/domains/fe_oxidation/references.py)

### module docstring

```text
═══════════════════════════════════════════════════════════════
Reference Crystal Structures for RDF Comparison
═══════════════════════════════════════════════════════════════
Computes ideal g(r) from known crystal structures of iron and
iron oxide phases. Used for overlaying reference RDFs on top of
MD-computed g(r) to compare candidate local environments. Similar peak
positions alone do not establish an oxide phase, magnetic order or purity.

Two sources of crystal data:
  A. Built-in database — hardcoded from experimental refinements
  B. CIF file import  — bounded ordered/unit-site subset from local files or COD

Built-in phases:
  - alpha-Fe   (BCC, Im-3m, a = 2.87 Å)
  - FeO        (wustite, rocksalt, Fm-3m, a = 4.326 Å)
  - Fe2O3      (hematite, corundum, R-3c, a = 5.038 Å, c = 13.772 Å)
  - Fe3O4      (magnetite, inverse spinel, Fd-3m, a = 8.396 Å)

CIF import supports:
  - Local .cif files
  - Crystallography Open Database (COD) by ID:
      e.g., parse_cif('cod:9009768') fetches Fe3O4 from COD

No external dependencies beyond numpy — CIF parsing and symmetry
expansion are implemented from scratch.
This is a lightweight CIF reader, not a complete crystallographic parser:
explicit unsupported occupancy/disorder is rejected, not weighted or resolved.
Arbitrary CIF syntax and general symmetry algebra are not modeled. Built-in
cells describe ideal periodic positions without thermal motion, defects, spin
assignments or force-field-dependent relaxation.
═══════════════════════════════════════════════════════════════
```

### _cubic_cell

```text
Return row lattice vectors for a cubic cell with side length a in Å.
```

### _hexagonal_cell

```text
Return row vectors for a hexagonal cell, with lengths a/c in Å.

The second in-plane vector makes 120 degrees with the first; the c vector
is perpendicular to that plane, matching the hematite hexagonal setting.
```

### _cell_from_params

```text
Build row lattice vectors from lengths in Å and angles in degrees.

Place a along x and b in the xy plane, choosing positive c_z. alpha,
beta and gamma are respectively the b-c, a-c and a-b angles. Every length
must be a finite positive number and every angle a finite number strictly
between 0 and 180 degrees; the three angles must also describe a cell of
positive volume, i.e. ``1 - cos²α - cos²β - cos²γ + 2 cosα cosβ cosγ > 0``
(each angle smaller than the sum of the other two and the three summing
to less than 360 degrees). The residual is compared against 1e-12 rather
than 0 so that exact boundary triples such as 120/120/120, whose residual
rounds to about +1e-15, are rejected too. Bools, numpy bools and strings
are not numbers here. Anything else raises ValueError naming the
offending parameter; no value is clipped or defaulted.
```

### _frac_to_cart

```text
Convert fractional row coordinates via lattice vectors stored as rows.

Both a single length-three position and an (N, 3) array use ``frac @ cell``;
the returned length unit is the unit of the supplied cell (normally Å).
```

### _parse_symop

```text
Parse one CIF xyz symmetry operator into (rotation, translation).

The grammar is the conventional one: exactly three comma-separated
components; each component is a sum of terms where a term is a signed
coordinate (``x``, ``-y``, ``+z``, optionally with an integer coefficient
such as ``2*x``) or a signed numeric translation (``1/2``, ``0.5``,
``.25``, ``1``). Case and whitespace are ignored; every term after the
first must carry its own sign, and nothing else may appear. The rotation
part must be unimodular (determinant +1 or -1), which every space-group
operation is in lattice coordinates; a singular or scaled operator is not
a symmetry operation and is rejected rather than applied.

Raises ValueError naming the operator, the component and the offending
text for anything outside that grammar. No eval is involved.
```

### _apply_symop

```text
Apply a symmetry operation string (e.g., '-x, y+1/2, -z+1/2') to
fractional coordinates. Returns the new fractional position, which may lie
outside the unit cell; wrapping and duplicate handling belong to
_expand_symmetry.

The operator is parsed by _parse_symop, so a malformed or non-unimodular
operator raises ValueError instead of silently contributing zero.
```

### _cif_site_declarations

```text
Locate unquoted site constraints anywhere in the bounded CIF token stream.

Tags may share a physical line with other scalar items. Quoted values,
comments and column-one semicolon text are not declarations. This lexical
association guard does not interpret other CIF categories or validate them.
```

### _cif_site_fields

```text
Tokenize one guarded site row, retaining quotes and ignoring inline comments.

Quoted fields end only at a matching quote followed by whitespace or EOF;
backslashes are literal, not shell escapes. This handles simple line-based
CIF fields, not semicolon text or values split over multiple source lines.
Retained quotes distinguish an unquoted '.' marker from a literal code.
```

### _cif_unquote

```text
Remove one balanced pair of CIF field quotes, leaving marker meaning to callers.
```

### _validate_cif_site_constraints

```text
Require a unit-weight reference site without coded disorder before expansion.

Missing occupancy retains legacy unit-site compatibility. Explicit nominal
occupancy must be exactly one in decimal arithmetic: no float rounding or
tolerance may turn a partial site into a full atom. Digit uncertainties are
accepted syntactically but are not propagated or used to fit a unit value.
Coded/unknown disorder is unsupported, not declared physically invalid.
```

### _symop_loop_row

```text
Return the operator text of one symmetry-loop row (quotes and id removed).
```

### parse_cif

```text
Parse a CIF file to extract crystal structure data.

Supports:
  - Local file path: parse_cif('/path/to/file.cif')
  - COD ID:          parse_cif('cod:9009768')

For COD IDs, downloads from http://www.crystallography.net/cod/<ID>.cif.

Returns a crystal dict compatible with CRYSTAL_DB format:
    {'name': str, 'cell': 3x3 array, 'atoms': [(elem, [fx,fy,fz]), ...]}
Returns None for a missing source, failed COD fetch, missing cell lengths
or absent usable atom rows; local file read errors may propagate. Raises
ValueError for an invalid cell (a present but non-numeric length or angle,
or lengths/angles that cannot form a cell: 'CIF cell parameters are
invalid: ...'). Raises ValueError when symmetry cannot be established:
supply explicit symmetry operations, or declare P1. A named non-P1 group alone is not expanded from
a space-group database. Unsupported occupancy/disorder or ambiguous guarded
site input also raises, with source/line and site metadata where available;
no partially filtered crystal is returned.

Uses the first atom-site loop with fractional coordinates. Missing occupancy
retains legacy unit-site compatibility; explicit finite nominal occupancy
must equal one exactly, including optional digit uncertainty syntax. No
uncertainty or partial-site weights are propagated. Disorder fields accept
only the unquoted '.' not-applicable marker, not coded/unknown alternatives.
Relevant metadata outside the imported loop is rejected rather than ignored.

Atom-site headers are case-insensitive. Guarded rows require complete simple
line-based fields (including quotes and inline comments); unguarded rows keep
the legacy whitespace subset. Numeric coordinate uncertainties are stripped;
absent angles default to 90 degrees, while a present but non-numeric angle
raises ValueError. Anisotropic motion, multiple data blocks and
sophisticated multiline CIF constructs are not interpreted. Symmetry-loop
matching retains its legacy subset; every symmetry-loop row found is
validated as an operator (an invalid row raises ValueError), but the
declared space group is not checked against the operators. Cell lengths
and angles are validated; fractional coordinates are not range- or
finiteness-checked here.
```

### _get_value

```text
Read the first scalar tag value, accepting simple quoted tokens.

Matching is case-insensitive and line-based; a missing tag yields None.
This helper does not decode CIF semicolon-delimited multiline fields.
```

### _strip_uncertainty

```text
Convert a CIF number without its parenthetical uncertainty suffix.

Missing/unparseable values (including CIF '.' and '?') return None,
leaving callers to distinguish required fields from optional defaults.
```

### _cell_param

```text
Return the CIF cell tag as a float with any uncertainty stripped, or
``default`` when the tag is absent; raise ValueError when the tag is
present but not a number.
```

### _lattice_image_offsets

```text
Integer lattice translations that can bring a site pair within r_max.

The displacement between two sites is ``(f + n) @ cell`` with the
fractional difference ``f`` wrapped to [-0.5, 0.5] and ``n`` an integer
vector. Its component along the normal of the plane spanned by the other
two lattice vectors is ``(f_i + n_i) * w_i``, where ``w_i = V / |a_j x a_k|``
is the perpendicular width of the cell along lattice direction i. A
distance below r_max therefore needs ``|n_i| < r_max / w_i + 1/2`` on every
axis, so the box ``|n_i| <= ceil(r_max / w_i + 1/2)`` contains every image
that can contribute, for any cell shape. Raises ValueError for a cell that
is not a finite 3x3 matrix, for a singular cell (whose widths are
undefined) and for a non-positive or non-finite r_max.
```

### compute_reference_rdf

```text
Compute the ideal g(r) from a crystal structure.

Every element-A site of the unit cell is paired with every periodic image
of every element-B site closer than r_max. The images are enumerated
exactly from the cell's perpendicular widths (``_lattice_image_offsets``),
so every neighbour shell inside the cutoff is complete for any cutoff and
any cell shape, including hexagonal and triclinic cells. No supercell,
minimum-image convention or half-cell restriction is involved, and the
unit cell is used as is: a cutoff larger than the cell simply enumerates
more images. A singular cell raises ValueError.

Directed element-A to element-B distances are histogrammed and normalized
by N_A times spherical-shell volume times N_B/V. Thus identical-element
pairs retain both directions; separations <= 0.01 Å (including self pairs)
and >= r_max are excluded. The ideal static lattice has sharp bin-dependent
peaks, not a thermally broadened experimental RDF. All pairs use N_B/V,
not (N_B-1)/V for identical elements.

Args:
    phase_or_crystal: str (key in CRYSTAL_DB) or dict (from parse_cif)
    pair:      tuple — (element_a, element_b) for the RDF pair
    r_max:     float — Maximum radial distance (Å)
    n_bins:    int — Number of histogram bins

Returns:
    dict: {'r', 'g', 'label', 'phase'} or None if the phase name is
    unknown, the argument is neither a str nor a dict, or either element
    of the pair is absent
```

### get_available_phases

```text
Return built-in (lookup key, display name) pairs in database order.

CIF structures are caller-owned dictionaries and do not enter this registry.
```

### get_phases_for_pair

```text
List built-in keys containing both exact element labels in pair.

This filters compositional eligibility only; it does not score an RDF match
or establish a phase assignment. Identical-element pairs need that one
element present, and no matching entries yields an empty list.
```
