# REV-PREP-18: the ACE stage 3b dump no longer repeats the junction frame (AUDIT-20261104 D-10)

Branch `fix/rev-prep-18-dump-junction`, based on `docs/waiting-20261224`. Maintainer
decision 2026-12-24 16:20 KST: option (a) of question 2 of `docs/waiting-for-user.md`
(the stage 3b dump starts later). Labels: *measured*, *inferred*.

## Problem

The ACE input (`lammpkeeper/domains/fe_oxidation/prep_templates.py`, stage 3) writes a
dense dump `traj_ox` for `run ${ox_dense}`, then `undump traj_ox` and a new dump
`traj_ox2` to the same file with `append yes` for `run ${ox_remain}`. A dump writes at
the setup of every run when the timestep is a multiple of its interval, so `traj_ox2`
wrote the junction step again when the dense dump had already written it. With the
default ACE settings the junction is step 680000 + m, where m is the iteration count of
the stage 1 `minimize` (at most 5000; a minimization advances the timestep by its
iteration count): one repeated frame when the junction is a multiple of the 3b interval
(2000), that is m = 0, 2000 or 4000. An earlier revision of this record said every
default ACE run had one repeated frame; that left the minimization out (correction of
2026-12-25 below). `run ${ox_dense}` with
`ox_dense` 0 still writes the setup frame of `traj_ox`, so the rule is the same then.

## Measurements (planck, LAMMPS 29 Aug 2024, LJ box, the template's dump sequence)

- `dump_modify ... delay N` takes an absolute timestep. `delay 1` and `delay 5` had no
  effect. `delay $(step+1)` and `delay $(step+5)` both removed the duplicate.
- Dense every 2 for 10 steps, then every 5 for 20 steps, from step 40: without a delay
  `40 42 44 46 48 50 50 55 ...`; with the chosen form `40 42 44 46 48 50 55 60 65 70`.
- Dense every 3: `42 45 48 50 55 60 65 70`, identical to the run without the delay.

## Change

Stage 3b line, ACE only:

```
dump_modify     traj_ox2 sort id element Fe Mn O format float %12.6f delay $(step+(step%500==0)) append yes
```

(`500` is `dump_dense_interval`, rendered from the state; the element list is the
preset's.) The expression is evaluated when the line runs, after the dense run, so
`step` is the junction. It adds 1 when the dense dump wrote that step and 0 otherwise.

Rejected forms and why (also in `docs/decisions.tsv`):

- `delay 1` or `delay 5`: no effect (absolute timestep).
- `delay $(step+1)`: drops the junction frame when the dense dump did not write it
  (junction not a multiple of the dense interval).
- `delay $(step+<3b interval>)`: drops a real frame when the junction is not a
  multiple of the 3b interval.
- Option (b), post drops the repeated frame: not chosen; post keeps its warning for
  files that already carry a repeat.

ReaxFF has one trajectory dump (`traj`) for the whole run and no second oxidation dump
(checked in the template and by a test); its input is unchanged.

## Tests

`tests/test_ace_dump_junction.py` (registered in `tests/run.py`), 6 tests:

- the rendered ACE input carries the delay with the dense interval, for the defaults
  and for the pairs (250, 700) and (3, 5); `traj_ox` and `traj` carry none;
- the rendered ReaxFF inputs have no `traj_ox` dump and no dump delay;
- a pure-Python model of the dump rules (write at the setup of a run when
  step % N == 0 and step >= delay, and at every multiple of N during the run) shows
  the repeat without a delay, reproduces the two measured sequences with the delay
  parsed from the rendered input, and gives no repeated and no lost frame for 2592
  combinations of dense interval, 3b interval, start step, dense length (including 0)
  and remaining length;
- the junction 680000 (the case m = 0, where the old input repeated it) is written once.

Before the fix 4 of 6 failed (the rendered line had no `delay`); after it 6 of 6 pass.
The model encodes the rules measured on planck; the simulation uses the delay read
from the rendered text, so the test fails if the template and the model disagree.

## Golden hashes

`tests/test_prep_baseline.py` freezes the ACE input hashes (GEN-7 S0). The fix changes
case A and case B of `ace_oxidation.in` by the line above and nothing else:

| case | old sha256 (size) | new sha256 (size) |
|---|---|---|
| A | 9055645bc3a261af412172b487e40f9190353421b697621dd6b1d3f7feb0f783 (7370) | 4444995841ece30fac5ca1a01e618ef606dd03955c194f7512f298964d28c4d9 (7398) |
| B | 85a69c6a40b3044a442bfbf2b274695aa9c88b6de96345ad829aae43e67ecaff (7371) | 63c0fc864a32d84270fb38cbf43630aa8f3f9503f15828e352556ffe01c834cc (7399) |

Only these two hashes were rebaselined, in the commit
`test(golden): rebaseline prep_baseline ACE input hashes - stage 3b dump delay
(REV-PREP-18)`. The fix commit alone fails `test_prep_baseline` (BI); layer 1
(`tools/check.py pre-commit`) does not run that module and passes.

## Open

- No ACE trajectory was run; the dump behaviour does not depend on the potential
  (maintainer-approved LJ measurement). Existing ACE trajectories keep their repeated
  frame.

## Correction (2026-12-25)

The sentence "one repeated frame in every default ACE run" in this record, in
`docs/agent/GEN-7.md` and in the `CHANGELOG.md` entry left out stage 1. The ACE input
runs `run ${spin_steps}`, then `minimize 1e-06 1e-08 5000 50000`, then `run ${eq_steps}`
and the dense `run ${ox_dense}`, and a minimization advances the timestep counter by
its outer iteration count (<https://docs.lammps.org/minimize.html>; the fixture log
`tests/fixtures/ace_examples/regular_MD/log.lammps` goes from step 2100 to 3587 over
1487 iterations). So the default junction is `680000 + m`, and the old input repeated
the junction frame only for `m` = 0, 2000 or 4000 (*inferred* from the dump rule).

Measured on planck (LAMMPS 29 Aug 2024, LJ box of 256 atoms, the template's sequence
with a minimization in the middle: `run 40`, `minimize 0 0 M 100000`, `run 20`, a dump
every 2 for `run 10`, `undump`, a dump every 5 with `append yes` for `run 20`):

| M (iterations) | Junction | Old line (no delay) | New line |
|---|---|---|---|
| 7 | 77 | 68 70 72 74 76 80 85 90 95 | identical |
| 10 | 80 | 70 72 74 76 78 80 **80** 85 90 95 100 | 70 72 74 76 78 80 85 90 95 100 |
| 13 | 83 | 74 76 78 80 82 85 90 95 100 | identical |

The fix is unchanged and correct for every case (no frame repeated or lost in the table
and in the 2592-case model of `tests/test_ace_dump_junction.py`). Only the claim was
wrong. The test `test_default_ace_junction_is_a_multiple_of_both_intervals` keeps its
name and assertions, which hold for the case `m = 0`; no code changed. Post's warning
and its keeping of both frames stay as they are (maintainer's answer of 2026-12-25).
Evidence and the search for affected files: `docs/agent/OPEN-QUESTIONS-20261225.md`,
section (b).
