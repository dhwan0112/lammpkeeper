# REV-PREP-17: ACE protocol seeds follow SEED (AUDIT-20261104 D-13)

Branch `fix/rev-prep-17-seeds-from-seed`. Maintainer decision 2026-12-24 (recommended
answer to question 7 of `docs/waiting-for-user.md`, AGENTS.md section 8 approval of the
generated-input change included). Labels: *measured*, *inferred*.

## Change

The ACE input (`lammps_pre/templates.py`, `_render_ace`) used four fixed seeds that no
setter reached: `set type 1 type/fraction 2 1.0 12345` (all Fe down), `set group
g_fe_mobile type/fraction 1 0.5 48271` (mobile Fe 50/50), `fix mc_spin ... atom/swap ...
482793` and the Stage 0 `velocity g_mobile create ${T} 98765`. Two runs with different
`SEED` therefore shared their spin initialisation, swap sequence and Stage 0 velocities.

They are now four equal-style variables derived from the `SEED` index variable:

```
variable        seed_<stream> equal (((${SEED}-1)%2147483646+1)*<a>)%2147483647
```

with `a` = 48271 (`seed_spin_init`), 69621 (`seed_spin_mobile`), 40692 (`seed_mc_swap`),
39373 (`seed_spin_velocity`). Stage 1 still uses `${SEED}` itself. Because the formula
reads the LAMMPS variable, `-var SEED N` on the command line moves all five seeds.

Why this formula:
- 2147483647 is prime. `(SEED-1)%2147483646+1` maps every seed prep accepts
  (1 to 2147483647, REV-PREP-11) into 1..2147483646, so the product is never a
  multiple of the prime: every derived seed lies in 1..2147483646, which LAMMPS
  accepts.
- For distinct multipliers the four values differ for every SEED, and none equals
  SEED (the multipliers are not 1). Consecutive seeds would have made the first
  Park-Miller draws of the streams almost equal (difference 16807/2^31).
- Products stay below 2^53 (largest 2147483646 x 69621 = 1.5e14), so LAMMPS' double
  arithmetic is exact.
- ReaxFF has no fixed seeds and is unchanged (*measured*: its rendered input does not
  change).

## Verification

- Real LAMMPS (29 Aug 2024 Update 4, planck, serial, an input with only the variables
  and a `print`), *measured*: SEED 1 -> 48271 69621 40692 39373; 12345 -> 595905495
  859471245 502342740 486059685; 2147483646 -> 2147435376 2147414026 2147442955
  2147444274; 2147483647 -> 48271 69621 40692 39373. These values are the expected
  values of `tests/test_ace_seeds.py`, which also evaluates the rendered formulas.
- `tests/test_ace_seeds.py`: 4 of 4 fail before the change, 4 of 4 pass after.
  Prep modules (`test_copyback_safety`, `test_job_script_safety`, `test_input_math`,
  `test_prep_audit_p3`, `test_session_metadata`, `test_audit_prep`,
  `test_boundary_protocol`, `test_job_signals`, `test_builder_parity`,
  `test_fair_comparison`, `test_o2_endpoints`, `test_cli_flags`): 123 passed.
- No ACE trajectory was run; the change alters the random streams of every ACE run, so
  results are reproducible per SEED but not equal to runs made before it. To reproduce
  the thesis inputs, use the tag `v1.2.0-thesis`.

## Removed docstring

Changing the seed lines made the `_render_ace` docstring wrong in one paragraph, so the
docstring was removed (AGENTS.md section 5). Its text, kept here:

> Render ACE spin equilibration, minimization, thermal EQ, and oxidation.
> 
> Metal units make native dt and requested durations both ps. Fe types 1/2
> encode up/down states, not two chemical species; the Mn slot carries Fe
> mass. Fixed Fe is set down, mobile Fe starts approximately half up, and
> semi-grand atom swaps operate only on mobile Fe. A compatible lateral MPI
> grid is resolved before rendering, with one processor layer along z.
> 
> Structure placement uses state.seed elsewhere. Here velocity_seed controls
> thermal EQ only: spin initialization, MC swaps, and the stage-0 velocity
> creation retain independent fixed seeds in the unchanged protocol body.
> 
> Region includes provide Angstrom heights. Initial static groups partition
> frozen Fe, lower NVT Fe, middle NVE Fe, and upper NVT gas; the lower oxygen
> wall isolates gas until oxidation, while the upper wall remains. Dense and
> ordinary oxidation dumps append to one file without negative run lengths.
> Dump element order follows the shared spin mapping, and IDs are sorted.
> ``build`` is API context; geometry is read through the generated data/include
> files rather than interpolated from its coordinate arrays here.
