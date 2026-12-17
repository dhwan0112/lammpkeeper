# REV-PREP-2: incompatible boundary choices are rejected

## Scope

Review finding F-PREP-2: `set boundary p p p` rendered a periodic z together
with the reflecting z walls of both input templates (`fix wall/reflect zhi
EDGE`, `zlo v_z_wall_lower`), and placement always uses x/y minimum images with
no z wrapping. LAMMPS rejects a reflecting wall in a periodic dimension, so
the job would fail after queueing, and a non-periodic x or y would break the
placement assumptions silently. `set boundary` also accepted any number of
fields (AUDIT-20261104 D-4). Approved under the AGENTS.md §8 gate on
2026-12-18.

## Design

`lammps_pre.templates.check_boundary(text)` returns the normalized three
fields or raises `ValueError`:

- exactly three fields;
- each field is a LAMMPS style `p`, `f`, `s`, `m` or a lo/hi pair of the
  non-periodic ones (`fs`, `sm`, ...); `p` only alone;
- x and y periodic (placement assumes it);
- z not periodic (the reflecting walls need it).

`set boundary` (and the `--boundary` CLI flag, which goes through it) stores
the normalized value or fails the command and keeps the previous value.
`render_input_script` checks again, so a state edited in code cannot render
an incompatible input. The default `p p f` is unchanged.

## Decisions and rejected alternatives

- Reject rather than adjust: changing a user's boundary silently would be a
  silent wrong answer (AGENTS.md §2).
- `pp` is rejected although LAMMPS may read it as periodic: the only periodic
  value the templates need is `p`.
- Rejected: dropping the reflecting walls when z is periodic (changes the
  protocol); allowing non-periodic x/y (placement would need its own work).

## Verification

New `tests/test_boundary_protocol.py` (4 tests): ACE and both ReaxFF presets
still render `boundary p p f`; `p p f|s|m|fs|sm` are accepted and normalized;
nine incompatible strings (periodic z, non-periodic x or y, wrong arity,
unknown or mixed styles) are rejected by `check_boundary` and by
`render_input_script`; `set boundary` rejects and keeps the previous value,
and accepts a quoted value. Before the change the module did not import
(`check_boundary` missing); after, 4 of 4. `test_audit_prep` and
`test_cli_flags` pass.
