# REV-PREP-6: O2 endpoints below the lower O wall are rejected

## Scope

Prior review, parent-measured: `place_o2` samples molecule centres in
`[z_wall_lower + 1, z_wall_lower + vacuum - 2]` and puts the two O atoms at
`centre +- bond/2` along a random axis. With a non-default bond of 3 Å and a
3.1 Å vacuum, one O landed below `z_wall_lower`: below the reflecting O wall
(`fix wall_lower_o ... wall/reflect zlo v_z_wall_lower`) and outside the
gas thermostat region `r_upper_nvt` that starts there, so it belonged to no
static integration group. The default bond (1.21 Å, half 0.6 Å, under the
1 Å margin) is not affected. Approved under the AGENTS.md §8 gate on
2026-12-18.

## Design

After placement, any O at or below `z_wall_lower` raises `ValueError` naming
how many, the wall height, the lowest O and the bond length.
`build_all` already turns a placement `ValueError` into a visible error and
no structure. Placement itself is unchanged, so every accepted structure,
including the default, has the same coordinates as before.

## Decisions and rejected alternatives

- Reject rather than move the sampling window up by `bond/2`: moving it would
  change the coordinates of every non-default-bond build that is valid today.
- The upper side needs no check: the box top is the highest O plus 5 Å.

## Verification

New `tests/test_o2_endpoints.py`: 3 Å bond with a 3.1 Å layer raises with the
wall height and bond in the message; `build_all` prints the error and returns
no structure; a 1.9 Å bond is never rejected in 200 seeds; the default build
keeps every O at least 0.3 Å above the wall. 2 of 4 before, 4 of 4 after.
`test_audit_prep` and `test_fair_comparison` pass unchanged.
