# REV-IO-21: run labels of generic inputs

Source: `docs/waiting-for-user.md` "Found, not fixed" and GEN-7 S8 (`docs/agent/GEN-7.md` section 9). Maintainer approved the fix with tests on 2026-12-24. Branch `fix/rev-io-21-run-labels`. Tests: `tests/test_run_labels.py`.

## Mechanism found

Two places in `lammpkeeper/post/parsers.py` map text to stage names:

- `parse_input`: every `print` command moved `current_stage` by substring: `minim` or `stage 1` gave `minimize`, `equilibr` or `stage 2` gave `equilibrate`, `oxid` or `stage 3` gave `oxidation`, `spin` with `eq` or `stage 0` gave `spin_eq`. Each later `run N` recorded that name in `config['runs'][i]['stage']`. The argon input of `generic_md` prints `Stage 2: NVT` and `Stage 3: NVE`, so its two runs became `equilibrate` and `oxidation`. A print without any keyword left the previous name in force, so even without the number rule a generic run would have carried the name of an earlier stage.
- `parse_log`: any log line (echoed command, printed text, comment) was tested with the same substrings, and `stage` selected the label of the thermo rows and the key of `stage_times`.

Every marker of the Fe-O generators (`Stage 0: Spin Equilibration`, `Spin Eq Complete`, `Stage 1: Energy Minimization`, `Stage 2: Equilibration`, `Stage 3: Oxidation`) carries the keyword as well as the number, so the numbers added nothing there and only mislabelled other inputs.

## Callers of the labels

- `config['runs'][i]['stage']`: no consumer in the package; only tests read the key (`tests/test_prep_generic_md.py` reads `steps`).
- `log_data['stage_times']` keys: post shell `show stages` and the "Stages:" line after a log load, `lammpkeeper.analysis.thermo.analyze_stage_performance`, `plotting.plot_performance` (bar labels).
- `log_data['stages']`: per-row labels, filtered on `minimize` (`parse_log` internals, `test_parse_log_merge`, `test_audit_parsers`, `test_log_integrity`).
- `reaction_type` in `parse_input` uses the text of the prints (`oxid` plus Fe and O in the element map); not a stage label, left as it is (open point below).
- Searched and not found: the exec protocol, exports, summaries and `lammps_pre`; none read stage names.

## Fix

- The bare numbers `stage 0` to `stage 3` no longer select a name, in both parsers. The keywords stay.
- `parse_input`: a print that matches no keyword sets the stage to none; a `run` with no stage then gets `run<N>` where N counts every `run` command of the input (also those whose step count is a variable). Runs before any print keep `init`, as before. The names guessed are collected in `config['label_notes']` (always present, empty list when nothing was guessed), repeated as a `RuntimeWarning`, and printed by the post shell after loading an input.
- `parse_log`: only the number mapping is dropped. A log has no marker for run order that every LAMMPS version prints (echo may be off), the existing tests pin `init` and `md`, and the fixture logs get `equilibrate` from the echoed comment `## Equilibrate temperature ##`, which must stay.

## Labels pinned (before and after identical)

Measured with the unmodified code before the change:

- `tests/fixtures/ace_examples/regular_MD/run_md.lammps`, `spin_equilibration_MD/run_spin_eq_md.lammps`, `spce_water/in.spce`: runs `init`, `init`.
- Generated inputs with `run ${var}` replaced by a literal (the parser skips non-numeric run counts): ACE `spin_eq, equilibrate, oxidation, oxidation`; ReaxFF 2010 and 2015 `equilibrate, oxidation`.
- Fixture logs, `stage_times` keys: regular_MD and spin_equilibration_MD `init, equilibrate, minimize`; spce_water `init, minimize`.

## Measured

Before the fix 4 of 8 tests of `tests/test_run_labels.py` failed: argon runs `['equilibrate', 'oxidation']`; made-up input (`Stage 1: A`, `Stage 2: B`, three runs) `['minimize', 'equilibrate', 'equilibrate']`; no `label_notes` key; synthetic argon log with stage names `{'minimize', 'equilibrate', 'oxidation'}`. The 4 passing ones are the pins of the Fe-O labels. After the fix 8 of 8 pass.

## Open points

- `parse_log` still takes any keyword in any echoed line as a stage name (the fixture comment case) and does not say so.
- `reaction_type` still reads `oxid` in the print text.
- A generic input whose prints use the words equilibration or oxidation gets those names; that is the input's own wording, not a number guess.
