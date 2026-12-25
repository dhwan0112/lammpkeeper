# Agent backlog

Single source of work items for agent sessions. **One item per session.**
Status: `open` → `in-progress (branch)` → `done (PR/commit)`. Priorities: P1 =
wrong results or data loss, P2 = misleading or fragile, P3 = docs or enabler.
Evidence labels follow pstack: *measured* / *inferred*.

Origin: Codex review + Claude cross-check, 2026-10-20 (branch `parser-streaming`).
Revised the same day after the first Cursor read-only audit (P0): MSD items merged,
forward dependencies removed, DOC-2 added.
Older open decisions live in `MIGRATION.md` → "Issues found by the end-to-end run".

## ARCH-1 · P3 · Rust/Python/agent interface roadmap — `accepted (2026-10-30); PR #28 merged`

Maintainer requested an ADR and roadmap revision on 2026-10-30. Proposal:
`docs/adr/0004-rust-frontends-python-execution-agent-access.md`; staged roadmap:
`MIGRATION.md` → "Interface roadmap". This item delivers planning only.
Existing accepted ADRs and scientific-integrity priorities remain in force.
Published proposal: [PR #28](https://github.com/dhwan0112/lammpkeeper/pull/28),
initial documentation commit `cc6a199`. The maintainer subsequently requested
continuation of the five-stage track on 2026-10-30, accepting ADR-0004's direction.

**Done when (documentation):** responsibilities, alternatives, Python/environment
compatibility, versioned execution and artifact contracts, agent access, rollout
dependencies and implementation acceptance tests are documented and reviewed.
ADR acceptance and runtime delivery have separate status; no prototype is claimed.

**Original proposal review/verification (2026-10-30, before acceptance):** independent source review
approved the proposal after moving lifecycle-schema decisions before EXEC-2.
Local ADR links, shared roadmap IDs and proposed status were checked;
`git diff --check` passes. Full forced-NumPy verifier on main `84ee8d1`:
**438 passed, 0 failed, 6 native-only skips** (dump reader, boundary metadata,
slab parity, two species-metadata checks, triclinic IO); post/plots and prep
artifact/script checks pass. MDAnalysis is unavailable; native/HPC execution
was not verified. Evidence:
`/tmp/opencode/lkpr-arch1-docs/20261030T163851-84ee8d1-full`.
Only the roadmap, MIGRATION and the proposed ADR changed in ARCH-1. Architecture options
and risks were reviewed directly; `/architect` and `/interrogate` playbooks were
not available in this harness and are not claimed as executed.

### Implementation track — ADR-0004 accepted; staged delivery

Detailed execution steps, requirements and completion gates:
[`INTERFACE-ROADMAP.md`](INTERFACE-ROADMAP.md). ARCH-1, EXEC-1/2, AGENT-1 and
UI-1 (PR #46) and UI-2 (PR #89) are merged. AGENT-2 is implemented on a local
branch (2026-12-24, below); the
next item is the maintainer's choice (see the 2026-11-04 checkpoint under
Suggested order).

| Item | Depends on | Done when |
| --- | --- | --- |
| EXEC-1 · P3 · Shared Python application contract · merged PR #29 | ADR-0004 accepted; bounded thermo ingestion guards | `thermo.summary` v1 through shared application, legacy shell and strict JSON CLI; 17 new regressions; native **461/0/0**, NumPy **455/0/6**, pytest **461 passed**; installed-wheel/API/CLI parity passes. See `docs/agent/EXEC-1.md`. |
| EXEC-2 · P3 · Headless worker and local lifecycle · merged PR #30 | EXEC-1; six native-only skips audited and rerun **6/0/0** | Explicit environment, handshake, state logs, cancel/deadline/cleanup and bounded transport; 32 regressions. Full native **493/0/0**, NumPy **487/0/6** (all six pass native), pytest **493 passed**; installed-venv check passes. See `docs/agent/EXEC-2.md`. |
| AGENT-1 · P3 · Portable workflow skill · merged PR #31 | EXEC-2 (merged PR #30) | Canonical Skill and Claude link; paired evaluations **12/12** vs baseline **7/12** (strict wording caveat in log); full verifier **487/0/6**, all six native PASS records checked. OpenCode discovery/load measured; Claude/Codex live untested. See `docs/agent/AGENT-1.md`. |
| UI-1 · P3 · Additive Rust CLI · done (PR #46; Python native **589/0/0**, NumPy **580/0/9**; cargo 17/17) | EXEC-2 | Distinct executable and packaging plan preserve Python-owned `lkpr`; direct/backend/client contract parity and missing-environment diagnostics pass |
| UI-2 · P3 · Rust TUI / interactive workflow · done (PR #89; cargo 38 unit + 20 CLI; Python runner 738/725 passed, the 1 failure is pre-existing REV-TEST-4) | UI-1 | `lkpr-rs tui` drives check → confirm → run → result → save and cancel against the real backend (PTY tests); progress is the backend's lifecycle events, no percentage; stale snapshots, forced failures and cancellation are tested in the reducer and with fake backends; the Result report equals `thermo-summary`'s; Python CLI/API unchanged. See `docs/agent/UI-2.md`. |
| AGENT-2 · P3 · Optional MCP adapter · implemented on `feat/agent-2-mcp-adapter`, #163 (layer 3 passed on planck, `5c1f6f2`: NumPy **1252/0/15**, native **1265/0/2**, `/verify-lkpr full` PASS); host check passed with Claude Code 2.1.358, the first supported host (maintainer, 2026-12-25); done when item 49 is merged | AGENT-1, EXEC-2 | Local stdio tools share backend schemas and lifecycle, report unsupported operations visibly and pass parity/error/artifact checks; optional dependencies and host evidence documented |
| AGENT-3 · P3 · OpenCode as an MCP host · follow-up of AGENT-2 (maintainer, 2026-12-25) | AGENT-2 | OpenCode 2.2.5 connects to the AGENT-2 server and lists its six tools, but its model is not offered them; done when an OpenCode release or setting is found that offers the tools and one `thermo.summary` call matches `lkpr exec`, or the gap is documented as an OpenCode limitation |

### Maintainer tooling and provenance (2026-10-31/11-01)

| Item | Status | Done when |
| --- | --- | --- |
| VERIFY-REF-1 · P3 · Reference-value verify skill | done (PR #35; native **522/0/0**, NumPy **516/0/6**) | `.claude/skills/verify` runs six kind-tagged checks (analytic/external/fixture/snapshot) on real code paths with stated tolerances; snapshot PASS is labelled regression-only. See `docs/agent/VERIFY-REFS.md`. |
| RDF-PROV-1 · P3 · RDF frame-window provenance | done (PR #35, with VERIFY-REF-1) | `compute_rdf` returns `frame_window` and legend/exports show it; g(r) and goldens unchanged (golden test hashes numeric fields only, fingerprint identical). CSV export gains a `#` comment line: compatibility note recorded. See `docs/agent/VERIFY-REFS.md`. |

Remaining items use separate branches/PRs, not an authorization for package moves,
legacy removals or HPC execution. Fix relevant integrity defects before exposing
an operation. Coordinate metadata/domain work with GEN-2/GEN-4; GEN-9 is not a
prerequisite. AGENT-1 and UI-1 are independent after EXEC-2; MCP does not require TUI.

## AUDIT-20261027 · P1 · Whole-code audit corrections — `done (PR #15, merged 2026-10-27)`

The maintainer requested all reported findings be fixed on 2026-10-27. This is
one bounded audit-remediation item, not the GEN architecture migration. Work is
split into independently tested source areas; no fixture or thesis tag changes,
real LAMMPS runs, HPC submissions or site-profile changes are authorized here.

- **Workflow:** preserve canonical ACE analysis labels on input load; invalidate
  dependent caches/surfaces/mass on load, unload and metadata changes; honor
  species unions throughout; reliable batch/one-shot failure and quit handling;
  paths with spaces and noninteractive plotting.
- **Analysis:** correct same-species and variable-N/V RDF normalization and all
  PBC axes; ID-aligned penetration histories without silent frame loss; honor
  surface percentile and species sets.
- **I/O:** log warnings/reset stages/minimization separation; data section/style
  integrity; input includes, variables and hybrid mappings; reject unsupported
  cells/units visibly; retain long labels and backend parity; bounded reader
  validation, identity precision and subscriber/cache lifetime regressions.
- **References/plots:** correct magnetite geometry, safe CIF symmetry handling,
  native pressure units, explicitly qualified slab scaling and valid uptake t50.
- **Prep:** refuse unsafe skew geometry, stale builds and failed oxygen placement;
  validate layers and processor grids; nonnegative ACE durations; isotropic O2
  initialization; exclusive failure archives and permission-preserving copyback.
- **Verification:** reject empty generated output and false success in the local
  verifier. Register all new regression modules in both execution paths.

**Golden gate:** maintainer explicitly approved the RDF-only rebaseline during
this session: `rdf_FeUp_O` hash `46e63f7e15ac805b` → `129e29ad92fc7d6f`,
conditional on matching the independent explicit-pair calculation. Peak
55.8132059165 → 55.8130906709; each frame uses its own N_a*N_b/V before
arithmetic averaging. MSD goldens, fixtures and `v1.2.0-thesis` remain unchanged.
This must be applied in a dedicated golden commit, not hidden in source fixes.

**Done when:** each reported case has a collected regression and independent
expected result; targeted fail-before/pass-after evidence is retained; full local
verification passes in the available rich and NumPy environments (explicit skips
listed). The maintainer explicitly approved feature-branch push and PR creation
after final verification in that session. Initial publication excluded merging;
the maintainer subsequently requested merge explicitly and PR #15 was merged
as `703185b`. Direct main pushes remain gated.

## DOC-ALL · P3 · English maintenance comments across every source file — `done (PR #16, merged 2026-10-27)`

> **Superseded (2026-12-17):** the maintainer's no-comment rule (AGENTS.md §5) replaces this item's goal. The record below is historical; its *Done when* is not a current requirement and must not be re-checked.

Maintainer explicitly requested every code file, then selected **all files,
functions/classes and major logic** (not every execution line), in **English**.
The branch is based on verified audit PR #15 (`f62f0a4`), not a merge to main.

- Cover all 63 tracked Python/Rust/Shell/TOML source/build files; maintain an
  explicit inventory in `docs/agent/COMMENT_COVERAGE.md`. JSON configuration is
  data (comments are not legal JSON); fixtures, binaries, lockfiles, generated
  outputs and user-owned untracked files stay untouched.
- Explain contracts, units, identity/PBC assumptions, failure propagation and
  non-obvious branching; avoid comments that merely repeat an assignment.
- Add useful documentation to every function/class, including private/nested
  helpers and regression tests; lambdas are explained at their call sites.
- No executable changes, generated template-string changes or numeric rebaseline.
- **Done when:** inventory is complete, every Python function/class has a
  docstring, normalized executable Python AST / Rust-Shell noncomment lines /
  parsed TOML agree with the baseline, and full verification still passes in
  the rich, forced-NumPy and default environments with explicit skips.
- Maintainer explicitly approved push and a separate stacked PR based on audit
  PR #15 after verification. The subsequent explicit merge request was completed:
  PR #16 was retargeted to main after PR #15 and merged as `4db45c4`.

## REVIEW-20261028 · P3 · Whole-source re-review and English annotations — `done (PR #21; annotations only, runtime findings open)`

Requested after GEN-3 by the maintainer: re-review all work to date and retain
maintenance comments across all code. Baseline: merged main `75f5e66` (PR #20).

- Inventory all 78 tracked Python/Rust/Shell/TOML source/build files: 73 Python
  modules and 978 function/class definitions, including nested helpers/tests.
- Review contracts, major logic, scientific assumptions, provenance, lifecycle,
  failure paths and independent-oracle limitations. Keep comments in English;
  explain why rather than repeat every execution line.
- Strengthen missing/stale/unclear annotations without changing executable code,
  assertions/expectations, generated strings, fixtures, mappings or lockfiles.
  Existing adequate comments may remain; record every reviewed file explicitly.
- Record potential defects with source evidence and reproduction status; do not
  disguise runtime fixes or unsupported claims as annotation-only changes.
- **Done when:** exhaustive inventory/review, documented findings and English
  module/function/class coverage; normalized Python AST, Rust/Shell noncomment
  code and parsed TOML match the baseline; full verifier passes in expanded/native,
  forced NumPy and default environments with named skips. No actual LAMMPS/HPC,
  native rebuild, physics rebaseline or architectural approval is implied.
- **Measured result:** all 78 targets reviewed, English documentation present for
  all 73 modules and 978 definitions; 56 files strengthened, 22 adequate existing
  annotations retained. All baseline normalized semantics/settings preserved.
  Parent full verifier: expanded/native **393/0/0**, forced NumPy **387/0/6**
  native-only skips, default **377/0/16** ASE/Matplotlib skips. Expanded post/real
  plots and prep/script smoke pass. Exact commands, named skips, per-file inventory
  and known open defects: `docs/agent/REVIEW-20261028.md`.

### Review follow-ups — open, not fixed by annotations

Priorities below are review judgments. Concrete findings and parent/worker
reproduction status are distinguished in `docs/agent/REVIEW-20261028.md`.
These are separate future items (one per session/PR); no runtime fix, golden
change or human-gated generated input/structure/job change is approved by listing
one here. Reproduce under collected tests and show fail → pass before shipping.
The P1 input-integrity/data-loss risks deserve attention before further generality.

| Item | Priority / source finding | Done when |
| --- | --- | --- |
| REV-IO-1 · done (PR #22) | P1; F-IO-1, malformed thermo rows silently dropped | Complete: fail → pass; 12 collected regressions; numeric-leading bad rows reject with path/line/header/row before block selection; valid logs/goldens unchanged. Full verifier **405/0/0** native, **399/0/6** forced NumPy, **389/0/16** default. See `docs/agent/REV-IO-1.md`. |
| REV-REF-1 · done (PR #23) | P1; F-REF-1, CIF occupancy ignored | Complete: fail → pass; 20 new regressions; exact nominal-one occupancy and conservative disorder guards reject unsupported/ambiguous site metadata before filtering/expansion. Supported unit-site compatibility preserved, no weighting model. Full verifier **425/0/0** native, **419/0/6** forced NumPy, **408/0/17** default. See `docs/agent/REV-REF-1.md`. |
| REV-PREP-1 · done (PR #24) | P1; F-PREP-3, successful copyback follows output symlinks | Approved copy-behavior safety fix; no real HPC. Fail → pass; 19 new regressions; parent targeted **51/0/0**. Full verifier **444/0/0** native, **438/0/6** forced NumPy, **427/0/17** default. Full preflight preserves colliding links/targets through copyback, scratch, modes and solver status. Copyback-only limits and separate early logging risk: `docs/agent/REV-PREP-1.md`. |
| REV-ANALYSIS-1 · done (PR #26; re-verified after main merge, native **511/0/0**, NumPy **505/0/6**) | P2; F-ANALYSIS-1, nonfinite selected charges | Selected NaN/Inf rejects visibly; no atom dropping/denominator change; pure nonspatial path and finite results preserved. 18 new regressions; full native **462/0/0**, forced NumPy **456/0/6**, native pytest **462 passed**. See `docs/agent/REV-ANALYSIS-1.md`. |
| REV-ANALYSIS-2 · done (PR #27; final tree with PR #26/#34, native **519/0/0**, NumPy **513/0/6**) | P2; F-ANALYSIS-2, missing-z region ignored | Explicit regions without z reject before frame consumption. Eight new regressions; full native **452/0/0**, forced NumPy **446/0/6**, native pytest **452 passed**. See `docs/agent/REV-ANALYSIS-2.md`. |
| REV-ANALYSIS-3 · done (PR #37; native **531/0/0**, NumPy **525/0/6**) | P2; F-ANALYSIS-3, invalid density range/bins | `compute_density_profile` rejects equal/reversed/nonfinite `z_range` and non-integer/bool/zero/negative/nonfinite `n_bins` with ValueError before any frame is read; empty trajectory without a range raises ValueError (was TypeError). 9 new tests (2 pass/7 fail before the fix). Valid profiles/goldens unchanged. See `docs/agent/REV-ANALYSIS-3.md`. |
| REV-ANALYSIS-4 · done (PR #41; native **564/0/0**, NumPy **558/0/6**) | P2; prior review, float32 RDF backend disagreement | `compute_rdf` evaluates selected positions in float64 once per frame, so SciPy and fallback agree and match an exact-Fraction oracle at the float32 cutoff edge (measured before: fallback bin 327483.887 vs 0). Float64 results byte-identical (484 old/new comparisons); goldens unchanged. 5 new tests (4 fail before). See `docs/agent/REV-ANALYSIS-4.md`. |
| REV-ANALYSIS-6 · done (PR #76) | P3; found during REV-ANALYSIS-4, extreme-image RDF candidate wrap | Periodic coordinates more than 2**45 box lengths from the origin (core geometry's limit) are rejected identically on the SciPy and fallback paths, naming timestep and axis; below it the candidate wrap reduces exactly (`fmod`) and widens the nomination radius by the distance formula's rounding, so SciPy never loses a pair the fallback counts. Measured before: x=0 vs 1e16+2 gave SciPy g=0, fallback >0. Ordinary and 300-box-length unwrapped g byte-identical. 5 new tests (2 fail before). See `docs/agent/REV-ANALYSIS-6.md`. |
| REV-IO-7 · done (PR #53) | P2; found during GEN-2b, prep-generated input does not load in post | `parse_input` evaluates `round`/`floor`/`ceil`/`abs`/lazy `ternary`, comparisons and fmod `%` with LAMMPS semantics (28 formulas checked against real LAMMPS 22Jul2025, 0 mismatches); ambiguous `-a^b`, `a^b^c`, chained comparisons and special functions such as two-argument `min`/`max` raise. Prep-written ACE and ReaxFF inputs load with explicit 0.25 fs (fail → pass, 4 new tests). See `docs/agent/REV-IO-7.md`. |
| REV-ANALYSIS-5 · done (PR #38; native **545/0/0**, NumPy **539/0/6**) | P2; prior review, nonfinite selected coordinates | Nonfinite selected z raises ValueError (analysis, timestep, count) in OAR, penetration summary/trend, density, charge-z profile and z-restricted charge evolution/OR; unrelated species, empty selections and finite results unchanged. 14 new tests (3 pass/11 fail before the fix); CLI one-shot exits 1. See `docs/agent/REV-ANALYSIS-5.md`. |
| REV-IO-2 · done (PR #71) | P2; F-IO-2, active-stream mutation | An active `DumpReader` iteration stats the source before parsing each frame (and at EOF) and raises `ValueError` ("dump source changed during reading") on append, truncate, replace, touch or delete, before changed atoms or new types are published; earlier frames are unchanged. Stat check, not locking: a same-size, same-mtime rewrite is not detected. Overhead ~3 µs per frame. 9 new tests (6 fail before). See `docs/agent/REV-IO-2.md`. |
| REV-IO-3 · done (PR #72) | P2; F-IO-3, projection hides row corruption | `DumpReader._parse_block` checks every atom row's raw width against the header before projection, on every access path and before either backend, so native and NumPy reject identically (`row <n> has <w> columns, expected <N>`); layouts without id/type/element are now checked too. Measured before: header `x y z`, row `1 2`, `columns=('x',)` returned `[[1]]` on both backends. Fixture timing unchanged; `x y z`-only layouts cost ~0.6 µs per row. See `docs/agent/REV-IO-3.md`. |
| REV-IO-4 · done (PR #42; native **568/0/0**, NumPy **559/0/9**) | P2; prior review, dump comment parsing | NumPy fallback passes `comments=None` to both dump atom-row `loadtxt` calls: `3#CORRUPTED` now raises on native and NumPy, and `A#site` labels parse identically. Data/log/input `#` comments unaffected (no other `loadtxt` use). 4 new tests (3 fail before). See `docs/agent/REV-IO-4.md`. |
| REV-IO-5 · done (PR #73) | P2; prior review, extreme thermo-step precision | `parse_log` rejects any thermo row whose Step is not finite, integral and abs < 2**53 (the execution layer's `application._steps` rule), naming file, line and token, so counters can no longer collapse to equal floats behind `timeline_valid=True` (measured before: 2**53 and 2**53+1 both 9007199254740992.0, elapsed [0, 0]). Steps up to 2**53−1 keep exact elapsed steps. 4 new tests (2 fail before). See `docs/agent/REV-IO-5.md`. |
| REV-IO-6 · done (PR #43; native **575/0/0**, NumPy **566/0/9**) | P2; prior review, malformed PBC becomes authoritative | Dump BOX BOUNDS flags must be three two-letter tokens from p/f/s/m with `p` only as `pp`; input `boundary` needs three one- or two-letter words with `p` paired. Invalid values (e.g. `p p f` in a dump, `pf`, `potato`, wrong count, unresolved `${var}`) raise with path/token instead of publishing wrong PBC; flag-less old dumps unchanged. Rules checked against the LAMMPS `boundary` docs. 7 new tests (3 fail before). See `docs/agent/REV-IO-6.md`. |
| REV-REF-2 · done (PR #94) | P2; F-REF-2, incomplete default reference shells | `compute_reference_rdf` enumerates every periodic image inside the cutoff exactly: `_lattice_image_offsets` bounds the integer offsets from the cell's perpendicular widths, so no supercell, minimum-image convention or half-cell restriction remains and the result is complete for any cutoff and any cell shape (the `supercell` parameter is removed; singular cells raise). alpha-Fe Fe-Fe at 2a = 5.733 Å now gives 6 (was 3) and 64 neighbours inside 6 Å (was 61), verified per bin against an independent brute-force enumeration for every built-in phase and pair. Devlog `docs/agent/REV-REF-2.md`. |
| REV-REF-3 · done (PR #93) | P2; F-REF-3, malformed symmetry accepted | `_parse_symop` implements the full xyz grammar (three components, signed x/y/z terms with optional integer coefficient, signed numeric/fractional translations, nothing else) and requires a unimodular rotation part; `_apply_symop`/`_expand_symmetry` reject before generating any site and every CIF symmetry-loop row must parse (no silent skipping). `'garbage,y,z'` now raises instead of returning `[0,.3,.4]`. Hematite built-in and P1 handling unchanged. Devlog `docs/agent/REV-REF-3.md`. |
| REV-REF-4 · done (PR #95) | P2; skew-reference MIC / invalid-cell limits | The skew/MIC half is resolved by REV-REF-2 (PR #94): `compute_reference_rdf` enumerates every periodic image inside the cutoff exactly, so no minimum-image convention remains to limit. This PR rejects invalid cells instead of clipping them: `_cell_from_params` raises `ValueError` naming the parameter for non-numeric, non-finite, non-positive lengths, angles outside (0, 180) and angle triples with no positive volume (the former `max(residual, 0)` clip produced a flat zero-volume cell for e.g. 170/170/170). `parse_cif` raises for a cell tag that is present but not a number (`?`, `.`, text) and for an invalid cell; `_cell_angle_* 0` no longer turns into 90 degrees via `or 90.0`; absent lengths still return None and absent angles still default to 90. The shell already treats a `parse_cif` ValueError as a failed command that publishes nothing. Tests `tests/test_cell_validation.py`. Devlog docs/agent/REV-REF-4.md. |
| REV-PREP-2 · done (branch `fix/rev-prep-2-boundary-protocol`) | P2; F-PREP-2, boundary/protocol mismatch | With required generated-input approval, incompatible reflecting-z/placement boundary choices reject visibly; default protocol unchanged. **Done 2026-12-18 (§8 approval):** `check_boundary` requires three LAMMPS boundary fields, periodic x/y and a non-periodic z; `set boundary` and `render_input_script` reject anything else (also AUDIT D-4, arity). Default `p p f` unchanged. tests/test_boundary_protocol.py 4/4. See docs/agent/REV-PREP-2.md. |
| REV-PREP-3 · done (branch `fix/rev-prep-3-builder-parity`) | P2; F-PREP-1, ASE/manual reproducibility | Record dependency path and, only with generated-structure approval, define/test parity; preserve Fe/O relative coordinates and cross-FF equality. **Done 2026-12-18 (§8 approval):** the manual Fe(100) path follows ASE's bcc100 layout (top layer at the origin, z/y/x order, cell z (nz-1)a/2), within 1e-12 Å of ASE; data files gain `# Builder: … | seed … | O2 bond …, separation …, vacuum …` (also AUDIT D-6). ASE structures unchanged. tests/test_builder_parity.py 4/4. See docs/agent/REV-PREP-3.md. |
| REV-PLOT-1 · done (PR #91) | P2; F-SESSION-1, wrong RDF reference pair | `_iplot_rdf` split hyphenated cache keys (`rdf_O-O`) on `_` and fell back to `('Fe','O')`, so every interactive overlay used Fe-O references and all selected curves shared one list. Each curve's pair is now read from `display_label`, `label` or the key stem (no default); one reference menu tags built-in phases with the pairs they serve, a CIF serves every pair, references are computed per curve for its own pair, and `_ref_rdfs` is a per-key dict that `plot redo rdf` replays per curve (a pre-fix list yields no overlay). Full runner on this host: 746/0/26 native, 733/0/39 no-native, 0 failed in both. Regressions in `tests/test_rdf_reference_pair.py` drive the real shell dispatch with recorder calculator/renderer: O-O + Fe-Fe never request Fe-O, `rdf_1-2` gets no built-in phase, `rdf_all` warns and skips the prompt, legacy `rdf_X_Y` CIF failure publishes nothing. |
| REV-PLOT-2 · done (PR #92) | P2; retained-limit paragraph in `REVIEW-20261028.md`, AUDIT-20261101 | Structure bins cover negative z with the legacy edges kept for non-negative data; structure/snapshot plots resolve O/Fe from the session species map or exact preset labels only (no substring, largest-type or positional guesses; absent species are shown as absent, leftover types drawn grey); charge-evolution and oxidation-rate plots label the recorded `q_thr`. Devlog `docs/agent/REV-PLOT-2.md`. |
| REV-UI-1 · done (PR #65) | P2; F-CLI-1, empty fallback table | Empty rows render header-only on Rich and plain paths; ragged rows raise `ValueError` before output. Tests in `tests/test_display.py`: 2 failed before (`TypeError` empty, `IndexError` short row), 8 passed after. All 6 in-repo `print_table` callers checked: rows match headers. See `docs/agent/REV-UI-1.md`. |
| REV-UI-3 · done (PR #60; follow-up #68) | P2; prior review + AUDIT-20261101, explicit output failures exit zero | Exports raise on bad usage, unknown format, missing data, missing pandas or no 1-D arrays (batch/one-shot exit 1), and build their full text before creating any directory or file; `export summary [filename]` follows the help (name used as given); direct `plot pressure` without pressure columns fails while `plot all` skips it with a notice. 6 new tests, all failing before. See `docs/agent/REV-UI-3.md`. |
| REV-SESSION-1 · done (PR #39; native **551/0/0**, NumPy **545/0/6**) | P2; prior review, invalid physical overrides | `set surface_z` rejects NaN/Inf; `set dt` and `set mass` reject NaN/Inf and values ≤ 0, before state or cache changes; rejected values keep the prior setting/results and fail the command (batch/one-shot exit nonzero). Display-only settings out of scope (listed in log). 6 new tests (5 fail before the fix). See `docs/agent/REV-SESSION-1.md`. |
| REV-SESSION-2 · done (PR #40; native **559/0/0**, NumPy **553/0/6**) | P2; prior review, spin ignores active species override | `analyze spin` rejects (ValueError naming active and canonical selections) any session whose active Fe_up/Fe_down differ from canonical ACE slots {1}/{2} (manual `set types`, input/data labels, groups, missing labels); no cache written, stale `spin` dropped; `analyze all` skips spin with a visible notice instead. Canonical results unchanged; spin kernel and mapping conventions unchanged. Honoring overrides rejected as a semantics/mapping gate. 7 new tests (4 fail before the fix). See `docs/agent/REV-SESSION-2.md`. |
| REV-SESSION-3 · done (PR #44; native **582/0/0**, NumPy **573/0/9**) | P2; prior review, stale scientific cache publication | `plot`, `export csv/latex/summary` and cached-result reuse check the loaded dump's stat signature (one `os.stat`, no read); if the file changed or vanished the cache is cleared, nothing is written and a reload error fails the command (batch/one-shot exit 1). Log/data-derived caches have no source snapshot (out of scope); a rewrite restoring identical size/mtime/ctime is not detected. 7 new tests (5 fail before). See `docs/agent/REV-SESSION-3.md`. |
| REV-VERIFY-1 · done (PR #63) | P2; F-VERIFY-2, unchecked temp creation | Both `mktemp -d` calls are checked and asserted to be directories; failure records `FAIL setup` in stderr and `summary.txt`, exits 2 before tests/post/prep, and removes the first temp dir if the second fails. Fault-injected mktemp stubs (always / second call) failed before (write to `/post.commands`) and pass after. See `docs/agent/REV-VERIFY-1.md`. |
| REV-UI-2 · done (PR #77) | P3; F-SESSION-2, recipe alias mismatch | `plot redo|edit|save_defaults` resolve the advertised dispatch name (`charge`, `spin`, `oar`, …) and the stored recipe key (`charge_evolution`, …) through one `_RECIPE_KEYS` table; stored keys are not renamed, so persisted defaults stay readable. Measured before: `plot redo charge` found no recipe and `plot redo charge_evolution` failed as an unknown plot. 5 new tests (3 fail before). See `docs/agent/REV-UI-2.md`. |
| REV-UI-5 · done (branch `fix/rev-ui-5-batch-recipes`) | P3; found during REV-UI-2, batch plots save no recipe | Noninteractive/batch runs of the common-option plots (charge, charge_z, oar, penetration, penetration_trend, dissociation, spin) save no recipe, so `plot redo` after a batch `plot charge` still reports none; batch `oar`, `spin` and `dissociation` also ignore recipe values. Decide whether batch plots record recipes and use them, and test it. **Decided 2026-12-18 (maintainer accepted the recommendation):** batch and noninteractive runs save a recipe with the values they used, and batch, redo and noninteractive rendering read saved recipe values the same way for every common-option plot (decisions.tsv). **Done 2026-12-18:** `_batch_common_opts` builds the same defaults as the interactive helper from the saved recipe and saves them; all seven handlers render the same in both modes. tests/test_batch_recipes.py 3 of 4 fail before, 4 of 4 after. See docs/agent/REV-UI-5.md. |
| REV-OPS-1 · done (PR #66, #67) | P2/P3; F-CLI-2 plus prior-review hosted-inline loss | Done in two PRs: part 1 (inline loss) PR #66; part 2 (bounded load to 2000 newest entries, per-instance save via buffer ownership, once-registered non-raising exit hooks) PR #67. `tests/test_history.py`: part 1 2 failed before / 6 passed; part 2 5 failed before / 11 passed. Limits: whole file still read once; multi-line entries do not round-trip (readline format); a write `OSError` at exit stays silent as before. NSCC full runner on the merged branch `886a8eb` (Python 3.12.1, NumPy 2.5.5, isolated HOME): native **788/39/2**, native `LKPR_SLOW=1` **790/39/0**, NumPy **776/38/15**, NumPy `LKPR_SLOW=1` **778/38/13**; main `60b4e08` with the same harness: 783/39/2, 786/38/0, 771/38/15, 773/38/13 (+5 tests, +5 passed). `test_history` 11/11 in all four. The failures are not from this branch: 35 `test_jobs` tests use a hardcoded `/tmp/opencode` temp dir, 2 need jinja2 (not in `[all]`), 1 interpreter-symlink test runs the base Python without numpy; `test_dump_index_stale_source_rejected_by_fresh_reader_before_evidence` fails intermittently on the native path only (main 1 of 2 native runs, branch 2 of 2). See `docs/agent/REV-OPS-1.md`. |
| REV-VERIFY-2 · done (PR #80) | P3; F-VERIFY-1, evidence collisions | Each verifier run claims a unique evidence directory: `<stamp>-<sha>-<mode>` first, then `<stamp>-<n>-<sha>-<mode>` (still matching `*-<sha>-<mode>`), via a noclobber claim file because this host's uutils `mkdir` is not atomic (measured 2/30 double successes); existing evidence is never reused or deleted, and the printed `evidence:` line is the real directory. 2 new tests (both fail before; concurrent test 48/48). See `docs/agent/REV-VERIFY-2.md`. |
| REV-VERIFY-3 · done (PR #64) | P2; R-VERIFY-1, failed evidence retention still PASS | New `evidence_fail` records `FAIL evidence` for the post-summary copy, a missing post summary, `outputs.txt`, `doctor.txt` and the final `summary.txt` write; exit status comes from in-memory `RESULTS`. Fault-injected `cp` failing only for `post-summary.txt` exited 0 before and fails after. Limit: the outputs/doctor/summary write branches are not fault-injected. See `docs/agent/REV-VERIFY-3.md`. |
| REV-GEOM-1 · done (PR #79) | P3; F-CORE-1, near-face wrapping | Maintainer chose strict [0, 1) and idempotent: `wrap_positions` maps a face-rounded 1.0 to 0, returns already-wrapped points unchanged (bitwise idempotent), and gives exact [0, 1) back-conversion in orthogonal cells; tilted cells allow a documented 64·eps·cond tolerance on back-conversion (a face point rebuilt through the tilt rounds by ~1e-17). Measured before: -1e-17 wrapped to 1.0, then 0.0. 3 new tests (all fail before); 280-case fuzz, 0 violations. See `docs/agent/REV-GEOM-1.md`. |
| REV-GEOM-2 · done (branch `fix/rev-geom-2-wrap-nonperiodic`) | P3; AUDIT B-5, non-periodic ulp change | Maintainer chose (2026-12-24) to copy non-periodic components verbatim: in orthogonal cells `wrap_positions` returns them bit-identical (before: changes up to 9e-13 on coordinates near 1e3, ulp level in general); periodic axes wrap as before; tilted cells are unchanged because a lattice shift along a periodic tilted axis legitimately moves the other Cartesian components. New `tests/test_wrap_nonperiodic.py` (1 of 3 fails before). See `docs/agent/REV-GEOM-2.md`. |
| REV-ANALYSIS-15 · done (branch `fix/rev-analysis-15-empty-mask`) | P3; AUDIT B-6, empty selections | Maintainer chose (2026-12-24) option (c): charge evolution, OR, OAR and penetration results gain a per-frame boolean `empty` key (True where the selection was empty); every existing value stays (0.0 in charge/OR/OAR, NaN in `o_min_z`). The shell's CSV and LaTeX exports and the summary skip the key, so no exported file changes. New `tests/test_empty_mask.py` (6 of 7 fail before). See `docs/agent/REV-ANALYSIS-15.md`. |
| REV-VERIFY-7 · done (branch `fix/rev-verify-7-native-doctor`) | P3; AUDIT E-8 items 3 and 4 | Maintainer chose (2026-12-24) to record rather than force: `verify_refs.py` doctor (and so `doctor.txt`) gets a `native parser:` line (available with the loaded path, not available because not built, or disabled by `LKPR_NO_NATIVE`, plus which path atom blocks use); `verify.sh` records `FAIL post` (exit 1, message on stderr) instead of `SKIP post` when the Fe-O fixture is missing. New `tests/test_verify_native_doctor.py` (5 of 6 fail before). See `docs/agent/REV-VERIFY-7.md`. |
| REV-TEST-1 · done (branch `fix/rev-test-1-oracle-bounds`) | P3; F-CORE-2, finite oracle bounds | Independently justify finite image ranges; interiority alone is not a completeness argument; production geometry is not used as its own oracle. Done: `tests/_image_bounds.py` bounds each image coefficient by `delta . D_j +- rho |D_j|` (dual rows `D = pinv(B)`, `rho` = length of any candidate image, Cauchy-Schwarz), and the six cube oracles in test_box_geometry, test_triclinic_analysis, test_rdf_cutoff and test_reference_images assert that their range covers it. Measured: the F-CORE-2 cell rejects `[-7, 7]^3` and accepts `[-12, 12]^3`; 40 random skewed cells and 25 shortest-vector cases keep every brute-force optimum inside the intervals; the touched modules pass (50 tests), so the existing ranges are proven. See docs/agent/REV-TEST-1.md. |
| REV-TEST-2 · done (PR #34; native **511/0/0**, NumPy **505/0/6**) | P2; EXEC-2 lifecycle test assumes two interpreter startups fit in 0.3 s | Found 2026-11-01 while re-verifying PR #27: `test_jobs.test_overall_timeout_includes_handshake_and_execution_and_reaps` failed with a missing `execution.started`. Measured start→execution latency 0.25–0.30 s unloaded; original test failed 1/30 unloaded, 10/10 under 8 busy loops and 3/3 with a 0.1 s startup delay. Done when the test is load-tolerant, still proves one overall deadline (kills a per-phase-deadline mutant the old test missed) and full verification passes. Production `jobs.py` unchanged. See `docs/agent/REV-TEST-2.md`. |
| REV-PREP-4 · done (PR #78) | P3; F-PREP-4, Masses inspection | Prep's metadata-only data inspector skips the blank line(s) after `Masses` and ends the section at the next blank line, comment line or section keyword, so conventional (and prep's own written) data files report their masses; the compact layout still works. No structure, preset or writer change. Measured before: conventional layout returned `{}`. 7 new tests (6 fail before). See `docs/agent/REV-PREP-4.md`. |
| REV-REF-5 · done (branch `fix/rev-ref-5-cif-case-seam`) | P3; CIF case/seam behavior | Decide supported case-insensitive loop parsing and metric/seam deduplication limits with independent tiny-CIF tests and visible rejection outside scope. **Decided 2026-12-18:** CIF data names, `loop_` and `data_` are case-insensitive everywhere (CIF 1.1); same-element sites closer than 0.01 Å (minimum image, Cartesian) are duplicates, and a pair between 0.01 and 0.5 Å raises naming both sites (decisions.tsv). **Done 2026-12-18:** symmetry loops case-insensitive; sites merge below 0.01 Å (minimum-image Cartesian) and a non-duplicate pair below 0.5 Å raises; built-in crystals identical. tests/test_cif_case_seam.py 4 of 7 fail before, 7 of 7 after. See docs/agent/REV-REF-5.md. |
| REV-PREP-5 · done (branch `fix/rev-prep-5-runlog-symlink`) | P2; parent-reproduced in prior review, early logging symlink | After separate generated-script approval, prevent early `tee -a "$RUNLOG"` following a `run.log` symlink before copyback preflight; retain normal logging and scratch recovery. Parent measured target append with exit 0 and scratch removed. Not a copyback-preflight bypass. **Done 2026-12-18 (§8 approval):** a `run.log` that is a symlink or not a regular file is not appended to; the job logs to `run_<JOBID>.log` with a warning, and stops before staging if that file already exists. tests/test_runlog_link.py 1 of 4 before, 4 of 4 after. See docs/agent/REV-PREP-5.md. |
| REV-PREP-7 · done (PR #52) | P1; found 2026-11-01 while reproducing REV-IO-7, generated ACE input aborts in LAMMPS | Since AUDIT-20261027 (`7f42305`) the ACE template clamped the dense oxidation stage with two-argument `min()`/`max()`, which LAMMPS rejects ("Invalid special function", measured on LAMMPS 22Jul2025; same check in the 2Aug2023/29Aug2024 stable sources), so every generated ACE job aborted before MD. Maintainer-approved template fix: the same clamp with `ternary()`. Fail → pass test that only LAMMPS math functions with valid arity appear; 35 real-LAMMPS variable evaluations equal the intended clamp. See `docs/agent/REV-PREP-7.md`. |
| REV-PREP-8 · done (branch `fix/rev-prep-8-exclusive-claim`) | P3; found during REV-VERIFY-2, exclusive mkdir in generated job scripts | The generated job script's scratch/destination setup uses `mkdir` (no -p) as an exclusive claim. That is safe with GNU coreutils but not with uutils `mkdir` 0.8.0 (measured on the dev host: 2/30 three-way races reported success twice). After generated-script approval, either check that the target is new and empty after `mkdir`, or claim with noclobber, and test with a uutils shim. **Done 2026-12-18 (§8 approval):** after `mkdir`, scratch and the failure archive are claimed with a noclobber `.lkpr-claim` marker (`set -C`), so a non-exclusive `mkdir` cannot hand one directory to two jobs; tested with a racing-`mkdir` shim, 1 of 4 before, 4 of 4 after. See docs/agent/REV-PREP-8.md. |
| REV-PREP-6 · done (branch `fix/rev-prep-6-o2-endpoints`) | P3; prior review, nondefault API O2 endpoints | After generated-structure/protocol approval, validate all gas endpoints against initial wall/integration regions. Parent measured accepted bond=3/vacuum=3.1 placing one O outside every static integration group; standard default bond not implicated. **Done 2026-12-18 (§8 approval):** `place_o2` raises when any O lies at or below `z_wall_lower` (outside the gas thermostat region, under the reflecting O wall); placement and default coordinates unchanged. tests/test_o2_endpoints.py 2 of 4 before, 4 of 4 after. See docs/agent/REV-PREP-6.md. |
| REV-TEST-4 · done (PR #90) | P3; found during UI-2 verification, export test needs pandas | `test_stale_cache.test_unchanged_source_plot_and_export_still_work` failed on main `b59f50e` when pandas is not installed (`export csv needs pandas`) instead of skipping like the other pandas-dependent tests; measured in both runner modes on 2026-11-04. Split into `test_unchanged_source_export_still_works` (requires pandas via the new `_util.have_module`, skips `pandas not installed (csv export)`) and `test_unchanged_source_plot_still_works` (requires matplotlib); no pandas-free per-result export exists (`summary` takes no result name), so a visible skip is the fix. Full runner on this host: 738/0/26 native, 725/0/39 no-native, 0 failed in both. |
| REV-TEST-3 · done (AUDIT-20261101 PR) | P2; Ctrl-C CLI test depends on inherited SIGINT disposition | `test_jobs.test_cli_ctrl_c_cancels_owned_job_and_emits_final_snapshot` timed out whenever the runner inherited SIGINT=SIG_IGN (verifier launched as a background job of a non-interactive shell): Python keeps the inherited ignore, so `lkpr run` never saw the signal. Production behaviour is correct (`nohup` semantics). The test now starts the CLI with SIG_DFL: before, 1/1 failures with the runner set to SIG_IGN; after, 0/5. See `docs/agent/AUDIT-20261101.md`. |
| REV-TEST-5 · done (PR #102) | P2; job tests hardcode the agent sandbox temp root | `test_jobs.py` created every per-test directory with `TemporaryDirectory(dir='/tmp/opencode')` and the CLI helpers in `test_jobs.py` and `test_execution_contract.py` pinned the child `TMPDIR` to it. The directory exists only in the agent sandbox the EXEC-2 tests were written in (inferred from `EXEC-2.md`; commit 417672f gives no reason), so 35 `test_jobs` tests failed with `FileNotFoundError` elsewhere. Checked before replacing: no socket or path-length limit, no TMPDIR leftover scan, and no product code reads TMPDIR or uses `tempfile`. The one requirement is that the fake interpreters written there must be executable, so `_util.scratch_dir()` uses the tempfile default root and fails with a named error on a noexec mount; the child TMPDIR pins are gone. Product code has no such hardcoding. Measured on NSCC (Python 3.12.1, PBS TMPDIR `/var/tmp/pbs.*`), passed/failed/skipped: main `60b4e08` native-fast 783/39/2, native-slow 786/38/0, numpy-fast 771/38/15, numpy-slow 773/38/13; this branch `e500d03` 818/4/2, 820/4/0, 805/4/15, 807/4/13, `fixtures_diff=0`. Remaining 4 per combination, by cause: jinja2 missing for pandas `to_latex` (`test_audit_workflow.test_audit_rdf_export_headers_record_frame_window`, `test_output_failures.test_successful_exports_and_summary_names_follow_the_help_text`; maintainer decision pending); a symlink to a venv `python` placed outside the venv starts the base interpreter without numpy (`test_rust_cli.test_interpreter_symlink_in_path_with_spaces`, and `test_jobs.test_interpreter_symlink_launch_path_is_not_dereferenced`, which main hid behind the missing directory). |
| REV-TEST-6 · done (PR #109) | P3; dump reader did not notice a same-size rewrite landing in the same kernel timestamp tick | Cause, measured on planck (Fedora, kernel 5.9.16) 2026-12-17: `test_dump_index_stale_source_rejected_by_fresh_reader_before_evidence` failed in 87 of 200 native repetitions (NumPy mode not looped); a probe writing 4096 bytes, rewriting 4096 different bytes in place kept (size, mtime_ns, ctime_ns) in 191 of 200 cases, so the stat signature of `DumpReader._signature` could not tell the two contents apart and an index of the old content was accepted for the new one. Not seen on kramers (kernel 7.0). Fix: racy-git rule, a signature taken within 2 s of the file mtime also carries a blake2b content digest, re-verified on freshness checks until the first one past mtime plus 2 s, after which the signature is downgraded to stat-only; old files cost nothing. New `tests/test_same_tick_rewrite.py`: 2 of 3 tests failed before the fix (stale index accepted; the digest-absent test could not patch the missing helper), 6 of 6 pass after (3 added for the upgrade); test_triclinic_io 0 failures in 100 kramers repetitions. Planck repetition after the fix is not yet run. Devlog `docs/agent/REV-TEST-6.md`. |
| REV-LINT-1 · done (PR #111) | P3; 26 pyflakes findings outside the minimal ruff set | With the minimal set (E9, F63, F7, F82) introduced by `chore/agent-rules`, `ruff --select F` reported 19 F541, 3 F401, 3 F841 and 1 F601 (measured 2026-12-17). F601 was a duplicated test case in `test_session_metadata`; the F841 locals (`atom_types` in `parse_cif`, `idi` in the structure source, `ff`/`s` in prep `show`) were never read. All fixed without behaviour change; the side-effect import of `tests/_util` in `test_box_model` is now used instead of suppressed. `pyproject.toml` selects E9 and all of F; 0 findings. The unreachable `elif` in `_export_summary` was removed in the same branch. 16 touched test modules: 165 passed, 0 failed. |
| REV-PKG-1 · done (PR #105) | P2; `export latex` needs jinja2, which no extra installs | `export latex` builds the table with `pandas.DataFrame.to_latex`, which needs jinja2 since pandas 2.x; `[post]` and `[all]` did not list it. Found on 2026-12-17 when a full `.venv` (`pip install -e .[all,dev]`) let the pandas tests run on kramers: `test_audit_workflow.test_audit_rdf_export_headers_record_frame_window` and `test_output_failures.test_successful_exports_and_summary_names_follow_the_help_text` failed with `ImportError: Import Jinja2 failed` (measured), and passed after `jinja2` was added to both extras and installed (3.1.6). Earlier verification environments either had jinja2 through another package or skipped these tests without pandas (inferred). |
| REV-EXEC-1 · done (PR #54) | P2; AUDIT-20261101, backend can forge cleanup failure | `LocalJob._finish` no longer infers a cleanup failure from the error code; only `_cleanup_child` records one. A backend `failed` envelope with code `cleanup_failed` keeps its response and leaves cleanup `complete` (fail → pass). Schema and codes unchanged. See `docs/agent/REV-EXEC-1.md`. |
| REV-EXEC-2 · done (PR #58) | P2; AUDIT-20261101, CLI error after job start | An `lkpr run` error after the job started (e.g. an events write failure) now cancels the owned job through the same bounded Ctrl-C cleanup, reports the job's real snapshot (our cancellation carries `transport_error`) and exits 1; errors before submission keep `invalid_request`. Fail → pass regression; schema and codes unchanged. See `docs/agent/REV-EXEC-2.md`. |
| REV-EXEC-3 · done (PR #61) | P2/P3; AUDIT-20261101, execution diagnostics | (a) `input_changed` keeps the original parse error chained and named in the message; `unit_source` is set only after a successful summary. (b) Above 64 warnings: 63 real warnings plus a notice with the omitted count. (c) Child stdout is read to EOF for up to 2 s after exit (truncation reproduced with injected read stalls: `char 131072` parse error before); a stdout still held open fails with an accurate message. Codes and schema unchanged. See `docs/agent/REV-EXEC-3.md`. |
| REV-ANALYSIS-7 · done (PR #55) | P2; AUDIT-20261101, RDF cutoff beyond half box | Maintainer chose warn + report (ADR-0003 nearest-image estimator kept): `compute_rdf` returns `r_max` and `r_complete` (half the shortest periodic lattice vector; exact for tilted cells via new `core.geometry.unique_image_radius`) and warns when `r_max > r_complete`; plots shade and exports note the incomplete range. Measured undercount it flags: 15 %/38 % in the last two 0.5 Å bins of a 10 Å cube at r_max 6. No g, golden or fixture changed. See `docs/agent/REV-ANALYSIS-7.md`. |
| REV-ANALYSIS-8 · done (PR #59) | P2; AUDIT-20261101, unvalidated analysis parameters | `dt_fs` (finite > 0, 9 APIs), `surface_z`/`z_surf` and `q_thr` (finite), charge/OR `z_range` (finite, lo < hi; inclusivity unchanged), `z_bins` and `window` (positive integers) are validated before any frame is read; bool/str rejected. Measured silent results before: reversed z_range gave zero oxidation, NaN surface gave zero OAR, negative dt gave a reversed time axis. 11 new tests (6 fail before); valid results and goldens unchanged. See `docs/agent/REV-ANALYSIS-8.md`. |
| REV-ANALYSIS-9 · done (PR #57) | P2; AUDIT-20261101, RDF legacy z_pbc overrides typed cell | Maintainer approved raising (ADR-0003/GEN-3 amended): with `pbc=None`, an orthogonal Box whose resolved flags differ from `(True, True, z_pbc)` raises ValueError naming both and the fix; matching, unresolved and Box-free frames unchanged. 3 new tests (2 fail before); three tests that pinned or relied on the old contract updated without changing numeric expectations. See `docs/agent/REV-ANALYSIS-9.md`. |
| REV-ANALYSIS-10 · done (PR #106) | P2; AUDIT-20261104 B-2, time axis scales with a guessed dt_fs without provenance | The shell now attaches `time_basis` {dt_fs, source explicit/guessed/manual, note} to the nine time-dependent results (charge, OAR, OR, penetration, trend, profile, O2 dissociation, spin, MSD); export csv/latex/summary record it as a header line like `frame_window`; a guessed dt_fs prints a visible line naming `set dt <fs>` / load input and plots suffix the time axis label. Values, analysis APIs and goldens unchanged. New `tests/test_dt_provenance.py`: 0/8 pass before, 8/8 after; touched modules otherwise unchanged (test_output_failures 7/7 after one CSV-header assertion now skips `# ` lines). See `docs/agent/REV-ANALYSIS-10.md`. |
| REV-ANALYSIS-11 · done (PR #107) | P2; AUDIT-20261104 B-1, MSD of an NPT/variable orthogonal box includes affine box scaling and system COM drift | `analyze_msd` gains opt-in `frame='comoving'` (fractional-coordinate displacements, MIC in fractional space, converted with the first frame's box length; non-periodic axes stay lab) and `remove_com=True` (mass-weighted drift of all atoms, `masses` per type, missing type raises). Result carries `msd_convention`; export csv/latex/summary write a header line, plots mark non-default conventions in the title; shell: `analyze msd [--species X] [--frame lab|comoving] [--remove-com]`. Defaults, values and goldens unchanged. Measured: tests/test_msd_comoving.py 1 of 18 pass before (the bad-input rejection) and 18 of 18 after; test_msd 29, test_analysis_params 11, test_triclinic_analysis 16, test_triclinic_session 19, test_audit_analysis 18, test_audit_workflow 14, test_output_failures 7, test_dt_provenance 8, test_species_selection 37, test_spin_species 8, test_periodicity 8, test_session_metadata 27, test_slab_reference 10 all 0 failures; test_regression_numeric 1 pass, 1 named skip (LKPR_SLOW). Slow MSD golden not re-run (NSCC only). See docs/agent/REV-ANALYSIS-11.md. |
| REV-ANALYSIS-12 · done (PR #110) | P2; follow-up of REV-ANALYSIS-10 / AUDIT-20261104 B-2 (issue draft 1 option a), ADR-0005 unchanged | A loaded log with established units and one numeric timestep now supplies the session `dt_fs` as explicit evidence when no input gives one (replaces the dump heuristic; time_basis note `log <path>: units metal, timestep 0.001`). Input/dump-derived explicit dt that differs from the log, or explicit units that differ, rejects the load that creates the conflict (state rolled back, source diagnostic), in both load orders; equal values pass. Variable or missing timestep and missing units contribute nothing and the shell prints why; changing timesteps still reject in `parse_log`. Manual `set dt` still wins; unload log or loading another log re-resolves; caches clear as before. `parse_log` gains a `timestep` key. Measured: tests/test_log_timestep.py 3 of 12 pass before (manual-wins, changing-timestep rejection, equal-values-any-order, which hold by construction) and 12 of 12 after; test_dt_provenance 8, test_session_metadata 27, test_run_metadata 24, test_session_overrides 6, test_parse_log_merge 2, test_log_integrity 12, test_thermo_steps 4, test_audit_workflow 14, test_output_failures 7, test_stale_cache 8, test_analysis_params 11, test_msd_comoving 18, test_lkpr_cli 7, test_execution_contract 19 all 0 failures, no skips. One existing test updated (test_session_metadata log/input disagreement now expects rejection at load). See docs/agent/REV-ANALYSIS-12.md. |
| REV-IO-8 · done (PR #69) | P3; AUDIT-20261101, parser edge cases | `parse_log` raises (file, block, both raw headers) when two thermo headers normalise to the same key instead of keeping the last; prep logs (`c_temp_mobile` only) and fixture logs unaffected. `compute_density_profile` accepts cell-only orthogonal frames (equal to the box-carrying frame) and warns on an empty trajectory with explicit range. `DumpReader.index` accepts only an exact `ITEM: TIMESTEP` line, matching streaming on NumPy and native. 5 new tests (4 fail before). See `docs/agent/REV-IO-8.md`. |
| REV-IO-9 · done (PR #74) | P3; AUDIT-20261101, hybrid pair_coeff substring match | Maintainer approved exact names (2026-11-02): hybrid sub-styles carry a species map, and styles skip the potential file (hdnnp), only by exact `_PAIR_STYLE_ALIASES` lookup (instance number stripped), like ADR-0005's classifier. Real LAMMPS names map as before; `ace`/`n2p2`/substring names no longer do; prep inputs unchanged. 3 new tests (2 fail before). See `docs/agent/REV-IO-9.md`. |
| REV-IO-10 · done (PR #83; follow-up #85) | P2; AUDIT-20261104 E-1, native and NumPy split atom rows differently | `_parse_block` rejects any atom-row separator outside space/tab/CR/LF/FF (VT, FS–US, NBSP, Unicode spaces) with ValueError naming file, step, row and code point, before the width check and either backend; the native ASCII byte split and `np.loadtxt` therefore tokenize identically. Measured before: NBSP row gave native `[0.2, 0.3, 0.0]` vs NumPy `[0.1, 0.2, 0.3]`, silently. 2 new tests (1 fails before), every access path, both backends; valid dumps and fixtures unchanged. Follow-up #85 (code review of #83): the streaming reader opens the dump as UTF-8 under any locale (a C locale raised `UnicodeDecodeError` on every access path), row numbers follow `splitlines` (CR line ends), the message says columns are space/tab-separated, tests split per backend with the `loadtxt` fallback forbidden, helpers shared via `tests/_util.py`. See `docs/agent/REV-IO-10.md`. |
| REV-IO-11 · done (PR #97) | P2; AUDIT-20261104 A-1, dumps with `ITEM: UNITS`/`ITEM: TIME` rejected | `DumpReader` accepts the optional `dump_modify units yes`/`time yes` items on the stream, index and lazy paths: `reader.units`, a `'time'` frame key only when present, `DumpIndex.times`/`LazyFrames.times` (NaN where absent); changed/late units, duplicates and non-finite times raise. The dump unit style is explicit session evidence: replaces guessed units, must match explicit input units (load rolls back), and with an explicit input timestep gives explicit dt; a guessed dt is dropped when the dump units contradict the heuristic guess. TIME-based dt is left to B-2. See `docs/agent/REV-IO-11.md`. |
| REV-IO-12 · done (PR #98) | P2; AUDIT-20261104 B-R1, dump timesteps not checked for order | The streaming and index paths of `DumpReader` issue one RuntimeWarning per pass at the first step that does not increase (repeated restart frame or concatenated runs), naming the step, its predecessor and the frame; frames keep file order and nothing is dropped. Raising in time-dependent analyses was left for a maintainer decision; **decided 2026-12-18: keep the warning, do not raise** (decisions.tsv). See `docs/agent/REV-IO-12.md`. |
| REV-IO-13 · done (PR #108) | P3; issue draft 4 of 2026-10-31, converters assign masses by element symbol so ACE type 2 (Fe_down, Mn slot) carries the Mn mass | `do_load` ends with a check that compares data-file Masses of types the resolved species map groups under one label; a gap above `TYPE_MASS_MISMATCH_AMU` (0.5 amu) raises one RuntimeWarning plus a shell warn line per load naming label, types and masses (ACE hint from `species_mass_hint` in `common/mapping.py`). Masses, species and analysis values unchanged; prep untouched. Measured: before, 0 warnings for the two fixture data files in every load order; after, exactly 1 per load in all 6 data/input/dump orders, 0 for equal masses or gaps below 0.5. Devlog `docs/agent/REV-IO-13.md`. |
| REV-IO-14 · done (branch `fix/rev-io-14-guess-warning`) | P3; found loading the SPC/E water reference, dump load printed a heuristic-guess warning (hdnnp, metal, dt_fs=1.0) for a real-units 2 fs run whose input metadata was explicit | `detect_forcefield` gains `warn=True`; `do_load` passes `warn=False` and `_warn_dump_guesses` warns after the metadata is published, naming only fields whose ADR-0005 status is `guessed` (full text unchanged when all three are guessed, none when all are explicit). Resolution order, values and CLI unchanged. Measured: before, 3 of 5 new tests failed (explicit input then dump, ACE fixture input then dump, partial input) with the full guess text; after, 5 of 5 pass. Devlog `docs/agent/REV-IO-14.md`. |
| REV-IO-15 · done (branch `fix/audit-a-io-p3`) | P3; AUDIT-20261104 A-2, streaming and `LazyFrames` disagreed on blank lines after a frame | `DumpReader.index()` trims trailing blank lines from each atom block, so a dump with blank lines between frames or at EOF loads through both paths with identical frames; a blank row inside the rows still fails on both. Measured: before, 2 of 3 new tests failed (`invalid atom lines, expected 3` from `LazyFrames`); after, pass with the native backend, with it disabled per reader and under `LKPR_NO_NATIVE=1`. Devlog `docs/agent/REV-IO-15.md`. |
| REV-IO-16 · done (branch `fix/audit-a-io-p3`) | P3; AUDIT-20261104 A-4, data-file header errors lost file and line | Atoms, atom types and `xlo xhi`-style header lines raise `ValueError` as `<file>:<line>: invalid ...` like the other data-file errors. Measured: before the message was `invalid literal for int() with base 10: 'x'`; after the new test passes for four malformed headers. Devlog `docs/agent/REV-IO-15.md`. |
| REV-IO-17 · done (branch `fix/audit-a-io-p3`) | P3; AUDIT-20261104 A-5, `parse_dump` docstring wrong about `max_frames=0` | The wrong docstring is removed (AGENTS.md section 5: a touched docstring is removed, not edited); the corrected description, including "None or 0 reads every frame", is in `docs/agent/REV-IO-15.md`. No behaviour change; pinned by `tests/test_dump_reader.py` (`test_stride_and_max_frames`). |
| REV-IO-18 · done (branch `fix/audit-a-io-p3`) | P3; AUDIT-20261104 A-7, three copies of the metal/real to fs conversion | `lammpkeeper.io.metadata.fs_per_time_unit` is the single table; `derive_dt_fs`, `parse_log`, `parse_input` and `SessionState._legacy_timestep` use it; values unchanged (metal 1000.0, real 1.0, other styles raise). Measured: before the new test failed with ImportError; after 2 of 2 pass and `test_dt_provenance`, `test_log_timestep`, `test_audit_parsers`, `test_execution_contract` pass. Devlog `docs/agent/REV-IO-15.md`. |
| REV-IO-19 · done (branch `fix/audit-a-io-p3`) | P3; AUDIT-20261104 A-8, `reaction_type` substring heuristic | `parse_input` compares whole element symbols (case-insensitive): `Fe Os` is no longer "Fe-O interaction". Fixture inputs classify as before. Measured: before `Fe Os` gave `Fe-O interaction`; after 2 of 2 new tests pass. Devlog `docs/agent/REV-IO-15.md`. |
| REV-IO-20 · done (branch `fix/audit-a-io-p3`) | P3; AUDIT-20261104 A-3, mid-run timestep change unparseable (design question) | Rejection kept; the `parse_log` error now names file, line and both values. Per-block dt options are written up in `docs/agent/REV-IO-15.md` for the maintainer. Measured: before the message had no line or values; after the new test passes and `test_log_timestep` still matches. |
| REV-IO-21 · done (branch `fix/rev-io-21-run-labels`) | P3; GEN-7 S8 finding, `parse_input` and `parse_log` name the runs of any input `equilibrate` and `oxidation` | A bare `Stage 2` or `Stage 3` number no longer selects a stage name; only the keywords `minim`, `equilibr`, `oxid` and `spin` plus `eq` do, so every Fe-O input (fixtures, generated ACE and ReaxFF) keeps its labels. In `parse_input` a print without a keyword ends the named stage and the next runs are `run1`, `run2` by run order; `config['label_notes']` and a `RuntimeWarning` say the labels were guessed and the post shell prints the note. In `parse_log` such lines no longer rename the stage (rows stay `md`). Measured: before 4 of 8 new tests failed (argon runs `['equilibrate', 'oxidation']`, made-up input `['minimize', 'equilibrate', 'equilibrate']`, log stage times with both Fe-O names); after 8 of 8 pass and the related modules pass. Devlog `docs/agent/REV-IO-21.md`. |
| REV-PREP-9 · done (branch `fix/rev-prep-9-staged-input-links`) | P2; AUDIT-20261104 D-1, a symlinked staged input turns a successful run into a failure | On success the generated job script no longer copies back staged inputs (input script, data, regions, potential) whose scratch copy is byte-identical to the submit-directory original; it prints `Unchanged staged input, not copied back: NAME`. A symlinked potential therefore no longer trips the copyback symlink preflight (before: exit 1, "failed to copy results", results left in scratch although LAMMPS exited 0). A staged input the run changed is still copied, so a linked destination is still refused; the failure archive still receives every input. §8 approval 2026-12-18. Measured: tests/test_staged_input_links.py 2 of 4 pass before, 4 of 4 after; copyback and job-script safety 35/35. See docs/agent/REV-PREP-9.md. |
| REV-PREP-10 · done (branch `fix/rev-prep-10-signal-copyback`) | P2; AUDIT-20261104 D-2, walltime/qdel kill leaves the run in scratch and no restart exists | The job script runs `mpirun` in the background with TERM/INT traps that forward TERM to the launcher, waits for its real exit status and then runs the normal copyback (nonzero status: fresh `failed_<JOBID>` archive), printing `Interrupted by SIGX`. The run.log `tee` ignores TERM and INT so the lines after the signal are kept. ACE and ReaxFF inputs write alternating `restart_${label}.a/.b` every `RESTART_INTERVAL_PS` = 10 ps of simulated time. §8 approval 2026-12-18. Measured: tests/test_job_signals.py 0 of 5 before, 5 of 5 after; with the copyback and job-script modules 44/44 three times; LAMMPS on planck expands the restart line to 10000 steps at dt 0.001 ps and alternates .a/.b. See docs/agent/REV-PREP-10.md. |
| REV-UI-7 · done (branch `fix/rev-ui-7-export-provenance`) | P2; AUDIT-20261104 C-2, exports carry no reproduction metadata | CSV/LaTeX exports end their header with `lammpkeeper: <version>`, `result: <cache key>`, `sources: input=…; dump=…; …`, `species: … (metadata|set types)`, `surface_z: … Å (auto|manual)` and `q_threshold: … e`; `export summary` marks the timestep `[explicit|guessed|manual]` and prints the same block under `Provenance:`. Existing first header lines unchanged. Measured: tests/test_export_provenance.py 0 of 4 before, 4 of 4 after; export-related modules 57 passed. Overwrite-without-notice is left out. See docs/agent/REV-UI-7.md. |
| REV-UI-8 · done (branch `fix/rev-ui-8-overwrite-notice`) | P2; AUDIT-20261104 C-2 remainder, plots and exports replace existing files silently | Plot saves, `export csv`, `export latex` and `export summary` still replace an existing file but print `Overwrote existing file: <path>` after the write, through one helper (`announce_overwrite`); names, flags and exit codes unchanged. Measured: tests/test_overwrite_notice.py 0 of 5 before, 5 of 5 after; fast suite 948 passed, 1 failed (timing flake in test_job_signals, passes alone), 2 skipped. See docs/agent/REV-UI-8.md. |
| REV-ANALYSIS-13 · done (branch `fix/audit-b-analysis-p3`) | P3; AUDIT-20261104 B-3, `analyze_charge_z` drops atoms outside the z bounds and KeyErrors on cell-only frames | One `RuntimeWarning` per frame counts the selected Fe/O atoms below `zlo` or at/above `zhi` (message names timestep and half-open bounds); cell-only frames read `cell.bounds`; a frame with neither `box` nor `cell` raises ValueError naming the missing z bounds. Result keys and values for in-box atoms unchanged. `tests/test_audit_b_analysis_p3.py`: 4 charge tests, 3 fail and 1 pass (silent case) before, 4 pass after. See `docs/agent/AUDIT-B-P3.md`. |
| REV-REF-6 · done (branch `fix/audit-b-analysis-p3`) | P3; AUDIT-20261104 B-4, `parse_cif` turns `Fe1A` into `Fea` | Without `_atom_site_type_symbol` the element is the leading one- or two-letter symbol of the label, validated against the periodic table; a label with no element prefix raises ValueError naming it. The type-symbol path and built-in crystals are unchanged (tested). Tests: 3 of 4 fail before, 4 pass after. See `docs/agent/AUDIT-B-P3.md`. |
| REV-ANALYSIS-14 · done (branch `fix/audit-b-analysis-p3`) | P3; AUDIT-20261104 B-7, `SpeciesMap` unhashable and unpicklable | `__hash__` over the frozenset of (label, members) pairs and `__reduce__` through the validating constructor; equal maps hash equal, pickle (all protocols), copy and deepcopy round-trip, and the clone stays immutable. Tests: 2 fail before, pass after. See `docs/agent/AUDIT-B-P3.md`. |
| REV-REF-7 · done (branch `fix/audit-b-analysis-p3`) | P3; AUDIT-20261104 B-8, stale 2.87 vs 2.8665 Å in the references docstring | Already fixed on this HEAD: no 2.87 remains in `lammpkeeper/domains/fe_oxidation/references.py` or `lammps_post/references.py`; the code uses 2.8665 (`_cubic_cell(2.8665)`). The only 2.87 left is the deliberate bin size in `lammps_post/plotting.py`. No code change. See `docs/agent/AUDIT-B-P3.md`. |
| REV-UI-9 · done (branch `fix/audit-c-shell-p3`) | P3; AUDIT-20261104 C-4, print-and-return failures exit 0 | Auto-detect failure in `load`, a missing recipe on `plot redo|edit|save_defaults`, no O atoms in `plot penetration_profile` and `cd` to a missing directory now count as command failures (`last_command_ok` False, `command_failures` incremented), so batch and one-shot runs exit 1. Tests: tests/test_shell_exit_status.py; fast suite 995 passed, 1 failed (test_job_signals timing flake, passes alone), 5 skipped. See docs/agent/REV-UI-9-15.md. |
| REV-UI-10 · done (branch `fix/audit-c-shell-p3`) | P3; AUDIT-20261104 C-6, `--batch ""` entered the interactive loop | An empty or blank `--batch` path is a usage error (exit 2, same path as `--batch` with `--analyze`). Tests: tests/test_shell_exit_status.py; fast suite 995 passed, 1 failed (test_job_signals timing flake, passes alone), 5 skipped. See docs/agent/REV-UI-9-15.md. |
| REV-UI-11 · done (branch `fix/audit-c-shell-p3`) | P3; AUDIT-20261104 C-7, `do_plot` created output_dir before validation | Plot type, options and sources are validated before `output_dir` is set and created; `plot nonsense` and `plot thermo` without a log leave no directory. Tests: tests/test_shell_exit_status.py; fast suite 995 passed, 1 failed (test_job_signals timing flake, passes alone), 5 skipped. See docs/agent/REV-UI-9-15.md. |
| REV-UI-12 · done (branch `fix/audit-c-shell-p3`) | P3; AUDIT-20261104 C-8, `surface_z == 0.0` shown as not set | `info` and the dump-load message test `is not None`. The stale recipe z_focus half is REV-UI-5 territory: recipe reuse by batch and redo is the behaviour REV-UI-5 (cc159d8) settled, so it is unchanged. Tests: tests/test_shell_exit_status.py; fast suite 995 passed, 1 failed (test_job_signals timing flake, passes alone), 5 skipped. See docs/agent/REV-UI-9-15.md. |
| REV-UI-13 · done (branch `fix/audit-c-shell-p3`) | P3; AUDIT-20261104 C-9, help omitted newer commands | `help` lists `plot redo|edit|recipes|save_defaults`, `analyze penetration_trend`, `plot penetration_trend|penetration_profile` and the plot types; a test requires every `do_*` command and plot type in the text. `set theme` has no aliases in the code, so none are documented. Tests: tests/test_shell_exit_status.py; fast suite 995 passed, 1 failed (test_job_signals timing flake, passes alone), 5 skipped. See docs/agent/REV-UI-9-15.md. |
| REV-UI-14 · done (branch `fix/audit-c-shell-p3`) | P3; AUDIT-20261104 C-3, manual `set dt` vs log dt in thermo plots | Resolution order kept (ADR-0005: an override must not rewrite log evidence; REV-ANALYSIS-12). `_thermo_plot_metadata` now warns when a manual dt differs from the log timestep (the case where the log is loaded after `set dt`). Tests: tests/test_shell_exit_status.py; fast suite 995 passed, 1 failed (test_job_signals timing flake, passes alone), 5 skipped. See docs/agent/REV-UI-9-15.md. |
| REV-UI-15 · done (branch `fix/audit-c-shell-p3`) | P3; AUDIT-20261104 C-5, silently ignored options | Dump-only load options (`--max --stride --lite --all-columns --cache-mb`) on log/data/input/manifest and extra values after `set z_focus auto|off|none|reset` raise. Comma splitting of `load` paths is unchanged (maintainer question). Tests: tests/test_shell_exit_status.py; fast suite 995 passed, 1 failed (test_job_signals timing flake, passes alone), 5 skipped. See docs/agent/REV-UI-9-15.md. |
| REV-TEST-7 · done (branch fix/audit-e-tooling-p3) | P3; AUDIT-20261104 E-9, runner catches only Exception | `tests/run.py` counts any `BaseException` from a test (for example `SystemExit(0)`) as a FAIL with traceback and continues; `KeyboardInterrupt` stops the run, prints the summary line and exits 130. `tests/test_runner_baseexception.py` failed before (SystemExit escaped `main()`, interrupt aborted the process), 2 pass after. Not done: a check that executed modules equal `len(MODULES)`. See `docs/agent/REV-E-TOOLING-P3.md`. |
| REV-EXEC-4 · done (branch fix/audit-e-tooling-p3) | P3; AUDIT-20261104 E-10, `__main__.py` exits at import | `sys.exit(main())` sits under `if __name__ == '__main__'`; importing `lammpkeeper.__main__` no longer runs the CLI, `python -m lammpkeeper --help` unchanged. `tests/test_main_import_guard.py`: import test failed before (usage text printed), 2 pass after. See `docs/agent/REV-E-TOOLING-P3.md`. |
| REV-EXEC-5 · done (branch fix/audit-e-tooling-p3) | P3; AUDIT-20261104 E-5, exec symlink loop and non-regular logs | `_fingerprint` turns the `RuntimeError` of `resolve(strict=True)` (Python < 3.13) into `OSError(ELOOP)` so the response is `io_error`, and refuses any input that is neither a regular file nor a FIFO (`/dev/zero`, other devices, sockets, directories) before `parse_log` opens it. FIFOs are still read because `tests/test_rust_cli.py` uses them as the blocking log of its timeout and cancel tests (open question in the report). `tests/test_exec_input_guards.py`: 2 of 4 exec tests failed before (simulated loop gave `internal_error`, `/dev/zero` reached `parse_log`), all pass after. A real loop already gave `io_error` on Python 3.14 (this host). No size cap for regular files. See `docs/agent/REV-E-TOOLING-P3.md`. |
| REV-EXEC-6 · done (branch fix/audit-e-tooling-p3) | P3; AUDIT-20261104 E-6, KeyboardInterrupt turned into input_changed | The stat-identity check in `summarize_thermo_file` runs only after success or an `Exception`; `KeyboardInterrupt`/`SystemExit` propagate unchanged. `test_keyboard_interrupt_during_parse_propagates_even_if_file_changed` failed before (`InputChangedError ... original error: KeyboardInterrupt`), passes after. See `docs/agent/REV-E-TOOLING-P3.md`. |
| REV-OPS-2 · done (branch fix/audit-e-tooling-p3) | P3; AUDIT-20261104 E-R7, build.sh overwrites a mapped .so | `native/build.sh` copies to `_dumpparse.abi3.so.tmp.$$` and `mv -f`s it over the target (EXIT trap removes the temp on failure); mode stays 100755 and shellcheck passes. `tests/test_native_build_script.py` (stub cargo): inode kept before, replaced after. See `docs/agent/REV-E-TOOLING-P3.md`. |
| REV-VERIFY-4 · done (branch fix/audit-e-tooling-p3) | P3; AUDIT-20261104 E-R9, verify_refs.py same-second evidence overwrite | `verify_refs.py` claims its evidence directory with `os.mkdir` and falls back to `<stamp>-<n>-<sha>-refs`; existing evidence is never reused. Frozen-clock test: one directory before, two after. Outside a git checkout the SHA part is `nogit`, as in `verify.sh` (found by planck layer 3 on 415af56, fixed in b0e46e6). See `docs/agent/REV-E-TOOLING-P3.md`. |
| REV-VERIFY-5 · done (branch fix/audit-e-tooling-p3) | P3; AUDIT-20261104 E-R10, verify SKILL.md cleanup deletes default evidence | `.claude/skills/verify/SKILL.md` Launch exports `LKPR_VERIFY_DIR` before the throwaway HOME is created; Evidence and Cleanup text updated and the false 'starts no processes' claim removed. Doc test failed before, passes after. See `docs/agent/REV-E-TOOLING-P3.md`. |
| REV-VERIFY-6 · done (branch fix/audit-e-tooling-p3) | P3; AUDIT-20261104 E-8 item 1, summary line for exception ERROR | `verify_refs.py` summary and console header use the last traceback line (exception type and message) for exceptions. Open from E-8: item 3 (native parser not in doctor/results.json) and item 4 (verify.sh exits 0 with fixture missing) wait for a maintainer decision; the dirty-tree SHA marker is not done. See `docs/agent/REV-E-TOOLING-P3.md`. |
| REV-PREP-11 · done (branch fix/audit-d-prep-p3) | P3; AUDIT-20261104 D-3, velocity_seed accepted 0, negatives and out-of-range values | `set velocity_seed`/`vseed` accept 1 to 2147483647 (LAMMPS `velocity create` refuses seed <= 0; INT_MAX from `inumeric`), with a usage-style message; the key is in the `set` usage text and tab completion. Tests: tests/test_prep_audit_p3.py. Layer 1 and the touched modules green; planck layer 3 in `docs/waiting-for-user.md`. See `docs/agent/REV-PREP-D-P3.md`. |
| REV-PREP-12 · done (branch fix/audit-d-prep-p3) | P3; AUDIT-20261104 D-5, `--batch` silently ignored with `--build/--write/--preview/--matrix` | `lammps_pre` CLI exits 2 with `--batch cannot be combined with ...` for the combination (as `--batch` with `--analyze` in post). Tests: tests/test_prep_batch_flags.py. Layer 1 and the touched modules green; planck layer 3 in `docs/waiting-for-user.md`. See `docs/agent/REV-PREP-D-P3.md`. |
| REV-PREP-13 · done (branch fix/audit-d-prep-p3) | P3; AUDIT-20261104 D-7, external data-file masses not checked | `load` warns per type when the file mass differs from the active preset mass by more than 0.05 amu, naming type, both values and preset. Warning only. Tests: tests/test_prep_audit_p3.py. Layer 1 and the touched modules green; planck layer 3 in `docs/waiting-for-user.md`. See `docs/agent/REV-PREP-D-P3.md`. |
| REV-PREP-14 · done (branch fix/audit-d-prep-p3) | P3; AUDIT-20261104 D-8, ReaxFF-2010 and -2015 share file names | `write_all` warns when the target directory holds `reaxff_oxidation.in` of the other ReaxFF version. The matrix path never mixes versions in one call. Names and layout unchanged. Tests: tests/test_prep_audit_p3.py. Layer 1 and the touched modules green; planck layer 3 in `docs/waiting-for-user.md`. See `docs/agent/REV-PREP-D-P3.md`. |
| REV-PREP-15 · done (branch fix/rev-prep-15-child-path, local) | P3; AUDIT-20261104 D-11, job child puts the run directory on `sys.path` | Maintainer chose option (b) (2026-12-24): when the child runs `sys.executable`, the job sets `PYTHONSAFEPATH=1` and puts the parent's package root first on the child's `PYTHONPATH`; other interpreters keep today's environment. `tests/test_jobs_child_path.py` (4) includes an uninstalled-tree case. See `docs/agent/REV-PREP-15.md`. |
| REV-PREP-16 · done (branch fix/audit-d-prep-p3) | P3; AUDIT-20261104 D-12 help part, `vacuum` called a vacuum thickness | Help says gas band depth above the lower O wall and that the box top follows the sampled O heights when o2 > 0. Builder unchanged. Tests: tests/test_prep_audit_p3.py. Layer 1 and the touched modules green; planck layer 3 in `docs/waiting-for-user.md`. See `docs/agent/REV-PREP-D-P3.md`. |
| REV-PREP-17 · done (local branch fix/rev-prep-17-seeds-from-seed) | P3; AUDIT-20261104 D-13, ACE spin, MC and Stage 0 velocity seeds were fixed literals | The four seeds are equal-style variables derived from `SEED` with `(((SEED-1)%2147483646+1)*a)%2147483647`; LAMMPS evaluation measured on planck and frozen in `tests/test_ace_seeds.py`. Changes every ACE input (announced, section 8 approval 2026-12-24). Damping and static groups unchanged. `docs/agent/REV-PREP-17.md` |
| REV-PREP-18 · done (local branch fix/rev-prep-18-dump-junction) | P3; AUDIT-20261104 D-10, the ACE stage 3b dump wrote the junction frame twice | `dump_modify traj_ox2 ... delay $(step+(step%<dense interval>==0))` skips the junction step exactly when the dense dump already wrote it; `delay` is an absolute timestep (measured on planck, LAMMPS 29 Aug 2024). Changes the ACE input only (announced, maintainer option (a), 2026-12-24); ReaxFF has no second oxidation dump. S0 ACE input hashes rebaselined in a separate commit. `docs/agent/REV-PREP-18.md` |
| REV-UI-6 · done (PR #99) | P2; AUDIT-20261104 C-1, z-range prompts drop input silently | The pressure slab prompt and the density/structure/snapshot z-focus prompts parse through one `_parse_z_range`: `lo:hi`, `lo,hi`, `lo hi` and `lo-hi` with signed bounds (`-5-80` is (-5, 80)); malformed, reversed or nonfinite answers fail the plot before plotting or saving a recipe. Defaults are formatted with `:g` as `lo:hi`, so saved negative or narrow bounds round-trip, and a surface at or below z = 0 offers `none`. 9 new tests (6 of the 7 runnable on main fail there). See `docs/agent/REV-UI-6.md`. |
| AUDIT-20261104-REVIEW · done (PR #100) | P3; review of PRs #97–#99 | Three low findings fixed: the shell's provenance warnings (dump step order, heuristic metadata) now repeat on every command instead of once per Python session, while caller warning filters still apply; the common plot options (`plot charge_z`, `oar`, `penetration`, `penetration_trend`, `dissociation`) parse their z-focus answer with `_parse_z_range` and keep the current focus with a message on a typo; a blank line between `ITEM: UNITS`/`ITEM: TIME` and its value now raises on the index path as on the stream path. Two flaky `lkpr-rs` TUI unit tests fixed (inherited pipe fds, ETXTBSY on the fake backend). Docstrings, `help`, AUDIT/roadmap/coverage records brought up to date. 3 new tests (all fail before). See `docs/agent/AUDIT-20261104-REVIEW.md`. |
| REV-RS-1 · done (PR #86) | P3; AUDIT-20261104 E-2, lkpr-rs panics on non-UTF-8 argv | `lkpr-rs` collects `args_os()` and reports a non-UTF-8 argument as a usage error (exit 2) naming its position, instead of the `std::env::args()` panic (exit 101); a non-UTF-8 `LKPR_PYTHON` is named as such (with the remedy) instead of "no Python environment selected", and an empty path from `--python` or `LKPR_PYTHON` is the same usage error (before: exit 1 from one, exit 2 from the other). Non-UTF-8 paths stay unsupported by `lkpr-rs` (request JSON carries text only; `lkpr run` has no argv route either). 2 new `tests/cli.rs` tests (both fail before). See `docs/agent/REV-RS-1.md`. |
| REV-RS-2 · done (PR #87) | P3; AUDIT-20261104 E-3 and E-7, lkpr-rs human mode | Human-mode output (`doctor`, `thermo-summary`, `--help`, `--version`) is collected and written once through `print_raw`, so a closed pipe or full disk is `output_write_failed` (exit 1) as in `--json`, not a `println!` panic (exit 101); the final error line ignores a stderr write error instead of panicking. Backend strings are printed with control characters escaped (`\u{1b}`, `\r`, `\n`; captured stderr keeps line breaks), so a crafted log cannot inject terminal escapes or extra table rows; `--json` is unchanged. 2 new `tests/cli.rs` tests and 1 unit test (both CLI tests fail before). See `docs/agent/REV-RS-2.md`. |
| REV-RS-3 · done (PR #88) | P3; AUDIT-20261104 E-4, lkpr-rs stdout stragglers | When the backend exits on its own but a member of its process group keeps the stdout pipe open past `STDOUT_CLOSE_WAIT` (5 s), `lkpr-rs` now SIGTERMs the group, waits up to `KILL_GRACE` (2 s) for the pipe to close, SIGKILLs the group and only then reaps the leader (exit detected with waitid WNOWAIT so the group id stays reserved). Still exit 1 with a message saying the group was signalled (a holder that left the group via `setsid` is out of reach and stays reported); before, the straggler was left running and kept the inherited stderr open for any pipeline consumer. See `docs/agent/REV-RS-3.md`. |
| REV-UI-4 · done (PR #70) | P3; AUDIT-20261101, CLI flag failures | CLI style flags and `--find` run through `onecmd`, so a bad value or an explicit `--find` with no match exits 1 without a traceback; `--dpi 0` is validated, not ignored; dpi/fontsize/linewidth/markersize/grid_alpha/figsize/z_focus reject nonfinite, non-positive or reversed values before any state change; `--batch` with `--analyze`/`--plot` is a usage error (exit 2). 7 new tests (5 fail before). See `docs/agent/REV-UI-4.md`. |
| VERIFY-REF-2 · done (PR #56) | P2/P3; AUDIT-20261101, reference-check schema | `verify_refs.py`: a compute id without a reference file is a named ERROR (exit 1) unless listed with a reason in `MISSING_REFERENCE_ALLOWED` (empty); empty/missing/non-object `reference`, `kind`, `tolerance`, unknown or invalid tolerance entries and unreadable JSON are schema ERRORs, never a crash or vacuous PASS; measured keys absent from the reference are ERRORs (all six references already list every key). 14 new tests (12 fail before). See `docs/agent/VERIFY-REF-2.md`. |

## Suggested order

**Status checkpoint (2026-10-31, maintainer requested review of development,
roadmap and logs):** main is `a974563` (PR #32). Measured repository state:

- Merged since the prior-work review: ARCH-1 (#28), EXEC-1 (#29), EXEC-2 (#30),
  AGENT-1 (#31) and the detailed interface roadmap (#32). Their logs, CHANGELOG
  and `INTERFACE-ROADMAP.md` agree with GitHub state. UI-1 is the next interface
  item; UI-2 and AGENT-2 are not started.
- **REV-ANALYSIS-1 (PR #26) and REV-ANALYSIS-2 (PR #27) are open, implemented and
  verified only on their original base `84ee8d1`.** Each now conflicts with main in
  `CHANGELOG.md` and `tests/run.py` (`git merge-tree`), and they conflict with each
  other in those files plus `BACKLOG.md`. Their `analysis.py` edits merge textually,
  but no combined branch has been verified. Rebase, resolve, rerun failing-first and
  full verification, then merge only with maintainer approval. Their rows below are
  updated to show this state; main previously still listed them as untouched.
- **GEN-2 proposal numbering conflict:** the unmerged local proposal on
  `gen/gen-2-explicit-metadata` (`e019dd7`, never pushed) is named ADR-0004, but
  accepted ADR-0004 is now the interface ADR. Renumbered locally to ADR-0005 in
  `e273ce0` (content unchanged); it still needs a rebase on main before
  publication and remains proposed, not accepted. Its manifest decision
  follows ADR-0001 (no units/pair_style/timestep in the manifest); the older GEN-2
  target text below and the GEN-2 row of `INTERFACE-ROADMAP.md` were corrected.
- **Unlogged local work:** branch `skills/verify-reference-checks` (three local
  maintainer commits, not pushed) adds `.claude/skills/verify`, returns RDF
  `frame_window` provenance and changes legend/export headers. It is not yet in
  BACKLOG/CHANGELOG. Its slow RDF golden test now hashes only numeric fields; the
  stored fingerprint is unchanged, but the hashed object changed, so record this
  explicitly under the golden rules (§7) when the branch is published. It merges
  cleanly with main (`git merge-tree`); its verification is not recorded here.
- Fresh full verifier on clean `a974563` worktree (expanded Python 3.12; native
  extension not present in that worktree, so NumPy path): **487 passed, 0 failed,
  6 skipped**; the six skips are the known native-only checks. Post analyses/real
  plots and prep artifacts/script syntax passed. Evidence:
  `/tmp/opencode/status-check-main/20261031T233839-a974563-full`. Native,
  MDAnalysis, pytest and HPC were not run in this check.
- Order recommendation: finish/merge the already-verified integrity fixes
  (#26/#27) and other silent-result REV items before exposing those analyses
  through new interfaces. UI-1 may proceed for `thermo.summary` only.

**Update and priority decision (2026-11-01, maintainer approved):**

- Since the checkpoint: PR #26 (REV-ANALYSIS-1) and #27 (REV-ANALYSIS-2) were
  merged after resolving their conflicts against main and re-verifying; #34
  (REV-TEST-2) fixed a load-sensitive EXEC-2 timeout test found during that
  work; #35 published the maintainer's local `skills/verify-reference-checks`
  work as VERIFY-REF-1/RDF-PROV-1. Final merged-main check after #27: native
  **519/0/0** (`/tmp/opencode/main-after-27/20261101T003923-9b40f04-full`).
- The checkpoint bullets above about #26/#27 being open and the local branch
  being unlogged are now historical.
- **Order:** the silent-result integrity batch comes before UI-1 and before GEN-2
  resumes: REV-ANALYSIS-3 → REV-ANALYSIS-5 → REV-SESSION-1 → REV-SESSION-2 →
  REV-ANALYSIS-4 → REV-IO-4 → REV-IO-6 → REV-SESSION-3. One item per branch/PR,
  failing-first. After the batch: UI-1, then the GEN-2 ADR-0005 approval review.
  `INTERFACE-ROADMAP.md` §1 and §12 follow this order.

**Integrity batch complete (2026-11-01):** all eight items merged, each with
failing-first tests and native + forced-NumPy full verification:
REV-ANALYSIS-3 (#37), REV-ANALYSIS-5 (#38), REV-SESSION-1 (#39), REV-SESSION-2
(#40), REV-ANALYSIS-4 (#41), REV-IO-4 (#42), REV-IO-6 (#43), REV-SESSION-3 (#44).
Earlier the same day: REV-ANALYSIS-1/2 (#26/#27), REV-TEST-2 (#34),
VERIFY-REF-1/RDF-PROV-1 (#35). Found during the batch and recorded, not fixed:
REV-ANALYSIS-6 (P3, extreme-image RDF candidate wrap). REV-SESSION-2's first
full verifier caught a regression in `analyze all` (slab reference), fixed before
merge. Review table: **14 done, 24 open** (incl. REV-ANALYSIS-6). Merged-main
full verifier after #44 (`37e077b`, native): **582 passed, 0 failed, 0 skipped**;
post/plots and prep passed. Evidence:
`/tmp/opencode/main-after-batch/20261101T022348-37e077b-full`.

**Update 2026-11-01 (later):** UI-1 done (#46); ADR-0005 accepted (#47) and GEN-2
done (#48 model/classifier, #49 session routing). Next by the integrity-first rule:
REV-IO-7 (prep's own ACE input cannot be loaded by post), then GEN-4 or UI-2.

**Whole-code audit (2026-11-01, maintainer requested):** four read-only area
reviews plus mechanical checks; see `docs/agent/AUDIT-20261101.md`. Fixed with
failing-first tests: thermo plots ignored `set dt` when the input declared a
timestep; `${var}` in `units`/`atom_style`/`pair_style` became explicit raw
metadata; `lkpr-rs` missed an overflow in the poll where the backend exited and
exited 0 when `--json` output could not be written. Recorded, not fixed:
REV-EXEC-1/2/3, REV-ANALYSIS-7/8/9, REV-IO-8/9, REV-UI-4, VERIFY-REF-2, plus
additions to REV-UI-3 and REV-PLOT-2. Also found and fixed: REV-TEST-3, a Ctrl-C
test that failed whenever the runner inherited SIGINT=SIG_IGN. Review table:
**15 done, 35 open**.
Next is unchanged: REV-IO-7.

**REV-PREP-7 (2026-11-01, maintainer approved):** reproducing REV-IO-7 showed
that prep's ACE input itself is invalid LAMMPS (two-argument `min`/`max`, since
`7f42305`). It is fixed first, as P1; REV-IO-7 follows in its own PR. Review
table: **16 done, 35 open**.

**REV-IO-7 (2026-11-01):** done after REV-PREP-7; post loads prep's ACE and
ReaxFF inputs. Review table: **17 done, 34 open**. Next candidates: GEN-4 or
UI-2 (maintainer to choose), or the new P2 rows from AUDIT-20261101.

**Status checkpoint (2026-11-02, maintainer requested remote sync, branch
cleanup and roadmap update):** main is `196f597` (PR #61). Measured repository
state:

- Merged since REV-IO-7 (#53): the AUDIT-20261101 P2 rows REV-EXEC-1 (#54),
  REV-ANALYSIS-7 (#55), VERIFY-REF-2 (#56), REV-ANALYSIS-9 (#57), REV-EXEC-2 (#58),
  REV-ANALYSIS-8 (#59), REV-UI-3 (#60) and REV-EXEC-3 (#61). Their rows above now
  cite PR numbers instead of "this PR". Review table: **25 done, 26 open**.
- No open PRs. All 61 merged or superseded remote branches and all local feature
  branches were deleted at the maintainer's request; only `main` remains. The one
  unmerged branch, `fix/hpc-1-job-script-safety`, belonged to closed PR #5, whose
  work landed through PR #9; its commits stay reachable through PR #5 on GitHub.
- All 113 non-merge commits since `a974563` are authored by
  `Kim Donghwan <e1075536@u.nus.edu>`.
- Latest recorded full verification (REV-EXEC-3, `1981f70`): native **691/0/0**,
  forced NumPy **682/0/9**; post and prep passed. The nine NumPy skips are the six
  known native-only checks plus three REV-IO-4 native-comparison tests; each was
  recorded as passing natively in the same runs (REV-IO-4.md, UI-1.md). Those
  `/tmp/opencode` evidence directories are not present on this machine, so this
  checkpoint cites the logs and did not rerun them.
- Open P2 review rows: REV-IO-2/3/5, REV-REF-2/3/4, REV-PREP-2/3/5, REV-PLOT-1/2,
  REV-UI-1, REV-VERIFY-1/3, REV-OPS-1. REV-PREP-2/3/5 need generated-input,
  structure or job-script approval (human gate §8).
- Next candidates (maintainer to choose): the remaining P2 rows that need no
  human gate (REV-IO-2/3/5, REV-REF-2/3/4, REV-PLOT-1/2, REV-UI-1, REV-VERIFY-1/3,
  REV-OPS-1), GEN-4, UI-2 or AGENT-2. `INTERFACE-ROADMAP.md` §12 lists them.

**Checkpoint (2026-11-02, later; maintainer requested housekeeping and the REV-IO rows):**
main is `c845ef2` (PR #74).

- **Merged since the checkpoint above, by two sessions working in parallel under the maintainer's identity:**
  - #62–#66: roadmap sync, REV-VERIFY-1, REV-VERIFY-3, REV-UI-1 and REV-OPS-1 part 1.
  - #68: REV-UI-3 follow-up (`export summary` creates the output directory again).
  - #69: REV-IO-8.
  - #70: REV-UI-4.
  - #71–#74: REV-IO-2, REV-IO-3, REV-IO-5 and REV-IO-9. The REV-IO-9 mapping convention was approved by the maintainer on 2026-11-02.
- **REV-VERIFY-3 was implemented twice.** Only #64 was merged; the duplicate branch is archived locally as a tag. Tell each session its items before starting, to avoid this.
- **Open PR:** #67 (REV-OPS-1 part 2), owned by the other session.
- **Every REV-IO row is done.** Review table: **34 done, 17 open**.
  - Open P2: REV-REF-2/3/4, REV-PLOT-1/2 and REV-OPS-1 part 2.
  - REV-PREP-2/3/5/6 need generated-input approval (§8).
- **Each merged PR above:** passed the native and forced-NumPy full verifier plus the reference checks before merge. Its log records the evidence.

**Checkpoint (2026-11-02, end of day):** main is `20ca937` (PR #80).

- **Merged after #75, all P3 rows chosen so they do not overlap the other session's REF/PLOT/OPS candidates:**
  - #76: REV-ANALYSIS-6
  - #77: REV-UI-2
  - #78: REV-PREP-4
  - #79: REV-GEOM-1 (the maintainer chose the face convention)
  - #80: REV-VERIFY-2
- **New rows:**
  - REV-UI-5: batch plots save no recipe.
  - REV-PREP-8: generated job scripts rely on exclusive `mkdir`, which is not atomic with uutils `mkdir` 0.8.0, as measured on the dev host.
- **Review table: 39 done, 14 open.** Open rows: REV-REF-2, REV-REF-3, REV-REF-4, REV-PREP-2, REV-PREP-3, REV-PLOT-1, REV-PLOT-2, REV-UI-5, REV-OPS-1 · part 1 done (PR #66), REV-TEST-1, REV-REF-5, REV-PREP-5, REV-PREP-8, REV-PREP-6.

**Checkpoint (2026-11-04, comment and roadmap audit):** main is `faf078a` (PR #95); this audit is PR #96 (`AUDIT-20261104-DOCS`, documentation only).

- **Merged since the 2026-11-02 end-of-day checkpoint (`20ca937`):** #81 backlog sync; #82 `AUDIT-20261104.md` (document); #83/#85 REV-IO-10; #84 UI-2 design record; #86 REV-RS-1; #87 REV-RS-2; #88 REV-RS-3; #89 UI-2 (`lkpr-rs tui`); #90 REV-TEST-4; #91 REV-PLOT-1; #92 REV-PLOT-2; #93 REV-REF-3; #94 REV-REF-2; #95 REV-REF-4.
- **This audit (PR #96):** every docstring and comment in `lammps_post/` was read against the code; the ones that had drifted were corrected (see the devlog). The 33 undocumented test helpers and the 51 Rust `fn`s added since the 2026-11-01 audit now carry English docstrings/comments (scan: 119 Python files, 0 missing; 197 Rust `fn`s, 0 missing). Two user-visible strings changed: the penetration-trend legend (`√t guide`, it is a scaling guide, not a fit) and the `help` lines for `plot`. `MIGRATION.md`, `README.md`, `INTERFACE-ROADMAP.md` and `COMMENT_COVERAGE.md` describe `faf078a`; this table's REV-PLOT-2 row uses the shared row format and the blank line that split the table before REV-TEST-4 is gone.
- **Review table: 49 done, 9 open** (52 done after REV-IO-11, PR #97, REV-IO-12, PR #98, and REV-UI-6, PR #99). Open rows: REV-PREP-2, REV-PREP-3, REV-PREP-5, REV-PREP-6, REV-PREP-8 (generated inputs, structures or job scripts; AGENTS.md §8 gate), REV-UI-5, REV-OPS-1 (part 2), REV-TEST-1, REV-REF-5.
- **Untriaged, no rows yet:** the parent-verified P2 findings of `AUDIT-20261104.md` other than E-1, A-1, B-R1 and C-1 (A-1 is REV-IO-11, PR #97; B-R1 is REV-IO-12, PR #98; C-1 is REV-UI-6, PR #99): B-1 (MSD includes affine box scaling), B-2 (guessed `dt_fs` carries no provenance), C-2 (exports carry no reproduction metadata), D-1 (symlink in the submit dir turns a successful run into a failure), D-2 (no walltime/SIGTERM handling in job scripts). E-1 to E-4 and E-7 are done (REV-IO-10, REV-RS-1/2/3). A row is added when an item is picked; D-1/D-2 fall under the §8 gate.
- **Follow-up noted, not changed here:** `shell.py` `_export_summary` has an unreachable `elif isinstance(data, dict)` branch directly after an `if isinstance(data, dict)` test on the same value (dead code; remove with the next shell change that has a test).
- **Verification of PR #96:** full runner native 769/0/26, NumPy (`LKPR_NO_NATIVE=1`) 756/0/39; `cargo test --offline` 38 unit + 20 CLI passed, `cargo fmt --check` and `cargo clippy --all-targets -D warnings` clean. Measured pitfall: the two fake-backend cancel tests in `src/tui/client.rs` time out at the 10 s kill ladder when `cargo test` runs as a background `&` job of a non-interactive shell, because POSIX makes such jobs ignore SIGINT and bash keeps the inherited ignore for the fake backend; run cargo test from a foreground shell or reset SIGINT to its default first.

**Checkpoint (2026-11-04, review of #97–#99):** main is `96df725` (PR #99); this review is PR #100 (`AUDIT-20261104-REVIEW`).

- **Merged since the comment and roadmap audit checkpoint (`faf078a`):** #96 AUDIT-20261104-DOCS; #97 REV-IO-11 (A-1); #98 REV-IO-12 (B-R1); #99 REV-UI-6 (C-1).
- **This review (PR #100):** the three merged fixes were reviewed; no high or medium finding. Three low findings and two Rust test flakes are fixed (see the row and the devlog). Comment scan: 122 Python files / 1822 definitions, 0 missing (21 test definitions from #97–#99 documented here); Rust 197 `fn`s in 8 files, 0 missing.
- **Review table: 53 done, 9 open.** Open rows unchanged: REV-PREP-2, REV-PREP-3, REV-PREP-5, REV-PREP-6, REV-PREP-8 (AGENTS.md §8 gate), REV-UI-5, REV-OPS-1 (part 2), REV-TEST-1, REV-REF-5.
- **Untriaged, no rows yet:** `AUDIT-20261104.md` P2 B-1, B-2, C-2, D-1, D-2 (D-1/D-2 under the §8 gate).
- **Follow-up still open:** the unreachable `elif` in `shell.py` `_export_summary`.

**Checkpoint (2026-12-24 night, continuation session):** `main` unchanged (`1a55908`). Items 40 to 48 of the stack are pushed with one PR each (#153 to #161, 2026-12-25 morning; table in `docs/waiting-for-user.md`), and REV-PREP-19 is PR #162 on item 48. Three new items, built in parallel on separate branches from the stack tip `c627bed`: AGENT-2 (dependency-free local stdio MCP adapter, `docs/agent/AGENT-2.md`; layer 3 on planck for `5c1f6f2`: NumPy 1252 / 0 / 15, native 1265 / 0 / 2, `/verify-lkpr full` PASS on both reference systems) and the GEN-6 design step (ADR-0007 proposed, `docs/agent/GEN-6.md`; nothing implemented, AGENTS.md section 9 stop). Both were reviewed by independent reviewers before this checkpoint; AGENT-2 took 6 fixes, ADR-0007 16 corrections. The third is REV-TEST-8 (`docs/agent/REV-TEST-8.md`, tests and docs only): the pre-push failures of item 40 came from the push loop running the hook with SIGINT ignored, which bash cannot undo, plus a matplotlib font-cache rebuild in fresh-HOME children under load; the tests now set the dispositions they need and share one font cache, checked by a base-against-fix stress run on planck. It also found a job script hang after SIGTERM in the generated `run.sh`, a section 8 change left for the maintainer (question 7).

- **Review table: 110 done, 0 open** (unchanged).
- **Next, not blocked:** none. REV-PREP-19 (the job script hang) approved on 2026-12-25 and done on `fix/rev-prep-19-job-script-wait` (PR #162), AGENT-2 needs real-host checks, GEN-6 needs the ADR-0007 answers, GEN-7 needs the argon run, the HDNNP entry needs its reference input.

**Checkpoint (2026-12-24 evening, maintainer answer "lammpkeeper전부 승인", "권고안대로"):** `main` unchanged (`1a55908`). Questions 1 to 7 of the afternoon list answered with the recommended options: the unpushed commits from item 14 on were rewritten so that the other repository appears only as "a planned parent repository" (backups kept locally); REV-PREP-18 (AUDIT D-10) fixed and the two ACE input hashes of the S0 proof rebaselined in a dedicated commit; version 1.3.0 with a 2.0.0 removal notice for the legacy packages; REV-IO-21 (generic run labels) fixed. Items 14 to 48 are pushed with one PR each. Open: the maintainer's argon run (GEN-7 done), the HDNNP reference input, two small questions in `docs/waiting-for-user.md`.

- **Review table: 110 done, 0 open** (REV-PREP-18 and REV-IO-21 added).

**Checkpoint (2026-12-24, maintainer answer "둘 다 이대로 진행"):** `main` unchanged (`1a55908`). Items 1 to 13 of the waiting list are open as PRs #114 to #126, each based on the branch below it; items 14 to 27 are held for a review of passages about a planned parent repository (question 1 of `docs/waiting-for-user.md`). ADR-0006 accepted; GEN-7 S0 to S8 and GEN-9 done on local branches; the recommended answers implemented as REV-PREP-15 (D-11 option (b)), REV-PREP-17 (D-13), REV-GEOM-2 (B-5), REV-ANALYSIS-15 (B-6) and REV-VERIFY-7 (E-8 items 3 and 4). Layer 3 on planck for `876ff66`: NumPy 1217 / 0 / 15, native 1230 / 0 / 2, `/verify-lkpr full` all PASS on both reference systems, REV-TEST-6 loop 200 of 200. AUDIT D-10 confirmed by an LJ reproduction on planck (question 2).

- **Review table: 108 done, 0 open.**
- **Byte identity:** `tests/test_prep_baseline.py` (36 hashes of the Fe-O output) passes unedited from GEN-7 S1 to GEN-9.
- **Next, not blocked:** none on the Phase 2 path; GEN-7 done needs the maintainer's argon run, S9 follows it, GEN-6 stays deferred.

**Checkpoint (2026-12-19, autonomous session):** `main` unchanged (`1a55908`); nothing pushed. Layer 3 on planck passed for the 2026-12-18 stack tip `d4f122e` (UI-8, IO-14, GEN-4, GEN-5, GEN-8, ADR-0006 proposal). The four AUDIT-20261104 P3 branches (areas A, B, C, E) were restacked on it and pass layer 3 after one fix (`b0e46e6`, evidence directory `nogit` outside git); area D got its own branch (REV-PREP-11 to 14, 16). Table and numbers: `docs/waiting-for-user.md`.

- **Review table: 103 done, 1 open.** Open: REV-PREP-15 (AUDIT D-11, job child import path; maintainer question). AUDIT D-9, D-10, D-12 (structure), D-13, D-R5, B-5, B-6 and A-3 (per-block dt) are questions in `docs/waiting-for-user.md`, not rows.
- **Lesson recorded:** the kramers `.venv` has an editable install of `lammpkeeper`, so a test of import paths can pass there and fail on planck, where the tree comes from a tarball without an install. Layer 3 on planck caught it (REV-PREP-15).
- **Next, not blocked:** none on the Phase 2 path. GEN-7 waits for the ADR-0006 decision, GEN-9 follows GEN-7, GEN-6 is deferred.

**Checkpoint (2026-12-18, maintainer answer "권장안으로 전부 진행"):** PRs #101, #102, #67 and #103 merged (main `1a55908`). The local stack was rebased onto it and onto PR #104 (pre-push tests without the hook's GIT_ environment), and pushed one PR per branch (`docs/waiting-for-user.md`). One-time `ruff format` on `chore/ruff-format`. Decided: REV-ANALYSIS-12 behaviour kept, no new `analyze msd` prompt options, §8 gate D-1 and D-2 first then REV-PREP-2/3/5/6/8, REV-UI-5, REV-REF-5, REV-IO-12 (warn only) and GEN-8 (SPC/E water) as recommended. Done on local branches: REV-PREP-9 (D-1), REV-PREP-10 (D-2), REV-TEST-1, REV-UI-7 (C-2).

- **Stack PRs (2026-12-18):** #104 (pre-push test environment), #105 REV-PKG-1, #106 REV-ANALYSIS-10, #107 REV-ANALYSIS-11, #108 REV-IO-13, #109 REV-TEST-6, #110 REV-ANALYSIS-12, #111 REV-LINT-1, #112 2026-12-17 checkpoint, #113 `chore/ruff-format` (see `docs/waiting-for-user.md`).
- **Review table: 71 done, 0 open.** The eight rows open on 2026-12-17 (REV-PREP-2, -3, -5, -6, -8, REV-UI-5, REV-REF-5, REV-TEST-1) and the new rows REV-PREP-9 (AUDIT D-1), REV-PREP-10 (D-2) and REV-UI-7 (C-2) are done on local branches waiting for push approval. AUDIT D-6 (seed and placement parameters in no generated file) is covered by REV-PREP-3; D-4 (boundary arity) by REV-PREP-2.
- **Next, not blocked:** C-2 remainder (exports and plots overwrite files without notice), then the Phase 2 GEN order; GEN-8 (SPC/E water) needs one LAMMPS run for its fixture.

**Checkpoint (2026-12-17, maintainer review and autonomous session):** `main` is still `60b4e08`. PRs #101 and #67 gained one local commit each (pushed); PR #103 (`chore/agent-rules`: CLAUDE.md, git hooks, `tools/check.py`) is open. Done on local branches, stacked and not yet pushed: REV-PKG-1, REV-ANALYSIS-10 (AUDIT B-2), REV-ANALYSIS-11 (B-1), REV-IO-13 (issue draft 4), REV-TEST-6, REV-ANALYSIS-12 (log timestep, follow-up of B-2), REV-LINT-1 and the `_export_summary` dead branch. Layer 3 runs on planck (AGENTS.md §4) instead of NSCC.

- **Review table: 60 done, 8 open.** Open: REV-PREP-2, -3, -5, -6, -8 (AGENTS.md §8 gate), REV-UI-5, REV-REF-5 (maintainer decisions), REV-TEST-1.
- **Still untriaged:** AUDIT-20261104 C-2 (exports carry no reproduction metadata), D-1 and D-2 (§8 gate). B-1 and B-2 now have rows.
- **Branch list and open questions:** `docs/waiting-for-user.md`.

**Checkpoint (2026-12-17, policy tightened by the maintainer):** the 2026-12-02 exception list below is withdrawn. No comments or docstrings at all in added or changed lines, doc comments and lint suppressions included; only a shebang line is allowed (AGENTS.md §5). Existing comments and docstrings stay until the code around them changes. The DOC-ALL and REVIEW-20261028 "every definition has a docstring" completion checks and the per-checkpoint "0 missing" scans are historical and no longer apply.

**Checkpoint (2026-12-02, policy change by the maintainer):** main is `60b4e08` (PR #100). Documentation only; no code changes.

- **No comments in code.** Reasons and history are recorded only in commit messages and PR descriptions. Allowed: license headers, contract docstrings of public API used outside its module, formula sources and unit conventions, and external constraints that we cannot change. Implementation commentary, change history, test step explanations and the test-docstring requirement are removed (AGENTS.md §5, replacing the 2026-10-30 rule). Golden re-baselines record their reason in the commit and PR, not next to the golden (§7).
- **Existing comments are not deleted in bulk.** The rule applies to code as it is changed. The per-checkpoint comment scans (for example "0 missing") and the full-source scan in `COMMENT_COVERAGE.md` are no longer required.
- **Where to compute.** No heavy computation on the local machine. Full verification runs on NSCC (`ssh nscc`, PBS `-P 11004127`); locally, run only light checks (AGENTS.md §4). This replaces the "prioritize local analysis" part of the 2026-10-26 scheduling update for verification work.

**Next (per the decision above, superseded by the update):** UI-1 (Rust CLI, `thermo.summary` client first;
needs its design note on executable/crate/packaging/cancel ownership), then the
GEN-2 ADR-0005 approval review. Remaining P2 review items (REV-IO-2/3/5,
REV-REF-2/3/4, REV-PREP-2/3, REV-PLOT-1/2, REV-UI-1/3, REV-VERIFY-1/3, REV-PREP-5)
stay open; REV-PREP-2/3/5 need generated-input/structure/script approval.

**Independent prior-work review (2026-10-29, maintainer requested):** pause GEN-2
implementation and independently inspect prior Sol-authored work. Model authorship
is not established by Git, so current main source is reviewed as a conservative
superset, without assigning authorship. Track inventory, repros and known/new
findings in `docs/agent/PRIOR-WORK-REVIEW-20261029.md`. GEN-2 proposed ADR remains
on `gen/gen-2-explicit-metadata` (`e019dd7`), awaiting approval; this review does not
accept it or authorize unrelated fixes.
Review completed with **11 new reproduced items**, an additional hosted-inline
case under REV-OPS-1 and several reconfirmed known issues: **33 open review items**
in total; published as PR #25. Parent reran all priority probe groups; full baseline remains **444/0/0**.
Silent scientific/input defects and stale-result publication should be addressed
before generalization resumes. Detailed measured values and limitations are in
the review report; no runtime fix or golden change is part of this review.

**Scheduling update (maintainer, 2026-10-26):** defer actual HPC submissions,
site-dependent validation and HPC site-profile work (GEN-6) until early-to-mid
November 2026 or later, when the maintainer is available; this is not an
automatic restart date. HPC-1's local safety fix is done, but real-cluster
execution remains unverified. In the meantime prioritize local analysis,
synthetic regressions and replay of committed trajectories. No new HPC jobs or
site changes are part of this work.

**Shipping preference (maintainer, 2026-10-27):** routine verified feature work
should be completed through push, PR creation and merge, not left at a local
branch. Keep separate logical changes in separate PRs. Physics golden changes,
ADR decisions and other human gates still require their specific approvals;
failed verification or non-mechanical conflicts must be resolved before shipping.

**Review checkpoint (2026-10-28):** original P1 findings REV-IO-1 and REV-REF-1
are merged; REV-PREP-1 is fully verified and published as PR #24. After this item,
21 original follow-ups plus the separately recorded early-logging risk remain
open. Resume GEN-2 through the existing architecture gate in a separate session;
P2 scientific-ingestion/reference/display risks are not certified by resolving
P1. Continue recording per-item decisions, exact verification/skips and PR links.
Actual HPC/site work remains deferred as above.

**Phase 0, reproducibility:** REL-0
**Phase 1, trustworthy tests and correct physics:** TEST-1 → OPS-1 → HPC-1 → PARSE-1 → **MSD (PHYS-2 + PHYS-1, one PR)** → PHYS-4 → PHYS-3 → PHYS-5 → TEST-3 → DOC-1 → DOC-2

**Phase 2, generalization** (ADR-0001 accepted 2026-10-24): GEN-1 → GEN-3 → GEN-2 → GEN-4 → GEN-5 → GEN-6 → GEN-7 → GEN-8 → GEN-9

Order from 2026-12-18 (maintainer delegated, `docs/decisions.tsv` "GEN order"): GEN-4 → GEN-5 → GEN-8 → GEN-7 → GEN-9; GEN-6 stays deferred. GEN-8 part a (fixture) runs in parallel with GEN-4. Structural items also keep a later move into a planned parent repository easy (`docs/agent/PARENT-REPOSITORY.md`).

**Interface track (ARCH-1; ADR-0004 accepted 2026-10-30):** EXEC-1 →
EXEC-2 → AGENT-1 / UI-1 → UI-2 / AGENT-2, with the exact dependencies in the
table above. Planning does not lift the scientific-integrity priority or GEN-2
pause; expose only operations whose relevant correctness findings are resolved.

REL-0 is a hard prerequisite for every item that changes physics outputs (MSD,
PHYS-4, PHYS-3/5). TEST-1, OPS-1, HPC-1, PARSE-1 and DOC-2 do not change physics
outputs and may start before REL-0 is done.

Phase 1 comes first because generic code built on wrong PBC or selection logic
would spread the bugs to every system. Where a Phase 1 fix touches a GEN concept,
use the general form now: species *sets* and a `pbc` tuple. Avoid Fe-specific patches.

---

### REL-0 · P1 · Tag the thesis-reproducible state — `done (v1.2.0-thesis)`
- **Why:** generalization will change internals. Thesis and paper numbers must stay
  reproducible from a fixed commit.
- **Completed (2026-10-26, maintainer approved):** annotated tag `v1.2.0-thesis`
  created and pushed at `cdf5c38e975871debf64eb6d810e78a08165c381`.
  `docs/reproducibility.md` records the tag and verification limitations.
- **Verification (measured):** isolated checkout at the tagged commit, with
  `LKPR_SLOW=1` and isolated HOME, reports `42 passed, 0 failed`; RDF/MSD
  goldens pass. The historical runner counts three early-return skips as PASS
  (two ASE tests and one native-parser test). This freezes historical results,
  including known MSD defects; it is not a physics-correctness certification.
- **Done when:** the tag exists on the remote, `docs/reproducibility.md` says
  "Tag created: yes", and checking the tag out reproduces the goldens on the fixture.

---

### TEST-1 · P2 · Test runner counts skips as PASS — `done (PR #3)`
- **Where:** `tests/run.py`, every `return  # skip` in `tests/test_*.py`.
- **Evidence (measured):** without ASE, 2 tests return early and are reported PASS
  (`42 passed, 0 failed`).
- **Fix direction:** add a `Skip` exception in `tests/_util.py`. Tests raise it (and
  call `pytest.skip` when pytest is present). The runner prints `SKIP name: reason`
  and the summary line becomes `N passed, M failed, K skipped`.
- **Done when:** with ASE uninstalled, the summary shows the skips by name, and the
  pytest output matches.
- **Review notes (2026-10-21):** `_util.skip()` decides "under pytest" by
  `'pytest' in sys.modules`. `os.environ.get('PYTEST_CURRENT_TEST')` is the robust
  signal (set by pytest only while a test runs). Optional follow-up before merge.

### OPS-1 · P1 · readline history files grow without bound — `done (PR #4)`
- Integration: retain the local clear-before-load fix alongside the remote
  2,000-line limit and opt-out; a regression test covers repeated standalone loads.
- **Where:** `lammpkeeper/shell.py` (`_HISTFILE`), `lammpkeeper/common/hosted.py`
  `_setup_history`; files `~/.lkpr_history`, `~/.lammps-pre_history`,
  `~/.lammps-post_history`.
- **Evidence (measured):** Codex saw ~687 MB per file. The Cursor audit on kramers
  counted ~28 M lines each in `~/.lammps-pre_history` and `~/.lammps-post_history`.
  No `readline.set_history_length` call exists. Every shell start reads the whole file.
- **Note:** shrinking the existing files is a human action (they live in HOME, outside
  the repo). The fix only prevents regrowth.
- **Fix direction:** `set_history_length(2000)` before writing. Honour
  `LKPR_NO_HISTORY=1` (skip read and write). Tests set it.
- **Done when:** a test writes 5,000 entries and the file holds ≤ 2,000 lines.
  `LKPR_NO_HISTORY=1` leaves HOME untouched.

### HPC-1 · P1 · Job script deletes scratch even when the copy back failed — `done (PR #9)`
- **Where:** `lammps_pre/templates.py` PBS template (section "4. Copy Results").
- **Evidence (measured, Codex):** injected `cp` failure → results lost, "Success"
  printed, exit 0. *(inferred)* The staging `cp`, `mkdir` and `cd` are also unchecked,
  and the `"$tdir"/*` glob skips dotfiles.
- **Fix direction:** see `.cursor/rules/hpc-job-scripts.mdc`. This is a safety-only
  change; the LAMMPS physics is untouched.
- **Done when:** a test generates the script, then runs it with stub `mpirun` and
  `cp` on PATH. On copy failure, scratch is kept, its path is printed and the exit
  code is nonzero. On success, scratch is removed and the exit code is 0.
  `bash -n` passes.
- **Implementation:** checked fresh scratch creation, staging and directory
  changes; copy hidden files with `cp -a`; one `COPY_OK` gate before checked
  cleanup. Copy failures retain scratch and its recovery path. An optional
  absolute `LKPR_SCRATCH` override keeps the default site path unchanged.
- **Verification (2026-10-25, measured):** 16 stubbed failure/success tests fail
  against `origin/main`'s old renderer and pass with the fix, including partial
  copies, archive/staging failures, stale/symlink scratch and cleanup failures.
  Full verification: 69 passed, 0 failed, 1 skipped (native extension absent);
  post analysis/plots and prep + `bash -n` passed. HPC tests also pass with
  Python `-S` (no optional packages). Real HPC/LAMMPS execution, ShellCheck
  (not installed), MDAnalysis and native parser paths were not verified.
- **Integration verification (2026-10-26, measured):** combined with PARSE-1
  from PR #10; full native verification and pytest both passed all 72 tests.
  Forced NumPy mode passed 70 tests with 2 explicit native-test skips in both
  runners. Full analysis/plots and prep + `bash -n` passed in both modes; all
  three force-field job templates also passed `bash -n`. Evidence:
  `/tmp/opencode/parse1-native-9tj0Xnpf/evidence-combined` and
  `/tmp/opencode/lkpr-combined-fallback/20261026T134705-310566d-full`.
  Real HPC/LAMMPS execution remains unverified.

### PARSE-1 · P3 · Dump parser discards `BOX BOUNDS` periodicity flags — `done (branch fix/parse-1-boundary-parity)`
- **Implementation:** commit `0c0a21d` exposes dump boundary flags and adds
  shell RDF/MSD routing. Header metadata is shared by both atom-block backends
  and is available as `DumpReader.boundary` / `LazyFrames.reader.boundary`,
  converted to per-axis booleans by `pbc_from_boundary`.
- **Where:** `lammps_post/parsers.py` (both reader paths, around the `ITEM: BOX BOUNDS` reads).
- **Why:** this is the boundary source PHYS-1 and PHYS-3 need when no input script
  is loaded.
- **Done when:** frames (or reader metadata) expose `pbc=(True, True, False)` for
  `pp pp ff`. The fixture yields `(True, True, True)`. Both native and NumPy paths agree.
- **Verification (2026-10-25, measured):** slab, bulk, mixed nonperiodic and
  absent flags agree across streaming, indexed and cached/uncached access.
  Native parity uses float64/float32, generic A/B labels and numeric selections;
  it asserts successful compiled-extension calls and forbids NumPy fallback.
  The committed bulk fixture reports `(True, True, True)`.
- **Evidence:** an isolated source copy with Rust/Cargo 1.99.1 and mlff Python
  3.11.15 / NumPy 2.4.3 passed full verification (`56 passed, 0 failed, 0 skipped`)
  and pytest (`56 passed`). Forced NumPy mode passed both runners (`54 passed,
  2 skipped`, the two native tests). Full post analysis/plots and prep + `bash -n`
  passed in both modes. Evidence directories:
  `/tmp/opencode/parse1-final-native/20261025T204229-nogit-full` and
  `/tmp/opencode/parse1-final-fallback/20261025T204147-922e517-full`.
- **Limits / next gate:** no fixtures, goldens, frame keys or physics behavior
  changed. Boundary metadata describes the first frame, not changing boundaries
  in concatenated runs. Triclinic geometry remains GEN-3; real LAMMPS/HPC execution and
  MDAnalysis were not verified. PHYS-2 + PHYS-1 remain a separate MSD PR; REL-0
  maintainer confirmation/tagging and human approval of any golden rebaseline
  are still required before that physics-changing work.

### MSD = PHYS-2 + PHYS-1 · one PR, two commits (PHYS-2 first), golden rebaseline inside
- **Status:** done (PR #12, merged 2026-10-27 as `7839385`): PHYS-2 in
  `64a6084`; approved PHYS-1 golden rebaseline in dedicated commit `c9eeb37`.
  REL-0 is complete; no fixtures were modified. The maintainer approved both
  the numerical correction (after physical-context review) and subsequent
  push/merge. Final pre-ship verification again passed 99 tests with 2 ASE skips.
- **Reproduction (measured):** the collected synthetic suite had 15 failures and
  10 passes before the fix, then 25 passes. Four follow-up cases bring the
  collected MSD module to 29 passes (37 with periodicity tests). The static type-swap case changes
  from a fictitious 16 Å² to zero; population changes no longer drop frames.
- **Implementation:** select an initial cohort by integer type or type set and
  track IDs thereafter. Missing tracked IDs, duplicate/invalid IDs, absent ID
  columns and invalid supplied bounds raise clear errors. Newly added IDs warn
  and are excluded. A missing sample is not skipped because an unknown periodic
  crossing cannot safely be reconstructed across the gap.
- **Verification (measured):** `/verify-lkpr full` script: 99 passed, 0 failed,
  2 skipped (ASE tests); post `analyze all` passes, prep is skipped (ASE absent).
  Forced NumPy mode: 97 passed, 0 failed, 4 skipped (same ASE tests plus 2 native
  tests). Native/NumPy fixture MSD measurements match exactly. Matplotlib,
  pandas, MDAnalysis and pytest are absent; plots and their paths are unverified.
  No real LAMMPS execution or HPC submission was performed.
- **Independent check (measured):** ID dictionaries plus brute-force periodic
  image enumeration reproduce the regular bulk cohort to max error
  4.17e-16 Å² and the spin-equilibration cohort to 6.81e-16 Å². The latter now
  uses 337/337 frames, compared with 32/337 before the fix (305 skipped).
  Analytic type-swap, vibration, bulk and slab behavior tests also pass.
- **Golden rebaseline (approved and applied 2026-10-27):** regular-fixture
  regressions now explicitly use dump `pp pp pp` metadata instead of the slab
  default. Only the `msd_FeUp` fingerprint changes:
  `msd_FeUp` final 17.4725703688831 → 0.074623992827988 Å², fingerprint
  `eb7f778ead75a17d` → `8a151e1c5051cb59`. `msd_O` remains
  0.049907252878781 Å² / `ce2e617b3ad32239`. The regular fixture does not change
  type membership; this golden correction is due to z periodicity (already
  supported since PR #8), not the new ID-tracking fix. The public slab default
  is preserved; the bulk regression's explicit PBC and golden were changed
  together in the dedicated human-approved commit.
- **Evidence (local):** `/tmp/opencode/msd-before.json`, `msd-after.json`,
  `msd-after-fallback.json`, `msd-after-target.log`, `msd-fallback-tests.log`
  and `/tmp/opencode/msd-verification/20261026T194236-ab492c2-full`.
  **Final approved-golden verification (2026-10-27, measured):** full script
  again reports 99 passed, 0 failed, 2 ASE skips; post `analyze all` passes and
  prep is skipped (ASE absent). Forced NumPy reports 97 passed, 0 failed,
  4 skips. Evidence: `/tmp/opencode/msd-golden-verification/20261027T010307-64a6084-full`
  and `/tmp/opencode/msd-golden-fallback-tests.log`.
- **Physical interpretation check (2026-10-27, measured/inferred):** regular
  trajectory frames span step 100 through 3587. The NPT MD ends at step 2100;
  later frames are zero-temperature box/position minimization, not elapsed MD
  time. Fe_up/O MSD at the MD endpoint is 0.1631937540 / 0.1544326557 Å²;
  the final relaxed endpoint is 0.0746239928 / 0.0499072529 Å² (RMS displacement
  0.273 / 0.223 Å). These are plausible localized displacements, not certified
  equilibrium 1200-K vibration amplitudes or evidence of diffusion. Four of the
  64 Fe_up IDs wrap across z; the uncorrected z contribution alone is
  17.41704714 Å² versus 0.01910076 Å² after MIC. MD displacement components
  between saved frames stay below 0.021 of the box length (whole saved series),
  consistent with the adjacent-frame MIC sampling assumption. NPT box changes
  and subsequent relaxation also contribute to the reference-relative MSD.
  Evidence: `/tmp/opencode/msd-physics-assessment.json`.
- **Time-axis warning (measured):** `run_md.lammps` specifies metal units and
  timestep 0.001 ps = 1 fs, whereas dump-only shell heuristics currently choose
  0.25 fs. This scales plotted time by a factor of four, not the MSD magnitude.
  Run-derived timestep handling remains separate work; a correct timestep must
  not be used to turn minimizer iteration numbers into physical time either.
- **Limits:** PHYS-4 name/group resolution, run-derived units and GEN-3 triclinic
  reader geometry remain separate work. This fix rejects malformed supplied
  bounds but cannot restore tilt already discarded by the existing parser.

The original plan combined both fixes before rebaselining. Per-axis unwrap and
shell routing subsequently landed in PR #8. This branch completes ID tracking
first (`64a6084`), then explicitly tests bulk PBC and rebaselines the golden
(`c9eeb37`), without duplicating the already merged unwrap implementation.

### PHYS-1 · P1 · Bulk MSD must unwrap all periodic axes — `done (PR #12; c9eeb37)`
- **Where:** `lammps_post/analysis.py::analyze_msd` and the caller in
  `shell.py::_analyze_msd`.
- **Current state:** PR #8 introduced per-axis `pbc` and shell routing; collected
  behavior tests and the maintainer-approved bulk golden complete the item.
  The public slab default is preserved for callers that pass no metadata.
- **Evidence (measured):** the old bulk-fixture golden used the slab default and
  ended at **17.47 Å²**. Explicit xyz unwrap gives **0.074624 Å²** and is now
  recorded by `msd_FeUp`. O MSD is unaffected (0.049907 Å² in both cases).
- **Fix direction:** retain the explicit per-axis `pbc` argument. The shell
  prints its choice and currently prioritizes dump flags → input `boundary` →
  `surface_z` fallback, matching RDF. No deprecated `z_pbc` MSD alias is needed.
- **Repro:** collected in `tests/test_msd.py::test_msd_bulk_z_crossing_and_explicit_slab`;
  also covered by `tests/test_periodicity.py::test_msd_unwraps_z_only_when_periodic`.
- **Done when:** the repro passes. A synthetic `p p f` case in the same test module
  shows that z is *not* unwrapped when z is non-periodic (no dependency on TEST-3).
  The MSD goldens are re-baselined in the PR's dedicated commit (TEST-2 rules).

### PHYS-2 · P1 · MSD reselects atoms by type each frame (ACE spin swaps) — `done (PR #12; 64a6084)`
- **Where:** `analysis.py::analyze_msd`.
- **Evidence (measured):** two static atoms with swapped types gave MSD 16.0 Å²
  before the fix and give zero afterwards. The spin fixture now uses all 337
  frames instead of silently skipping 305 population-changing frames.
- **Implementation:** select IDs at frame 0, then index by ID. Missing tracked
  IDs raise with timestep/ID details rather than hiding an unwrapping gap.
- **Repro:** collected in `tests/test_msd.py::test_msd_tracks_ids_through_type_swap`.

### PHYS-4 · P1 · ACE "Fe" resolves to Fe_down only; unknown species are silent — `done (0777de3)`
- **Status:** implemented in `0777de3` on `fix/phys-4-species-groups`.
  The maintainer requested PR/merge completion on 2026-10-27. O2 PR #13 is
  integrated before shipping, retaining both changelog sections and both
  registered test-module lists; source files merged automatically without
  numerical edits.
- **Combined verification (measured, 2026-10-27):** PHYS-4 plus merged O2 fixes:
  167 passed, 0 failed, 2 ASE skips; post `analyze all` passes, prep skipped.
  Forced NumPy mode: 165 passed, 0 failed, 4 skips (ASE plus native tests).
  All four new test modules are collected and all existing golden values and
  fixtures remain unchanged. Evidence:
  `/tmp/opencode/phys4-o2-integration/20261027T154831-1889ba9-full` and
  `/tmp/opencode/phys4-o2-fallback-tests.log`.
- **Scope (2026-10-27):** bug fix begun locally after MSD PR #12 merged. Add
  set-valued name resolution in `common/mapping.py`, retain canonical type/FF
  tables and all legacy mapping functions, route MSD/RDF shell selection through
  it, and add type-set RDF support without changing singleton numeric goldens.
  No module moves, new SpeciesMap architecture, fixture changes or HPC work.
  New group/display metadata must not rename public output files.
- **Reproduction (measured):** 32 new selection tests initially had 4 passes
  and 28 failures; 3 plot-plumbing tests had 1 pass and 2 failures. A synthetic
  `Fe` MSD returned 9 Å² (only the second channel) instead of the union's
  5 Å². An unknown species silently returned the all-atom 10/3 Å².
- **Implementation:** additive set-valued helpers in `common/mapping.py` merge
  explicitly repeated labels and declared groups, without guessing underscore
  prefixes. The canonical ACE preset adds the Fe union only while its member
  labels match the supplied system map. Custom labels take precedence; the
  original element slots, tables and conversion APIs are unchanged.
  MSD and RDF use these sets, reject unknown names/malformed arguments, and
  invalidate only the attempted target cache. RDF singleton selections preserve
  existing arithmetic and result keys. Display names and raw cache/file names
  remain separate; plot title/path tests use a fake backend, not real rendering.
- **Verification (measured, 2026-10-27):** targeted selection, plot-plumbing and
  legacy mapping suites: 46 passed. Full verify-lkpr: 139 passed, 0 failed,
  2 ASE skips; post `analyze all` passed, prep skipped (ASE absent). Forced
  NumPy mode: 137 passed, 0 failed, 4 skips (ASE plus native-only tests).
  Existing numeric goldens and all fixtures are unchanged. SciPy tree/fallback
  RDF equality covers disjoint, equal and partially overlapping type sets;
  a tiny disjoint-group system also checks analytic counts/normalization.
- **Fixture cross-check (measured):** `Fe` MSD changes from the erroneous
  Fe_down-only 0.04994240109073442 to the combined-cohort
  0.058169598336485516 Å², exactly matching direct selection `{1, 2}`.
  Individual Fe_up, Fe_down and O results are unchanged. Group Fe–O RDF matches
  independently flattened type labels with max error zero. Unknown `Fx` and
  malformed `Fe-O-bad` now raise instead of silently returning data.
- **Evidence (local):** `/tmp/opencode/phys4-before.json`, `phys4-after.json`,
  `phys4-target-after.log`, `phys4-label-before.log`, `phys4-fallback-tests.log`
  and `/tmp/opencode/phys4-verification/20261027T142711-7839385-full`.
- **Review follow-up (measured/static, separately labeled):** independent static
  review found malformed-option ordering could invalidate a default cache
  rather than the explicitly requested target, and custom groups could borrow
  an unrelated preset display name. Four added regressions failed before the
  fixes and pass after them; one additional precedence regression also passes.
  Option scanning now identifies an unambiguous requested target before error
  handling; distinct conflicting targets raise without erasing either cache.
  Preset display names require exact canonical type-set equality. Follow-up
  static review found no remaining blocker; executable full-suite results are
  the measured verification above. Native/NumPy fixture measurements also
  match exactly (`/tmp/opencode/phys4-after-fallback.json`).
- **Limits:** ASE, matplotlib, pandas, MDAnalysis and pytest are unavailable;
  no real plotting, real LAMMPS execution or HPC submission was verified. This
  selection fix does not change legacy RDF same-species normalization,
  last-frame population/volume normalization, x/y PBC assumptions, timestep
  inference or triclinic handling. Those must not be inferred validated from
  the selection regression results.
- **Where:** `shell.py::_analyze_msd` (`inv[v.split('_')[0]] = k`) and the RDF pair
  map (`for short in [n.split('_')[0], n]`).
- **Original evidence (inferred in review, reproduced above):** ACE `Fe` selected
  only type 2. `msd_Fe.png` and default `Fe-O` RDF were Fe_down-only; unknown MSD
  names became all atoms, and unknown RDF names silently became default types.
- **Resolution:** names now resolve through `common/mapping.py` to *sets* of
  types (`Fe` → {1, 2} for canonical ACE). Analysis functions accept type sets;
  unknown names raise errors listing valid names.
- **Done when:** tests cover `Fe`, `Fe_up`, `Fe_down`, `O`, and an unknown name, for
  both MSD and RDF. Labels say "Fe (all spins)" vs "Fe↑".

### PHYS-3 · P1 · O₂ detection misses pairs across periodic boundaries — `done (46ccd56)`
- **Completion:** periodic candidate/PBC fix in `46ccd56`, coupled global
  pairing fix in `d402599`. Shipped through PR #13 and merged on 2026-10-27
  as `4c2bd24`, following the maintainer's subsequent merge approval.
- **Scope (2026-10-27):** coupled PHYS-3/PHYS-5 fix on a separate branch from
  `main` after MSD PR #12. The original O2 branch excluded the separate PHYS-4
  changes; the following test counts describe that isolated verification.
  Initial approval covered verification/push; later approval completed PR #13.
  Use explicit per-axis PBC for periodic candidate search and MIC, preserve
  legacy slab defaults and output keys, support explicit type sets, and use
  deterministic global shortest-first pairing. No fixtures/goldens, module
  layout, LAMMPS inputs, job scripts or HPC sites are changed.
- **Reproduction (measured):** the 27 collected O2 regression tests initially
  reported 4 passed, 23 failed. The original boundary-straddling pair counted
  1 molecule at n=2 but 0 at n=21. The original four-atom chain counted 2 alone
  but 1 after adding 17 isolated atoms.
- **Implementation:** PHYS-3 commit `46ccd56` extends `_rdf_candidate_pairs`
  with optional explicit PBC; old RDF callers retain x/y plus optional-z
  semantics. The shell passes `_periodicity()` metadata and clears only the
  target dissociation cache before computation. Selected types may be an integer
  or type set; invalid settings/bounds/selected coordinates or IDs fail visibly.
  Empty selected frames are retained with zero counts/fractions, not dropped.
  PHYS-5 supplies one global shortest-first assignment after shared MIC and
  strict cutoff filtering for both backends. IDs or canonical coordinates
  provide deterministic tie order; instantaneous counts allow population/type
  changes and do not claim to track the same molecules through time.
- **Physical justification:** the chain's central 0.5 Å separation is shorter
  than its outer 1.0 Å separations. The documented shortest-first greedy rule
  therefore assigns the center pair and leaves two unpaired ends: 1 pair in
  both populations. This is a geometric consistency test, not a claim that the
  synthetic chain is chemically realistic or that greedy assignment maximizes
  molecule count. No golden values were replaced to make the tests pass.
- **Verification (measured, 2026-10-27):** 28 focused tests pass with no skips,
  including all 8 PBC combinations, actual periodic SciPy calls, forced brute
  force, strict cutoff/ties, row permutations, zero/singleton populations,
  read-only input arrays, mixed type groups and independent image enumeration
  plus greedy assignment on random systems of 7/33 atoms. Full verify-lkpr:
  127 passed, 0 failed, 2 ASE skips; post `analyze all` passes, prep skipped.
  Forced NumPy parser mode: 125 passed, 0 failed, 4 skips (ASE plus 2 native
  tests). SciPy candidate and forced-candidate-fallback outputs match; native
  and NumPy fixture measurement JSONs also match exactly.
- **Preservation (measured):** all existing RDF/MSD/metadata/spin goldens pass
  unchanged. The regular fixture still gives zero geometric O2 pairs in all
  350 frames with fingerprint `48f3a1644e01dcc9`, for both the legacy slab
  default and explicit full PBC. Fixtures, thesis tag, inputs and job scripts
  remain untouched; the lower isolated test total than PHYS-4 is because that
  separate branch was deliberately excluded, not because tests were removed.
- **Evidence (local):** `/tmp/opencode/o2-before.json`, `o2-after.json`,
  `o2-after-fallback.json`, `o2-target-after.log`, `o2-fallback-tests.log` and
  `/tmp/opencode/o2-verification/20261027T152104-46ccd56-full`.
- **Review:** independent read-only physics/callsite review found no blocker;
  runtime verification above was run independently by the orchestrator. A
  nonblocking reference-oracle limitation for no-ID coordinate tie keys was
  corrected, and an extra test now covers shifted periodic images and row
  permutations without IDs, against canonical-coordinate image enumeration.
- **Limits:** ASE, matplotlib, pandas, MDAnalysis and pytest unavailable; no
  real plot rendering, real LAMMPS execution or HPC submission verified. Shape
  validation rejects retained triclinic bounds, but cannot recover tilt already
  discarded upstream (GEN-3). Time-unit inference and MD/minimization stage
  interpretation remain separate issues; unpaired atoms are not certified
  chemically dissociated species.
- **Where:** `analysis.py::detect_o2_dissociation` (cKDTree without `boxsize`).
- **Evidence (measured):** before the fix the same boundary-straddling O₂ gave
  1 molecule at n_O = 2 and 0 at n_O = 21; after the fix both give 1.
- **Fix direction:** reuse `_rdf_candidate_pairs` (periodic tree, z handled per PBC).
  Apply MIC in z too when z is periodic.
- **Repro:** collected in
  `tests/test_o2_periodicity.py::test_o2_detected_across_x_boundary_on_tree_path`.

### PHYS-5 · P2 · O₂ pairing algorithm differs between n ≤ 20 and n > 20 — `done (d402599)`
- **Where:** same function. The old slow path did per-atom nearest-first while
  the tree path did global shortest-first; both now use the global rule.
- **Evidence (measured):** a 4-O chain previously gave 2 molecules alone and 1
  with 17 distant atoms added. Both now give 1, including forced fallback.
- **Implementation:** one deterministic global shortest-first assignment, backed
  by equality, independent image-reference, cutoff, tie and conservation tests.
- **Repro:** collected in
  `tests/test_o2_pairing.py::test_o2_count_independent_of_total_o_count`.
- **Coupling with PHYS-3:** keep PHYS-3's periodic candidate stage, and PHYS-3's repro
  must still pass. Shipping PHYS-3 and PHYS-5 as one PR (two commits) is acceptable.

### TEST-2 · Golden re-baseline rules (not a separate session)
- Applied inside the PR that changes the value (MSD PR; PHYS-3/5 if `o2` goldens
  are ever added). PHYS-4 extends shared name resolution and numeric type-set
  selection; existing goldens call `compute_rdf`/`analyze_msd` with type ints,
  so they must not move. If they do, stop and investigate.
- Each changed key: a dedicated `test(golden)` commit with reason, old/new summary
  values, an independent check, and a behaviour test (static-crystal MSD ≈ vibration
  only). **Human gate.**

### TEST-3 · P2 · No slab (`p p f`) reference case — `done (PR #17; source 39f0e95)`
- **Why:** the committed ACE trajectory is bulk. Existing small unit systems
  cover many slab paths, but there is no reusable, serialized slab reference
  exercised end to end through parsing, shell metadata and multiple analyses.
- **Scope:** a deterministic stdlib generator under `tests/` creates a 16-atom,
  six-frame `pp pp ff` dump and explicit units/timestep metadata in temporary
  directories. No `tests/fixtures/**`, production input, golden or runtime
  analysis implementation is changed. This is not the undecided GEN-8 system.
- **Known answers:** pairs straddle both x/y boundaries; two z-edge atoms are
  not periodic neighbors; fixed substrate MSD is zero; translation/adsorption
  and a deliberately nonphysical wall-jump probe have analytic displacements,
  counts, RDF bins and first-below-surface observations.
- **Done when:** the generator is reproducible and collected tests match
  independently enumerated images/counts and analytic values through serialized
  readers, both shell load orders, shared/uncached processing and available
  native/NumPy/SciPy paths. Optional rendered plots are checked when available.
  Full verification and existing Fe-O goldens pass unchanged; all skips are
  explicit. Real LAMMPS/HPC and equilibrium/kinetics certification remain excluded.
- **Measured result:** rich/native **261 passed, 0 failed, 0 skipped**;
  forced NumPy **258/0/3** (native-only skips); default Python **246/0/15**
  (four ASE and eleven Matplotlib skips). Required rich-environment CLI plots,
  prep artifacts and job syntax pass. Independent review and fault injection
  check false-pass risks. Full evidence and limits: `docs/agent/TEST-3.md`.

### DOC-1 · P3 · Spin docstring contradicts itself — `done (AUDIT-20261027)`
- **Where:** `analysis.py::analyze_spin_evolution`. "~1/3 → … 8 tetrahedral Fe↓ : 16
  octahedral Fe↑" — 16/24 is 2/3.
- **Done when:** the docstring states which ACE type is majority in the fixture
  (Fe 64 / Mn 128) and the reference for that assignment.
- **Completed in the audit correction:** docstring states type-1 Fe_up = 64,
  type-2 Fe_down (Mn proxy) = 128, references the shared convention/potential,
  and distinguishes measured fixture populations from a site/phase assignment.
  Plot guides show encoding-dependent 1/3 and 2/3 populations without claiming
  that a population ratio alone establishes magnetic order. Spin numbers and
  mapping conventions are unchanged.

### DOC-2 · P3 · Stale design docs and docstrings — `done (PR #18; source 382ceee)`
- **Evidence (measured, Cursor P0 audit):**
  - `MIGRATION.md` §"Stage 1 — dispatcher-only (current)": the branch is well past Stage 1.
  - "Planned" still lists the `dump_modify element` reverse-map fix, which is marked FIXED in Step C.
  - "Known invariants" still describes the atom-count O heuristic as the current path.
  - Its 3-space indentation note contradicts the code (4 spaces everywhere).
  - `common/mapping.py` docstring (about lines 18–19) calls the heuristic "still-open".
  - `lammpkeeper/cli.py` module docstring is half-updated (describes Stage 1 only).
- **Done when:** each stale passage is corrected or marked historical, with no
  behaviour change. Tests unchanged.
- **Correction scope (2026-10-28):** current status is separated from Stage-1/2
  and old LAMMPS run records; completed reverse-map/fair-comparison/short-run
  fixes are no longer pending. Four-space style, remaining warned count/FF
  inference, supported geometry and RDF/MSD semantics are explicit. CLI docs
  confirm unified shell/nonterminal routing and all three help subparsers;
  DOC-ALL had already removed much of the original Stage-1-only wording.
- **Measured static checks:** all 60 Python modules / 735 definitions retain
  Python 3.9 grammar and English docstrings; executable ASTs match main
  `625e070`, and non-docstring executable tokens match in both edited modules.
  Tests, fixtures, goldens, generated-template sources, build settings and
  accepted ADRs are unchanged. Independent review checked claims against source;
  its count-fallback wording finding was corrected without changing the parser.
- **Full verification on committed source `382ceee` (measured):** rich/native
  **261 passed, 0 failed, 0 skipped**; forced NumPy **258/0/3** (the three
  native-only checks); default Python **246/0/15** (four ASE and eleven
  Matplotlib checks). Rich/native and forced NumPy also pass required CLI
  analyses/plots, prep artifacts and job-script syntax. Default prep smoke
  explicitly skips without ASE. MDAnalysis/pytest execution and real
  LAMMPS/HPC remain unverified. Evidence directories (including named skips):
  `/tmp/opencode/lk-doc2-rich/20261028T003306-382ceee-full`,
  `/tmp/opencode/lk-doc2-fallback/20261028T003306-382ceee-full`,
  `/tmp/opencode/lk-doc2-default/20261028T003306-382ceee-full`.

---

## Phase 2: generalization (ADR-0001; each item opens with `/architect`)

Every GEN item must be **value-preserving on Fe-O** (same goldens) unless it
says otherwise, and must add made-up-label tests (`"A"`, `"B"`).

### GEN-1 · SpeciesMap: the system owns the type map — `done (PR #19; source 5ebcfed; ADR-0002 accepted)`
- **Starting point:** `common/mapping.FORCE_FIELDS` tied FF name → fixed Fe/O
  types; generic selections now live in `SpeciesMap`, with presets kept separate.
- **Target:** `core.SpeciesMap` with label → set of types, built from explicit
  sources in the ADR-0001/0002 order: manifest groups/provenance; type labels from
  input `pair_coeff` → data-file `Masses` comments → dump `element` → user fallback.
  Contradictory explicit labels warn and reject metadata application. ACE spin
  channels remain groups (`Fe` = {Fe_up, Fe_down}); `mapping.py` provides presets
  and legacy compatibility, not generic selection storage.
- **Done when:** PHYS-4 tests pass through `SpeciesMap`, and an `A`/`B` system
  resolves without any FF name.
- **Architecture approval (2026-10-28):** manual `/architect` equivalent and two
  independent read-only reviews exposed the former backlog/ADR precedence
  conflict. The maintainer approved the recommended contract in
  `docs/adr/0002-species-map-contract.md`: additive immutable API, ADR-0001 source
  order, explicit-conflict rejection, optional manifest groups/provenance and
  managed session lifetime. The target above now follows that approval; no
  numerical change, fixture edit or golden rebaseline was approved. A subsequent
  explicit approval preserves `set types` as a warned temporary manual analysis
  override, expiring on typed-source load/unload, not automatic user fallback.
- **Implemented:** immutable generic `SpeciesMap`; compatibility/preset adapters;
  Masses comments, lazy raw dump IDs/labels and schema-1 manifest groups/hash
  checks; source-owned transactional loading/unloading and active selection
  routing. A/B/X resolve without any FF argument. Explicit conflicts reject;
  unknown group references block analysis; source changes invalidate results.
- **Measured verification on committed sources `5ebcfed`:** rich/native
  **311 passed, 0 failed, 0 skipped**; forced NumPy **306/0/5** (native-only);
  default Python **296/0/15** (four ASE and eleven Matplotlib checks). Required
  rich/NumPy CLI plots, prep artifacts and script syntax pass. All existing
  tests/fixtures/goldens and numerical kernels stay unchanged. Pure-wheel core,
  legacy help and manifest group MSD pass; 65 modules / 831 definitions pass
  Python 3.9/docstrings. Full evidence, review findings and limits:
  `docs/agent/GEN-1.md`. Real LAMMPS/HPC, MDAnalysis and pytest remain unverified.

### GEN-2 · Explicit FF/system metadata instead of `detect_forcefield` heuristics — `done (ADR-0005 #47; GEN-2a #48; GEN-2b #49)`
- **Now:** a charge column → ReaxFF; ≥ 3 types → ACE; 2 types → HDNNP.
- **Target:** read `pair_style` / `units` / `atom_style` / timestep from LAMMPS
  input metadata. Per accepted ADR-0001, the optional manifest does not duplicate
  these physics facts; its groups/domain/provenance remain separate. The heuristic
  stays only as a last resort and prints what it guessed.
  Unknown FFs get `generic` with no domain defaults.
- **Done when:** a LJ or EAM trajectory is reported as such (or as `generic`), never
  as ACE/ReaxFF/HDNNP.
- **Progress:** 2026-10-28 architecture review and proposed ADR (renumbered
  ADR-0005 on 2026-10-31). 2026-11-01: refreshed against main after #37–#46 and
  published for the maintainer's approval review. See `docs/agent/GEN-2.md` and
  `docs/adr/0005-explicit-run-metadata.md`.
- **GEN-2a — done (PR #48; native 612/0/0, NumPy 603/0/9):** ADR-0005 steps 1–2.
  `lammpkeeper/io/metadata.py` (`RunMetadata`/`MetadataField`, provenance
  explicit/guessed/unresolved), exact first-token `classify_pair_style`, additive
  `parse_input()['metadata']`; differing repeated `timestep` now rejected. Legacy
  keys unchanged; shell not yet routed. 23 new tests. See `docs/agent/GEN-2a.md`.
- **GEN-2b — done (PR #49; native 638/0/0, NumPy 629/0/9):** ADR-0005 steps 3–5.
  Session resolves trajectory metadata from the input (explicit) or dump
  heuristic (guessed); explicit `pair_style` always wins, EAM/LJ/hybrid/unknown
  are `generic` (no Fe/O labels, spin or FF dt). Guessed dt only when the input
  declares none of pair_style/units/timestep; unresolved dt makes time-dependent
  analyses fail with an actionable error. `set dt`/`set forcefield` (+`generic`)
  are manual override records with ADR lifetimes; `--input` preload; `info`
  shows provenance; contradictory repeated `pair_style`/`atom_style` rejected.
  Fe-O invariance: prep-style ACE/ReaxFF inputs and the fixture give
  byte-identical session metadata and analyze-all numbers vs main. 24 new tests.
  See `docs/agent/GEN-2b.md`.

### GEN-3 · Box model with triclinic + PBC — `done (PR #20; ADR-0003 accepted)` (builds on PARSE-1)
- **Target:** `io.Box(lo, hi, tilt, pbc)`. Fractional transforms plus exact periodic
  lattice MIC/unwrap; fractional component rounding is not an exact skew-cell MIC.
  Until analyses support tilt, they raise an error on triclinic input instead of
  ignoring it.
- **Done when:** RDF and MSD of a synthetic triclinic cell match brute force over
  images, and orthogonal Fe-O goldens are unchanged.
- **Architecture approval (2026-10-28):** two independent read-only reviews and a
  measured fractional-rounding counterexample informed
  `docs/adr/0003-box-geometry-contract.md`. The maintainer approved immutable Box
  metadata, exact periodic-lattice MIC, additive opt-in readers, restricted
  Cartesian triclinic RDF and fixed-cell MSD, with unsupported consumers rejected
  visibly. No fixture/golden, generated prep/job/structure or FF mapping change
  was approved; completion requires the checks above.
- **Measured completion (2026-10-28):** exact image/RDF/MSD independent synthetic
  oracles and all unchanged Fe-O goldens pass. Parent full verifier: expanded
  environment/native **393 passed, 0 failed, 0 skipped**; forced NumPy **387/0/6**
  (native-only skips); default Python **377/0/16** (ASE/Matplotlib skips). Post
  analyses/real plots and prep artifact/script smoke pass in the expanded
  environment. External installed wheel: **81/0/1**, native-only skip. The five
  new modules add 82 tests. All 44 pre-existing tests/fixtures/golden files apart
  from runner registration remain byte-for-byte unchanged; thesis tag preserved.
  `docs/agent/GEN-3.md` records APIs, exact commands, named skips, evidence and
  unsupported scope. Real LAMMPS/HPC and MDAnalysis remain unverified; GEN-2 next.

### GEN-4 · Split generic analyses from the `fe_oxidation` domain pack — `done on local branch gen/gen-4-fe-oxidation-pack`
- **Move:** OAR, OR, penetration (+trend/profile), charge evolution/states
  (`Q_OXIDIZED_E`), spin evolution, Fe-O references and plot labels →
  `domains/fe_oxidation/`. Old import paths stay as shims.
- **Done when:** `grep -n "Fe\|'O'" lammpkeeper/analysis lammpkeeper/core` is empty
  (docstring examples excepted), and all Fe-O goldens are unchanged.
- **Done (2026-12-18, local branch `gen/gen-4-fe-oxidation-pack`):** generic analyses moved to
  `lammpkeeper/analysis/`, OAR/OR/penetration/charge/spin/O2 detection, thresholds, references and plot
  labels to `lammpkeeper/domains/fe_oxidation/`; old paths re-export. The grep is empty; goldens unchanged.
  See `docs/agent/GEN-4.md` and `GEN-4-moved-docstrings.md`.

### GEN-5 · Generic molecule/bond tracking replaces O₂-specific detection — `done on local branch gen/gen-5-molecules`
- **Target:** `analysis.molecules`: pairs/molecules from per-pair cutoffs (periodic
  search, single pairing algorithm). O₂ dissociation becomes a preset
  (`species=('O','O'), cutoff=1.8`) in the domain pack. Builds on PHYS-3 and PHYS-5.
- **Done when:** the presets reproduce PHYS-3/5 results, and an `A–B` diatomic test passes.
- **Done (2026-12-18, local branch `gen/gen-5-molecules`):** `lammpkeeper/analysis/molecules.py`
  (`find_pairs`, `analyze_pairs`, `find_molecules`, `analyze_molecules`); `detect_o2_dissociation` is a preset over
  `analyze_pairs` and matches the frozen PHYS-3/5 implementation exactly on 1008 randomized periodic cases.
  No shell command added. See `docs/agent/GEN-5.md`.

### GEN-6 · HPC site profiles — `in progress: ADR-0007 accepted for S0 to S5 (maintainer, 2026-12-25); S0 to S2 (#167), S3 (#169), S4 (#170) and S5 (#171) pushed, not merged; S6 and ADR questions 3 to 12 open` (after HPC-1)
- **Target:** `sites/` profiles (`nus-pbs`, `slurm-generic`, `local`) own the
  scheduler header, modules, compiler env, scratch root and queue. Templates only
  contain the run logic.
- **Done when:** the `nus-pbs` output is byte-identical to today's script (after the
  HPC-1 fix), and the `slurm-generic` and `local` outputs pass `bash -n` and the
  stubbed failure-injection test.
- **Also (2026-12-24, AUDIT D-9):** the hard-coded gcc-9.2.0 paths and the quiet
  module and binary fallbacks of `run.sh` are fixed here, not before.

### GEN-7 · Generic prep: structure sources and molecule placement — `S0 to S8 done on local branches (layer 3 passed on planck, 876ff66, 2026-12-24); waiting for the maintainer's real-LAMMPS check of the argon input, then S9`
- **Target:** structure from an ASE builder / CIF / existing data file. Optional
  placement of N molecules of user-given species in a region. FF registry entries
  are data (units, atom_style, pair lines, element order, dt, masses), so a new FF
  needs no code. The Fe slab + O₂ setup becomes the `fe_oxidation` recipe.
- **Done when:** the Fe-O recipe output is byte-identical, and a non-Fe recipe (e.g.
  LJ argon box) produces a LAMMPS-valid input (checked with real LAMMPS by the maintainer).

### GEN-8 · Reference system #2 (non-Fe) — `done on local branch gen/gen-8-water-reference (layer 3 passed on planck, d4f122e, 2026-12-18)` (system chosen 2026-12-18: small SPC/E water box; see decisions.tsv; devlog `docs/agent/GEN-8.md`)
- **Target:** a small committed fixture from a different chemistry or FF, with the
  script that produced it, plus behavior tests (RDF peak positions, MSD regime,
  molecule counts) with known answers.
- **Done when:** `/verify-lkpr full` runs on both reference systems.

### GEN-9 · Package layout + deprecation shims — `done on local branch gen/gen-9-package-layout (layer 3 passed on planck, 876ff66, 2026-12-24)` (devlog `docs/agent/GEN-9.md`; version decided 2026-12-24: 1.3.0 carries the deprecation, `lammps_pre` and `lammps_post` are removed in 2.0.0, legacy `-m` entry points print a stderr notice; branch `gen/gen-9b-version-1-3-0`, no tag)
- **Target:** the ADR-0001 layout. `lammps_pre` / `lammps_post` become shims that
  emit `DeprecationWarning`. CHANGELOG entry, version bump.
- **Done when:** legacy entry points and imports still work (tests), and the new
  layout is documented in README.
